-- =============================================================================
-- 03_longitudinal_measurements.sql (Unit-Harmonized for R2025Q4R6)
-- Purpose: Extract REAL longitudinal vitals and labs strictly on or before
--          landmark_date (ZERO look-ahead leakage possible), incorporating
--          exact unit-harmonization fixes discovered by 00_verify_concepts.sql:
--            - Hemoglobin (718-7): ~6.7M rows stored in g/L (40..220) with
--              mislabeled unit 'g/dL'; harmonized by dividing >=40 by 10.0 -> g/dL.
--            - Creatinine (2160-0): excludes mismapped CO2 ('10*-3.eq/L') & eGFR
--              ('mL/min/(173.10*-2.m2)') units; bounds tightened to 0.2..15.0 mg/dL.
--            - HbA1c (4548-4): excludes eAG 'mg/dL', 'g/dL', 's/{CO}'.
--            - Lipids (LDL/HDL/TC): excludes '{ratio}', '{calc}', 'nmol/L'.
--            - UACR (14959-1, 9318-7): excludes dimensionless '{ratio}' & 'mg/dL'.
--            - Heart Rate (8867-4): excludes 'm/s'.
--            - Sodium (2951-2): excludes mismapped 'mg/dL'.
-- =============================================================================

WITH loinc_map AS (
    SELECT
        concept_id,
        concept_code AS loinc_code,
        CASE concept_code
            WHEN '8480-6'  THEN 'sbp'
            WHEN '8462-4'  THEN 'dbp'
            WHEN '8867-4'  THEN 'heart_rate'
            WHEN '39156-5' THEN 'bmi'
            WHEN '2160-0'  THEN 'creatinine'
            WHEN '14959-1' THEN 'uacr'
            WHEN '9318-7'  THEN 'uacr'
            WHEN '4548-4'  THEN 'hba1c'
            WHEN '1558-6'  THEN 'glucose'
            WHEN '2345-7'  THEN 'glucose'
            WHEN '2093-3'  THEN 'total_chol'
            WHEN '2085-9'  THEN 'hdl'
            WHEN '13457-7' THEN 'ldl'
            WHEN '2089-1'  THEN 'ldl'
            WHEN '2571-8'  THEN 'triglycerides'
            WHEN '2823-3'  THEN 'potassium'
            WHEN '2951-2'  THEN 'sodium'
            WHEN '718-7'   THEN 'hemoglobin'
        END AS feature_name
    FROM `{CDR}.concept`
    WHERE vocabulary_id = 'LOINC'
      AND standard_concept = 'S'
      AND concept_code IN (
          '8480-6', '8462-4', '8867-4', '39156-5',
          '2160-0', '14959-1', '9318-7',
          '4548-4', '1558-6', '2345-7',
          '2093-3', '2085-9', '13457-7', '2089-1', '2571-8',
          '2823-3', '2951-2', '718-7'
      )
),

harmonized AS (
    SELECT
        m.person_id,
        m.measurement_date,
        DATE_DIFF(m.measurement_date, cl.landmark_date, DAY) AS days_to_landmark,
        lm.feature_name,
        lm.loinc_code,
        CASE
            -- Harmonize All of Us hemoglobin rows encoded in g/L (40..220) -> g/dL (4..22)
            WHEN lm.feature_name = 'hemoglobin' AND m.value_as_number BETWEEN 40.0 AND 220.0
                THEN m.value_as_number / 10.0
            ELSE m.value_as_number
        END AS value,
        COALESCE(m.unit_source_value, 'None') AS unit
    FROM `{CDR}.measurement` m
    JOIN `{WORK_DATASET}.cohort_landmarks` cl
        ON m.person_id = cl.person_id
    JOIN loinc_map lm
        ON m.measurement_concept_id = lm.concept_id
    WHERE m.value_as_number IS NOT NULL
      -- HARD LEAKAGE BARRIER: strictly on or before landmark_date
      AND m.measurement_date BETWEEN DATE_SUB(cl.first_htn_date, INTERVAL 365 DAY) AND cl.landmark_date
)

SELECT
    person_id,
    measurement_date,
    days_to_landmark,
    feature_name,
    loinc_code,
    value,
    unit
FROM harmonized
WHERE (
      (feature_name = 'sbp'           AND value BETWEEN 50 AND 280)
      OR (feature_name = 'dbp'        AND value BETWEEN 25 AND 180)
      OR (feature_name = 'heart_rate' AND value BETWEEN 30 AND 220 AND unit NOT IN ('m/s'))
      OR (feature_name = 'bmi'        AND value BETWEEN 12 AND 80)
      OR (feature_name = 'creatinine' AND value BETWEEN 0.2 AND 15.0 AND unit NOT IN ('10*-3.eq/L', 'mL/min/(173.10*-2.m2)'))
      OR (feature_name = 'uacr'       AND value BETWEEN 0.1 AND 10000.0 AND unit NOT IN ('{ratio}', 'mg/dL'))
      OR (feature_name = 'hba1c'      AND value BETWEEN 3.0 AND 20.0 AND unit NOT IN ('mg/dL', 'g/dL', 's/{CO}'))
      OR (feature_name = 'glucose'    AND value BETWEEN 30 AND 1000)
      OR (feature_name = 'total_chol' AND value BETWEEN 50 AND 600 AND unit NOT IN ('{ratio}', '{calc}', 'nmol/L'))
      OR (feature_name = 'hdl'        AND value BETWEEN 10 AND 150 AND unit NOT IN ('{ratio}', '{calc}', 'nmol/L'))
      OR (feature_name = 'ldl'        AND value BETWEEN 10 AND 400 AND unit NOT IN ('{ratio}', '{calc}', 'nmol/L'))
      OR (feature_name = 'triglycerides' AND value BETWEEN 15 AND 3000)
      OR (feature_name = 'potassium'  AND value BETWEEN 2.0 AND 8.5)
      OR (feature_name = 'sodium'     AND value BETWEEN 110 AND 170 AND unit NOT IN ('mg/dL'))
      OR (feature_name = 'hemoglobin' AND value BETWEEN 4.0 AND 22.0 AND unit NOT IN ('%', 'mg/dL'))
);
