---
name: metric-top-items-by-spend
description: Action playbook for the Top Purchased Items by Spend KPI on the finance dashboard — which specific items account for the most raw-material spend.
disable-model-invocation: true
version: "1.0"
---

# metric-top-items-by-spend: Top Purchased Items by Spend

## Definition

- **Formula**: `sum(net_amount)` by `item_description`, ranked, top 20 shown
- **Grain**: per item
- **Source**: `data/canonical/raw_material_purchases.parquet` — columns: `item_description`,
  `net_amount`
- **Dashboard endpoint**: `GET /api/metrics/top-items-by-spend`

## Thresholds

<No natural fixed threshold — a ranked list. Worth acting on when a new item enters the top 5 that wasn't
there the prior period, or an item's rank jumps sharply.>

## What this KPI means

Item-level spend below the category rollup — useful for spotting a single SKU (e.g. a specific
count-size grade) quietly becoming a large cost driver, which the category-level view can hide.

## Actions when this fires

1. Cross-check a newly top-ranked item against Avg Purchase Rate trends (if later added) to see whether
   it's a volume increase or a price increase driving the rank change.
2. If volume-driven, confirm against production plan. If price-driven, flag to procurement for
   supplier renegotiation.

## Caveats

**Low confidence signal**: `item_description` has 164 distinct values across 1,533 rows — borderline
cardinality for a clean dashboard dimension (kpi-creator's role-detection rule of thumb is <50 distinct
or <5% of rows; this is ~11%). Treat this tile as directional, not precise — a few items with near-
identical descriptions (e.g. slightly different count-size labels for the same underlying product) may
be undercounted individually while still small in aggregate.
