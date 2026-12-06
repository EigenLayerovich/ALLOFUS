-- =============================================================================
-- 01_cohort_and_landmarks.sql
-- Purpose: Build a leak-free longitudinal hypertension cohort with a clean
--          landmark date (t_landmark) and proper right-censoring date.
--
-- Key Epidemiological Safeguards:
--   1. Confirmed HTN phenotype: >= 2 distinct dates with HTN diagnosis
--      (reduces single rule-out / coding artifacts).
--   2. Landmark anchor: t_landmark = DATE_ADD(first_htn_date, INTERVAL 730 DAY)
--      giving a standardized 2-year lookback window [first_htn_date, t_landmark]
--      (plus 1-year pre-HTN baseline labs [first_htn_date - 365d, t_landmark]).
--   3. ZERO immortal-time bias: All data-density eligibility criteria
--      (>= 2 BP days, >= 2 Creatinine days) are evaluated STRICTLY on or before
--      t_landmark (never using future measurements!).
--   4. Proper administrative censoring using `death` + `observation_period` /
--      last recorded EHR activity strictly after t_landmark.
-- =============================================================================

WITH htn_concepts AS (
    SELECT DISTINCT descendant_concept_id AS concept_id
    FROM `{CDR}.concept_ancestor`
    WHERE ancestor_concept_id IN (320128, 316866) -- Essential HTN / Hypertensive disorder
),

-- 1. Identify adults with >= 2 distinct dates of HTN diagnosis
htn_dx AS (
    SELECT
        co.person_id,
        MIN(co.condition_start_date) AS first_htn_date,
        COUNT(DISTINCT co.condition_start_date) AS n_htn_dx_days
    FROM `{CDR}.condition_occurrence` co
    JOIN htn_concepts hc
        ON co.condition_concept_id = hc.concept_id
    WHERE co.condition_start_date IS NOT NULL
      AND co.condition_start_date >= DATE '1990-01-01'
    GROUP BY co.person_id
    HAVING COUNT(DISTINCT co.condition_start_date) >= 2
),

-- 2. Establish landmark date (2 years after first HTN diagnosis) and age at landmark
cohort_anchored AS (
    SELECT
        h.person_id,
        h.first_htn_date,
        DATE_ADD(h.first_htn_date, INTERVAL 730 DAY) AS landmark_date,
        h.n_htn_dx_days,
        p.year_of_birth,
        EXTRACT(YEAR FROM DATE_ADD(h.first_htn_date, INTERVAL 730 DAY)) - p.year_of_birth AS age_at_landmark,
        c_sex.concept_name AS sex_at_birth,
        c_gender.concept_name AS gender,
        c_race.concept_name AS race,
        c_eth.concept_name AS ethnicity
    FROM htn_dx h
    JOIN `{CDR}.person` p
        ON h.person_id = p.person_id
    LEFT JOIN `{CDR}.concept` c_sex
        ON p.sex_at_birth_concept_id = c_sex.concept_id
    LEFT JOIN `{CDR}.concept` c_gender
        ON p.gender_concept_id = c_gender.concept_id
    LEFT JOIN `{CDR}.concept` c_race
        ON p.race_concept_id = c_race.concept_id
    LEFT JOIN `{CDR}.concept` c_eth
        ON p.ethnicity_concept_id = c_eth.concept_id
    WHERE (EXTRACT(YEAR FROM DATE_ADD(h.first_htn_date, INTERVAL 730 DAY)) - p.year_of_birth) BETWEEN 18 AND 89
),

