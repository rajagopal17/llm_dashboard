---
name: metric-purchase-spend-trend
description: Action playbook for the Purchase Spend Trend KPI on the finance dashboard — weekly raw-material purchase spend over time.
disable-model-invocation: true
version: "1.0"
---

# metric-purchase-spend-trend: Purchase Spend Trend

## Definition

- **Formula**: `sum(net_amount)` bucketed by week
- **Grain**: overall, weekly
- **Source**: `data/canonical/raw_material_purchases.parquet` — columns: `purchase_voucher_date`,
  `net_amount`
- **Dashboard endpoint**: `GET /api/metrics/purchase-spend-trend`

## Thresholds

<No natural fixed threshold — this is a trend line, not a rate. Worth acting on when a week's spend
deviates more than ~25% from the trailing 4-week average, in either direction.>

## What this KPI means

Weekly purchase spend is the top-line pulse of raw-material buying. A sustained rise without a matching
rise in production plans is worth a procurement-vs-demand check; a sudden drop can mean a supply
disruption rather than good cost control.

## Actions when this fires

1. Compare the deviating week against the production/demand plan for that period — is buying tracking
   demand, or diverging from it?
2. If diverging upward, check Spend by Item Category for which category drove the increase.
3. If diverging downward, check Vendor Concentration and Vendor Payment Aging for signs a key supplier
   throttled deliveries over a payment dispute.

## Caveats

The dataset spans Apr–Jun 2026 (~91 days) — three months isn't enough history to distinguish seasonality
from a real trend shift; treat single-week spikes cautiously until more months of data land via
finance-data-ingest.
