# Mela — Seller Marketplace Analytics & Churn Prediction

**Project 4 of 5.** The first three projects in this series all look at the
demand side (buyer funnels, buyer retention). This one flips to the supply
side — seller onboarding, GMV composition, category economics, and a churn
risk model — because a marketplace like Meesho or Flipkart Marketplace has
a whole second business problem that buyer-side analytics never touches:
sellers *are* the inventory, and losing one costs more than losing a
session.

Stack: **Python (pandas, numpy, seaborn) → SQL (BigQuery) → Weight of
Evidence / Information Value scorecard for the churn piece → Power BI.**
The churn section deliberately isn't a fitted ML model — it's a WOE/IV
scorecard, the same technique underneath most real-world credit and churn
risk scores (FICO-style scores are built this way). Every number in it is
plain arithmetic — binning, counting, a log-ratio — fully checkable by
hand, and feature selection happens via a reported, inspectable number
(Information Value) instead of a black-box importance score. It's what a
Product/Business Analyst is expected to be able to build and defend, not a
simplified stand-in for "real" modeling.

> Same note as the rest of this series: Mela is a fictional marketplace
> (modeled on the Meesho/Flipkart-seller category, not either specifically),
> and the dataset is a documented simulation. Full parameter list in
> [`docs/assumptions.md`](docs/assumptions.md), business framing in
> [`docs/product_thinking.md`](docs/product_thinking.md).

### If you want to explore this yourself
Every file in `data/processed/` is a flat, clean CSV built to be opened
directly — drag `seller_churn_risk_scores.csv` or `category_economics.csv`
into **Tableau Public**, **Google Sheets**, or **Excel** and start
pivoting/filtering without needing to run any code first. That's genuinely
the fastest way to build intuition for what's in here before touching the
scripts.

---

## The Business Problem

Mela's GMV growth so far has been driven almost entirely by continuously
onboarding new sellers, not by existing sellers scaling up — which is fine
until onboarding volume plateaus. At the same time, nobody has a clear,
data-backed answer for which currently-active sellers are quietly about to
go inactive, so retention effort (calls, catalog help, incentives) is spread
evenly rather than targeted. This project builds both halves of that
picture.

---

## Dataset

| Table | Rows | What it is |
|---|---|---|
| `sellers.csv` | 2,400 | Seller master, onboarded Jan–May 2026 (category field is intentionally messy — see below) |
| `seller_onboarding_events.csv` | 11,344 | Onboarding funnel event log, registration → first payout |
| `orders.csv` | ~43,800 | Order-level transactions, Jan–Jul 2026 |
| `seller_monthly_metrics.csv` | ~3,970 | Full-population seller × month panel |

---

## 1. Seller Onboarding Funnel

`scripts/02_seller_onboarding_funnel.py` · `sql/funnel.sql`

Before anything else, this script cleans up `category_raw` — about 9% of
seller records have inconsistent category casing/spacing/apostrophes from
two onboarding forms that were never reconciled (`"womens ethnic wear"`,
`"WOMEN'S ETHNIC WEAR  "`, `"Women Ethnic Wear"` all needed to map to the
same canonical value). Documented in full in `docs/assumptions.md`.

![Onboarding Funnel](visuals/01_seller_onboarding_funnel.png)

| Stage | Sellers | % of Registered | Step Conversion |
|---|---:|---:|---:|
| Registered | 2,400 | 100.0% | — |
| KYC Submitted | 2,088 | 87.0% | 87.0% |
| KYC Approved | 1,926 | 80.3% | 92.2% |
| Catalog Uploaded | 1,628 | 67.8% | 84.5% |
| First Listing Live | 1,561 | 65.0% | 95.9% |
| **First Order Received** | **879** | **36.6%** | **56.3%** |
| First Payout Completed | 862 | 35.9% | 98.1% |

The expected story going in was that KYC would be the bottleneck (it
usually is, in fintech-adjacent onboarding). It isn't — KYC clears at over
80%. **The real bottleneck is getting from a live listing to an actual
first order** — more than half of sellers who successfully list a product
never sell one. That's a discovery/catalog-quality problem, not an
onboarding-friction problem, and it needs a completely different fix.

![Activation by Source](visuals/02_activation_by_source.png)

Field-agent-onboarded sellers activate at **44.2%**, more than double the
**18.4%** for marketplace-ads-acquired sellers — hands-on setup help during
onboarding clearly matters more than the paperwork itself does.

