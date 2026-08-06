"""Standard purchase-metric skills (family A, ticket 3)."""
from __future__ import annotations

import pandas as pd

from .base import (
    KPI, SkillParams, SkillResult, apply_common_filters, months_in_order,
    r2, table_from_df, wavg_rate,
)
from .registry import register


def _period_label(df: pd.DataFrame) -> str:
    ms = months_in_order(df)
    return f"{ms[0]}..{ms[-1]}" if ms else "—"


@register
class PurchaseOverview:
    id = "purchase_overview"
    title = "Purchase overview"
    description = "Headline KPIs for a period: total spend, quantity, weighted avg rate, counts, TDS."
    Params = SkillParams

    def run(self, df, p) -> SkillResult:
        d = apply_common_filters(df, p)
        kpis = [
            KPI(label="Total spend", value=r2(d.gross_amount_dc.sum()), unit="₹", fmt="money"),
            KPI(label="Total quantity", value=r2(d.quantity_kg.sum()), unit="kg", fmt="number"),
            KPI(label="Weighted avg rate", value=r2(wavg_rate(d)), unit="₹/kg", fmt="rate"),
            KPI(label="Vouchers", value=int(d.voucher_no.nunique()), fmt="int"),
            KPI(label="Suppliers", value=int(d.supplier_code.nunique()), fmt="int"),
            KPI(label="Items", value=int(d.item_code.nunique()), fmt="int"),
            KPI(label="Total TDS", value=r2(d.tax_amount_dc.sum()), unit="₹", fmt="money"),
        ]
        by = (d.groupby("source_month")
              .apply(lambda x: pd.Series({
                  "spend": x.gross_amount_dc.sum(),
                  "quantity_kg": x.quantity_kg.sum(),
                  "wavg_rate": wavg_rate(x)}))
              .reindex(months_in_order(d)).reset_index())
        return SkillResult(skill_id=self.id, title=self.title, kpis=kpis,
                           tables=[table_from_df("By month", by)],
                           meta={"period": _period_label(d), "row_count": int(len(d))})


@register
class MonthlyPurchaseTrend:
    id = "monthly_purchase_trend"
    title = "Monthly purchase trend"
    description = "Spend, quantity and weighted avg rate by month, with month-on-month % change."
    Params = SkillParams

    def run(self, df, p) -> SkillResult:
        d = apply_common_filters(df, p)
        rows = (d.groupby("source_month")
                .apply(lambda x: pd.Series({
                    "spend": x.gross_amount_dc.sum(),
                    "quantity_kg": x.quantity_kg.sum(),
                    "wavg_rate": wavg_rate(x),
                    "vouchers": x.voucher_no.nunique()}))
                .reindex(months_in_order(d)))
        rows["spend_mom_pct"] = rows["spend"].pct_change() * 100
        rows["rate_mom_pct"] = rows["wavg_rate"].pct_change() * 100
        tbl = rows.reset_index().rename(columns={"index": "source_month"})
        kpis = []
        if len(rows):
            last = rows.iloc[-1]
            kpis = [
                KPI(label="Latest month", value=str(rows.index[-1]), fmt="number"),
                KPI(label="Latest spend", value=r2(last.spend), unit="₹", fmt="money"),
                KPI(label="Spend MoM", value=r2(last.spend_mom_pct), unit="%", fmt="pct"),
                KPI(label="Rate MoM", value=r2(last.rate_mom_pct), unit="%", fmt="pct"),
            ]
        return SkillResult(skill_id=self.id, title=self.title, kpis=kpis,
                           tables=[table_from_df("Monthly trend", tbl)],
                           meta={"period": _period_label(d), "row_count": int(len(d))})


class TopNParams(SkillParams):
    top_n: int = 10


@register
class SupplierSpend:
    id = "supplier_spend"
    title = "Supplier spend summary"
    description = "Top suppliers by spend, with quantity, weighted avg rate and share of total."
    Params = TopNParams

    def run(self, df, p) -> SkillResult:
        d = apply_common_filters(df, p)
        total = d.gross_amount_dc.sum()
        g = (d.groupby(["supplier_code", "supplier_name"])
             .apply(lambda x: pd.Series({
                 "spend": x.gross_amount_dc.sum(),
                 "quantity_kg": x.quantity_kg.sum(),
                 "wavg_rate": wavg_rate(x)}))
             .reset_index().sort_values("spend", ascending=False))
        g["share_pct"] = g.spend / total * 100 if total else 0.0
        top = g.head(p.top_n)
        kpis = [
            KPI(label="Suppliers", value=int(len(g)), fmt="int"),
            KPI(label="Total spend", value=r2(total), unit="₹", fmt="money"),
        ]
        if len(g):
            kpis.append(KPI(label="Top supplier share", value=r2(g.iloc[0].share_pct),
                            unit="%", fmt="pct"))
        return SkillResult(skill_id=self.id, title=self.title, kpis=kpis,
                           tables=[table_from_df(f"Top {p.top_n} suppliers", top)],
                           meta={"period": _period_label(d), "row_count": int(len(d))})


