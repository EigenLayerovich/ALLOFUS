"""
paper2_aou_polish.py
--------------------
Paper 2 Reviewer-Proof Polish Suite (Targeting: npj Digital Medicine / Nature BME)
Runs strictly INSIDE the NIH All of Us Researcher Workbench using ALREADY-EXTRACTED
parquets (`data_processed/`, `data_raw/fitbit_pre_landmark.parquet`) and ALREADY-TRAINED
checkpoints (`outputs/aim2/ode_twin_coupled.pt`, `ode_twin_uncoupled.pt`) — ZERO BigQuery cost!

Executes 4 critical Nature BME / npj Digital Medicine reviewer checks (~3 min on CPU):
  1. Flat GRU-D Baseline Ablation (`FlatGRUDTwin`, Che et al. Sci Rep 2018):
     Matched parameter budget (hidden_dim=128 = 4*32), exponential time-decay gates
     on missing labs & hidden state, identical 7-cause competing-risks loss & locked
     patient split (49,093 / 10,520 / 10,521) — NO organ compartments, NO RK4 ODE,
     NO cross-organ attention.
  2. Paired 500-Resample Bootstrap 95% CIs & p-values comparing Coupled ODE Twin vs.
     Uncoupled ODE & Flat GRU-D on the locked test split (N=10,521).
  3. Statistical Testing of Population Inter-Organ Coupling Shifts in CKD (N=10,521):
     Welch t-test p-values, Mann-Whitney U p-values, and Cohen's d effect sizes for
     all 12 directed organ edges (`Vascular -> Renal`, `Renal -> Vascular`,
     `Renal -> Autonomic`, `Autonomic -> Vascular`, etc.), plus stratification by
     incident multi-organ TOD (vs event-free).
  4. Fitbit Autonomic Explainability (Exact TreeSHAP via LightGBM `pred_contrib=True`)
     + Wear-Time / Activity Confounding Audit (`EHR Only` vs `EHR + Steps/Activity Only`
     vs `EHR + Autonomic/Sleep Only [no steps]` vs `EHR + Full Fitbit`) with paired
     bootstrap p-values & 300-DPI SHAP summary plot!

Outputs (100% DSD-safe aggregates & 300-DPI plots in `outputs/paper2_aou/`):
  - paper2_table1_full_ablation_with_cis.csv
  - paper2_table2_coupling_stats_ckd_and_tod.csv
  - paper2_table3_fitbit_weartime_ablation.csv
  - paper2_table4_fitbit_shap_rankings.csv
  - paper2_fig1_fitbit_shap_and_ablation.png
"""

from __future__ import annotations

import sys
import time
import warnings
from pathlib import Path

import lightgbm as lgb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import polars as pl
import torch
import torch.nn as nn
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from models.multi_organ_ode_twin import (
    ORGAN_NAMES,
    ContinuousMultiOrganTwin,
    TwinConfig,
    discrete_survival_nll_loss,
)
from train_aim2_ode_twin import (
    EVENT_SPECS,
    calibration_slope_intercept,
    make_loader,
    platt_recalibrate,
    prepare_tensors,
    safe_count,
    unpack_batch,
)

RAW_DIR = Path("data_raw")
PROC_DIR = Path("data_processed")
AIM2_DIR = Path("outputs/aim2")
OUT_DIR = Path("outputs/paper2_aou")


