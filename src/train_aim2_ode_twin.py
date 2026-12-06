"""
train_aim2_ode_twin.py
----------------------
Aim 2 / Paper 2 Core Biomedical Engineering Training & Ablation Suite:
  1. Trains & evaluates the Continuous-Time Coupled Multi-Organ Digital Twin
     (`ContinuousMultiOrganTwin`, RK4 Neural ODE + Dynamic Inter-Organ Attention
     Coupling + Real ATC Drug Control Inputs + Competing-Risks Survival Heads)
     on the EXACT SAME locked patient-level split (`train=49,093 / val=10,520 / test=10,521`)
     as Aim 1.
  2. Runs a clean architectural ablation:
       - Uncoupled Continuous-Time ODE (`use_organ_coupling=False`)
       - Coupled Multi-Organ Digital Twin (`use_organ_coupling=True`)
  3. Applies validation-set Platt scaling (temperature/logit recalibration) to
     preserve near-ideal calibration slope (~1.0) even on rare endpoints (<2%).
  4. Extracts population-level dynamic inter-organ coupling matrices alpha_{j->i}(t)
     across all held-out test patients stratified by baseline CKD (<60 vs >=60)
     and incident multi-organ decompensation.
  5. Evaluates the Multimodal Fitbit Autonomic Extension on the N=2,301 pre-landmark
     Fitbit sub-cohort (EHR-only vs. EHR + Fitbit resting HR / sleep efficiency /
     deep+REM restorative sleep / HR-per-kstep).

All outputs saved inside AoU VM `outputs/aim2/` (100% DSD-safe aggregates only).
"""

from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path

import lightgbm as lgb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import polars as pl
import seaborn as sns
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from torch.utils.data import DataLoader, TensorDataset

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from models.multi_organ_ode_twin import (
    ORGAN_NAMES,
    ContinuousMultiOrganTwin,
    TwinConfig,
    discrete_survival_nll_loss,
)

RAW_DIR = Path("data_raw")
PROC_DIR = Path("data_processed")
OUT_DIR = Path("outputs/aim2")

EVENT_SPECS = [
    ("ckd_dx", "CKD (Stage 3+)"),
    ("esrd_dx", "ESRD"),
    ("heart_failure", "Heart Failure"),
    ("myocardial_infarction", "Acute MI"),
    ("ischemic_stroke", "Ischemic Stroke"),
    ("hemorrhagic_stroke", "Hemorrhagic Stroke"),
]

ORGAN_COLS = {
    "vascular": ["sbp", "dbp"],
    "renal": ["creatinine", "egfr_2021", "uacr", "potassium", "sodium"],
    "metabolic": ["hba1c", "glucose", "total_chol", "hdl", "ldl", "triglycerides", "bmi"],
    "autonomic": ["heart_rate", "hemoglobin"],
}

DRUG_Q_COLS = [
    "q_rx_acei", "q_rx_arb", "q_rx_ccb", "q_rx_thiazide", "q_rx_loop_diuretic",
    "q_rx_mra", "q_rx_beta_blocker", "q_rx_sglt2i", "q_rx_glp1ra", "q_rx_statin",
]

DEMO_COLS = [
    "age_at_landmark", "sex_male", "race_black", "eth_hispanic",
    "current_smoker_ppi", "ever_smoker_ppi",
    "hx_diabetes", "hx_afib", "hx_cad_ihd", "hx_dyslipidemia",
    "hx_osa", "hx_copd", "hx_pvd", "hx_malignancy", "hx_liver_disease",
    "sbp_arv_lookback", "egfr_slope_clipped", "last_pulse_pressure",
]


def safe_count(n: int) -> int | str:
    return "<20" if 1 <= n < 20 else int(n)


def calibration_slope_intercept(y_true: np.ndarray, y_prob: np.ndarray) -> tuple[float, float]:
    p = np.clip(y_prob, 1e-6, 1.0 - 1e-6)
    logit_p = np.log(p / (1.0 - p)).reshape(-1, 1)
    lr = LogisticRegression(C=1e9, solver="lbfgs", max_iter=500).fit(logit_p, y_true)
    return float(lr.coef_[0, 0]), float(lr.intercept_[0])


