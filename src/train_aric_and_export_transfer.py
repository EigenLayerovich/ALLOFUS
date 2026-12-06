"""
train_aric_and_export_transfer.py
---------------------------------
Runs full independent replication of Aims 1, 2, and 3 on the harmonized
NHLBI ARIC Visit-4 landmark cohort AND exports a compact, zero-patient-data
transfer bundle (`outputs/aric_transfer/aric_common_core_ode_twin.pt` +
`aric_norm_stats.json`) for TRUE ZERO-SHOT EXTERNAL VALIDATION inside the
NIH All of Us Researcher Workbench (`ARIC -> All of Us`, N=70,134, zero AoU egress!).
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import torch
from lifelines import CoxPHFitter
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, TensorDataset

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from benchmarks.aim1_prevent_cox_lgbm import compute_aha_prevent_2024_base_cvd, calibration_slope_intercept
from models.multi_organ_ode_twin import ContinuousMultiOrganTwin, TwinConfig, discrete_survival_nll_loss

ARIC_DIR = Path("data_aric_local")
OUT_DIR = Path("outputs/aric_replication")
TRANSFER_DIR = Path("outputs/aric_transfer")

ARIC_ENDPOINTS = [
    ("composite_cvd", "Composite Total CVD"),
    ("heart_failure", "Heart Failure"),
    ("myocardial_infarction", "Acute MI"),
    ("ischemic_stroke", "Ischemic Stroke"),
    ("hemorrhagic_stroke", "Hemorrhagic Stroke"),
]

# Common clinical core shared identically between ARIC and All of Us
COMMON_ORGAN_COLS = {
    "vascular": ["sbp", "dbp"],
    "renal": ["creatinine", "egfr_2021"],
    "metabolic": ["glucose", "total_chol", "hdl", "ldl", "triglycerides", "bmi"],
    "autonomic": ["sbp"],  # Placeholder vascular-pulse input when HR absent in ARIC V1-V4
}
COMMON_DRUG_COLS = ["rx_anti_htn", "rx_statin"]
COMMON_DEMO_COLS = [
    "age_at_landmark",
    "sex_male",
    "race_black",
    "current_smoker_ppi",
    "hx_diabetes",
    "hx_afib",
    "hx_cad_ihd",
    "sbp_arv_lookback",
    "egfr_slope_clipped",
    "last_pulse_pressure",
]


def run_aric_aim1_replication(tab: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """5-fold CV replication of Aim 1 (AHA PREVENT vs Cox PH vs LightGBM) at 5-yr & 10-yr horizons."""
    print("\n=== ARIC Aim 1 Replication (5-Fold CV, 5-Year & 10-Year Adjudicated Outcomes) ===")
    static_cols = [
        "age_at_landmark", "sex_male", "race_black", "last_sbp", "last_dbp",
        "last_pulse_pressure", "last_egfr_2021", "last_bmi", "last_total_chol",
        "last_hdl", "last_non_hdl", "last_triglycerides", "last_glucose",
        "current_smoker_ppi", "hx_diabetes", "hx_afib", "hx_cad_ihd",
        "rx_anti_htn_class_count", "rx_active_statin",
    ]
    long_cols = static_cols + [
        "sbp_arv_lookback", "dbp_arv_lookback", "sbp_sd_lookback",
        "sbp_mean_lookback", "egfr_slope_per_yr_lookback", "egfr_min_lookback",
    ]
    cox_cols = [
        "age_at_landmark", "sex_male", "race_black", "last_sbp", "last_pulse_pressure",
        "last_egfr_2021", "last_bmi", "last_non_hdl", "last_hdl",
        "current_smoker_ppi", "hx_diabetes", "hx_afib", "hx_cad_ihd",
        "rx_anti_htn_class_count", "rx_active_statin",
        "sbp_arv_lookback", "egfr_slope_per_yr_lookback",
    ]

    bench_rows = []
    hr_rows = []

    for ep_key, ep_label in ARIC_ENDPOINTS:
        # Full-cohort multivariable Cox aHRs for SBP ARV & Pulse Pressure
        t_col, s_col = f"time_to_{ep_key}_days", f"status_{ep_key}"
        c_df = tab[(tab[f"prevalent_{ep_key}"] == 0) & tab[t_col].notna() & (tab[t_col] > 0)].copy()
        c_df["duration_yr"] = c_df[t_col] / 365.25
        c_df["event_cs"] = (c_df[s_col] == 1).astype(int)
        active_cox_cols = []
        for c in cox_cols:
            c_df[c] = c_df[c].fillna(c_df[c].median())
            if c_df[c].nunique() > 1 and c_df[c].std() > 1e-8:
                active_cox_cols.append(c)
        cph = CoxPHFitter(penalizer=0.05).fit(c_df[active_cox_cols + ["duration_yr", "event_cs"]], duration_col="duration_yr", event_col="event_cs")
        for cov in ["sbp_arv_lookback", "last_pulse_pressure", "egfr_slope_per_yr_lookback"]:
            r = cph.summary.loc[cov]
            hr_rows.append(
                {
                    "endpoint": ep_label,
                    "covariate": cov,
                    "hr": round(float(r["exp(coef)"]), 4),
                    "ci_lo": round(float(r["exp(coef) lower 95%"]), 4),
                    "ci_hi": round(float(r["exp(coef) upper 95%"]), 4),
                    "p_value": float(r["p"]),
                    "c_index": round(float(cph.concordance_index_), 4),
                }
            )

        # 5-fold CV benchmark at 5-year and 10-year adjudicated horizons
        for horizon in (5, 10):
            y_col = f"y_{ep_key}_{horizon}yr"
            sub = tab[tab[y_col].notna()].reset_index(drop=True)
            y = sub[y_col].astype(int).to_numpy()
            if len(sub) < 100 or y.sum() < 25:
                continue

            skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
            oof_prevent = np.zeros(len(sub))
            oof_lgb_st = np.zeros(len(sub))
            oof_lgb_ln = np.zeros(len(sub))

            for tr_i, va_i in skf.split(sub, y):
                tr_s, va_s = sub.iloc[tr_i], sub.iloc[va_i]
                meds = {c: float(tr_s[c].median()) for c in ["age_at_landmark", "last_total_chol", "last_hdl", "last_sbp", "last_egfr_2021"]}
                p_tr = compute_aha_prevent_2024_base_cvd(tr_s, meds)
                p_va = compute_aha_prevent_2024_base_cvd(va_s, meds)
                lr = LogisticRegression(C=1e9).fit(
                    np.log(np.clip(p_tr, 1e-6, 1 - 1e-6) / (1 - np.clip(p_tr, 1e-6, 1 - 1e-6))).reshape(-1, 1),
                    y[tr_i],
                )
                oof_prevent[va_i] = lr.predict_proba(
                    np.log(np.clip(p_va, 1e-6, 1 - 1e-6) / (1 - np.clip(p_va, 1e-6, 1 - 1e-6))).reshape(-1, 1)
                )[:, 1]

                for feat_set, oof_arr in [(static_cols, oof_lgb_st), (long_cols, oof_lgb_ln)]:
                    clf = lgb.LGBMClassifier(
                        n_estimators=250, learning_rate=0.03, num_leaves=15,
                        min_child_samples=40, subsample=0.8, colsample_bytree=0.8,
                        reg_lambda=5.0, random_state=42, verbose=-1,
                    )
                    clf.fit(tr_s[feat_set], y[tr_i])
                    oof_arr[va_i] = clf.predict_proba(va_s[feat_set])[:, 1]

            auc_p = roc_auc_score(y, oof_prevent)
            auc_s = roc_auc_score(y, oof_lgb_st)
            auc_l = roc_auc_score(y, oof_lgb_ln)
            for m_name, preds, auc_v in [
                ("AHA PREVENT (2024)", oof_prevent, auc_p),
                ("Static LightGBM", oof_lgb_st, auc_s),
                ("Longitudinal LightGBM", oof_lgb_ln, auc_l),
            ]:
                bench_rows.append(
                    {
                        "horizon_yr": horizon,
                        "endpoint": ep_label,
                        "eval_n": len(sub),
                        "events": int(y.sum()),
                        "prevalence_pct": round(100.0 * y.mean(), 2),
                        "model": m_name,
                        "auroc": round(float(auc_v), 4),
                        "delta_vs_prevent": round(float(auc_v - auc_p), 4),
                        "auprc": round(float(average_precision_score(y, preds)), 4),
                        "brier": round(float(brier_score_loss(y, preds)), 4),
                    }
                )
    return pd.DataFrame(bench_rows), pd.DataFrame(hr_rows)


def train_common_core_ode_on_aric(tab: pd.DataFrame, seq: pd.DataFrame) -> dict:
    """
    Train the Harmonized Common-Core Continuous-Time Coupled Multi-Organ ODE
    on ARIC Visits 1-4 (exact ~3-year dt_years) and export ONLY the compact
    weights + normalization stats for zero-shot evaluation in All of Us!
    """
    print("\n=== Training Common-Core Continuous-Time Multi-Organ ODE on ARIC (for ARIC -> AoU Transfer) ===")
    tab = tab.sort_values("person_id").reset_index(drop=True)
    seq = seq.sort_values(["person_id", "visit_idx"]).reset_index(drop=True)
    N = len(tab)
    T = 4
    assert len(seq) == N * T

    tab["race_black"] = tab["race"].str.contains("Black", case=False).astype(float)
    tab["egfr_slope_clipped"] = tab["egfr_slope_per_yr_lookback"].clip(-30.0, 30.0)

    # Fit normalizers on full ARIC cohort for transfer (and also record 5-fold internal ARIC CV)
    norm_stats = {"organ": {}, "demo": {}}
    organ_obs, organ_mask = {}, {}
    for o_name, cols in COMMON_ORGAN_COLS.items():
        norm_stats["organ"][o_name] = {}
        o_list, m_list = [], []
        for c in cols:
            raw = seq[c].to_numpy(dtype=np.float32).reshape(N, T)
            m = (~np.isnan(raw)).astype(np.float32)
            mu = float(np.nanmean(raw)) if np.any(m == 1) else 0.0
            sd = float(np.nanstd(raw)) if np.any(m == 1) else 1.0
            sd = sd if sd > 1e-6 else 1.0
            norm_stats["organ"][o_name][c] = {"mean": mu, "std": sd}
            o_list.append(np.where(m == 1.0, np.clip((raw - mu) / sd, -6.0, 6.0), 0.0))
            m_list.append(m)
        organ_obs[o_name] = np.stack(o_list, axis=-1).astype(np.float32)
        organ_mask[o_name] = np.stack(m_list, axis=-1).astype(np.float32)

    u_drugs = np.stack(
        [seq[c].fillna(0).to_numpy(dtype=np.float32).reshape(N, T) for c in COMMON_DRUG_COLS],
        axis=-1,
    )
    dt_years = seq["dt_years"].to_numpy(dtype=np.float32).reshape(N, T)

    demo_mat = np.zeros((N, len(COMMON_DEMO_COLS)), dtype=np.float32)
    for j, c in enumerate(COMMON_DEMO_COLS):
        vals = tab[c].to_numpy(dtype=np.float32)
        med = float(np.nanmedian(vals)) if np.any(~np.isnan(vals)) else 0.0
        filled = np.where(np.isnan(vals), med, vals)
        mu, sd = float(np.mean(filled)), float(np.std(filled))
        sd = sd if sd > 1e-6 else 1.0
        norm_stats["demo"][c] = {"median": med, "mean": mu, "std": sd}
        demo_mat[:, j] = np.clip((filled - mu) / sd, -6.0, 6.0)

    # 5 competing causes over 5 yearly bins (HF, MI, Ischemic Stroke, Hem. Stroke, Death)
    cause_keys = ["heart_failure", "myocardial_infarction", "ischemic_stroke", "hemorrhagic_stroke"]
    K = len(cause_keys) + 1
    num_bins = 5
    event_bin = np.zeros((N, K), dtype=np.int64)
    event_occ = np.zeros((N, K), dtype=np.float32)
    at_risk = np.zeros((N, K), dtype=np.float32)

    for k, ep in enumerate(cause_keys):
        prev = tab[f"prevalent_{ep}"].fillna(0).to_numpy(int)
        t_days = tab[f"time_to_{ep}_days"].fillna(0).to_numpy(float)
        st = tab[f"status_{ep}"].fillna(0).to_numpy(int)
        at_risk[:, k] = (prev == 0).astype(np.float32)
        event_bin[:, k] = np.clip(np.floor(np.maximum(t_days - 1.0, 0.0) / 365.25).astype(np.int64), 0, num_bins - 1)
        event_occ[:, k] = ((prev == 0) & (st == 1) & (t_days <= num_bins * 365.25)).astype(np.float32)

    fu = tab["followup_days_post_landmark"].fillna(1).to_numpy(float)
    died = tab["died_post_landmark"].fillna(0).to_numpy(int)
    at_risk[:, 4] = 1.0
    event_bin[:, 4] = np.clip(np.floor(np.maximum(fu - 1.0, 0.0) / 365.25).astype(np.int64), 0, num_bins - 1)
    event_occ[:, 4] = ((died == 1) & (fu <= num_bins * 365.25)).astype(np.float32)

    cfg = TwinConfig(
        organ_input_dims={o: len(cols) for o, cols in COMMON_ORGAN_COLS.items()},
        drug_dim=len(COMMON_DRUG_COLS),
        demo_dim=len(COMMON_DEMO_COLS),
        latent_dim=32,
        num_competing_events=K,
        num_time_bins=num_bins,
        rk4_substeps=2,
        use_organ_coupling=True,
    )

    # 80/20 internal validation split on ARIC to check convergence & prevent overfitting before transfer
    rng = np.random.default_rng(42)
    perm = rng.permutation(N)
    n_tr = int(0.8 * N)
    tr_idx, va_idx = perm[:n_tr], perm[n_tr:]

    def make_dl(idxs, shuffle):
        ts = [torch.from_numpy(organ_obs[o][idxs]) for o in ("vascular", "renal", "metabolic", "autonomic")] + [
            torch.from_numpy(organ_mask[o][idxs]) for o in ("vascular", "renal", "metabolic", "autonomic")
        ] + [
            torch.from_numpy(u_drugs[idxs]),
            torch.from_numpy(dt_years[idxs]),
            torch.from_numpy(demo_mat[idxs]),
            torch.from_numpy(event_bin[idxs]),
            torch.from_numpy(event_occ[idxs]),
            torch.from_numpy(at_risk[idxs]),
        ]
        return DataLoader(TensorDataset(*ts), batch_size=128, shuffle=shuffle)

    tr_dl = make_dl(tr_idx, True)
    va_dl = make_dl(va_idx, False)

    torch.manual_seed(42)
    model = ContinuousMultiOrganTwin(cfg)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-3)
    best_val, best_state = float("inf"), None

    for ep in range(1, 25):
        model.train()
        for batch in tr_dl:
            o_obs = {n: batch[i] for i, n in enumerate(("vascular", "renal", "metabolic", "autonomic"))}
            o_msk = {n: batch[4 + i] for i, n in enumerate(("vascular", "renal", "metabolic", "autonomic"))}
            opt.zero_grad()
            out = model(o_obs, o_msk, batch[8], batch[9], batch[10])
            loss = discrete_survival_nll_loss(out["hazard_logits"], batch[11], batch[12], batch[13])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()

        model.eval()
        va_loss, va_n = 0.0, 0
        with torch.no_grad():
            for batch in va_dl:
                o_obs = {n: batch[i] for i, n in enumerate(("vascular", "renal", "metabolic", "autonomic"))}
                o_msk = {n: batch[4 + i] for i, n in enumerate(("vascular", "renal", "metabolic", "autonomic"))}
                out = model(o_obs, o_msk, batch[8], batch[9], batch[10])
                l = discrete_survival_nll_loss(out["hazard_logits"], batch[11], batch[12], batch[13])
                va_loss += l.item() * len(batch[8])
                va_n += len(batch[8])
        vl = va_loss / va_n
        if vl < best_val:
            best_val = vl
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    model.load_state_dict(best_state)
    model.eval()

    # Evaluate internal ARIC 20% held-out 5-yr AUROC
    with torch.no_grad():
        cifs = []
        for batch in va_dl:
            o_obs = {n: batch[i] for i, n in enumerate(("vascular", "renal", "metabolic", "autonomic"))}
            o_msk = {n: batch[4 + i] for i, n in enumerate(("vascular", "renal", "metabolic", "autonomic"))}
            cifs.append(model(o_obs, o_msk, batch[8], batch[9], batch[10])["cif"].numpy())
        va_cif = np.concatenate(cifs, axis=0)

    va_tab = tab.iloc[va_idx].reset_index(drop=True)
    aric_ode_metrics = {}
    for k, ep in enumerate(cause_keys):
        m = va_tab[f"y_{ep}_5yr"].notna().to_numpy()
        y_t = va_tab.loc[m, f"y_{ep}_5yr"].astype(int).to_numpy()
        if y_t.sum() >= 10:
            aric_ode_metrics[ep] = round(float(roc_auc_score(y_t, va_cif[m, 4, k])), 4)
    # Composite CVD 5-yr
    m_cvd = va_tab["y_composite_cvd_5yr"].notna().to_numpy()
    p_cvd = 1.0 - np.prod(1.0 - va_cif[m_cvd, 4, :4], axis=1)
    aric_ode_metrics["composite_cvd_5yr"] = round(float(roc_auc_score(va_tab.loc[m_cvd, "y_composite_cvd_5yr"].astype(int), p_cvd)), 4)

    TRANSFER_DIR.mkdir(parents=True, exist_ok=True)
    torch.save(best_state, TRANSFER_DIR / "aric_common_core_ode_twin.pt")
    (TRANSFER_DIR / "aric_norm_stats.json").write_text(json.dumps(norm_stats, indent=2), encoding="utf-8")
    print(f"ARIC Internal Held-Out 5-Yr Common-Core ODE AUROCs: {aric_ode_metrics}")
    print(f"Exported zero-patient-data transfer weights -> `{TRANSFER_DIR}/`")
    return aric_ode_metrics


def run_aric_tte_replication(tab: pd.DataFrame) -> pd.DataFrame:
    """Replicate Aim 3 TTE-1 (Intensive <125 vs Standard 130-145 mmHg on Active Rx) on ARIC."""
    print("\n=== ARIC Aim 3 TTE-1 Replication (Overlap-Weighted, Active Rx) ===")
    elig = tab[
        (tab["rx_anti_htn_class_count"] >= 1)
        & (tab["last_sbp"] >= 100.0)
        & (
            (tab["sbp_mean_lookback"] < 125.0)
            | ((tab["sbp_mean_lookback"] >= 130.0) & (tab["sbp_mean_lookback"] <= 145.0))
        )
    ].copy()
    elig["treat_int"] = (elig["sbp_mean_lookback"] < 125.0).astype(int)
    elig["race_black"] = elig["race"].str.contains("Black", case=False).astype(float)

    confs = [
        "age_at_landmark", "sex_male", "race_black", "last_egfr_2021", "last_bmi",
        "last_total_chol", "last_hdl", "last_glucose", "current_smoker_ppi",
        "hx_diabetes", "hx_afib", "hx_cad_ihd", "rx_active_statin",
    ]
    X = elig[confs].copy()
    for c in confs:
        X[c] = X[c].fillna(X[c].median())
    ps = np.clip(
        LogisticRegression(C=1.0, max_iter=1000).fit(StandardScaler().fit_transform(X), elig["treat_int"]).predict_proba(StandardScaler().fit_transform(X))[:, 1],
        0.02, 0.98
    )
    t = elig["treat_int"].to_numpy()
    ow = np.where(t == 1, 1.0 - ps, ps)
    ow = np.where(t == 1, ow / ow[t == 1].mean(), ow / ow[t == 0].mean())
    elig["w_ow"] = ow

    rows = []
    for ep_key, ep_label in ARIC_ENDPOINTS + [("all_cause_death", "All-Cause Mortality")]:
        if ep_key == "all_cause_death":
            sub = elig[elig["followup_days_post_landmark"] > 0].copy()
            sub["duration_yr"] = sub["followup_days_post_landmark"] / 365.25
            sub["event_cs"] = sub["died_post_landmark"].astype(int)
        else:
            t_col, s_col = f"time_to_{ep_key}_days", f"status_{ep_key}"
            sub = elig[(elig[f"prevalent_{ep_key}"] == 0) & elig[t_col].notna() & (elig[t_col] > 0)].copy()
            sub["duration_yr"] = sub[t_col] / 365.25
            sub["event_cs"] = (sub[s_col] == 1).astype(int)

        if sub["event_cs"].sum() < 25:
            continue
        cph = CoxPHFitter().fit(
            sub[["treat_int", "duration_yr", "event_cs", "w_ow"]],
            duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True
        )
        r = cph.summary.loc["treat_int"]
        rows.append(
            {
                "endpoint": ep_label,
                "n_arm1": int((sub["treat_int"] == 1).sum()),
                "n_arm0": int((sub["treat_int"] == 0).sum()),
                "events": int(sub["event_cs"].sum()),
                "hr_overlap": round(float(r["exp(coef)"]), 3),
                "ci_lo": round(float(r["exp(coef) lower 95%"]), 3),
                "ci_hi": round(float(r["exp(coef) upper 95%"]), 3),
                "p_value": round(float(r["p"]), 4),
            }
        )
    return pd.DataFrame(rows)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tab = pd.read_parquet(ARIC_DIR / "aric_landmark_v4_tabular.parquet")
    seq = pd.read_parquet(ARIC_DIR / "aric_v1_v4_sequences.parquet")
    tab["race_black"] = tab["race"].str.contains("Black", case=False).astype(float)

    df_bench, df_hrs = run_aric_aim1_replication(tab)
    df_bench.to_csv(OUT_DIR / "aric_table1_benchmark.csv", index=False)
    df_hrs.to_csv(OUT_DIR / "aric_table2_cox_hrs.csv", index=False)

    ode_metrics = train_common_core_ode_on_aric(tab, seq)
    df_tte = run_aric_tte_replication(tab)
    df_tte.to_csv(OUT_DIR / "aric_table3_tte1_causal_hrs.csv", index=False)

    print("\n=== ARIC TABLE 1: 5-Year & 10-Year Adjudicated Benchmark ===")
    print(df_bench.to_string(index=False))
    print("\n=== ARIC TABLE 2: Multivariable Longitudinal Cox aHRs (Pre-V4 SBP ARV & PP) ===")
    print(df_hrs.to_string(index=False))
    print("\n=== ARIC TABLE 3: TTE-1 Overlap-Weighted Causal HRs (Active Rx <125 vs 130-145) ===")
    print(df_tte.to_string(index=False))


if __name__ == "__main__":
    main()
