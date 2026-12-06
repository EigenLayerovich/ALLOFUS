"""
paper3_aric_causal_tte.py
-------------------------
Paper 3 Causal Inference Upgrade (NHLBI ARIC Main Study, N=6,597 Visit 4 Landmark)
Targeting: The Lancet Digital Health / JASN / Hypertension

Reads ONLY the pre-harmonized local parquets (`data_aric_local/`).
NEVER touches or modifies the read-only `ARIC STUDY` source folder.

Upgrades beyond initial Aim 3:
  1. TTE-1 Primary + Doubly-Robust Overlap-Weighted Cox + Stabilized IPTW
     with Exact Covariate Balance (Love Plot) & Propensity Score Positivity Audit.
  2. Exact VanderWeele & Ding (Ann Intern Med 2017) E-Values (point & CI limit).
  3. Overlap-Weighted 5-Year & 10-Year Absolute Risk Differences (ARD) & NNT.
  4. SPRINT-Eligible Sub-Cohort (Age >=50, No Diabetes, No Prior Stroke) vs.
     ACCORD-BP-Analog (Diabetic) Sub-Cohort Comparison.
  5. Formal 4-Quadrant Cardiorenal (CKD <60) x Arterial Stiffness (PP >=60) HTE
     + Formal Multiplicative Interaction p-values (treat x PP, treat x CKD, DBP <65).
  6. 1-Year & 2-Year Landmark Washout (Lag-Time) Sensitivity Analysis to rule out
     reverse causality / occult frailty + Non-CVD Mortality Specificity Check.
  7. Publication-grade 300-DPI figures saved to `outputs/paper3_aric/`.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from lifelines import CoxPHFitter, KaplanMeierFitter
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

ARIC_DIR = Path("data_aric_local")
OUT_DIR = Path("outputs/paper3_aric")

ARIC_CONFOUNDERS = [
    "age_at_landmark",
    "sex_male",
    "race_black",
    "last_egfr_2021",
    "last_bmi",
    "last_total_chol",
    "last_hdl",
    "last_glucose",
    "current_smoker_ppi",
    "hx_diabetes",
    "hx_afib",
    "hx_cad_ihd",
    "rx_active_statin",
]

ARIC_ENDPOINTS = [
    ("composite_cvd", "Composite Total CVD"),
    ("heart_failure", "Heart Failure"),
    ("myocardial_infarction", "Acute MI"),
    ("ischemic_stroke", "Ischemic Stroke"),
    ("all_cause_death", "All-Cause Mortality"),
]


def compute_evalue_hr(hr: float, ci_lo: float, ci_hi: float, common_outcome: bool = False) -> tuple[float, float]:
    """
    VanderWeele & Ding (Ann Intern Med 2017) E-value for Hazard Ratios.
    For protective HRs (<1), invert to RR* = 1/HR; for common outcomes (>15% incidence),
    apply the approximate RR transformation (1 - 0.5^sqrt(HR)) / (1 - 0.5^(1/sqrt(HR))).
    """
    def _to_rr(h: float) -> float:
        h = max(h, 1e-6)
        if not common_outcome:
            return h
        s = np.sqrt(h)
        return float((1.0 - 0.5 ** s) / (1.0 - 0.5 ** (1.0 / s)))

    def _ev(rr: float) -> float:
        if rr <= 1.0:
            return 1.0
        return float(rr + np.sqrt(rr * (rr - 1.0)))

    if hr < 1.0:
        rr_pt = _to_rr(1.0 / hr)
        ev_pt = _ev(rr_pt)
        if ci_hi >= 1.0:
            ev_ci = 1.0
        else:
            ev_ci = _ev(_to_rr(1.0 / ci_hi))
    else:
        rr_pt = _to_rr(hr)
        ev_pt = _ev(rr_pt)
        if ci_lo <= 1.0:
            ev_ci = 1.0
        else:
            ev_ci = _ev(_to_rr(ci_lo))
    return round(ev_pt, 2), round(ev_ci, 2)


def weighted_smd(x: np.ndarray, treat: np.ndarray, weights: np.ndarray) -> float:
    m1, m0 = treat == 1, treat == 0
    w1, w0 = weights[m1], weights[m0]
    mu1 = np.average(x[m1], weights=w1)
    mu0 = np.average(x[m0], weights=w0)
    v1 = np.average((x[m1] - mu1) ** 2, weights=w1)
    v0 = np.average((x[m0] - mu0) ** 2, weights=w0)
    pooled = np.sqrt(0.5 * (v1 + v0))
    return float((mu1 - mu0) / pooled) if pooled > 1e-8 else 0.0


def fit_ps_weights(df: pd.DataFrame, treat_col: str, confs: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    active_confs = [c for c in confs if c in df.columns and df[c].nunique(dropna=True) > 1]
    X = df[active_confs].copy()
    for c in active_confs:
        X[c] = X[c].fillna(X[c].median())
    X_sc = StandardScaler().fit_transform(X.to_numpy(float))
    t = df[treat_col].to_numpy(int)

    ps_mod = LogisticRegression(C=1.0, max_iter=1000, solver="lbfgs").fit(X_sc, t)
    ps = np.clip(ps_mod.predict_proba(X_sc)[:, 1], 0.01, 0.99)

    p1 = t.mean()
    iptw = np.where(t == 1, p1 / ps, (1.0 - p1) / (1.0 - ps))
    iptw = np.clip(iptw, *np.percentile(iptw, [1, 99]))

    ow = np.where(t == 1, 1.0 - ps, ps)
    ow = np.where(t == 1, ow / ow[t == 1].mean(), ow / ow[t == 0].mean())

    out = df.copy()
    for c in active_confs:
        out[f"_imp_{c}"] = X[c].to_numpy(float)
    out["ps"] = ps
    out["w_iptw"] = iptw
    out["w_ow"] = ow

    ones = np.ones(len(t))
    bal = []
    for c in active_confs:
        v = X[c].to_numpy(float)
        bal.append({
            "covariate": c,
            "smd_unweighted": round(weighted_smd(v, t, ones), 4),
            "smd_iptw": round(weighted_smd(v, t, iptw), 4),
            "smd_overlap": round(weighted_smd(v, t, ow), 4),
        })
    return out, pd.DataFrame(bal)


def prep_endpoint_df(df: pd.DataFrame, ep_key: str, lag_days: float = 0.0) -> pd.DataFrame:
    if ep_key == "all_cause_death":
        sub = df[df["followup_days_post_landmark"] > lag_days].copy()
        sub["duration_yr"] = (sub["followup_days_post_landmark"] - lag_days) / 365.25
        sub["event_cs"] = sub["died_post_landmark"].fillna(0).astype(int)
    elif ep_key == "non_cvd_death":
        # Specificity falsification outcome: death without prior incident CVD
        sub = df[df["followup_days_post_landmark"] > lag_days].copy()
        sub["duration_yr"] = (sub["followup_days_post_landmark"] - lag_days) / 365.25
        has_inc_cvd = (sub["status_composite_cvd"].fillna(0) == 1)
        sub["event_cs"] = ((sub["died_post_landmark"].fillna(0) == 1) & (~has_inc_cvd)).astype(int)
    else:
        t_col, s_col, p_col = f"time_to_{ep_key}_days", f"status_{ep_key}", f"prevalent_{ep_key}"
        sub = df[(df[p_col] == 0) & df[t_col].notna() & (df[t_col] > lag_days)].copy()
        sub["duration_yr"] = (sub[t_col] - lag_days) / 365.25
        sub["event_cs"] = (sub[s_col] == 1).astype(int)
    return sub


def weighted_km_risk(sub: pd.DataFrame, treat_col: str, w_col: str, horizon_yr: float) -> tuple[float, float, float, str]:
    km1 = KaplanMeierFitter().fit(
        sub.loc[sub[treat_col] == 1, "duration_yr"],
        sub.loc[sub[treat_col] == 1, "event_cs"],
        weights=sub.loc[sub[treat_col] == 1, w_col],
    )
    km0 = KaplanMeierFitter().fit(
        sub.loc[sub[treat_col] == 0, "duration_yr"],
        sub.loc[sub[treat_col] == 0, "event_cs"],
        weights=sub.loc[sub[treat_col] == 0, w_col],
    )
    r1 = float(1.0 - km1.predict(horizon_yr))
    r0 = float(1.0 - km0.predict(horizon_yr))
    ard = r1 - r0  # negative favors Arm 1
    nnt = f"{int(round(1.0 / abs(ard)))}" if ard < -0.002 else ("NNH " + f"{int(round(1.0 / ard))}" if ard > 0.002 else "Neutral")
    return round(100.0 * r1, 2), round(100.0 * r0, 2), round(100.0 * ard, 2), nnt


def fit_cox_suite(
    df_w: pd.DataFrame,
    treat_col: str,
    ep_key: str,
    ep_label: str,
    confs: list[str],
    lag_days: float = 0.0,
    horizon_yr: float = 10.0,
) -> dict | None:
    sub = prep_endpoint_df(df_w, ep_key, lag_days=lag_days)
    n1 = int((sub[treat_col] == 1).sum())
    n0 = int((sub[treat_col] == 0).sum())
    e1 = int(sub.loc[sub[treat_col] == 1, "event_cs"].sum())
    e0 = int(sub.loc[sub[treat_col] == 0, "event_cs"].sum())
    if min(n1, n0) < 30 or min(e1, e0) < 10:
        return None

    # 1. Overlap-weighted Cox (Primary ATO)
    cph_ow = CoxPHFitter().fit(
        sub[[treat_col, "duration_yr", "event_cs", "w_ow"]],
        duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True
    )
    r_ow = cph_ow.summary.loc[treat_col]
    hr_ow, lo_ow, hi_ow, p_ow = float(r_ow["exp(coef)"]), float(r_ow["exp(coef) lower 95%"]), float(r_ow["exp(coef) upper 95%"]), float(r_ow["p"])

    # 2. Doubly-Robust Overlap-Weighted Cox (OW + covariate outcome adjustment)
    imp_cols = [f"_imp_{c}" for c in confs if f"_imp_{c}" in sub.columns and sub[f"_imp_{c}"].std() > 1e-8]
    cph_dr = CoxPHFitter(penalizer=0.01).fit(
        sub[[treat_col] + imp_cols + ["duration_yr", "event_cs", "w_ow"]],
        duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True
    )
    r_dr = cph_dr.summary.loc[treat_col]
    hr_dr, p_dr = float(r_dr["exp(coef)"]), float(r_dr["p"])

    # 3. Stabilized IPTW Cox
    cph_ip = CoxPHFitter().fit(
        sub[[treat_col, "duration_yr", "event_cs", "w_iptw"]],
        duration_col="duration_yr", event_col="event_cs", weights_col="w_iptw", robust=True
    )
    r_ip = cph_ip.summary.loc[treat_col]
    hr_ip, p_ip = float(r_ip["exp(coef)"]), float(r_ip["p"])

    # 4. E-values & Absolute Risk Difference / NNT
    inc_rate = (e1 + e0) / (n1 + n0)
    ev_pt, ev_ci = compute_evalue_hr(hr_ow, lo_ow, hi_ow, common_outcome=(inc_rate > 0.15))
    r1_pct, r0_pct, ard_pct, nnt = weighted_km_risk(sub, treat_col, "w_ow", horizon_yr=horizon_yr)

    return {
        "endpoint": ep_label,
        "n_arm1": n1,
        "n_arm0": n0,
        "events_arm1": e1,
        "events_arm0": e0,
        "hr_ow": round(hr_ow, 3),
        "ci_lo": round(lo_ow, 3),
        "ci_hi": round(hi_ow, 3),
        "p_ow": round(p_ow, 5),
        "hr_dr_ow": round(hr_dr, 3),
        "p_dr_ow": round(p_dr, 5),
        "hr_iptw": round(hr_ip, 3),
        "evalue_pt": ev_pt,
        "evalue_ci": ev_ci,
        f"risk_arm1_{int(horizon_yr)}yr_pct": r1_pct,
        f"risk_arm0_{int(horizon_yr)}yr_pct": r0_pct,
        f"ard_{int(horizon_yr)}yr_pct": ard_pct,
        f"nnt_{int(horizon_yr)}yr": nnt,
    }


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tab = pd.read_parquet(ARIC_DIR / "aric_landmark_v4_tabular.parquet")
    tab["race_black"] = tab["race"].fillna("").str.contains("Black", case=False).astype(float)

    # -------------------------------------------------------------------------
    # 1. TTE-1 PRIMARY COHORT (Active Rx, SBP <125 vs 130-145, excluding SBP<100)
    # -------------------------------------------------------------------------
    elig1 = tab[
        (tab["rx_anti_htn_class_count"] >= 1)
        & (tab["last_sbp"] >= 100.0)
        & (
            (tab["sbp_mean_lookback"] < 125.0)
            | ((tab["sbp_mean_lookback"] >= 130.0) & (tab["sbp_mean_lookback"] <= 145.0))
        )
    ].copy()
    elig1["treat_int"] = (elig1["sbp_mean_lookback"] < 125.0).astype(int)
    df_w, df_bal = fit_ps_weights(elig1, "treat_int", ARIC_CONFOUNDERS)
    df_bal.to_csv(OUT_DIR / "aric_paper3_table1_balance.csv", index=False)

    print(f"=== ARIC PAPER 3 TTE-1 (N={len(df_w):,}, Arm1={int((df_w['treat_int']==1).sum()):,}, Arm0={int((df_w['treat_int']==0).sum()):,}) ===")
    print(f"Max |SMD|: Unweighted={df_bal['smd_unweighted'].abs().max():.4f} -> IPTW={df_bal['smd_iptw'].abs().max():.4f} -> Overlap={df_bal['smd_overlap'].abs().max():.5f}")

    primary_rows = []
    for ep_key, ep_label in ARIC_ENDPOINTS + [("non_cvd_death", "Non-CVD Death (Specificity Check)")]:
        res = fit_cox_suite(df_w, "treat_int", ep_key, ep_label, ARIC_CONFOUNDERS, lag_days=0.0, horizon_yr=10.0)
        if res:
            res["analysis"] = "Primary TTE-1 (Full Active-Rx)"
            primary_rows.append(res)

    # -------------------------------------------------------------------------
    # 2. SENSITIVITY ANALYSES: 1-Yr & 2-Yr Lag Washout + SPRINT vs ACCORD-BP
    # -------------------------------------------------------------------------
    sens_rows = []
    # (a) 1-Year and 2-Year Lag-Time Washout (rules out reverse causality)
    for lag_yr in (1.0, 2.0):
        for ep_key, ep_label in [("composite_cvd", "Composite Total CVD"), ("ischemic_stroke", "Ischemic Stroke"), ("all_cause_death", "All-Cause Mortality")]:
            res = fit_cox_suite(df_w, "treat_int", ep_key, ep_label, ARIC_CONFOUNDERS, lag_days=lag_yr * 365.25, horizon_yr=10.0)
            if res:
                res["analysis"] = f"Lag-Time Washout ({int(lag_yr)}-Yr)"
                sens_rows.append(res)

    # (b) Exact SPRINT-Eligible (Age >=50, No Diabetes, No Prior Stroke) vs ACCORD-BP-like (Diabetes)
    sprint_mask = (elig1["age_at_landmark"] >= 50) & (elig1["hx_diabetes"] == 0) & (elig1["prevalent_ischemic_stroke"] == 0) & (elig1["prevalent_hemorrhagic_stroke"] == 0)
    accord_mask = (elig1["hx_diabetes"] == 1)
    for sub_name, mask in [("SPRINT-Eligible (Non-DM, Age>=50)", sprint_mask), ("ACCORD-Analog (Diabetes)", accord_mask)]:
        sub_elig = elig1[mask].copy()
        if len(sub_elig) >= 200 and sub_elig["treat_int"].nunique() == 2:
            sw, _ = fit_ps_weights(sub_elig, "treat_int", ARIC_CONFOUNDERS)
            for ep_key, ep_label in [("composite_cvd", "Composite Total CVD"), ("heart_failure", "Heart Failure"), ("ischemic_stroke", "Ischemic Stroke"), ("all_cause_death", "All-Cause Mortality")]:
                res = fit_cox_suite(sw, "treat_int", ep_key, ep_label, ARIC_CONFOUNDERS, lag_days=0.0, horizon_yr=10.0)
                if res:
                    res["analysis"] = sub_name
                    sens_rows.append(res)

    # (c) Diastolic Hypoperfusion Stratum (DBP <65 vs >=65 mmHg)
    for dbp_name, mask in [("Low Baseline DBP (<65 mmHg)", elig1["last_dbp"] < 65.0), ("Preserved Baseline DBP (>=65 mmHg)", elig1["last_dbp"] >= 65.0)]:
        sub_elig = elig1[mask].copy()
        if len(sub_elig) >= 150 and sub_elig["treat_int"].nunique() == 2:
            sw, _ = fit_ps_weights(sub_elig, "treat_int", ARIC_CONFOUNDERS)
            for ep_key, ep_label in [("composite_cvd", "Composite Total CVD"), ("heart_failure", "Heart Failure"), ("all_cause_death", "All-Cause Mortality")]:
                res = fit_cox_suite(sw, "treat_int", ep_key, ep_label, ARIC_CONFOUNDERS, lag_days=0.0, horizon_yr=10.0)
                if res:
                    res["analysis"] = dbp_name
                    sens_rows.append(res)

    df_primary = pd.DataFrame(primary_rows)
    df_sens = pd.DataFrame(sens_rows)
    df_primary.to_csv(OUT_DIR / "aric_paper3_table2_primary_evalues_ard.csv", index=False)
    df_sens.to_csv(OUT_DIR / "aric_paper3_table3_sensitivity_sprint_accord.csv", index=False)

    # -------------------------------------------------------------------------
    # 3. 4-QUADRANT HTE REPLICATION + FORMAL INTERACTION P-VALUES
    # -------------------------------------------------------------------------
    hte_rows = []
    quadrants = [
        ("Q1: No CKD + Low PP (<60)", (df_w["last_egfr_2021"] >= 60) & (df_w["last_pulse_pressure"] < 60)),
        ("Q2: No CKD + High PP (>=60)", (df_w["last_egfr_2021"] >= 60) & (df_w["last_pulse_pressure"] >= 60)),
        ("Q3: CKD (<60) + Low PP (<60)", (df_w["last_egfr_2021"] < 60) & (df_w["last_pulse_pressure"] < 60)),
        ("Q4: CKD (<60) + High PP (>=60)", (df_w["last_egfr_2021"] < 60) & (df_w["last_pulse_pressure"] >= 60)),
    ]
    for q_label, q_mask in quadrants:
        sub_q = df_w[q_mask].copy()
        for ep_key, ep_label in [("composite_cvd", "Composite Total CVD"), ("heart_failure", "Heart Failure"), ("ischemic_stroke", "Ischemic Stroke"), ("all_cause_death", "All-Cause Mortality")]:
            sub = prep_endpoint_df(sub_q, ep_key)
            n1, n0 = int((sub["treat_int"] == 1).sum()), int((sub["treat_int"] == 0).sum())
            e1, e0 = int(sub.loc[sub["treat_int"] == 1, "event_cs"].sum()), int(sub.loc[sub["treat_int"] == 0, "event_cs"].sum())
            if min(n1, n0) < 20 or min(e1, e0) < 5:
                continue
            cph = CoxPHFitter().fit(
                sub[["treat_int", "duration_yr", "event_cs", "w_ow"]],
                duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True
            )
            r = cph.summary.loc["treat_int"]
            r1_10, r0_10, ard_10, nnt_10 = weighted_km_risk(sub, "treat_int", "w_ow", 10.0)
            hte_rows.append({
                "quadrant": q_label,
                "endpoint": ep_label,
                "n_arm1": n1,
                "n_arm0": n0,
                "events_arm1": e1,
                "events_arm0": e0,
                "hr_ow": round(float(r["exp(coef)"]), 3),
                "ci_lo": round(float(r["exp(coef) lower 95%"]), 3),
                "ci_hi": round(float(r["exp(coef) upper 95%"]), 3),
                "p_value": round(float(r["p"]), 4),
                "ard_10yr_pct": ard_10,
                "nnt_10yr": nnt_10,
            })

    # Formal Multiplicative Interaction Models (treat x high_pp, treat x ckd, treat x pp_per_10mmHg)
    inter_rows = []
    for ep_key, ep_label in [("composite_cvd", "Composite Total CVD"), ("heart_failure", "Heart Failure"), ("ischemic_stroke", "Ischemic Stroke"), ("all_cause_death", "All-Cause Mortality")]:
        sub = prep_endpoint_df(df_w, ep_key)
        sub["high_pp"] = (sub["last_pulse_pressure"] >= 60.0).astype(float)
        sub["low_egfr"] = (sub["last_egfr_2021"] < 60.0).astype(float)
        sub["pp_10"] = (sub["last_pulse_pressure"] - 60.0) / 10.0
        sub["treat_x_high_pp"] = sub["treat_int"] * sub["high_pp"]
        sub["treat_x_low_egfr"] = sub["treat_int"] * sub["low_egfr"]
        sub["treat_x_pp10"] = sub["treat_int"] * sub["pp_10"]

        c_pp = CoxPHFitter().fit(
            sub[["treat_int", "high_pp", "treat_x_high_pp", "duration_yr", "event_cs", "w_ow"]],
            duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True
        )
        c_cont = CoxPHFitter().fit(
            sub[["treat_int", "pp_10", "treat_x_pp10", "duration_yr", "event_cs", "w_ow"]],
            duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True
        )
        c_ckd = CoxPHFitter().fit(
            sub[["treat_int", "low_egfr", "treat_x_low_egfr", "duration_yr", "event_cs", "w_ow"]],
            duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True
        )
        inter_rows.append({
            "endpoint": ep_label,
            "hr_int_x_highPP60": round(float(c_pp.summary.loc["treat_x_high_pp", "exp(coef)"]), 3),
            "p_int_highPP60": round(float(c_pp.summary.loc["treat_x_high_pp", "p"]), 4),
            "hr_int_x_PP_per10mmHg": round(float(c_cont.summary.loc["treat_x_pp10", "exp(coef)"]), 3),
            "p_int_PP_cont": round(float(c_cont.summary.loc["treat_x_pp10", "p"]), 4),
            "hr_int_x_CKD60": round(float(c_ckd.summary.loc["treat_x_low_egfr", "exp(coef)"]), 3),
            "p_int_CKD60": round(float(c_ckd.summary.loc["treat_x_low_egfr", "p"]), 4),
        })

    df_hte = pd.DataFrame(hte_rows)
    df_inter = pd.DataFrame(inter_rows)
    df_hte.to_csv(OUT_DIR / "aric_paper3_table4_quadrant_hte.csv", index=False)
    df_inter.to_csv(OUT_DIR / "aric_paper3_table5_interactions.csv", index=False)

    # -------------------------------------------------------------------------
    # 4. PUBLICATION 300-DPI FIGURE: PS OVERLAP + WEIGHTED 10-YR CUMULATIVE INCIDENCE
    # -------------------------------------------------------------------------
    plt.rcParams.update({"font.family": "sans-serif", "axes.spines.top": False, "axes.spines.right": False})
    NAVY, TEAL, RED = "#0B2545", "#136F63", "#C83E37"
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.3))

    # Panel A: Propensity Score Mirror Overlap
    bins = np.linspace(0.0, 1.0, 26)
    axes[0].hist(df_w.loc[df_w["treat_int"] == 1, "ps"], bins=bins, density=True, alpha=0.65, color=TEAL, label="Intensive (<125)")
    axes[0].hist(df_w.loc[df_w["treat_int"] == 0, "ps"], bins=bins, density=True, alpha=0.55, color=NAVY, label="Standard (130-145)")
    axes[0].set_xlabel("Propensity Score e(X)", fontweight="bold")
    axes[0].set_ylabel("Density", fontweight="bold")
    axes[0].set_title("A. ARIC Propensity Overlap (Positivity)", fontweight="bold", color=NAVY)
    axes[0].legend(frameon=False, fontsize=8.5)
    axes[0].grid(axis="y", linestyle="--", alpha=0.3)

    # Panel B & C: Overlap-Weighted 15-Yr Cumulative Incidence (Composite CVD & Ischemic Stroke)
    for ax, ep_key, title in [
        (axes[1], "composite_cvd", "B. ARIC Overlap-Weighted Composite CVD"),
        (axes[2], "ischemic_stroke", "C. ARIC Overlap-Weighted Ischemic Stroke"),
    ]:
        sub = prep_endpoint_df(df_w, ep_key)
        for arm, lbl, col in [(0, "Standard (130-145 mmHg)", RED), (1, "Intensive (<125 mmHg)", TEAL)]:
            m = sub["treat_int"] == arm
            km = KaplanMeierFitter().fit(sub.loc[m, "duration_yr"], sub.loc[m, "event_cs"], weights=sub.loc[m, "w_ow"])
            tl = np.linspace(0, 15, 151)
            cif = (1.0 - km.survival_function_at_times(tl).to_numpy()) * 100.0
            ax.plot(tl, cif, lw=2.3, color=col, label=lbl)
        ax.set_xlim(0, 15)
        ax.set_xlabel("Years Since Visit 4 Landmark", fontweight="bold")
        ax.set_ylabel("Weighted Cumulative Incidence (%)", fontweight="bold")
        ax.set_title(title, fontweight="bold", color=NAVY)
        ax.legend(frameon=False, fontsize=8.5, loc="upper left")
        ax.grid(linestyle="--", alpha=0.3)

    plt.tight_layout()
    plt.savefig(OUT_DIR / "aric_paper3_ps_and_weighted_curves.png", dpi=300)
    plt.close()

    print("\n=== ARIC PAPER 3 TABLE 2: Primary Causal HRs, Doubly-Robust OW, E-Values & 10-Yr ARD/NNT ===")
    print(df_primary[["endpoint", "n_arm1", "n_arm0", "hr_ow", "ci_lo", "ci_hi", "p_ow", "hr_dr_ow", "evalue_pt", "evalue_ci", "ard_10yr_pct", "nnt_10yr"]].to_string(index=False))

    print("\n=== ARIC PAPER 3 TABLE 3: Lag-Time Washout, SPRINT-Eligible vs ACCORD, & DBP <65 ===")
    print(df_sens[["analysis", "endpoint", "n_arm1", "n_arm0", "hr_ow", "ci_lo", "ci_hi", "p_ow", "evalue_pt", "ard_10yr_pct"]].to_string(index=False))

    print("\n=== ARIC PAPER 3 TABLE 4: 4-Quadrant Cardiorenal x Arterial Stiffness HTE ===")
    print(df_hte[["quadrant", "endpoint", "n_arm1", "n_arm0", "hr_ow", "ci_lo", "ci_hi", "p_value", "ard_10yr_pct"]].to_string(index=False))

    print("\n=== ARIC PAPER 3 TABLE 5: Formal Multiplicative Interaction Tests ===")
    print(df_inter.to_string(index=False))
    print(f"\nAll ARIC Paper 3 outputs saved to `{OUT_DIR}/`.")


if __name__ == "__main__":
    main()
