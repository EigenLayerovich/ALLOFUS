"""
landmark_pipeline.py
--------------------
Leak-free landmark feature engineering, quarterly trajectory builder,
patient-level train/val/test splitter, and automated leakage/hygiene audit.

Runs strictly inside the All of Us Researcher Workbench against the Parquet
files produced by `extract_from_bigquery.py`.

Outputs (saved inside AoU VM `data_processed/`):
  - landmark_tabular_features.parquet  (1 row per patient: baseline + trajectory summaries + survival/horizon outcomes)
  - landmark_quarterly_90d.parquet     (9 lookback quarters q=-8..0 per patient: values + obs_masks + delta_t + active drugs)
  - patient_splits.parquet             (strict patient-level train / val / test split preserving natural prevalence)
  - audit_summary_safe.json            (aggregate-only audit report with AoU >=20 cell-count masking)
"""

from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import polars as pl
from sklearn.model_selection import train_test_split

RAW_DIR = Path("data_raw")
PROC_DIR = Path("data_processed")

ENDPOINTS = [
    ("ckd_dx", "first_ckd_dx_date"),
    ("esrd_dx", "first_esrd_dx_date"),
    ("heart_failure", "first_hf_date"),
    ("myocardial_infarction", "first_mi_date"),
    ("ischemic_stroke", "first_ischemic_stroke_date"),
    ("hemorrhagic_stroke", "first_hemorrhagic_stroke_date"),
]

HORIZONS_YEARS = (1, 3, 5)
DRUG_CLASSES = [
    "acei", "arb", "ccb", "thiazide", "loop_diuretic",
    "mra", "beta_blocker", "sglt2i", "glp1ra", "statin",
]
CORE_LABS = [
    "sbp", "dbp", "heart_rate", "bmi", "creatinine", "egfr_2021",
    "uacr", "hba1c", "glucose", "total_chol", "hdl", "ldl",
    "triglycerides", "potassium", "sodium", "hemoglobin",
]


def safe_count(n: int) -> int | str:
    """All of Us Data & Statistics Dissemination Policy: mask counts 1..19."""
    if 1 <= n < 20:
        return "<20"
    return int(n)


def compute_ckd_epi_2021(
    scr: np.ndarray, age: np.ndarray, is_female: np.ndarray, valid_sex: np.ndarray
) -> np.ndarray:
    """
    Race-free 2021 CKD-EPI creatinine eGFR equation (Inker et al., NEJM 2021).
    Returns NaN where sex is neither Male nor Female or inputs are invalid.
    """
    kappa = np.where(is_female, 0.7, 0.9)
    alpha = np.where(is_female, -0.241, -0.302)
    sex_factor = np.where(is_female, 1.012, 1.000)

    ratio = scr / kappa
    egfr = (
        142.0
        * np.power(np.minimum(ratio, 1.0), alpha)
        * np.power(np.maximum(ratio, 1.0), -1.200)
        * np.power(0.9938, age)
        * sex_factor
    )
    return np.where(valid_sex & np.isfinite(egfr) & (scr > 0), egfr, np.nan)


def add_ckd_epi_egfr(meas: pl.DataFrame, cohort: pl.DataFrame) -> pl.DataFrame:
    """Derive race-free 2021 CKD-EPI eGFR rows from real serum creatinine rows."""
    creat = (
        meas.filter(pl.col("feature_name") == "creatinine")
        .join(
            cohort.select(["person_id", "year_of_birth", "sex_at_birth"]),
            on="person_id",
            how="inner",
        )
        .with_columns(
            (pl.col("measurement_date").dt.year() - pl.col("year_of_birth")).alias("age_at_meas")
        )
    )
    scr = creat["value"].to_numpy().astype(float)
    age = creat["age_at_meas"].to_numpy().astype(float)
    sex_str = creat["sex_at_birth"].fill_null("").to_numpy()
    is_female = np.char.lower(sex_str.astype(str)) == "female"
    is_male = np.char.lower(sex_str.astype(str)) == "male"
    valid_sex = is_female | is_male

    egfr_vals = compute_ckd_epi_2021(scr, age, is_female, valid_sex)

    egfr_df = creat.select(
        ["person_id", "measurement_date", "days_to_landmark"]
    ).with_columns(
        [
            pl.lit("egfr_2021").alias("feature_name"),
            pl.lit("CKD-EPI-2021").alias("loinc_code"),
            pl.Series("value", egfr_vals),
            pl.lit("mL/min/1.73m2").alias("unit"),
        ]
    ).filter(pl.col("value").is_not_nan() & pl.col("value").is_between(1.0, 200.0))

    return pl.concat([meas, egfr_df], how="vertical_relaxed")


