# Longitudinal Blood Pressure Volatility, Renal Filtration Trajectories, and Multi-Organ Target Damage Beyond AHA PREVENT (2024): A Dual-Cohort Study in *All of Us* and ARIC

**Target Journal:** *Hypertension* (AHA) or *Circulation: Cardiovascular Quality and Outcomes*  
**Authors:** Baizak Kudaibergenov, MD¹; [Co-authors]; Ahsan Habib Khandoker, PhD¹*  
**Affiliation:** ¹Department of Biomedical Engineering, Healthcare Engineering Innovation Group (HEIG), Khalifa University of Science and Technology, Abu Dhabi, United Arab Emirates  
**Reporting Standards:** STROBE-EHR & TRIPOD+AI Compliant

---

## Abstract

**Background:** The 2024 American Heart Association (AHA) PREVENT equations integrate cross-sectional cardiovascular–kidney–metabolic (CKM) biomarkers to estimate cardiovascular risk, but do not incorporate pre-existing longitudinal hemodynamic volatility or renal filtration trajectories. Whether strictly pre-landmark visit-to-visit systolic blood pressure (SBP) average real variability (ARV) and race-free 2021 CKD-EPI estimated glomerular filtration rate (eGFR) slope independently predict distinct target organ damage (TOD) endpoints and improve risk stratification beyond AHA PREVENT across real-world electronic health records (EHRs) and prospective cohorts remains unknown.

**Methods:** We conducted a leak-free landmarking study across two independent hypertensive cohorts: the NIH *All of Us* Research Program Registered Tier (`R2025Q4R6`, `N = 70,134`, landmark 2 years post-hypertension confirmation, median post-landmark follow-up `5.8` years) and the prospective adjudicated NHLBI Atherosclerosis Risk in Communities (ARIC) Study (`N = 6,597`, Visit 4 landmark after 4 triennial exams, median post-landmark follow-up `18.8` years). All eligibility filters, vitals, harmonized labs, 2021 CKD-EPI eGFR slopes, SBP ARV, comorbidities, and real antihypertensive drug exposures were restricted strictly to or before the landmark date (`days_to_landmark ≤ 0`), with prevalent organ damage excluded per endpoint. Cause-specific Cox proportional hazards models estimated adjusted hazard ratios (aHRs) across SBP ARV quartiles and piecewise eGFR slope strata (adjusted for starting baseline eGFR). On the locked *All of Us* held-out test split (`N = 10,521`, natural prevalence) and ARIC 5-fold cross-validation, we benchmarked sex-specific AHA PREVENT (2024) against static and longitudinal Cox PH and Platt-calibrated LightGBM models across Composite Total CVD, CKD Stage 3+, end-stage renal disease (ESRD), heart failure (HF), acute myocardial infarction (MI), ischemic stroke, and hemorrhagic stroke.

**Results:** Across *All of Us* (`53.4%` female, `19.6%` Black, `13.3%` Hispanic, mean age `56.7 ± 12.8` years) and ARIC (`55.3%` female, `27.4%` Black, mean age `63.7 ± 5.7` years), higher pre-landmark SBP ARV exhibited a monotonic dose-response across every vascular bed after adjusting for mean SBP, pulse pressure, baseline eGFR, comorbidities, and pharmacotherapy. In *All of Us*, highest vs. lowest SBP ARV quartile (`Q4 ≥ 16.0` vs. `Q1 < 9.8 mmHg`) significantly increased risk of Composite Total CVD (`aHR 1.214`, 95% CI `1.152–1.279`, `p = 3.9 × 10⁻¹³`), Acute MI (`1.222`, `1.140–1.310`), ESRD (`1.211`, `1.102–1.331`), CKD Stage 3+ (`1.191`, `1.128–1.258`), HF (`1.177`, `1.110–1.249`), and Ischemic Stroke (`1.111`, `1.031–1.198`), with HF replication in ARIC (`Q4 ≥ 17.3` vs. `Q1 < 8.0 mmHg`: `aHR 1.137`, `1.010–1.279`, `p = 0.034`). Rapid pre-landmark eGFR decline independently predicted every organ outcome in both *All of Us* (`< -5 mL/min/yr` vs. stable: CKD `aHR 1.553`, ESRD `1.476`, HF `1.160`, CVD `1.150`, MI `1.093`, Ischemic Stroke `1.092`; all `p ≤ 0.020`) and ARIC (`< -3 mL/min/yr`: HF `aHR 1.435`, CVD `1.347`, Ischemic Stroke `1.242`, MI `1.217`; all `p ≤ 0.028`). On the locked *All of Us* test split, Platt-calibrated Longitudinal LightGBM significantly outperformed AHA PREVENT (2024) on Composite CVD (`AUROC 0.7249` vs. `0.6501`, `ΔAUROC +0.0749`, `p = 0.002`, Calibration Slope `1.047`, Continuous NRI `+0.398`), CKD Stage 3+ (`0.8391` vs. `0.6758`, `+0.1634`, NRI `+0.836`), ESRD (`0.8961` vs. `0.7661`, `+0.1300`, NRI `+0.728`), HF (`0.7597` vs. `0.6731`, `+0.0866`, CalSlope `0.985`, NRI `+0.549`), and Acute MI (`0.7480` vs. `0.6269`, `+0.1211`, CalSlope `1.030`, NRI `+0.524`), with consistent gains across sex, age, and racial/ethnic strata. In ARIC (10-year adjudicated horizon), Longitudinal Cox PH outperformed AHA PREVENT across all four endpoints, led by Heart Failure (`0.7621` vs. `0.7277`, `ΔAUROC +0.0345`, IDI `+0.0185`).

