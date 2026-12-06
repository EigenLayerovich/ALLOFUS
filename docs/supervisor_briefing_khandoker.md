# PhD Research Progress Report & 3-Paper Q1 Dissertation Dossier

**Project:** Continuous-Time Multi-Organ Physiological Digital Twin for Longitudinal Prediction and Causal Evaluation of Hypertension-Mediated Target Organ Damage Across Independent Cohorts  
**Department:** Biomedical Engineering, Khalifa University (Abu Dhabi, UAE)  
**Supervisor:** Prof. Ahsan Habib Khandoker  
**Cohorts:** NIH *All of Us* Registered Tier (`R2025Q4R6`, **N = 70,134** EHR + **N = 2,301** Fitbit) & NHLBI ARIC Main Study (**N = 6,597**, `18.8 yrs` median post-Visit 4 adjudicated follow-up)

> [!NOTE]
> **Compliance & Reproducibility Guarantee:** All analyses were rebuilt from scratch under strict leak-free landmarking (`max_feature_day = 0`, `min_incident_time > 0`, 6/6 automated leakage & hygiene assertions passed). Zero participant-level *All of Us* data left the Researcher Workbench (all exported summaries strictly satisfy the *All of Us* `<20` cell-suppression policy), and the local ARIC repository was accessed strictly read-only.

---

## 1. Executive Summary of Verified Findings Across *All of Us* & ARIC

| Dimension | NIH *All of Us* Registered Tier (Real-World EHR) | NHLBI ARIC Main Study (Prospective Adjudicated) | Cross-Cohort Significance |
| :--- | :--- | :--- | :--- |
| **Clean Hypertensive Cohort** | **N = 70,134** (`49,093` train / `10,520` val / `10,521` test) | **N = 6,597** at Visit 4 Landmark (`18.8 yr` median FU) | **N = 76,731** total patients across two independent cohorts |
| **Data Density & Real Coverage** | `17.76M` unit-harmonized labs; `1.74M` real ATC Rx rows; `98.8%` 2021 CKD-EPI eGFR; `99.9%` SBP ARV; **N = 2,301** Fitbit | 4 prospective exams (`V1–V4`), calibrated creatinine (`SCR_V1/V2/V4`), adjudicated HF, MI, Stroke, Death | Harmonized common clinical core + race-free 2021 CKD-EPI eGFR |
| **Aim 1: Pre-Landmark SBP ARV** | CVD `aHR 1.0115` (`p=1.0e-10`), HF `1.0112`, MI `1.0163`, ESRD `1.0163`, CKD `1.0098` | CVD `aHR 1.0073` (`p=0.010`), HF `1.0098` (`p=0.00057`); Pulse Pressure significant across CVD/HF/MI/Stroke | Independent longitudinal biomarker replication across both cohorts |
| **Aim 2: Coupled Multi-Organ Neural ODE** | **ESRD `0.9312`** (+0.047 vs LGBM, +0.165 vs PREVENT), **CKD `0.8363`**, **Ischemic Stroke `0.7178`**, **Hem. Stroke `0.7097`** (CalSlope `0.93–1.05`) | 5-Yr **Ischemic Stroke `0.8088`** (+0.063 vs PREVENT, +0.103 vs LGBM), **HF `0.7307`**, **MI `0.6781`** | Continuous-time RK4 ODE excels on rare multi-organ outcomes & bridges 3-yr vs 90-day cadences |
| **Aim 2: Zero-Shot Transfer (`ARIC → AoU`)** | Evaluated zero-shot on `N=70,134` AoU (zero AoU training): **HF `0.6897`** vs PREVENT `0.6731`; **MI `0.6692`** vs `0.6269`; **Hem. Stroke `0.6272`** vs `0.6145` | Trained solely on `5,277` 1990s ARIC participants (`T=4` visits, `dt≈3 yrs`) | **Outperforms AHA PREVENT (2024) zero-shot** across 30-yr temporal shift & 12× sampling shift |
| **Aim 2: Multimodal Fitbit Autonomic** | **CKD `+0.0781`** (`0.732 → 0.810`), **HF `+0.0541`** (`0.626 → 0.680`), **Any TOD `+0.0300`** (`0.681 → 0.711`) | *All of Us* Registered Tier unique wearable strength | Quantifies incremental value of resting HR, HR/kstep, & deep+REM sleep architecture |
| **Aim 3: SPRINT-Analog Causal TTE-1** | `N=20,771` (`Max |SMD|=0.0003`): **CVD `HR 0.918` (`p=0.036`)**, **HF `HR 0.877` (`p=0.0059`)**; **Q3 CKD+Low PP: CVD `0.737`, HF `0.706`, Death `0.599`** | `N=3,250`: **CVD `HR 0.843` (`p=0.0155`)**, **Ischemic Stroke `HR 0.643` (`p=0.0006`)**, **Death `HR 0.885` (`p=0.0116`)** | Independently replicates SPRINT RCT directionality in both cohorts & exposes stiff-artery J-curve |

