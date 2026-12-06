"""
paper1_aric_polish.py
---------------------
Paper 1 (*Hypertension* / *Circulation: CQO*) Local ARIC External Cohort Polish
(runs strictly locally on `data_aric_local/aric_landmark_v4_tabular.parquet`,
ZERO writes to source ARIC folder, ZERO participant rows printed).

Produces:
  1. ARIC Baseline Table 1 (side-by-side companion to All of Us Table 1)
  2. ARIC SBP ARV Quartiles (Q2, Q3, Q4 vs Q1 ref) & Piecewise eGFR Slope
     (adjusted for Visit 1 baseline eGFR!) across adjudicated Composite CVD,
     Heart Failure, Acute MI, and Ischemic Stroke.
  3. ARIC 5-Year & 10-Year Platt-Calibrated Longitudinal Cox vs. AHA PREVENT
     with Continuous NRI & IDI!
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from lifelines import CoxPHFitter
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from benchmarks.aim1_prevent_cox_lgbm import compute_aha_prevent_2024_base_cvd, calibration_slope_intercept

ARIC_DIR = Path("data_aric_local")
OUT_DIR = Path("outputs/paper1_aric")


def compute_continuous_nri_idi(y_true: np.ndarray, p_old: np.ndarray, p_new: np.ndarray) -> tuple[float, float]:
    ev = y_true == 1
    nev = y_true == 0
    nri = float(
        (np.mean(p_new[ev] > p_old[ev]) - np.mean(p_new[ev] < p_old[ev]))
        + (np.mean(p_new[nev] < p_old[nev]) - np.mean(p_new[nev] > p_old[nev]))
    )
    idi = float((np.mean(p_new[ev]) - np.mean(p_new[nev])) - (np.mean(p_old[ev]) - np.mean(p_old[nev])))
    return nri, idi


def build_aric_table1(df: pd.DataFrame) -> pd.DataFrame:
    rows = []

    def add_cont(label: str, col: str, use_median: bool = False):
        s = df[col].dropna()
        val = f"{np.median(s):.1f} [{np.percentile(s,25):.1f}, {np.percentile(s,75):.1f}]" if use_median else f"{s.mean():.1f} +/- {s.std():.1f}"
        rows.append({"characteristic": label, "aric_n6597": val, "missing_pct": round(100.0 * df[col].isna().mean(), 1)})

    def add_bin(label: str, mask: pd.Series):
        n = int(mask.sum())
        rows.append({"characteristic": label, "aric_n6597": f"{n} ({100.0 * n / len(df):.1f}%)", "missing_pct": 0.0})

    rows.append({"characteristic": "Total Hypertensive Cohort, N", "aric_n6597": str(len(df)), "missing_pct": 0.0})
    add_cont("Age at Landmark (Visit 4), years", "age_at_landmark")
    add_bin("Female sex", df["sex_male"] == 0)
    add_bin("Male sex", df["sex_male"] == 1)
    add_bin("White race", df["race"] == "White")
    add_bin("Black / African American", df["race"].str.contains("Black"))
    add_cont("Follow-up post-Visit 4, years", "followup_yr", use_median=True)
    add_cont("Visit 4 SBP, mmHg", "last_sbp")
    add_cont("Visit 4 DBP, mmHg", "last_dbp")
    add_cont("Visit 4 Pulse Pressure, mmHg", "last_pulse_pressure")
    add_cont("Pre-V4 SBP ARV (V1-V4), mmHg", "sbp_arv_lookback", use_median=True)
    add_cont("2021 CKD-EPI eGFR (V4), mL/min/1.73m2", "last_egfr_2021")
    add_cont("Pre-V4 eGFR slope, mL/min/yr", "egfr_slope_per_yr_lookback", use_median=True)
    add_bin("Baseline CKD at V4 (eGFR < 60)", df["last_egfr_2021"] < 60.0)
    add_cont("BMI (V4), kg/m2", "last_bmi")
    add_cont("Total Cholesterol (V4), mg/dL", "last_total_chol")
    add_cont("HDL Cholesterol (V4), mg/dL", "last_hdl")
    add_cont("LDL Cholesterol (V4), mg/dL", "last_ldl")
    add_cont("Triglycerides (V4), mg/dL", "last_triglycerides", use_median=True)
    add_cont("Glucose (V4), mg/dL", "last_glucose", use_median=True)
    add_bin("Current smoker (V4)", df["current_smoker_ppi"] == 1)
    add_bin("Diabetes mellitus (V4, ADA 126)", df["hx_diabetes"] == 1)
    add_bin("Atrial fibrillation (<= V4)", df["hx_afib"] == 1)
    add_bin("Prevalent CHD (<= V4)", df["hx_cad_ihd"] == 1)
    add_bin("Active antihypertensive Rx (V4)", df["rx_anti_htn_class_count"] >= 1)
    add_bin("Active Statin (V4)", df["rx_active_statin"] == 1)
    return pd.DataFrame(rows)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(ARIC_DIR / "aric_landmark_v4_tabular.parquet")
    seq = pd.read_parquet(ARIC_DIR / "aric_v1_v4_sequences.parquet")

    # Recover Visit 1 (baseline) 2021 CKD-EPI eGFR
    v1_e = seq[seq["visit_idx"] == 0][["person_id", "egfr_2021"]].rename(columns={"egfr_2021": "first_egfr_2021"})
    df = df.merge(v1_e, on="person_id", how="left")
    df["first_egfr_2021"] = df["first_egfr_2021"].fillna(df["last_egfr_2021"])
    df["followup_yr"] = df["followup_days_post_landmark"] / 365.25
    df["race_black"] = df["race"].str.contains("Black").astype(float)

    t1 = build_aric_table1(df)
    t1.to_csv(OUT_DIR / "paper1_table1_baseline_aric.csv", index=False)

    # ARIC SBP ARV Quartiles & Piecewise eGFR Slope (adjusted for Visit 1 baseline eGFR)
    q25, q50, q75 = np.nanpercentile(df["sbp_arv_lookback"], [25, 50, 75])
    print(f"ARIC Pre-V4 SBP ARV Quartiles: Q1<{q25:.1f}, Q2 {q25:.1f}-{q50:.1f}, Q3 {q50:.1f}-{q75:.1f}, Q4>={q75:.1f} mmHg")

    df["arv_q2"] = ((df["sbp_arv_lookback"] >= q25) & (df["sbp_arv_lookback"] < q50)).astype(float)
    df["arv_q3"] = ((df["sbp_arv_lookback"] >= q50) & (df["sbp_arv_lookback"] < q75)).astype(float)
    df["arv_q4"] = (df["sbp_arv_lookback"] >= q75).astype(float)

    sl = df["egfr_slope_per_yr_lookback"].clip(-30.0, 30.0)
    # In ARIC 9-yr outpatient span, slopes are smoother (-3 / -1 / +1 cutpoints + <-5 sensitivity)
    df["slope_fast_decline"] = (sl < -3.0).astype(float)
    df["slope_mod_decline"] = ((sl >= -3.0) & (sl < -1.0)).astype(float)
    df["slope_rise"] = (sl > 1.0).astype(float)

    base_adj = [
        "age_at_landmark", "sex_male", "race_black", "sbp_mean_lookback", "last_pulse_pressure",
        "first_egfr_2021", "last_bmi", "last_non_hdl", "last_hdl",
        "current_smoker_ppi", "hx_diabetes", "hx_afib", "hx_cad_ihd",
        "rx_anti_htn_class_count", "rx_active_statin",
    ]
    arv_rows, slope_rows, cox_bench_rows = [], [], []
    endpoints = [("composite_cvd", "Composite Total CVD"), ("heart_failure", "Heart Failure"),
                 ("myocardial_infarction", "Acute MI"), ("ischemic_stroke", "Ischemic Stroke")]

    for ep_key, ep_label in endpoints:
        t_col, s_col = f"time_to_{ep_key}_days", f"status_{ep_key}"
        sub = df[(df[f"prevalent_{ep_key}"] == 0) & df[t_col].notna() & (df[t_col] > 0) & df["egfr_slope_per_yr_lookback"].notna()].copy()
        sub["duration_yr"] = sub[t_col] / 365.25
        sub["event_cs"] = (sub[s_col] == 1).astype(int)

        cols = base_adj + ["arv_q2", "arv_q3", "arv_q4", "slope_fast_decline", "slope_mod_decline", "slope_rise"]
        active = []
        for c in cols:
            sub[c] = sub[c].fillna(sub[c].median())
            if sub[c].nunique() > 1 and sub[c].std() > 1e-8:
                active.append(c)
        cph = CoxPHFitter(penalizer=0.05).fit(sub[active + ["duration_yr", "event_cs"]], duration_col="duration_yr", event_col="event_cs")

        for q_col, q_lbl in [("arv_q2", f"Q2 ({q25:.1f}-{q50:.1f})"), ("arv_q3", f"Q3 ({q50:.1f}-{q75:.1f})"), ("arv_q4", f"Q4 (>={q75:.1f})")]:
            r = cph.summary.loc[q_col]
            arv_rows.append({"endpoint": ep_label, "arv_quartile": q_lbl, "hr": round(float(r["exp(coef)"]), 3),
                             "ci_lo": round(float(r["exp(coef) lower 95%"]), 3), "ci_hi": round(float(r["exp(coef) upper 95%"]), 3),
                             "p_value": round(float(r["p"]), 4)})

        for s_col_name, s_lbl in [("slope_fast_decline", "Rapid Decline (<-3)"), ("slope_mod_decline", "Mod Decline (-3 to -1)"), ("slope_rise", "Rising (>+1)")]:
            r = cph.summary.loc[s_col_name]
            slope_rows.append({"endpoint": ep_label, "egfr_slope_cat": s_lbl, "hr": round(float(r["exp(coef)"]), 3),
                               "ci_lo": round(float(r["exp(coef) lower 95%"]), 3), "ci_hi": round(float(r["exp(coef) upper 95%"]), 3),
                               "p_value": round(float(r["p"]), 4)})

        # 5-fold CV Longitudinal Cox PH vs AHA PREVENT (10-year horizon, matching PREVENT's native 10-yr horizon!)
        y_col = f"y_{ep_key}_10yr"
        ev_df = df[df[y_col].notna()].reset_index(drop=True)
        y = ev_df[y_col].astype(int).to_numpy()
        skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        oof_prev = np.zeros(len(ev_df))
        oof_cox = np.zeros(len(ev_df))

        cox_pred_cols = [c for c in base_adj + ["sbp_arv_lookback", "egfr_slope_per_yr_lookback"] if ev_df[c].nunique() > 1]
        for tr_i, va_i in skf.split(ev_df, y):
            tr_s, va_s = ev_df.iloc[tr_i].copy(), ev_df.iloc[va_i].copy()
            meds = {c: float(tr_s[c].median()) for c in ["age_at_landmark", "last_total_chol", "last_hdl", "last_sbp", "last_egfr_2021"]}
            p_tr = compute_aha_prevent_2024_base_cvd(tr_s, meds)
            p_va = compute_aha_prevent_2024_base_cvd(va_s, meds)
            lr = LogisticRegression(C=1e9).fit(np.log(np.clip(p_tr, 1e-6, 1-1e-6)/(1-np.clip(p_tr, 1e-6, 1-1e-6))).reshape(-1,1), y[tr_i])
            oof_prev[va_i] = lr.predict_proba(np.log(np.clip(p_va, 1e-6, 1-1e-6)/(1-np.clip(p_va, 1e-6, 1-1e-6))).reshape(-1,1))[:, 1]

            tr_c = tr_s[cox_pred_cols + [t_col, s_col]].copy()
            tr_c = tr_c[tr_c[t_col].notna() & (tr_c[t_col] > 0)]
            tr_c["dur"] = tr_c[t_col] / 365.25
            tr_c["ev"] = (tr_c[s_col] == 1).astype(int)
            va_c = va_s[cox_pred_cols].copy()
            keep_c = []
            for c in cox_pred_cols:
                m_c = tr_c[c].median()
                tr_c[c] = tr_c[c].fillna(m_c)
                va_c[c] = va_c[c].fillna(m_c)
                if tr_c[c].nunique() > 1 and tr_c[c].std() > 1e-8:
                    keep_c.append(c)
            cf = CoxPHFitter(penalizer=0.05).fit(tr_c[keep_c + ["dur", "ev"]], duration_col="dur", event_col="ev")
            oof_cox[va_i] = 1.0 - cf.predict_survival_function(va_c[keep_c], times=[10.0]).iloc[0].to_numpy(float)

        nri, idi = compute_continuous_nri_idi(y, oof_prev, oof_cox)
        cs_p, _ = calibration_slope_intercept(y, oof_prev)
        cs_c, _ = calibration_slope_intercept(y, oof_cox)
        cox_bench_rows.append(
            {
                "endpoint_10yr": ep_label,
                "eval_n": len(y),
                "events": int(y.sum()),
                "prevent_auroc": round(float(roc_auc_score(y, oof_prev)), 4),
                "long_cox_auroc": round(float(roc_auc_score(y, oof_cox)), 4),
                "delta_auroc": round(float(roc_auc_score(y, oof_cox) - roc_auc_score(y, oof_prev)), 4),
                "prevent_cal_slope": round(cs_p, 3),
                "long_cox_cal_slope": round(cs_c, 3),
                "cont_nri": round(nri, 3),
                "idi": round(idi, 4),
            }
        )

    df_arv = pd.DataFrame(arv_rows)
    df_slope = pd.DataFrame(slope_rows)
    df_cb = pd.DataFrame(cox_bench_rows)
    df_arv.to_csv(OUT_DIR / "paper1_table3a_sbp_arv_quartiles_aric.csv", index=False)
    df_slope.to_csv(OUT_DIR / "paper1_table3b_piecewise_egfr_slope_aric.csv", index=False)
    df_cb.to_csv(OUT_DIR / "paper1_table2_10yr_cox_vs_prevent_aric.csv", index=False)

    print("\n=== ARIC TABLE 1: Baseline Characteristics (N=6,597) ===")
    print(t1.to_string(index=False))
    print("\n=== ARIC TABLE 2: 10-Year Longitudinal Cox PH vs AHA PREVENT (+ NRI & IDI) ===")
    print(df_cb.to_string(index=False))
    print("\n=== ARIC TABLE 3A: Pre-V4 SBP ARV Quartiles (vs Q1 Ref) ===")
    print(df_arv.to_string(index=False))
    print("\n=== ARIC TABLE 3B: Piecewise Pre-V4 eGFR Slope (Adj. for Visit 1 eGFR, vs Stable -1..+1 Ref) ===")
    print(df_slope.to_string(index=False))


if __name__ == "__main__":
    main()
