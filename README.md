# Continuous-Time Multi-Organ Physiological Digital Twin for Hypertension-Mediated Target Organ Damage

**Dual-Cohort Longitudinal Framework Across NIH *All of Us* ($N = 70,134$ EHR + $N = 2,301$ Fitbit) and NHLBI ARIC ($N = 6,597$)**

**Author:** Baizak Kudaibergenov, MD (PhD Candidate, Department of Biomedical Engineering)  
**Supervisor:** Prof. Ahsan Habib Khandoker, PhD — Healthcare Engineering Innovation Group (HEIG)  
**Institution:** Khalifa University of Science and Technology, Abu Dhabi, United Arab Emirates  

> **Data Governance & Compliance Notice:** This repository contains **code, SQL templates, zero-patient-data neural transfer weights, aggregate summary tables, 300-DPI figures, and manuscript deliverables only**. In strict compliance with the NIH *All of Us* Data Use and Registration Agreement (DURA) / Data and Statistics Dissemination (DSD) Policy and the NHLBI BioLINCC ARIC Research Materials Distribution Agreement (RMDA), **zero participant-level rows or identifiers (`person_id`, `ID_C`) are stored or distributed**, and all *All of Us* cell counts `<20` are suppressed.

---

## Executive Summary of PhD Dissertation Trilogy (All 3 Q1 Papers Ready)