---

## 2. GMV Growth Decomposition & Category Economics

`scripts/03_gmv_growth_decomposition.py` · `sql/gmv_decomposition.sql`

![GMV New vs Existing](visuals/03_gmv_new_vs_existing.png)

| Month | New Seller Share of GMV | MoM Growth |
|---|---:|---:|
| Jan | 100.0% | — |
| Feb | 23.9% | +170.3% |
| Mar | 22.8% | +77.2% |
| Apr | 16.4% | +30.4% |
| May | 11.4% | +19.4% |
| Jun | 0.0% | +8.7% |
| Jul | 0.0% | **−7.6%** |

New-seller share of GMV fell steadily toward zero as onboarding tapered and
existing sellers scaled up — which reads as healthy growth maturing, right
up until **July's total GMV actually drops 7.6% month-over-month**, the
first negative month in the dataset. With no new-seller cohort left to
offset it, existing-seller softness now shows up directly in the top line.
This is the exact problem the churn scorecard at the end of this README
exists to get ahead of.

![Return Rate by Category](visuals/04_return_rate_by_category.png)

| Category | GMV (₹) | Return Rate | Commission at Risk from Returns |
|---|---:|---:|---:|
| Women's Ethnic Wear | 61.7 lakh | 21.2% | ₹1.85 lakh |
| Footwear | 37.3 lakh | 19.6% | ₹1.11 lakh |
| **Women's Western Wear** | 31.5 lakh | **23.0%** | ₹1.01 lakh |
| Men's Clothing | 33.3 lakh | 14.0% | ₹0.60 lakh |
| Beauty & Personal Care | 10.7 lakh | 5.1% | ₹0.09 lakh |

Women's Western Wear has the highest return rate in the catalog at 23.0% —
about 4.5x the lowest-return category (Beauty & Personal Care, 5.1%). Return
reasons skew heavily toward **Size/Fit Issue (38.1% of all returns)**,
consistent with a well-known, widely reported pain point in Indian fashion
resale — this isn't a made-up number, it's the same failure mode the
category is known for industry-wide.

---

## 3. Seller Cohort Retention

`scripts/04_seller_cohort_retention.py` · `sql/cohort_retention.sql`

![Cohort Retention](visuals/05_seller_cohort_retention.png)

Worth walking through honestly because the first version of this analysis
was wrong: the initial blended retention curve divided active sellers each
month by the total activated seller count across *all* cohorts, without
checking whether every cohort had actually been observed that many months
yet. Since only the January cohort has reached month 6, that produced a
curve that looked like retention was collapsing to ~20% by month 6 — which
directly contradicted the by-cohort matrix, where every row holds steady in
the high 80s/low 90s the whole time. Fixed by only counting a cohort in the
denominator once it's old enough to have actually reached that month
(full detail in `docs/assumptions.md`).

**Corrected blended retention curve:**

| Months Since Onboarding | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|---:|
| % Active | 43.2% | 92.7% | 89.4% | 89.2% | 88.9% | 87.3% | 89.4% |

Once a seller survives to month 1, retention is remarkably stable — it
doesn't decay the way buyer retention typically does in the other projects
in this series. Month 0 being lower (43.2%) is the same partial-month
effect seen elsewhere in this portfolio (activation happens mid-month, so
month 0 is a shorter observation window, not a real drop).

---

## 4. Churn Risk Scorecard (Weight of Evidence / Information Value)

`scripts/05_churn_risk_scorecard.py` · `sql/churn_scorecard.sql`

Predicts, for the 784 sellers active in June, who places **zero** orders in
July — using WOE/IV instead of a fitted model. The logic in one paragraph:
for every seller attribute (recent order volume, activity consistency,
return rate, etc.), split sellers into a few buckets. In each bucket,
compare what share of *all non-churners* falls there against what share of
*all churners* falls there. If non-churners are overrepresented, that
bucket is a safe signal; if churners are overrepresented, it's a risk
signal — and that comparison, as a log-ratio, is the Weight of Evidence for
the bucket. Summing how much each bucket would shift the overall churn/stay
split (Information Value) tells you which attributes carry real signal
*before* they're combined into anything, so feature selection is a
reported number, not a guess.

![Information Value Ranking](visuals/06_information_value_ranking.png)

