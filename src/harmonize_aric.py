"""
harmonize_aric.py
-----------------
100% READ-ONLY harmonizer for the NHLBI ARIC Main Study (Visits 1-4 -> Landmark
at Visit 4, predicting adjudicated post-Visit 4 incident CVD, HF, MI, Stroke,
CKD Stage 3+, and All-Cause Mortality).

Strict Governance & Privacy Safeguards:
  - NEVER writes, modifies, or moves anything in the source ARIC directory.
  - NEVER prints participant IDs (`ID_C`) or individual patient rows to stdout.
  - Saves harmonized local Parquets strictly inside `data_aric_local/`.
  - Applies the EXACT same leak-free landmarking, 2021 race-free CKD-EPI eGFR,
    true visit-to-visit ARV, and automated leakage/hygiene audit used in All of Us.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import polars as pl
from sklearn.model_selection import train_test_split

ARIC_MAIN_DEFAULT = Path(os.environ.get("ARIC_MAIN_DIR", "ARIC_STUDY/Main_Study"))
OUT_DIR = Path("data_aric_local")


def compute_ckd_epi_2021(scr: np.ndarray, age: np.ndarray, is_female: np.ndarray) -> np.ndarray:
    """Exact same race-free 2021 CKD-EPI creatinine eGFR equation used in All of Us."""
    kappa = np.where(is_female, 0.7, 0.9)
    alpha = np.where(is_female, -0.241, -0.302)
    sex_factor = np.where(is_female, 1.012, 1.000)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = scr / kappa
        egfr = (
            142.0
            * np.power(np.minimum(ratio, 1.0), alpha)
            * np.power(np.maximum(ratio, 1.0), -1.200)
            * np.power(0.9938, age)
            * sex_factor
        )
    valid = np.isfinite(egfr) & np.isfinite(scr) & (scr > 0.2) & (scr < 15.0) & np.isfinite(age)
    return np.where(valid, np.clip(egfr, 1.0, 200.0), np.nan)


def read_aric_csv(path: Path, usecols: list[str]) -> pd.DataFrame:
    """Read strictly selected columns from an ARIC CSV (read-only) with case-insensitive header matching."""
    hdr = pd.read_csv(path, nrows=0).columns.tolist()
    upper_map = {c.upper(): c for c in hdr}
    actual_cols = [upper_map[c.upper()] for c in usecols if c.upper() in upper_map]
    df = pd.read_csv(path, usecols=actual_cols, low_memory=False)
    df.columns = [c.upper() for c in df.columns]
    df["ID_C"] = df["ID_C"].astype(str).str.strip()
    return df.drop_duplicates(subset=["ID_C"])


def to_num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def harmonize_aric(aric_main: Path = ARIC_MAIN_DEFAULT) -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("Loading ARIC Main Study tables (strictly read-only)...")

    # 1. Visit 1-4 derived covariates & visit dates (days since V1)
    d1 = read_aric_csv(
        aric_main / "v1/CSV/derive13.csv",
        ["ID_C", "GENDER", "RACEGRP", "V1AGE01", "BMI01", "HYPERT05", "HYPTMDCODE01",
         "STATINCODE01", "DIABTS03", "CURSMK01", "EVRSMK01", "PREVHF01", "PRVCHD05"],
    )
    d2 = read_aric_csv(
        aric_main / "v2/CSV/derive2_10.csv",
        ["ID_C", "V2AGE22", "V2DAYS", "BMI21", "HYPERT25", "HYPTMDCODE21",
         "STATINCODE21", "DIABTS23", "CURSMK21", "EVRSMK21", "PRVCHD23", "PRVSTR21"],
    )
    d3 = read_aric_csv(
        aric_main / "v3/CSV/derive37.csv",
        ["ID_C", "V3AGE31", "V3DAYS", "BMI32", "HYPERT35", "HYPTMDCODE31",
         "STATINCODE31", "DIABTS34", "CURSMK31", "EVRSMK31", "PRVCHD33", "PRVSTR31"],
    )
    d4 = read_aric_csv(
        aric_main / "v4/CSV/derive47.csv",
        ["ID_C", "V4AGE41", "V4DAYS", "BMI41", "HYPERT45", "HYPTMDCODE41",
         "STATINCODE41", "DIABTS42", "CURSMK41", "EVRSMK41", "PRVCHD43", "PRVSTR41"],
    )

    # 2. Seated Blood Pressures (Visits 1-4)
    bp1 = read_aric_csv(aric_main / "v1/CSV/sbpa02.csv", ["ID_C", "SBPA21", "SBPA22"])
    bp2 = read_aric_csv(aric_main / "v2/CSV/sbpb02.csv", ["ID_C", "SBPB21", "SBPB22"])
    bp3 = read_aric_csv(aric_main / "v3/CSV/sbpc04_02.csv", ["ID_C", "SBPC22", "SBPC23"])
    bp4 = read_aric_csv(aric_main / "v4/CSV/sbpd04_02.csv", ["ID_C", "SBPD19", "SBPD20"])

    # 3. Longitudinal Calibrated Analytes (V1-V5)
    ana = read_aric_csv(
        aric_main / "Longitudinal/CSV/v1_v5_analytes.csv",
        [
            "ID_C", "AGE_V1", "AGE_V2", "AGE_V3", "AGE_V4", "AGE_V5",
            "SCR_V1", "SCR_V2", "SCR_V4", "SCR_V5",
            "TOTCHOL_V1", "TOTCHOL_V2", "TOTCHOL_V3", "TOTCHOL_V4",
            "HDL_V1", "HDL_V2", "HDL_V3", "HDL_V4",
            "LDL_V1", "LDL_V2", "LDL_V3", "LDL_V4",
            "TGS_V1", "TGS_V2", "TGS_V3", "TGS_V4",
            "GLUC_V1", "GLUC_V2", "GLUC_V3", "GLUC_V4",
        ],
    )

    # 4. Adjudicated Incident Outcomes & AFib
    inc = read_aric_csv(
        aric_main / "cohort_Incident/CSV/incps18.csv",
        [
            "ID_C", "PREVHF01", "INCHF18", "C7_FUTIMEHF",
            "MI18", "FUMI18", "INISC18", "FTISC18", "INHEM18", "FTHEM18",
            "DEAD18", "FUDTH18", "FUTIMED",
        ],
    )
    af = read_aric_csv(
        aric_main / "cohort_Incident/CSV/afincps13.csv",
        ["ID_C", "AFECGV1", "AFINC", "TTAF"],
    )

    # Merge on ID_C
    df = d1.merge(d2, on="ID_C", how="left")
    df = df.merge(d3, on="ID_C", how="left")
    df = df.merge(d4, on="ID_C", how="inner")  # Must attend Landmark Visit 4
    for extra in (bp1, bp2, bp3, bp4, ana, inc.drop(columns=["PREVHF01"], errors="ignore"), af):
        df = df.merge(extra, on="ID_C", how="left")

    # Convert numeric fields cleanly
    num_cols = [c for c in df.columns if c not in {"ID_C", "GENDER", "RACEGRP"}]
    for c in num_cols:
        df[c] = to_num(df[c])

    # Clean Visit 4 landmark anchor (days since V1)
    df = df[df["V4DAYS"].notna() & (df["V4DAYS"] > 0)].copy()

    # Confirmed hypertensive by Visit 4 (STRICTLY <= V4, zero future conditioning!)
    htn_v14 = (
        (df["HYPERT05"] == 1) | (df["HYPERT25"] == 1) | (df["HYPERT35"] == 1) | (df["HYPERT45"] == 1)
        | (df["HYPTMDCODE01"] == 1) | (df["HYPTMDCODE21"] == 1) | (df["HYPTMDCODE31"] == 1) | (df["HYPTMDCODE41"] == 1)
    )
    df = df[htn_v14].copy()

    # SBP/DBP trajectories across V1..V4
    sbp_mat = np.vstack([df["SBPA21"], df["SBPB21"], df["SBPC22"], df["SBPD19"]]).T.astype(float)
    dbp_mat = np.vstack([df["SBPA22"], df["SBPB22"], df["SBPC23"], df["SBPD20"]]).T.astype(float)
    sbp_mat = np.where((sbp_mat >= 50) & (sbp_mat <= 280), sbp_mat, np.nan)
    dbp_mat = np.where((dbp_mat >= 25) & (dbp_mat <= 180), dbp_mat, np.nan)

    n_bp_valid = np.sum(~np.isnan(sbp_mat), axis=1)

    # Race-free 2021 CKD-EPI eGFR across V1, V2, V4 (and V5 for incident CKD check!)
    is_female = df["GENDER"].astype(str).str.upper().str.startswith("F").to_numpy()
    age_v1 = df["AGE_V1"].fillna(df["V1AGE01"]).to_numpy(float)
    age_v2 = df["AGE_V2"].fillna(df["V2AGE22"]).to_numpy(float)
    age_v3 = df["AGE_V3"].fillna(df["V3AGE31"]).to_numpy(float)
    age_v4 = df["AGE_V4"].fillna(df["V4AGE41"]).to_numpy(float)
    age_v5 = df["AGE_V5"].to_numpy(float)

    egfr_v1 = compute_ckd_epi_2021(df["SCR_V1"].to_numpy(float), age_v1, is_female)
    egfr_v2 = compute_ckd_epi_2021(df["SCR_V2"].to_numpy(float), age_v2, is_female)
    egfr_v4 = compute_ckd_epi_2021(df["SCR_V4"].to_numpy(float), age_v4, is_female)
    egfr_v5 = compute_ckd_epi_2021(df["SCR_V5"].to_numpy(float), age_v5, is_female)

    egfr_pre_mat = np.vstack([egfr_v1, egfr_v2, egfr_v4]).T
    n_egfr_valid = np.sum(~np.isnan(egfr_pre_mat), axis=1)

    # Require >=2 valid pre-landmark BP visits & >=2 valid pre-landmark creatinine visits
    # AND alive at Visit 4 (mirroring All of Us eligibility strictly <= landmark!)
    fudth = df["FUDTH18"].fillna(df["FUTIMED"]).to_numpy(float)
    alive_at_v4 = np.isnan(fudth) | (fudth > df["V4DAYS"].to_numpy(float))
    keep = (n_bp_valid >= 2) & (n_egfr_valid >= 2) & alive_at_v4
    df = df[keep].reset_index(drop=True)
    sbp_mat = sbp_mat[keep]
    dbp_mat = dbp_mat[keep]
    n_bp_valid = n_bp_valid[keep]
    egfr_v1, egfr_v2, egfr_v4, egfr_v5 = egfr_v1[keep], egfr_v2[keep], egfr_v4[keep], egfr_v5[keep]
    is_female = is_female[keep]

    N = len(df)
    v4_days = df["V4DAYS"].to_numpy(float)
    t_yr_v124 = np.vstack([
        np.zeros(N),
        df["V2DAYS"].to_numpy(float) / 365.25,
        v4_days / 365.25,
    ]).T

    # True pre-landmark visit-to-visit ARV, SD, mean, and linear eGFR slope
    def compute_arv(mat: np.ndarray) -> np.ndarray:
        out = np.full(len(mat), np.nan)
        for i, row in enumerate(mat):
            vals = row[~np.isnan(row)]
            if len(vals) >= 2:
                out[i] = float(np.mean(np.abs(np.diff(vals))))
        return out

    def compute_slope(t_mat: np.ndarray, y_mat: np.ndarray) -> np.ndarray:
        out = np.full(len(y_mat), np.nan)
        for i in range(len(y_mat)):
            m = (~np.isnan(t_mat[i])) & (~np.isnan(y_mat[i]))
            if m.sum() >= 2:
                t_i, y_i = t_mat[i, m], y_mat[i, m]
                if t_i.max() - t_i.min() >= 0.5:
                    cov = np.cov(t_i, y_i, ddof=0)[0, 1]
                    var = np.var(t_i)
                    if var > 0:
                        out[i] = cov / var
        return out

    egfr_pre = np.vstack([egfr_v1, egfr_v2, egfr_v4]).T
    last_sbp = np.where(~np.isnan(sbp_mat[:, 3]), sbp_mat[:, 3], np.nanmean(sbp_mat, axis=1))
    last_dbp = np.where(~np.isnan(dbp_mat[:, 3]), dbp_mat[:, 3], np.nanmean(dbp_mat, axis=1))
    last_egfr = np.where(~np.isnan(egfr_v4), egfr_v4, egfr_v2)

    # Adjudicated post-Visit 4 follow-up & incident outcomes
    fudth_v1 = (
        df["FUDTH18"]
        .fillna(df["FUTIMED"])
        .fillna(df["C7_FUTIMEHF"])
        .fillna(df["FUMI18"])
        .to_numpy(float)
    )
    fu_post_v4 = np.maximum(fudth_v1 - v4_days, 0.0)
    died_post_v4 = ((df["DEAD18"] == 1) & (fudth_v1 > v4_days)).astype(np.int8).to_numpy()

    def build_outcome(ev_col: str, ft_col: str, extra_prev: np.ndarray | None = None):
        ev = (df[ev_col] == 1).to_numpy()
        ft_v1 = df[ft_col].to_numpy(float)
        prev = (ev & (ft_v1 <= v4_days))
        if extra_prev is not None:
            prev = prev | extra_prev
        inc = (~prev) & ev & (ft_v1 > v4_days)
        t_post = np.where(prev, np.nan, np.where(inc, ft_v1 - v4_days, np.maximum(ft_v1 - v4_days, 0.0)))
        # Ensure non-zero censoring time when ft_v1 <= v4_days without event -> fallback to fu_post_v4
        t_post = np.where((~prev) & (np.isnan(t_post) | (t_post <= 0)), fu_post_v4, t_post)
        status = np.where(prev, np.nan, np.where(inc, 1.0, np.where(died_post_v4 == 1, 2.0, 0.0)))

        res = {
            "prevalent": prev.astype(np.int8),
            "time_days": t_post,
            "status": status,
        }
        for h in (3, 5, 10):
            h_days = h * 365.25
            res[f"y_{h}yr"] = np.where(
                prev,
                np.nan,
                np.where(inc & (t_post <= h_days), 1.0, np.where(t_post >= h_days, 0.0, np.nan)),
            )
        return res

    prev_hf_v1 = (df["PREVHF01"] == 1).to_numpy()
    prev_chd_v4 = (df["PRVCHD43"] == 1).to_numpy()
    prev_str_v4 = (df["PRVSTR41"] == 1).to_numpy()

    out_hf = build_outcome("INCHF18", "C7_FUTIMEHF", extra_prev=prev_hf_v1)
    out_mi = build_outcome("MI18", "FUMI18", extra_prev=prev_chd_v4)
    out_isc = build_outcome("INISC18", "FTISC18", extra_prev=prev_str_v4)
    out_hem = build_outcome("INHEM18", "FTHEM18", extra_prev=prev_str_v4)

    # Baseline AFib strictly <= Visit 4
    hx_afib = (
        (df["AFECGV1"] == 1)
        | ((df["AFINC"] == 1) & (df["TTAF"].fillna(1e9) <= v4_days))
    ).astype(np.int8).to_numpy()

    # Incident CKD Stage 3+ at Visit 5 (among eGFR_V4 >= 60 with valid V5 creatinine)
    prev_ckd = (last_egfr < 60.0).astype(np.int8)
    y_ckd_v5 = np.where(prev_ckd == 1, np.nan, np.where(~np.isnan(egfr_v5), (egfr_v5 < 60.0).astype(float), np.nan))

    # Build harmonized tabular DataFrame matching All of Us column names!
    tab = pd.DataFrame(
        {
            "person_id": np.arange(1, N + 1, dtype=np.int64),  # Local synthetic row key (never exposes ID_C)
            "age_at_landmark": df["AGE_V4"].fillna(df["V4AGE41"]).to_numpy(float),
            "sex_at_birth": np.where(is_female, "Female", "Male"),
            "sex_male": (~is_female).astype(float),
            "race": np.where(df["RACEGRP"].astype(str).str.upper() == "B", "Black or African American", "White"),
            "ethnicity": "Not Hispanic or Latino",
            "last_sbp": last_sbp,
            "last_dbp": last_dbp,
            "last_pulse_pressure": last_sbp - last_dbp,
            "last_map": last_dbp + (last_sbp - last_dbp) / 3.0,
            "sbp_arv_lookback": compute_arv(sbp_mat),
            "dbp_arv_lookback": compute_arv(dbp_mat),
            "sbp_sd_lookback": np.nanstd(sbp_mat, axis=1, ddof=1),
            "sbp_mean_lookback": np.nanmean(sbp_mat, axis=1),
            "dbp_mean_lookback": np.nanmean(dbp_mat, axis=1),
            "sbp_n_days_lookback": n_bp_valid.astype(float),
            "last_creatinine": df["SCR_V4"].to_numpy(float),
            "last_egfr_2021": last_egfr,
            "egfr_min_lookback": np.nanmin(egfr_pre, axis=1),
            "egfr_slope_per_yr_lookback": compute_slope(t_yr_v124, egfr_pre),
            "last_bmi": df["BMI41"].fillna(df["BMI32"]).to_numpy(float),
            "last_total_chol": df["TOTCHOL_V4"].to_numpy(float),
            "last_hdl": df["HDL_V4"].to_numpy(float),
            "last_non_hdl": df["TOTCHOL_V4"].to_numpy(float) - df["HDL_V4"].to_numpy(float),
            "last_ldl": df["LDL_V4"].to_numpy(float),
            "last_triglycerides": df["TGS_V4"].to_numpy(float),
            "last_glucose": df["GLUC_V4"].to_numpy(float),
            "current_smoker_ppi": (df["CURSMK41"] == 1).astype(float).where(df["CURSMK41"].notna(), np.nan),
            "ever_smoker_ppi": (df["EVRSMK41"] == 1).astype(float).where(df["EVRSMK41"].notna(), np.nan),
            "hx_diabetes": (df["DIABTS42"] == 1).astype(np.int8),
            "hx_afib": hx_afib,
            "hx_cad_ihd": prev_chd_v4.astype(np.int8),
            "rx_anti_htn_class_count": (df["HYPTMDCODE41"] == 1).astype(np.int8),
            "rx_active_statin": (df["STATINCODE41"] == 1).astype(np.int8),
            "followup_days_post_landmark": fu_post_v4,
            "died_post_landmark": died_post_v4,
            "prevalent_ckd_dx": prev_ckd,
            "y_ckd_v5_incident": y_ckd_v5,
        }
    )

    for key, out_d in [
        ("heart_failure", out_hf),
        ("myocardial_infarction", out_mi),
        ("ischemic_stroke", out_isc),
        ("hemorrhagic_stroke", out_hem),
    ]:
        tab[f"prevalent_{key}"] = out_d["prevalent"]
        tab[f"time_to_{key}_days"] = out_d["time_days"]
        tab[f"status_{key}"] = out_d["status"]
        for h in (3, 5, 10):
            tab[f"y_{key}_{h}yr"] = out_d[f"y_{h}yr"]

    # Composite Total CVD post-Visit 4 (matching AHA PREVENT + All of Us Aim 1!)
    cvd_keys = ["heart_failure", "myocardial_infarction", "ischemic_stroke", "hemorrhagic_stroke"]
    prev_cvd = tab[[f"prevalent_{k}" for k in cvd_keys]].max(axis=1)
    times = tab[[f"time_to_{k}_days" for k in cvd_keys]].to_numpy(float)
    statuses = tab[[f"status_{k}" for k in cvd_keys]].to_numpy(float)
    ev_times = np.where(statuses == 1, times, np.inf)
    min_ev = np.min(ev_times, axis=1)
    has_inc = np.isfinite(min_ev) & (prev_cvd.to_numpy() == 0)

    t_cvd = np.where(prev_cvd == 1, np.nan, np.where(has_inc, min_ev, fu_post_v4))
    st_cvd = np.where(prev_cvd == 1, np.nan, np.where(has_inc, 1.0, np.where(died_post_v4 == 1, 2.0, 0.0)))
    tab["prevalent_composite_cvd"] = prev_cvd
    tab["time_to_composite_cvd_days"] = t_cvd
    tab["status_composite_cvd"] = st_cvd
    for h in (3, 5, 10):
        hd = h * 365.25
        tab[f"y_composite_cvd_{h}yr"] = np.where(
            prev_cvd == 1,
            np.nan,
            np.where(has_inc & (min_ev <= hd), 1.0, np.where(t_cvd >= hd, 0.0, np.nan)),
        )

    # Also build 4-visit continuous-time sequence table (V1, V2, V3, V4 with exact dt_years!)
    v2_yr = df["V2DAYS"].fillna(3.0 * 365.25).to_numpy(float) / 365.25
    v3_yr = df["V3DAYS"].fillna(6.0 * 365.25).to_numpy(float) / 365.25
    v4_yr = v4_days / 365.25
    dt_mat = np.vstack([
        np.zeros(N),
        np.clip(v2_yr, 0.5, 6.0),
        np.clip(v3_yr - v2_yr, 0.5, 6.0),
        np.clip(v4_yr - v3_yr, 0.5, 6.0),
    ]).T

    seq_rows = []
    totchol = np.vstack([df["TOTCHOL_V1"], df["TOTCHOL_V2"], df["TOTCHOL_V3"], df["TOTCHOL_V4"]]).T
    hdl = np.vstack([df["HDL_V1"], df["HDL_V2"], df["HDL_V3"], df["HDL_V4"]]).T
    ldl = np.vstack([df["LDL_V1"], df["LDL_V2"], df["LDL_V3"], df["LDL_V4"]]).T
    tgs = np.vstack([df["TGS_V1"], df["TGS_V2"], df["TGS_V3"], df["TGS_V4"]]).T
    gluc = np.vstack([df["GLUC_V1"], df["GLUC_V2"], df["GLUC_V3"], df["GLUC_V4"]]).T
    bmi = np.vstack([df["BMI01"], df["BMI21"], df["BMI32"], df["BMI41"]]).T
    scr = np.vstack([df["SCR_V1"], df["SCR_V2"], np.full(N, np.nan), df["SCR_V4"]]).T
    egfr_4 = np.vstack([egfr_v1, egfr_v2, np.full(N, np.nan), egfr_v4]).T
    htn_rx = np.vstack([df["HYPTMDCODE01"], df["HYPTMDCODE21"], df["HYPTMDCODE31"], df["HYPTMDCODE41"]]).T
    stat_rx = np.vstack([df["STATINCODE01"], df["STATINCODE21"], df["STATINCODE31"], df["STATINCODE41"]]).T

    for v_idx in range(4):
        seq_rows.append(
            pd.DataFrame(
                {
                    "person_id": tab["person_id"].to_numpy(),
                    "visit_idx": v_idx,
                    "dt_years": dt_mat[:, v_idx],
                    "sbp": sbp_mat[:, v_idx],
                    "dbp": dbp_mat[:, v_idx],
                    "creatinine": scr[:, v_idx],
                    "egfr_2021": egfr_4[:, v_idx],
                    "glucose": gluc[:, v_idx],
                    "total_chol": totchol[:, v_idx],
                    "hdl": hdl[:, v_idx],
                    "ldl": ldl[:, v_idx],
                    "triglycerides": tgs[:, v_idx],
                    "bmi": bmi[:, v_idx],
                    "rx_anti_htn": np.nan_to_num(htn_rx[:, v_idx], nan=0.0),
                    "rx_statin": np.nan_to_num(stat_rx[:, v_idx], nan=0.0),
                }
            )
        )
    seq_df = pd.concat(seq_rows, ignore_index=True).sort_values(["person_id", "visit_idx"])

    # Automated leakage & hygiene checks
    for k in ["composite_cvd", "heart_failure", "myocardial_infarction", "ischemic_stroke", "hemorrhagic_stroke"]:
        at_risk_t = tab.loc[tab[f"prevalent_{k}"] == 0, f"time_to_{k}_days"].dropna()
        assert (at_risk_t > 0).all(), f"ARIC LEAKAGE: non-positive post-V4 time for {k}!"
    print("[PASS] ARIC landmark temporal barrier & survival positivity verified (strictly post-V4 > 0 days)")

    # Save harmonized ARIC tables locally (strictly inside aou-htn-digital-twin/data_aric_local/)
    tab.to_parquet(OUT_DIR / "aric_landmark_v4_tabular.parquet", index=False)
    seq_df.to_parquet(OUT_DIR / "aric_v1_v4_sequences.parquet", index=False)

    # Aggregate-only summary (zero participant rows or IDs!)
    summary = {
        "aric_htn_v4_cohort_n": int(N),
        "mean_age_v4": round(float(tab["age_at_landmark"].mean()), 1),
        "female_pct": round(float(100.0 * (tab["sex_male"] == 0).mean()), 1),
        "black_pct": round(float(100.0 * (tab["race"].str.contains("Black")).mean()), 1),
        "median_followup_post_v4_yrs": round(float(np.nanmedian(fu_post_v4) / 365.25), 1),
        "endpoints_post_v4": {},
    }
    for k in ["composite_cvd", "heart_failure", "myocardial_infarction", "ischemic_stroke", "hemorrhagic_stroke"]:
        y5 = tab[f"y_{k}_5yr"].dropna()
        y10 = tab[f"y_{k}_10yr"].dropna()
        summary["endpoints_post_v4"][k] = {
            "prevalent_excluded": int(tab[f"prevalent_{k}"].sum()),
            "5yr_eval_n": int(len(y5)),
            "5yr_events": int(y5.sum()),
            "5yr_rate_pct": round(100.0 * y5.mean(), 2) if len(y5) > 0 else None,
            "10yr_eval_n": int(len(y10)),
            "10yr_events": int(y10.sum()),
            "10yr_rate_pct": round(100.0 * y10.mean(), 2) if len(y10) > 0 else None,
        }
    (OUT_DIR / "aric_audit_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    harmonize_aric()
