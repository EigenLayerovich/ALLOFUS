# PhD Dissertation Blueprint: Continuous-Time Multi-Organ Hypertension Digital Twin (*All of Us* Registered Tier + ARIC)

**Candidate / Program:** PhD in Biomedical Engineering, Khalifa University (Abu Dhabi, UAE)  
**Supervisor:** Prof. Ahsan Habib Khandoker (Healthcare Engineering Innovation Group — Cardiovascular / Autonomic Digital Health & AI)  
**Primary Development Cohort:** NIH *All of Us* Researcher Workbench — **Registered Tier** (Full EHR + Fitbit Wearable Sub-Cohort)  
**External Validation Cohort:** **ARIC** (Atherosclerosis Risk in Communities Study — Prospective Adjudicated Cohort)

> [!IMPORTANT]
> **NIH *All of Us* DUCC Compliance Rule:** All code in [aou-htn-digital-twin](../README.md) runs **100% inside the *All of Us* Researcher Workbench** using `os.environ["WORKSPACE_CDR"]`. Zero participant-level records, screenshots, or counts `1–19` ever leave the Workbench. All code is pre-tested locally against a 100% synthetic mock OMOP generator ([mock_omop.py](../tests/mock_omop.py)) before deployment to AoU.

---

## 1. Scientific Vision & Signature Biomedical Engineering Innovation

Most EHR ML papers either fit flat tabular models or apply toy static GNNs to discretized clinical averages. To achieve top-tier Q1 publication (*Lancet Digital Health*, *npj Digital Medicine*, *Nature Biomedical Engineering*, *Hypertension*, *IEEE TBME*), this dissertation builds a **Continuous-Time Coupled Multi-Organ Digital Twin** grounded in physiology, survival statistics, and cross-cohort generalization:

```mermaid
flowchart TD
    subgraph Inputs["Strictly Pre-Landmark Inputs (t <= t_landmark)"]
        EHR["Irregular Longitudinal EHR<br/>Vascular (SBP, DBP, PP, HR)<br/>Renal (Creatinine, 2021 eGFR, UACR, K+)<br/>Metabolic (HbA1c, Glucose, Lipids, BMI)"]
        RX["Real Pharmacotherapy Control u(t)<br/>ATC/RxNorm: ACEi, ARB, CCB, Thiazide,<br/>Loop, MRA, Beta-Blocker, SGLT2i, Statin"]
        FIT["Autonomic Wearable Stream (Sub-Cohort)<br/>Fitbit Resting HR, Nocturnal HR Dipping,<br/>HR-to-Step Efficiency, Sleep Fragmentation"]
        DEMO["Static Baseline Context<br/>Age, Sex, Race/Ethnicity, Smoking, Comorbidities"]
    end

    subgraph Twin["Continuous-Time Coupled Multi-Organ Neural ODE Twin"]
        ODE["Coupled Organ Latent Dynamics<br/>dZ_i/dt = f_i(Z_i, u_drug, c_demo) + Sum alpha_{j->i}(t) g(Z_j, Z_i)"]
        UPD["Observation-Gated Update at Irregular Visit Times<br/>(Handles Missingness Masks & Time Gaps Delta t)"]
        ODE <--> UPD
    end

    subgraph Outputs["Competing-Risks Survival & Causal Evaluation (t > t_landmark)"]
        HAZ["Cause-Specific / Competing-Risks Hazards<br/>CKD3+ | ESRD | Heart Failure | Acute MI |<br/>Ischemic Stroke | Hemorrhagic Stroke | Death"]
        EXT["External Validation on ARIC<br/>(Harmonized Common Feature Core)"]
        TTE["Causal Target Trial Emulation (Aim 3)<br/>Real Drug Intensification + IPTW/MSM<br/>Calibrated to SPRINT & ACCORD-BP"]
    end

    EHR --> UPD
    RX --> ODE
    FIT --> UPD
    DEMO --> ODE
    ODE --> HAZ
    HAZ --> EXT
    HAZ --> TTE
```