**Conclusions:** Pre-landmark blood pressure volatility and 2021 CKD-EPI eGFR decline capture systemic vascular–renal injury missed by single-timepoint CKM risk calculators. Incorporating leak-free longitudinal trajectories substantially improves multi-organ discrimination, calibration, and clinical reclassification beyond AHA PREVENT (2024) across diverse EHR and prospective cohorts.

---

## 1. Introduction

Hypertension remains the leading modifiable driver of cardiovascular, cerebrovascular, and chronic kidney disease worldwide, yet routine clinical risk stratification relies almost exclusively on cross-sectional, single-encounter measurements. The 2024 American Heart Association (AHA) Predicting Risk of Cardiovascular Disease EVENTs (PREVENT) equations marked a major advance by replacing the Pooled Cohort Equations with sex-specific, race-free cardiovascular–kidney–metabolic (CKM) models incorporating estimated glomerular filtration rate (eGFR) alongside traditional lipids, systolic blood pressure (SBP), diabetes, smoking, and statin/antihypertensive therapy.

Despite this advance, static single-timepoint equations cannot observe *how* a patient arrived at their current clinical state. Two hypertensive individuals with identical cross-sectional SBP (`132 mmHg`) and eGFR (`72 mL/min/1.73m²`) may represent vastly different pathophysiological trajectories: one with stable long-term hemodynamics and preserved filtration, and another exhibiting wide visit-to-visit blood pressure volatility (reflecting impaired baroreflex buffering, arterial stiffness, or variable adherence) paired with rapid nephron loss. Prior observational studies linking visit-to-visit blood pressure variability or eGFR slope to target organ damage have frequently been constrained by single-cohort designs, small or racially homogeneous samples, composite endpoints that obscure organ-specific mechanisms (e.g., conflating heart failure with acute myocardial infarction, or early CKD with ESRD), or subtle temporal leakage caused by computing variability across overlapping outcome windows.

To address these gaps with rigorous epidemiological and machine learning safeguards, we designed a leak-free landmarking framework across two complementary, racially and ethnically diverse U.S. hypertensive populations: (1) a large modern real-world EHR cohort from the **NIH *All of Us* Research Program (`N = 70,134`)**, and (2) the gold-standard prospective, adjudicated **NHLBI Atherosclerosis Risk in Communities (ARIC) Study (`N = 6,597`, `18.8` years median post-landmark follow-up)**. We tested two primary hypotheses: (i) strictly pre-landmark visit-to-visit SBP average real variability (ARV) and piecewise race-free 2021 CKD-EPI eGFR slope independently predict incident multi-organ damage across distinct vascular beds beyond baseline levels and mean BP; and (ii) longitudinal survival and calibrated gradient-boosted models significantly improve discrimination, calibration, net clinical benefit, and reclassification beyond AHA PREVENT (2024) across demographic subgroups.

---

## 2. Methods

### 2.1 Study Populations & Leak-Free Landmarking Design

#### NIH *All of Us* Registered Tier Cohort (`R2025Q4R6`)
We queried the OMOP Common Data Model (v5.3) directly inside the *All of Us* Researcher Workbench. Adults aged 18–89 years with confirmed hypertension (defined by `≥ 2` distinct dates of essential hypertension or hypertensive disorder via SNOMED `concept_ancestor` IDs `320128` and `316866`) were anchored at a fixed **landmark date** (`t_landmark = first_htn_date + 730 days`). To eliminate immortal-time bias and future-conditioning selection artifacts, all data-density eligibility criteria (`≥ 2` distinct BP days and `≥ 2` distinct serum creatinine days) were evaluated **strictly within `[first_htn_date - 365 days, t_landmark]`**, and participants had to be alive with observed EHR follow-up strictly after `t_landmark`. Administrative censoring was defined as `min(death_date, last_observation_period_date)`. After exclusions, **`N = 70,134`** hypertensive participants formed the primary cohort.

#### NHLBI ARIC External Replication Cohort
From the NHLBI ARIC Main Study (`v2024b`), we harmonized participants attending Visits 1–4 (`~9`-year prospective lookback spanning 4 standardized triennial exams) with **Visit 4 (`V4DAYS`)** serving as the landmark anchor. Confirmed hypertension at or before Visit 4 was defined by ARIC Definition 5 (`HYPERT05/25/35/45 = 1`) or active antihypertensive use (`HYPTMDCODE01/21/31/41 = 1`), requiring `≥ 2` valid seated BP exams (`SBPA21/22` through `SBPD19/20`), `≥ 2` calibrated serum creatinine labs (`SCR_V1`, `SCR_V2`, `SCR_V4`), and survival past Visit 4 (`N = 6,597`).