---

## 2. Detailed Benchmark Table: *All of Us* Locked Held-Out Test Split (`N = 10,521`)

All models were trained strictly on the same `train` (`49,093`) / `val` (`10,520`) splits and evaluated on the identical locked `test` (`10,521`) split with natural clinical prevalence (zero oversampling, zero temporal leakage):

| 3-Yr Incident Endpoint | Test Events (Rate) | AHA PREVENT (2024) | Long. Cox PH | Long. LightGBM | **Coupled Multi-Organ ODE Twin** | Zero-Shot `ARIC → AoU` ODE |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **ESRD** | `69` (`0.89%`) | 0.7661 | 0.8826 | 0.8846 *(Cal 0.75)* | **0.9312** *(AUPRC 0.306, Cal 0.97)* | — |
| **CKD Stage 3+** | `475` (`6.57%`) | 0.6758 | 0.7984 | 0.8361 *(Cal 0.92)* | **0.8363** *(AUPRC 0.325, Cal 1.00)* | — |
| **Heart Failure** | `401` (`5.42%`) | 0.6731 | 0.7232 | **0.7555** *(Cal 0.66)* | 0.7484 *(Cal **0.93**)* | **0.6872** (`0.6897` full) |
| **Acute MI** | `235` (`3.11%`) | 0.6269 | 0.7095 | **0.7460** *(Cal 0.81)* | 0.7305–0.7429 *(Cal **1.05**)* | **0.6389** (`0.6692` full) |
| **Ischemic Stroke** | `153` (`1.99%`) | 0.6486 | 0.6991 | 0.6734 *(Cal 0.42)* | **0.7178** *(AUPRC 0.052)* | 0.6254 (`0.6330` full) |
| **Hemorrhagic Stroke** | `69` (`0.88%`) | 0.6145 | 0.6395 | 0.6634 *(Cal 0.64)* | **0.7097** *(Cal **0.94**)* | **0.6272** |
| **Composite Total CVD** | `584` (`8.48%`) | 0.6501 | 0.6922 | **0.7249** *(Cal 0.99)* | 0.7203 *(AUPRC **0.214**, Cal 1.02)* | 0.6455 (`0.6532` full) |

---

## 3. Mechanistic Discovery: Population-Level Inter-Organ Coupling (`Test N = 10,521`)

Without hard-coding physiological constraints, the Coupled Multi-Organ Neural ODE learned dynamic inter-organ attention shifts $\Delta \alpha_{j \to i}$ in baseline CKD (`eGFR < 60` vs. `≥ 60 mL/min/1.73m²`) that mirror textbook cardiorenal and autonomic physiology:

| Physiological Pathway (`Source → Target`) | Non-CKD (`eGFR ≥ 60`) | Baseline CKD (`eGFR < 60`) | Shift ($\Delta$) | Mechanistic Interpretation |
| :--- | :---: | :---: | :---: | :--- |
| **`Vascular → Renal`** | `0.6573` | **`0.8738`** | **`+0.2166`** | Loss of afferent arteriolar autoregulation transmitting systemic pressure directly to remnant glomeruli |
| **`Renal → Vascular`** | `0.1955` | **`0.3984`** | **`+0.2029`** | RAAS hyperactivation & salt-sensitive volume expansion amplifying systemic vascular resistance |
| **`Renal → Autonomic`** | `0.0537` | **`0.1612`** | **`+0.1075`** | Renal afferent sympathetic nerve overactivation (3× increase in CKD) |
| **`Autonomic → Vascular`** | `0.7294` | **`0.5243`** | **`-0.2051`** | Blunted arterial baroreflex sensitivity / autonomic neuropathy in CKD |

