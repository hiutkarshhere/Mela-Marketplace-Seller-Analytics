"""
Same idea as buyer-side cohort retention in the other projects, but the
cohort unit here is the seller's onboarding month, and "retained" means
"placed at least one order that month" -- a seller going quiet for a month
is a much bigger deal than a buyer skipping a month, since a quiet seller
is lost GMV with a real acquisition cost already sunk into it (KYC review,
sometimes a field agent visit).
"""

import pandas as pd
import numpy as np
import seaborn as sns
import matplotlib.pyplot as plt
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
VIZ = ROOT / "visuals"

sns.set_theme(style="white", context="talk")

panel = pd.read_csv(RAW / "seller_monthly_metrics.csv")
sellers = pd.read_csv(PROC / "sellers_clean.csv")

panel = panel.merge(sellers[["seller_id", "onboarding_month"]], on="seller_id")
panel["month_p"] = pd.PeriodIndex(panel.month, freq="M")
panel["cohort_p"] = pd.PeriodIndex(panel.onboarding_month, freq="M")
panel["month_index"] = (panel.month_p - panel.cohort_p).apply(lambda x: x.n)
panel = panel[panel.month_index >= 0]

cohort_sizes = panel.groupby("cohort_p")["seller_id"].nunique()  # activated sellers per cohort... actually
# careful: cohort here = onboarding_month among ACTIVATED sellers only (panel only has
# activated sellers, since inactive-forever sellers never appear in seller_monthly_metrics)
active_by_month = panel[panel.active_flag].groupby(["cohort_p", "month_index"])["seller_id"].nunique().unstack(fill_value=0)
retention_pct = (active_by_month.div(cohort_sizes, axis=0) * 100).round(1)

# mask months beyond what the observation window could show
last_period = pd.Period("2026-07", freq="M")
for cohort in retention_pct.index:
    max_idx = (last_period - cohort).n
    for col in retention_pct.columns:
        if col > max_idx:
            retention_pct.loc[cohort, col] = np.nan

retention_pct.to_csv(PROC / "seller_cohort_retention.csv")
print("=== ACTIVATED SELLERS PER COHORT ===")
print(cohort_sizes.to_string())
print("\n=== RETENTION % (of activated sellers placing >=1 order that month) ===")
print(retention_pct.to_string())

blended = (active_by_month.sum(axis=0) / cohort_sizes.sum() * 100).round(1)
print("\n=== BLENDED RETENTION CURVE (naive, biased -- see fix below) ===")
print(blended.to_string())

# the naive version above is wrong for month_index 4-6: only the January
# cohort has actually been observed that long, but the denominator divides
# by ALL 879 activated sellers regardless of whether their cohort has
# reached that month yet. that understates retention for later months
# pretty badly. fixing it: only count a cohort in the denominator for a
# given month_index if that cohort has actually reached it.
valid_mask = retention_pct.notna()
active_masked = active_by_month.where(valid_mask)
denom_per_month = pd.Series(
    {col: cohort_sizes[valid_mask[col]].sum() for col in retention_pct.columns}
)
blended_correct = (active_masked.sum(axis=0, skipna=True) / denom_per_month * 100).round(1)
print("\n=== BLENDED RETENTION CURVE (corrected -- only cohorts actually observed at that month) ===")
print(blended_correct.to_string())
blended_correct.to_csv(PROC / "blended_seller_retention.csv", header=["retention_pct"])

# ---- chart: heatmap ----
fig, ax = plt.subplots(figsize=(10.5, 6))
sns.heatmap(retention_pct, annot=True, fmt=".0f", cmap="Oranges", cbar_kws={"label": "% Active"},
            linewidths=0.5, ax=ax, vmin=0, vmax=100)
ax.set_xlabel("Months Since Onboarding")
ax.set_ylabel("Onboarding Cohort")
ax.set_title("Mela Seller Cohort Retention (% placing >=1 order that month)")
plt.tight_layout()
plt.savefig(VIZ / "05_seller_cohort_retention.png", dpi=150)
plt.close()

print("\nsaved: visuals/05_seller_cohort_retention.png")
print("saved: data/processed/seller_cohort_retention.csv, blended_seller_retention.csv")
