-- gmv_decomposition.sql
-- New vs existing seller GMV split + category economics, matches
-- scripts/03_gmv_growth_decomposition.py

WITH orders_tagged AS (
  SELECT
    o.*,
    FORMAT_DATE('%Y-%m', o.order_date) AS order_month,
    s.onboarding_month,
    (FORMAT_DATE('%Y-%m', o.order_date) = s.onboarding_month) AS is_new_seller_this_month
  FROM `YOUR_GCP_PROJECT_ID.mela_analytics.orders` o
  JOIN `YOUR_GCP_PROJECT_ID.mela_analytics.sellers` s USING (seller_id)
)
SELECT
  order_month,
  ROUND(SUM(IF(is_new_seller_this_month, gmv_inr, 0)), 0) AS new_seller_gmv,
  ROUND(SUM(IF(NOT is_new_seller_this_month, gmv_inr, 0)), 0) AS existing_seller_gmv,
  ROUND(SUM(gmv_inr), 0) AS total_gmv,
  ROUND(SUM(IF(is_new_seller_this_month, gmv_inr, 0)) / SUM(gmv_inr) * 100, 1) AS new_seller_share_pct
FROM orders_tagged
GROUP BY order_month
ORDER BY order_month;

-- category economics
SELECT
  category,
  COUNT(*) AS orders,
  ROUND(SUM(gmv_inr), 0) AS gmv,
  ROUND(SUM(commission_inr), 0) AS commission,
  COUNTIF(return_flag) AS returns,
  ROUND(COUNTIF(return_flag) / COUNT(*) * 100, 1) AS return_rate_pct,
  ROUND(SUM(IF(return_flag, commission_inr, 0)), 0) AS commission_at_risk_from_returns
FROM `YOUR_GCP_PROJECT_ID.mela_analytics.orders`
GROUP BY category
ORDER BY gmv DESC;