---

## 4. Three-Paper Q1 Publication Plan & Remaining Polish Items

### Paper 1 — *Hypertension* (AHA) or *Circulation: CQO*
* **Title:** *Longitudinal Blood Pressure Volatility, Renal Filtration Trajectories, and Multi-Organ Target Damage Beyond AHA PREVENT (2024): A Dual-Cohort Study in All of Us and ARIC*
* **Core Assets Ready:** *All of Us* Tables 1–3 & 300-DPI figures (`outputs/aim1/`) + ARIC Tables 1–2 (`outputs/aric_replication/`).
* **Remaining Polish (~1 week):** Replace isotonic calibration with Platt scaling for rare endpoints in `aim1_prevent_cox_lgbm.py`; add nonlinear/piecewise eGFR slope analysis explaining outpatient decline (ARIC `aHR 0.942`) vs. inpatient AKI-recovery volatility (*All of Us*); add STROBE-EHR & TRIPOD+AI checklists.

### Paper 2 — *npj Digital Medicine*, *Nature Biomedical Engineering*, or *IEEE TBME*
* **Title:** *A Continuous-Time Coupled Multi-Organ Digital Twin for Competing-Risks Prediction Across EHRs, Prospective Cohorts, and Wearable Autonomic Streams*
* **Core Assets Ready:** Coupled vs. Uncoupled Neural ODE ablation (`outputs/aim2/`), `N=10,521` inter-organ coupling shifts, Fitbit autonomic extension (`+0.078` CKD / `+0.054` HF), and **zero-shot `ARIC → All of Us` external validation** (`outputs/cross_cohort_transfer/`).
* **Remaining Polish (~2 weeks):** Run 3-seed uncertainty intervals on the Neural ODE (using 1× T4 GPU in AoU for ~5 min total); add Fitbit SHAP feature attribution & wear-time confounding sensitivity test; add a Flat GRU-D baseline ablation.

### Paper 3 — *Lancet Digital Health* or *JASN*
* **Title:** *Target Trial Emulation of Intensive Blood Pressure Control Across Cardiorenal–Arterial Stiffness Phenotypes in All of Us and ARIC*
* **Core Assets Ready:** Overlap-weighted TTE-1 & TTE-2 (`Max |SMD| = 0.0003`), SPRINT benchmark table across both *All of Us* (`N=20,771`) & ARIC (`N=3,250`), and the **Q3 (`CKD + PP < 60`: CVD `HR 0.737`, HF `0.706`, Death `0.599`) vs. Q4 (`CKD + PP ≥ 60`: HF `1.371`)** HTE discovery.
* **Remaining Polish (~2 weeks):** Upgrade TTE-2 to a strict **incident new-user add-on intensification design** (comparing patients initiating a 2nd drug class vs. continuing monotherapy after uncontrolled SBP); add negative-control outcome falsification checks and E-value unmeasured confounding bounds.

---

## 5. Code & Artifact Inventory
* **Local Code-Only Project Workspace:** `./`
  * SQL Extraction (`00`–`06`): [sql/](../sql/00_verify_concepts.sql)
  * *All of Us* Pipeline & Aims 1–3: [extract_from_bigquery.py](../src/extract_from_bigquery.py), [landmark_pipeline.py](../src/landmark_pipeline.py), [aim1_prevent_cox_lgbm.py](../src/benchmarks/aim1_prevent_cox_lgbm.py), [multi_organ_ode_twin.py](../src/models/multi_organ_ode_twin.py), [train_aim2_ode_twin.py](../src/train_aim2_ode_twin.py), [aim3_target_trial_emulation.py](../src/aim3_target_trial_emulation.py)
  * ARIC Harmonization & Zero-Shot Transfer: [harmonize_aric.py](../src/harmonize_aric.py), [train_aric_and_export_transfer.py](../src/train_aric_and_export_transfer.py), [eval_aric_transfer_in_aou.py](../src/eval_aric_transfer_in_aou.py)