def build_trajectory_summaries(meas_all: pl.DataFrame) -> pl.DataFrame:
    """
    Compute strictly pre-landmark (days_to_landmark <= 0) baseline summaries:
      - Last observed value on or before landmark_date (plus recency in days)
      - Mean, SD, and TRUE visit-to-visit Average Real Variability (ARV) for SBP/DBP
      - OLS eGFR slope (mL/min/1.73m2 per year) when >=2 distinct days spanning >=90 days
    """
    # Step 1: Collapse same-day duplicate readings to 1 daily mean per (person, feature, date)
    daily = (
        meas_all.group_by(["person_id", "feature_name", "measurement_date", "days_to_landmark"])
        .agg(pl.col("value").mean().alias("daily_val"))
        .sort(["person_id", "feature_name", "measurement_date"])
    )

    # Step 2: Most recent pre-landmark value per feature (pivoted wide)
    last_obs = (
        daily.group_by(["person_id", "feature_name"])
        .agg(
            [
                pl.col("daily_val").last().alias("last_val"),
                pl.col("days_to_landmark").last().alias("last_days"),
            ]
        )
    )
    wide_last = last_obs.pivot(
        values="last_val", index="person_id", on="feature_name"
    )
    wide_last = wide_last.rename(
        {c: f"last_{c}" for c in wide_last.columns if c != "person_id"}
    )

    # Step 3: True Visit-to-Visit BP Variability (ARV = mean(|x_{t} - x_{t-1}|))
    bp_daily = daily.filter(pl.col("feature_name").is_in(["sbp", "dbp"])).with_columns(
        (pl.col("daily_val") - pl.col("daily_val").shift(1).over(["person_id", "feature_name"]))
        .abs()
        .alias("abs_diff")
    )
    bp_stats = (
        bp_daily.group_by(["person_id", "feature_name"])
        .agg(
            [
                pl.col("daily_val").count().alias("n_days"),
                pl.col("daily_val").mean().alias("mean_val"),
                pl.col("daily_val").std(ddof=1).alias("sd_val"),
                pl.col("abs_diff").mean().alias("arv_val"),
            ]
        )
    )
    sbp_stats = bp_stats.filter(pl.col("feature_name") == "sbp").select(
        [
            "person_id",
            pl.col("n_days").alias("sbp_n_days_lookback"),
            pl.col("mean_val").alias("sbp_mean_lookback"),
            pl.col("sd_val").alias("sbp_sd_lookback"),
            pl.col("arv_val").alias("sbp_arv_lookback"),
        ]
    )
    dbp_stats = bp_stats.filter(pl.col("feature_name") == "dbp").select(
        [
            "person_id",
            pl.col("mean_val").alias("dbp_mean_lookback"),
            pl.col("sd_val").alias("dbp_sd_lookback"),
            pl.col("arv_val").alias("dbp_arv_lookback"),
        ]
    )

    # Step 4: Pre-landmark linear eGFR slope (mL/min/1.73m2 per year)
    egfr_daily = daily.filter(pl.col("feature_name") == "egfr_2021").with_columns(
        (pl.col("days_to_landmark") / 365.25).alias("t_yr")
    )
    egfr_slope = (
        egfr_daily.group_by("person_id")
        .agg(
            [
                pl.col("daily_val").count().alias("egfr_n_days_lookback"),
                (pl.col("days_to_landmark").max() - pl.col("days_to_landmark").min()).alias("egfr_span_days"),
                pl.cov("t_yr", "daily_val").alias("cov_ty"),
                pl.var("t_yr").alias("var_t"),
                pl.col("daily_val").min().alias("egfr_min_lookback"),
            ]
        )
        .with_columns(
            pl.when((pl.col("egfr_n_days_lookback") >= 2) & (pl.col("egfr_span_days") >= 90) & (pl.col("var_t") > 0))
            .then(pl.col("cov_ty") / pl.col("var_t"))
            .otherwise(None)
            .alias("egfr_slope_per_yr_lookback")
        )
        .select(["person_id", "egfr_n_days_lookback", "egfr_min_lookback", "egfr_slope_per_yr_lookback"])
    )

    summary = (
        wide_last.join(sbp_stats, on="person_id", how="left")
        .join(dbp_stats, on="person_id", how="left")
        .join(egfr_slope, on="person_id", how="left")
    )

    # Derived real clinical ratios (ONLY from real observed columns, preserving NULLs!)
    if "last_sbp" in summary.columns and "last_dbp" in summary.columns:
        summary = summary.with_columns(
            [
                (pl.col("last_sbp") - pl.col("last_dbp")).alias("last_pulse_pressure"),
                (pl.col("last_dbp") + (pl.col("last_sbp") - pl.col("last_dbp")) / 3.0).alias("last_map"),
            ]
        )
    if "last_total_chol" in summary.columns and "last_hdl" in summary.columns:
        summary = summary.with_columns(
            (pl.col("last_total_chol") - pl.col("last_hdl")).alias("last_non_hdl")
        )
    if "last_triglycerides" in summary.columns and "last_glucose" in summary.columns:
        summary = summary.with_columns(
            (pl.col("last_triglycerides") * pl.col("last_glucose") / 2.0).log().alias("last_tyg_index")
        )

    return summary


