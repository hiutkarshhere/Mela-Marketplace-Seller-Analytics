"""
Generates data for Mela -- a fictional social-commerce seller marketplace,
modeled on the Meesho/Flipkart-seller category (small resellers and small
wholesalers selling fashion/lifestyle goods, heavy Tier 2/3 presence, field
agents doing on-ground seller onboarding -- these are real, well-documented
patterns in Indian social commerce, not invented specifics).

Sticking to the standard PA toolkit for the rest of this project: pandas/
numpy/seaborn for analysis, SQL for the same logic in BigQuery, and a plain
logistic regression (not an ensemble model) for the churn piece -- that's
well within what a strong Product/Business Analyst is expected to know,
not a full DS pipeline.

Outputs:
  sellers.csv                    - seller master (2,400 sellers, onboarded Jan-May)
  seller_onboarding_events.csv   - funnel event log, registration -> first payout
  orders.csv                     - order-level transactions, Jan-Jul
  seller_monthly_metrics.csv     - full-population seller x month panel
"""

import numpy as np
import pandas as pd
from pathlib import Path
from datetime import datetime, timedelta

rng = np.random.default_rng(19)

OUT = Path(__file__).resolve().parent.parent / "data" / "raw"
OUT.mkdir(parents=True, exist_ok=True)

SIM_START = datetime(2026, 1, 1)
SIM_END = datetime(2026, 7, 31)
ONBOARDING_MONTHS = [datetime(2026, m, 1) for m in range(1, 6)]  # Jan-May
MONTHLY_ONBOARDING = [520, 480, 510, 470, 420]  # sums to 2,400 -- slight taper, not a clean ramp

CATEGORIES = [
    "Women's Ethnic Wear", "Women's Western Wear", "Men's Clothing", "Kids Wear",
    "Footwear", "Jewellery & Accessories", "Home & Kitchen", "Home Decor",
    "Beauty & Personal Care", "Bags & Luggage",
]
CATEGORY_WEIGHTS = [0.19, 0.13, 0.12, 0.09, 0.10, 0.09, 0.08, 0.06, 0.08, 0.06]

CITY_TIER_WEIGHTS = {"Tier 1": 0.20, "Tier 2": 0.45, "Tier 3": 0.35}  # Meesho-style skew

SELLER_TYPES = ["Individual Reseller", "Small Wholesaler", "Manufacturer/Brand"]
SELLER_TYPE_WEIGHTS = [0.68, 0.24, 0.08]

ACQ_SOURCES = ["Field Agent Onboarding", "Organic App Signup", "Seller Referral", "Marketplace Ads"]
ACQ_WEIGHTS = [0.38, 0.30, 0.20, 0.12]

# ---------------------------------------------------------------------------
# 1. SELLERS -- deliberately messy category field (merge-of-two-systems mess)
# ---------------------------------------------------------------------------
seller_rows = []
sid = 30000
for month_start, n in zip(ONBOARDING_MONTHS, MONTHLY_ONBOARDING):
    days_in_month = 28 if month_start.month == 2 else 30
    offsets = rng.integers(0, days_in_month, size=n)
    for off in offsets:
        cat = rng.choice(CATEGORIES, p=CATEGORY_WEIGHTS)
        # ~9% of records have a messy category label -- simulates two
        # onboarding forms (old web form vs new app form) never having been
        # reconciled. caught and standardized in script 02.
        if rng.random() < 0.09:
            variant = rng.choice(["lower", "upper", "trailing_space", "no_apostrophe"])
            if variant == "lower":
                cat_raw = cat.lower()
            elif variant == "upper":
                cat_raw = cat.upper()
            elif variant == "trailing_space":
                cat_raw = cat + "  "
            else:
                cat_raw = cat.replace("'", "")
        else:
            cat_raw = cat

        tier = rng.choice(list(CITY_TIER_WEIGHTS), p=list(CITY_TIER_WEIGHTS.values()))
        seller_rows.append({
            "seller_id": f"SEL{sid}",
            "onboarding_date": (month_start + timedelta(days=int(off))).date(),
            "onboarding_month": month_start.strftime("%Y-%m"),
            "category_raw": cat_raw,
            "category_clean": cat,  # kept here for generator's own bookkeeping only
            "city_tier": tier,
            "seller_type": rng.choice(SELLER_TYPES, p=SELLER_TYPE_WEIGHTS),
            "acquisition_source": rng.choice(ACQ_SOURCES, p=ACQ_WEIGHTS),
        })
        sid += 1

