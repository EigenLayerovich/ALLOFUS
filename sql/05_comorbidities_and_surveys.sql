-- =============================================================================
-- 05_comorbidities_and_surveys.sql
-- Purpose: Extract REAL baseline comorbidities (condition_occurrence <= landmark)
--          and REAL All of Us Registered Tier PPI survey smoking status.
--
-- Tier Note:
--   - `zip3_ses_map` / `deprivation_index` exists ONLY in Controlled Tier.
--     If you upgrade to Controlled Tier later, join `zip3_ses_map` in a
--     separate controlled-tier SQL file—NEVER fabricate ADI from race.
--   - All comorbidities are strictly filtered to `condition_start_date <= landmark_date`.
-- =============================================================================

WITH comorbidity_concepts AS (
    SELECT 'diabetes' AS domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 201820
    UNION DISTINCT
    SELECT 'atrial_fibrillation' AS domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 313217
    UNION DISTINCT
    -- Coronary arteriosclerosis / Ischemic heart disease (replaces broad 321588 'Heart disease')
    SELECT 'cad_ihd' AS domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id IN (317576, 319844, 315286)
    UNION DISTINCT
    -- Hyperlipidemia / Dyslipidemia
    SELECT 'dyslipidemia' AS domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 432867
    UNION DISTINCT
    -- Obstructive sleep apnea (REAL diagnosis, not fake BMI formula!)
    SELECT 'osa' AS domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 313459
    UNION DISTINCT
    -- Chronic obstructive lung disease (COPD)
    SELECT 'copd' AS domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 255573
    UNION DISTINCT
    -- Peripheral vascular disease
    SELECT 'pvd' AS domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 321052
    UNION DISTINCT
    -- Malignant neoplastic disease (Cancer)
    SELECT 'malignancy' AS domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 443392
    UNION DISTINCT
    -- Chronic liver disease
    SELECT 'liver_disease' AS domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 4212540
),

baseline_comorb AS (
    SELECT
        co.person_id,
        MAX(CASE WHEN cc.domain = 'diabetes'            THEN 1 ELSE 0 END) AS hx_diabetes,
        MAX(CASE WHEN cc.domain = 'atrial_fibrillation' THEN 1 ELSE 0 END) AS hx_afib,
        MAX(CASE WHEN cc.domain = 'cad_ihd'             THEN 1 ELSE 0 END) AS hx_cad_ihd,
        MAX(CASE WHEN cc.domain = 'dyslipidemia'        THEN 1 ELSE 0 END) AS hx_dyslipidemia,
        MAX(CASE WHEN cc.domain = 'osa'                 THEN 1 ELSE 0 END) AS hx_osa,
        MAX(CASE WHEN cc.domain = 'copd'                THEN 1 ELSE 0 END) AS hx_copd,
        MAX(CASE WHEN cc.domain = 'pvd'                 THEN 1 ELSE 0 END) AS hx_pvd,
        MAX(CASE WHEN cc.domain = 'malignancy'          THEN 1 ELSE 0 END) AS hx_malignancy,
        MAX(CASE WHEN cc.domain = 'liver_disease'       THEN 1 ELSE 0 END) AS hx_liver_disease
    FROM `{CDR}.condition_occurrence` co
    JOIN `{WORK_DATASET}.cohort_landmarks` cl
        ON co.person_id = cl.person_id
    JOIN comorbidity_concepts cc
        ON co.condition_concept_id = cc.concept_id
    WHERE co.condition_start_date IS NOT NULL
      -- HARD LEAKAGE BARRIER: strictly on or before landmark_date
      AND co.condition_start_date <= cl.landmark_date
    GROUP BY co.person_id
),

-- Real All of Us PPI Lifestyle Survey: Smoking (stored in observation_source_concept_id
-- and value_source_concept_id in R2025Q4R6, with proper skip-logic handling:
--   1585857 (100 Cigs Lifetime): 1585858=Yes, 1585859=No
--   1585860 (Smoke Frequency):   1585861=Every Day, 1585862=Some Days, 1585863=Not At All
--   903079/903087/903096 (Prefer Not/Dont Know/Skip) -> NULL (never conflated with 0!))
ppi_smoking AS (
    SELECT
        obs.person_id,
        MIN(obs.observation_date) AS smoking_survey_date,
        CASE
            WHEN MAX(CASE WHEN obs.value_source_concept_id IN (1585861, 1585862) THEN 1 ELSE 0 END) = 1 THEN 1
            WHEN MAX(CASE WHEN obs.value_source_concept_id IN (1585863, 1585859) THEN 1 ELSE 0 END) = 1 THEN 0
            ELSE NULL
        END AS current_smoker_ppi,
        CASE
            WHEN MAX(CASE WHEN obs.value_source_concept_id IN (1585858, 1585861, 1585862, 1585863) THEN 1 ELSE 0 END) = 1 THEN 1
            WHEN MAX(CASE WHEN obs.value_source_concept_id = 1585859 THEN 1 ELSE 0 END) = 1 THEN 0
            ELSE NULL
        END AS ever_smoker_ppi
    FROM `{CDR}.observation` obs
    JOIN `{WORK_DATASET}.cohort_landmarks` cl
        ON obs.person_id = cl.person_id
    WHERE obs.observation_source_concept_id IN (1585857, 1585860)
    GROUP BY obs.person_id
)

SELECT
    cl.person_id,
    COALESCE(bc.hx_diabetes, 0)      AS hx_diabetes,
    COALESCE(bc.hx_afib, 0)          AS hx_afib,
    COALESCE(bc.hx_cad_ihd, 0)       AS hx_cad_ihd,
    COALESCE(bc.hx_dyslipidemia, 0)  AS hx_dyslipidemia,
    COALESCE(bc.hx_osa, 0)           AS hx_osa,
    COALESCE(bc.hx_copd, 0)          AS hx_copd,
    COALESCE(bc.hx_pvd, 0)           AS hx_pvd,
    COALESCE(bc.hx_malignancy, 0)    AS hx_malignancy,
    COALESCE(bc.hx_liver_disease, 0) AS hx_liver_disease,
    ps.smoking_survey_date,
    ps.current_smoker_ppi,
    ps.ever_smoker_ppi
FROM `{WORK_DATASET}.cohort_landmarks` cl
LEFT JOIN baseline_comorb bc
    ON cl.person_id = bc.person_id
LEFT JOIN ppi_smoking ps
    ON cl.person_id = ps.person_id
ORDER BY cl.person_id;
