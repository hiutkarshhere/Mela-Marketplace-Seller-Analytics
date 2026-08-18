-- schema.sql
-- BigQuery Standard SQL. Same swap-the-project-ID convention as the rest
-- of this portfolio series.

CREATE SCHEMA IF NOT EXISTS `YOUR_GCP_PROJECT_ID.mela_analytics`;

CREATE OR REPLACE TABLE `YOUR_GCP_PROJECT_ID.mela_analytics.sellers` (
  seller_id            STRING NOT NULL,
  onboarding_date      DATE NOT NULL,
  onboarding_month     STRING NOT NULL,
  category_raw         STRING,   -- messy, see note below
  city_tier             STRING,
  seller_type           STRING,
  acquisition_source     STRING
);
-- category_raw has inconsistent casing/spacing/apostrophes for ~9% of rows
-- (two onboarding forms that were never reconciled). Don't group by
-- category_raw directly -- use the cleanup logic in
-- scripts/02_seller_onboarding_funnel.py (or the equivalent CASE statement
-- in a real warehouse) first. data/processed/sellers_clean.csv already has
-- this fixed if you just want the clean version.

CREATE OR REPLACE TABLE `YOUR_GCP_PROJECT_ID.mela_analytics.seller_onboarding_events` (
  seller_id        STRING NOT NULL,
  event_name       STRING NOT NULL,  -- registered | kyc_submitted | kyc_approved |
                                      -- catalog_uploaded | first_listing_live |
                                      -- first_order_received | first_payout_completed
  event_timestamp  DATE NOT NULL
);

CREATE OR REPLACE TABLE `YOUR_GCP_PROJECT_ID.mela_analytics.orders` (
  order_id          INT64 NOT NULL,
  seller_id         STRING NOT NULL,
  order_date        DATE NOT NULL,
  category          STRING,
  gmv_inr           NUMERIC,
  commission_rate   FLOAT64,
  commission_inr    NUMERIC,
  return_flag       BOOL,
  return_reason     STRING
);

CREATE OR REPLACE TABLE `YOUR_GCP_PROJECT_ID.mela_analytics.seller_monthly_metrics` (
  seller_id       STRING NOT NULL,
  month           STRING NOT NULL,  -- 'YYYY-MM'
  orders_count    INT64,
  gmv_inr         NUMERIC,
  commission_inr  NUMERIC,
  returns_count   INT64,
  return_rate     FLOAT64,
  active_flag     BOOL
);

-- bq load --source_format=CSV --skip_leading_rows=1 YOUR_GCP_PROJECT_ID:mela_analytics.sellers data/raw/sellers.csv
-- bq load --source_format=CSV --skip_leading_rows=1 YOUR_GCP_PROJECT_ID:mela_analytics.seller_onboarding_events data/raw/seller_onboarding_events.csv
-- bq load --source_format=CSV --skip_leading_rows=1 YOUR_GCP_PROJECT_ID:mela_analytics.orders data/raw/orders.csv
-- bq load --source_format=CSV --skip_leading_rows=1 YOUR_GCP_PROJECT_ID:mela_analytics.seller_monthly_metrics data/raw/seller_monthly_metrics.csv