def platt_recalibrate(p_val: np.ndarray, y_val: np.ndarray, p_test: np.ndarray) -> np.ndarray:
    pv = np.clip(p_val, 1e-6, 1.0 - 1e-6)
    pt = np.clip(p_test, 1e-6, 1.0 - 1e-6)
    lv = np.log(pv / (1.0 - pv)).reshape(-1, 1)
    lt = np.log(pt / (1.0 - pt)).reshape(-1, 1)
    lr = LogisticRegression(C=1e9, solver="lbfgs", max_iter=500).fit(lv, y_val)
    return np.clip(lr.predict_proba(lt)[:, 1], 1e-6, 1.0 - 1e-6)


def prepare_tensors() -> dict:
    """
    Assemble vectorized [N, T=9, D] tensors strictly standardized using TRAIN-set
    mean/std (zero test-set leakage!) and 7-cause competing-risks survival labels.
    """
    print("Loading leak-free quarterly sequences & tabular landmarks...")
    tab = pl.read_parquet(PROC_DIR / "landmark_tabular_features.parquet")
    splits = pl.read_parquet(PROC_DIR / "patient_splits.parquet")
    seq = pl.read_parquet(PROC_DIR / "landmark_quarterly_90d.parquet")

    df = tab.join(splits, on="person_id", how="inner").sort("person_id")
    pids = df["person_id"].to_numpy()
    N = len(pids)
    split_arr = df["split"].to_numpy()
    is_train = split_arr == "train"

    # Sort sequence strictly by (person_id, quarter_rel) -> exact [N, 9] grid
    seq = seq.join(df.select(["person_id"]), on="person_id", how="inner").sort(["person_id", "quarter_rel"])
    T = 9
    assert len(seq) == N * T, f"Expected {N*T} sequence rows, got {len(seq)}"

    # Build organ observations & masks, standardized using TRAIN-only statistics
    organ_obs = {}
    organ_mask = {}
    for o_name, cols in ORGAN_COLS.items():
        present = [c for c in cols if c in seq.columns]
        obs_list, mask_list = [], []
        for c in present:
            raw = seq[c].to_numpy().astype(np.float32).reshape(N, T)
            m = (~np.isnan(raw)).astype(np.float32)
            # Train-only mean/std over observed entries
            tr_vals = raw[is_train][m[is_train] == 1.0]
            mu = float(np.nanmean(tr_vals)) if len(tr_vals) > 0 else 0.0
            sd = float(np.nanstd(tr_vals)) if len(tr_vals) > 0 else 1.0
            sd = sd if sd > 1e-6 else 1.0
            normed = np.where(m == 1.0, np.clip((raw - mu) / sd, -6.0, 6.0), 0.0)
            obs_list.append(normed)
            mask_list.append(m)
        organ_obs[o_name] = np.stack(obs_list, axis=-1).astype(np.float32)
        organ_mask[o_name] = np.stack(mask_list, axis=-1).astype(np.float32)

    # Real quarterly ATC drug control tensor [N, T, 10]
    drug_list = []
    for c in DRUG_Q_COLS:
        if c in seq.columns:
            drug_list.append(seq[c].fill_null(0).to_numpy().astype(np.float32).reshape(N, T))
        else:
            drug_list.append(np.zeros((N, T), dtype=np.float32))
    u_drugs = np.stack(drug_list, axis=-1).astype(np.float32)

    # Elapsed time dt_years [N, T]: 0.0 at t=0, 0.25 yrs (90d) between quarters
    dt_years = np.full((N, T), 0.25, dtype=np.float32)
    dt_years[:, 0] = 0.0

    # Static demographics + baseline comorbidities + clipped pre-landmark summaries
    pdf = df.to_pandas()
    pdf["sex_male"] = (pdf["sex_at_birth"].fillna("").str.lower() == "male").astype(float)
    pdf["race_black"] = pdf["race"].fillna("").str.contains("Black", case=False).astype(float)
    pdf["eth_hispanic"] = (
        pdf["ethnicity"].fillna("").str.contains("Hispanic", case=False)
        & ~pdf["ethnicity"].fillna("").str.contains("Not Hispanic", case=False)
    ).astype(float)
    pdf["egfr_slope_clipped"] = pdf["egfr_slope_per_yr_lookback"].clip(-30.0, 30.0)

    demo_mat = np.zeros((N, len(DEMO_COLS)), dtype=np.float32)
    for j, c in enumerate(DEMO_COLS):
        col_vals = pdf[c].to_numpy(dtype=np.float32)
        tr_med = float(np.nanmedian(col_vals[is_train])) if np.any(~np.isnan(col_vals[is_train])) else 0.0
        filled = np.where(np.isnan(col_vals), tr_med, col_vals)
        mu = float(np.mean(filled[is_train]))
        sd = float(np.std(filled[is_train]))
        sd = sd if sd > 1e-6 else 1.0
        demo_mat[:, j] = np.clip((filled - mu) / sd, -6.0, 6.0)

    # 7-cause discrete-time survival targets over 5 yearly bins (bins 0..4 = Years 1..5)
    K = len(EVENT_SPECS) + 1  # 6 organ endpoints + Death
    num_bins = 5
    event_bin = np.zeros((N, K), dtype=np.int64)
    event_occ = np.zeros((N, K), dtype=np.float32)
    at_risk = np.zeros((N, K), dtype=np.float32)

    for k, (ep_key, _) in enumerate(EVENT_SPECS):
        prev = pdf[f"prevalent_{ep_key}"].fillna(0).to_numpy(int)
        t_days = pdf[f"time_to_{ep_key}_days"].fillna(0).to_numpy(float)
        st = pdf[f"status_{ep_key}"].fillna(0).to_numpy(int)

        at_risk[:, k] = (prev == 0).astype(np.float32)
        yr_bin = np.clip(np.floor(np.maximum(t_days - 1.0, 0.0) / 365.25).astype(np.int64), 0, num_bins - 1)
        # Event occurred within 5-year window
        occ = ((prev == 0) & (st == 1) & (t_days <= num_bins * 365.25)).astype(np.float32)
        event_bin[:, k] = yr_bin
        event_occ[:, k] = occ

    # Cause 6: All-cause competing death
    fu_days = pdf["followup_days_post_landmark"].fillna(1).to_numpy(float)
    died = pdf["died_post_landmark"].fillna(0).to_numpy(int)
    at_risk[:, 6] = 1.0
    event_bin[:, 6] = np.clip(np.floor(np.maximum(fu_days - 1.0, 0.0) / 365.25).astype(np.int64), 0, num_bins - 1)
    event_occ[:, 6] = ((died == 1) & (fu_days <= num_bins * 365.25)).astype(np.float32)

    return {
        "pdf": pdf,
        "split": split_arr,
        "organ_obs": organ_obs,
        "organ_mask": organ_mask,
        "u_drugs": u_drugs,
        "dt_years": dt_years,
        "c_demo": demo_mat,
        "event_bin": event_bin,
        "event_occ": event_occ,
        "at_risk": at_risk,
    }