### Mathematical Formulation of the Multi-Organ Latent Twin
Each organ subsystem $i \in \{\text{Vascular}, \text{Renal}, \text{Metabolic}, \text{Cardiac/Autonomic}\}$ evolves continuously in latent state $\mathbf{z}_i(t) \in \mathbb{R}^d$ between irregular clinical visits via a coupled controlled differential equation:

$$\frac{d\mathbf{z}_i(t)}{dt} = f_{\theta,i}\!\big(\mathbf{z}_i(t),\, \mathbf{u}_{\text{drug}}(t),\, \mathbf{c}_{\text{demo}}\big) + \sum_{j \neq i} \alpha_{j \to i}(t)\, g_{\phi, j \to i}\!\big(\mathbf{z}_j(t),\, \mathbf{z}_i(t)\big)$$

- **Learned Dynamic Inter-Organ Coupling $\alpha_{j \to i}(t)$:** Time-varying attention weights across physiological organ compartments (replacing uncalibrated single-patient GraphSAGE L2 norms), enabling longitudinal inspection of how cardiorenal and autonomic-vascular coupling shifts before organ failure.
- **Explicit Pharmacological Control Input $\mathbf{u}_{\text{drug}}(t)$:** Driven by real OMOP `drug_exposure` classes rather than synthetic SBP rules.
- **Irregular Visit Jumps:** Whenever real measurements arrive at time $t_m \le t_{\text{landmark}}$, an observation-masked GRU update refines $\mathbf{z}_i(t_m^+)$ using both observed values and binary missingness masks.
- **Competing-Risks Survival Readout:** Outputs calibrated discrete-time / continuous-time cause-specific hazards $\lambda_k(t)$ across distinct endpoints (`CKD3+`, `ESRD`, `HF`, `MI`, `Ischemic Stroke`, `Hemorrhagic Stroke`, and competing `Death`), avoiding both the 1-year look-ahead leakage and the `HF == MI` duplication of the prior attempt.

---

## 2. Three-Paper Dissertation Roadmap (Registered Tier + ARIC)

| Chapter / Paper | Research Question & Scope | Cohorts | Benchmarks & Validation | Target Q1 Venues |
| :--- | :--- | :--- | :--- | :--- |
| **Paper 1 (Foundation & Clinical Epidemiology)** | Does pre-landmark hemodynamic volatility (true visit-to-visit SBP ARV) and 2021 CKD-EPI eGFR slope improve 3- and 5-year competing-risk prediction of distinct organ endpoints beyond **AHA PREVENT (2024)** across diverse populations? | **Train/Internal Val:** *All of Us* Registered Tier (`N ≈ 80k–120k`)<br>**External Val:** **ARIC** harmonized longitudinal visits | Exact **AHA PREVENT (2024)**, Competing-Risks Cox & Fine-Gray, Static vs. Longitudinal LightGBM; AUROC, AUPRC, Brier, calibration slope/intercept, DCA, subgroup fairness (sex, race/ethnicity, age). | *Hypertension* (AHA), *JAHA*, *Circulation: CQO* |
| **Paper 2 (Core BME Method + Multimodal Wearables)** | Does a **Continuous-Time Coupled Multi-Organ Digital Twin (Neural ODE)** outperform flat longitudinal models (LightGBM, GRU-D, Transformer) across *All of Us* and **ARIC**, and does adding **Fitbit autonomic/circadian physiology** (resting HR, nocturnal HR dipping, HR/step efficiency, sleep fragmentation) improve early multi-organ risk stratification? | **Core EHR Twin:** *All of Us* (dev) → **ARIC** (external validation)<br>**Multimodal Extension:** *All of Us* EHR + Fitbit sub-cohort | Full ablation ladder on **identical test split**: AHA PREVENT → Static GBDT → Longitudinal GBDT → Flat Neural ODE/GRU-D (uncoupled) → **Coupled Multi-Organ Neural ODE**; dynamic coupling interpretability $\alpha_{j \to i}(t)$. | *npj Digital Medicine*, *Nature Biomedical Engineering*, *IEEE TBME* |
| **Paper 3 (Causal In-Silico Clinical Trials)** | Under formal **Target Trial Emulation** using real antihypertensive intensification (`drug_exposure`), can the digital twin identify heterogeneous organ-specific treatment effects across CKD × arterial stiffness (pulse pressure) strata and replicate **SPRINT / ACCORD-BP** risk trade-offs? | *All of Us* Registered Tier (`drug_exposure` + longitudinal labs) + **ARIC** sensitivity check | Active-comparator new-user / intensification TTE, IPTW & Marginal Structural Models (MSM), negative-control outcomes, quantitative HR benchmarking against SPRINT & ACCORD-BP RCTs. | *Lancet Digital Health*, *JASN*, *European Heart Journal – Digital Health* |

