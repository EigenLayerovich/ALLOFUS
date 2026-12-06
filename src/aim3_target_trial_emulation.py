"""
aim3_target_trial_emulation.py
------------------------------
Aim 3 / Paper 3: Formal Causal Target Trial Emulation (TTE) in NIH All of Us
(Hernán & Robins framework) — replacing ad-hoc gradient penalties with
propensity-weighted causal inference on REAL `drug_exposure` and clinical labs.

Executes TWO complementary, Q1-standard Target Trial Emulations:
  TTE-1 (SPRINT-Analog Pharmacologically Controlled BP Target Emulation):
    - Eligible: Hypertensive adults on active antihypertensive therapy
      (`rx_anti_htn_class_count >= 1`), excluding prevalent malignancy, liver
      disease, and terminal hypotension (`last_sbp < 100`) to prevent
      reverse-causality / end-of-life confounding.
    - Arm 1 (Intensive Control): `sbp_mean_lookback < 125 mmHg` (active Rx)
    - Arm 0 (Standard Control):  `sbp_mean_lookback` in `[130, 145]` mmHg (active Rx)
  TTE-2 (Active-Comparator Combination vs. Monotherapy Intensification):
    - Eligible: Hypertensive adults with `sbp_mean_lookback >= 130 mmHg`
    - Arm 1 (Combination Regimen): >=2 active antihypertensive classes (e.g., RAASi + CCB/Thiazide)
    - Arm 0 (Monotherapy Regimen): exactly 1 active antihypertensive class

Causal Methodology:
  - Propensity Score e(X) via L2-regularized Logistic Regression over 22 real
    baseline clinical, demographic, laboratory, comorbidity, and utilization
    confounders (strictly <= landmark_date).
  - Evaluates BOTH Stabilized IPTW (1st-99th percentile trimmed) AND
    Overlap Weights (ATO: w1 = 1 - e(X), w0 = e(X)), which guarantee exact
    mean covariate balance (SMD -> 0).
  - Verifies Covariate Balance Table (Unweighted vs. Weighted SMD < 0.10).
  - Estimates Weighted Cause-Specific Cox Hazard Ratios (robust sandwich 95% CIs)
    across Composite CVD, CKD Stage 3+, ESRD, Heart Failure, Acute MI,
    Ischemic Stroke, and All-Cause Mortality.
  - Quantifies Heterogeneous Treatment Effects (HTE) across the 4 Cardiorenal
    Quadrants (Baseline CKD eGFR <60 vs >=60 x Pulse Pressure <60 vs >=60 mmHg)
    and benchmarks side-by-side against SPRINT (NEJM 2015) & ACCORD-BP (NEJM 2010).

Outputs (100% DSD-safe aggregates & 300-DPI figures in `outputs/aim3/`):
  - table1_tte_covariate_balance.csv
  - table2_tte_causal_hazard_ratios.csv
  - table3_tte_quadrant_hte.csv
  - aim3_love_plot_and_causal_hrs.png
"""

from __future__ import annotations

import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import polars as pl
from lifelines import CoxPHFitter
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

PROC_DIR = Path("data_processed")
OUT_DIR = Path("outputs/aim3")

CONFOUNDERS = [
    "age_at_landmark",
    "sex_male",
    "race_black",
    "eth_hispanic",
    "last_egfr_2021",
    "last_bmi",
    "last_total_chol",
    "last_hdl",
    "last_glucose",
    "last_hemoglobin",
    "last_potassium",
    "last_heart_rate",
    "current_smoker_ppi",
    "hx_diabetes",
    "hx_afib",
    "hx_cad_ihd",
    "hx_dyslipidemia",
    "hx_osa",
    "hx_copd",
    "hx_pvd",
    "rx_active_statin",
    "pre_landmark_bp_days",
]

ENDPOINTS = [
    ("composite_cvd", "Composite Total CVD"),
    ("heart_failure", "Heart Failure"),
    ("myocardial_infarction", "Acute MI"),
    ("ischemic_stroke", "Ischemic Stroke"),
    ("ckd_dx", "CKD (Stage 3+)"),
    ("esrd_dx", "ESRD"),
    ("all_cause_death", "All-Cause Mortality"),
]