def make_loader(bundle: dict, split_name: str, batch_size: int = 256, shuffle: bool = False) -> DataLoader:
    idx = np.where(bundle["split"] == split_name)[0]
    tensors = [
        torch.from_numpy(bundle["organ_obs"][o][idx]) for o in ORGAN_NAMES
    ] + [
        torch.from_numpy(bundle["organ_mask"][o][idx]) for o in ORGAN_NAMES
    ] + [
        torch.from_numpy(bundle["u_drugs"][idx]),
        torch.from_numpy(bundle["dt_years"][idx]),
        torch.from_numpy(bundle["c_demo"][idx]),
        torch.from_numpy(bundle["event_bin"][idx]),
        torch.from_numpy(bundle["event_occ"][idx]),
        torch.from_numpy(bundle["at_risk"][idx]),
    ]
    return DataLoader(TensorDataset(*tensors), batch_size=batch_size, shuffle=shuffle)


def unpack_batch(batch, device):
    k = len(ORGAN_NAMES)
    organ_obs = {ORGAN_NAMES[i]: batch[i].to(device) for i in range(k)}
    organ_mask = {ORGAN_NAMES[i]: batch[k + i].to(device) for i in range(k)}
    u_drugs = batch[2 * k].to(device)
    dt_years = batch[2 * k + 1].to(device)
    c_demo = batch[2 * k + 2].to(device)
    event_bin = batch[2 * k + 3].to(device)
    event_occ = batch[2 * k + 4].to(device)
    at_risk = batch[2 * k + 5].to(device)
    return organ_obs, organ_mask, u_drugs, dt_years, c_demo, event_bin, event_occ, at_risk