| Feature | Information Value | Strength |
|---|---:|---|
| Orders (last 3mo) | 1.5241 | Suspiciously strong |
| GMV (last 3mo) | 0.5298 | Suspiciously strong (dropped — see below) |
| Order Trend (Jun vs Apr-May avg) | 0.2160 | Medium |
| % Months Active | 0.2152 | Medium |
| Tenure | 0.2034 | Medium |
| City Tier | 0.0890 | Weak |
| Acquisition Source | 0.0478 | Weak |
| Seller Type | 0.0190 | Not useful (excluded) |
| Avg Return Rate | 0.0101 | Not useful (excluded) |

Two things worth being direct about rather than quietly passing through:

**Two features cleared 0.5 IV — the band that conventionally means "check
for leakage."** So that check actually got done: neither uses July data,
both are built strictly from Jan–June behavior, so it isn't leakage in the
strict sense. The real explanation is that this is simulated data with
clean behavioral archetypes (see `docs/assumptions.md`), which separates
about-to-churn sellers more sharply than noisy real production data usually
would. An unusually clean result is a reason to look closer, not a reason
to feel good about the number — same principle either way.

**GMV (last 3mo) was dropped from the final score despite its high IV**,
because it's mechanically almost the same signal as Orders (last 3mo) —
GMV in a period is roughly orders × order value, and the two came back
**0.875 correlated**. Including both would double-count "this seller went
quiet" under two different names — the same category of mistake, and the
same fix, as the `orders_jun`/`orders_last_3m` redundancy caught earlier in
this same script.

![WOE Detail](visuals/07_woe_top_feature.png)

The strongest surviving signal, bucket by bucket: sellers in the bottom
tercile of trailing 3-month order volume carry a WOE of **−0.92** (riskier
than average), while the top tercile carries **+3.01** (much safer) — a
large, unambiguous split, and the single biggest lever in the score.

**Final score** = sum of the WOE of each seller's bucket, across every
feature that cleared the bar (Orders last 3mo, Order Trend, % Months
Active, Tenure, City Tier, Acquisition Source), rescaled to a 0–100 risk
score. Validated against what actually happened in July:

![Risk Tier Validation](visuals/08_risk_tier_validation.png)

| Risk Tier | Sellers | Actual July Churn Rate |
|---|---:|---:|
| Low | 246 | **0.0%** |
| Medium | 317 | 2.2% |
| **High** | **221** | **9.5%** |

Clean monotonic separation — Low-tier sellers didn't churn at all in the
observed period, while High-tier sellers churned at 9.5%. That's enough to
justify concentrating retention effort on the 221 High-risk sellers instead
of spreading it evenly across all 784.

**`data/processed/seller_churn_risk_scores.csv`** has every eligible seller
scored — open this directly in Excel/Sheets/Tableau and sort by
`churn_risk_score`. **`data/processed/woe_bin_detail.csv`** has the entire
scorecard's "show your work" — every bucket, every WOE value — genuinely
worth opening to see exactly how the score is built, bucket by bucket, with
nothing hidden in a fitted coefficient.

---

## Repo Structure

```
Mela-Marketplace-Seller-Analytics/
├── README.md
├── requirements.txt
├── data/
│   ├── raw/
│   └── processed/          <- start here if you just want to explore
├── scripts/
│   ├── 01_generate_data.py
│   ├── 02_seller_onboarding_funnel.py
│   ├── 03_gmv_growth_decomposition.py
│   ├── 04_seller_cohort_retention.py
│   └── 05_churn_risk_scorecard.py
├── sql/
│   ├── schema.sql
│   ├── funnel.sql
│   ├── gmv_decomposition.sql
│   ├── cohort_retention.sql
│   └── churn_scorecard.sql
├── visuals/
├── powerbi/
│   └── POWERBI_GUIDE.md
└── docs/
    ├── assumptions.md
    └── product_thinking.md
```

## Running It

```bash
pip install -r requirements.txt
python scripts/01_generate_data.py
python scripts/02_seller_onboarding_funnel.py
python scripts/03_gmv_growth_decomposition.py
python scripts/04_seller_cohort_retention.py
python scripts/05_churn_risk_scorecard.py
```

### SQL
BigQuery Standard SQL, same `YOUR_GCP_PROJECT_ID` placeholder pattern as
the rest of this series.

### Power BI
See [`powerbi/POWERBI_GUIDE.md`](powerbi/POWERBI_GUIDE.md).