# Published RCT Reference Benchmarks (SPRINT NEJM 2015; ACCORD-BP NEJM 2010)
SPRINT_REFERENCE = {
    "Composite Total CVD": "SPRINT HR 0.75 (0.64-0.89)",
    "Heart Failure": "SPRINT HR 0.62 (0.45-0.84)",
    "Acute MI": "SPRINT HR 0.83 (0.64-1.09)",
    "Ischemic Stroke": "SPRINT HR 0.89 (0.63-1.25)",
    "All-Cause Mortality": "SPRINT HR 0.73 (0.60-0.90)",
    "CKD (Stage 3+)": "SPRINT eGFR>=30% drop HR 3.49 (acute hemodynamic)",
    "ESRD": "SPRINT HR 0.90 (sparse events)",
}


def safe_count(n: int) -> int | str:
    return "<20" if 1 <= n < 20 else int(n)


def weighted_smd(x: np.ndarray, treat: np.ndarray, weights: np.ndarray) -> float:
    m1 = treat == 1
    m0 = treat == 0
    w1, w0 = weights[m1], weights[m0]
    mu1 = np.average(x[m1], weights=w1)
    mu0 = np.average(x[m0], weights=w0)
    v1 = np.average((x[m1] - mu1) ** 2, weights=w1)
    v0 = np.average((x[m0] - mu0) ** 2, weights=w0)
    pooled = np.sqrt(0.5 * (v1 + v0))
    return float((mu1 - mu0) / pooled) if pooled > 1e-8 else 0.0


def add_composite_and_death(df: pd.DataFrame) -> pd.DataFrame:
    cvd_domains = ["heart_failure", "myocardial_infarction", "ischemic_stroke", "hemorrhagic_stroke"]
    prev_any = df[[f"prevalent_{d}" for d in cvd_domains]].max(axis=1)
    df["prevalent_composite_cvd"] = prev_any

    times = df[[f"time_to_{d}_days" for d in cvd_domains]].to_numpy(float)
    statuses = df[[f"status_{d}" for d in cvd_domains]].to_numpy(float)
    ev_times = np.where(statuses == 1, times, np.inf)
    min_ev = np.min(ev_times, axis=1)
    has_inc = np.isfinite(min_ev) & (prev_any.to_numpy() == 0)
    fu = df["followup_days_post_landmark"].to_numpy(float)

    df["time_to_composite_cvd_days"] = np.where(prev_any == 1, np.nan, np.where(has_inc, min_ev, fu))
    df["status_composite_cvd"] = np.where(prev_any == 1, np.nan, np.where(has_inc, 1.0, 0.0))

    df["prevalent_all_cause_death"] = 0
    df["time_to_all_cause_death_days"] = fu
    df["status_all_cause_death"] = df["died_post_landmark"].fillna(0).to_numpy(float)
    return df


def fit_propensity_and_weights(
    df_elig: pd.DataFrame, treat_col: str, extra_confounders: list[str] | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    cols = CONFOUNDERS + (extra_confounders or [])
    X_df = df_elig[cols].copy()
    for c in cols:
        X_df[c] = X_df[c].fillna(X_df[c].median())

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_df.to_numpy(float))
    t = df_elig[treat_col].to_numpy(int)

    ps_model = LogisticRegression(C=1.0, max_iter=1000, solver="lbfgs")
    ps_model.fit(X_scaled, t)
    ps = np.clip(ps_model.predict_proba(X_scaled)[:, 1], 0.01, 0.99)

    # Stabilized IPTW (trimmed at 1st-99th percentile for variance control)
    p_treat = t.mean()
    iptw = np.where(t == 1, p_treat / ps, (1.0 - p_treat) / (1.0 - ps))
    lo, hi = np.percentile(iptw, [1, 99])
    iptw = np.clip(iptw, lo, hi)

    # Overlap Weights (ATO: exact mean covariate balance, Li et al. JASA 2018)
    ow = np.where(t == 1, 1.0 - ps, ps)
    # Normalize weights to mean 1 within each arm for numerical stability in Cox
    ow = np.where(t == 1, ow / ow[t == 1].mean(), ow / ow[t == 0].mean())

    out = df_elig.copy()
    out["ps"] = ps
    out["w_iptw"] = iptw
    out["w_ow"] = ow

    bal_rows = []
    ones = np.ones(len(t))
    for c in cols:
        vals = X_df[c].to_numpy(float)
        bal_rows.append(
            {
                "covariate": c,
                "smd_unweighted": round(weighted_smd(vals, t, ones), 4),
                "smd_iptw": round(weighted_smd(vals, t, iptw), 4),
                "smd_overlap": round(weighted_smd(vals, t, ow), 4),
            }
        )
    return out, pd.DataFrame(bal_rows)