def train_and_evaluate_variant(
    bundle: dict,
    use_coupling: bool,
    tag: str,
    epochs: int = 20,
    lr: float = 2e-3,
    batch_size: int = 256,
) -> tuple[ContinuousMultiOrganTwin, dict, np.ndarray]:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"\n=== Training {tag} (use_organ_coupling={use_coupling}) on {device} ===")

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
    torch.manual_seed(42)
    model = ContinuousMultiOrganTwin(cfg).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-3)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    train_loader = make_loader(bundle, "train", batch_size=batch_size, shuffle=True)
    val_loader = make_loader(bundle, "val", batch_size=512, shuffle=False)
    test_loader = make_loader(bundle, "test", batch_size=512, shuffle=False)

    best_val_loss = float("inf")
    best_state = None
    patience, wait = 4, 0
    t0 = time.time()

    for ep in range(1, epochs + 1):
        model.train()
        tr_loss_sum, tr_n = 0.0, 0
        for batch in train_loader:
            organ_obs, organ_mask, u_drugs, dt_years, c_demo, eb, eo, ar = unpack_batch(batch, device)
            optimizer.zero_grad()
            out = model(organ_obs, organ_mask, u_drugs, dt_years, c_demo)
            loss = discrete_survival_nll_loss(out["hazard_logits"], eb, eo, ar)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            optimizer.step()
            tr_loss_sum += loss.item() * len(eb)
            tr_n += len(eb)
        scheduler.step()

        # Validation NLL
        model.eval()
        va_loss_sum, va_n = 0.0, 0
        with torch.no_grad():
            for batch in val_loader:
                organ_obs, organ_mask, u_drugs, dt_years, c_demo, eb, eo, ar = unpack_batch(batch, device)
                out = model(organ_obs, organ_mask, u_drugs, dt_years, c_demo)
                loss = discrete_survival_nll_loss(out["hazard_logits"], eb, eo, ar)
                va_loss_sum += loss.item() * len(eb)
                va_n += len(eb)
        tr_l, va_l = tr_loss_sum / tr_n, va_loss_sum / va_n
        print(f"  Epoch {ep:02d}/{epochs} | Train NLL {tr_l:.5f} | Val NLL {va_l:.5f} | Elapsed {time.time()-t0:.1f}s")

        if va_l < best_val_loss - 1e-5:
            best_val_loss = va_l
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            wait = 0
        else:
            wait += 1
            if wait >= patience:
                print(f"  Early stopping triggered at epoch {ep}.")
                break

    model.load_state_dict(best_state)
    model.eval()
    torch.save(best_state, OUT_DIR / f"{tag}.pt")

    def predict_loader(loader):
        cif_list, coup_list = [], []
        with torch.no_grad():
            for batch in loader:
                organ_obs, organ_mask, u_drugs, dt_years, c_demo, _, _, _ = unpack_batch(batch, device)
                out = model(organ_obs, organ_mask, u_drugs, dt_years, c_demo)
                cif_list.append(out["cif"].cpu().numpy())
                coup_list.append(out["coupling_trajectory"].cpu().numpy())
        return np.concatenate(cif_list, axis=0), np.concatenate(coup_list, axis=0)

    val_cif, _ = predict_loader(val_loader)
    test_cif, test_coupling = predict_loader(test_loader)
    return model, {"val_cif": val_cif, "test_cif": test_cif}, test_coupling


