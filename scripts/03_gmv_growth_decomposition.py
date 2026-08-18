"""
Three things a marketplace PM/analyst actually gets asked constantly:
  1. Is GMV growth coming from new sellers or existing sellers selling more?
  2. Which categories make money after accounting for returns?
  3. Is take rate (commission %) trending the way finance expects?

Return rate matters more here than in a typical e-comm project because
resale fashion marketplaces in India run notoriously high return rates --
this isn't a minor line item, it's often the single biggest margin drag,
so it gets its own section rather than a footnote.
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

sns.set_theme(style="whitegrid", context="talk")

orders = pd.read_csv(RAW / "orders.csv", parse_dates=["order_date"])
sellers = pd.read_csv(PROC / "sellers_clean.csv")  # already category-cleaned by script 02

orders["order_month"] = orders.order_date.dt.to_period("M").astype(str)
orders = orders.merge(sellers[["seller_id", "onboarding_month"]], on="seller_id")

# ---------------------------------------------------------------------------
# 1. new vs existing seller GMV split
# ---------------------------------------------------------------------------
orders["is_new_seller_this_month"] = orders.order_month == orders.onboarding_month

monthly_gmv = orders.groupby(["order_month", "is_new_seller_this_month"])["gmv_inr"].sum().unstack(fill_value=0)
monthly_gmv.columns = ["existing_seller_gmv", "new_seller_gmv"]
monthly_gmv["total_gmv"] = monthly_gmv.sum(axis=1)
monthly_gmv["new_seller_share_pct"] = (monthly_gmv.new_seller_gmv / monthly_gmv.total_gmv * 100).round(1)
monthly_gmv["mom_growth_pct"] = (monthly_gmv.total_gmv.pct_change() * 100).round(1)
monthly_gmv.to_csv(PROC / "monthly_gmv_decomposition.csv")
print("=== MONTHLY GMV: NEW vs EXISTING SELLER SPLIT ===")
print(monthly_gmv.round(0).to_string())

# ---------------------------------------------------------------------------
# 2. category economics: GMV, return rate, effective take (commission net of
#    processing cost implied by returns -- returns don't earn commission and
#    cost fulfillment, so a high-GMV, high-return category can be a worse
#    category than a lower-GMV, low-return one)
# ---------------------------------------------------------------------------
cat_econ = orders.groupby("category").agg(
    orders=("order_id", "count"),
    gmv=("gmv_inr", "sum"),
    commission=("commission_inr", "sum"),
    returns=("return_flag", "sum"),
).round(1)
cat_econ["return_rate_pct"] = (cat_econ.returns / cat_econ.orders * 100).round(1)
cat_econ["avg_commission_rate_pct"] = (cat_econ.commission / cat_econ.gmv * 100).round(1)
# commission lost to returns: commission earned on orders that later got returned
returned_orders = orders[orders.return_flag]
comm_lost = returned_orders.groupby("category")["commission_inr"].sum()
cat_econ["commission_at_risk_from_returns"] = comm_lost.reindex(cat_econ.index).fillna(0).round(0)
cat_econ = cat_econ.sort_values("gmv", ascending=False)
cat_econ.to_csv(PROC / "category_economics.csv")
print("\n=== CATEGORY ECONOMICS ===")
print(cat_econ.to_string())

worst_return = cat_econ.sort_values("return_rate_pct", ascending=False).iloc[0]
print(f"\nHighest return rate: {cat_econ.sort_values('return_rate_pct', ascending=False).index[0]} "
      f"at {worst_return.return_rate_pct}% -- about "
      f"{worst_return.return_rate_pct / cat_econ.return_rate_pct.min():.1f}x the lowest-return category")

# ---------------------------------------------------------------------------
# 3. return reasons -- what's actually driving the returns, not just how many
# ---------------------------------------------------------------------------
reason_counts = returned_orders.return_reason.value_counts()
reason_pct = (reason_counts / reason_counts.sum() * 100).round(1)
reason_pct.to_csv(PROC / "return_reason_breakdown.csv", header=["pct_of_returns"])
print("\n=== RETURN REASON BREAKDOWN ===")
print(reason_pct.to_string())

# ---------------------------------------------------------------------------
# charts
# ---------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(11, 6.5))
x = np.arange(len(monthly_gmv))
ax.bar(x, monthly_gmv.existing_seller_gmv / 1e5, label="Existing Sellers", color="#c2410c")
ax.bar(x, monthly_gmv.new_seller_gmv / 1e5, bottom=monthly_gmv.existing_seller_gmv / 1e5,
       label="New Sellers (onboarded that month)", color="#fdba74")
ax.set_xticks(x)
ax.set_xticklabels(monthly_gmv.index, rotation=20)
ax.set_ylabel("GMV (Rs Lakh)")
ax.set_title("Monthly GMV: New vs Existing Seller Contribution")
ax.legend()
plt.tight_layout()
plt.savefig(VIZ / "03_gmv_new_vs_existing.png", dpi=150)
plt.close()

fig, ax = plt.subplots(figsize=(11, 6.5))
plot_df = cat_econ.reset_index().sort_values("return_rate_pct")
colors = sns.light_palette("#c2410c", n_colors=len(plot_df) + 2)[2:]
ax.barh(plot_df.category, plot_df.return_rate_pct, color=colors)
for i, (v, gmv) in enumerate(zip(plot_df.return_rate_pct, plot_df.gmv)):
    ax.text(v + 0.4, i, f"{v}%", va="center", fontsize=10)
ax.set_xlabel("Return Rate (%)")
ax.set_title("Return Rate by Category")
plt.tight_layout()
plt.savefig(VIZ / "04_return_rate_by_category.png", dpi=150)
plt.close()

print("\nsaved: visuals/03_gmv_new_vs_existing.png, visuals/04_return_rate_by_category.png")
print("saved: data/processed/monthly_gmv_decomposition.csv, category_economics.csv, return_reason_breakdown.csv")
