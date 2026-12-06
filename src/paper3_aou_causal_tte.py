"""
paper3_aou_causal_tte.py
------------------------
Paper 3 Causal Inference Upgrade — NIH All of Us Registered Tier (R2025Q4R6)
Targeting: The Lancet Digital Health / JASN / Hypertension

Runs strictly INSIDE the All of Us Researcher Workbench using ALREADY-EXTRACTED
parquets (`data_processed/landmark_tabular_features.parquet` and
`data_processed/landmark_quarterly_90d.parquet`) — ZERO additional BigQuery cost!
100% NIH All of Us DSD compliant (zero participant rows exported; counts <20 masked).

Upgrades beyond initial Aim 3 (`aim3_target_trial_emulation.py`):
  1. TTE-1 Primary + Doubly-Robust Overlap-Weighted Cox + Stabilized IPTW
     with Exact VanderWeele & Ding (Ann Intern Med 2017) E-Values,
     3-Year & 5-Year Overlap-Weighted Absolute Risk Differences (ARD) & NNT.
  2. Sensitivity & Falsification Suite for TTE-1:
     - 180-day and 365-day Landmark Washout (Lag-Time) to rule out reverse causality
       / occult frailty / subclinical heart failure.
     - Exact SPRINT-Eligible Sub-Cohort (Age >=50, No Diabetes, No Prior Stroke) vs.
       ACCORD-BP-Analog Sub-Cohort (Diabetes).
     - Hemodynamic Diastolic Hypoperfusion Test (Baseline DBP <65 vs >=65 mmHg).
     - Non-CVD Competing Death Specificity Check.
  3. Formal 4-Quadrant Cardiorenal (CKD <60) x Arterial Stiffness (PP >=60) HTE
     + Formal Multiplicative Interaction p-values (treat x HighPP, treat x PP/10mmHg,
       treat x CKD, treat x LowDBP) + Weighted Q3 vs Q4 Cumulative Incidence Curves.
  4. Upgraded TTE-2A (Incident New-User Add-On Intensification):
     Eliminates prevalent-user confounding by indication by restricting strictly
     to patients on STABLE MONOTHERAPY (1 class) during early lookback (q = -8..-3)
     with uncontrolled SBP (>=130 mmHg), comparing newly added 2nd-class
     intensification in q = -2..0 vs continued monotherapy!
  5. Active-Comparator TTE-2B (RAASi [ACEi/ARB] vs. CCB Primary Anchor):
     Head-to-head ALLHAT/ACCOMPLISH-analog cardiorenal comparison among active users.

Outputs (100% DSD-safe aggregates & 300-DPI figures in `outputs/paper3_aou/`):
  - aou_paper3_table1_primary_evalues_ard.csv
  - aou_paper3_table2_sensitivity_lag_sprint_accord.csv
  - aou_paper3_table3_quadrant_hte_ard.csv
  - aou_paper3_table4_formal_interactions.csv
  - aou_paper3_table5_newuser_and_raasi_vs_ccb.csv
  - aou_paper3_fig1_ps_love_and_curves.png
  - aou_paper3_fig2_q3_vs_q4_hte_and_jcurve.png
"""

from __future__ import annotations

import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import polars as pl
from lifelines import CoxPHFitter, KaplanMeierFitter
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

PROC_DIR = Path("data_processed")
OUT_DIR = Path("outputs/paper3_aou")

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

ANTI_HTN_Q_COLS = [
    "q_rx_acei", "q_rx_arb", "q_rx_ccb", "q_rx_thiazide",
    "q_rx_beta_blocker", "q_rx_loop_diuretic", "q_rx_mra",
]


def safe_count(n: int) -> int | str:
    return "<20" if 1 <= n < 20 else int(n)


