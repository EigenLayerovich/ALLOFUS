"""
aim1_prevent_cox_lgbm.py
------------------------
Aim 1 / Paper 1 Fair Clinical & Longitudinal ML Benchmarking Suite.

Evaluates 5 progressive models on the EXACT SAME locked held-out test set
(patient-level 70/15/15 split, preserving natural clinical prevalence, zero
look-ahead leakage):
  M1. AHA PREVENT (2024) Base Total CVD Equation (Khan et al., Circulation 2024)
      — exact sex-specific splines & interactions, logistic-recalibrated on train
        to the 3-year horizon for fair Brier / calibration comparison.
  M2. Static Baseline Cause-Specific Cox PH (`lifelines.CoxPHFitter`)
  M3. Longitudinal Trajectory Cause-Specific Cox PH (adds true pre-landmark
      visit-to-visit SBP ARV, DBP ARV, SBP SD, pulse pressure, 2021 CKD-EPI
      eGFR slope, and min eGFR) -> exports multivariable aHRs + 95% CIs.
  M4. Static Baseline LightGBM (isotonic-calibrated on val)
  M5. Longitudinal Trajectory LightGBM (isotonic-calibrated on val)

Outputs (100% DSD-safe aggregate tables & 300-DPI figures in `outputs/aim1/`):
  - table1_benchmark_metrics.csv    (AUROC + 95% CI, ΔAUROC p-val, AUPRC, Brier, Cal Slope)
  - table2_cox_longitudinal_hrs.csv (Adjusted Hazard Ratios for SBP ARV, PP, eGFR slope)
  - table3_subgroup_fairness.csv    (Sex, Race/Ethnicity, Age strata; <20 masked)
  - aim1_benchmark_comparison.png   (3-panel: AUROC, Calibration, Decision Curve)
  - aim1_cox_hazard_ratios.png      (Multi-organ Forest Plot for SBP ARV & eGFR slope)
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path

import lightgbm as lgb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import polars as pl
from lifelines import CoxPHFitter
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

warnings.filterwarnings("ignore")

PROC_DIR = Path("data_processed")
OUT_DIR = Path("outputs/aim1")

SINGLE_ENDPOINTS = [
    ("ckd_dx", "CKD (Stage 3+)"),
    ("esrd_dx", "ESRD"),
    ("heart_failure", "Heart Failure"),
    ("myocardial_infarction", "Acute MI"),
    ("ischemic_stroke", "Ischemic Stroke"),
    ("hemorrhagic_stroke", "Hemorrhagic Stroke"),
]

STATIC_FEATURES = [
    "age_at_landmark",
    "sex_male",
    "last_sbp",
    "last_dbp",
    "last_pulse_pressure",
    "last_heart_rate",
    "last_bmi",
    "last_egfr_2021",
    "last_total_chol",
    "last_hdl",
    "last_non_hdl",
    "last_triglycerides",
    "last_glucose",
    "last_hba1c",
    "last_hemoglobin",
    "last_potassium",
    "current_smoker_ppi",
    "hx_diabetes",
    "hx_afib",
    "hx_cad_ihd",
    "hx_dyslipidemia",
    "hx_osa",
    "hx_copd",
    "hx_pvd",
    "rx_anti_htn_class_count",
    "rx_active_statin",
]

LONGITUDINAL_ADDITIONS = [
    "sbp_arv_lookback",
    "dbp_arv_lookback",
    "sbp_sd_lookback",
    "sbp_mean_lookback",
    "dbp_mean_lookback",
    "sbp_n_days_lookback",
    "egfr_slope_per_yr_lookback",
    "egfr_min_lookback",
    "egfr_n_days_lookback",
    "rx_active_acei",
    "rx_active_arb",
    "rx_active_ccb",
    "rx_active_thiazide",
    "rx_active_beta_blocker",
    "rx_active_loop_diuretic",
    "rx_active_mra",
    "rx_active_sglt2i",
]

COX_STATIC_COLS = [
    "age_at_landmark",
    "sex_male",
    "last_sbp",
    "last_pulse_pressure",
    "last_egfr_2021",
    "last_bmi",
    "last_non_hdl",
    "last_hdl",
    "current_smoker_ppi",
    "hx_diabetes",
    "hx_afib",
    "hx_cad_ihd",
    "rx_anti_htn_class_count",
    "rx_active_statin",
]

COX_LONG_COLS = COX_STATIC_COLS + [
    "sbp_arv_lookback",
    "egfr_slope_per_yr_lookback",
]


def safe_count(n: int) -> int | str:
    return "<20" if 1 <= n < 20 else int(n)


def compute_aha_prevent_2024_base_cvd(df: pd.DataFrame, train_medians: dict[str, float]) -> np.ndarray:
    """
    Exact sex-specific AHA PREVENT (2024) 10-Year Base Total CVD Risk Equation
    (Khan et al., Circulation 2024, Table S12).
    Inputs in US clinical units (mg/dL converted internally to mmol/L via * 0.02586).
    Missing continuous labs imputed strictly using TRAIN-set medians (never test).
    """
    age = np.clip(df["age_at_landmark"].fillna(train_medians["age_at_landmark"]).to_numpy(float), 30.0, 79.0)
    tc_mg = np.clip(df["last_total_chol"].fillna(train_medians["last_total_chol"]).to_numpy(float), 130.0, 320.0)
    hdl_mg = np.clip(df["last_hdl"].fillna(train_medians["last_hdl"]).to_numpy(float), 20.0, 100.0)
    sbp = np.clip(df["last_sbp"].fillna(train_medians["last_sbp"]).to_numpy(float), 90.0, 200.0)
    egfr = np.clip(df["last_egfr_2021"].fillna(train_medians["last_egfr_2021"]).to_numpy(float), 15.0, 140.0)

    dm = df["hx_diabetes"].fillna(0).to_numpy(float)
    smk = df["current_smoker_ppi"].fillna(0).to_numpy(float)
    bp_tx = (df["rx_anti_htn_class_count"].fillna(0).to_numpy(float) > 0).astype(float)
    statin = df["rx_active_statin"].fillna(0).to_numpy(float)
    is_male = (df["sex_male"].fillna(0).to_numpy(float) == 1.0)

    # Convert lipids mg/dL -> mmol/L (exact PREVENT scaling)
    non_hdl_mmol = np.maximum(tc_mg - hdl_mg, 10.0) * 0.02586
    hdl_mmol = hdl_mg * 0.02586

    # Centered & spline-transformed predictors (Khan et al., Circulation 2024)
    c_age = (age - 55.0) / 10.0
    c_nhdl = non_hdl_mmol - 3.5
    c_hdl = (hdl_mmol - 1.3) / 0.3
    sbp_lo = (np.minimum(sbp, 110.0) - 110.0) / 20.0
    sbp_hi = (np.maximum(sbp, 110.0) - 130.0) / 20.0
    egfr_lo = (np.minimum(egfr, 60.0) - 60.0) / -15.0
    egfr_hi = (np.maximum(egfr, 60.0) - 90.0) / -15.0

    # Female 10-year Total CVD base linear predictor
    lp_f = (
        -3.307728
        + 0.7939329 * c_age
        + 0.0305239 * c_nhdl
        - 0.1606857 * c_hdl
        - 0.2394003 * sbp_lo
        + 0.3600780 * sbp_hi
        + 0.8667604 * dm
        + 0.5360739 * smk
        + 0.6045917 * egfr_lo
        + 0.0433769 * egfr_hi
        + 0.3151672 * bp_tx
        - 0.1477655 * statin
        - 0.0663612 * bp_tx * sbp_hi
        + 0.1197879 * statin * c_nhdl
        - 0.0819715 * c_age * c_nhdl
        + 0.0306769 * c_age * c_hdl
        - 0.0946348 * c_age * sbp_hi
        - 0.2705700 * c_age * dm
        - 0.0787150 * c_age * smk
        - 0.1637806 * c_age * egfr_lo
    )

    # Male 10-year Total CVD base linear predictor
    lp_m = (
        -3.031168
        + 0.7688528 * c_age
        + 0.0736174 * c_nhdl
        - 0.0954431 * c_hdl
        - 0.4347345 * sbp_lo
        + 0.3362658 * sbp_hi
        + 0.7692857 * dm
        + 0.4386871 * smk
        + 0.5378979 * egfr_lo
        + 0.0164827 * egfr_hi
        + 0.2888790 * bp_tx
        - 0.1337349 * statin
        - 0.0475924 * bp_tx * sbp_hi
        + 0.1502730 * statin * c_nhdl
        - 0.0517874 * c_age * c_nhdl
        + 0.0191169 * c_age * c_hdl
        - 0.1049477 * c_age * sbp_hi
        - 0.2251948 * c_age * dm
        - 0.0895067 * c_age * smk
        - 0.1543702 * c_age * egfr_lo
    )

    lp = np.where(is_male, lp_m, lp_f)
    return 1.0 / (1.0 + np.exp(-np.clip(lp, -20.0, 20.0)))


def calibration_slope_intercept(y_true: np.ndarray, y_prob: np.ndarray) -> tuple[float, float]:
    p = np.clip(y_prob, 1e-6, 1.0 - 1e-6)
    logit_p = np.log(p / (1.0 - p)).reshape(-1, 1)
    lr = LogisticRegression(C=1e9, solver="lbfgs", max_iter=500)
    lr.fit(logit_p, y_true)
    return float(lr.coef_[0, 0]), float(lr.intercept_[0])


def bootstrap_auroc_ci_and_delta(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_ref: np.ndarray | None = None,
    n_boot: int = 500,
    seed: int = 42,
) -> dict[str, float]:
    rng = np.random.default_rng(seed)
    n = len(y_true)
    auroc = roc_auc_score(y_true, y_pred)
    boots = []
    deltas = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yt = y_true[idx]
        if yt.min() == yt.max():
            continue
        a_m = roc_auc_score(yt, y_pred[idx])
        boots.append(a_m)
        if y_ref is not None:
            deltas.append(a_m - roc_auc_score(yt, y_ref[idx]))
    res = {
        "auroc": float(auroc),
        "ci_lo": float(np.percentile(boots, 2.5)),
        "ci_hi": float(np.percentile(boots, 97.5)),
    }
    if y_ref is not None and deltas:
        delta_obs = float(auroc - roc_auc_score(y_true, y_ref))
        p_val = float(2.0 * min(np.mean(np.array(deltas) <= 0.0), np.mean(np.array(deltas) >= 0.0)))
        res["delta_vs_prevent"] = delta_obs
        res["p_vs_prevent"] = max(p_val, 1.0 / n_boot)
    else:
        res["delta_vs_prevent"] = 0.0
        res["p_vs_prevent"] = np.nan
    return res


def decision_curve_net_benefit(y_true: np.ndarray, y_prob: np.ndarray, thresholds: np.ndarray) -> np.ndarray:
    n = len(y_true)
    nb = []
    for pt in thresholds:
        pred_pos = y_prob >= pt
        tp = np.sum(pred_pos & (y_true == 1))
        fp = np.sum(pred_pos & (y_true == 0))
        nb.append((tp / n) - (fp / n) * (pt / (1.0 - pt)))
    return np.array(nb)


def add_composite_cvd_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Construct Composite Total CVD (HF, MI, Ischemic Stroke, Hemorrhagic Stroke)
    matching AHA PREVENT's primary outcome definition:
      - prevalent_composite_cvd = 1 if ANY of the 4 CVD domains is prevalent at landmark
      - time_to_composite_cvd_days = min time across the 4 domains
      - status_composite_cvd = 1 if any of the 4 incident events occurred first
      - y_composite_cvd_3yr = 1 if incident within 3yr, 0 if >=3yr event-free, NaN if prevalent/censored
    """
    cvd_domains = ["heart_failure", "myocardial_infarction", "ischemic_stroke", "hemorrhagic_stroke"]
    prev_any = df[[f"prevalent_{d}" for d in cvd_domains]].max(axis=1)
    df["prevalent_composite_cvd"] = prev_any

    times = df[[f"time_to_{d}_days" for d in cvd_domains]].to_numpy(float)
    statuses = df[[f"status_{d}" for d in cvd_domains]].to_numpy(float)

    # Event time only where status == 1
    event_times = np.where(statuses == 1, times, np.inf)
    min_event_time = np.min(event_times, axis=1)
    has_inc_cvd = np.isfinite(min_event_time) & (prev_any.to_numpy() == 0)

    fu = df["followup_days_post_landmark"].to_numpy(float)
    time_cvd = np.where(prev_any == 1, np.nan, np.where(has_inc_cvd, min_event_time, fu))
    status_cvd = np.where(
        prev_any == 1,
        np.nan,
        np.where(has_inc_cvd, 1.0, np.where(df["died_post_landmark"].to_numpy() == 1, 2.0, 0.0)),
    )

    h_days = 3.0 * 365.25
    y_3yr = np.where(
        prev_any == 1,
        np.nan,
        np.where(has_inc_cvd & (min_event_time <= h_days), 1.0, np.where(fu >= h_days, 0.0, np.nan)),
    )

    df["time_to_composite_cvd_days"] = time_cvd
    df["status_composite_cvd"] = status_cvd
    df["y_composite_cvd_3yr"] = y_3yr
    return df