def evaluate_3yr_predictions(bundle: dict, preds_dict: dict[str, dict]) -> pd.DataFrame:
    pdf = bundle["pdf"]
    val_df = pdf[pdf["split"] == "val"].reset_index(drop=True)
    test_df = pdf[pdf["split"] == "test"].reset_index(drop=True)

    # Also build Composite Total CVD (first of HF, MI, Ischemic Stroke, Hem. Stroke)
    cvd_keys = ["heart_failure", "myocardial_infarction", "ischemic_stroke", "hemorrhagic_stroke"]
    for sub_df in (val_df, test_df):
        prev_any = sub_df[[f"prevalent_{d}" for d in cvd_keys]].max(axis=1)
        y_any = sub_df[[f"y_{d}_3yr" for d in cvd_keys]].max(axis=1)
        all_known_zero = (sub_df[[f"y_{d}_3yr" for d in cvd_keys]].notna().all(axis=1)) & (y_any == 0)
        sub_df["y_composite_cvd_3yr"] = np.where(
            prev_any == 1, np.nan, np.where(y_any == 1, 1.0, np.where(all_known_zero, 0.0, np.nan))
        )

    rows = []
    # Evaluate 3-year CIF (bin index 2 = cumulative incidence through Year 3)
    eval_specs = [("composite_cvd", "Composite Total CVD", [2, 3, 4, 5])] + [
        (k, lbl, [idx]) for idx, (k, lbl) in enumerate(EVENT_SPECS)
    ]

    for ep_key, ep_label, cause_indices in eval_specs:
        y_col = f"y_{ep_key}_3yr"
        va_mask = val_df[y_col].notna().to_numpy()
        te_mask = test_df[y_col].notna().to_numpy()
        y_va = val_df.loc[va_mask, y_col].astype(int).to_numpy()
        y_te = test_df.loc[te_mask, y_col].astype(int).to_numpy()

        for m_name, p_bundle in preds_dict.items():
            # 3-yr CIF = bin index 2; for composite CVD combine independent cause probabilities 1 - prod(1 - p_k)
            if len(cause_indices) == 1:
                raw_va = p_bundle["val_cif"][va_mask, 2, cause_indices[0]]
                raw_te = p_bundle["test_cif"][te_mask, 2, cause_indices[0]]
            else:
                raw_va = 1.0 - np.prod(1.0 - p_bundle["val_cif"][va_mask, 2, :][:, cause_indices], axis=1)
                raw_te = 1.0 - np.prod(1.0 - p_bundle["test_cif"][te_mask, 2, :][:, cause_indices], axis=1)

            cal_te = platt_recalibrate(raw_va, y_va, raw_te)
            auroc = float(roc_auc_score(y_te, cal_te))
            auprc = float(average_precision_score(y_te, cal_te))
            brier = float(brier_score_loss(y_te, cal_te))
            cal_slope, cal_int = calibration_slope_intercept(y_te, cal_te)

            rows.append(
                {
                    "endpoint": ep_label,
                    "model": m_name,
                    "test_n": safe_count(len(y_te)),
                    "test_events": safe_count(int(y_te.sum())),
                    "auroc": round(auroc, 4),
                    "auprc": round(auprc, 4),
                    "brier": round(brier, 4),
                    "cal_slope": round(cal_slope, 3),
                    "cal_intercept": round(cal_int, 3),
                }
            )
    return pd.DataFrame(rows)