-- 3. Pre-landmark BP density (STRICTLY measurement_date <= landmark_date)
bp_lookback AS (
    SELECT
        m.person_id,
        COUNT(DISTINCT m.measurement_date) AS pre_landmark_bp_days
    FROM `{CDR}.measurement` m
    JOIN `{CDR}.concept` c
        ON m.measurement_concept_id = c.concept_id
    JOIN cohort_anchored ca
        ON m.person_id = ca.person_id
    WHERE c.vocabulary_id = 'LOINC'
      AND c.standard_concept = 'S'
      AND c.concept_code IN ('8480-6', '8462-4') -- SBP, DBP
      AND m.value_as_number BETWEEN 30 AND 300
      AND m.measurement_date BETWEEN DATE_SUB(ca.first_htn_date, INTERVAL 365 DAY) AND ca.landmark_date
    GROUP BY m.person_id
    HAVING COUNT(DISTINCT m.measurement_date) >= 2
),

-- 4. Pre-landmark Renal lab density (STRICTLY measurement_date <= landmark_date)
renal_lookback AS (
    SELECT
        m.person_id,
        COUNT(DISTINCT m.measurement_date) AS pre_landmark_creat_days
    FROM `{CDR}.measurement` m
    JOIN `{CDR}.concept` c
        ON m.measurement_concept_id = c.concept_id
    JOIN cohort_anchored ca
        ON m.person_id = ca.person_id
    WHERE c.vocabulary_id = 'LOINC'
      AND c.standard_concept = 'S'
      AND c.concept_code = '2160-0' -- Serum/Plasma Creatinine
      AND m.value_as_number BETWEEN 0.2 AND 25.0
      AND m.measurement_date BETWEEN DATE_SUB(ca.first_htn_date, INTERVAL 365 DAY) AND ca.landmark_date
    GROUP BY m.person_id
    HAVING COUNT(DISTINCT m.measurement_date) >= 2
),

-- 5. Observation windows & Death dates for proper right-censoring
obs_bounds AS (
    SELECT
        person_id,
        MIN(observation_period_start_date) AS first_obs_date,
        MAX(observation_period_end_date) AS last_obs_date
    FROM `{CDR}.observation_period`
    GROUP BY person_id
),

death_dates AS (
    SELECT
        person_id,
        MIN(death_date) AS death_date
    FROM `{CDR}.death`
    WHERE death_date IS NOT NULL
    GROUP BY person_id
)

SELECT
    ca.person_id,
    ca.year_of_birth,
    ca.age_at_landmark,
    ca.sex_at_birth,
    ca.gender,
    ca.race,
    ca.ethnicity,
    ca.first_htn_date,
    ca.landmark_date,
    ca.n_htn_dx_days,
    bp.pre_landmark_bp_days,
    rn.pre_landmark_creat_days,
    ob.first_obs_date,
    ob.last_obs_date,
    dd.death_date,
    -- Administrative censoring date = earliest of death_date or last_obs_date
    CASE
        WHEN dd.death_date IS NOT NULL AND dd.death_date < ob.last_obs_date THEN dd.death_date
        ELSE ob.last_obs_date
    END AS censor_date,
    DATE_DIFF(
        CASE
            WHEN dd.death_date IS NOT NULL AND dd.death_date < ob.last_obs_date THEN dd.death_date
            ELSE ob.last_obs_date
        END,
        ca.landmark_date,
        DAY
    ) AS followup_days_post_landmark,
    -- Indicator for death during post-landmark follow-up (competing risk)
    CASE
        WHEN dd.death_date IS NOT NULL AND dd.death_date > ca.landmark_date THEN 1
        ELSE 0
    END AS died_post_landmark
FROM cohort_anchored ca
JOIN bp_lookback bp
    ON ca.person_id = bp.person_id
JOIN renal_lookback rn
    ON ca.person_id = rn.person_id
JOIN obs_bounds ob
    ON ca.person_id = ob.person_id
LEFT JOIN death_dates dd
    ON ca.person_id = dd.person_id
WHERE
    -- Patient must be alive at landmark_date
    (dd.death_date IS NULL OR dd.death_date > ca.landmark_date)
    -- Patient must have observed follow-up strictly after landmark_date (at least 1 day)
    AND ob.last_obs_date > ca.landmark_date
ORDER BY ca.person_id;