def build_baseline_drugs(drugs: pl.DataFrame, cohort: pl.DataFrame) -> pl.DataFrame:
    """
    Active pharmacotherapy in the 180 days immediately preceding landmark_date
    [-180, 0] — strictly pre-landmark!
    """
    active = drugs.filter(
        (pl.col("start_days_to_landmark") <= 0)
        & (pl.col("drug_exposure_end_date_capped") >= pl.col("drug_exposure_start_date"))
    ).join(cohort.select(["person_id", "landmark_date"]), on="person_id", how="inner")

    active_180 = active.filter(
        (pl.col("landmark_date") - pl.col("drug_exposure_end_date_capped")).dt.total_days() <= 180
    )

    agg_exprs = [
        (pl.col("drug_class") == cls).any().cast(pl.Int8).alias(f"rx_active_{cls}")
        for cls in DRUG_CLASSES
    ]
    drug_wide = active_180.group_by("person_id").agg(agg_exprs)

    out = cohort.select(["person_id"]).join(drug_wide, on="person_id", how="left").fill_null(0)
    anti_htn_cols = ["rx_active_acei", "rx_active_arb", "rx_active_ccb", "rx_active_thiazide", "rx_active_beta_blocker", "rx_active_loop_diuretic", "rx_active_mra"]
    out = out.with_columns(pl.sum_horizontal(anti_htn_cols).alias("rx_anti_htn_class_count"))
    return out


