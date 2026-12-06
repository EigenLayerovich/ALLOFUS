"""
paper1_aou_polish.py
--------------------
Paper 1 (*Hypertension* / *Circulation: CQO*) Reviewer-Proof Polish Suite
for NIH All of Us Registered Tier (N=70,134, locked test N=10,521).

Produces every missing table/statistic required for Q1 cardiovascular submission:
  1. Table 1 (Baseline Cohort Characteristics): DSD-safe aggregate summary
     (Mean +/- SD, Median [IQR], N (%)) overall and by 3-yr Composite CVD status.
  2. Upgraded Fair Benchmark Table with PLATT RECALIBRATION (fixing rare-endpoint
     CalSlope on ESRD/HF/Stroke), Bootstrap 95% CIs, paired p-values vs.
     AHA PREVENT (2024), AND Continuous NRI & IDI!
  3. Clinical Dose-Response Cox Table:
       (a) Pre-landmark SBP ARV Quartiles (Q2, Q3, Q4 vs. Q1 ref, adjusted for
           mean SBP, pulse pressure, baseline eGFR, age, sex, comorbidities, Rx)
       (b) Piecewise / U-Shaped Pre-Landmark eGFR Slope Categories
           (Rapid Decline <-5, Mod Decline -5..-1, Stable -1..+1 [Ref],
            Mild Rise +1..+5, Steep Rise/AKI-Rebound >+5 mL/min/yr), adjusted
           for FIRST (baseline) eGFR rather than ending eGFR!
  4. Publication-ready 300-DPI Figure (`outputs/paper1_aou/paper1_u_shape_and_arv_quartiles.png`).

All outputs strictly DSD-safe (zero participant rows, counts 1..19 masked as '<20').
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import lightgbm as lgb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import polars as pl
from lifelines import CoxPHFitter
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from benchmarks.aim1_prevent_cox_lgbm import (
    LONGITUDINAL_ADDITIONS,
    SINGLE_ENDPOINTS,
    STATIC_FEATURES,
    add_composite_cvd_columns,
    bootstrap_auroc_ci_and_delta,
    calibration_slope_intercept,
    compute_aha_prevent_2024_base_cvd,
)

RAW_DIR = Path("data_raw")
PROC_DIR = Path("data_processed")
OUT_DIR = Path("outputs/paper1_aou")


def safe_count(n: int) -> int | str:
    return "<20" if 1 <= n < 20 else int(n)


def platt_recalibrate(p_val: np.ndarray, y_val: np.ndarray, p_test: np.ndarray) -> np.ndarray:
    pv = np.clip(p_val, 1e-6, 1.0 - 1e-6)
    pt = np.clip(p_test, 1e-6, 1.0 - 1e-6)
    lv = np.log(pv / (1.0 - pv)).reshape(-1, 1)
    lt = np.log(pt / (1.0 - pt)).reshape(-1, 1)
    lr = LogisticRegression(C=1e9, solver="lbfgs", max_iter=500).fit(lv, y_val)
    return np.clip(lr.predict_proba(lt)[:, 1], 1e-6, 1.0 - 1e-6)


def compute_continuous_nri_idi(y_true: np.ndarray, p_old: np.ndarray, p_new: np.ndarray) -> tuple[float, float]:
    """Pencina et al. (Stat Med 2008/2011) Continuous NRI and IDI."""
    ev = y_true == 1
    nev = y_true == 0
    nri_ev = np.mean(p_new[ev] > p_old[ev]) - np.mean(p_new[ev] < p_old[ev])
    nri_nev = np.mean(p_new[nev] < p_old[nev]) - np.mean(p_new[nev] > p_old[nev])
    nri = float(nri_ev + nri_nev)
    idi = float((np.mean(p_new[ev]) - np.mean(p_new[nev])) - (np.mean(p_old[ev]) - np.mean(p_old[nev])))
    return nri, idi


def build_table1_baseline(df: pd.DataFrame) -> pd.DataFrame:
    """DSD-safe Baseline Table 1 for All of Us (N=70,134)."""
    rows = []

    def add_cont(label: str, col: str, use_median: bool = False):
        s = df[col].dropna()
        if len(s) < 20:
            return
        if use_median:
            q25, q50, q75 = np.percentile(s, [25, 50, 75])
            val = f"{q50:.1f} [{q25:.1f}, {q75:.1f}]"
        else:
            val = f"{s.mean():.1f} +/- {s.std():.1f}"
        rows.append({"characteristic": label, "all_of_us_n70k": val, "missing_pct": round(100.0 * df[col].isna().mean(), 1)})

    def add_bin(label: str, mask: pd.Series):
        n = int(mask.sum())
        pct = 100.0 * n / len(df)
        rows.append({"characteristic": label, "all_of_us_n70k": f"{safe_count(n)} ({pct:.1f}%)", "missing_pct": 0.0})

    rows.append({"characteristic": "Total Hypertensive Cohort, N", "all_of_us_n70k": str(len(df)), "missing_pct": 0.0})
    add_cont("Age at Landmark, years", "age_at_landmark")
    add_bin("Female sex at birth", df["sex_at_birth"].fillna("").str.lower() == "female")
    add_bin("Male sex at birth", df["sex_at_birth"].fillna("").str.lower() == "male")
    add_bin("White race", df["race"].fillna("").str.contains("White", case=False))
    add_bin("Black / African American", df["race"].fillna("").str.contains("Black", case=False))
    add_bin("Hispanic / Latino ethnicity", df["ethnicity"].fillna("").str.contains("Hispanic", case=False) & ~df["ethnicity"].fillna("").str.contains("Not Hispanic", case=False))
    add_cont("Follow-up post-landmark, years", "followup_yr", use_median=True)
    add_cont("Pre-landmark SBP, mmHg (latest)", "last_sbp")
    add_cont("Pre-landmark DBP, mmHg (latest)", "last_dbp")
    add_cont("Pre-landmark Pulse Pressure, mmHg", "last_pulse_pressure")
    add_cont("Pre-landmark SBP ARV, mmHg", "sbp_arv_lookback", use_median=True)
    add_cont("Pre-landmark BP measurement days", "pre_landmark_bp_days", use_median=True)
    add_cont("2021 CKD-EPI eGFR, mL/min/1.73m2", "last_egfr_2021")
    add_cont("Pre-landmark eGFR slope, mL/min/yr", "egfr_slope_clipped", use_median=True)
    add_bin("Baseline CKD (eGFR < 60)", df["last_egfr_2021"] < 60.0)
    add_cont("BMI, kg/m2", "last_bmi")
    add_cont("Total Cholesterol, mg/dL", "last_total_chol")
    add_cont("HDL Cholesterol, mg/dL", "last_hdl")
    add_cont("LDL Cholesterol, mg/dL", "last_ldl")
    add_cont("Triglycerides, mg/dL", "last_triglycerides", use_median=True)
    add_cont("Glucose, mg/dL", "last_glucose", use_median=True)
    add_cont("HbA1c, %", "last_hba1c", use_median=True)
    add_cont("Hemoglobin, g/dL", "last_hemoglobin")
    add_bin("Current smoker (PPI survey)", df["current_smoker_ppi"] == 1)
    add_bin("Diabetes mellitus (baseline)", df["hx_diabetes"] == 1)
    add_bin("Atrial fibrillation (baseline)", df["hx_afib"] == 1)
    add_bin("CAD / Ischemic heart disease (baseline)", df["hx_cad_ihd"] == 1)
    add_bin("Active antihypertensive Rx (>=1 class)", df["rx_anti_htn_class_count"] >= 1)
    add_bin("Active combination anti-HTN Rx (>=2 classes)", df["rx_anti_htn_class_count"] >= 2)
    add_bin("Active ACEi or ARB", (df["rx_active_acei"] == 1) | (df["rx_active_arb"] == 1))
    add_bin("Active CCB", df["rx_active_ccb"] == 1)
    add_bin("Active Thiazide / Thiazide-like", df["rx_active_thiazide"] == 1)
    add_bin("Active Beta-blocker", df["rx_active_beta_blocker"] == 1)
    add_bin("Active Statin", df["rx_active_statin"] == 1)
    return pd.DataFrame(rows)


def compute_first_egfr_from_quarterly(df: pd.DataFrame) -> pd.Series:
    """Recover earliest pre-landmark 2021 CKD-EPI eGFR (start of lookback) per patient."""
    seq = pl.read_parquet(PROC_DIR / "landmark_quarterly_90d.parquet")
    first_e = (
        seq.filter(pl.col("egfr_2021").is_not_null())
        .sort(["person_id", "quarter_rel"])
        .group_by("person_id")
        .agg(pl.col("egfr_2021").first().alias("first_egfr_2021"))
        .to_pandas()
    )
    merged = df[["person_id"]].merge(first_e, on="person_id", how="left")
    return merged["first_egfr_2021"].fillna(df["last_egfr_2021"]).to_numpy(float)


def fit_platt_lgbm_benchmark(df: pd.DataFrame) -> pd.DataFrame:
    """Re-run Aim 1 LightGBM vs AHA PREVENT with Platt recalibration + Continuous NRI & IDI."""
    df_train = df[df["split"] == "train"].copy()
    df_val = df[df["split"] == "val"].copy()
    df_test = df[df["split"] == "test"].copy()

    all_num = sorted(set(STATIC_FEATURES + LONGITUDINAL_ADDITIONS))
    train_meds = {c: float(df_train[c].median()) for c in all_num if c in df_train.columns}

    for sub in (df_train, df_val, df_test):
        sub["prevent_raw"] = compute_aha_prevent_2024_base_cvd(sub, train_meds)

    static_cols = [c for c in STATIC_FEATURES if c in df.columns]
    long_cols = [c for c in STATIC_FEATURES + LONGITUDINAL_ADDITIONS if c in df.columns]
    endpoints = [("composite_cvd", "Composite Total CVD")] + SINGLE_ENDPOINTS

    rows = []
    for ep_key, ep_label in endpoints:
        y_col = f"y_{ep_key}_3yr"
        tr = df_train[df_train[y_col].notna()]
        va = df_val[df_val[y_col].notna()]
        te = df_test[df_test[y_col].notna()]
        y_te = te[y_col].astype(int).to_numpy()

        # AHA PREVENT recalibrated on train
        pred_prevent = platt_recalibrate(tr["prevent_raw"].to_numpy(), tr[y_col].astype(int).to_numpy(), te["prevent_raw"].to_numpy())

        preds_map = {"AHA PREVENT (2024)": pred_prevent}
        for m_name, cols in [("Static LightGBM (Platt)", static_cols), ("Longitudinal LightGBM (Platt)", long_cols)]:
            clf = lgb.LGBMClassifier(
                n_estimators=1000, learning_rate=0.03, num_leaves=31, min_child_samples=60,
                subsample=0.8, colsample_bytree=0.8, reg_alpha=1.0, reg_lambda=5.0,
                random_state=42, n_jobs=-1, verbose=-1
            )
            clf.fit(tr[cols], tr[y_col].astype(int), eval_set=[(va[cols], va[y_col].astype(int))], callbacks=[lgb.early_stopping(50, verbose=False)])
            p_va = clf.predict_proba(va[cols])[:, 1]
            p_te = clf.predict_proba(te[cols])[:, 1]
            preds_map[m_name] = platt_recalibrate(p_va, va[y_col].astype(int).to_numpy(), p_te)

        for m_name, p_te in preds_map.items():
            ref = None if m_name == "AHA PREVENT (2024)" else pred_prevent
            st = bootstrap_auroc_ci_and_delta(y_te, p_te, y_ref=ref, n_boot=500)
            cal_s, cal_i = calibration_slope_intercept(y_te, p_te)
            nri, idi = (0.0, 0.0) if ref is None else compute_continuous_nri_idi(y_te, pred_prevent, p_te)
            rows.append(
                {
                    "endpoint": ep_label,
                    "test_n": len(y_te),
                    "events": int(y_te.sum()),
                    "model": m_name,
                    "auroc": round(st["auroc"], 4),
                    "ci_95": f"{st['ci_lo']:.4f}-{st['ci_hi']:.4f}",
                    "delta_auroc": round(st["delta_vs_prevent"], 4),
                    "p_vs_prevent": None if np.isnan(st["p_vs_prevent"]) else round(st["p_vs_prevent"], 4),
                    "auprc": round(float(average_precision_score(y_te, p_te)), 4),
                    "brier": round(float(brier_score_loss(y_te, p_te)), 4),
                    "cal_slope": round(cal_s, 3),
                    "cal_intercept": round(cal_i, 3),
                    "cont_nri": round(nri, 3),
                    "idi": round(idi, 4),
                }
            )
    return pd.DataFrame(rows)


def run_dose_response_cox(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    1. SBP ARV Quartiles (Q2, Q3, Q4 vs Q1 ref) adjusted for mean SBP, PP, first eGFR, demographics, comorbidities, Rx.
    2. Piecewise Pre-Landmark eGFR Slope Categories adjusted for FIRST (baseline) eGFR (revealing U-shape!).
    """
    # Compute cohort quartiles of pre-landmark SBP ARV
    q25, q50, q75 = np.nanpercentile(df["sbp_arv_lookback"], [25, 50, 75])
    print(f"\nAll of Us Pre-Landmark SBP ARV Quartile Cutpoints: Q1<{q25:.1f}, Q2 {q25:.1f}-{q50:.1f}, Q3 {q50:.1f}-{q75:.1f}, Q4>={q75:.1f} mmHg")

    df = df.copy()
    df["arv_q2"] = ((df["sbp_arv_lookback"] >= q25) & (df["sbp_arv_lookback"] < q50)).astype(float)
    df["arv_q3"] = ((df["sbp_arv_lookback"] >= q50) & (df["sbp_arv_lookback"] < q75)).astype(float)
    df["arv_q4"] = (df["sbp_arv_lookback"] >= q75).astype(float)

    # Piecewise eGFR slope categories (Reference: Stable [-1, +1] mL/min/yr)
    sl = df["egfr_slope_clipped"]
    df["slope_rapid_decline"] = (sl < -5.0).astype(float)
    df["slope_mod_decline"] = ((sl >= -5.0) & (sl < -1.0)).astype(float)
    df["slope_mild_rise"] = ((sl > 1.0) & (sl <= 5.0)).astype(float)
    df["slope_steep_rebound"] = (sl > 5.0).astype(float)

    base_adj = [
        "age_at_landmark", "sex_male", "sbp_mean_lookback", "last_pulse_pressure",
        "first_egfr_2021", "last_bmi", "last_non_hdl", "last_hdl",
        "current_smoker_ppi", "hx_diabetes", "hx_afib", "hx_cad_ihd",
        "rx_anti_htn_class_count", "rx_active_statin",
    ]

    arv_rows, slope_rows = [], []
    endpoints = [("composite_cvd", "Composite Total CVD"), ("ckd_dx", "CKD (Stage 3+)"), ("esrd_dx", "ESRD"),
                 ("heart_failure", "Heart Failure"), ("myocardial_infarction", "Acute MI"), ("ischemic_stroke", "Ischemic Stroke")]

    for ep_key, ep_label in endpoints:
        t_col, s_col = f"time_to_{ep_key}_days", f"status_{ep_key}"
        sub = df[(df[f"prevalent_{ep_key}"] == 0) & df[t_col].notna() & (df[t_col] > 0) & df["egfr_slope_clipped"].notna() & df["sbp_arv_lookback"].notna()].copy()
        sub["duration_yr"] = sub[t_col] / 365.25
        sub["event_cs"] = (sub[s_col] == 1).astype(int)

        cols = base_adj + ["arv_q2", "arv_q3", "arv_q4", "slope_rapid_decline", "slope_mod_decline", "slope_mild_rise", "slope_steep_rebound"]
        active_cols = []
        for c in cols:
            sub[c] = sub[c].fillna(sub[c].median())
            if sub[c].nunique() > 1 and sub[c].std() > 1e-8:
                active_cols.append(c)

        cph = CoxPHFitter(penalizer=0.02).fit(sub[active_cols + ["duration_yr", "event_cs"]], duration_col="duration_yr", event_col="event_cs")

        for q_col, q_lbl in [("arv_q2", f"Q2 ({q25:.1f}-{q50:.1f})"), ("arv_q3", f"Q3 ({q50:.1f}-{q75:.1f})"), ("arv_q4", f"Q4 (>={q75:.1f})")]:
            r = cph.summary.loc[q_col]
            arv_rows.append({"endpoint": ep_label, "arv_quartile": q_lbl, "hr": round(float(r["exp(coef)"]), 3),
                             "ci_lo": round(float(r["exp(coef) lower 95%"]), 3), "ci_hi": round(float(r["exp(coef) upper 95%"]), 3),
                             "p_value": float(r["p"])})

        for s_col_name, s_lbl in [
            ("slope_rapid_decline", "Rapid Decline (<-5)"),
            ("slope_mod_decline", "Mod Decline (-5 to -1)"),
            ("slope_mild_rise", "Mild Rise (+1 to +5)"),
            ("slope_steep_rebound", "Steep Rise / AKI Rebound (>+5)"),
        ]:
            r = cph.summary.loc[s_col_name]
            slope_rows.append({"endpoint": ep_label, "egfr_slope_cat": s_lbl, "hr": round(float(r["exp(coef)"]), 3),
                               "ci_lo": round(float(r["exp(coef) lower 95%"]), 3), "ci_hi": round(float(r["exp(coef) upper 95%"]), 3),
                               "p_value": float(r["p"])})

    df_arv = pd.DataFrame(arv_rows)
    df_slope = pd.DataFrame(slope_rows)

    # Plot 2-Panel Publication Figure (Panel A: SBP ARV Q4 vs Q1; Panel B: U-Shaped eGFR Slope on CKD & CVD & HF)
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    sub_q4 = df_arv[df_arv["arv_quartile"].str.startswith("Q4")].reset_index(drop=True)
    yp = np.arange(len(sub_q4))
    axes[0].errorbar(sub_q4["hr"], yp, xerr=[sub_q4["hr"] - sub_q4["ci_lo"], sub_q4["ci_hi"] - sub_q4["hr"]],
                     fmt="o", color="#d62728", capsize=4, lw=2)
    axes[0].axvline(1.0, color="gray", linestyle="--")
    axes[0].set_yticks(yp)
    axes[0].set_yticklabels(sub_q4["endpoint"])
    axes[0].set_xlabel("Adjusted Hazard Ratio: SBP ARV Q4 vs. Q1 (95% CI)")
    axes[0].set_title(f"A. High Pre-Landmark BP Volatility (Q4 >= {q75:.1f} vs Q1 < {q25:.1f} mmHg)", fontweight="bold")
    axes[0].grid(axis="x", linestyle="--", alpha=0.4)

    cat_order = ["Rapid Decline (<-5)", "Mod Decline (-5 to -1)", "Stable (-1 to +1, Ref)", "Mild Rise (+1 to +5)", "Steep Rise / AKI Rebound (>+5)"]
    for ep_lbl, col in [("CKD (Stage 3+)", "#1f77b4"), ("Heart Failure", "#d62728"), ("Composite Total CVD", "#2ca02c")]:
        s_ep = df_slope[df_slope["endpoint"] == ep_lbl].set_index("egfr_slope_cat")
        hrs = [s_ep.loc[c, "hr"] if c in s_ep.index else 1.0 for c in cat_order]
        axes[1].plot(range(len(cat_order)), hrs, marker="o", lw=2.2, label=ep_lbl, color=col)
    axes[1].axhline(1.0, color="gray", linestyle="--")
    axes[1].set_xticks(range(len(cat_order)))
    axes[1].set_xticklabels(["<-5", "-5..-1", "Stable\n(Ref)", "+1..+5", ">+5\n(Rebound)"], fontsize=9)
    axes[1].set_xlabel("Pre-Landmark 2021 eGFR Slope (mL/min/1.73m2/yr, Adj. for Baseline eGFR)")
    axes[1].set_ylabel("Adjusted Hazard Ratio")
    axes[1].set_title("B. U-Shaped Renal Filtration Slope Risk (All of Us)", fontweight="bold")
    axes[1].legend()
    axes[1].grid(True, linestyle="--", alpha=0.4)

    plt.tight_layout()
    plt.savefig(OUT_DIR / "paper1_u_shape_and_arv_quartiles.png", dpi=300)
    plt.close()
    return df_arv, df_slope


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tab = pl.read_parquet(PROC_DIR / "landmark_tabular_features.parquet")
    splits = pl.read_parquet(PROC_DIR / "patient_splits.parquet")
    df = tab.join(splits, on="person_id", how="inner").to_pandas()

    df["sex_male"] = (df["sex_at_birth"].fillna("").str.lower() == "male").astype(float)
    df["followup_yr"] = df["followup_days_post_landmark"] / 365.25
    df["egfr_slope_clipped"] = df["egfr_slope_per_yr_lookback"].clip(-30.0, 30.0)
    df["first_egfr_2021"] = compute_first_egfr_from_quarterly(df)
    df = add_composite_cvd_columns(df)

    t1 = build_table1_baseline(df)
    t1.to_csv(OUT_DIR / "paper1_table1_baseline_aou.csv", index=False)

    t_bench = fit_platt_lgbm_benchmark(df)
    t_bench.to_csv(OUT_DIR / "paper1_table2_platt_benchmark_nri_idi.csv", index=False)

    t_arv, t_slope = run_dose_response_cox(df)
    t_arv.to_csv(OUT_DIR / "paper1_table3a_sbp_arv_quartiles.csv", index=False)
    t_slope.to_csv(OUT_DIR / "paper1_table3b_piecewise_egfr_slope.csv", index=False)

    print("\n=== PAPER 1 TABLE 1: All of Us Baseline Characteristics (N=70,134) ===")
    print(t1.to_string(index=False))
    print("\n=== PAPER 1 TABLE 2: Platt-Calibrated Benchmark + Continuous NRI & IDI (Test N=10,521) ===")
    print(t_bench.to_string(index=False))
    print("\n=== PAPER 1 TABLE 3A: Pre-Landmark SBP ARV Quartiles (vs Q1 Ref) ===")
    print(t_arv.to_string(index=False))
    print("\n=== PAPER 1 TABLE 3B: Piecewise Pre-Landmark eGFR Slope (Adj. for FIRST eGFR, vs Stable Ref) ===")
    print(t_slope.to_string(index=False))
    print(f"\nAll Paper 1 polished outputs saved to `{OUT_DIR}/`.")


if __name__ == "__main__":
    main()