| Paper | Target Journal | Core Contribution & Headline Verified Results | Deliverables |
| :--- | :--- | :--- | :--- |
| **Paper 1** | *Hypertension* / *Circ: CQO* | **Longitudinal BP Volatility & 2021 CKD-EPI eGFR Slopes Beyond AHA PREVENT (2024):** SBP ARV Q4 ($\ge 16.0$ vs. $<9.8$ mmHg) raises hazard across Composite CVD (`aHR 1.214, p=3.9e-13`), MI (`1.222`), ESRD (`1.211`), CKD (`1.191`), HF (`1.177`), and Stroke (`1.111`), replicating for HF in ARIC (`1.137, p=0.034`). Rapid pre-landmark eGFR decline independently predicts every vascular bed in both cohorts (AoU CKD `1.553`, ESRD `1.476`; ARIC HF `1.435`, CVD `1.347`). Platt-calibrated Longitudinal LightGBM beats AHA PREVENT on locked test (`N=10,521`): CVD `+0.0749 (p=0.002, CalSlope 1.047, NRI +0.398)`, CKD `+0.1634 (NRI +0.836)`, ESRD `+0.1300`, HF `+0.0866`, Acute MI `+0.1211`, with ARIC 10-yr replication across all 4 endpoints. | [Word (.docx)](manuscripts/Paper1_Hypertension_Manuscript.docx) · [LaTeX (.tex)](manuscripts/Paper1_Hypertension_Manuscript.tex) · [BibTeX](manuscripts/references.bib) |
| **Paper 2** | *npj Digital Medicine* / *Nature BME* | **Continuous-Time Coupled Multi-Organ Neural ODE Digital Twin + Wearables + Zero-Shot Transfer:** RK4 Coupled ODE (`75,363` params — **19.5% smaller** than Flat GRU-D's `93,603`) significantly outperforms Flat GRU-D on Ischemic Stroke (`0.7178 vs. 0.6930, p=0.012, AUPRC +24%`) & CKD (`0.8363 vs. 0.8279, p=0.032`) and achieves `0.9312` ESRD AUROC (`AUPRC 0.3058, +30% vs. GRU-D`). Population coupling in CKD (`N=10,521`, all `p<1e-300`) captures cardiorenal pathophysiology (`Vascular→Renal d=+0.79`, `Renal→Vascular d=+1.12`, `Renal→Autonomic d=+0.66`, `Autonomic→Vascular d=-0.97`). Fitbit autonomic/sleep metrics alone drive CKD gain (`+0.0648, p=0.012`; `#1 TreeSHAP HR/1,000 steps`), while ARIC-trained ODE beats PREVENT **zero-shot** on AoU for HF (`0.6872`), MI (`0.6389`), and Hem. Stroke (`0.6272`). | [Word (.docx)](manuscripts/Paper2_Digital_Twin_ODE_Manuscript.docx) · [LaTeX (.tex)](manuscripts/Paper2_Digital_Twin_ODE_Manuscript.tex) · [BibTeX](manuscripts/paper2_references.bib) |
| **Paper 3** | *The Lancet Digital Health* / *JASN* | **Dual-Cohort Causal Target Trial Emulation (SPRINT, ACCORD-BP, BPROAD 2025 & ALLHAT):** Propensity overlap weighting (`Max |SMD| <= 0.0005`) replicates SPRINT across AoU (`CVD 0.918, HF 0.877`) and ARIC (`CVD 0.843, Stroke 0.643, Death 0.885`), strengthening after 1-yr/2-yr lag washouts while non-CVD death stays null. Reconciles SPRINT (ARIC non-DM `CVD 0.824, HF 0.825`), ACCORD-BP (1990s ARIC DM `0.884`), and BPROAD 2025 (modern AoU DM `CVD 0.825, p=0.004`). Discovers dual-cohort **arterial stiffness effect modification**: AoU CKD+Low PP (`Q3`) yields `CVD 0.737 (NNT=16)`, `HF 0.706 (NNT=32)`, `Death 0.599 (NNT=49)`, while stiff arteries (`Q4, PP>=60`) abolish HF benefit (`p_int=0.0153`; ARIC continuous PP mortality `p_int=0.0074`). Active-comparator RAASi vs. CCB (`N=19,101`) beats CCB on CVD (`0.867, p=0.0034`) & HF (`0.876, p=0.0219`). | [Word (.docx)](manuscripts/Paper3_Causal_TTE_Manuscript.docx) · [LaTeX (.tex)](manuscripts/Paper3_Causal_TTE_Manuscript.tex) · [BibTeX](manuscripts/paper3_references.bib) |

---

## Repository Structure

```text
├── sql/                                 # Leak-free OMOP BigQuery SQL templates (All of Us R2025Q4R6)
│   ├── 00_verify_concepts.sql           # Live unit & SNOMED/LOINC concept verification audit
│   ├── 01_cohort_and_landmarks.sql      # Strict pre-landmark eligibility & 2-yr HTN landmarking
│   ├── 02_endpoints_separated.sql       # Separated CKD3+, ESRD (193782), HF, MI, Ischemic/Hem. Stroke
│   ├── 03_longitudinal_measurements.sql # Unit-harmonized vitals & labs (6.7M Hgb g/L -> g/dL fix)
│   ├── 04_drug_exposure_classes.sql     # Real ATC-rolled pharmacotherapy exposures (<= landmark)
│   ├── 05_comorbidities_and_surveys.sql # Pre-landmark comorbidities & PPI smoking skip-logic
│   └── 06_fitbit_autonomic.sql          # Pre-landmark Fitbit resting HR, sleep & activity streams
├── src/
│   ├── extract_from_bigquery.py         # Read-only CTE BigQuery extractor (runs inside AoU Workbench)
│   ├── landmark_pipeline.py             # Leak-free feature engineering, 2021 CKD-EPI, ARV & 6-point audit
│   ├── benchmarks/aim1_prevent_cox_lgbm.py # Exact sex-specific AHA PREVENT (2024) + Cox + LightGBM
│   ├── paper1_aou_polish.py             # Platt calibration, NRI/IDI, ARV quartiles & piecewise eGFR slope
│   ├── paper1_aric_polish.py            # Parallel ARIC Paper 1 polish
│   ├── models/multi_organ_ode_twin.py   # Continuous-Time Coupled Multi-Organ RK4 Neural ODE
│   ├── train_aim2_ode_twin.py           # Coupled vs. Uncoupled ODE training, coupling extraction & Fitbit
│   ├── paper2_aou_polish.py             # Matched-budget Flat GRU-D ablation, CKD coupling stats & TreeSHAP
│   ├── harmonize_aric.py                # Read-only NHLBI ARIC Visit 1-4 harmonizer
│   ├── train_aric_and_export_transfer.py# ARIC Aim 1/2/3 replication + zero-patient-data ODE weight export
│   ├── eval_aric_transfer_in_aou.py     # Zero-shot ARIC -> All of Us external validation script
│   ├── aim3_target_trial_emulation.py   # Overlap-weighted TTE-1 & TTE-2 core pipeline
│   ├── paper3_aou_causal_tte.py         # Upgraded AoU TTE (DR-OW, E-values, ARD/NNT, lag, New-User, RAASi vs CCB)
│   ├── paper3_aric_causal_tte.py        # Parallel ARIC Paper 3 causal validation suite
│   ├── build_paper1_and_slides.py       # Reproducible generator for Paper 1 exports + 12-slide PPTX
│   ├── build_paper2_exports.py          # Reproducible generator for Paper 2 exports & 300-DPI figures
│   └── build_paper3_exports.py          # Reproducible generator for Paper 3 exports & 300-DPI figures
├── manuscripts/                         # Submission-ready DOCX, LaTeX, BibTeX, 300-DPI figures & PPTX
│   ├── Prof_Khandoker_PhD_Progress_Presentation.pptx
│   ├── Paper1_Hypertension_Manuscript.{docx,tex} & references.bib
│   ├── Paper2_Digital_Twin_ODE_Manuscript.{docx,tex} & paper2_references.bib
│   ├── Paper3_Causal_TTE_Manuscript.{docx,tex} & paper3_references.bib
│   ├── paper2_figures/                  # 300-DPI Paper 2 figures
│   ├── paper3_figures/                  # 300-DPI Paper 3 figures
│   └── slide_charts/                    # 300-DPI supervisor slide charts
├── outputs/                             # Aggregate-only ARIC tables & zero-patient-data transfer weights
├── docs/                                # Dissertation blueprint & executive supervisor briefing dossier
└── tests/                               # Synthetic OMOP mock & end-to-end leakage smoke tests
```

---

## Reproducibility

- **Unit & Leakage Smoke Tests (Synthetic OMOP Data):**
  ```bash
  pip install -r requirements.txt
  pytest tests/test_smoke.py
  ```
- **NIH *All of Us* Researcher Workbench Execution:** Run `src/extract_from_bigquery.py` → `src/landmark_pipeline.py` → `src/benchmarks/aim1_prevent_cox_lgbm.py` / `src/paper1_aou_polish.py` → `src/train_aim2_ode_twin.py` / `src/paper2_aou_polish.py` → `src/paper3_aou_causal_tte.py` strictly inside the Workbench environment.
- **NHLBI ARIC Local Execution:** Set `ARIC_MAIN_DIR` to your authorized read-only BioLINCC `Main_Study` path and run `src/harmonize_aric.py` → `src/train_aric_and_export_transfer.py` → `src/paper1_aric_polish.py` → `src/paper3_aric_causal_tte.py`.

---

## Acknowledgments
We gratefully acknowledge *All of Us* participants for their contributions, without whom this research would not have been possible, and thank the National Institutes of Health's *All of Us* Research Program for making available the participant data examined in this study. This work also used Atherosclerosis Risk in Communities (ARIC) Study research materials obtained from the NHLBI Biologic Specimen and Data Repository Information Coordinating Center (BioLINCC) and does not necessarily reflect the opinions or views of the ARIC Study or the NHLBI.
