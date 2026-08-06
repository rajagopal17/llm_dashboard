---
name: metric-vendor-concentration
description: Action playbook for the Vendor Concentration KPI on the finance dashboard — how much spend rides on the top few suppliers.
disable-model-invocation: true
version: "1.0"
---

# metric-vendor-concentration: Vendor Concentration

## Definition

- **Formula**: top-N suppliers' `sum(net_amount) / total(net_amount)`
- **Grain**: overall, monthly
- **Source**: `data/canonical/raw_material_purchases.parquet` — columns: `supplier_description`,
  `net_amount`
- **Dashboard endpoint**: `GET /api/metrics/vendor-concentration`

## Thresholds

| Level | Condition | Meaning |
|---|---|---|
| Normal | Top 5 suppliers < 50% of spend | Supply base is reasonably diversified |
| Watch | Top 5 suppliers 50-75% of spend | Meaningful dependency on a few suppliers |
| Action | Top 5 suppliers > 75% of spend | Single-supplier disruption risk is high |

## What this KPI means

The more purchase spend concentrated in a handful of suppliers, the more a single supplier's price hike,
quality issue, or delivery failure can disrupt raw-material supply. Tracking this monthly catches drift
toward risky concentration before it becomes a crisis.

## Actions when this fires

1. Pull the top-N supplier breakdown from the dashboard and check whether the top supplier's share grew
   because of an intentional consolidation (e.g. better pricing) or organically.
2. If unintentional, ask procurement whether qualified alternate suppliers exist for that supplier's item
   categories.
3. If no alternates exist, flag to procurement leadership as a supply-risk item, not just a spend metric.

## Caveats

`supplier_description` has 42 distinct values in this dataset; a few older/renamed supplier records could
in principle double-count the same real-world vendor under two names — no evidence of that here, but worth
a periodic manual check if concentration numbers look off.
