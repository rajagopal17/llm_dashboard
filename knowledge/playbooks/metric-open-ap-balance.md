---
name: metric-open-ap-balance
description: Action playbook for the Open AP Balance KPI on the finance dashboard — total money currently owed to suppliers.
disable-model-invocation: true
version: "1.0"
---

# metric-open-ap-balance: Open AP Balance

## Definition

- **Formula**: `sum(net_amount)` where `status_of_payment != "Fully Paid"`
- **Grain**: overall, snapshot
- **Source**: `data/canonical/raw_material_purchases.parquet` — columns: `status_of_payment`,
  `net_amount`
- **Dashboard endpoint**: `GET /api/metrics/open-ap-balance`

## Thresholds

<No natural fixed threshold — this is a cash-position number, not a rate. Worth acting on when it moves
sharply against the normal weekly pattern (a spike of >30% week-over-week, or a balance that stops
shrinking after a payment run that should have cleared it) rather than against a fixed dollar line.>

## What this KPI means

This is the raw-material AP liability sitting on the books right now — money owed but not yet fully
paid out. It's the number finance needs before a cash-flow forecast or a payment run: a growing balance
without a matching growth in purchase volume signals a payment bottleneck, not just more buying.

## Actions when this fires

1. Compare this period's balance growth against purchase volume growth (from Purchase Spend Trend) — if
   balance is growing faster than spend, that's a payment-process issue, not a demand issue.
2. Cross-check against Vendor Payment Aging's 90+ bucket to see whether the growth is concentrated in a
   few overdue suppliers or spread evenly (spread evenly usually means a process delay, not a dispute).
3. If concentrated, escalate those specific supplier lines to AP for same-week resolution.

## Caveats

Includes both "Not Prepared" and "Partially Paid" lines — a "Partially Paid" line's `net_amount` here is
the full line amount, not the remaining unpaid portion (this dataset has no partial-payment amount
column), so this balance overstates true remaining liability for any partially paid lines.
