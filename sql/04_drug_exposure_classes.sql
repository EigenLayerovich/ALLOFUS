-- =============================================================================
-- 04_drug_exposure_classes.sql
-- Purpose: Extract REAL antihypertensive, cardiometabolic, and lipid-lowering
--          drug exposures strictly on or before landmark_date via ATC -> RxNorm
--          concept_ancestor roll-up.
--
-- Fixes vs. Previous Pipeline:
--   - Replaces fabricated SBP-threshold rules and outcome-leaked beta-blockers
--     with actual OMOP `drug_exposure` records.
--   - Includes fixed-dose combinations (C09B, C09D, C10BA) and thiazide-like
--     diuretics (C03B: chlorthalidone, indapamide) critical to HTN research.
--   - Returns event-level exposure intervals so downstream code can compute
--     both active medications at t_landmark and quarterly time-varying exposure.
-- =============================================================================

WITH atc_drug_map AS (
    SELECT DISTINCT
        ca.descendant_concept_id AS drug_concept_id,
        CASE
            WHEN anc.concept_code IN ('C09A', 'C09B') THEN 'acei'
            WHEN anc.concept_code IN ('C09C', 'C09D') THEN 'arb'
            WHEN anc.concept_code = 'C08'             THEN 'ccb'
            WHEN anc.concept_code IN ('C03A', 'C03B') THEN 'thiazide'
            WHEN anc.concept_code = 'C03C'            THEN 'loop_diuretic'
            WHEN anc.concept_code = 'C03DA'           THEN 'mra'
            WHEN anc.concept_code = 'C07'             THEN 'beta_blocker'
            WHEN anc.concept_code = 'A10BK'           THEN 'sglt2i'
            WHEN anc.concept_code = 'A10BJ'           THEN 'glp1ra'
            WHEN anc.concept_code IN ('C10AA', 'C10BA') THEN 'statin'
        END AS drug_class
    FROM `{CDR}.concept` anc
    JOIN `{CDR}.concept_ancestor` ca
        ON anc.concept_id = ca.ancestor_concept_id
    JOIN `{CDR}.concept` d
        ON ca.descendant_concept_id = d.concept_id
    WHERE anc.vocabulary_id = 'ATC'
      AND anc.concept_code IN (
          'C09A', 'C09B', 'C09C', 'C09D', 'C08',
          'C03A', 'C03B', 'C03C', 'C03DA', 'C07',
          'A10BK', 'A10BJ', 'C10AA', 'C10BA'
      )
      AND d.domain_id = 'Drug'
      AND d.standard_concept = 'S'
)

SELECT
    de.person_id,
    dm.drug_class,
    de.drug_exposure_start_date,
    -- Cap end_date at landmark_date so future prescription duration never leaks
    LEAST(
        COALESCE(
            de.drug_exposure_end_date,
            DATE_ADD(de.drug_exposure_start_date, INTERVAL COALESCE(NULLIF(de.days_supply, 0), 30) DAY)
        ),
        cl.landmark_date
    ) AS drug_exposure_end_date_capped,
    DATE_DIFF(de.drug_exposure_start_date, cl.landmark_date, DAY) AS start_days_to_landmark
FROM `{CDR}.drug_exposure` de
JOIN `{WORK_DATASET}.cohort_landmarks` cl
    ON de.person_id = cl.person_id
JOIN atc_drug_map dm
    ON de.drug_concept_id = dm.drug_concept_id
WHERE de.drug_exposure_start_date IS NOT NULL
  -- HARD LEAKAGE BARRIER: strictly on or before landmark_date
  AND de.drug_exposure_start_date BETWEEN DATE_SUB(cl.first_htn_date, INTERVAL 365 DAY) AND cl.landmark_date;
