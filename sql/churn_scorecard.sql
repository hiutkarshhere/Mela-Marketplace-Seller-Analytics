-- churn_scorecard.sql
-- Feature engineering + an example WOE computation in pure SQL. The binning
-- and the final IV-based feature selection happen in Python (it's a
-- multi-step process across 9 features, and doing that as one readable SQL
-- query would be unreadable) -- but the core arithmetic underneath WOE is
-- just grouped counting and division, which SQL does natively. This query
-- shows that arithmetic directly for one feature (orders_last_3m) so the
-- logic is checkable without needing pandas at all.

WITH monthly AS (
  SELECT * FROM `YOUR_GCP_PROJECT_ID.mela_analytics.seller_monthly_metrics`
),
june_active AS (
  SELECT seller_id FROM monthly WHERE month = '2026-06' AND orders_count > 0
),
features AS (
  SELECT
    s.seller_id,
    SUM(IF(m.month IN ('2026-04', '2026-05', '2026-06'), m.orders_count, 0)) AS orders_last_3m
  FROM `YOUR_GCP_PROJECT_ID.mela_analytics.sellers` s
  JOIN june_active j ON j.seller_id = s.seller_id
  LEFT JOIN monthly m ON m.seller_id = s.seller_id AND m.month <= '2026-06'
  GROUP BY s.seller_id
),
labels AS (
  SELECT j.seller_id, IF(COALESCE(m.orders_count, 0) = 0, 1, 0) AS churned_next_month
  FROM june_active j
  LEFT JOIN monthly m ON m.seller_id = j.seller_id AND m.month = '2026-07'
),
tagged AS (
  SELECT
    f.seller_id, f.orders_last_3m, l.churned_next_month,
    NTILE(3) OVER (ORDER BY f.orders_last_3m) AS volume_tercile
  FROM features f JOIN labels l USING (seller_id)
),
totals AS (
  SELECT
    SUM(churned_next_month) AS total_churn,
    SUM(1 - churned_next_month) AS total_stay
  FROM tagged
),
by_bin AS (
  SELECT
    volume_tercile,
    SUM(churned_next_month) AS n_churn,
    SUM(1 - churned_next_month) AS n_stay
  FROM tagged
  GROUP BY volume_tercile
)
-- Weight of Evidence per bucket -- +0.5 smoothing to avoid log(0) on a
-- zero-churn bucket, same convention as the Python version
SELECT
  b.volume_tercile,
  b.n_churn,
  b.n_stay,
  ROUND((b.n_stay + 0.5) / (t.total_stay + 1.5), 4) AS pct_stay,
  ROUND((b.n_churn + 0.5) / (t.total_churn + 1.5), 4) AS pct_churn,
  ROUND(LN(((b.n_stay + 0.5) / (t.total_stay + 1.5)) / ((b.n_churn + 0.5) / (t.total_churn + 1.5))), 4) AS woe
FROM by_bin b
CROSS JOIN totals t
ORDER BY b.volume_tercile;

-- Full multi-feature WOE table, IV ranking, and final score assembly:
-- see scripts/05_churn_risk_scorecard.py. Output already computed and
-- saved to data/processed/woe_bin_detail.csv and
-- data/processed/seller_churn_risk_scores.csv if you just want the results.