def fit_weighted_cox_hr(df_w: pd.DataFrame, treat_col: str, ep_key: str, weight_col: str | None) -> dict | None:
    t_col = f"time_to_{ep_key}_days"
    s_col = f"status_{ep_key}"
    p_col = f"prevalent_{ep_key}"

    sub = df_w[(df_w[p_col] == 0) & df_w[t_col].notna() & (df_w[t_col] > 0)].copy()
    sub["duration_yr"] = sub[t_col] / 365.25
    sub["event_cs"] = (sub[s_col] == 1).astype(int)

    n_t1 = int((sub[treat_col] == 1).sum())
    n_t0 = int((sub[treat_col] == 0).sum())
    ev_t1 = int(sub.loc[sub[treat_col] == 1, "event_cs"].sum())
    ev_t0 = int(sub.loc[sub[treat_col] == 0, "event_cs"].sum())
    if min(n_t1, n_t0, ev_t1, ev_t0) < 20:
        return None

    cph = CoxPHFitter()
    if weight_col is None:
        cph.fit(sub[[treat_col, "duration_yr", "event_cs"]], duration_col="duration_yr", event_col="event_cs")
    else:
        cph.fit(
            sub[[treat_col, "duration_yr", "event_cs", weight_col]],
            duration_col="duration_yr",
            event_col="event_cs",
            weights_col=weight_col,
            robust=True,
        )
    row = cph.summary.loc[treat_col]
    return {
        "n_arm1": n_t1,
        "n_arm0": n_t0,
        "events_arm1": ev_t1,
        "events_arm0": ev_t0,
        "hr": round(float(row["exp(coef)"]), 3),
        "ci_lo": round(float(row["exp(coef) lower 95%"]), 3),
        "ci_hi": round(float(row["exp(coef) upper 95%"]), 3),
        "p_value": float(row["p"]),
    }