def build_survival_and_horizon_outcomes(cohort: pl.DataFrame, endpoints: pl.DataFrame) -> pl.DataFrame:
    """
    Build clean prevalent flags, right-censored survival tuples (time, status),
    and horizon labels (1yr, 3yr, 5yr) where:
      - Prevalent cases (first_event_date <= landmark_date) get NULL incident horizon labels.
      - Patients censored before horizon H without an event get NULL binary horizon labels
        (avoiding false-negative censoring bias), while survival (time, status) retains everyone!
      - status: 0 = censored, 1 = target event, 2 = competing death before event.
    """
    df = cohort.select(
        ["person_id", "landmark_date", "censor_date", "death_date", "followup_days_post_landmark", "died_post_landmark"]
    ).join(
        endpoints.drop(["landmark_date", "censor_date", "death_date"]),
        on="person_id",
        how="left",
    )

    exprs = []
    for name, date_col in ENDPOINTS:
        is_prev = (pl.col(date_col).is_not_null() & (pl.col(date_col) <= pl.col("landmark_date"))).cast(pl.Int8)
        is_inc = (
            pl.col(date_col).is_not_null()
            & (pl.col(date_col) > pl.col("landmark_date"))
            & (pl.col(date_col) <= pl.col("censor_date"))
        )
        time_days = (
            pl.when(is_prev == 1)
            .then(None)
            .when(is_inc)
            .then((pl.col(date_col) - pl.col("landmark_date")).dt.total_days())
            .otherwise(pl.col("followup_days_post_landmark"))
        )
        # Competing-risks status: 0=censored, 1=incident event, 2=competing death
        cr_status = (
            pl.when(is_prev == 1)
            .then(None)
            .when(is_inc)
            .then(1)
            .when(pl.col("died_post_landmark") == 1)
            .then(2)
            .otherwise(0)
            .cast(pl.Int8)
        )
        exprs.extend(
            [
                is_prev.alias(f"prevalent_{name}"),
                time_days.alias(f"time_to_{name}_days"),
                cr_status.alias(f"status_{name}"),
            ]
        )

        for h in HORIZONS_YEARS:
            h_days = int(round(h * 365.25))
            y_h = (
                pl.when(is_prev == 1)
                .then(None)
                .when(is_inc & ((pl.col(date_col) - pl.col("landmark_date")).dt.total_days() <= h_days))
                .then(1)
                .when(pl.col("followup_days_post_landmark") >= h_days)
                .then(0)
                .otherwise(None)
                .cast(pl.Int8)
            )
            exprs.append(y_h.alias(f"y_{name}_{h}yr"))

    return df.with_columns(exprs)


def build_quarterly_sequences(meas_all: pl.DataFrame, drugs: pl.DataFrame, cohort: pl.DataFrame) -> pl.DataFrame:
    """
    Build strictly pre-landmark 90-day quarterly snapshots q in {-8, -7, ..., 0}
    (spanning 2.25 years up to landmark_date) with raw quarterly means,
    binary observation masks, and quarters-since-last-observation (delta_t).
    """
    q_meas = (
        meas_all.filter((pl.col("days_to_landmark") <= 0) & (pl.col("days_to_landmark") >= -810))
        .with_columns((pl.col("days_to_landmark") / 90.0).floor().cast(pl.Int16).clip(-8, 0).alias("quarter_rel"))
        .group_by(["person_id", "quarter_rel", "feature_name"])
        .agg(pl.col("value").mean().alias("q_val"))
    )
    q_wide = q_meas.pivot(values="q_val", index=["person_id", "quarter_rel"], on="feature_name")

    # Full dense grid: every patient x quarters -8..0
    grid = cohort.select(["person_id"]).join(
        pl.DataFrame({"quarter_rel": pl.Series(range(-8, 1), dtype=pl.Int16)}),
        how="cross",
    )
    seq = grid.join(q_wide, on=["person_id", "quarter_rel"], how="left").sort(["person_id", "quarter_rel"])

    # Add binary observation masks before any downstream forward-fill
    lab_cols = [c for c in CORE_LABS if c in seq.columns]
    mask_exprs = [pl.col(c).is_not_null().cast(pl.Int8).alias(f"mask_{c}") for c in lab_cols]
    seq = seq.with_columns(mask_exprs)

    # Quarterly active drug exposure indicators (strictly <= 0)
    q_drugs = (
        drugs.filter((pl.col("start_days_to_landmark") <= 0) & (pl.col("start_days_to_landmark") >= -810))
        .with_columns((pl.col("start_days_to_landmark") / 90.0).floor().cast(pl.Int16).clip(-8, 0).alias("quarter_rel"))
        .group_by(["person_id", "quarter_rel"])
        .agg([(pl.col("drug_class") == cls).any().cast(pl.Int8).alias(f"q_rx_{cls}") for cls in DRUG_CLASSES])
    )
    seq = seq.join(q_drugs, on=["person_id", "quarter_rel"], how="left")
    for cls in DRUG_CLASSES:
        col = f"q_rx_{cls}"
        if col in seq.columns:
            seq = seq.with_columns(pl.col(col).fill_null(0))
    return seq