sellers = pd.DataFrame(seller_rows)
sellers_public = sellers.drop(columns=["category_clean"])  # ship the messy version

# ---------------------------------------------------------------------------
# 2. ONBOARDING FUNNEL
# ---------------------------------------------------------------------------
STAGE_RATES = {
    "kyc_submitted": 0.85,
    "kyc_approved": 0.90,
    "catalog_uploaded": 0.82,
    "first_listing_live": 0.94,
    "first_order_received": 0.55,   # the real bottleneck -- listing live != getting discovered
    "first_payout_completed": 0.96,
}
# field-agent-onboarded sellers get hands-on setup help and convert noticeably
# better; ad-acquired sellers are colder leads and lag, especially at the
# "first order" stage where hand-holding doesn't help much anyway
ACQ_MODIFIER = {
    "Field Agent Onboarding": 0.05,
    "Seller Referral": 0.03,
    "Organic App Signup": 0.0,
    "Marketplace Ads": -0.06,
}

funnel_rows = []
for _, row in sellers.iterrows():
    sel = row.seller_id
    t = row.onboarding_date
    mod = ACQ_MODIFIER[row.acquisition_source]
    funnel_rows.append({"seller_id": sel, "event_name": "registered", "event_timestamp": t})
    still_going = True
    cursor = pd.Timestamp(t)
    for stage, base_p in STAGE_RATES.items():
        if not still_going:
            break
        p = min(max(base_p + mod, 0.05), 0.99)
        if rng.random() < p:
            delay_days = rng.exponential(scale=2.5 if stage != "first_order_received" else 9)
            cursor = cursor + timedelta(days=float(delay_days))
            funnel_rows.append({"seller_id": sel, "event_name": stage, "event_timestamp": cursor.date()})
        else:
            still_going = False

funnel = pd.DataFrame(funnel_rows)
activated_sellers = sorted(funnel.loc[funnel.event_name == "first_order_received", "seller_id"].unique())

# ---------------------------------------------------------------------------
# 3. SELLER BEHAVIORAL ARCHETYPES (drives both orders.csv and the panel)
# ---------------------------------------------------------------------------
ARCHETYPES = ["consistent", "growing", "declining", "sporadic", "one_time"]
ARCHETYPE_WEIGHTS = [0.40, 0.12, 0.18, 0.20, 0.10]
archetype_map = pd.Series(
    rng.choice(ARCHETYPES, size=len(activated_sellers), p=ARCHETYPE_WEIGHTS),
    index=list(activated_sellers),
)

CATEGORY_RETURN_RATE = {
    "Women's Ethnic Wear": 0.22, "Women's Western Wear": 0.24, "Men's Clothing": 0.14,
    "Kids Wear": 0.16, "Footwear": 0.19, "Jewellery & Accessories": 0.06,
    "Home & Kitchen": 0.08, "Home Decor": 0.07, "Beauty & Personal Care": 0.05,
    "Bags & Luggage": 0.10,
}
CATEGORY_COMMISSION_RATE = {
    "Women's Ethnic Wear": 0.14, "Women's Western Wear": 0.14, "Men's Clothing": 0.13,
    "Kids Wear": 0.13, "Footwear": 0.15, "Jewellery & Accessories": 0.18,
    "Home & Kitchen": 0.11, "Home Decor": 0.12, "Beauty & Personal Care": 0.16,
    "Bags & Luggage": 0.12,
}
CATEGORY_AOV = {
    "Women's Ethnic Wear": 620, "Women's Western Wear": 540, "Men's Clothing": 580,
    "Kids Wear": 410, "Footwear": 690, "Jewellery & Accessories": 350,
    "Home & Kitchen": 480, "Home Decor": 520, "Beauty & Personal Care": 320,
    "Bags & Luggage": 610,
}

