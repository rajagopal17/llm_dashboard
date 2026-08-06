---
name: metric-spend-by-item-category
description: Action playbook for the Spend by Item Category KPI on the finance dashboard — raw-material purchase spend split by item category.
disable-model-invocation: true
version: "1.0"
---

# metric-spend-by-item-category: Spend by Item Category

## Definition

- **Formula**: `sum(net_amount)` by `item_category`, ranked
- **Grain**: per item category
- **Source**: `data/canonical/raw_material_purchases.parquet` — columns: `item_category`, `net_amount`
- **Dashboard endpoint**: `GET /api/metrics/spend-by-item-category`

## Thresholds

<No natural fixed threshold — this is a ranked breakdown, not a rate. Worth acting on when a category's
share of total spend shifts more than ~15 percentage points month over month.>

## What this KPI means

Shows which raw-material category (currently: HON-Vannamei vs Head-On Sea White) is driving purchase
spend. A shift in mix affects both cost planning and which suppliers matter most for negotiation.

## Actions when this fires

1. Confirm the shift against the production plan's species/category mix — is procurement following
   production, or ahead/behind it?
2. If a category's spend share is rising, check Vendor Concentration filtered to that category's typical
   suppliers for pricing-power risk.

## Caveats

Only 2 item categories currently exist in the data (`Item Category` column) — this KPI will get more
useful as more item variety appears in future ingests. `Item Group` and `Item Type` are constant
("OTHER" / "Raw Material") across every row in this file and carry no signal.
