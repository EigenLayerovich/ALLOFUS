# PhD Project Handoff Context (For Continuing on MacBook / New Antigravity Session)

**PhD Candidate:** Baizak Kudaibergenov, MD (ID: `100069385`)  
**Supervisor:** Prof. Ahsan Habib Khandoker, PhD — Acting Group Lead, Healthcare Engineering Innovation Group (HEIG)  
**Department & Institution:** Department of Biomedical Engineering & Biotechnology, Khalifa University of Science and Technology, Abu Dhabi, UAE  
**Dissertation Theme:** *AI-Driven Continuous-Time Multi-Organ Physiological Digital Twin for Longitudinal Prediction and Causal Evaluation of Hypertension-Mediated Target Organ Damage Across Global Cohorts*

---

## 1. Non-Negotiable Data Governance & Privacy Rules
1. **NIH *All of Us* Registered Tier (`R2025Q4R6`) — DUCC / DURA / DSD Compliance:**
   - Never use browser automation against the *All of Us* Researcher Workbench.
   - All *All of Us* data extraction & training scripts run strictly **inside** the user's *All of Us* JupyterLab Workbench.
   - **Zero participant-level records or `person_id`s** may ever leave the Workbench or be committed to GitHub.
   - Any cell count `1–19` must be suppressed as `<20`.
2. **NHLBI ARIC Main Study (`v2024b`) — BioLINCC RMDA Compliance:**
   - Authorized local ARIC directory (`ARIC_MAIN_DIR`) must be accessed **strictly read-only**—never write, modify, or delete any source files.
   - Never print individual ARIC `ID_C`s or raw participant rows, and never commit `data_aric_local/` or `*.parquet` to GitHub.

---

## 2. Verified Dual-Cohort Scale & Leak-Free Pipeline Status
- **NIH *All of Us* (`R2025Q4R6`):** `N = 70,134` confirmed hypertensive adults (2-year post-HTN diagnosis landmark; median post-landmark follow-up `5.8 [2.9, 9.9]` yrs), `17.76M` unit-harmonized pre-landmark labs, `1.74M` real ATC drug rows, **`N = 2,301`** pre-landmark Fitbit wearable sub-cohort. Strict patient-level split: `49,093` train / `10,520` val / `10,521` locked test.
- **NHLBI ARIC (`v2024b`):** `N = 6,597` hypertensive adults at Visit 4 landmark (after Visits 1–4 triennial exams; median post-V4 adjudicated follow-up `18.8 [11.8, 20.9]` yrs).
- **6 / 6 Automated Leakage & Hygiene Assertions PASSED:** `max_meas_day = 0`, `max_drug_day = 0`, `min_time_to_event > 0`, zero constant columns, distinct separated endpoints, zero split overlap.
- **Key Real-World EHR Fixes Preserved in SQL/Python:**
  - Hemoglobin (`LOINC 718-7`): `~6.7M` rows stored in g/L (`40–220`) mislabeled `'g/dL'` -> divided `>=40` by `10` (`88.9%` coverage).
  - ESRD corrected to `SNOMED 193782` (prior `443614` was CKD Stage 1).
  - PPI smoking extracted via `observation_source_concept_id IN (1585857, 1585860)` with skip-logic (`96.6%` coverage).
  - Race-free **2021 CKD-EPI eGFR** (Inker et al., *NEJM* 2021) applied uniformly across both cohorts.
  - Validation-fit **Platt (logit) scaling** replaced isotonic regression to prevent rare-event (`<2%`) calibration collapse.
  - Piecewise pre-landmark eGFR slope conditioned on **starting baseline (`first_egfr_2021`)** rather than ending eGFR to resolve endpoint-conditioning bias.

---

## 3. Verified Headline Results Across All 3 Q1 Papers

