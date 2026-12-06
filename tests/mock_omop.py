"""
mock_omop.py
------------
100% SYNTHETIC test fixture generator (ZERO real patient data).
Generates mock Parquet files matching the exact output schemas of
`src/extract_from_bigquery.py` so the entire landmarking, leakage-audit,
and neural digital twin pipeline can be unit-tested locally before
running inside the NIH All of Us Researcher Workbench.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
import numpy as np
import polars as pl


def generate_mock_omop(out_dir: Path, n_patients: int = 1200, seed: int = 42) -> None:
    rng = np.random.default_rng(seed)
    out_dir.mkdir(parents=True, exist_ok=True)

    pids = np.arange(1, n_patients + 1, dtype=np.int64)
    yob = rng.integers(1938, 1995, size=n_patients)
    sex = rng.choice(["Female", "Male", "Prefer Not To Answer"], size=n_patients, p=[0.54, 0.44, 0.02])
    race = rng.choice(["White", "Black or African American", "Asian", "More than one population"], size=n_patients, p=[0.55, 0.25, 0.10, 0.10])
    eth = rng.choice(["Not Hispanic or Latino", "Hispanic or Latino"], size=n_patients, p=[0.82, 0.18])

    base_date = dt.date(2012, 1, 1)
    htn_offsets = rng.integers(0, 365 * 6, size=n_patients)
    first_htn = [base_date + dt.timedelta(days=int(d)) for d in htn_offsets]
    landmarks = [d + dt.timedelta(days=730) for d in first_htn]
    age_at_lm = [lm.year - int(y) for lm, y in zip(landmarks, yob)]

    followup_days = rng.integers(90, 365 * 7, size=n_patients)
    died_flag = (rng.random(n_patients) < 0.08).astype(np.int8)
    death_dates = [
        (lm + dt.timedelta(days=int(f))) if died else None
        for lm, f, died in zip(landmarks, followup_days, died_flag)
    ]
    censor_dates = [lm + dt.timedelta(days=int(f)) for lm, f in zip(landmarks, followup_days)]
    first_obs = [d - dt.timedelta(days=int(rng.integers(365, 1200))) for d in first_htn]

    cohort = pl.DataFrame(
        {
            "person_id": pids,
            "year_of_birth": yob,
            "age_at_landmark": age_at_lm,
            "sex_at_birth": sex,
            "gender": sex,
            "race": race,
            "ethnicity": eth,
            "first_htn_date": first_htn,
            "landmark_date": landmarks,
            "n_htn_dx_days": rng.integers(2, 30, size=n_patients),
            "pre_landmark_bp_days": rng.integers(2, 20, size=n_patients),
            "pre_landmark_creat_days": rng.integers(2, 12, size=n_patients),
            "first_obs_date": first_obs,
            "last_obs_date": censor_dates,
            "death_date": death_dates,
            "censor_date": censor_dates,
            "followup_days_post_landmark": followup_days,
            "died_post_landmark": died_flag,
        }
    )
    cohort.write_parquet(out_dir / "cohort_landmarks.parquet")

    # 2. Separated endpoints (realistic low/moderate prevalence + distinct events)
    def synth_event_dates(prev_prob: float, inc_prob: float):
        dates = []
        for lm, f in zip(landmarks, followup_days):
            u = rng.random()
            if u < prev_prob:
                dates.append(lm - dt.timedelta(days=int(rng.integers(1, 700))))
            elif u < prev_prob + inc_prob:
                dates.append(lm + dt.timedelta(days=int(rng.integers(1, max(2, int(f))))))
            else:
                dates.append(None)
        return dates

    endpoints = pl.DataFrame(
        {
            "person_id": pids,
            "landmark_date": landmarks,
            "censor_date": censor_dates,
            "death_date": death_dates,
            "first_ckd_dx_date": synth_event_dates(0.08, 0.14),
            "first_esrd_dx_date": synth_event_dates(0.01, 0.03),
            "first_hf_date": synth_event_dates(0.05, 0.10),
            "first_mi_date": synth_event_dates(0.04, 0.07),
            "first_ischemic_stroke_date": synth_event_dates(0.03, 0.06),
            "first_hemorrhagic_stroke_date": synth_event_dates(0.01, 0.025),
        }
    )
    endpoints.write_parquet(out_dir / "endpoints_separated.parquet")

    # 3. Longitudinal measurements STRICTLY <= landmark_date
    meas_rows = []
    lab_specs = [
        ("sbp", "8480-6", "mmHg", 138.0, 16.0, 80, 230, 6),
        ("dbp", "8462-4", "mmHg", 83.0, 10.0, 45, 130, 6),
        ("heart_rate", "8867-4", "bpm", 74.0, 11.0, 45, 130, 4),
        ("bmi", "39156-5", "kg/m2", 30.2, 5.5, 18, 55, 3),
        ("creatinine", "2160-0", "mg/dL", 1.05, 0.35, 0.4, 6.0, 4),
        ("uacr", "14959-1", "mg/g", 35.0, 45.0, 1.0, 1500.0, 2),
        ("hba1c", "4548-4", "%", 6.2, 1.1, 4.5, 13.0, 3),
        ("glucose", "2345-7", "mg/dL", 112.0, 30.0, 65, 350, 3),
        ("total_chol", "2093-3", "mg/dL", 190.0, 38.0, 90, 340, 2),
        ("hdl", "2085-9", "mg/dL", 51.0, 14.0, 22, 110, 2),
        ("ldl", "13457-7", "mg/dL", 110.0, 32.0, 35, 240, 2),
        ("triglycerides", "2571-8", "mg/dL", 150.0, 65.0, 40, 600, 2),
        ("potassium", "2823-3", "mmol/L", 4.3, 0.4, 2.8, 6.2, 3),
        ("sodium", "2951-2", "mmol/L", 139.0, 3.0, 125, 150, 3),
        ("hemoglobin", "718-7", "g/dL", 13.6, 1.5, 8.0, 18.0, 2),
    ]
    for i, pid in enumerate(pids):
        lm = landmarks[i]
        for fname, loinc, unit, mu, sd, lo, hi, k_max in lab_specs:
            k = int(rng.integers(2 if fname in {"sbp", "dbp", "creatinine"} else 0, k_max + 1))
            if k == 0:
                continue
            offsets = rng.choice(np.arange(-800, 1), size=k, replace=False)
            vals = np.clip(rng.normal(mu, sd, size=k), lo, hi)
            for off, v in zip(offsets, vals):
                m_date = lm + dt.timedelta(days=int(off))
                meas_rows.append((int(pid), m_date, int(off), fname, loinc, float(v), unit))

    meas_df = pl.DataFrame(
        meas_rows,
        schema=["person_id", "measurement_date", "days_to_landmark", "feature_name", "loinc_code", "value", "unit"],
        orient="row",
    )
    meas_df.write_parquet(out_dir / "measurements_pre_landmark.parquet")

    # 4. Drug exposures STRICTLY <= landmark_date
    drug_classes = ["acei", "arb", "ccb", "thiazide", "loop_diuretic", "mra", "beta_blocker", "sglt2i", "glp1ra", "statin"]
    drug_probs = [0.35, 0.25, 0.30, 0.28, 0.10, 0.05, 0.25, 0.08, 0.06, 0.45]
    drug_rows = []
    for i, pid in enumerate(pids):
        lm = landmarks[i]
        for cls, p in zip(drug_classes, drug_probs):
            if rng.random() < p:
                start_off = int(rng.integers(-700, -10))
                dur = int(rng.integers(30, 360))
                s_date = lm + dt.timedelta(days=start_off)
                e_date = min(lm, s_date + dt.timedelta(days=dur))
                drug_rows.append((int(pid), cls, s_date, e_date, start_off))

    drugs_df = pl.DataFrame(
        drug_rows,
        schema=["person_id", "drug_class", "drug_exposure_start_date", "drug_exposure_end_date_capped", "start_days_to_landmark"],
        orient="row",
    )
    drugs_df.write_parquet(out_dir / "drugs_pre_landmark.parquet")

    # 5. Comorbidities & PPI Smoking
    comorb = pl.DataFrame(
        {
            "person_id": pids,
            "hx_diabetes": (rng.random(n_patients) < 0.28).astype(np.int8),
            "hx_afib": (rng.random(n_patients) < 0.11).astype(np.int8),
            "hx_cad_ihd": (rng.random(n_patients) < 0.16).astype(np.int8),
            "hx_dyslipidemia": (rng.random(n_patients) < 0.52).astype(np.int8),
            "hx_osa": (rng.random(n_patients) < 0.15).astype(np.int8),
            "hx_copd": (rng.random(n_patients) < 0.12).astype(np.int8),
            "hx_pvd": (rng.random(n_patients) < 0.07).astype(np.int8),
            "hx_malignancy": (rng.random(n_patients) < 0.10).astype(np.int8),
            "hx_liver_disease": (rng.random(n_patients) < 0.05).astype(np.int8),
            "smoking_survey_date": [lm - dt.timedelta(days=int(rng.integers(10, 400))) for lm in landmarks],
            "current_smoker_ppi": (rng.random(n_patients) < 0.15).astype(np.int8),
            "ever_smoker_ppi": (rng.random(n_patients) < 0.42).astype(np.int8),
        }
    )
    comorb.write_parquet(out_dir / "comorbidities_and_surveys.parquet")
    print(f"Generated synthetic mock OMOP tables for {n_patients:,} patients in `{out_dir}`.")


if __name__ == "__main__":
    generate_mock_omop(Path("data_raw"))
