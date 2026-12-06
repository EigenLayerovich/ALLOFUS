-- =============================================================================
-- 02_endpoints_separated.sql
-- Purpose: Extract clinically distinct, non-duplicated Target Organ Damage
--          (TOD) endpoints with exact first_event_date per organ domain.
--
-- Fixes vs. Previous Pipeline:
--   - Heart Failure (316139) and Acute MI (4329847) are STRICTLY SEPARATED.
--   - CKD (46271022) and ESRD (193782; NOT 443614!) are STRICTLY SEPARATED.
--   - Ischemic Stroke (443454) and Hemorrhagic Stroke (439847/376713) separated.
--   - Includes KDIGO lab-confirmed CKD3+ (two eGFR < 60 readings >= 90 days apart)
--     computed downstream in Python/DuckDB, paired with EHR diagnostic onset here.
--   - Returns exact `first_event_date` so downstream landmarking cleanly separates:
--       prevalent (first_event_date <= landmark_date)
--       vs. incident (first_event_date > landmark_date).
--
-- Prerequisite: Materialize `01_cohort_and_landmarks.sql` into a temporary
--               BigQuery table `{WORK_DATASET}.cohort_landmarks` (or pass via CTE).
-- =============================================================================

WITH domain_concepts AS (
    SELECT 'ckd_dx' AS endpoint_domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 46271022
    UNION DISTINCT
    SELECT 'esrd_dx' AS endpoint_domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 193782
    UNION DISTINCT
    SELECT 'heart_failure' AS endpoint_domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 316139
    UNION DISTINCT
    SELECT 'myocardial_infarction' AS endpoint_domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 4329847
    UNION DISTINCT
    SELECT 'ischemic_stroke' AS endpoint_domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id = 443454
    UNION DISTINCT
    SELECT 'hemorrhagic_stroke' AS endpoint_domain, descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor` WHERE ancestor_concept_id IN (439847, 376713)
),

cohort_events AS (
    SELECT
        co.person_id,
        dc.endpoint_domain,
        MIN(co.condition_start_date) AS first_event_date,
        COUNT(DISTINCT co.condition_start_date) AS n_event_days
    FROM `{CDR}.condition_occurrence` co
    JOIN `{WORK_DATASET}.cohort_landmarks` cl
        ON co.person_id = cl.person_id
    JOIN domain_concepts dc
        ON co.condition_concept_id = dc.concept_id
    WHERE co.condition_start_date IS NOT NULL
    GROUP BY co.person_id, dc.endpoint_domain
)

SELECT
    cl.person_id,
    cl.landmark_date,
    cl.censor_date,
    cl.death_date,
    -- Exact first onset dates per distinct clinical endpoint
    MIN(CASE WHEN ce.endpoint_domain = 'ckd_dx'                THEN ce.first_event_date END) AS first_ckd_dx_date,
    MIN(CASE WHEN ce.endpoint_domain = 'esrd_dx'               THEN ce.first_event_date END) AS first_esrd_dx_date,
    MIN(CASE WHEN ce.endpoint_domain = 'heart_failure'         THEN ce.first_event_date END) AS first_hf_date,
    MIN(CASE WHEN ce.endpoint_domain = 'myocardial_infarction' THEN ce.first_event_date END) AS first_mi_date,
    MIN(CASE WHEN ce.endpoint_domain = 'ischemic_stroke'       THEN ce.first_event_date END) AS first_ischemic_stroke_date,
    MIN(CASE WHEN ce.endpoint_domain = 'hemorrhagic_stroke'    THEN ce.first_event_date END) AS first_hemorrhagic_stroke_date
FROM `{WORK_DATASET}.cohort_landmarks` cl
LEFT JOIN cohort_events ce
    ON cl.person_id = ce.person_id
GROUP BY cl.person_id, cl.landmark_date, cl.censor_date, cl.death_date
ORDER BY cl.person_id;