### Paper 1 (*Hypertension* / *Circulation: CQO*) — READY TO SUBMIT
- **Pre-Landmark SBP ARV Quartiles (`Q4 >= 16.0` vs. `Q1 < 9.8 mmHg`, *All of Us*):** Composite CVD `aHR 1.214 (p=3.9e-13)`, Acute MI `1.222`, ESRD `1.211`, CKD Stage 3+ `1.191`, HF `1.177`, Ischemic Stroke `1.111`. Replicated in ARIC for HF (`Q4 >= 17.3 vs <8.0`: `aHR 1.137, p=0.034`; continuous ARV CVD `p=0.010`, HF `p=0.00057`).
- **Rapid Pre-Landmark eGFR Decline (Adjusted for First eGFR):** *All of Us* (`<-5 mL/min/yr`): CKD `1.553 (p=3.7e-55)`, ESRD `1.476`, HF `1.160`, CVD `1.150`, MI `1.093`, Ischemic Stroke `1.092`. ARIC (`<-3 mL/min/yr`): HF `1.435`, CVD `1.347`, Ischemic Stroke `1.242`, MI `1.217` (all `p <= 0.028`).
- **Locked Test Benchmark (*All of Us* `N=10,521`, Platt-Calibrated Longitudinal LightGBM vs. AHA PREVENT 2024):**
  - Composite CVD: `0.7249 vs 0.6501 (+0.0749, p=0.002, CalSlope 1.047, NRI +0.398, IDI +0.0369)`
  - CKD Stage 3+: `0.8391 vs 0.6758 (+0.1634, p=0.002, CalSlope 1.039, NRI +0.836)`
  - ESRD: `0.8961 vs 0.7661 (+0.1300, p=0.002, CalSlope 0.915, NRI +0.728)`
  - Heart Failure: `0.7597 vs 0.6731 (+0.0866, p=0.002, CalSlope 0.985, NRI +0.549)`
  - Acute MI: `0.7480 vs 0.6269 (+0.1211, p=0.002, CalSlope 1.030, NRI +0.524)`
  - Ischemic Stroke: `0.6772 vs 0.6486 (CalSlope 0.971)` | Hem. Stroke: `0.6754 vs 0.6145 (CalSlope 0.935)`
- **Subgroup Fairness:** Positive gains across ALL 7 strata; largest gain in Age `>=65 yrs` (`0.6065 -> 0.7087, +0.1022`) and Males (`+0.1028`).
- **ARIC 10-Yr Adjudicated Replication (5-fold CV):** Longitudinal Cox PH beat AHA PREVENT on all 4 endpoints: HF `0.7621 vs 0.7277 (+0.0345, IDI +0.0185)`, MI `0.7014 vs 0.6874`, Ischemic Stroke `0.7168 vs 0.7036`, Composite CVD `0.7158 vs 0.7103`.

### Paper 2 (*npj Digital Medicine* / *Nature Biomedical Engineering*) — READY TO SUBMIT
- **Coupled Multi-Organ RK4 Neural ODE (`75,363` params — 19.5% smaller than Flat GRU-D `93,603` params):**
  - Locked Test (`N=10,521`): Beat Flat GRU-D significantly on **Ischemic Stroke (`0.7178 vs 0.6930, p=0.012, AUPRC +24%`)** and **CKD Stage 3+ (`0.8363 vs 0.8279, p=0.032, CalSlope 1.003`)**, achieved **`0.9312` ESRD AUROC (`AUPRC 0.3058 vs 0.2354 GRU-D, +30%`)**, and **`0.7097` Hem. Stroke**.
- **Population CKD Inter-Organ Coupling Shifts (`Test N=10,521`, all `p < 1e-300`):** `Renal->Metabolic d=-1.24`, `Renal->Vascular +0.203 (d=+1.12)`, `Vascular->Metabolic d=+1.00`, `Autonomic->Vascular -0.205 (d=-0.97)`, `Vascular->Renal +0.217 (d=+0.79)`, `Renal->Autonomic +0.108 (d=+0.66, 3x surge)`.
- **Fitbit Autonomic Disentanglement & TreeSHAP (`N=2,301`, 5-fold CV):**
  - CKD Stage 3+: EHR Only `0.7318` -> Autonomic/Sleep Only (no steps) **`0.7966 (+0.0648, p=0.012)`** -> Full Fitbit **`0.8099 (+0.0781, p=0.002)`**; `#1 TreeSHAP = fb_hr_per_kstep_1yr (0.210)`, `#3 sleep efficiency (0.157)`, `#4 deep+REM % (0.139)`.
  - Heart Failure: EHR Only `0.6257` -> Full Fitbit `0.6798 (+0.0541, p=0.060)`; `#1 TreeSHAP = daily step mean (0.234)`.