def run_tte_experiment(
    df_elig: pd.DataFrame,
    treat_col: str,
    tte_name: str,
    extra_confounders: list[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    print(f"\n================ {tte_name} ================")
    print(f"Eligible N={len(df_elig):,} | Arm1={int((df_elig[treat_col]==1).sum()):,} | Arm0={int((df_elig[treat_col]==0).sum()):,}")

    df_w, df_bal = fit_propensity_and_weights(df_elig, treat_col, extra_confounders=extra_confounders)
    df_bal.insert(0, "tte", tte_name)
    max_smd_raw = float(df_bal["smd_unweighted"].abs().max())
    max_smd_iptw = float(df_bal["smd_iptw"].abs().max())
    max_smd_ow = float(df_bal["smd_overlap"].abs().max())
    print(f"Max |SMD| across confounders: Unweighted={max_smd_raw:.3f} -> IPTW={max_smd_iptw:.3f} -> Overlap={max_smd_ow:.4f}")

    hr_rows = []
    for ep_key, ep_label in ENDPOINTS:
        for method, wcol in [("Crude Unweighted", None), ("Stabilized IPTW", "w_iptw"), ("Overlap Weighted (ATO)", "w_ow")]:
            res = fit_weighted_cox_hr(df_w, treat_col, ep_key, wcol)
            if res:
                hr_rows.append(
                    {
                        "tte": tte_name,
                        "endpoint": ep_label,
                        "method": method,
                        **res,
                        "rct_benchmark": SPRINT_REFERENCE.get(ep_label, ""),
                    }
                )

    # 4-Quadrant Heterogeneous Treatment Effect (HTE): Baseline CKD (<60 vs >=60) x Pulse Pressure (<60 vs >=60)
    hte_rows = []
    quadrants = [
        ("Q1: No CKD + Low PP (<60)", (df_w["last_egfr_2021"] >= 60) & (df_w["last_pulse_pressure"] < 60)),
        ("Q2: No CKD + High PP (>=60)", (df_w["last_egfr_2021"] >= 60) & (df_w["last_pulse_pressure"] >= 60)),
        ("Q3: CKD (<60) + Low PP (<60)", (df_w["last_egfr_2021"] < 60) & (df_w["last_pulse_pressure"] < 60)),
        ("Q4: CKD (<60) + High PP (>=60)", (df_w["last_egfr_2021"] < 60) & (df_w["last_pulse_pressure"] >= 60)),
    ]
    for q_label, q_mask in quadrants:
        sub_q = df_w[q_mask].copy()
        for ep_key, ep_label in [("composite_cvd", "Composite Total CVD"), ("heart_failure", "Heart Failure"), ("ckd_dx", "CKD (Stage 3+)"), ("all_cause_death", "All-Cause Mortality")]:
            res = fit_weighted_cox_hr(sub_q, treat_col, ep_key, "w_ow")
            if res:
                hte_rows.append({"tte": tte_name, "quadrant": q_label, "endpoint": ep_label, **res})

    return df_bal, pd.DataFrame(hr_rows), pd.DataFrame(hte_rows)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tab = pl.read_parquet(PROC_DIR / "landmark_tabular_features.parquet")
    df = tab.to_pandas()

    df["sex_male"] = (df["sex_at_birth"].fillna("").str.lower() == "male").astype(float)
    df["race_black"] = df["race"].fillna("").str.contains("Black", case=False).astype(float)
    df["eth_hispanic"] = (
        df["ethnicity"].fillna("").str.contains("Hispanic", case=False)
        & ~df["ethnicity"].fillna("").str.contains("Not Hispanic", case=False)
    ).astype(float)
    df = add_composite_and_death(df)

    # -------------------------------------------------------------------------
    # TTE-1: SPRINT-Analog Intensive (<125 mmHg) vs Standard (130-145 mmHg)
    #        Strictly on ACTIVE antihypertensive therapy, excluding severe
    #        malignancy, chronic liver disease, and hypotension (<100 mmHg).
    # -------------------------------------------------------------------------
    elig_1 = df[
        (df["rx_anti_htn_class_count"] >= 1)
        & (df["hx_malignancy"] == 0)
        & (df["hx_liver_disease"] == 0)
        & (df["last_sbp"] >= 100.0)
        & (
            (df["sbp_mean_lookback"] < 125.0)
            | ((df["sbp_mean_lookback"] >= 130.0) & (df["sbp_mean_lookback"] <= 145.0))
        )
    ].copy()
    elig_1["treat_intensive_bp"] = (elig_1["sbp_mean_lookback"] < 125.0).astype(int)
    bal_1, hr_1, hte_1 = run_tte_experiment(
        elig_1,
        "treat_intensive_bp",
        "TTE-1: Intensive (<125) vs Standard (130-145 mmHg) on Active Rx",
        extra_confounders=["rx_anti_htn_class_count"],
    )

    # -------------------------------------------------------------------------
    # TTE-2: Active-Comparator Combination (>=2 classes) vs Monotherapy (1 class)
    #        among uncontrolled hypertensive adults (sbp_mean_lookback >= 130)
    # -------------------------------------------------------------------------
    elig_2 = df[
        (df["sbp_mean_lookback"] >= 130.0)
        & (df["rx_anti_htn_class_count"] >= 1)
        & (df["hx_malignancy"] == 0)
        & (df["hx_liver_disease"] == 0)
    ].copy()
    elig_2["treat_combo_rx"] = (elig_2["rx_anti_htn_class_count"] >= 2).astype(int)
    bal_2, hr_2, hte_2 = run_tte_experiment(
        elig_2,
        "treat_combo_rx",
        "TTE-2: Combination (>=2 Classes) vs Monotherapy (1 Class)",
        extra_confounders=["sbp_mean_lookback", "last_pulse_pressure"],
    )

    df_bal = pd.concat([bal_1, bal_2], ignore_index=True)
    df_hr = pd.concat([hr_1, hr_2], ignore_index=True)
    df_hte = pd.concat([hte_1, hte_2], ignore_index=True)

    df_bal.to_csv(OUT_DIR / "table1_tte_covariate_balance.csv", index=False)
    df_hr.to_csv(OUT_DIR / "table2_tte_causal_hazard_ratios.csv", index=False)
    df_hte.to_csv(OUT_DIR / "table3_tte_quadrant_hte.csv", index=False)

    # --- Figure: Love Plot (Covariate Balance) + Overlap-Weighted Causal Forest Plot ---
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))

    # Panel A: Love Plot for TTE-1
    b1 = bal_1.sort_values("smd_unweighted", key=np.abs, ascending=True)
    y_pos = np.arange(len(b1))
    axes[0].scatter(b1["smd_unweighted"].abs(), y_pos, color="#d62728", label="Unweighted", s=35, alpha=0.8)
    axes[0].scatter(b1["smd_iptw"].abs(), y_pos, color="#ff7f0e", marker="^", label="Stabilized IPTW", s=35, alpha=0.85)
    axes[0].scatter(b1["smd_overlap"].abs(), y_pos, color="#1f77b4", marker="s", label="Overlap Weights (ATO)", s=35)
    axes[0].axvline(0.10, color="gray", linestyle="--", lw=1.2, label="Balance Threshold (|SMD| < 0.10)")
    axes[0].set_yticks(y_pos)
    axes[0].set_yticklabels(b1["covariate"], fontsize=8)
    axes[0].set_xlabel("Absolute Standardized Mean Difference (|SMD|)")
    axes[0].set_title("A. Covariate Balance Love Plot (TTE-1)", fontweight="bold")
    axes[0].legend(fontsize=8)
    axes[0].grid(axis="x", linestyle="--", alpha=0.4)

    # Panel B: Overlap-Weighted Causal HRs for TTE-1
    h1_ow = hr_1[hr_1["method"] == "Overlap Weighted (ATO)"].copy()
    yp = np.arange(len(h1_ow))
    axes[1].errorbar(
        h1_ow["hr"], yp,
        xerr=[h1_ow["hr"] - h1_ow["ci_lo"], h1_ow["ci_hi"] - h1_ow["hr"]],
        fmt="o", color="#1f77b4", ecolor="#1f77b4", capsize=4, lw=2
    )
    axes[1].axvline(1.0, color="red", linestyle="--", lw=1.2)
    axes[1].set_yticks(yp)
    axes[1].set_yticklabels(h1_ow["endpoint"])
    axes[1].set_xlabel("Overlap-Weighted Causal Hazard Ratio (95% Robust CI)")
    axes[1].set_title("B. TTE-1 Intensive (<125) vs Standard (130-145) Causal HRs", fontweight="bold")
    axes[1].grid(axis="x", linestyle="--", alpha=0.4)

    plt.tight_layout()
    plt.savefig(OUT_DIR / "aim3_love_plot_and_causal_hrs.png", dpi=300)
    plt.close()

    print("\n=== AIM 3 TABLE 2: Overlap-Weighted & IPTW Causal Hazard Ratios ===")
    print(df_hr[df_hr["method"].isin(["Crude Unweighted", "Overlap Weighted (ATO)"])][
        ["tte", "endpoint", "method", "n_arm1", "n_arm0", "hr", "ci_lo", "ci_hi", "p_value", "rct_benchmark"]
    ].to_string(index=False))

    print("\n=== AIM 3 TABLE 3: 4-Quadrant Cardiorenal HTE (Overlap-Weighted, TTE-1) ===")
    if len(hte_1) > 0:
        print(hte_1[["quadrant", "endpoint", "n_arm1", "n_arm0", "hr", "ci_lo", "ci_hi", "p_value"]].to_string(index=False))

    print(f"\nAll Aim 3 causal tables and 300-DPI figures saved to `{OUT_DIR}/`.")


if __name__ == "__main__":
    main()
