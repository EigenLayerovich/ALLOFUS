# Paper 1 Plain-English Medical Study & Defense Q&A Guide

*(Doctor-to-doctor explanation of Paper 1 with zero unnecessary math jargon—designed for quick review before presenting to Prof. Ahsan Khandoker.)*

## 1. The 30-Second Bedside Pitch
Imagine two 60-year-old hypertensive patients in clinic today. Both have **BP 132/78 mmHg** and **eGFR 72 mL/min/1.73m²**.
- The **2024 AHA PREVENT** calculator gives both patients the **exact same risk score**, because it only uses **today's single snapshot**.
- Look back 2 years in their chart:
  - **Patient A:** Rock-steady BP (~130 every visit), eGFR 74 -> 72.
  - **Patient B:** Wild BP swings (158 -> 118 -> 162), eGFR dropped from 86 -> 72.

Every clinician knows **Patient B is at far greater risk**. Paper 1 proves this across **76,731 hypertensive adults** (NIH *All of Us* `N=70,134` EHRs + NHLBI ARIC `N=6,597` prospective adjudicated study): adding visit-to-visit systolic BP variability (**SBP ARV**) and pre-existing **2021 CKD-EPI eGFR slope** independently predicts heart, brain, and kidney damage and significantly outperforms AHA PREVENT (2024).

---

## 2. Leak-Free Landmarking (How We Prevented "Peeking Into the Future")
- **Landmark (`t = 0`):** 2 years after confirmed hypertension diagnosis in *All of Us*; Visit 4 (after 4 triennial exams) in ARIC.
- **Hard Temporal Wall:** 100% of predictors (BP variability, eGFR slope, labs, active ATC drugs, comorbidities) are measured strictly **on or before Day 0**. All outcomes occur strictly **after Day 0**, excluding prevalent disease per endpoint.
- **Locked Test Vault:** 15% of *All of Us* patients (`10,521`) are held completely untouched as a final exam.

---

## 3. Real-World Hospital EHR Bugs We Caught
1. **Hemoglobin (`LOINC 718-7`):** ~6.7M rows stored in g/L (`40–220`) mislabeled `'g/dL'` -> divided `>=40` by 10 (`88.9%` valid coverage).
2. **ESRD Concept Fix:** Fixed prior concept bug (`443614` was CKD Stage 1) to true ESRD (`SNOMED 193782`) and strictly separated all 7 endpoints.
3. **Smoking Survey Skip-Logic:** Handled *All of Us* PPI skip-logic properly (`96.6%` coverage).
4. **Race-Free Kidney Function:** Applied the **2021 CKD-EPI eGFR** equation uniformly across both cohorts.

---

## 4. Plain-English Stat & ML Cheat-Sheet
- **SBP ARV:** Average jump in systolic BP from one clinic day to the next (after averaging same-day readings). Top quartile (`>=16.0` vs `<9.8 mmHg`) raised risk **+18% to +22%** across CVD, MI, HF, CKD, ESRD, and Stroke—independent of mean SBP and pulse pressure.
- **Adjusted Hazard Ratio (`aHR`):** Holding age, sex, average BP, diabetes, smoking, and medications constant, `aHR 1.21` means a 21% higher event rate; `aHR 1.55` means a 55% higher event rate.
- **Starting vs. Ending eGFR Conditioning:** Adjusting eGFR slope for the *ending* eGFR hides rapid decline (comparing someone crashing from `100->70` against stable `70->70`). Adjusting for **starting baseline eGFR** cleanly exposes true risk: rapid decline drives CKD (`1.55`), ESRD (`1.48`), HF (`1.16` AoU / `1.44` ARIC), and CVD (`1.15` AoU / `1.35` ARIC).
- **LightGBM:** An ensemble of hundreds of small sequential clinical decision trees capturing nonlinear risk interactions. Testing **Static LightGBM** vs. **Longitudinal LightGBM** isolates the exact gain added by longitudinal trajectories.
- **AUROC:** Probability that the model ranks a patient who *will* have an event higher than one who *won't* (`0.50` = coin flip; `0.72–0.90` = strong).
- **Calibration Slope & Platt Scaling:** `Slope = 1.00` means predicted 10% risk matches ~10% observed events. Isotonic regression collapsed on rare `<2%` endpoints (`0.42–0.75`); validation-fit **Platt (logit) scaling** restored `0.915–1.047` across all 7 outcomes.
- **Continuous NRI & IDI:** Net fraction of patients reclassified in the right direction (`+0.398` CVD, `+0.549` HF, `+0.836` CKD, `+0.728` ESRD).

---

## 5. Five Numbers to Memorize
1. **Scale:** `70,134` *All of Us* (locked test `10,521`) + `6,597` ARIC (`76,731` total).
2. **SBP ARV Q4 (`>=16 mmHg`):** `+18%` to `+22%` hazard (`CVD 1.21`, `MI 1.22`, `ESRD 1.21`, `CKD 1.19`, `HF 1.18`; ARIC HF `1.14`).
3. **Rapid eGFR Decline:** CKD `1.55`, ESRD `1.48`, HF `1.16` (AoU) / `1.44` (ARIC).
4. **Locked Test AUROC vs. PREVENT:** CVD `0.725 vs 0.650`, HF `0.760 vs 0.673`, MI `0.748 vs 0.627`, CKD `0.839 vs 0.676`, ESRD `0.896 vs 0.766` (all `p=0.002`; CalSlopes `0.92–1.05`).
5. **ARIC 10-Yr Replication:** Beat PREVENT on all 4 adjudicated endpoints (even in PREVENT's own derivation cohort), led by Heart Failure (`0.762 vs 0.728`, `+0.035`).

---

## 6. Six Tough Professor Questions & Calm MD Answers
1. **"How do you know there's no data leakage?"** -> Hard 2-yr landmark barrier, 6 automated assertions (`max_meas_day=0`, `max_drug_day=0`, `min_time_to_event>0`), prevalent disease excluded per endpoint, locked 15% test split, and external replication on ARIC's prospectively adjudicated 10-year outcomes.
2. **"Why is PREVENT 0.65 in *All of Us* vs. 0.79 in *Circulation*?"** -> Our cohort is restricted to confirmed hypertensive patients (narrower baseline risk spread than general healthy adults) evaluated at a 3-year clinical horizon. On ARIC's 10-year horizon, PREVENT performs normally (`0.71–0.73`) and we still beat it on all 4 endpoints.
3. **"Why Platt scaling instead of isotonic regression?"** -> Rare outcomes (`<2%` ESRD/Stroke) caused isotonic regression to overfit tails (`CalSlope 0.42–0.75`); 2-parameter Platt logit scaling on validation restored `0.92–1.05`.
4. **"Isn't the LightGBM gain just from comorbidities, not BP variability?"** -> That's why we included **Static LightGBM** (which already has all baseline comorbidities & labs). **Longitudinal LightGBM** still improves further on top of Static LightGBM, and multivariable Cox models prove BP ARV and eGFR slope are independently predictive.
5. **"Why adjust eGFR slope for first eGFR instead of latest eGFR?"** -> Conditioning on ending eGFR creates endpoint-conditioning bias; conditioning on starting baseline eGFR properly tests whether faster decline from the same starting point drives organ damage.
6. **"What are Paper 1's main limitations?"** -> (1) *All of Us* Registered Tier date shifting & absence of ZIP3 SDI; (2) EHR coding vs. clinical adjudication (mitigated by ARIC); (3) 16.0% real-world UACR testing coverage.
