-- funnel.sql
-- Seller onboarding funnel + the category cleanup logic in SQL form (a CASE
-- statement doing the same normalize-then-map trick as the Python version).

-- category cleanup reference (use this CTE pattern anywhere category is grouped):
WITH category_cleanup AS (
  SELECT
    seller_id,
    CASE
      WHEN LOWER(TRIM(REPLACE(category_raw, "'", ""))) = "womens ethnic wear" THEN "Women's Ethnic Wear"
      WHEN LOWER(TRIM(REPLACE(category_raw, "'", ""))) = "womens western wear" THEN "Women's Western Wear"
      WHEN LOWER(TRIM(REPLACE(category_raw, "'", ""))) = "mens clothing" THEN "Men's Clothing"
      WHEN LOWER(TRIM(REPLACE(category_raw, "'", ""))) = "kids wear" THEN "Kids Wear"
      WHEN LOWER(TRIM(REPLACE(category_raw, "'", ""))) = "footwear" THEN "Footwear"
      WHEN LOWER(TRIM(REPLACE(category_raw, "'", ""))) = "jewellery & accessories" THEN "Jewellery & Accessories"
      WHEN LOWER(TRIM(REPLACE(category_raw, "'", ""))) = "home & kitchen" THEN "Home & Kitchen"
      WHEN LOWER(TRIM(REPLACE(category_raw, "'", ""))) = "home decor" THEN "Home Decor"
      WHEN LOWER(TRIM(REPLACE(category_raw, "'", ""))) = "beauty & personal care" THEN "Beauty & Personal Care"
      WHEN LOWER(TRIM(REPLACE(category_raw, "'", ""))) = "bags & luggage" THEN "Bags & Luggage"
      ELSE category_raw  -- flag anything that falls through for manual review
    END AS category_clean
  FROM `YOUR_GCP_PROJECT_ID.mela_analytics.sellers`
)
SELECT category_clean, COUNT(*) AS sellers FROM category_cleanup GROUP BY category_clean ORDER BY sellers DESC;

-- onboarding funnel
WITH stage_counts AS (
  SELECT event_name, COUNT(DISTINCT seller_id) AS sellers_reached
  FROM `YOUR_GCP_PROJECT_ID.mela_analytics.seller_onboarding_events`
  GROUP BY event_name
),
ordered AS (
  SELECT
    event_name, sellers_reached,
    CASE event_name
      WHEN 'registered' THEN 0 WHEN 'kyc_submitted' THEN 1 WHEN 'kyc_approved' THEN 2
      WHEN 'catalog_uploaded' THEN 3 WHEN 'first_listing_live' THEN 4
      WHEN 'first_order_received' THEN 5 WHEN 'first_payout_completed' THEN 6
    END AS stage_order
  FROM stage_counts
)
SELECT
  stage_order, event_name, sellers_reached,
  ROUND(sellers_reached / FIRST_VALUE(sellers_reached) OVER (ORDER BY stage_order) * 100, 2) AS pct_of_total,
  ROUND(sellers_reached / LAG(sellers_reached) OVER (ORDER BY stage_order) * 100, 2) AS step_conversion_pct
FROM ordered
ORDER BY stage_order;