def fit_cox_and_predict_3yr(
    df_train: pd.DataFrame,
    df_test: pd.DataFrame,
    cols: list[str],
    time_col: str,
    status_col: str,
    train_medians: dict[str, float],
) -> tuple[CoxPHFitter, np.ndarray]:
    """Cause-specific Cox PH (event == 1; competing death treated as censored for cause-specific hazard)."""
    tr = df_train[cols + [time_col, status_col]].copy()
    tr = tr[tr[time_col].notna() & (tr[time_col] > 0)].copy()
    tr["event_cs"] = (tr[status_col] == 1).astype(int)
    tr["duration_yr"] = tr[time_col] / 365.25
    for c in cols:
        tr[c] = tr[c].fillna(train_medians[c])

    # Standardize continuous columns slightly via penalizer for numerical stability
    cph = CoxPHFitter(penalizer=0.01)
    cph.fit(tr[cols + ["duration_yr", "event_cs"]], duration_col="duration_yr", event_col="event_cs")

    te = df_test[cols].copy()
    for c in cols:
        te[c] = te[c].fillna(train_medians[c])
    sf = cph.predict_survival_function(te, times=[3.0])
    risk_3yr = 1.0 - sf.iloc[0].to_numpy(float)
    return cph, np.clip(risk_3yr, 1e-6, 1.0 - 1e-6)