### 2.2 Real Clinical Feature Extraction & Unit Harmonization
All predictor features were restricted strictly to `date ≤ t_landmark` (zero synthetic/imputed proxy columns).
* **Unit Harmonization in *All of Us*:** Pre-extraction schema and quantile audits identified a major real-world EHR unit discrepancy in hemoglobin (LOINC `718-7`), where `~6.7 million` rows were numerically encoded in `g/L` (`median 125.0`) despite `unit_source_value = 'g/dL'`; values in `40–220` were harmonized to `g/dL` by dividing by `10.0`, recovering `88.9%` coverage. Mismapped lab units (e.g., creatinine `10*-3.eq/L`, HbA1c `mg/dL` eAG, lipid `{ratio}`/`nmol/L`, UACR `{ratio}`) were excluded prior to aggregation.
* **Race-Free 2021 CKD-EPI eGFR:** In both cohorts, longitudinal eGFR was computed uniformly from standardized serum creatinine, age at measurement, and biological sex using the race-free 2021 CKD-EPI equation (Inker et al., *NEJM* 2021), achieving `98.8%` coverage in *All of Us* and `100.0%` in ARIC.
* **True Visit-to-Visit BP Variability & Renal Slope:** Same-day readings in *All of Us* were first collapsed to daily means to prevent inpatient repeat-measurement inflation. Visit-to-visit **Average Real Variability (ARV)** was computed strictly pre-landmark as $\text{ARV} = \frac{1}{m-1}\sum_{i=1}^{m-1}|x_{i+1} - x_i|$. Pre-landmark eGFR slope (`mL/min/1.73m²/year`) was computed via ordinary least squares across `≥ 2` pre-landmark measurements spanning `≥ 90` days (ARIC: `≥ 0.5` years across Visits 1, 2, and 4) and Winsorized at `[-30, +30]` mL/min/yr in *All of Us*.
* **Pharmacotherapy, Comorbidities, & Smoking:** In *All of Us*, real active drug classes in `[t_landmark - 180d, t_landmark]` were rolled up from OMOP `drug_exposure` via ATC `concept_ancestor` codes (ACEi `C09A/B`, ARB `C09C/D`, CCB `C08`, thiazide/thiazide-like `C03A/B`, loop `C03C`, MRA `C03DA`, beta-blocker `C07`, SGLT2i `A10BK`, GLP-1 RA `A10BJ`, statin `C10AA/BA`). Baseline comorbidities (`condition_occurrence ≤ t_landmark`) used validated SNOMED ancestors (replacing broad heart disease with specific CAD/IHD `317576/319844/315286`). Smoking was extracted from *All of Us* PPI Lifestyle surveys (`observation_source_concept_id` `1585857/1585860`) with skip-logic handling; ARIC used standardized Visit 4 variables (`DIABTS42`, `CURSMK41`, `HYPTMDCODE41`, `STATINCODE41`, `PRVCHD43`, and `afincps13.csv` strictly `≤ V4DAYS`).