def make_patient_splits(tabular: pl.DataFrame, seed: int = 42) -> pl.DataFrame:
    """
    Patient-level 70/15/15 split stratified by any 3-year incident TOD event,
    preserving natural population prevalence (NO artificial case oversampling in val/test!).
    """
    y3_cols = [f"y_{name}_3yr" for name, _ in ENDPOINTS if f"y_{name}_3yr" in tabular.columns]
    strat_df = tabular.select(
        [
            "person_id",
            pl.max_horizontal([pl.col(c).fill_null(0) for c in y3_cols]).alias("any_3yr_event"),
        ]
    )
    pids = strat_df["person_id"].to_numpy()
    strat = strat_df["any_3yr_event"].to_numpy()

    train_p, temp_p, _, temp_s = train_test_split(pids, strat, test_size=0.30, random_state=seed, stratify=strat)
    val_p, test_p = train_test_split(temp_p, test_size=0.50, random_state=seed, stratify=temp_s)

    return pl.concat(
        [
            pl.DataFrame({"person_id": train_p, "split": "train"}),
            pl.DataFrame({"person_id": val_p, "split": "val"}),
            pl.DataFrame({"person_id": test_p, "split": "test"}),
        ]
    )


def run_leakage_and_hygiene_audit(
    meas: pl.DataFrame,
    drugs: pl.DataFrame,
    tabular: pl.DataFrame,
    splits: pl.DataFrame,
) -> dict:
    """
    Hard pre-modeling assertions designed to catch every bug found in the
    previous pipeline (future leakage, constant/synthetic columns, duplicated
    endpoints, target-leaked covariates, and split overlap).
    """
    print("\n=== Running Automated Leakage & Data Hygiene Audit ===")

    # 1. Zero future timestamps in measurements or drugs
    max_meas_day = meas["days_to_landmark"].max()
    max_drug_day = drugs["start_days_to_landmark"].max()
    assert max_meas_day is None or max_meas_day <= 0, f"LEAKAGE: Measurement after landmark ({max_meas_day} days)!"
    assert max_drug_day is None or max_drug_day <= 0, f"LEAKAGE: Drug exposure after landmark ({max_drug_day} days)!"
    print(f"  [PASS] Temporal barrier: max_meas_day={max_meas_day}, max_drug_day={max_drug_day}")

    # 2. Strictly positive incident time-to-event for all non-prevalent rows
    for name, _ in ENDPOINTS:
        t_col = f"time_to_{name}_days"
        min_t = tabular.filter(pl.col(f"prevalent_{name}") == 0)[t_col].min()
        assert min_t is None or min_t > 0, f"LEAKAGE: Non-positive follow-up for {name} (min={min_t})!"
    print("  [PASS] Survival time positivity: all at-risk time-to-event > 0 days")

    # 3. Zero constant columns (catches hardcoded synthetic variables)
    const_cols = [
        c for c in tabular.columns
        if tabular[c].drop_nulls().n_unique() <= 1
    ]
    assert len(const_cols) == 0, f"HYGIENE FAIL: Constant columns detected: {const_cols}"
    print("  [PASS] Zero constant / hardcoded columns")

    # 4. Zero identical outcome columns (catches HF == MI copy bug)
    y3_cols = [f"y_{name}_3yr" for name, _ in ENDPOINTS]
    for i in range(len(y3_cols)):
        for j in range(i + 1, len(y3_cols)):
            c1, c2 = y3_cols[i], y3_cols[j]
            sub = tabular.select([c1, c2]).drop_nulls()
            if len(sub) > 0:
                eq_rate = (sub[c1] == sub[c2]).mean()
                assert eq_rate < 0.999, f"ENDPOINT BUG: {c1} and {c2} are identical ({eq_rate:.4f})!"
    print("  [PASS] All clinical endpoints are distinct")

    # 5. Suspicious feature-target correlation check (catches beta_blocker == HF leakage)
    num_features = [
        c for c in tabular.columns
        if c not in {"person_id", "year_of_birth"}
        and not c.startswith(("y_", "time_to_", "status_", "prevalent_", "first_", "followup_", "died_"))
        and tabular.schema[c].is_numeric()
    ]
    for target in y3_cols:
        for feat in num_features:
            sub = tabular.select([feat, target]).drop_nulls()
            if len(sub) > 100 and sub[feat].std() and sub[target].std():
                r = abs(float(sub.select(pl.corr(feat, target)).item()))
                assert r < 0.90, f"POTENTIAL LEAKAGE: |corr({feat}, {target})| = {r:.4f}!"
    print("  [PASS] No near-deterministic feature-to-target leakage (all |r| < 0.90)")

    # 6. Zero patient overlap across train / val / test
    assert splits["person_id"].n_unique() == len(splits), "SPLIT LEAKAGE: Duplicate person_id across splits!"
    print("  [PASS] Strict patient-level train / val / test isolation")

    # Build AoU-safe aggregate audit report (every count >=20 masked)
    endpoint_summary = {}
    for name, _ in ENDPOINTS:
        n_prev = int(tabular[f"prevalent_{name}"].sum())
        y3 = tabular[f"y_{name}_3yr"].drop_nulls()
        n_eval = len(y3)
        n_inc = int(y3.sum())
        endpoint_summary[name] = {
            "prevalent_excluded": safe_count(n_prev),
            "at_risk_3yr_complete": safe_count(n_eval),
            "incident_3yr_events": safe_count(n_inc),
            "incident_3yr_rate_pct": round(100.0 * n_inc / n_eval, 2) if n_eval >= 20 and n_inc >= 20 else "masked",
        }

    report = {
        "total_cohort_n": safe_count(len(tabular)),
        "split_counts": {
            row["split"]: safe_count(row["len"])
            for row in splits.group_by("split").len().iter_rows(named=True)
        },
        "endpoints_3yr_incident": endpoint_summary,
    }
    return report