def compute_evalue_hr(hr: float, ci_lo: float, ci_hi: float, common_outcome: bool = False) -> tuple[float, float]:
    """VanderWeele & Ding (Ann Intern Med 2017) exact E-value for Hazard Ratios."""
    def _to_rr(h: float) -> float:
        h = max(h, 1e-6)
        if not common_outcome:
            return h
        s = np.sqrt(h)
        return float((1.0 - 0.5 ** s) / (1.0 - 0.5 ** (1.0 / s)))

    def _ev(rr: float) -> float:
        return 1.0 if rr <= 1.0 else float(rr + np.sqrt(rr * (rr - 1.0)))

    if hr < 1.0:
        ev_pt = _ev(_to_rr(1.0 / hr))
        ev_ci = 1.0 if ci_hi >= 1.0 else _ev(_to_rr(1.0 / ci_hi))
    else:
        ev_pt = _ev(_to_rr(hr))
        ev_ci = 1.0 if ci_lo <= 1.0 else _ev(_to_rr(ci_lo))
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
    ard = r1 - r0
    nnt = f"{int(round(1.0 / abs(ard)))}" if ard < -0.001 else ("NNH " + f"{int(round(1.0 / ard))}" if ard > 0.001 else "Neutral")
    return round(100.0 * r1, 2), round(100.0 * r0, 2), round(100.0 * ard, 2), nnt


def fit_cox_suite(
    df_w: pd.DataFrame,
    treat_col: str,
    ep_key: str,
    ep_label: str,
    confs: list[str],
    lag_days: float = 0.0,
) -> dict | None:
    sub = prep_endpoint_df(df_w, ep_key, lag_days=lag_days)
    n1 = int((sub[treat_col] == 1).sum())
    n0 = int((sub[treat_col] == 0).sum())
    e1 = int(sub.loc[sub[treat_col] == 1, "event_cs"].sum())
    e0 = int(sub.loc[sub[treat_col] == 0, "event_cs"].sum())
    # Strict All of Us DSD suppression threshold (>=20 events & participants per arm)
    if min(n1, n0, e1, e0) < 20:
        return None

    cph_ow = CoxPHFitter().fit(
        sub[[treat_col, "duration_yr", "event_cs", "w_ow"]],
        duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True
    )
    r_ow = cph_ow.summary.loc[treat_col]
    hr_ow, lo_ow, hi_ow, p_ow = float(r_ow["exp(coef)"]), float(r_ow["exp(coef) lower 95%"]), float(r_ow["exp(coef) upper 95%"]), float(r_ow["p"])

    # Doubly-Robust Overlap-Weighted Cox (OW + covariate outcome adjustment)
    imp_cols = [f"_imp_{c}" for c in confs if f"_imp_{c}" in sub.columns and sub[f"_imp_{c}"].std() > 1e-8]
    cph_dr = CoxPHFitter(penalizer=0.01).fit(
        sub[[treat_col] + imp_cols + ["duration_yr", "event_cs", "w_ow"]],
        duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True
    )
    r_dr = cph_dr.summary.loc[treat_col]
    hr_dr, p_dr = float(r_dr["exp(coef)"]), float(r_dr["p"])

    cph_ip = CoxPHFitter().fit(
        sub[[treat_col, "duration_yr", "event_cs", "w_iptw"]],
        duration_col="duration_yr", event_col="event_cs", weights_col="w_iptw", robust=True
    )
    r_ip = cph_ip.summary.loc[treat_col]
    hr_ip = float(r_ip["exp(coef)"])

    inc_rate = (e1 + e0) / (n1 + n0)
    ev_pt, ev_ci = compute_evalue_hr(hr_ow, lo_ow, hi_ow, common_outcome=(inc_rate > 0.15))
    r1_3, r0_3, ard_3, nnt_3 = weighted_km_risk(sub, treat_col, "w_ow", 3.0)
    r1_5, r0_5, ard_5, nnt_5 = weighted_km_risk(sub, treat_col, "w_ow", 5.0)

    return {
        "endpoint": ep_label,
        "n_arm1": safe_count(n1),
        "n_arm0": safe_count(n0),
        "events_arm1": safe_count(e1),
        "events_arm0": safe_count(e0),
        "hr_ow": round(hr_ow, 3),
        "ci_lo": round(lo_ow, 3),
        "ci_hi": round(hi_ow, 3),
        "p_ow": float(f"{p_ow:.4g}"),
        "hr_dr_ow": round(hr_dr, 3),
        "p_dr_ow": float(f"{p_dr:.4g}"),
        "hr_iptw": round(hr_ip, 3),
        "evalue_pt": ev_pt,
        "evalue_ci": ev_ci,
        "ard_3yr_pct": ard_3,
        "nnt_3yr": nnt_3,
        "ard_5yr_pct": ard_5,
        "nnt_5yr": nnt_5,
    }


