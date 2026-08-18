-- cohort_retention.sql
-- Seller cohort retention, matches scripts/04_seller_cohort_retention.py.
-- Note the same fix documented in the Python script: when blending
-- retention across cohorts, only include a cohort in the denominator for a
-- given month_index if that cohort has actually been observed that long --
-- otherwise later months look artificially low.

WITH cohort_base AS (
  SELECT
    seller_id,
    onboarding_month,
    PARSE_DATE('%Y-%m-%d', CONCAT(onboarding_month, '-01')) AS cohort_date
  FROM `YOUR_GCP_PROJECT_ID.mela_analytics.sellers`
),
panel AS (
  SELECT
    m.seller_id,
    m.month,
    m.active_flag,
    c.cohort_date,
    DATE_DIFF(PARSE_DATE('%Y-%m-%d', CONCAT(m.month, '-01')), c.cohort_date, MONTH) AS month_index
  FROM `YOUR_GCP_PROJECT_ID.mela_analytics.seller_monthly_metrics` m
  JOIN cohort_base c USING (seller_id)
  WHERE m.active_flag  -- panel only contains activated sellers to begin with
),
cohort_sizes AS (
  SELECT cohort_date, COUNT(DISTINCT seller_id) AS cohort_size
  FROM panel WHERE month_index = 0
  GROUP BY cohort_date
  -- NOTE: this undercounts if a seller's first active month isn't month 0
  -- for some reason -- in this dataset it always is, but worth a sanity
  -- check on real data rather than assuming
)
SELECT
  p.cohort_date,
  p.month_index,
  COUNT(DISTINCT p.seller_id) AS active_sellers,
  cs.cohort_size,
  ROUND(COUNT(DISTINCT p.seller_id) / cs.cohort_size * 100, 1) AS retention_pct
FROM panel p
JOIN cohort_sizes cs USING (cohort_date)
GROUP BY p.cohort_date, p.month_index, cs.cohort_size
ORDER BY p.cohort_date, p.month_index;
