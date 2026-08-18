# Assumptions Behind the Data

Same reasoning as the rest of this portfolio series: no public dataset
covers seller-level marketplace behavior (onboarding funnel, GMV by
category, return rates, churn) at the granularity a Product/Business
Analyst would work with internally, so this is a documented simulation.

## Footprint
- 2,400 sellers registered Jan-May 2026, ~470-520/month (deliberately not a
  smooth ramp -- real acquisition volume is lumpy)
- Heavy Tier 2/3 skew (20% Tier 1 / 45% Tier 2 / 35% Tier 3), consistent
  with how social-commerce marketplaces in India actually grow -- Tier 2/3
  reach is the differentiator vs. traditional e-commerce
- 10 categories, weighted toward fashion (ethnic wear, western wear, men's,
  kids, footwear) with home/beauty/accessories as the rest -- again,
  consistent with what small resellers on this kind of platform typically sell

## Onboarding Funnel
| Stage | Base conversion |
|---|---|
| Registered → KYC Submitted | 85% |
| → KYC Approved | 90% |
| → Catalog Uploaded | 82% |
| → First Listing Live | 94% |
| → First Order Received | 55% |
| → First Payout Completed | 96% |

The **first order** stage is the deliberately-designed bottleneck, not KYC
-- this is meant to reflect a real, common marketplace problem: getting a
seller through paperwork is (relatively) easy; getting their listing
actually discovered and bought is not. It's a liquidity/discovery problem,
not an onboarding-friction problem, and the two need completely different
fixes.

Acquisition-source modifiers (field agents do better, paid-ads leads do
worse) reflect a well-documented pattern in Indian social commerce: on-
ground field agents who walk a seller through their first listing convert
meaningfully better than a cold app-store signup driven by an ad.

## Seller Behavioral Archetypes (post-activation)
Once a seller gets their first order, they're assigned one of five
patterns that drives their monthly order volume going forward:

| Archetype | Share | Pattern |
|---|---|---|
| Consistent | 40% | Stable order volume, small noise |
| Growing | 12% | Order volume compounds ~16%/month |
| Declining | 18% | Order volume decays ~32%/month |
| Sporadic | 20% | On/off -- roughly half of months are near-zero |
| One-time | 10% | Orders only in their first active month, never again |

As with the other projects in this series, the churn model doesn't get
access to these labels -- it only sees engineered features (recency,
trailing order count, trend, return rate, tenure, category, etc.) and has
to recover the signal the way it would have to on a real production table.

## Category Economics
Return rates and commission rates are set per category based on well-known,
publicly documented patterns in Indian fashion e-commerce/social commerce
-- apparel (ethnic wear, western wear, footwear) runs a much higher return
rate (19-25%) than accessories/home goods (5-9%), largely driven by
size/fit issues, which is exactly what the return-reason breakdown in this
dataset shows too (38% of all returns are size/fit related). This isn't a
random number -- it's the single most-cited operational problem in Indian
fashion resale marketplaces.

## The Deliberate Data Mess: category_raw
~9% of `sellers.csv` rows have a category value with inconsistent casing,
trailing whitespace, or a missing apostrophe (e.g. "womens ethnic wear",
"WOMEN'S ETHNIC WEAR  ", "Women Ethnic Wear"). This simulates two
onboarding forms (an old web form and a newer in-app form) that were never
reconciled into one canonical category list -- an extremely common real
data-quality issue, not a hypothetical one. It's caught and fixed in
`scripts/02_seller_onboarding_funnel.py` using a normalize-then-map
approach (lowercase, strip whitespace, drop apostrophes, then look up
against the canonical list) rather than a naive `.str.title()`, since
title-casing actually breaks on "Women's" (turns it into "Women'S").

## The Blended Retention Curve Bug (and the fix)
Worth calling out directly because it's a genuinely easy mistake to make,
not a contrived example: the first version of the blended cohort retention
curve divided total active sellers each month by the *total* activated
seller count across all cohorts, without checking whether every cohort had
actually been observed that many months yet. Since only the January cohort
has reached month 6, and the denominator included all 879 activated
sellers regardless, the later months in the curve looked like retention
was collapsing (down to ~20% by month 6) when actually the by-cohort matrix
shows retention holding steady around 87-92% the whole time. Fixed by only
including a cohort in the denominator for a given month once it's actually
old enough to have been observed there. Both versions are printed in the
script output so the difference is visible, not just quietly patched.

## Churn Scorecard Scope
Predicts, for sellers active in June, whether they'll place zero orders in
July, using a Weight of Evidence / Information Value scorecard rather than
a fitted ML model — this is a deliberate choice, not a simplified
placeholder. WOE/IV scorecards are how a lot of real-world credit and
churn risk scoring is actually done (FICO-style scores are built this way),
precisely because every number in them is traceable arithmetic: bin the
data, count churners and non-churners in each bin, take a log-ratio.
Nothing is "fit" in the machine-learning sense, and feature selection
happens via a reported, inspectable number (Information Value) rather than
a black-box importance score.

Base churn rate in the scoring population is genuinely low (3.6%), which is
realistic for a monthly definition on an already-engaged population — most
active sellers don't churn in any single month.

**Two features came back with "suspiciously strong" IV (>0.5):** Orders
(last 3mo) and GMV (last 3mo). Checked directly for
leakage — neither uses July data, so it isn't leakage in the
strict sense. The actual explanation is that this is simulated data with
clean behavioral archetypes (see "Seller Behavioral Archetypes" above),
which separates about-to-churn sellers more sharply than noisy real-world
data typically would. Worth stating plainly rather than treating an
unusually clean result as automatically good news — in a real production
setting, IV this high is exactly the kind of number that should prompt a
second look before trusting it.

**GMV (last 3mo) was dropped from the final score** despite a high
individual IV, because it's mechanically almost the same signal as Orders
(last 3mo) — GMV in a period is roughly orders × order value, and the two
came back 0.875 correlated. Including both would double-count "this seller
went quiet" under two different names, which is the same category of
mistake (and the same fix) as the `orders_jun` / `orders_last_3m`
redundancy caught in an earlier draft of this analysis.

## What This Doesn't Claim
Mela isn't a real company and none of these figures are Meesho, Flipkart,
or any other real marketplace's actual numbers. It's a transparent
simulation built to demonstrate two-sided marketplace analytics -- seller
funnel, GMV decomposition, category economics, cohort retention, and churn
prediction -- the way it'd actually be done against a live seller
warehouse.