def analyze_population_coupling(bundle: dict, test_coupling: np.ndarray) -> pd.DataFrame:
    """
    Population-level dynamic inter-organ coupling across ALL held-out test patients
    (N=10,521), stratified by baseline CKD (<60 vs >=60 mL/min/1.73m2).
    """
    test_df = bundle["pdf"][bundle["pdf"]["split"] == "test"].reset_index(drop=True)
    # Average coupling at landmark quarter (t = -1) across CKD vs Non-CKD
    egfr = test_df["last_egfr_2021"].to_numpy(float)
    ckd_mask = egfr < 60.0
    non_ckd_mask = egfr >= 60.0

    # alpha[b, t, target_i, source_j] -> transpose so rows = Source, cols = Target
    mean_all = test_coupling[:, -1, :, :].mean(axis=0).T
    mean_ckd = test_coupling[ckd_mask, -1, :, :].mean(axis=0).T
    mean_non_ckd = test_coupling[non_ckd_mask, -1, :, :].mean(axis=0).T

    # Save 300-DPI comparative heatmap (CKD vs Non-CKD shift)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    labels = [o.capitalize() for o in ORGAN_NAMES]
    sns.heatmap(
        pd.DataFrame(mean_all, index=labels, columns=labels),
        annot=True, fmt=".3f", cmap="Blues", vmin=0.0, vmax=0.6, ax=axes[0]
    )
    axes[0].set_title(f"Population Inter-Organ Coupling\n(All Test N={len(test_df):,}; Source -> Target)", fontweight="bold")

    diff_df = pd.DataFrame(mean_ckd - mean_non_ckd, index=labels, columns=labels)
    sns.heatmap(
        diff_df, annot=True, fmt="+.3f", cmap="RdBu_r", center=0.0, ax=axes[1]
    )
    axes[1].set_title(f"Coupling Shift in Baseline CKD (<60 vs >=60)\n(CKD N={int(ckd_mask.sum()):,} vs Non-CKD N={int(non_ckd_mask.sum()):,})", fontweight="bold")
    plt.tight_layout()
    plt.savefig(OUT_DIR / "aim2_population_organ_coupling.png", dpi=300)
    plt.close()

    rows = []
    for i, src in enumerate(ORGAN_NAMES):
        for j, dst in enumerate(ORGAN_NAMES):
            if i != j:
                rows.append(
                    {
                        "source_organ": src,
                        "target_organ": dst,
                        "mean_coupling_all": round(float(mean_all[i, j]), 4),
                        "mean_coupling_ckd": round(float(mean_ckd[i, j]), 4),
                        "mean_coupling_non_ckd": round(float(mean_non_ckd[i, j]), 4),
                        "delta_ckd_minus_non_ckd": round(float(mean_ckd[i, j] - mean_non_ckd[i, j]), 4),
                    }
                )
    return pd.DataFrame(rows)