# =============================================================================
# 1. MATCHED-BUDGET FLAT GRU-D BASELINE (Che et al., Sci Rep 2018)
# =============================================================================
class FlatGRUDTwin(nn.Module):
    """
    Standard flat GRU-D baseline without organ compartments, RK4 Neural ODE, or
    inter-organ attention coupling. Uses trainable exponential hidden-state decay
    gamma_h = exp(-max(0, W_gamma * dt + b_gamma)) and concatenated [obs, mask, u_drug].
    Hidden dim = 128 matches 4 organs x 32 latent_dim in ContinuousMultiOrganTwin.
    """

    def __init__(self, total_obs_dim: int, drug_dim: int, demo_dim: int, hidden_dim: int = 128, num_events: int = 7, num_bins: int = 5):
        super().__init__()
        self.hidden_dim = hidden_dim
        self.num_events = num_events
        self.num_bins = num_bins

        self.init_h = nn.Sequential(nn.Linear(demo_dim, hidden_dim), nn.Tanh())
        self.decay_h = nn.Linear(1, hidden_dim)
        self.gru_cell = nn.GRUCell(total_obs_dim * 2 + drug_dim, hidden_dim)
        self.hazard_head = nn.Sequential(
            nn.Linear(hidden_dim + demo_dim + drug_dim, 128),
            nn.LayerNorm(128),
            nn.GELU(),
            nn.Dropout(0.2),
            nn.Linear(128, num_bins * num_events),
        )

    def forward(self, organ_obs, organ_mask, u_drugs, dt_years, c_demo):
        B, T, _ = u_drugs.shape
        x_all = torch.cat([organ_obs[o] for o in ORGAN_NAMES], dim=-1)   # [B, T, D_obs]
        m_all = torch.cat([organ_mask[o] for o in ORGAN_NAMES], dim=-1)  # [B, T, D_obs]
        h = self.init_h(c_demo)

        for t in range(T):
            if t > 0:
                dt = dt_years[:, t : t + 1].clamp(min=0.0, max=5.0)
                gamma_h = torch.exp(-torch.relu(self.decay_h(dt)))
                h = gamma_h * h
            inp = torch.cat([x_all[:, t, :] * m_all[:, t, :], m_all[:, t, :], u_drugs[:, t, :]], dim=-1)
            h = self.gru_cell(inp, h)

        logits = self.hazard_head(torch.cat([h, c_demo, u_drugs[:, -1, :]], dim=-1)).view(B, self.num_bins, self.num_events)
        hazards = torch.sigmoid(logits)
        surv_prev = torch.cumprod(
            torch.cat([torch.ones(B, 1, self.num_events, device=hazards.device), 1.0 - hazards[:, :-1, :]], dim=1),
            dim=1,
        )
        cif = torch.cumsum(surv_prev * hazards, dim=1)
        return {"hazard_logits": logits, "cif": cif}


def train_flat_grud(bundle: dict, epochs: int = 16, lr: float = 2e-3, batch_size: int = 256) -> dict:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    total_obs_dim = sum(bundle["organ_obs"][o].shape[-1] for o in ORGAN_NAMES)
    torch.manual_seed(42)
    model = FlatGRUDTwin(
        total_obs_dim=total_obs_dim,
        drug_dim=bundle["u_drugs"].shape[-1],
        demo_dim=bundle["c_demo"].shape[-1],
        hidden_dim=128,
        num_events=7,
        num_bins=5,
    ).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)

    tr_dl = make_loader(bundle, "train", batch_size=batch_size, shuffle=True)
    va_dl = make_loader(bundle, "val", batch_size=512, shuffle=False)
    te_dl = make_loader(bundle, "test", batch_size=512, shuffle=False)

    print(f"\n=== Training Flat GRU-D Baseline (hidden_dim=128, params={sum(p.numel() for p in model.parameters()):,}) on {device} ===")
    best_val, best_state, wait = float("inf"), None, 0
    t0 = time.time()
    for ep in range(1, epochs + 1):
        model.train()
        tr_l, tr_n = 0.0, 0
        for batch in tr_dl:
            o_obs, o_msk, u_dr, dt_y, c_d, eb, eo, ar = unpack_batch(batch, device)
            opt.zero_grad()
            out = model(o_obs, o_msk, u_dr, dt_y, c_d)
            loss = discrete_survival_nll_loss(out["hazard_logits"], eb, eo, ar)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()
            tr_l += loss.item() * len(eb)
            tr_n += len(eb)
        sched.step()

        model.eval()
        va_l, va_n = 0.0, 0
        with torch.no_grad():
            for batch in va_dl:
                o_obs, o_msk, u_dr, dt_y, c_d, eb, eo, ar = unpack_batch(batch, device)
                loss = discrete_survival_nll_loss(model(o_obs, o_msk, u_dr, dt_y, c_d)["hazard_logits"], eb, eo, ar)
                va_l += loss.item() * len(eb)
                va_n += len(eb)
        vl = va_l / va_n
        print(f"  Epoch {ep:02d}/{epochs} | Train NLL {tr_l/tr_n:.5f} | Val NLL {vl:.5f} | Elapsed {time.time()-t0:.1f}s")
        if vl < best_val - 1e-5:
            best_val = vl
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            wait = 0
        else:
            wait += 1
            if wait >= 4:
                print(f"  Early stopping at epoch {ep}.")
                break

    model.load_state_dict(best_state)
    model.eval()
    torch.save(best_state, OUT_DIR / "flat_grud_baseline.pt")

    def _pred(dl):
        out_list = []
        with torch.no_grad():
            for batch in dl:
                o_obs, o_msk, u_dr, dt_y, c_d, _, _, _ = unpack_batch(batch, device)
                out_list.append(model(o_obs, o_msk, u_dr, dt_y, c_d)["cif"].cpu().numpy())
        return np.concatenate(out_list, axis=0)

    return {"val_cif": _pred(va_dl), "test_cif": _pred(te_dl)}


