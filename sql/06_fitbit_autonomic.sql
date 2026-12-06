-- =============================================================================
-- 06_fitbit_autonomic.sql (Schema-Verified for R2025Q4R6 Registered Tier)
-- Purpose: Extract pre-landmark Fitbit wearable autonomic, activity & sleep
--          architecture metrics strictly on `date <= landmark_date`.
--
-- Verified R2025Q4R6 columns used:
--   - activity_summary: steps, sedentary_minutes, lightly/fairly/very_active_minutes
--   - heart_rate_summary: zone_name, min_heart_rate, max_heart_rate, minute_in_zone
--   - sleep_daily_summary: sleep_date, is_main_sleep, minute_in_bed,
--       minute_to_fall_asleep, minute_asleep, minute_awake, minute_restless,
--       minute_deep, minute_light, minute_rem, minute_wake
-- =============================================================================

WITH fitbit_activity AS (
    SELECT
        a.person_id,
        COUNT(DISTINCT a.date) AS fb_activity_days_1yr,
        AVG(CAST(a.steps AS FLOAT64)) AS fb_steps_mean_1yr,
        STDDEV_SAMP(CAST(a.steps AS FLOAT64)) AS fb_steps_sd_1yr,
        AVG(CAST(a.sedentary_minutes AS FLOAT64)) AS fb_sedentary_min_mean_1yr,
        AVG(CAST(a.fairly_active_minutes AS FLOAT64) + CAST(a.very_active_minutes AS FLOAT64)) AS fb_mvpa_min_mean_1yr
    FROM `{CDR}.activity_summary` a
    JOIN `{WORK_DATASET}.cohort_landmarks` cl
        ON a.person_id = cl.person_id
    WHERE a.date BETWEEN DATE_SUB(cl.landmark_date, INTERVAL 365 DAY) AND cl.landmark_date
      AND a.steps IS NOT NULL
      AND a.steps BETWEEN 0 AND 100000
    GROUP BY a.person_id
    HAVING COUNT(DISTINCT a.date) >= 14
),

fitbit_hr_summary AS (
    SELECT
        h.person_id,
        COUNT(DISTINCT h.date) AS fb_hr_days_1yr,
        AVG(CASE WHEN h.zone_name = 'Out of Range' THEN CAST(h.min_heart_rate AS FLOAT64) END) AS fb_min_hr_mean_1yr,
        STDDEV_SAMP(CASE WHEN h.zone_name = 'Out of Range' THEN CAST(h.min_heart_rate AS FLOAT64) END) AS fb_min_hr_sd_1yr,
        AVG(CASE WHEN h.zone_name = 'Fat Burn'     THEN CAST(h.minute_in_zone AS FLOAT64) END) AS fb_fatburn_zone_min_1yr,
        AVG(CASE WHEN h.zone_name = 'Cardio'       THEN CAST(h.minute_in_zone AS FLOAT64) END) AS fb_cardio_zone_min_1yr,
        AVG(CASE WHEN h.zone_name = 'Peak'         THEN CAST(h.minute_in_zone AS FLOAT64) END) AS fb_peak_zone_min_1yr
    FROM `{CDR}.heart_rate_summary` h
    JOIN `{WORK_DATASET}.cohort_landmarks` cl
        ON h.person_id = cl.person_id
    WHERE h.date BETWEEN DATE_SUB(cl.landmark_date, INTERVAL 365 DAY) AND cl.landmark_date
    GROUP BY h.person_id
),

fitbit_sleep AS (
    SELECT
        s.person_id,
        COUNT(DISTINCT s.sleep_date) AS fb_sleep_days_1yr,
        AVG(CAST(s.minute_asleep AS FLOAT64)) AS fb_sleep_min_mean_1yr,
        STDDEV_SAMP(CAST(s.minute_asleep AS FLOAT64)) AS fb_sleep_min_sd_1yr,
        AVG(CAST(s.minute_in_bed AS FLOAT64)) AS fb_in_bed_min_mean_1yr,
        AVG(CAST(s.minute_to_fall_asleep AS FLOAT64)) AS fb_sleep_latency_min_1yr,
        AVG(CAST(s.minute_awake AS FLOAT64)) AS fb_awake_min_mean_1yr,
        AVG(SAFE_DIVIDE(CAST(s.minute_asleep AS FLOAT64), NULLIF(CAST(s.minute_in_bed AS FLOAT64), 0))) AS fb_sleep_efficiency_1yr,
        AVG(SAFE_DIVIDE(CAST(s.minute_deep AS FLOAT64) + CAST(s.minute_rem AS FLOAT64), NULLIF(CAST(s.minute_asleep AS FLOAT64), 0))) AS fb_restorative_sleep_pct_1yr
    FROM `{CDR}.sleep_daily_summary` s
    JOIN `{WORK_DATASET}.cohort_landmarks` cl
        ON s.person_id = cl.person_id
    WHERE s.sleep_date BETWEEN DATE_SUB(cl.landmark_date, INTERVAL 365 DAY) AND cl.landmark_date
      AND (s.is_main_sleep IS NULL OR LOWER(s.is_main_sleep) = 'true')
      AND s.minute_asleep BETWEEN 60 AND 1200
    GROUP BY s.person_id
)

SELECT
    cl.person_id,
    fa.fb_activity_days_1yr,
    fa.fb_steps_mean_1yr,
    fa.fb_steps_sd_1yr,
    fa.fb_sedentary_min_mean_1yr,
    fa.fb_mvpa_min_mean_1yr,
    fh.fb_hr_days_1yr,
    fh.fb_min_hr_mean_1yr,
    fh.fb_min_hr_sd_1yr,
    fh.fb_fatburn_zone_min_1yr,
    fh.fb_cardio_zone_min_1yr,
    fh.fb_peak_zone_min_1yr,
    -- Heart-rate-per-1000-steps autonomic efficiency ratio
    SAFE_DIVIDE(fh.fb_min_hr_mean_1yr, NULLIF(fa.fb_steps_mean_1yr / 1000.0, 0)) AS fb_hr_per_kstep_1yr,
    fs.fb_sleep_days_1yr,
    fs.fb_sleep_min_mean_1yr,
    fs.fb_sleep_min_sd_1yr,
    fs.fb_in_bed_min_mean_1yr,
    fs.fb_sleep_latency_min_1yr,
    fs.fb_awake_min_mean_1yr,
    fs.fb_sleep_efficiency_1yr,
    fs.fb_restorative_sleep_pct_1yr
FROM `{WORK_DATASET}.cohort_landmarks` cl
JOIN fitbit_activity fa
    ON cl.person_id = fa.person_id
LEFT JOIN fitbit_hr_summary fh
    ON cl.person_id = fh.person_id
LEFT JOIN fitbit_sleep fs
    ON cl.person_id = fs.person_id
ORDER BY cl.person_id;