@register
class ItemSpend:
    id = "item_spend"
    title = "Item spend summary"
    description = "Top items by spend, with quantity, weighted avg rate and share of total."
    Params = TopNParams

    def run(self, df, p) -> SkillResult:
        d = apply_common_filters(df, p)
        total = d.gross_amount_dc.sum()
        g = (d.groupby(["item_code", "item_desc"])
             .apply(lambda x: pd.Series({
                 "spend": x.gross_amount_dc.sum(),
                 "quantity_kg": x.quantity_kg.sum(),
                 "wavg_rate": wavg_rate(x)}))
             .reset_index().sort_values("spend", ascending=False))
        g["share_pct"] = g.spend / total * 100 if total else 0.0
        top = g.head(p.top_n)
        kpis = [
            KPI(label="Items", value=int(len(g)), fmt="int"),
            KPI(label="Total spend", value=r2(total), unit="₹", fmt="money"),
        ]
        if len(g):
            kpis.append(KPI(label="Top item", value=str(g.iloc[0].item_code), fmt="number"))
        return SkillResult(skill_id=self.id, title=self.title, kpis=kpis,
                           tables=[table_from_df(f"Top {p.top_n} items", top)],
                           meta={"period": _period_label(d), "row_count": int(len(d))})


@register
class SupplierConcentration:
    id = "supplier_concentration"
    title = "Supplier concentration (Pareto)"
    description = "Cumulative spend share by supplier; how many suppliers make up 80% of spend, plus HHI."
    Params = SkillParams

    def run(self, df, p) -> SkillResult:
        d = apply_common_filters(df, p)
        total = d.gross_amount_dc.sum()
        g = (d.groupby(["supplier_code", "supplier_name"]).gross_amount_dc.sum()
             .reset_index(name="spend").sort_values("spend", ascending=False))
        g["share_pct"] = g.spend / total * 100 if total else 0.0
        g["cum_share_pct"] = g.share_pct.cumsum()
        n80 = int((g.cum_share_pct < 80).sum() + 1) if len(g) else 0
        hhi = float((g.share_pct ** 2).sum())  # 0..10000
        kpis = [
            KPI(label="Suppliers for 80% spend", value=n80, fmt="int"),
            KPI(label="Total suppliers", value=int(len(g)), fmt="int"),
            KPI(label="HHI", value=r2(hhi), fmt="number"),
        ]
        return SkillResult(skill_id=self.id, title=self.title, kpis=kpis,
                           tables=[table_from_df("Supplier Pareto", g)],
                           meta={"period": _period_label(d), "row_count": int(len(d))})


@register
class PaymentStatusSummary:
    id = "payment_status_summary"
    title = "Payment status summary"
    description = "Spend and voucher count by payment status, with share of total spend."
    Params = SkillParams

    def run(self, df, p) -> SkillResult:
        d = apply_common_filters(df, p)
        total = d.gross_amount_dc.sum()
        g = (d.groupby("payment_status")
             .apply(lambda x: pd.Series({
                 "spend": x.gross_amount_dc.sum(),
                 "vouchers": x.voucher_no.nunique()}))
             .reset_index().sort_values("spend", ascending=False))
        g["share_pct"] = g.spend / total * 100 if total else 0.0
        paid = float(g.loc[g.payment_status.str.contains("Paid", case=False, na=False),
                           "share_pct"].sum())
        kpis = [
            KPI(label="Payment statuses", value=int(len(g)), fmt="int"),
            KPI(label="Fully-paid share", value=r2(paid), unit="%", fmt="pct"),
        ]
        return SkillResult(skill_id=self.id, title=self.title, kpis=kpis,
                           tables=[table_from_df("By payment status", g)],
                           meta={"period": _period_label(d), "row_count": int(len(d))})


class TaxParams(SkillParams):
    by: str = "month"  # "month" | "supplier"


@register
class TaxTdsSummary:
    id = "tax_tds_summary"
    title = "Tax / TDS summary"
    description = "TDS (tax amount) by month or supplier, with effective TDS % of gross spend."
    Params = TaxParams

    def run(self, df, p) -> SkillResult:
        d = apply_common_filters(df, p)
        key = "supplier_name" if p.by == "supplier" else "source_month"
        g = (d.groupby(key)
             .apply(lambda x: pd.Series({
                 "tds": x.tax_amount_dc.sum(),
                 "gross": x.gross_amount_dc.sum()}))
             .reset_index())
        g["effective_tds_pct"] = (g.tds / g.gross * 100).where(g.gross != 0, 0.0)
        if p.by != "supplier":
            g = g.set_index("source_month").reindex(months_in_order(d)).reset_index()
        total_tds = d.tax_amount_dc.sum()
        total_gross = d.gross_amount_dc.sum()
        kpis = [
            KPI(label="Total TDS", value=r2(total_tds), unit="₹", fmt="money"),
            KPI(label="Effective TDS", value=r2(total_tds / total_gross * 100 if total_gross else 0),
                unit="%", fmt="pct"),
        ]
        return SkillResult(skill_id=self.id, title=self.title, kpis=kpis,
                           tables=[table_from_df(f"TDS by {p.by}", g)],
                           meta={"period": _period_label(d), "row_count": int(len(d))})
