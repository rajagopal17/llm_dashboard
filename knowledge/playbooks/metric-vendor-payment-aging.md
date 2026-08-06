---
name: metric-vendor-payment-aging
description: Action playbook for the Vendor Payment Aging KPI on the finance dashboard — which unpaid supplier lines are overdue and by how much.
disable-model-invocation: true
version: "1.0"
---

# metric-vendor-payment-aging: Vendor Payment Aging

## Definition

- **Formula**: bucket `today - due_date` into 0-30 / 31-60 / 61-90 / 90+ days, for lines where
  `status_of_payment != "Fully Paid"`
- **Grain**: per supplier, daily snapshot
- **Source**: `data/canonical/raw_material_purchases.parquet` — columns: `supplier_description`,
  `due_date`, `status_of_payment`, `net_amount`
- **Dashboard endpoint**: `GET /api/metrics/vendor-payment-aging`

## Thresholds

| Level | Condition | Meaning |
|---|---|---|
| Normal | 0% of open balance in 90+ bucket | Aging is healthy |
| Watch | 1-10% of open balance in 90+ bucket | A few lines slipping — check why |
| Action | >10% of open balance in 90+ bucket | Overdue exposure is material |

## What this KPI means

Every purchase line that ages past its due date without being marked Fully Paid is money the business
owes a supplier past the agreed terms. A rising 90+ bucket usually means either a cash constraint or a
stalled payment-approval workflow — the actions below tell them apart.

## Actions when this fires

1. Pull the 90+ bucket list from the dashboard and check whether those lines are stuck in *approval*
   (workflow problem) or *approved-but-unpaid* (cash/scheduling problem) via `status_of_payment`.
2. For lines still "Not Prepared", ping the AP preparer directly — most clear same-day once flagged.
3. For "Partially Paid" lines at material dollar value, escalate to the AP lead to confirm this week's
   payment run covers the remaining balance.

## Caveats

This dataset's `Payment Terms` is constant ("100% payment advance") for every row and `Invoice Number`/
`Invoice Amount` are placeholder values (sequential counters, all-zero amounts) — don't use them for
per-invoice drill-down. Age is computed off `due_date` and `status_of_payment` only.
