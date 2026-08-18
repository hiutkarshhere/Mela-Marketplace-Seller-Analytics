"""
Two things happen here: the onboarding funnel (registration -> first payout),
and cleaning up the category_raw mess in sellers.csv so every later script
can just read category_clean instead of re-doing this each time.

Funnel event names are seller-onboarding-specific -- this is the supply
side of the marketplace, not a buyer signup flow, so don't expect this to
look like the funnels in the other two projects.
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
PROC.mkdir(parents=True, exist_ok=True)
VIZ.mkdir(parents=True, exist_ok=True)

sns.set_theme(style="whitegrid", context="talk")
PALETTE = ["#7c2d12", "#c2410c", "#ea580c", "#f97316", "#fb923c", "#fdba74"]

# ---------------------------------------------------------------------------
# category cleanup -- lower + strip whitespace + drop apostrophes, then map
# back to the canonical spelling. Doing it this way instead of just
# .str.title() because title-casing mangles "Women's" into "Women'S".
# ---------------------------------------------------------------------------
sellers = pd.read_csv(RAW / "sellers.csv")

CANONICAL = [
    "Women's Ethnic Wear", "Women's Western Wear", "Men's Clothing", "Kids Wear",
    "Footwear", "Jewellery & Accessories", "Home & Kitchen", "Home Decor",
    "Beauty & Personal Care", "Bags & Luggage",
]

def normalize_key(s: str) -> str:
    return s.strip().lower().replace("'", "").replace("  ", " ")

lookup = {normalize_key(c): c for c in CANONICAL}

before_unique = sellers.category_raw.nunique()
sellers["category_clean"] = sellers.category_raw.apply(lambda s: lookup.get(normalize_key(s), s))
after_unique = sellers.category_clean.nunique()
print(f"category cleanup: {before_unique} raw string variants -> {after_unique} clean categories")
unmatched = sellers.loc[~sellers.category_clean.isin(CANONICAL), "category_raw"].unique()
if len(unmatched):
    print(f"WARNING: {len(unmatched)} raw values didn't map to a known category: {list(unmatched)[:5]}")
else:
    print("all raw category strings mapped cleanly")

sellers.to_csv(PROC / "sellers_clean.csv", index=False)

# ---------------------------------------------------------------------------
# funnel
# ---------------------------------------------------------------------------
funnel = pd.read_csv(RAW / "seller_onboarding_events.csv")

STAGE_ORDER = ["registered", "kyc_submitted", "kyc_approved", "catalog_uploaded",
               "first_listing_live", "first_order_received", "first_payout_completed"]
STAGE_LABELS = {
    "registered": "Registered", "kyc_submitted": "KYC Submitted", "kyc_approved": "KYC Approved",
    "catalog_uploaded": "Catalog Uploaded", "first_listing_live": "First Listing Live",
    "first_order_received": "First Order Received", "first_payout_completed": "First Payout Completed",
}

reached = funnel.groupby("event_name")["seller_id"].nunique().reindex(STAGE_ORDER)
total = reached["registered"]

funnel_summary = pd.DataFrame({
    "stage": [STAGE_LABELS[s] for s in STAGE_ORDER],
    "sellers_reached": reached.values,
    "pct_of_total": (reached.values / total * 100).round(2),
    "step_conversion_pct": (reached.values / reached.shift(1).values * 100).round(2),
})
funnel_summary.loc[0, "step_conversion_pct"] = 100.0
funnel_summary.to_csv(PROC / "seller_onboarding_funnel.csv", index=False)
print("\n" + funnel_summary.to_string(index=False))

biggest_drop = funnel_summary.iloc[1:].sort_values("step_conversion_pct").iloc[0]
print(f"\nBiggest single drop-off: {biggest_drop.stage} ({biggest_drop.step_conversion_pct}% step conversion)")
print("Notably not KYC -- most sellers who get through onboarding paperwork still don't sell "
      "anything, because a live listing doesn't mean it gets found or bought.")

# funnel by acquisition source
funnel_src = funnel.merge(sellers[["seller_id", "acquisition_source"]], on="seller_id")
by_source = (
    funnel_src.groupby(["acquisition_source", "event_name"])["seller_id"]
    .nunique().unstack(fill_value=0).reindex(columns=STAGE_ORDER)
)
by_source_pct = (by_source.div(by_source["registered"], axis=0) * 100).round(2)
by_source_pct.to_csv(PROC / "funnel_by_acquisition_source.csv")
activation_by_source = by_source_pct["first_order_received"].sort_values(ascending=False)
print("\nActivation rate (registered -> first order) by acquisition source:")
print(activation_by_source.to_string())

# ---- chart: funnel ----
fig, ax = plt.subplots(figsize=(11, 6.5))
colors = sns.light_palette("#c2410c", n_colors=len(funnel_summary) + 1, reverse=True)[:-1]
bars = ax.barh(funnel_summary.stage[::-1], funnel_summary.pct_of_total[::-1],
                color=colors[::-1])
for bar, pct, n in zip(bars, funnel_summary.pct_of_total[::-1], funnel_summary.sellers_reached[::-1]):
    ax.text(bar.get_width() + 1.3, bar.get_y() + bar.get_height() / 2, f"{pct}%  ({n:,})",
            va="center", fontsize=10.5)
ax.set_xlim(0, 112)
ax.set_xlabel("% of Registered Sellers")
ax.set_title(f"Mela Seller Onboarding Funnel (n={total:,} registered, Jan-May 2026)")
plt.tight_layout()
plt.savefig(VIZ / "01_seller_onboarding_funnel.png", dpi=150)
plt.close()

# ---- chart: activation by acquisition source ----
fig, ax = plt.subplots(figsize=(9, 5.5))
activation_by_source.plot(kind="bar", ax=ax, color=PALETTE[1:5])
ax.set_ylabel("Registered -> First Order Rate (%)")
ax.set_xlabel("Acquisition Source")
ax.set_title("Activation Rate by How the Seller Was Acquired")
ax.set_xticklabels(ax.get_xticklabels(), rotation=20, ha="right")
for i, v in enumerate(activation_by_source.values):
    ax.text(i, v + 0.6, f"{v}%", ha="center", fontsize=10.5)
plt.tight_layout()
plt.savefig(VIZ / "02_activation_by_source.png", dpi=150)
plt.close()

print("\nsaved: visuals/01_seller_onboarding_funnel.png, visuals/02_activation_by_source.png")
print("saved: data/processed/sellers_clean.csv, seller_onboarding_funnel.csv, funnel_by_acquisition_source.csv")