order_rows = []
panel_rows = []
oid = 900000
seller_cat = sellers.set_index("seller_id")["category_clean"].to_dict()
first_order_date = funnel[funnel.event_name == "first_order_received"].set_index("seller_id")["event_timestamp"]

for sel in activated_sellers:
    arche = archetype_map[sel]
    cat = seller_cat[sel]
    aov = CATEGORY_AOV[cat]
    ret_rate = CATEGORY_RETURN_RATE[cat]
    comm_rate = CATEGORY_COMMISSION_RATE[cat]

    start = pd.Timestamp(first_order_date[sel]).replace(day=1)
    months = pd.date_range(start, SIM_END, freq="MS")

    base_lambda = {"consistent": 14, "growing": 9, "declining": 22, "sporadic": 11, "one_time": 18}[arche]

    for i, m in enumerate(months):
        if arche == "one_time" and i >= 1:
            lam = 0
        elif arche == "growing":
            lam = base_lambda * (1.16 ** i)
        elif arche == "declining":
            lam = max(base_lambda * (0.68 ** i), 0)
        elif arche == "sporadic":
            lam = base_lambda if rng.random() < 0.55 else base_lambda * 0.15
        else:
            lam = base_lambda * rng.uniform(0.85, 1.15)

        n_orders = int(rng.poisson(max(lam, 0.01))) if lam > 0 else 0
        gmv_month = 0.0
        comm_month = 0.0
        returns_month = 0

        for _ in range(n_orders):
            day_offset = int(rng.integers(0, 28))
            order_date = (m + timedelta(days=day_offset)).date()
            order_gmv = round(float(np.clip(rng.lognormal(np.log(aov), 0.35), 80, 15000)), 2)
            order_comm = round(order_gmv * comm_rate, 2)
            is_return = rng.random() < ret_rate
            order_rows.append({
                "order_id": oid, "seller_id": sel, "order_date": order_date,
                "category": cat, "gmv_inr": order_gmv, "commission_rate": comm_rate,
                "commission_inr": order_comm, "return_flag": is_return,
                "return_reason": (rng.choice(["Size/Fit Issue", "Quality Not as Expected",
                                               "Wrong Item Delivered", "Changed Mind", "Damaged in Transit"],
                                              p=[0.38, 0.24, 0.12, 0.16, 0.10]) if is_return else None),
            })
            gmv_month += order_gmv
            comm_month += order_comm
            returns_month += int(is_return)
            oid += 1

        panel_rows.append({
            "seller_id": sel, "month": m.strftime("%Y-%m"),
            "orders_count": n_orders, "gmv_inr": round(gmv_month, 2),
            "commission_inr": round(comm_month, 2), "returns_count": returns_month,
            "return_rate": round(returns_month / n_orders, 3) if n_orders else 0.0,
            "active_flag": n_orders > 0,
        })

orders = pd.DataFrame(order_rows)
panel = pd.DataFrame(panel_rows)

# ---------------------------------------------------------------------------
# WRITE
# ---------------------------------------------------------------------------
sellers_public.to_csv(OUT / "sellers.csv", index=False)
funnel.to_csv(OUT / "seller_onboarding_events.csv", index=False)
orders.to_csv(OUT / "orders.csv", index=False)
panel.to_csv(OUT / "seller_monthly_metrics.csv", index=False)

print(f"sellers: {len(sellers):,}  (activated: {len(activated_sellers):,})")
print(f"seller_onboarding_events: {len(funnel):,} rows")
print(f"orders: {len(orders):,} rows")
print(f"seller_monthly_metrics: {len(panel):,} rows")
print(f"total GMV generated: Rs {orders.gmv_inr.sum():,.0f}")
print(f"category_raw values needing cleanup: {sellers_public.category_raw.nunique()} distinct strings "
      f"for {sellers_public.category_raw.str.strip().str.lower().nunique()} actual categories")