def main():
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    print("Loading raw BigQuery-extracted Parquets...")
    cohort = pl.read_parquet(RAW_DIR / "cohort_landmarks.parquet")
    endpoints = pl.read_parquet(RAW_DIR / "endpoints_separated.parquet")
    meas = pl.read_parquet(RAW_DIR / "measurements_pre_landmark.parquet")
    drugs = pl.read_parquet(RAW_DIR / "drugs_pre_landmark.parquet")
    comorb = pl.read_parquet(RAW_DIR / "comorbidities_and_surveys.parquet")

    print("Computing race-free 2021 CKD-EPI eGFR from serum creatinine...")
    meas_all = add_ckd_epi_egfr(meas, cohort)

    print("Building pre-landmark trajectory summaries (true ARV, eGFR slope, latest labs)...")
    traj_summary = build_trajectory_summaries(meas_all)

    print("Building active pre-landmark pharmacotherapy flags...")
    drug_summary = build_baseline_drugs(drugs, cohort)

    print("Constructing right-censored survival & horizon outcomes...")
    outcomes = build_survival_and_horizon_outcomes(cohort, endpoints)

    tabular = (
        cohort.join(traj_summary, on="person_id", how="left")
        .join(drug_summary, on="person_id", how="left")
        .join(comorb, on="person_id", how="left")
        .join(
            outcomes.drop(["landmark_date", "censor_date", "death_date", "followup_days_post_landmark", "died_post_landmark"]),
            on="person_id",
            how="inner",
        )
    )

    print("Building 9-quarter pre-landmark temporal sequences (q=-8..0)...")
    quarterly = build_quarterly_sequences(meas_all, drugs, cohort)

    print("Creating patient-level 70/15/15 splits...")
    splits = make_patient_splits(tabular)

    audit_report = run_leakage_and_hygiene_audit(meas_all, drugs, tabular, splits)

    tabular.write_parquet(PROC_DIR / "landmark_tabular_features.parquet")
    quarterly.write_parquet(PROC_DIR / "landmark_quarterly_90d.parquet")
    splits.write_parquet(PROC_DIR / "patient_splits.parquet")
    (PROC_DIR / "audit_summary_safe.json").write_text(json.dumps(audit_report, indent=2), encoding="utf-8")

    print("\nSaved processed artifacts to `data_processed/` inside AoU VM.")
    print(json.dumps(audit_report, indent=2))


if __name__ == "__main__":
    main()