def run_fitbit_multimodal_extension() -> pd.DataFrame:
    """
    Evaluate incremental predictive value of pre-landmark Fitbit wearable
    autonomic & sleep architecture features on the N=2,301 Fitbit sub-cohort
    using 5-fold stratified cross-validation (DSD-safe, masks endpoints <20 events).
    """
    fb_path = RAW_DIR / "fitbit_pre_landmark.parquet"
    if not fb_path.exists():
        return pd.DataFrame()

    tab = pl.read_parquet(PROC_DIR / "landmark_tabular_features.parquet")
    fb = pl.read_parquet(fb_path)
    df = tab.join(fb, on="person_id", how="inner").to_pandas()
    df["sex_male"] = (df["sex_at_birth"].fillna("").str.lower() == "male").astype(float)

    # Composite any-TOD 3-yr incident event (maximizes statistical power in N=2,301)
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
    fitbit_cols = [
        "fb_steps_mean_1yr", "fb_steps_sd_1yr", "fb_sedentary_min_mean_1yr",
        "fb_mvpa_min_mean_1yr", "fb_min_hr_mean_1yr", "fb_min_hr_sd_1yr",
        "fb_cardio_zone_min_1yr", "fb_hr_per_kstep_1yr",
        "fb_sleep_min_mean_1yr", "fb_sleep_min_sd_1yr",
        "fb_sleep_efficiency_1yr", "fb_restorative_sleep_pct_1yr",
    ]
    ehr_cols = [c for c in ehr_cols if c in df.columns]
    fitbit_cols = [c for c in fitbit_cols if c in df.columns]

    from sklearn.model_selection import StratifiedKFold

    rows = []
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
        oof_ehr = np.zeros(len(sub))
        oof_mm = np.zeros(len(sub))

        for tr_i, va_i in skf.split(sub, y):
            for feat_set, oof_arr in [(ehr_cols, oof_ehr), (ehr_cols + fitbit_cols, oof_mm)]:
                clf = lgb.LGBMClassifier(
                    n_estimators=200, learning_rate=0.03, num_leaves=15,
                    min_child_samples=30, subsample=0.8, colsample_bytree=0.8,
                    reg_lambda=5.0, random_state=42, verbose=-1
                )
                clf.fit(sub.iloc[tr_i][feat_set], y[tr_i])
                oof_arr[va_i] = clf.predict_proba(sub.iloc[va_i][feat_set])[:, 1]

        auc_ehr = float(roc_auc_score(y, oof_ehr))
        auc_mm = float(roc_auc_score(y, oof_mm))
        rows.append(
            {
                "endpoint": label,
                "fitbit_eval_n": len(sub),
                "events": n_ev,
                "ehr_only_auroc": round(auc_ehr, 4),
                "ehr_plus_fitbit_auroc": round(auc_mm, 4),
                "delta_fitbit_auroc": round(auc_mm - auc_ehr, 4),
                "ehr_only_auprc": round(float(average_precision_score(y, oof_ehr)), 4),
                "ehr_plus_fitbit_auprc": round(float(average_precision_score(y, oof_mm)), 4),
            }
        )
    return pd.DataFrame(rows)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    bundle = prepare_tensors()

    # 1. Ablation A: Uncoupled Continuous-Time Multi-Organ ODE
    _, preds_uncoupled, _ = train_and_evaluate_variant(
        bundle, use_coupling=False, tag="ode_twin_uncoupled", epochs=18
    )

    # 2. Full Model: Coupled Continuous-Time Multi-Organ Digital Twin
    _, preds_coupled, test_coupling = train_and_evaluate_variant(
        bundle, use_coupling=True, tag="ode_twin_coupled", epochs=18
    )

    df_eval = evaluate_3yr_predictions(
        bundle,
        {
            "Uncoupled Multi-Organ ODE": preds_uncoupled,
            "Coupled Multi-Organ ODE Twin": preds_coupled,
        },
    )
    df_eval.to_csv(OUT_DIR / "table_aim2_ode_ablation.csv", index=False)

    df_coupling = analyze_population_coupling(bundle, test_coupling)
    df_coupling.to_csv(OUT_DIR / "table_aim2_population_coupling.csv", index=False)

    df_fitbit = run_fitbit_multimodal_extension()
    if len(df_fitbit) > 0:
        df_fitbit.to_csv(OUT_DIR / "table_aim2_fitbit_multimodal.csv", index=False)

    print("\n=== AIM 2 TABLE 1: Continuous-Time Multi-Organ ODE Ablation (Locked Test Split) ===")
    print(df_eval.to_string(index=False))

    print("\n=== AIM 2 TABLE 2: Population-Level Dynamic Inter-Organ Coupling (Test N=10,521) ===")
    print(df_coupling.to_string(index=False))

    if len(df_fitbit) > 0:
        print("\n=== AIM 2 TABLE 3: Multimodal EHR + Fitbit Autonomic Extension (5-Fold CV) ===")
        print(df_fitbit.to_string(index=False))

    print(f"\nAll Aim 2 checkpoints, tables, and figures saved to `{OUT_DIR}/`.")


if __name__ == "__main__":
    main()