---

## 3. Harmonization Strategy: *All of Us* Registered Tier ↔ ARIC

To guarantee seamless external validation without feature mismatch:
1. **Common Clinical Core (Shared Across *All of Us* & ARIC):** Age, biological sex, race/ethnicity, SBP, DBP, pulse pressure, heart rate, BMI, serum creatinine → **2021 race-free CKD-EPI eGFR**, HbA1c/glucose, total cholesterol, HDL, LDL, triglycerides, smoking status, baseline diabetes/AFib/CAD, and standardized antihypertensive drug classes (ACEi, ARB, CCB, thiazide, beta-blocker, loop, MRA, statin).
2. **Temporal Alignment Across Cohorts:**
   - *All of Us* Registered Tier shifts calendar dates randomly backward 1–365 days per participant, while **within-patient intervals (`DATE_DIFF`) remain exact**.
   - ARIC consists of scheduled prospective exams spaced ~3 years apart (Visits 1–5+).
   - **Why Continuous-Time Neural ODE shines here:** Because the ODE integrates over exact elapsed $\Delta t$ (years between visits), the exact same trained continuous-time dynamics naturally bridge irregular EHR spacing (*All of Us*) and 3-year prospective exam spacing (**ARIC**) without breaking fixed 90-day bin assumptions!
3. **EHR-Specific & Wearable-Specific Modularity:** Optional compartments (e.g., UACR, Fitbit autonomic stream) are cleanly gated via observation masks so the core model transfers zero-shot or via lightweight recalibration to ARIC.

---

## 4. Phased Execution Checklist

- [x] **Phase 0 — Clean Leak-Free Extraction & Audit Scaffold:** SQL (`00`–`06`), BigQuery dry-run runner, landmark pipeline, automated leakage audit, synthetic mock OMOP test suite, and PyTorch Continuous-Time Multi-Organ Digital Twin verified locally.
- [ ] **Phase 1 — Live *All of Us* Concept & Schema Verification (Week 1):** Upload repo to AoU JupyterLab; run `python src/extract_from_bigquery.py --verify-only` and `--dry-run`; inspect measurement units & Fitbit overlap.
- [ ] **Phase 2 — Clean Cohort Extraction & Audit (Week 2):** Run `--execute` and `python src/landmark_pipeline.py` inside AoU; confirm all 6 leakage/hygiene assertions pass and inspect DSD-safe aggregate `audit_summary_safe.json`.
- [ ] **Phase 3 — Aim 1 Benchmark & ARIC Harmonization (Weeks 3–5):** Implement exact AHA PREVENT (2024), Competing-Risks Cox/Fine-Gray, and LightGBM on AoU, then run external validation on ARIC.
- [ ] **Phase 4 — Aim 2 Coupled Neural ODE Digital Twin + Fitbit Sub-Cohort (Weeks 6–10):** Train and ablate on GPU inside AoU Workbench; extract dynamic inter-organ coupling trajectories; evaluate Fitbit autonomic incremental value.
- [ ] **Phase 5 — Aim 3 Causal Target Trial Emulation (Weeks 11–14):** Active-comparator antihypertensive intensification TTE with IPTW/MSM calibrated against SPRINT/ACCORD-BP.
