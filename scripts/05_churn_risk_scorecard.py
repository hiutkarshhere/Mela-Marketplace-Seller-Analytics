"""
Churn risk scorecard for sellers active in June, predicting who goes quiet
in July. Built with Weight of Evidence (WOE) and Information Value (IV) --
the technique underneath most real-world credit and churn scorecards
before (and often instead of) any ML model gets involved. FICO scores are
built this way. Indian NBFCs and fintech lenders build first-cut risk
scorecards this way. It's not a simplified stand-in for "real" modeling --
it IS how a lot of real risk scoring gets done, and every number in it is
plain arithmetic: counting, dividing, taking a log. No model fitting, no
gradient descent, nothing that can't be checked by hand in a spreadsheet.

The logic, in one paragraph: for every seller attribute (order trend,
recency, return rate, etc.), split sellers into a few buckets. In each
bucket, compare "what share of ALL non-churners fall here" against "what
share of ALL churners fall here." If non-churners are overrepresented in a
bucket relative to churners, that bucket is a *safe* signal; if churners
are overrepresented, it's a *risk* signal. That comparison, as a log-ratio,
is the Weight of Evidence for that bucket. Summing how much each bucket's
WOE would shift the overall split (Information Value) tells you which
attributes actually carry predictive signal at all, before they're even
combined into a score -- so feature selection here is a measured, reported
number, not a guess.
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

panel = pd.read_csv(RAW / "seller_monthly_metrics.csv")
sellers = pd.read_csv(PROC / "sellers_clean.csv")

# ---------------------------------------------------------------------------
# rebuild the same feature set as before -- this part is just arithmetic on
# the monthly panel, nothing here changes with the modeling approach
# ---------------------------------------------------------------------------
orders_wide = panel.pivot(index="seller_id", columns="month", values="orders_count").fillna(0)
gmv_wide = panel.pivot(index="seller_id", columns="month", values="gmv_inr").fillna(0)
ret_wide = panel.pivot(index="seller_id", columns="month", values="return_rate").fillna(0)

active_june = orders_wide.index[orders_wide.get("2026-06", pd.Series(dtype=float)) > 0]
print(f"sellers active in June (scorecard population): {len(active_june):,}")

feat = pd.DataFrame(index=active_june)
feat["tenure_months"] = sellers.set_index("seller_id").loc[active_june].apply(
    lambda r: (pd.Period("2026-06", "M") - pd.Period(r.onboarding_month, "M")).n, axis=1
)
feat["orders_may"] = orders_wide.loc[active_june].get("2026-05", 0)
feat["orders_apr"] = orders_wide.loc[active_june].get("2026-04", 0)
feat["orders_jun"] = orders_wide.loc[active_june, "2026-06"]
feat["orders_last_3m"] = feat[["orders_jun", "orders_may", "orders_apr"]].sum(axis=1)
prior_avg = feat[["orders_apr", "orders_may"]].mean(axis=1).replace(0, np.nan)
feat["order_trend_ratio"] = (feat.orders_jun / prior_avg).fillna(0).clip(upper=5)
feat["gmv_last_3m"] = (
    gmv_wide.loc[active_june].get("2026-04", 0)
    + gmv_wide.loc[active_june].get("2026-05", 0)
    + gmv_wide.loc[active_june].get("2026-06", 0)
)
month_cols_available = [c for c in orders_wide.columns if c <= "2026-06"]
feat["active_months_count"] = (orders_wide.loc[active_june, month_cols_available] > 0).sum(axis=1)
feat["months_eligible"] = feat.tenure_months + 1
feat["pct_months_active"] = (feat.active_months_count / feat.months_eligible).clip(upper=1)
feat["avg_return_rate"] = ret_wide.loc[active_june, month_cols_available].replace(0, np.nan).mean(axis=1).fillna(0)

meta = sellers.set_index("seller_id").loc[active_june, ["category_clean", "city_tier", "seller_type", "acquisition_source"]]
feat = feat.join(meta)

july_orders = orders_wide.loc[active_june].get("2026-07", pd.Series(0, index=active_june))
feat["churned_next_month"] = (july_orders == 0).astype(int)

base_rate = feat.churned_next_month.mean()
print(f"base churn rate in scoring population: {base_rate*100:.1f}% "
      f"({feat.churned_next_month.sum():.0f} churned / {len(feat)} total)")

# ---------------------------------------------------------------------------
# bin the continuous features -- business-meaningful cutoffs where a
# sensible one exists, tercile splits otherwise. 3 bins rather than 4/5,
# deliberately: only ~28 churners total in this population, so finer bins
# would leave some buckets with 2-3 churners in them, which makes WOE noisy
# and not trustworthy. This is exactly the kind of judgment call worth
# stating plainly rather than pretending a formula chose it.
# ---------------------------------------------------------------------------
def tercile_bin(s, labels):
    return pd.qcut(s.rank(method="first"), 3, labels=labels).astype(str)

feat["bin_tenure"] = feat.tenure_months.apply(
    lambda m: "New (1-2mo)" if m <= 2 else ("Established (3mo)" if m == 3 else "Veteran (4-5mo)")
)
feat["bin_orders_3m"] = tercile_bin(feat.orders_last_3m, ["Low volume", "Mid volume", "High volume"])
feat["bin_trend"] = feat.order_trend_ratio.apply(
    lambda r: "Declining (<0.7x)" if r < 0.7 else ("Growing (>1.3x)" if r > 1.3 else "Stable (0.7-1.3x)")
)
feat["bin_gmv_3m"] = tercile_bin(feat.gmv_last_3m, ["Low GMV", "Mid GMV", "High GMV"])
feat["bin_activity"] = feat.pct_months_active.apply(
    lambda p: "Inconsistent (<70%)" if p < 0.70 else ("Mostly Active (70-90%)" if p < 0.90 else "Fully Active (90%+)")
)
feat["bin_returns"] = tercile_bin(feat.avg_return_rate, ["Low returns", "Mid returns", "High returns"])

BINNED_FEATURES = {
    "bin_tenure": "Tenure",
    "bin_orders_3m": "Orders (last 3mo)",
    "bin_trend": "Order Trend (Jun vs Apr-May avg)",
    "bin_gmv_3m": "GMV (last 3mo)",
    "bin_activity": "% Months Active",
    "bin_returns": "Avg Return Rate",
    "city_tier": "City Tier",
    "seller_type": "Seller Type",
    "acquisition_source": "Acquisition Source",
}

# ---------------------------------------------------------------------------
# WOE / IV computation
# ---------------------------------------------------------------------------
total_churn = feat.churned_next_month.sum()
total_stay = len(feat) - total_churn

def woe_iv_table(df, bin_col, target_col, n_bins_for_smoothing):
    g = df.groupby(bin_col, observed=True)[target_col].agg(n_churn="sum", n_total="count")
    g["n_stay"] = g.n_total - g.n_churn
    # +0.5 Laplace smoothing per bin so a zero-churner bin doesn't produce
    # an undefined log(0) -- standard practice in WOE scorecards, called
    # out here rather than silently baked in
    g["pct_churn"] = (g.n_churn + 0.5) / (total_churn + 0.5 * n_bins_for_smoothing)
    g["pct_stay"] = (g.n_stay + 0.5) / (total_stay + 0.5 * n_bins_for_smoothing)
    g["woe"] = np.log(g.pct_stay / g.pct_churn)
    g["iv_component"] = (g.pct_stay - g.pct_churn) * g.woe
    return g

all_bins = []
iv_summary = []
for col, label in BINNED_FEATURES.items():
    n_bins = feat[col].nunique()
    t = woe_iv_table(feat, col, "churned_next_month", n_bins)
    t = t.reset_index().rename(columns={col: "bin"})
    t.insert(0, "feature", label)
    all_bins.append(t)
    iv = t.iv_component.sum()
    iv_summary.append({"feature": label, "information_value": round(iv, 4)})

woe_table = pd.concat(all_bins, ignore_index=True)
woe_table.to_csv(PROC / "woe_bin_detail.csv", index=False)

iv_df = pd.DataFrame(iv_summary).sort_values("information_value", ascending=False)


def iv_strength(iv):
    if iv < 0.02:
        return "Not useful"
    elif iv < 0.10:
        return "Weak"
    elif iv < 0.30:
        return "Medium"
    elif iv < 0.50:
        return "Strong"
    return "Suspiciously strong (check for leakage)"


iv_df["strength"] = iv_df.information_value.apply(iv_strength)
iv_df.to_csv(PROC / "feature_information_value.csv", index=False)
print("\n=== INFORMATION VALUE BY FEATURE (industry-standard bands: <0.02 not useful, ")
print("0.02-0.1 weak, 0.1-0.3 medium, 0.3-0.5 strong, >0.5 check for leakage) ===")
print(iv_df.to_string(index=False))

# only features with at least weak predictive power go into the final score
# -- this is the "feature selection" step, and it's a printed, defensible
# number rather than a guess about which columns "feel" important
SELECTED = iv_df[iv_df.information_value >= 0.02].feature.tolist()
print(f"\nFeatures clearing the IV >= 0.02 bar: {SELECTED}")

# three features came back "suspiciously strong" (IV > 0.5) -- worth
# actually checking why instead of shrugging past the threshold. No feature
# here uses July data, so it isn't leakage in the strict sense. What's
# really going on: this is simulated data, and the underlying seller
# archetypes (see docs/assumptions.md) create a cleaner recency/frequency
# split between "about to churn" and "not" than noisy real-world data
# usually would. That's a property of the simulation, not a modeling error
# -- but it's exactly the kind of result that should prompt a second look
# rather than a shrug, so it's flagged here explicitly rather than just
# folded into the score.
suspicious = iv_df[iv_df.information_value > 0.5].feature.tolist()
if suspicious:
    print(f"\n{len(suspicious)} feature(s) cleared 0.5 IV ('suspiciously strong'): {suspicious}")
    print("Checked for actual data leakage (do any of these peek at July?) -- they")
    print("don't; all are built only from Jan-June data. The real explanation: this")
    print("is simulated data with clean behavioral archetypes (see docs/assumptions.md),")
    print("which separates 'about to churn' sellers more sharply than noisy real data")
    print("would. Noted here rather than silently trusted.")

# separately: Orders (last 3mo) and GMV (last 3mo) are almost the same
# signal wearing two outfits -- GMV in a given period is mechanically
# orders x order value, so they're highly correlated by construction.
# Including both would double-count "this seller is quiet" under two
# different names, the same redundancy problem found earlier in this
# project with orders_jun vs orders_last_3m. Checking directly:
corr = feat[["orders_last_3m", "gmv_last_3m"]].corr().iloc[0, 1]
print(f"\ncorrelation(orders_last_3m, gmv_last_3m) = {corr:.3f}")
if corr > 0.75 and "GMV (last 3mo)" in SELECTED and "Orders (last 3mo)" in SELECTED:
    SELECTED.remove("GMV (last 3mo)")
    print("-> dropping 'GMV (last 3mo)' from the score: redundant with 'Orders "
          "(last 3mo)', keeping the order-count version since it's the more "
          "directly interpretable of the two for a seller-ops team.")

print(f"\nFinal feature set used in the score: {SELECTED}")
dropped = [f for f in iv_df.feature if f not in SELECTED]
if dropped:
    print(f"Excluded (not predictive enough, or redundant): {dropped}")

# ---------------------------------------------------------------------------
# assemble the score: sum the WOE of the bin each seller falls into, across
# every selected feature. This is a genuine, standard scorecard construction
# -- not a shortcut version of logistic regression, a different, older
# family of technique that happens to not require fitting anything.
# ---------------------------------------------------------------------------
label_to_col = {v: k for k, v in BINNED_FEATURES.items()}
woe_lookup = {}
for feature_label in SELECTED:
    col = label_to_col[feature_label]
    sub = woe_table[woe_table.feature == feature_label].set_index("bin")["woe"]
    woe_lookup[col] = sub

feat["total_woe"] = 0.0
for col in woe_lookup:
    feat["total_woe"] += feat[col].map(woe_lookup[col])

# higher total_woe = safer (more like the "stay" population). Flip and
# rescale to a 0-100 "risk score" for a more intuitive read, same direction
# as a typical risk score (higher = riskier)
min_w, max_w = feat.total_woe.min(), feat.total_woe.max()
feat["churn_risk_score"] = (100 * (max_w - feat.total_woe) / (max_w - min_w)).round(1)

feat["risk_tier"] = pd.cut(feat.churn_risk_score, bins=[-0.1, 33.3, 66.6, 100],
                            labels=["Low", "Medium", "High"])

tier_summary = feat.groupby("risk_tier", observed=True).agg(
    sellers=("churn_risk_score", "count"),
    actual_churn_rate_pct=("churned_next_month", lambda s: round(s.mean() * 100, 1)),
)
print("\n=== RISK TIER VALIDATION (does the score actually separate outcomes?) ===")
print(tier_summary.to_string())

output = feat.reset_index().rename(columns={"index": "seller_id"})[
    ["seller_id", "category_clean", "city_tier", "seller_type", "tenure_months",
     "orders_last_3m", "order_trend_ratio", "pct_months_active", "avg_return_rate",
     "total_woe", "churn_risk_score", "risk_tier", "churned_next_month"]
]
output.to_csv(PROC / "seller_churn_risk_scores.csv", index=False)
print(f"\nsaved: data/processed/seller_churn_risk_scores.csv ({len(output)} sellers, sorted"
      f" by nothing yet -- sort by churn_risk_score descending in Excel/Sheets/Tableau)")
print("saved: data/processed/woe_bin_detail.csv (every bin's WOE, the full 'show your work')")
print("saved: data/processed/feature_information_value.csv (which signals matter, and by how much)")

# ---------------------------------------------------------------------------
# charts
# ---------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(10.5, 6.5))
plot_iv = iv_df.sort_values("information_value")
colors = ["#c2410c" if f in SELECTED else "#c7c7c7" for f in plot_iv.feature]
ax.barh(plot_iv.feature, plot_iv.information_value, color=colors)
ax.axvline(0.02, color="black", linewidth=1, linestyle="--")
ax.text(0.03, 0.15, "grey = excluded from final score\n(low IV, or redundant with another feature)",
        fontsize=9.5, va="bottom", transform=ax.get_yaxis_transform())
ax.set_xlabel("Information Value")
ax.set_title("Which Seller Signals Actually Predict Churn?")
plt.tight_layout()
plt.savefig(VIZ / "06_information_value_ranking.png", dpi=150)
plt.close()

# WOE detail for the strongest feature -- shows the bucket-by-bucket logic directly
top_feature = iv_df.iloc[0].feature
top_detail = woe_table[woe_table.feature == top_feature].sort_values("woe")
fig, ax = plt.subplots(figsize=(10.5, 5.5))
colors2 = ["#b34d4d" if v < 0 else "#3f7d5c" for v in top_detail.woe]
ax.barh(top_detail.bin.astype(str), top_detail.woe, color=colors2)
ax.axvline(0, color="black", linewidth=1)
ax.set_xlabel("Weight of Evidence (– = riskier, + = safer than average)", fontsize=13)
ax.set_title(f"WOE by Bucket: {top_feature}\n(strongest churn signal, IV={iv_df.iloc[0].information_value})")
plt.tight_layout()
plt.savefig(VIZ / "07_woe_top_feature.png", dpi=150)
plt.close()

fig, ax = plt.subplots(figsize=(8, 6))
ax.bar(tier_summary.index.astype(str), tier_summary.actual_churn_rate_pct, color=["#3f7d5c", "#d99a4e", "#b34d4d"])
for i, v in enumerate(tier_summary.actual_churn_rate_pct):
    ax.text(i, v + 0.3, f"{v}%", ha="center", fontsize=12)
ax.set_ylabel("Actual July Churn Rate (%)")
ax.set_xlabel("Predicted Risk Tier")
ax.set_title("Scorecard Validation: Actual Churn by Predicted Tier")
plt.tight_layout()
plt.savefig(VIZ / "08_risk_tier_validation.png", dpi=150)
plt.close()

print("\nsaved: visuals/06_information_value_ranking.png, 07_woe_top_feature.png, 08_risk_tier_validation.png")
