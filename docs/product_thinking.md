# Product Thinking

## The Business Problem
Mela is a seller marketplace, not a direct retailer -- its GMV depends
entirely on getting sellers onboarded, active, and selling, and keeping
them that way. Two things leadership is watching closely: (1) growth is
currently propped up by continuously onboarding new sellers rather than
growing existing ones, which isn't sustainable once onboarding volume
plateaus, and (2) nobody has a clear answer for which currently-active
sellers are quietly about to go inactive, so retention spend is
undirected.

## Why the Seller Side, Not the Buyer Side
Every other project in this series looks at the demand side (signups,
funnels, retention) from the buyer's perspective. A marketplace like
Meesho or Flipkart Marketplace has a whole second, equally important
business problem on the supply side: sellers are the actual inventory.
Losing a seller isn't like losing a buyer session -- it's losing a chunk of
catalog and the acquisition cost (KYC review, sometimes a field agent's
time) already sunk into getting them live.

## Hypotheses
- **H1: The onboarding bottleneck is KYC, like most fintech-adjacent
  onboarding flows.** → **Not confirmed.** KYC approval sits at a healthy
  80.25% cumulative conversion. The real bottleneck is "First Order
  Received" (56.3% step conversion) -- getting *listed* isn't the hard
  part, getting *discovered and bought* is. Worth stating plainly since it
  changes what the fix should even be (catalog/search/discovery
  investment, not onboarding UX).
- **H2: Field-agent-onboarded sellers activate better than app-only
  signups.** → **Confirmed.** 44.2% vs. 34.4% for organic and 18.4% for
  paid ads -- more than double the ads channel.
- **H3: GMV growth is increasingly dependent on new seller inflow rather
  than existing sellers scaling up.** → **Partially confirmed, then
  reversed.** New sellers were 100% of GMV in month 1 (obviously) but their
  share steadily fell to 0% by June as existing sellers scaled up
  contribution -- which sounds healthy, until July's total GMV actually
  *dips* -4% month-over-month once there's no new-seller cohort left to
  offset any existing-seller softness. That's the seed of the churn
  problem this project ends on.
- **H4: Certain categories are structurally worse for the business despite
  high GMV, once returns are accounted for.** → **Confirmed.** Women's
  Western Wear returns at 23.0% -- roughly 4.5x the lowest-return category --
  meaning a meaningful chunk of its commission revenue never actually
  survives to be kept.

## North Star Metric
**Active Selling Sellers (sellers placing ≥1 order in the month).** Chosen
over total registered sellers or GMV alone because it's the metric that
sits directly upstream of both -- GMV can't grow without active sellers,
and a large registered-but-inactive seller base is a vanity number that
doesn't reflect marketplace health.

### Input Metrics
- Seller onboarding → first-order activation rate (the real bottleneck)
- Return rate by category (directly erodes realized commission)
- Churn risk score distribution (this project's actionable output)

### Output Metrics
- Active Selling Sellers -- North Star
- GMV, split by new vs. existing seller contribution
- Net commission (commission earned, minus commission at risk from returns)

## What I'd Do Next
- **Fix seller discovery, not onboarding.** The KYC/listing steps aren't
  the problem; a seller with a live listing and zero orders needs
  catalog/search visibility help (better product photos, category
  placement, maybe a "first order" incentive), not a smoother signup form.
- **Reach out to High-risk sellers proactively**, using
  `seller_churn_risk_scores.csv` -- the 221 sellers flagged High risk had
  an actual 9.5% July churn rate vs. 0.0% for Low risk (246 sellers), a
  gap wide enough to justify a targeted retention nudge (a check-in call,
  a temporary commission discount, catalog help) rather than a blanket
  campaign.
- **Watch the new-vs-existing GMV mix as a leading indicator.** July's
  small GMV dip is the first sign that growth built entirely on new-seller
  inflow is fragile the moment that inflow slows -- worth flagging before
  it becomes a bigger trend.
- **Revisit Women's Western Wear specifically** -- either invest in
  seller-side guidance on sizing/photos (the top return reason) or adjust
  commission structure to reflect the real, returns-adjusted margin on the
  category.
