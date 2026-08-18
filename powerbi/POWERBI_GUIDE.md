# Power BI Setup

Same pattern as the rest of this series -- this is the model + DAX to paste
into Power BI Desktop, not a pre-built .pbix (can't be authored outside the
actual app).

## Get Data
Import from `data/processed/` rather than `data/raw/` this time -- the
category field is messy in the raw sellers table, and `sellers_clean.csv`
already has it fixed. Import:
- `sellers_clean.csv`
- `seller_monthly_metrics.csv` (from `data/raw/` -- this one's fine as-is)
- `orders.csv` (from `data/raw/`)
- `seller_churn_risk_scores.csv`

## Model
```
sellers_clean (seller_id) ─── 1:M ─── seller_monthly_metrics (seller_id)
sellers_clean (seller_id) ─── 1:M ─── orders (seller_id)
sellers_clean (seller_id) ─── 1:1 ─── seller_churn_risk_scores (seller_id)
```

## DAX Measures

```dax
Total GMV = SUM(orders[gmv_inr])
Total Commission = SUM(orders[commission_inr])
Return Rate % = DIVIDE(COUNTROWS(FILTER(orders, orders[return_flag] = TRUE())), COUNTROWS(orders), 0) * 100

Active Sellers = CALCULATE(DISTINCTCOUNT(seller_monthly_metrics[seller_id]), seller_monthly_metrics[active_flag] = TRUE())

Activation Rate % =
VAR Registered = DISTINCTCOUNT(sellers_clean[seller_id])
VAR Activated = CALCULATE(DISTINCTCOUNT(orders[seller_id]))
RETURN DIVIDE(Activated, Registered, 0) * 100

High Risk Sellers = CALCULATE(COUNTROWS(seller_churn_risk_scores), seller_churn_risk_scores[risk_tier] = "High")

Avg Churn Risk Score = AVERAGE(seller_churn_risk_scores[churn_risk_score])
```

## Pages
1. **Marketplace Overview** — GMV trend, Active Sellers trend, Return Rate card
2. **Onboarding Funnel** — funnel visual on `seller_onboarding_events` (import that raw table too if you want this page), split by acquisition source
3. **Category Economics** — bar chart of GMV vs. return rate by category (import `category_economics.csv` from `data/processed/` directly — easiest way to reproduce this without re-deriving it in DAX)
4. **Churn Risk Scorecard** — table of `seller_churn_risk_scores.csv` sorted by `churn_risk_score` descending, conditional formatting on `risk_tier`, with a card showing count of High-risk sellers. This page is the one meant to actually be *used*, not just looked at — a retention team would work directly off this table. If you want to show *why* a seller scored the way they did, import `woe_bin_detail.csv` too and add a small table showing which bucket each top feature falls into.

## Also Worth Just Opening in Excel/Google Sheets
`seller_churn_risk_scores.csv`, `category_economics.csv`, and
`woe_bin_detail.csv` are flat, clean, and genuinely useful to sort/filter/
pivot on their own without building a full dashboard first —
`woe_bin_detail.csv` in particular is worth a look since it's the entire
scorecard's "show your work," bucket by bucket.

## Note on the .pbix
Build it here, then drop the `.pbix` in this folder and add a screenshot or
two to the main README before pushing — same as the rest of this series.