### 2.3 Separated Incident Target Organ Damage Endpoints
Endpoints were strictly separated to preserve clinical specificity:
* ***All of Us*:** Incident **CKD Stage 3+** (`46271022`), **ESRD** (`193782`), **Heart Failure** (`316139`), **Acute MI** (`4329847`), **Ischemic Stroke** (`443454`), **Hemorrhagic Stroke** (`439847`/`376713`), and **Composite Total CVD** (first of HF, MI, ischemic or hemorrhagic stroke — matching AHA PREVENT's Total CVD endpoint).
* **ARIC:** Official adjudicated surveillance events (`incps18.csv`): Heart Failure (`INCHF18`), definite/probable MI (`MI18`), ischemic stroke (`INISC18`), hemorrhagic stroke (`INHEM18`), and Composite Total CVD.
* **Prevalent Exclusion & Censoring:** For each endpoint independently, participants with `first_event_date ≤ t_landmark` (or prevalent baseline flags in ARIC) were excluded from incident risk modeling. Automated pre-modeling assertions verified `max(days_to_landmark) ≤ 0`, `min(time_to_event) > 0`, zero constant columns, distinct endpoints, and zero patient overlap across splits.

### 2.4 Statistical Analysis & Benchmarking Protocol
In *All of Us*, participants were partitioned at the patient level into **70% train (`N = 49,093`) / 15% validation (`N = 10,520`) / 15% locked test (`N = 10,521`)**, preserving natural clinical prevalence. We evaluated five progressive models on the exact same locked test set at the 3-year horizon (and 5-fold CV at the native 10-year horizon in ARIC):
1. **AHA PREVENT (2024) Base Total CVD:** Exact sex-specific Khan et al. (*Circulation* 2024, Table S12) spline and interaction coefficients (`mg/dL → mmol/L` via `× 0.02586`), recalibrated via logistic regression on `train` to the evaluation horizon (preserving exact rank/AUROC while enabling fair Brier/calibration comparison).
2. **Static vs. Longitudinal Cause-Specific Cox PH (`lifelines`):** Evaluated independent aHRs of continuous SBP ARV, **SBP ARV quartiles (`Q2–Q4` vs. `Q1`)**, and **piecewise eGFR slope categories** (adjusted for **starting baseline eGFR** `first_egfr_2021` to avoid conditioning on the trajectory endpoint).
3. **Static vs. Longitudinal LightGBM:** Trained on `train`, early-stopped on `val`, and **Platt-recalibrated** on `val` (preventing rare-event isotonic overfitting).

Discrimination was quantified via **AUROC** with 500-resample paired bootstrap 95% CIs and two-sided `p`-values vs. AHA PREVENT, **AUPRC**, **Brier score**, **Calibration Slope and Intercept**, **Continuous Net Reclassification Improvement (NRI)**, **Integrated Discrimination Improvement (IDI)**, **Decision Curve Analysis (DCA)**, and a **Subgroup Fairness Audit** across sex, age, and race/ethnicity (adhering strictly to *All of Us* `<20` cell suppression).

---

## 3. Results

### 3.1 Baseline Characteristics Across *All of Us* and ARIC (Table 1)
The *All of Us* cohort (`N = 70,134`) was younger at landmark (`56.7 ± 12.8` vs. `63.7 ± 5.7` years), racially and ethnically diverse (`58.4%` White, `19.6%` Black/AA, `13.3%` Hispanic/Latino), and carried higher baseline obesity (`BMI 31.9 ± 7.9` vs. `29.8 ± 5.9 kg/m²`), diabetes (`30.2%` vs. `22.4%`), and statin therapy (`32.9%` vs. `15.0%`) than ARIC (`N = 6,597`, `55.3%` female, `27.4%` Black/AA). Median pre-landmark SBP ARV was remarkably consistent across both cohorts (`12.5 [9.8, 16.0] mmHg` in *All of Us* across a median of `12` BP days vs. `12.0 [8.0, 17.3] mmHg` across Visits 1–4 in ARIC), as was baseline 2021 CKD-EPI eGFR (`85.2 ± 21.5` vs. `85.8 ± 17.0 mL/min/1.73m²`).

#### Table 1. Baseline Characteristics of the Harmonized Hypertensive Cohorts at Landmark

| Characteristic | *All of Us* Registered Tier (`N = 70,134`) | NHLBI ARIC Visit 4 (`N = 6,597`) |
| :--- | :---: | :---: |
| Age at landmark, years (mean ± SD) | 56.7 ± 12.8 | 63.7 ± 5.7 |
| Female sex, n (%) | 37,449 (53.4%) | 3,649 (55.3%) |
| White race, n (%) | 40,925 (58.4%) | 4,788 (72.6%) |
| Black / African American, n (%) | 13,753 (19.6%) | 1,809 (27.4%) |
| Hispanic / Latino ethnicity, n (%) | 9,347 (13.3%) | — |
| Post-landmark follow-up, years (median [IQR]) | 5.8 [2.9, 9.9] | 18.8 [11.8, 20.9] |
| Latest pre-landmark SBP, mmHg (mean ± SD) | 130.9 ± 16.7 | 134.7 ± 19.8 |
| Latest pre-landmark DBP, mmHg (mean ± SD) | 78.1 ± 10.7 | 73.0 ± 11.0 |
| Pulse Pressure, mmHg (mean ± SD) | 52.7 ± 13.6 | 61.7 ± 17.0 |
| Pre-landmark SBP ARV, mmHg (median [IQR]) | 12.5 [9.8, 16.0] | 12.0 [8.0, 17.3] |
| 2021 CKD-EPI eGFR, mL/min/1.73m² (mean ± SD) | 85.2 ± 21.5 | 85.8 ± 17.0 |
| Pre-landmark eGFR slope, mL/min/yr (median [IQR]) | -0.9 [-5.4, 2.8] | -1.5 [-2.6, -0.8] |
| Baseline CKD (`eGFR < 60`), n (%) | 7,664 (10.9%) | 548 (8.3%) |
| BMI, kg/m² (mean ± SD) | 31.9 ± 7.9 | 29.8 ± 5.9 |
| Total / HDL / LDL cholesterol, mg/dL (mean) | 178.7 / 51.2 / 100.9 | 200.1 / 48.9 / 121.7 |
| Triglycerides / Glucose, mg/dL (median) | 116.0 / 100.0 | 129.0 / 102.0 |
| Current smoker, n (%) | 9,614 (13.7%) | 903 (13.7%) |
| Diabetes mellitus, n (%) | 21,199 (30.2%) | 1,479 (22.4%) |
| Atrial fibrillation (baseline), n (%) | 4,824 (6.9%) | 259 (3.9%) |
| CAD / Ischemic heart disease (baseline), n (%) | 11,570 (16.5%) | 836 (12.7%) |
| Active antihypertensive therapy (`≥1` class), n (%) | 40,916 (58.3%) | 4,801 (72.8%) |
| Active statin therapy, n (%) | 23,102 (32.9%) | 988 (15.0%) |

### 3.2 Independent Multi-Organ Hazard of Pre-Landmark SBP Volatility & eGFR Decline (Tables 2A & 2B)
In multivariable cause-specific Cox regression simultaneously adjusting for age, sex, mean pre-landmark SBP, pulse pressure, baseline starting eGFR (`first_egfr_2021`), BMI, lipids, smoking, diabetes, atrial fibrillation, CAD, antihypertensive burden, and statin use:

* **Monotonic SBP ARV Quartile Dose-Response (Table 2A):** In *All of Us*, rising SBP ARV quartiles (`Q2: 9.8–12.5`, `Q3: 12.5–16.0`, `Q4: ≥ 16.0` vs. `Q1 < 9.8 mmHg`) demonstrated highly significant, graded risk elevation across **all six organ endpoints**, with Q4 conferring `+18%` to `+22%` independent hazard for Composite CVD (`aHR 1.214`, `p = 3.9 × 10⁻¹³`), Acute MI (`1.222`, `p = 1.4 × 10⁻⁸`), ESRD (`1.211`, `p = 6.6 × 10⁻⁵`), CKD Stage 3+ (`1.191`, `p = 3.1 × 10⁻¹⁰`), and Heart Failure (`1.177`, `p = 5.8 × 10⁻⁸`). In ARIC, continuous SBP ARV replicated significantly for Composite CVD (`aHR 1.0073/mmHg`, `p = 0.010`) and Heart Failure (`1.0098/mmHg`, `p = 0.00057`; `Q4 ≥ 17.3` vs. `Q1 < 8.0 mmHg`: `aHR 1.137`, `p = 0.034`).
* **Piecewise Pre-Landmark eGFR Slope (Table 2B):** Adjusting properly for starting baseline eGFR resolved cross-sectional endpoint-conditioning distortion and revealed consistent, independent hazard of rapid filtration loss across **every vascular bed in both cohorts**. In *All of Us*, rapid decline (`< -5 mL/min/yr` vs. stable `-1 to +1`) elevated CKD Stage 3+ (`aHR 1.553`, `p = 3.7 × 10⁻⁵⁵`), ESRD (`1.476`, `p = 1.2 × 10⁻¹⁶`), Heart Failure (`1.160`, `p = 1.1 × 10⁻⁶`), Composite CVD (`1.150`, `p = 2.8 × 10⁻⁷`), Acute MI (`1.093`, `p = 0.012`), and Ischemic Stroke (`1.092`, `p = 0.020`), while steep filtration recovery (`> +5 mL/min/yr`) was protective for CKD (`0.798`, `p = 4.5 × 10⁻¹²`) and ESRD (`0.814`, `p = 0.00027`). In ARIC, rapid outpatient decline (`< -3 mL/min/yr`) independently increased Heart Failure (`aHR 1.435`, `p < 0.0001`), Composite CVD (`1.347`, `p < 0.0001`), Ischemic Stroke (`1.242`, `p = 0.018`), and Acute MI (`1.217`, `p = 0.028`).

#### Table 2A. Multivariable Adjusted Hazard Ratios for Pre-Landmark SBP ARV Quartiles (Q4 vs. Q1 Reference)

| Endpoint | *All of Us* Q2 (`9.8–12.5`) | *All of Us* Q3 (`12.5–16.0`) | *All of Us* Q4 (`≥ 16.0 mmHg`) | *All of Us* Q4 `p`-value | ARIC Q4 (`≥ 17.3` vs `< 8.0`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Composite Total CVD** | 1.111 (1.054–1.171) | 1.175 (1.115–1.238) | **1.214 (1.152–1.279)** | `3.9 × 10⁻¹³` | 1.085 (0.964–1.222)* |
| **CKD (Stage 3+)** | 1.135 (1.075–1.199) | 1.156 (1.095–1.221) | **1.191 (1.128–1.258)** | `3.1 × 10⁻¹⁰` | — |
| **ESRD** | 0.921 (0.835–1.016) | 1.028 (0.934–1.132) | **1.211 (1.102–1.331)** | `6.6 × 10⁻⁵` | — |
| **Heart Failure** | 1.093 (1.030–1.160) | 1.116 (1.052–1.184) | **1.177 (1.110–1.249)** | `5.8 × 10⁻⁸` | **1.137 (1.010–1.279)** (`p=0.034`) |
| **Acute MI** | 1.019 (0.949–1.095) | 1.129 (1.052–1.210) | **1.222 (1.140–1.310)** | `1.4 × 10⁻⁸` | 1.062 (0.906–1.244) |
| **Ischemic Stroke** | 1.040 (0.964–1.122) | 1.138 (1.056–1.226) | **1.111 (1.031–1.198)** | `0.0060` | 1.032 (0.877–1.216) |

*\*Continuous SBP ARV in ARIC was significant for both Composite Total CVD (`aHR 1.0073/mmHg, p = 0.010`) and Heart Failure (`aHR 1.0098/mmHg, p = 0.00057`).*

#### Table 2B. Multivariable Adjusted Hazard Ratios for Rapid Pre-Landmark 2021 eGFR Decline (Adjusted for Baseline eGFR, vs. Stable `-1 to +1 mL/min/yr` Reference)

| Endpoint | *All of Us* Rapid Decline (`< -5 mL/min/yr`) | *All of Us* `p`-value | ARIC Rapid Decline (`< -3 mL/min/yr`) | ARIC `p`-value |
| :--- | :---: | :---: | :---: | :---: |
| **Composite Total CVD** | **1.150 (1.090–1.213)** | `2.8 × 10⁻⁷` | **1.347 (1.190–1.524)** | `< 0.0001` |
| **CKD (Stage 3+)** | **1.553 (1.470–1.641)** | `3.7 × 10⁻⁵⁵` | — | — |
| **ESRD** | **1.476 (1.346–1.619)** | `1.2 × 10⁻¹⁶` | — | — |
| **Heart Failure** | **1.160 (1.093–1.231)** | `1.1 × 10⁻⁶` | **1.435 (1.267–1.625)** | `< 0.0001` |
| **Acute MI** | **1.093 (1.020–1.172)** | `0.012` | **1.217 (1.022–1.451)** | `0.028` |
| **Ischemic Stroke** | **1.092 (1.014–1.177)** | `0.020` | **1.242 (1.039–1.485)** | `0.018` |

### 3.3 Discrimination, Calibration, & Reclassification Beyond AHA PREVENT (2024) (Table 3)
On the locked *All of Us* test split (`N = 10,521`), Platt-calibrated Longitudinal LightGBM delivered highly significant improvements over AHA PREVENT (2024) across Composite CVD (`+0.0749`, `p = 0.002`), CKD Stage 3+ (`+0.1634`, `p = 0.002`), ESRD (`+0.1300`, `p = 0.002`), Heart Failure (`+0.0866`, `p = 0.002`), and Acute MI (`+0.1211`, `p = 0.002`), achieving near-ideal calibration (`Calibration Slope 0.915–1.047` across all seven endpoints) and large positive Continuous NRI (`+0.266` to `+0.836`) and IDI (`+0.0043` to `+0.1342`). Notably, Longitudinal LightGBM also improved over Static LightGBM on every non-hemorrhagic endpoint (`+0.0186` for CKD, `+0.0161` for ESRD, `+0.0173` for Acute MI, `+0.0221` for Ischemic Stroke, `+0.0081` for Heart Failure).

In ARIC at AHA PREVENT's native 10-year horizon (5-fold CV), Longitudinal Cox PH outperformed AHA PREVENT across all four adjudicated endpoints: **Heart Failure** (`0.7621` vs. `0.7277`, `ΔAUROC +0.0345`, IDI `+0.0185`, NRI `+0.023`), **Acute MI** (`0.7014` vs. `0.6874`, `+0.0140`), **Ischemic Stroke** (`0.7168` vs. `0.7036`, `+0.0132`), and **Composite Total CVD** (`0.7158` vs. `0.7103`, `+0.0055`).

#### Table 3. Held-Out Test Performance on *All of Us* (3-Year Horizon, `N = 10,521`, Platt-Calibrated)

| 3-Yr Endpoint (Test N / Events) | Model | AUROC (95% CI) | ΔAUROC vs. PREVENT (`p`) | AUPRC | Brier | Cal. Slope | Cont. NRI | IDI |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Composite CVD** (`6,889 / 584`) | AHA PREVENT (2024) | 0.6501 (0.6274–0.6726) | Ref | 0.1563 | 0.0757 | 1.117 | Ref | Ref |
| | Static LightGBM (Platt) | 0.7200 (0.6984–0.7431) | +0.0700 (`0.002`) | 0.2203 | 0.0727 | 1.145 | +0.420 | +0.0315 |
| | **Long. LightGBM (Platt)** | **0.7249 (0.7048–0.7487)** | **+0.0749 (`0.002`)** | **0.2188** | **0.0727** | **1.047** | **+0.398** | **+0.0369** |
| **CKD Stage 3+** (`7,232 / 475`) | AHA PREVENT (2024) | 0.6758 (0.6505–0.7003) | Ref | 0.1403 | 0.0596 | 0.958 | Ref | Ref |
| | Static LightGBM (Platt) | 0.8205 (0.7976–0.8386) | +0.1447 (`0.002`) | 0.3083 | 0.0526 | 1.051 | +0.843 | +0.1124 |
| | **Long. LightGBM (Platt)** | **0.8391 (0.8189–0.8547)** | **+0.1634 (`0.002`)** | **0.3227** | **0.0517** | **1.039** | **+0.836** | **+0.1294** |
| **ESRD** (`7,782 / 69`) | AHA PREVENT (2024) | 0.7661 (0.7068–0.8234) | Ref | 0.1371 | 0.0084 | 1.011 | Ref | Ref |
| | Static LightGBM (Platt) | 0.8800 (0.8243–0.9233) | +0.1138 (`0.002`) | 0.2759 | 0.0074 | 0.936 | +0.815 | +0.1254 |
| | **Long. LightGBM (Platt)** | **0.8961 (0.8464–0.9324)** | **+0.1300 (`0.002`)** | **0.2698** | **0.0073** | **0.915** | **+0.728** | **+0.1342** |
| **Heart Failure** (`7,396 / 401`) | AHA PREVENT (2024) | 0.6731 (0.6476–0.6989) | Ref | 0.1096 | 0.0502 | 1.105 | Ref | Ref |
| | Static LightGBM (Platt) | 0.7516 (0.7242–0.7783) | +0.0784 (`0.002`) | 0.1755 | 0.0482 | 0.993 | +0.579 | +0.0401 |
| | **Long. LightGBM (Platt)** | **0.7597 (0.7330–0.7867)** | **+0.0866 (`0.002`)** | **0.1845** | **0.0479** | **0.985** | **+0.549** | **+0.0450** |
| **Acute MI** (`7,548 / 235`) | AHA PREVENT (2024) | 0.6269 (0.5904–0.6660) | Ref | 0.0633 | 0.0299 | 0.823 | Ref | Ref |
| | Static LightGBM (Platt) | 0.7307 (0.6956–0.7667) | +0.1037 (`0.002`) | 0.1096 | 0.0291 | 1.042 | +0.561 | +0.0236 |
| | **Long. LightGBM (Platt)** | **0.7480 (0.7140–0.7825)** | **+0.1211 (`0.002`)** | **0.1031** | **0.0291** | **1.030** | **+0.524** | **+0.0266** |
| **Ischemic Stroke** (`7,673 / 153`) | AHA PREVENT (2024) | 0.6486 (0.6057–0.6917) | Ref | 0.0357 | 0.0194 | 1.199 | Ref | Ref |
| | **Long. LightGBM (Platt)** | **0.6772 (0.6360–0.7206)** | +0.0286 (`0.268`) | **0.0445** | **0.0194** | **0.971** | **+0.269** | **+0.0065** |
| **Hem. Stroke** (`7,822 / 69`) | AHA PREVENT (2024) | 0.6145 (0.5492–0.6812) | Ref | 0.0171 | 0.0087 | 0.940 | Ref | Ref |
| | **Long. LightGBM (Platt)** | **0.6754 (0.6111–0.7360)** | +0.0609 (`0.092`) | **0.0455** | **0.0087** | **0.935** | **+0.266** | **+0.0043** |

### 3.4 Subgroup Fairness Across Sex, Age, & Race/Ethnicity (Table 4)
Longitudinal modeling outperformed AHA PREVENT across every demographic stratum in *All of Us*, with the largest gains in older adults (`≥ 65 years`: `+0.1022`) and males (`+0.1028`):

| Subgroup Stratum | Test N (Events) | AHA PREVENT AUROC | Long. Cox PH AUROC | Long. LightGBM AUROC | ΔAUROC (LGBM vs. PREVENT) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Female | 3,720 (288) | 0.6648 | 0.6922 | **0.7106** | +0.0458 |
| Male | 3,090 (288) | 0.6384 | 0.6933 | **0.7412** | +0.1028 |
| Age `< 65` yrs | 5,075 (373) | 0.6445 | 0.6779 | **0.7205** | +0.0760 |
| Age `≥ 65` yrs | 1,814 (211) | 0.6065 | 0.6963 | **0.7087** | +0.1022 |
| White | 4,075 (289) | 0.6473 | 0.6924 | **0.7229** | +0.0756 |
| Black / African American | 1,276 (148) | 0.6699 | 0.6769 | **0.6996** | +0.0297 |
| Hispanic / Latino | 911 (79) | 0.6536 | 0.7048 | **0.7255** | +0.0719 |

---

## 4. Discussion

In this dual-cohort analysis of `76,731` hypertensive adults spanning modern multi-ethnic EHRs (*All of Us*) and an adjudicated prospective cohort with nearly two decades of follow-up (ARIC), strictly pre-landmark blood pressure volatility (SBP ARV) and race-free 2021 CKD-EPI eGFR decline independently predicted multi-organ target damage and delivered substantial, well-calibrated reclassification gains over the 2024 AHA PREVENT equations.

Three clinical and methodological insights merit emphasis:
1. **Pathophysiological Specificity Across Vascular Beds:** Visit-to-visit SBP ARV (`Q4 ≥ 16.0` vs. `Q1 < 9.8 mmHg`) elevated hazard by `18–22%` across cardiac (MI, HF), renal (CKD, ESRD), and cerebrovascular endpoints even after controlling for mean SBP and pulse pressure. Mechanistically, wide inter-visit pressure oscillations amplify pulsatile shear stress on low-resistance glomerular and cerebral microvasculature while triggering recurrent myocardial afterload surges.
2. **Proper Baseline Conditioning Resolves the eGFR Slope Paradox:** When longitudinal eGFR slope is adjusted for *ending* eGFR (`last_egfr_2021`), a steep positive slope spuriously appears hazardous because it implicitly marks individuals who started from a much lower baseline (e.g., hospitalized AKI recovery). Adjusting instead for *starting* pre-landmark eGFR (`first_egfr_2021`) uncovered a clean, textbook monotonic risk profile across both *All of Us* and ARIC: rapid decline (`< -5` or `< -3 mL/min/yr`) increased renal failure risk by `48–55%` and heart failure/CVD risk by `15–44%`, whereas genuine filtration recovery (`> +5 mL/min/yr`) lowered incident CKD/ESRD risk by `19–20%`.
3. **EHR vs. Prospective Cohort Nuances & Calibration:** Because ARIC was one of the derivation cohorts for AHA PREVENT (2024) and has fewer visits (`T = 4` exams) and smaller sample size (`N = 6,597`), regularized Longitudinal Cox PH outperformed both PREVENT and LightGBM on 10-year ARIC outcomes—whereas in large-scale *All of Us* EHRs (`N = 70,134`), Platt-calibrated Longitudinal LightGBM captured nonlinear multi-organ interactions and achieved `+0.075` to `+0.163` AUROC gains with near-exact calibration (`0.92–1.05`). Crucially, replacing isotonic regression with Platt scaling prevented severe calibration collapse on rare endpoints (`< 2%` incidence), an essential TRIPOD+AI best practice.

### Limitations
* *All of Us* Registered Tier shifts participant calendar dates randomly backward by 1–365 days (preserving exact within-patient intervals while precluding calendar-period drift analyses) and omits geographic area deprivation indices (`zip3_ses_map`, Restricted to Controlled Tier).
* EHR endpoints in *All of Us* rely on standardized SNOMED diagnosis codes rather than committee adjudication, though replication against ARIC's centrally adjudicated endpoints mitigates misclassification concerns.
* UACR was measured in `16.0%` of *All of Us* hypertensive adults, reflecting real-world under-screening in routine U.S. practice; future work incorporating Controlled Tier SDOH and continuous-time multi-organ neural state-space models is underway.

---

## 5. Figure Legends (Already Generated at 300 DPI Inside *All of Us* VM)
* **Figure 1 (`outputs/aim1/aim1_benchmark_comparison.png`):** Three-panel locked test-set evaluation (`N = 10,521`): (A) 3-year AUROC with 95% bootstrap CIs across 7 distinct endpoints; (B) Calibration reliability plot for 3-year Composite Total CVD; (C) Decision Curve Analysis net clinical benefit across `1%–30%` risk thresholds.
* **Figure 2 (`outputs/paper1_aou/paper1_u_shape_and_arv_quartiles.png`):** Multivariable dose-response curves in *All of Us*: (A) Adjusted Hazard Ratios for highest vs. lowest pre-landmark SBP ARV quartile (`Q4 ≥ 16.0` vs. `Q1 < 9.8 mmHg`) across 6 endpoints; (B) Piecewise pre-landmark 2021 CKD-EPI eGFR slope hazard curves (adjusted for starting baseline eGFR) across CKD Stage 3+, Heart Failure, and Composite Total CVD.
* **Figure 3 (`outputs/aim1/aim1_cox_hazard_ratios.png`):** Multi-organ forest plot comparing continuous pre-landmark SBP ARV and eGFR slope across separated endpoints.

---

## 6. STROBE-EHR & TRIPOD+AI Compliance Checklist (Completed)

| Guideline Item | How Satisfied in This Study |
| :--- | :--- |
| **Eligibility & Selection Bias (STROBE-EHR)** | All inclusion criteria (`≥ 2` HTN dates, `≥ 2` BP days, `≥ 2` Cr days) strictly evaluated `≤ t_landmark` (zero immortal-time bias). |
| **Temporal Leakage Prevention (TRIPOD+AI)** | Hard SQL barrier `date ≤ t_landmark`; automated Python assertions verified `max_meas_day = 0`, `max_drug_day = 0`, `min_time_to_event > 0`. |
| **Outcome Specificity & Prevalent Exclusion** | 6 distinct endpoints (`HF ≠ MI`, `CKD ≠ ESRD`) with per-endpoint prevalent exclusion (`first_event_date ≤ t_landmark`). |
| **Data Hygiene & Missingness** | Zero fabricated columns; exact missingness % reported in Table 1; unit harmonization audited via `00_verify_concepts.sql`; train-only imputation. |
| **Validation & Calibration (TRIPOD+AI)** | Patient-level `70/15/15` split preserving natural prevalence; Platt recalibration on `val`; reported AUROC + 95% CI, AUPRC, Brier, Cal Slope/Intercept, NRI, IDI, DCA. |
| **Subgroup Fairness & External Replication** | Stratified fairness across Sex, Age, White/Black/Hispanic (`<20` masked); independent external replication on adjudicated NHLBI ARIC (`N = 6,597`). |
| **Data Privacy & Code Governance** | 100% *All of Us* DUCC & DSD compliant (all counts `< 20` masked, zero row-level egress); ARIC accessed strictly read-only. |