- **Zero-Shot Transfer (`1990s ARIC -> Modern All of Us`, zero fine-tuning):** Beat PREVENT on identical locked test for HF (`0.6872 vs 0.6731`), Acute MI (`0.6389 vs 0.6269`), Hem. Stroke (`0.6272 vs 0.6145`); Full AoU `N=70k`: HF `0.6897`, MI `0.6692`, CVD `0.6532`.

### Paper 3 (*The Lancet Digital Health* / *JASN*) — READY TO SUBMIT
- **TTE-1 Overlap-Weighted Intensive (`<125`) vs. Standard (`130–145 mmHg`) on Active Rx (`Max |SMD| <= 0.0005`):**
  - *All of Us* (`N=20,771`): CVD `0.918 (p=0.036, 5-yr ARR -1.22%, NNT 82)`, HF `0.877 (p=0.0059, NNT 80)`, ESRD `0.794 (p=0.055)`. Strengthened after 365d lag washout (`CVD 0.906 p=0.025`, `HF 0.856 p=0.0025`). Non-CVD death null (`1.207, p=0.119`).
  - ARIC (`N=3,256`): CVD `0.843 (p=0.0155)`, Ischemic Stroke `0.643 (p=0.0006, E-value 2.48, 10-yr NNT 65)`, Death `0.885 (p=0.0116)`. Strengthened after 2-yr lag washout (`CVD 0.806 p=0.0035`, `Stroke 0.627 p=0.0005`).
- **Trial Reconciliation:** ARIC SPRINT-eligible non-DM replicated SPRINT (`CVD 0.824, HF 0.825, Stroke 0.594, Death 0.874`); 1990s ARIC DM matched ACCORD-BP (`0.884, p=0.326`); contemporary AoU DM matched **BPROAD (*NEJM* 2025)** (`CVD 0.825 p=0.0042`, `HF 0.819 p=0.0092`).
- **Dual-Cohort Arterial Stiffness (`PP >= 60`) Interaction:**
  - *All of Us* CKD + Low PP (`Q3`): CVD `0.737 (NNT 16)`, HF `0.706 (NNT 32)`, Death `0.599 (NNT 49)` vs. CKD + High PP (`Q4`): HF `1.371` — **formal Q4 vs. Q3 interaction `HR 1.916, p = 0.0153` (HF), `HR 2.160, p = 0.0500` (Death)**.
  - ARIC Mortality `Intensive BP × PP`: **`HR 1.294 (p = 0.0176)`** for `PP >= 60`; **`HR 1.116 per +10 mmHg (p = 0.0074)`**.
- **Active-Comparator TTE-2B (RAASi vs. CCB, `N=19,101`, `Max |SMD|=0.0003`):** Replicated ALLHAT — RAASi reduced CVD (`0.867, p=0.0034`) & HF (`0.876, p=0.0219`), directional ESRD reduction (`0.839`), expected acute hemodynamic CKD bump (`1.130`, DR-OW `1.013` null).

---

## 4. Key Deliverables Map
- **Paper 1 (DOCX/LaTeX/BibTeX):** `manuscripts/Paper1_Hypertension_Manuscript.{docx,tex}`, `manuscripts/references.bib`
- **Paper 1 KU Presentation (14 slides, official KU template):** `manuscripts/Paper1_KU_Presentation_Baizak.pptx`
- **Paper 1 Plain-English Q&A Study Guide:** `docs/PAPER1_PLAIN_ENGLISH_QA_GUIDE.md`
- **Paper 2 (DOCX/LaTeX/BibTeX/Figs):** `manuscripts/Paper2_Digital_Twin_ODE_Manuscript.{docx,tex}`, `manuscripts/paper2_references.bib`, `manuscripts/paper2_figures/`
- **Paper 3 (DOCX/LaTeX/BibTeX/Figs):** `manuscripts/Paper3_Causal_TTE_Manuscript.{docx,tex}`, `manuscripts/paper3_references.bib`, `manuscripts/paper3_figures/`
- **Full 3-Aim Supervisor Deck (12 slides):** `manuscripts/Prof_Khandoker_PhD_Progress_Presentation.pptx`
- **Short Plain-Academic Progress Report (Times New Roman 12pt, Aim 1 paced):** `manuscripts/PhD_Progress_Report_Baizak_Kudaibergenov_Dec2026.docx`