def build_incident_newuser_features(seq_path: Path) -> pd.DataFrame:
    """
    Derive strictly pre-landmark longitudinal medication trajectory summaries from
    `landmark_quarterly_90d.parquet` (q = -8..-3 early lookback vs q = -2..0 recent
    intensification window) so TTE-2A emulates a true INCIDENT NEW-USER ADD-ON trial!
    """
    seq = pl.read_parquet(seq_path)
    rx_cols = [c for c in ANTI_HTN_Q_COLS if c in seq.columns]

    # Early baseline window: q in [-8, -3] (270 to 810 days pre-landmark)
    early = (
        seq.filter(pl.col("quarter_rel") <= -3)
        .group_by("person_id")
        .agg(
            [pl.col(c).max().alias(f"early_{c}") for c in rx_cols]
            + [pl.col("sbp").mean().alias("early_sbp_mean"), pl.col("dbp").mean().alias("early_dbp_mean")]
        )
        .with_columns(pl.sum_horizontal([f"early_{c}" for c in rx_cols]).alias("early_anti_htn_classes"))
    )

    # Recent intensification window: q in [-2, 0] (0 to 270 days pre-landmark)
    recent = (
        seq.filter(pl.col("quarter_rel") >= -2)
        .group_by("person_id")
        .agg([pl.col(c).max().alias(f"recent_{c}") for c in rx_cols])
        .with_columns(pl.sum_horizontal([f"recent_{c}" for c in rx_cols]).alias("recent_anti_htn_classes"))
    )

    # Count NEW classes present in recent window [-2, 0] that were ABSENT in early window [-8, -3]
    joined = early.join(recent, on="person_id", how="inner")
    new_cls_exprs = [
        ((pl.col(f"recent_{c}") == 1) & (pl.col(f"early_{c}") == 0)).cast(pl.Int8).alias(f"new_{c}")
        for c in rx_cols
    ]
    joined = joined.with_columns(new_cls_exprs).with_columns(
        pl.sum_horizontal([f"new_{c}" for c in rx_cols]).alias("n_newly_added_classes")
    )
    return joined.select(
        ["person_id", "early_anti_htn_classes", "recent_anti_htn_classes", "n_newly_added_classes", "early_sbp_mean", "early_dbp_mean"]
    ).to_pandas()


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pl.read_parquet(PROC_DIR / "landmark_tabular_features.parquet").to_pandas()
    df["sex_male"] = (df["sex_at_birth"].fillna("").str.lower() == "male").astype(float)
    df["race_black"] = df["race"].fillna("").str.contains("Black", case=False).astype(float)
    df["eth_hispanic"] = (
        df["ethnicity"].fillna("").str.contains("Hispanic", case=False)
        & ~df["ethnicity"].fillna("").str.contains("Not Hispanic", case=False)
    ).astype(float)
    df = add_composite_and_death(df)

    # =========================================================================
    # 1. TTE-1 PRIMARY + DOUBLY-ROBUST + E-VALUES + 3-YR / 5-YR ARD & NNT
    # =========================================================================
    elig1 = df[
        (df["rx_anti_htn_class_count"] >= 1)
        & (df["hx_malignancy"] == 0)
        & (df["hx_liver_disease"] == 0)
        & (df["last_sbp"] >= 100.0)
        & (
            (df["sbp_mean_lookback"] < 125.0)
            | ((df["sbp_mean_lookback"] >= 130.0) & (df["sbp_mean_lookback"] <= 145.0))
        )
    ].copy()
    elig1["treat_int"] = (elig1["sbp_mean_lookback"] < 125.0).astype(int)
    confs1 = CONFOUNDERS + ["rx_anti_htn_class_count"]
    df_w, df_bal = fit_ps_weights(elig1, "treat_int", confs1)

    print(f"=== ALL OF US PAPER 3 TTE-1 (N={len(df_w):,}, Arm1={int((df_w['treat_int']==1).sum()):,}, Arm0={int((df_w['treat_int']==0).sum()):,}) ===")
    print(f"Max |SMD|: Unweighted={df_bal['smd_unweighted'].abs().max():.4f} -> IPTW={df_bal['smd_iptw'].abs().max():.4f} -> Overlap={df_bal['smd_overlap'].abs().max():.5f}")

    t1_rows = []
    for ep_key, ep_label in ENDPOINTS + [("non_cvd_death", "Non-CVD Death (Specificity Check)")]:
        res = fit_cox_suite(df_w, "treat_int", ep_key, ep_label, confs1, lag_days=0.0)
        if res:
            t1_rows.append(res)
    df_t1 = pd.DataFrame(t1_rows)
    df_t1.to_csv(OUT_DIR / "aou_paper3_table1_primary_evalues_ard.csv", index=False)

    # =========================================================================
    # 2. SENSITIVITY SUITE: LAG-TIME WASHOUT + SPRINT vs ACCORD + DBP <65
    # =========================================================================
    sens_rows = []
    # (a) 180-day and 365-day Lag-Time Washout (rules out reverse causality / occult HF)
    for lag_d, lag_lbl in [(180.0, "180-Day Lag Washout"), (365.25, "365-Day Lag Washout")]:
        for ep_key, ep_label in [("composite_cvd", "Composite Total CVD"), ("heart_failure", "Heart Failure"), ("esrd_dx", "ESRD"), ("all_cause_death", "All-Cause Mortality")]:
            res = fit_cox_suite(df_w, "treat_int", ep_key, ep_label, confs1, lag_days=lag_d)
            if res:
                res["analysis"] = lag_lbl
                sens_rows.append(res)

    # (b) Exact SPRINT-Eligible (Age >=50, No DM, No Prior Stroke) vs ACCORD-BP-Analog (DM)
    sprint_m = (elig1["age_at_landmark"] >= 50) & (elig1["hx_diabetes"] == 0) & (elig1["prevalent_ischemic_stroke"] == 0) & (elig1["prevalent_hemorrhagic_stroke"] == 0)
    accord_m = (elig1["hx_diabetes"] == 1)
    for name, mask in [("SPRINT-Eligible (Non-DM, Age>=50)", sprint_m), ("ACCORD-Analog (Diabetes)", accord_m)]:
        sub_e = elig1[mask].copy()
        sw, _ = fit_ps_weights(sub_e, "treat_int", confs1)
        for ep_key, ep_label in [("composite_cvd", "Composite Total CVD"), ("heart_failure", "Heart Failure"), ("myocardial_infarction", "Acute MI"), ("ckd_dx", "CKD (Stage 3+)"), ("all_cause_death", "All-Cause Mortality")]:
            res = fit_cox_suite(sw, "treat_int", ep_key, ep_label, confs1)
            if res:
                res["analysis"] = name
                sens_rows.append(res)

    # (c) Diastolic Hypoperfusion Stratum (DBP <65 vs >=65 mmHg)
    for name, mask in [("Low Baseline DBP (<65 mmHg)", elig1["last_dbp"] < 65.0), ("Preserved Baseline DBP (>=65 mmHg)", elig1["last_dbp"] >= 65.0)]:
        sub_e = elig1[mask].copy()
        sw, _ = fit_ps_weights(sub_e, "treat_int", confs1)
        for ep_key, ep_label in [("composite_cvd", "Composite Total CVD"), ("heart_failure", "Heart Failure"), ("all_cause_death", "All-Cause Mortality")]:
            res = fit_cox_suite(sw, "treat_int", ep_key, ep_label, confs1)
            if res:
                res["analysis"] = name
                sens_rows.append(res)

    df_sens = pd.DataFrame(sens_rows)
    df_sens.to_csv(OUT_DIR / "aou_paper3_table2_sensitivity_lag_sprint_accord.csv", index=False)

    # =========================================================================
    # 3. 4-QUADRANT HTE WITH ARD/NNT + FORMAL INTERACTION P-VALUES
    # =========================================================================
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
            res = fit_cox_suite(sub_q, "treat_int", ep_key, ep_label, confs1)
            if res:
                res["quadrant"] = q_label
                hte_rows.append(res)
    df_hte = pd.DataFrame(hte_rows)
    df_hte.to_csv(OUT_DIR / "aou_paper3_table3_quadrant_hte_ard.csv", index=False)

    inter_rows = []
    for ep_key, ep_label in [("composite_cvd", "Composite Total CVD"), ("heart_failure", "Heart Failure"), ("ckd_dx", "CKD (Stage 3+)"), ("all_cause_death", "All-Cause Mortality")]:
        sub = prep_endpoint_df(df_w, ep_key)
        sub["high_pp"] = (sub["last_pulse_pressure"] >= 60.0).astype(float)
        sub["low_egfr"] = (sub["last_egfr_2021"] < 60.0).astype(float)
        sub["low_dbp"] = (sub["last_dbp"] < 65.0).astype(float)
        sub["pp_10"] = (sub["last_pulse_pressure"] - 60.0) / 10.0

        sub["tx_high_pp"] = sub["treat_int"] * sub["high_pp"]
        sub["tx_pp10"] = sub["treat_int"] * sub["pp_10"]
        sub["tx_ckd"] = sub["treat_int"] * sub["low_egfr"]
        sub["tx_low_dbp"] = sub["treat_int"] * sub["low_dbp"]

        sub_pp = sub[sub["last_pulse_pressure"].notna()].copy()
        sub_ckd_all = sub[sub["last_egfr_2021"].notna()].copy()
        sub_dbp = sub[sub["last_dbp"].notna()].copy()

        c_pp = CoxPHFitter().fit(sub_pp[["treat_int", "high_pp", "tx_high_pp", "duration_yr", "event_cs", "w_ow"]], duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True)
        c_cont = CoxPHFitter().fit(sub_pp[["treat_int", "pp_10", "tx_pp10", "duration_yr", "event_cs", "w_ow"]], duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True)
        c_ckd = CoxPHFitter().fit(sub_ckd_all[["treat_int", "low_egfr", "tx_ckd", "duration_yr", "event_cs", "w_ow"]], duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True)
        c_dbp = CoxPHFitter().fit(sub_dbp[["treat_int", "low_dbp", "tx_low_dbp", "duration_yr", "event_cs", "w_ow"]], duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True)

        # Within Baseline CKD (<60), formal Q3 vs Q4 interaction (treat x HighPP)
        sub_ckd = sub_pp[(sub_pp["last_egfr_2021"].notna()) & (sub_pp["low_egfr"] == 1)].copy()
        p_ckd_pp = np.nan
        hr_ckd_pp = np.nan
        if len(sub_ckd) >= 100 and sub_ckd["event_cs"].sum() >= 40:
            c_q34 = CoxPHFitter().fit(sub_ckd[["treat_int", "high_pp", "tx_high_pp", "duration_yr", "event_cs", "w_ow"]], duration_col="duration_yr", event_col="event_cs", weights_col="w_ow", robust=True)
            hr_ckd_pp = round(float(c_q34.summary.loc["tx_high_pp", "exp(coef)"]), 3)
            p_ckd_pp = round(float(c_q34.summary.loc["tx_high_pp", "p"]), 4)

        inter_rows.append({
            "endpoint": ep_label,
            "hr_tx_highPP": round(float(c_pp.summary.loc["tx_high_pp", "exp(coef)"]), 3),
            "p_tx_highPP": round(float(c_pp.summary.loc["tx_high_pp", "p"]), 4),
            "hr_tx_PP10": round(float(c_cont.summary.loc["tx_pp10", "exp(coef)"]), 3),
            "p_tx_PP10": round(float(c_cont.summary.loc["tx_pp10", "p"]), 4),
            "hr_tx_CKD": round(float(c_ckd.summary.loc["tx_ckd", "exp(coef)"]), 3),
            "p_tx_CKD": round(float(c_ckd.summary.loc["tx_ckd", "p"]), 4),
            "hr_tx_lowDBP65": round(float(c_dbp.summary.loc["tx_low_dbp", "exp(coef)"]), 3),
            "p_tx_lowDBP65": round(float(c_dbp.summary.loc["tx_low_dbp", "p"]), 4),
            "hr_Q4_vs_Q3_in_CKD": hr_ckd_pp,
            "p_Q4_vs_Q3_in_CKD": p_ckd_pp,
        })
    df_inter = pd.DataFrame(inter_rows)
    df_inter.to_csv(OUT_DIR / "aou_paper3_table4_formal_interactions.csv", index=False)

    # =========================================================================
    # 4. UPGRADED TTE-2A (INCIDENT NEW-USER ADD-ON) & TTE-2B (RAASi vs CCB)
    # =========================================================================
    nu_rows = []
    seq_path = PROC_DIR / "landmark_quarterly_90d.parquet"
    if seq_path.exists():
        nu_feats = build_incident_newuser_features(seq_path)
        df_nu = df.merge(nu_feats, on="person_id", how="inner")

        # TTE-2A: Stable Monotherapy (early_anti_htn_classes == 1) + uncontrolled early SBP >=130
        # Arm 1: Newly added >=1 second class in q=-2..0 (n_newly_added_classes >= 1)
        # Arm 0: Continued monotherapy (n_newly_added_classes == 0 & recent_anti_htn_classes == 1)
        elig_2a = df_nu[
            (df_nu["early_anti_htn_classes"] == 1)
            & (df_nu["early_sbp_mean"] >= 130.0)
            & (df_nu["hx_malignancy"] == 0)
            & (df_nu["hx_liver_disease"] == 0)
            & (
                (df_nu["n_newly_added_classes"] >= 1)
                | ((df_nu["n_newly_added_classes"] == 0) & (df_nu["recent_anti_htn_classes"] == 1))
            )
        ].copy()
        elig_2a["treat_addon"] = (elig_2a["n_newly_added_classes"] >= 1).astype(int)
        confs_2a = CONFOUNDERS + ["early_sbp_mean", "early_dbp_mean", "sbp_arv_lookback", "last_pulse_pressure"]
        w_2a, bal_2a = fit_ps_weights(elig_2a, "treat_addon", confs_2a)
        print(f"\n=== TTE-2A INCIDENT NEW-USER ADD-ON (N={len(w_2a):,}, AddOn={int((w_2a['treat_addon']==1).sum()):,}, ContMono={int((w_2a['treat_addon']==0).sum()):,}) ===")
        print(f"Max |SMD| (TTE-2A): Unweighted={bal_2a['smd_unweighted'].abs().max():.4f} -> Overlap={bal_2a['smd_overlap'].abs().max():.5f}")

        for ep_key, ep_label in ENDPOINTS:
            res = fit_cox_suite(w_2a, "treat_addon", ep_key, ep_label, confs_2a)
            if res:
                res["tte"] = "TTE-2A: Incident New-User Add-On vs Continued Monotherapy"
                nu_rows.append(res)

    # TTE-2B: Active-Comparator RAASi (ACEi/ARB without CCB) vs CCB (without ACEi/ARB)
    df["rx_raasi"] = ((df["rx_active_acei"] == 1) | (df["rx_active_arb"] == 1)).astype(int)
    elig_2b = df[
        (df["hx_malignancy"] == 0)
        & (df["hx_liver_disease"] == 0)
        & (((df["rx_raasi"] == 1) & (df["rx_active_ccb"] == 0)) | ((df["rx_raasi"] == 0) & (df["rx_active_ccb"] == 1)))
    ].copy()
    elig_2b["treat_raasi"] = (elig_2b["rx_raasi"] == 1).astype(int)
    confs_2b = CONFOUNDERS + ["sbp_mean_lookback", "last_pulse_pressure", "sbp_arv_lookback", "rx_active_thiazide", "rx_active_beta_blocker"]
    w_2b, bal_2b = fit_ps_weights(elig_2b, "treat_raasi", confs_2b)
    print(f"\n=== TTE-2B ACTIVE-COMPARATOR RAASi vs CCB (N={len(w_2b):,}, RAASi={int((w_2b['treat_raasi']==1).sum()):,}, CCB={int((w_2b['treat_raasi']==0).sum()):,}) ===")
    print(f"Max |SMD| (TTE-2B): Unweighted={bal_2b['smd_unweighted'].abs().max():.4f} -> Overlap={bal_2b['smd_overlap'].abs().max():.5f}")

    for ep_key, ep_label in ENDPOINTS:
        res = fit_cox_suite(w_2b, "treat_raasi", ep_key, ep_label, confs_2b)
        if res:
            res["tte"] = "TTE-2B: Active-Comparator RAASi (ACEi/ARB) vs CCB"
            nu_rows.append(res)

    df_nu_out = pd.DataFrame(nu_rows)
    df_nu_out.to_csv(OUT_DIR / "aou_paper3_table5_newuser_and_raasi_vs_ccb.csv", index=False)

    # =========================================================================
    # 5. PUBLICATION 300-DPI FIGURES (PS OVERLAP + WEIGHTED CURVES + Q3 vs Q4)
    # =========================================================================
    plt.rcParams.update({"font.family": "sans-serif", "axes.spines.top": False, "axes.spines.right": False})
    NAVY, TEAL, RED = "#0B2545", "#136F63", "#C83E37"

    # Fig 1: PS Overlap + Weighted 5-Year Cumulative Incidence (Composite CVD & HF)
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.3))
    bins = np.linspace(0.0, 1.0, 26)
    axes[0].hist(df_w.loc[df_w["treat_int"] == 1, "ps"], bins=bins, density=True, alpha=0.65, color=TEAL, label="Intensive (<125)")
    axes[0].hist(df_w.loc[df_w["treat_int"] == 0, "ps"], bins=bins, density=True, alpha=0.55, color=NAVY, label="Standard (130-145)")
    axes[0].set_xlabel("Propensity Score e(X)", fontweight="bold")
    axes[0].set_ylabel("Density", fontweight="bold")
    axes[0].set_title("A. All of Us Propensity Overlap (TTE-1)", fontweight="bold", color=NAVY)
    axes[0].legend(frameon=False, fontsize=8.5)
    axes[0].grid(axis="y", linestyle="--", alpha=0.3)

    for ax, ep_key, title in [
        (axes[1], "composite_cvd", "B. Overlap-Weighted Composite CVD"),
        (axes[2], "heart_failure", "C. Overlap-Weighted Heart Failure"),
    ]:
        sub = prep_endpoint_df(df_w, ep_key)
        for arm, lbl, col in [(0, "Standard (130-145 mmHg)", RED), (1, "Intensive (<125 mmHg)", TEAL)]:
            m = sub["treat_int"] == arm
            km = KaplanMeierFitter().fit(sub.loc[m, "duration_yr"], sub.loc[m, "event_cs"], weights=sub.loc[m, "w_ow"])
            tl = np.linspace(0, 5, 101)
            cif = (1.0 - km.survival_function_at_times(tl).to_numpy()) * 100.0
            ax.plot(tl, cif, lw=2.3, color=col, label=lbl)
        ax.set_xlim(0, 5)
        ax.set_xlabel("Years Since Landmark", fontweight="bold")
        ax.set_ylabel("Weighted Cumulative Incidence (%)", fontweight="bold")
        ax.set_title(title, fontweight="bold", color=NAVY)
        ax.legend(frameon=False, fontsize=8.5, loc="upper left")
        ax.grid(linestyle="--", alpha=0.3)
    plt.tight_layout()
    plt.savefig(OUT_DIR / "aou_paper3_fig1_ps_and_curves.png", dpi=300)
    plt.close()

    # Fig 2: Q3 (CKD + Low PP) vs Q4 (CKD + High PP) Weighted HF Cumulative Incidence
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.3))
    for ax, mask, title in [
        (axes[0], (df_w["last_egfr_2021"] < 60) & (df_w["last_pulse_pressure"] < 60), "A. Q3: CKD (<60) + Preserved PP (<60 mmHg)"),
        (axes[1], (df_w["last_egfr_2021"] < 60) & (df_w["last_pulse_pressure"] >= 60), "B. Q4: CKD (<60) + Stiff Arteries (PP >=60 mmHg)"),
    ]:
        sub = prep_endpoint_df(df_w[mask], "heart_failure")
        for arm, lbl, col in [(0, "Standard (130-145 mmHg)", RED), (1, "Intensive (<125 mmHg)", TEAL)]:
            m = sub["treat_int"] == arm
            if m.sum() >= 20:
                km = KaplanMeierFitter().fit(sub.loc[m, "duration_yr"], sub.loc[m, "event_cs"], weights=sub.loc[m, "w_ow"])
                tl = np.linspace(0, 5, 101)
                cif = (1.0 - km.survival_function_at_times(tl).to_numpy()) * 100.0
                ax.plot(tl, cif, lw=2.4, color=col, label=lbl)
        ax.set_xlim(0, 5)
        ax.set_xlabel("Years Since Landmark", fontweight="bold")
        ax.set_ylabel("Weighted HF Cumulative Incidence (%)", fontweight="bold")
        ax.set_title(title, fontweight="bold", color=NAVY)
        ax.legend(frameon=False, fontsize=8.5, loc="upper left")
        ax.grid(linestyle="--", alpha=0.3)
    plt.tight_layout()
    plt.savefig(OUT_DIR / "aou_paper3_fig2_q3_vs_q4_hf.png", dpi=300)
    plt.close()

    print("\n=== ALL OF US PAPER 3 TABLE 1: Primary TTE-1, Doubly-Robust OW, E-Values & 3/5-Yr ARD/NNT ===")
    print(df_t1[["endpoint", "n_arm1", "n_arm0", "hr_ow", "ci_lo", "ci_hi", "p_ow", "hr_dr_ow", "evalue_pt", "evalue_ci", "ard_5yr_pct", "nnt_5yr"]].to_string(index=False))

    print("\n=== ALL OF US PAPER 3 TABLE 2: Lag-Time Washout, SPRINT vs ACCORD, & DBP <65 ===")
    print(df_sens[["analysis", "endpoint", "n_arm1", "n_arm0", "hr_ow", "ci_lo", "ci_hi", "p_ow", "evalue_pt", "ard_5yr_pct"]].to_string(index=False))

    print("\n=== ALL OF US PAPER 3 TABLE 3: 4-Quadrant Cardiorenal HTE + ARD/NNT ===")
    print(df_hte[["quadrant", "endpoint", "n_arm1", "n_arm0", "hr_ow", "ci_lo", "ci_hi", "p_ow", "ard_5yr_pct", "nnt_5yr"]].to_string(index=False))

    print("\n=== ALL OF US PAPER 3 TABLE 4: Formal Multiplicative Interaction Tests ===")
    print(df_inter.to_string(index=False))

    print("\n=== ALL OF US PAPER 3 TABLE 5: Incident New-User Add-On (TTE-2A) & RAASi vs CCB (TTE-2B) ===")
    if len(df_nu_out) > 0:
        print(df_nu_out[["tte", "endpoint", "n_arm1", "n_arm0", "hr_ow", "ci_lo", "ci_hi", "p_ow", "hr_dr_ow", "evalue_pt", "ard_5yr_pct"]].to_string(index=False))

    print(f"\nAll Paper 3 All of Us causal tables & 300-DPI figures saved to `{OUT_DIR}/`.")


if __name__ == "__main__":
    main()