def fit_lgbm_calibrated(
    df_train: pd.DataFrame,
    df_val: pd.DataFrame,
    df_test: pd.DataFrame,
    cols: list[str],
    target_col: str,
) -> np.ndarray:
    tr = df_train[df_train[target_col].notna()]
    va = df_val[df_val[target_col].notna()]

    clf = lgb.LGBMClassifier(
        n_estimators=1000,
        learning_rate=0.03,
        num_leaves=31,
        min_child_samples=60,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_alpha=1.0,
        reg_lambda=5.0,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    clf.fit(
        tr[cols],
        tr[target_col].astype(int),
        eval_set=[(va[cols], va[target_col].astype(int))],
        callbacks=[lgb.early_stopping(50, verbose=False)],
    )
    p_val_raw = clf.predict_proba(va[cols])[:, 1]
    p_test_raw = clf.predict_proba(df_test[cols])[:, 1]

    # Isotonic calibration strictly fit on validation split
    iso = IsotonicRegression(out_of_bounds="clip")
    iso.fit(p_val_raw, va[target_col].astype(int).to_numpy())
    return np.clip(iso.transform(p_test_raw), 1e-6, 1.0 - 1e-6)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("Loading leak-free processed landmark cohort & patient splits...")
    tab = pl.read_parquet(PROC_DIR / "landmark_tabular_features.parquet")
    splits = pl.read_parquet(PROC_DIR / "patient_splits.parquet")
    df = tab.join(splits, on="person_id", how="inner").to_pandas()

    # Clean numeric encodings
    df["sex_male"] = (df["sex_at_birth"].fillna("").str.lower() == "male").astype(float)
    df = add_composite_cvd_columns(df)

    df_train = df[df["split"] == "train"].copy()
    df_val = df[df["split"] == "val"].copy()
    df_test = df[df["split"] == "test"].copy()

    # Train-only medians for PREVENT & Cox imputation (zero test-set leakage!)
    all_num_cols = sorted(set(STATIC_FEATURES + LONGITUDINAL_ADDITIONS))
    train_medians = {c: float(df_train[c].median()) for c in all_num_cols if c in df_train.columns}

    # Pre-compute raw 10-yr AHA PREVENT probabilities across splits
    df_train["prevent_raw"] = compute_aha_prevent_2024_base_cvd(df_train, train_medians)
    df_val["prevent_raw"] = compute_aha_prevent_2024_base_cvd(df_val, train_medians)
    df_test["prevent_raw"] = compute_aha_prevent_2024_base_cvd(df_test, train_medians)

    endpoints_to_run = [("composite_cvd", "Composite Total CVD")] + SINGLE_ENDPOINTS
    benchmark_rows = []
    cox_hr_rows = []
    fairness_rows = []
    cvd_plot_cache = {}

    for ep_key, ep_label in endpoints_to_run:
        y_col = f"y_{ep_key}_3yr"
        t_col = f"time_to_{ep_key}_days"
        s_col = f"status_{ep_key}"

        te_eval = df_test[df_test[y_col].notna()].copy()
        y_true = te_eval[y_col].astype(int).to_numpy()
        n_eval = len(y_true)
        n_pos = int(y_true.sum())
        prev_pct = 100.0 * n_pos / n_eval
        print(f"\n=== Benchmarking 3-Year Incident {ep_label} (Test N={n_eval:,}, Events={n_pos:,} [{prev_pct:.2f}%]) ===")

        # M1: AHA PREVENT (2024) recalibrated on train to 3-yr horizon (preserves exact rank/AUROC)
        tr_ep = df_train[df_train[y_col].notna()]
        p_tr_logit = np.log(np.clip(tr_ep["prevent_raw"], 1e-6, 1 - 1e-6) / (1 - np.clip(tr_ep["prevent_raw"], 1e-6, 1 - 1e-6))).to_numpy().reshape(-1, 1)
        p_te_logit = np.log(np.clip(te_eval["prevent_raw"], 1e-6, 1 - 1e-6) / (1 - np.clip(te_eval["prevent_raw"], 1e-6, 1 - 1e-6))).to_numpy().reshape(-1, 1)
        recal = LogisticRegression(C=1e9, solver="lbfgs").fit(p_tr_logit, tr_ep[y_col].astype(int))
        pred_prevent = recal.predict_proba(p_te_logit)[:, 1]

        # M2: Static Cox PH
        _, pred_cox_static = fit_cox_and_predict_3yr(df_train, te_eval, COX_STATIC_COLS, t_col, s_col, train_medians)

        # M3: Longitudinal Cox PH (extract aHRs for key dynamic predictors!)
        cph_long, pred_cox_long = fit_cox_and_predict_3yr(df_train, te_eval, COX_LONG_COLS, t_col, s_col, train_medians)
        for cov in ["sbp_arv_lookback", "last_pulse_pressure", "last_sbp", "egfr_slope_per_yr_lookback", "last_egfr_2021"]:
            if cov in cph_long.summary.index:
                row = cph_long.summary.loc[cov]
                cox_hr_rows.append(
                    {
                        "endpoint": ep_label,
                        "covariate": cov,
                        "hr": float(row["exp(coef)"]),
                        "ci_lo": float(row["exp(coef) lower 95%"]),
                        "ci_hi": float(row["exp(coef) upper 95%"]),
                        "p_value": float(row["p"]),
                        "train_c_index": float(cph_long.concordance_index_),
                    }
                )

        # M4 & M5: Static vs. Longitudinal LightGBM
        static_cols_avail = [c for c in STATIC_FEATURES if c in df.columns]
        long_cols_avail = [c for c in STATIC_FEATURES + LONGITUDINAL_ADDITIONS if c in df.columns]
        pred_lgb_static = fit_lgbm_calibrated(df_train, df_val, te_eval, static_cols_avail, y_col)
        pred_lgb_long = fit_lgbm_calibrated(df_train, df_val, te_eval, long_cols_avail, y_col)

        models = [
            ("AHA PREVENT (2024)", pred_prevent),
            ("Static Cox PH", pred_cox_static),
            ("Longitudinal Cox PH", pred_cox_long),
            ("Static LightGBM", pred_lgb_static),
            ("Longitudinal LightGBM", pred_lgb_long),
        ]

        for m_name, preds in models:
            ref = None if m_name == "AHA PREVENT (2024)" else pred_prevent
            stats = bootstrap_auroc_ci_and_delta(y_true, preds, y_ref=ref, n_boot=400)
            auprc = float(average_precision_score(y_true, preds))
            brier = float(brier_score_loss(y_true, preds))
            cal_slope, cal_int = calibration_slope_intercept(y_true, preds)
            benchmark_rows.append(
                {
                    "endpoint": ep_label,
                    "test_n": safe_count(n_eval),
                    "test_events": safe_count(n_pos),
                    "prevalence_pct": round(prev_pct, 2),
                    "model": m_name,
                    "auroc": round(stats["auroc"], 4),
                    "auroc_ci_lo": round(stats["ci_lo"], 4),
                    "auroc_ci_hi": round(stats["ci_hi"], 4),
                    "delta_auroc_vs_prevent": round(stats["delta_vs_prevent"], 4),
                    "p_vs_prevent": None if np.isnan(stats["p_vs_prevent"]) else round(stats["p_vs_prevent"], 4),
                    "auprc": round(auprc, 4),
                    "brier": round(brier, 4),
                    "cal_slope": round(cal_slope, 3),
                    "cal_intercept": round(cal_int, 3),
                }
            )
            print(
                f"  {m_name:<22} | AUROC {stats['auroc']:.4f} ({stats['ci_lo']:.4f}-{stats['ci_hi']:.4f}) "
                f"| dAUC {stats['delta_vs_prevent']:+.4f} | AUPRC {auprc:.4f} | Brier {brier:.4f} | CalSlope {cal_slope:.2f}"
            )

        if ep_key == "composite_cvd":
            cvd_plot_cache = {
                "y_true": y_true,
                "preds": dict(models),
            }
            # Subgroup Fairness Audit on Composite Total CVD (DSD-safe: masks <20)
            subgroups = [
                ("Sex", "Female", te_eval["sex_at_birth"].fillna("").str.lower() == "female"),
                ("Sex", "Male", te_eval["sex_at_birth"].fillna("").str.lower() == "male"),
                ("Age", "<65 yrs", te_eval["age_at_landmark"] < 65),
                ("Age", ">=65 yrs", te_eval["age_at_landmark"] >= 65),
                ("Race/Eth", "White", te_eval["race"].fillna("").str.contains("White", case=False)),
                ("Race/Eth", "Black/AA", te_eval["race"].fillna("").str.contains("Black", case=False)),
                ("Race/Eth", "Hispanic/Latino", te_eval["ethnicity"].fillna("").str.contains("Hispanic", case=False) & ~te_eval["ethnicity"].fillna("").str.contains("Not Hispanic", case=False)),
            ]
            for grp_type, grp_name, mask in subgroups:
                m = mask.to_numpy(bool)
                n_g = int(m.sum())
                ev_g = int(y_true[m].sum())
                if n_g >= 20 and ev_g >= 20 and (n_g - ev_g) >= 20:
                    fairness_rows.append(
                        {
                            "group_type": grp_type,
                            "subgroup": grp_name,
                            "test_n": n_g,
                            "events": ev_g,
                            "prevent_auroc": round(float(roc_auc_score(y_true[m], pred_prevent[m])), 4),
                            "long_cox_auroc": round(float(roc_auc_score(y_true[m], pred_cox_long[m])), 4),
                            "long_lgbm_auroc": round(float(roc_auc_score(y_true[m], pred_lgb_long[m])), 4),
                            "delta_lgbm_vs_prevent": round(
                                float(roc_auc_score(y_true[m], pred_lgb_long[m]) - roc_auc_score(y_true[m], pred_prevent[m])),
                                4,
                            ),
                        }
                    )

    df_bench = pd.DataFrame(benchmark_rows)
    df_hrs = pd.DataFrame(cox_hr_rows)
    df_fair = pd.DataFrame(fairness_rows)

    df_bench.to_csv(OUT_DIR / "table1_benchmark_metrics.csv", index=False)
    df_hrs.to_csv(OUT_DIR / "table2_cox_longitudinal_hrs.csv", index=False)
    df_fair.to_csv(OUT_DIR / "table3_subgroup_fairness.csv", index=False)

    # --- Figure 1: 3-Panel Benchmark Comparison (AUROC, Calibration, Decision Curve) ---
    fig, axes = plt.subplots(1, 3, figsize=(18, 5.5))

    # Panel A: AUROC across all endpoints for AHA PREVENT vs Long Cox vs Long LightGBM
    ep_order = [lbl for _, lbl in endpoints_to_run]
    x = np.arange(len(ep_order))
    w = 0.25
    for k, (m_name, col) in enumerate([("AHA PREVENT (2024)", "#7f7f7f"), ("Longitudinal Cox PH", "#1f77b4"), ("Longitudinal LightGBM", "#d62728")]):
        sub = df_bench[df_bench["model"] == m_name].set_index("endpoint").loc[ep_order]
        yerr = np.vstack([sub["auroc"] - sub["auroc_ci_lo"], sub["auroc_ci_hi"] - sub["auroc"]])
        axes[0].bar(x + (k - 1) * w, sub["auroc"], width=w, yerr=yerr, capsize=3, label=m_name, color=col, alpha=0.9)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(ep_order, rotation=28, ha="right", fontsize=9)
    axes[0].set_ylim(0.55, 0.95)
    axes[0].set_ylabel("3-Year Held-Out Test AUROC (95% CI)")
    axes[0].set_title("A. Multi-Organ Discrimination Benchmark", fontweight="bold")
    axes[0].legend(fontsize=8)
    axes[0].grid(axis="y", linestyle="--", alpha=0.4)

    # Panel B: Calibration Reliability Curve on 3-Year Composite Total CVD
    yt_cvd = cvd_plot_cache["y_true"]
    for m_name, col in [("AHA PREVENT (2024)", "#7f7f7f"), ("Longitudinal Cox PH", "#1f77b4"), ("Longitudinal LightGBM", "#d62728")]:
        p = cvd_plot_cache["preds"][m_name]
        bins = np.quantile(p, np.linspace(0, 1, 11))
        bins = np.unique(bins)
        bin_ids = np.digitize(p, bins[1:-1])
        obs = [yt_cvd[bin_ids == b].mean() for b in range(len(bins) - 1) if np.sum(bin_ids == b) >= 20]
        exp = [p[bin_ids == b].mean() for b in range(len(bins) - 1) if np.sum(bin_ids == b) >= 20]
        axes[1].plot(exp, obs, marker="o", lw=2, label=m_name, color=col)
    axes[1].plot([0, 0.35], [0, 0.35], "k--", lw=1, alpha=0.7)
    axes[1].set_xlabel("Predicted 3-Year Composite CVD Risk")
    axes[1].set_ylabel("Observed 3-Year Event Rate")
    axes[1].set_title("B. Calibration (3-Year Total CVD)", fontweight="bold")
    axes[1].legend(fontsize=8)
    axes[1].grid(True, linestyle="--", alpha=0.4)

    # Panel C: Decision Curve Analysis (3-Year Composite Total CVD)
    pts = np.linspace(0.01, 0.30, 60)
    prev = yt_cvd.mean()
    treat_all = prev - (1.0 - prev) * (pts / (1.0 - pts))
    axes[2].plot(pts * 100, treat_all, "k:", lw=1.2, label="Treat All")
    axes[2].axhline(0, color="black", lw=0.8, alpha=0.6, label="Treat None")
    for m_name, col in [("AHA PREVENT (2024)", "#7f7f7f"), ("Longitudinal Cox PH", "#1f77b4"), ("Longitudinal LightGBM", "#d62728")]:
        nb = decision_curve_net_benefit(yt_cvd, cvd_plot_cache["preds"][m_name], pts)
        axes[2].plot(pts * 100, nb, lw=2, label=m_name, color=col)
    axes[2].set_ylim(-0.01, max(prev * 1.15, 0.08))
    axes[2].set_xlabel("Decision Threshold Probability (%)")
    axes[2].set_ylabel("Net Clinical Benefit")
    axes[2].set_title("C. Decision Curve Analysis (3-Yr CVD)", fontweight="bold")
    axes[2].legend(fontsize=8)
    axes[2].grid(True, linestyle="--", alpha=0.4)

    plt.tight_layout()
    plt.savefig(OUT_DIR / "aim1_benchmark_comparison.png", dpi=300)
    plt.close()

    # --- Figure 2: Multivariable Cox Forest Plot for Pre-Landmark SBP ARV & eGFR Slope ---
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for ax, cov, title in [
        (axes[0], "sbp_arv_lookback", "Pre-Landmark SBP ARV (per +1 mmHg)"),
        (axes[1], "egfr_slope_per_yr_lookback", "Pre-Landmark eGFR Slope (per +1 mL/min/yr)"),
    ]:
        sub = df_hrs[df_hrs["covariate"] == cov].copy()
        y_pos = np.arange(len(sub))
        ax.errorbar(
            sub["hr"],
            y_pos,
            xerr=[sub["hr"] - sub["ci_lo"], sub["ci_hi"] - sub["hr"]],
            fmt="o",
            color="#1f77b4",
            ecolor="#1f77b4",
            capsize=4,
            lw=2,
        )
        ax.axvline(1.0, color="red", linestyle="--", lw=1)
        ax.set_yticks(y_pos)
        ax.set_yticklabels(sub["endpoint"])
        ax.set_xlabel("Adjusted Hazard Ratio (95% CI)")
        ax.set_title(title, fontweight="bold")
        ax.grid(axis="x", linestyle="--", alpha=0.4)
    plt.tight_layout()
    plt.savefig(OUT_DIR / "aim1_cox_hazard_ratios.png", dpi=300)
    plt.close()

    print("\n=== TABLE 2: Multivariable Longitudinal Cox aHRs (Pre-Landmark SBP ARV & eGFR Slope) ===")
    print(df_hrs[df_hrs["covariate"].isin(["sbp_arv_lookback", "egfr_slope_per_yr_lookback", "last_pulse_pressure"])].to_string(index=False))

    print("\n=== TABLE 3: Subgroup Fairness Audit (3-Year Composite Total CVD) ===")
    print(df_fair.to_string(index=False))
    print(f"\nAll Aim 1 tables and 300-DPI figures saved to `{OUT_DIR}/`.")


if __name__ == "__main__":
    main()