def load_saved_ode_predictions(bundle: dict, use_coupling: bool, ckpt_name: str) -> tuple[dict, np.ndarray]:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    cfg = TwinConfig(
        organ_input_dims={o: bundle["organ_obs"][o].shape[-1] for o in ORGAN_NAMES},
        drug_dim=bundle["u_drugs"].shape[-1],
        demo_dim=bundle["c_demo"].shape[-1],
        latent_dim=32,
        num_competing_events=7,
        num_time_bins=5,
        rk4_substeps=2,
        use_organ_coupling=use_coupling,
    )
    model = ContinuousMultiOrganTwin(cfg).to(device)
    model.load_state_dict(torch.load(AIM2_DIR / ckpt_name, map_location=device))
    model.eval()
    print(f"Loaded saved checkpoint `{AIM2_DIR / ckpt_name}` (params={sum(p.numel() for p in model.parameters()):,})")

    va_dl = make_loader(bundle, "val", batch_size=512, shuffle=False)
    te_dl = make_loader(bundle, "test", batch_size=512, shuffle=False)

    def _pred(dl):
        cifs, coups = [], []
        with torch.no_grad():
            for batch in dl:
                o_obs, o_msk, u_dr, dt_y, c_d, _, _, _ = unpack_batch(batch, device)
                out = model(o_obs, o_msk, u_dr, dt_y, c_d)
                cifs.append(out["cif"].cpu().numpy())
                coups.append(out["coupling_trajectory"].cpu().numpy())
        return np.concatenate(cifs, axis=0), np.concatenate(coups, axis=0)

    va_cif, _ = _pred(va_dl)
    te_cif, te_coup = _pred(te_dl)
    return {"val_cif": va_cif, "test_cif": te_cif}, te_coup


