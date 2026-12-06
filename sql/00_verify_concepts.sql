-- =============================================================================
-- 00_verify_concepts.sql
-- Purpose: Verify all SNOMED, LOINC, ATC, and PPI concepts AND actual
--          measurement units in the live All of Us WORKSPACE_CDR before
--          running any cohort extraction.
-- Usage:   Replace `{CDR}` with os.environ["WORKSPACE_CDR"] via Python runner.
-- =============================================================================

-- 1. Verify Condition Ancestor Concepts (SNOMED)
SELECT
    'CONDITION_ANCESTOR' AS check_group,
    concept_id,
    concept_name,
    vocabulary_id,
    concept_code,
    standard_concept
FROM `{CDR}.concept`
WHERE concept_id IN (
    320128,   -- Essential hypertension
    316866,   -- Hypertensive disorder
    46271022, -- Chronic kidney disease
    193782,   -- End-stage renal disease (NOT 443614, which is CKD Stage 1!)
    316139,   -- Heart failure
    4329847,  -- Myocardial infarction
    443454,   -- Cerebral infarction (Ischemic stroke)
    439847,   -- Intracranial hemorrhage
    376713,   -- Cerebral hemorrhage
    201820,   -- Diabetes mellitus
    313217,   -- Atrial fibrillation
    321588,   -- Coronary arteriosclerosis / IHD
    432867,   -- Hyperlipidemia / Dyslipidemia
    313459,   -- Obstructive sleep apnea
    255573,   -- COPD
    321052,   -- Peripheral vascular disease
    443392,   -- Malignant neoplastic disease
    4212540,  -- Chronic liver disease
    1585857,  -- PPI Survey: Smoking 100 cigs lifetime
    1585860   -- PPI Survey: Smoking frequency
)
ORDER BY concept_id;

-- 2. Verify Measurement LOINC Concepts & Top Units in This CDR
SELECT
    'MEASUREMENT_LOINC' AS check_group,
    c.concept_id,
    c.concept_code AS loinc_code,
    c.concept_name,
    m.unit_source_value,
    COUNT(*) AS n_rows,
    APPROX_QUANTILES(m.value_as_number, 100)[OFFSET(5)]  AS p05,
    APPROX_QUANTILES(m.value_as_number, 100)[OFFSET(50)] AS p50,
    APPROX_QUANTILES(m.value_as_number, 100)[OFFSET(95)] AS p95
FROM `{CDR}.concept` c
JOIN `{CDR}.measurement` m
    ON c.concept_id = m.measurement_concept_id
WHERE c.vocabulary_id = 'LOINC'
  AND c.standard_concept = 'S'
  AND c.concept_code IN (
      '8480-6',  -- Systolic BP
      '8462-4',  -- Diastolic BP
      '8867-4',  -- Heart rate
      '39156-5', -- BMI
      '2160-0',  -- Serum/Plasma Creatinine
      '14959-1', -- Urine Albumin/Creatinine Ratio (mg/g)
      '9318-7',  -- Urine Albumin/Creatinine Ratio (mg/g)
      '4548-4',  -- HbA1c (%)
      '1558-6',  -- Fasting glucose
      '2345-7',  -- Serum/Plasma glucose
      '2093-3',  -- Total cholesterol
      '2085-9',  -- HDL cholesterol
      '13457-7', -- LDL cholesterol (calculated)
      '2089-1',  -- LDL cholesterol (direct)
      '2571-8',  -- Triglycerides
      '2823-3',  -- Serum Potassium
      '2951-2',  -- Serum Sodium
      '718-7'    -- Hemoglobin
  )
  AND m.value_as_number IS NOT NULL
GROUP BY c.concept_id, c.concept_code, c.concept_name, m.unit_source_value
HAVING COUNT(*) >= 100
ORDER BY c.concept_code, n_rows DESC;

-- 3. Verify ATC Drug Classification Ancestors
SELECT
    'ATC_DRUG_CLASS' AS check_group,
    ancestor.concept_id,
    ancestor.concept_code AS atc_code,
    ancestor.concept_name,
    COUNT(DISTINCT ca.descendant_concept_id) AS n_descendant_rxnorm_concepts
FROM `{CDR}.concept` ancestor
JOIN `{CDR}.concept_ancestor` ca
    ON ancestor.concept_id = ca.ancestor_concept_id
JOIN `{CDR}.concept` desc_c
    ON ca.descendant_concept_id = desc_c.concept_id
WHERE ancestor.vocabulary_id = 'ATC'
  AND ancestor.concept_code IN (
      'C09A', 'C09B', -- ACEi (plain & combos)
      'C09C', 'C09D', -- ARB (plain & combos)
      'C08',          -- Calcium channel blockers
      'C03A', 'C03B', -- Thiazide & thiazide-like diuretics (incl. chlorthalidone)
      'C03C',         -- Loop diuretics
      'C03DA',        -- Aldosterone antagonists (MRA)
      'C07',          -- Beta blockers
      'A10BK',        -- SGLT2 inhibitors
      'A10BJ',        -- GLP-1 receptor agonists
      'C10AA', 'C10BA'-- Statins (plain & combos)
  )
  AND desc_c.domain_id = 'Drug'
  AND desc_c.standard_concept = 'S'
GROUP BY ancestor.concept_id, ancestor.concept_code, ancestor.concept_name
ORDER BY ancestor.concept_code;

-- 4. Verify Exact Fitbit Wearable Table Schemas in This Registered Tier CDR
SELECT
    'FITBIT_SCHEMA' AS check_group,
    table_name,
    column_name,
    data_type
FROM `{CDR}.INFORMATION_SCHEMA.COLUMNS`
WHERE table_name IN (
    'activity_summary',
    'heart_rate_summary',
    'heart_rate_minute_level',
    'sleep_daily_summary'
)
ORDER BY table_name, ordinal_position;