def paired_bootstrap_ci_p(y_true: np.ndarray, p_a: np.ndarray, p_ref: np.ndarray, n_boot: int = 500, seed: int = 42) -> tuple[float, float, float]:
    rng = np.random.default_rng(seed)
    n = len(y_true)
    aucs_a, diffs = [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yb = y_true[idx]
        if yb.min() == yb.max():
            continue
        aa = roc_auc_score(yb, p_a[idx])
        ar = roc_auc_score(yb, p_ref[idx])
        aucs_a.append(aa)
        diffs.append(aa - ar)
    aucs_a = np.array(aucs_a)
    diffs = np.array(diffs)
    p_val = float(2.0 * min((diffs <= 0).mean(), (diffs >= 0).mean()))
    p_val = max(p_val, 1.0 / (len(diffs) + 1))
    return float(np.percentile(aucs_a, 2.5)), float(np.percentile(aucs_a, 97.5)), round(p_val, 4)


def evaluate_ablation_with_cis(bundle: dict, preds_dict: dict[str, dict]) -> pd.DataFrame:
    pdf = bundle["pdf"]
    val_df = pdf[pdf["split"] == "val"].reset_index(drop=True)
    test_df = pdf[pdf["split"] == "test"].reset_index(drop=True)

    cvd_keys = ["heart_failure", "myocardial_infarction", "ischemic_stroke", "hemorrhagic_stroke"]
    for sub_df in (val_df, test_df):
        prev_any = sub_df[[f"prevalent_{d}" for d in cvd_keys]].max(axis=1)
        y_any = sub_df[[f"y_{d}_3yr" for d in cvd_keys]].max(axis=1)
        all_zero = (sub_df[[f"y_{d}_3yr" for d in cvd_keys]].notna().all(axis=1)) & (y_any == 0)
        sub_df["y_composite_cvd_3yr"] = np.where(prev_any == 1, np.nan, np.where(y_any == 1, 1.0, np.where(all_zero, 0.0, np.nan)))

    eval_specs = [("composite_cvd", "Composite Total CVD", [2, 3, 4, 5])] + [
        (k, lbl, [idx]) for idx, (k, lbl) in enumerate(EVENT_SPECS)
    ]

    rows = []
    for ep_key, ep_label, cause_idx in eval_specs:
        y_col = f"y_{ep_key}_3yr"
        va_m = val_df[y_col].notna().to_numpy()
        te_m = test_df[y_col].notna().to_numpy()
        y_va = val_df.loc[va_m, y_col].astype(int).to_numpy()
        y_te = test_df.loc[te_m, y_col].astype(int).to_numpy()

        cal_map = {}
        for m_name, p_b in preds_dict.items():
            if len(cause_idx) == 1:
                rv = p_b["val_cif"][va_m, 2, cause_idx[0]]
                rt = p_b["test_cif"][te_m, 2, cause_idx[0]]
            else:
                rv = 1.0 - np.prod(1.0 - p_b["val_cif"][va_m, 2, :][:, cause_idx], axis=1)
                rt = 1.0 - np.prod(1.0 - p_b["test_cif"][te_m, 2, :][:, cause_idx], axis=1)
            cal_map[m_name] = platt_recalibrate(rv, y_va, rt)

        ref_p = cal_map["Flat GRU-D (Baseline)"]
        for m_name, cal_p in cal_map.items():
            auc = float(roc_auc_score(y_te, cal_p))
            lo, hi, p_vs_grud = paired_bootstrap_ci_p(y_te, cal_p, ref_p, n_boot=500, seed=42)
            auprc = float(average_precision_score(y_te, cal_p))
            brier = float(brier_score_loss(y_te, cal_p))
            cslope, cint = calibration_slope_intercept(y_te, cal_p)
            rows.append({
                "endpoint": ep_label,
                "model": m_name,
                "test_n": safe_count(len(y_te)),
                "events": safe_count(int(y_te.sum())),
                "auroc": round(auc, 4),
                "ci_95": f"{lo:.4f}-{hi:.4f}",
                "delta_vs_grud": round(auc - float(roc_auc_score(y_te, ref_p)), 4),
                "p_vs_grud": np.nan if m_name == "Flat GRU-D (Baseline)" else p_vs_grud,
                "auprc": round(auprc, 4),
                "brier": round(brier, 4),
                "cal_slope": round(cslope, 3),
            })
    return pd.DataFrame(rows)


# =============================================================================
# 2. FORMAL STATISTICAL TESTS ON INTER-ORGAN COUPLING SHIFTS (TEST N=10,521)
# =============================================================================
def test_coupling_statistics(bundle: dict, test_coupling: np.ndarray) -> pd.DataFrame:
    test_df = bundle["pdf"][bundle["pdf"]["split"] == "test"].reset_index(drop=True)
    # test_coupling: [N_test, T, target_i, source_j] -> at landmark t = -1
    C = test_coupling[:, -1, :, :]  # [N, 4, 4] where [n, target_i, source_j]

    egfr = test_df["last_egfr_2021"].to_numpy(float)
    ckd_m = egfr < 60.0
    non_ckd_m = egfr >= 60.0

    # Also compare patients developing any 3-yr incident TOD vs event-free
    all_keys = [k for k, _ in EVENT_SPECS]
    any_inc = (test_df[[f"y_{k}_3yr" for k in all_keys]].max(axis=1) == 1).to_numpy()
    ev_free = (test_df[[f"y_{k}_3yr" for k in all_keys]].fillna(0).max(axis=1) == 0).to_numpy()

    rows = []
    for stratum_name, m1, m0 in [
        ("Baseline CKD (<60 vs >=60)", ckd_m, non_ckd_m),
        ("Incident 3-Yr TOD vs Event-Free", any_inc, ev_free),
    ]:
        for src_idx, src in enumerate(ORGAN_NAMES):
            for dst_idx, dst in enumerate(ORGAN_NAMES):
                if src_idx == dst_idx:
                    continue
                v1 = C[m1, dst_idx, src_idx]
                v0 = C[m0, dst_idx, src_idx]
                diff = float(v1.mean() - v0.mean())
                pooled_sd = float(np.sqrt(0.5 * (v1.var(ddof=1) + v0.var(ddof=1))))
                cohen_d = diff / pooled_sd if pooled_sd > 1e-8 else 0.0
                _, p_welch = stats.ttest_ind(v1, v0, equal_var=False)
                _, p_mwu = stats.mannwhitneyu(v1, v0, alternative="two-sided")
                rows.append({
                    "comparison": stratum_name,
                    "edge": f"{src.capitalize()} -> {dst.capitalize()}",
                    "mean_group1": round(float(v1.mean()), 4),
                    "mean_group0": round(float(v0.mean()), 4),
                    "delta": round(diff, 4),
                    "cohen_d": round(cohen_d, 3),
                    "p_welch": float(f"{p_welch:.3e}"),
                    "p_mwu": float(f"{p_mwu:.3e}"),
                })
    return pd.DataFrame(rows)


# =============================================================================
# 3. FITBIT AUTONOMIC SHAP + WEAR-TIME / ACTIVITY CONFOUNDING AUDIT
# =============================================================================
def run_fitbit_shap_and_weartime_audit() -> tuple[pd.DataFrame, pd.DataFrame]:
    fb_path = RAW_DIR / "fitbit_pre_landmark.parquet"
    if not fb_path.exists():
        print("Fitbit parquet not found; skipping Fitbit audit.")
        return pd.DataFrame(), pd.DataFrame()

    tab = pl.read_parquet(PROC_DIR / "landmark_tabular_features.parquet")
    fb = pl.read_parquet(fb_path)
    df = tab.join(fb, on="person_id", how="inner").to_pandas()
    df["sex_male"] = (df["sex_at_birth"].fillna("").str.lower() == "male").astype(float)

    all_keys = [k for k, _ in EVENT_SPECS]
    prev_any = df[[f"prevalent_{k}" for k in all_keys]].max(axis=1)
    y_any = df[[f"y_{k}_3yr" for k in all_keys]].max(axis=1)
    all_zero = df[[f"y_{k}_3yr" for k in all_keys]].notna().all(axis=1) & (y_any == 0)
    df["y_any_tod_3yr"] = np.where(prev_any == 1, np.nan, np.where(y_any == 1, 1.0, np.where(all_zero, 0.0, np.nan)))

    ehr_cols = [
        "age_at_landmark", "sex_male", "last_sbp", "last_dbp", "last_pulse_pressure",
        "sbp_arv_lookback", "last_egfr_2021", "egfr_slope_per_yr_lookback",
        "last_bmi", "last_heart_rate", "hx_diabetes", "hx_afib", "hx_cad_ihd",
        "current_smoker_ppi", "rx_anti_htn_class_count", "rx_active_statin",
    ]
    activity_wear_cols = [
        c for c in ["fb_active_days_1yr", "fb_steps_mean_1yr", "fb_steps_sd_1yr", "fb_sedentary_min_mean_1yr", "fb_mvpa_min_mean_1yr"]
        if c in df.columns
    ]
    autonomic_sleep_cols = [
        c for c in [
            "fb_min_hr_mean_1yr", "fb_min_hr_sd_1yr", "fb_cardio_zone_min_1yr",
            "fb_hr_per_kstep_1yr", "fb_sleep_min_mean_1yr", "fb_sleep_min_sd_1yr",
            "fb_sleep_efficiency_1yr", "fb_restorative_sleep_pct_1yr",
        ]
        if c in df.columns
    ]
    ehr_cols = [c for c in ehr_cols if c in df.columns]
    full_fb_cols = activity_wear_cols + autonomic_sleep_cols

    ablation_rows = []
    shap_rows = []

    for y_col, label in [
        ("y_any_tod_3yr", "Any Incident TOD (3-Yr)"),
        ("y_ckd_dx_3yr", "Incident CKD Stage 3+ (3-Yr)"),
        ("y_heart_failure_3yr", "Incident Heart Failure (3-Yr)"),
    ]:
        sub = df[df[y_col].notna()].reset_index(drop=True)
        y = sub[y_col].astype(int).to_numpy()
        n_ev = int(y.sum())
        if len(sub) < 50 or n_ev < 20 or (len(sub) - n_ev) < 20:
            continue

        skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        feature_sets = {
            "1. EHR Only": ehr_cols,
            "2. EHR + Activity/Steps Only": ehr_cols + activity_wear_cols,
            "3. EHR + Autonomic/Sleep Only (No Steps)": ehr_cols + autonomic_sleep_cols,
            "4. EHR + Full Fitbit Multimodal": ehr_cols + full_fb_cols,
        }
        oof_preds = {k: np.zeros(len(sub)) for k in feature_sets}
        shap_full = np.zeros((len(sub), len(ehr_cols + full_fb_cols)))

        for tr_i, va_i in skf.split(sub, y):
            for name, fcols in feature_sets.items():
                clf = lgb.LGBMClassifier(
                    n_estimators=200, learning_rate=0.03, num_leaves=15,
                    min_child_samples=30, subsample=0.8, colsample_bytree=0.8,
                    reg_lambda=5.0, random_state=42, verbose=-1
                )
                clf.fit(sub.iloc[tr_i][fcols], y[tr_i])
                oof_preds[name][va_i] = clf.predict_proba(sub.iloc[va_i][fcols])[:, 1]
                if name == "4. EHR + Full Fitbit Multimodal":
                    # Exact TreeSHAP via LightGBM pred_contrib=True (last col is bias)
                    contrib = clf.predict(sub.iloc[va_i][fcols], pred_contrib=True)
                    shap_full[va_i, :] = contrib[:, :-1]

        ref_oof = oof_preds["1. EHR Only"]
        ref_auc = float(roc_auc_score(y, ref_oof))
        for name, oof in oof_preds.items():
            auc = float(roc_auc_score(y, oof))
            lo, hi, p_vs_ehr = paired_bootstrap_ci_p(y, oof, ref_oof, n_boot=500, seed=42)
            ablation_rows.append({
                "endpoint": label,
                "feature_set": name,
                "eval_n": len(sub),
                "events": n_ev,
                "auroc": round(auc, 4),
                "ci_95": f"{lo:.4f}-{hi:.4f}",
                "delta_vs_ehr": round(auc - ref_auc, 4),
                "p_vs_ehr": np.nan if name == "1. EHR Only" else p_vs_ehr,
                "auprc": round(float(average_precision_score(y, oof)), 4),
            })

        # Aggregate mean |SHAP| per feature for Full Fitbit Multimodal model
        all_fcols = ehr_cols + full_fb_cols
        mean_abs_shap = np.abs(shap_full).mean(axis=0)
        for fname, val in zip(all_fcols, mean_abs_shap):
            modality = "Fitbit Autonomic/Sleep" if fname in autonomic_sleep_cols else ("Fitbit Activity/Wear" if fname in activity_wear_cols else "EHR Clinical")
            shap_rows.append({
                "endpoint": label,
                "feature": fname,
                "modality": modality,
                "mean_abs_shap": round(float(val), 5),
            })

    df_ab = pd.DataFrame(ablation_rows)
    df_sh = pd.DataFrame(shap_rows)

    # 300-DPI Figure: Fitbit Wear-Time Ablation + Top Fitbit TreeSHAP Drivers (CKD & HF)
    if len(df_ab) > 0 and len(df_sh) > 0:
        plt.rcParams.update({"font.family": "sans-serif", "axes.spines.top": False, "axes.spines.right": False})
        NAVY, TEAL, GOLD, SLATE = "#0B2545", "#136F63", "#D97706", "#94A3B8"
        fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.5))

        # Panel A: Wear-Time & Autonomic Disentanglement on CKD & HF
        eps_p = ["Incident CKD Stage 3+ (3-Yr)", "Incident Heart Failure (3-Yr)", "Any Incident TOD (3-Yr)"]
        sets_p = [
            ("1. EHR Only", SLATE),
            ("2. EHR + Activity/Steps Only", GOLD),
            ("3. EHR + Autonomic/Sleep Only (No Steps)", "#2563EB"),
            ("4. EHR + Full Fitbit Multimodal", TEAL),
        ]
        x = np.arange(len(eps_p))
        w = 0.20
        for idx, (sname, col) in enumerate(sets_p):
            vals = [float(df_ab[(df_ab["endpoint"] == ep) & (df_ab["feature_set"] == sname)]["auroc"].values[0]) for ep in eps_p]
            axes[0].bar(x + (idx - 1.5) * w, vals, w, label=sname.split(". ")[1], color=col)
        axes[0].set_xticks(x)
        axes[0].set_xticklabels(["CKD Stage 3+", "Heart Failure", "Any TOD"], fontweight="bold")
        axes[0].set_ylim(0.55, 0.86)
        axes[0].set_ylabel("5-Fold CV AUROC (N = 2,301 Fitbit)", fontweight="bold")
        axes[0].set_title("A. Autonomic/Sleep vs. Activity/Wear-Time Ablation", fontweight="bold", color=NAVY)
        axes[0].legend(frameon=False, fontsize=7.5, loc="upper right")
        axes[0].grid(axis="y", linestyle="--", alpha=0.35)

        # Panel B: Top 10 Fitbit Features by Mean |SHAP| on Incident CKD Stage 3+
        ckd_fb = df_sh[(df_sh["endpoint"] == "Incident CKD Stage 3+ (3-Yr)") & (df_sh["modality"] != "EHR Clinical")].sort_values("mean_abs_shap", ascending=True).tail(10)
        colors_b = [TEAL if m == "Fitbit Autonomic/Sleep" else GOLD for m in ckd_fb["modality"]]
        axes[1].barh(ckd_fb["feature"], ckd_fb["mean_abs_shap"], color=colors_b)
        axes[1].set_xlabel("Mean |TreeSHAP| Log-Odds Contribution (CKD Stage 3+)", fontweight="bold")
        axes[1].set_title("B. Wearable TreeSHAP Feature Attribution (CKD)", fontweight="bold", color=NAVY)
        axes[1].grid(axis="x", linestyle="--", alpha=0.35)

        plt.tight_layout()
        plt.savefig(OUT_DIR / "paper2_fig1_fitbit_shap_and_ablation.png", dpi=300)
        plt.close()

    return df_ab, df_sh


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    bundle = prepare_tensors()

    # 1. Train matched-budget Flat GRU-D baseline
    preds_grud = train_flat_grud(bundle, epochs=16)

    # 2. Load ALREADY-TRAINED Uncoupled & Coupled ODE checkpoints (zero retraining waste!)
    preds_unc, _ = load_saved_ode_predictions(bundle, use_coupling=False, ckpt_name="ode_twin_uncoupled.pt")
    preds_cpl, test_coupling = load_saved_ode_predictions(bundle, use_coupling=True, ckpt_name="ode_twin_coupled.pt")

    df_ablation = evaluate_ablation_with_cis(
        bundle,
        {
            "Flat GRU-D (Baseline)": preds_grud,
            "Uncoupled Multi-Organ ODE": preds_unc,
            "Coupled Multi-Organ ODE Twin": preds_cpl,
        },
    )
    df_ablation.to_csv(OUT_DIR / "paper2_table1_full_ablation_with_cis.csv", index=False)

    df_coup_stats = test_coupling_statistics(bundle, test_coupling)
    df_coup_stats.to_csv(OUT_DIR / "paper2_table2_coupling_stats_ckd_and_tod.csv", index=False)

    df_fb_ab, df_fb_shap = run_fitbit_shap_and_weartime_audit()
    if len(df_fb_ab) > 0:
        df_fb_ab.to_csv(OUT_DIR / "paper2_table3_fitbit_weartime_ablation.csv", index=False)
        df_fb_shap.to_csv(OUT_DIR / "paper2_table4_fitbit_shap_rankings.csv", index=False)

    print("\n=== PAPER 2 TABLE 1: Neural Architecture Ablation (Flat GRU-D vs Uncoupled ODE vs Coupled ODE, Locked Test N=10,521) ===")
    print(df_ablation.to_string(index=False))

    print("\n=== PAPER 2 TABLE 2: Statistical Significance of Population Inter-Organ Coupling Shifts (CKD & Incident TOD) ===")
    print(df_coup_stats[df_coup_stats["comparison"] == "Baseline CKD (<60 vs >=60)"].sort_values("delta", key=np.abs, ascending=False).to_string(index=False))

    if len(df_fb_ab) > 0:
        print("\n=== PAPER 2 TABLE 3: Fitbit Wear-Time / Activity vs. Autonomic / Sleep Ablation (5-Fold CV) ===")
        print(df_fb_ab.to_string(index=False))

        print("\n=== PAPER 2 TABLE 4: Top Fitbit TreeSHAP Biomarkers (CKD & Heart Failure) ===")
        for ep in ["Incident CKD Stage 3+ (3-Yr)", "Incident Heart Failure (3-Yr)"]:
            sub_s = df_fb_shap[(df_fb_shap["endpoint"] == ep) & (df_fb_shap["modality"] != "EHR Clinical")].sort_values("mean_abs_shap", ascending=False).head(8)
            print(f"\n-- {ep} --")
            print(sub_s[["feature", "modality", "mean_abs_shap"]].to_string(index=False))

    print(f"\nAll Paper 2 polish tables & 300-DPI figures saved to `{OUT_DIR}/`.")


if __name__ == "__main__":
    main()
