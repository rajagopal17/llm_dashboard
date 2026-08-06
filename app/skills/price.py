"""Price variance & fluctuation skills (family B, ticket 3).

All rates are quantity-weighted (wavg_rate). `min_qty` suppresses items whose total
quantity over the period is tiny, to keep price signals meaningful.
"""
from __future__ import annotations

import pandas as pd

from .base import (
    KPI, SkillParams, SkillResult, apply_common_filters, months_in_order,
    r2, table_from_df, wavg_rate,
)
from .registry import register


def _item_month_stats(d: pd.DataFrame) -> pd.DataFrame:
    """Long frame: one row per (item, month) with wavg rate, qty, spend."""
    return (d.groupby(["item_code", "item_desc", "source_month"])
            .apply(lambda x: pd.Series({
                "wavg": wavg_rate(x),
                "qty": x.quantity_kg.sum(),
                "spend": x.gross_amount_dc.sum()}))
            .reset_index())


def _apply_min_qty(stats: pd.DataFrame, min_qty: float) -> pd.DataFrame:
    if min_qty <= 0:
        return stats
    tot = stats.groupby("item_code")["qty"].sum()
    keep = tot[tot >= min_qty].index
    return stats[stats.item_code.isin(keep)]


class PriceParams(SkillParams):
    top_n: int = 15
    min_qty: float = 0.0


@register
class ItemPriceMoM:
    id = "item_price_mom"
    title = "Item price variance (month-on-month)"
    description = ("Per-item quantity-weighted rate each month with first-to-last % change; "
                  "ranks the biggest price movers. Params: top_n, min_qty, direction(all|up|down).")

    class Params(PriceParams):
        direction: str = "all"  # all | up | down

    def run(self, df, p) -> SkillResult:
        d = apply_common_filters(df, p)
        stats = _apply_min_qty(_item_month_stats(d), p.min_qty)
        months = months_in_order(d)
        pivot = (stats.pivot_table(index=["item_code", "item_desc"],
                                   columns="source_month", values="wavg")
                 .reindex(columns=months))

        def first_last(row):
            s = row.dropna()
            if len(s) < 2:
                return pd.Series({"first_to_last_pct": None})
            return pd.Series({"first_to_last_pct": (s.iloc[-1] - s.iloc[0]) / s.iloc[0] * 100})

        res = pivot.join(pivot.apply(first_last, axis=1)).reset_index()
        res = res.dropna(subset=["first_to_last_pct"])
        if p.direction == "up":
            res = res[res.first_to_last_pct > 0]
        elif p.direction == "down":
            res = res[res.first_to_last_pct < 0]

        kpis = []
        if len(res):
            riser = res.loc[res.first_to_last_pct.idxmax()]
            faller = res.loc[res.first_to_last_pct.idxmin()]
            kpis = [
                KPI(label="Items compared", value=int(len(res)), fmt="int"),
                KPI(label=f"Biggest riser ({riser.item_code})",
                    value=r2(riser.first_to_last_pct), unit="%", fmt="pct"),
                KPI(label=f"Biggest faller ({faller.item_code})",
                    value=r2(faller.first_to_last_pct), unit="%", fmt="pct"),
            ]
        res = (res.assign(_abs=res.first_to_last_pct.abs())
               .sort_values("_abs", ascending=False).drop(columns="_abs").head(p.top_n))
        return SkillResult(skill_id=self.id, title=self.title, kpis=kpis,
                           tables=[table_from_df("Price change by item", res)],
                           meta={"period": f"{months[0]}..{months[-1]}" if months else "—",
                                 "row_count": int(len(d))})


@register
class ItemPriceVolatility:
    id = "item_price_volatility"
    title = "Item price volatility"
    description = ("Per-item price fluctuation over the period: min/max/mean rate, range %, "
                  "std dev and coefficient of variation (CV); ranks most volatile items.")
    Params = PriceParams

    def run(self, df, p) -> SkillResult:
        d = apply_common_filters(df, p)
        stats = _apply_min_qty(_item_month_stats(d), p.min_qty)

        def vol(g):
            r = g["wavg"]
            if len(r) < 2:
                return None
            mean = r.mean()
            std = r.std(ddof=1)
            return pd.Series({
                "months": len(r), "min_rate": r.min(), "max_rate": r.max(),
                "mean_rate": mean, "range": r.max() - r.min(),
                "range_pct": (r.max() - r.min()) / mean * 100 if mean else 0.0,
                "std": std, "cv_pct": std / mean * 100 if mean else 0.0})

        rows = (stats.groupby(["item_code", "item_desc"]).apply(vol)
                .dropna(how="all").reset_index())
        rows = rows.sort_values("cv_pct", ascending=False)
        kpis = [KPI(label="Items analysed", value=int(len(rows)), fmt="int")]
        if len(rows):
            top = rows.iloc[0]
            kpis.append(KPI(label=f"Most volatile ({top.item_code})",
                            value=r2(top.cv_pct), unit="%", fmt="pct"))
        return SkillResult(skill_id=self.id, title=self.title, kpis=kpis,
                           tables=[table_from_df("Volatility by item", rows.head(p.top_n))],
                           meta={"row_count": int(len(d))})


@register
class PriceIndexCumulative:
    id = "price_index_cumulative"
    title = "Cumulative price index"
    description = ("Each item's rate rebased to 100 at the base month plus a quantity-weighted "
                  "basket index, showing cumulative price movement. Params: base(first|<month>), top_n.")

    class Params(PriceParams):
        base: str = "first"  # "first" or an explicit month label like "Apr-26"

    def run(self, df, p) -> SkillResult:
        d = apply_common_filters(df, p)
        months = months_in_order(d)
        base = months[0] if (p.base == "first" and months) else p.base
        stats = _apply_min_qty(_item_month_stats(d), p.min_qty)

        # item index table (top_n items by total spend)
        top_items = (stats.groupby("item_code").spend.sum()
                     .sort_values(ascending=False).head(p.top_n).index)
        piv = (stats[stats.item_code.isin(top_items)]
               .pivot_table(index=["item_code", "item_desc"], columns="source_month", values="wavg")
               .reindex(columns=months))
        if base in piv.columns:
            idx = piv.div(piv[base], axis=0) * 100
            idx = idx.reset_index()
        else:
            idx = piv.reset_index()

        # basket (qty-weighted overall rate per month) index
        basket = (d.groupby("source_month").apply(wavg_rate).reindex(months))
        base_rate = basket.get(base)
        b = pd.DataFrame({"source_month": months, "basket_wavg": basket.values})
        if base_rate:
            b["basket_index"] = b.basket_wavg / base_rate * 100
            b["cum_pct"] = b.basket_index - 100

        kpis = [KPI(label="Base month", value=str(base), fmt="number")]
        if base_rate and len(b):
            kpis += [
                KPI(label="Basket index (latest)", value=r2(b.basket_index.iloc[-1]), fmt="number"),
                KPI(label="Basket cumulative", value=r2(b.cum_pct.iloc[-1]), unit="%", fmt="pct"),
            ]
        return SkillResult(skill_id=self.id, title=self.title, kpis=kpis,
                           tables=[table_from_df("Item price index (base=100)", idx),
                                   table_from_df("Basket index", b)],
                           meta={"row_count": int(len(d))})


@register
class VendorPriceComparison:
    id = "vendor_price_comparison"
    title = "Vendor price comparison (one item)"
    description = ("For a single item, compares each vendor's quantity-weighted rate against the "
                  "item benchmark, with spread %. Requires item_code.")

    class Params(SkillParams):
        item_code: str  # REQUIRED (overrides optional base field)

    def run(self, df, p) -> SkillResult:
        d = apply_common_filters(df, p)  # item_code filter applied here
        if d.empty:
            return SkillResult(skill_id=self.id, title=self.title,
                               kpis=[KPI(label="Rows", value=0, fmt="int")],
                               tables=[], meta={"item_code": p.item_code, "row_count": 0})
        benchmark = wavg_rate(d)
        item_desc = d.item_desc.iloc[0]
        g = (d.groupby(["supplier_code", "supplier_name"])
             .apply(lambda x: pd.Series({
                 "wavg_rate": wavg_rate(x),
                 "quantity_kg": x.quantity_kg.sum(),
                 "spend": x.gross_amount_dc.sum()}))
             .reset_index())
        g["spread_vs_benchmark_pct"] = (g.wavg_rate - benchmark) / benchmark * 100
        g["above_benchmark"] = g.wavg_rate > benchmark
        g = g.sort_values("wavg_rate")
        cheapest, dearest = g.iloc[0], g.iloc[-1]
        kpis = [
            KPI(label="Item", value=f"{p.item_code} — {item_desc}", fmt="number"),
            KPI(label="Benchmark rate", value=r2(benchmark), unit="₹/kg", fmt="rate"),
            KPI(label=f"Cheapest ({cheapest.supplier_name})",
                value=r2(cheapest.wavg_rate), unit="₹/kg", fmt="rate"),
            KPI(label=f"Dearest ({dearest.supplier_name})",
                value=r2(dearest.wavg_rate), unit="₹/kg", fmt="rate"),
            KPI(label="Max spread", value=r2(g.spread_vs_benchmark_pct.max()), unit="%", fmt="pct"),
        ]
        return SkillResult(skill_id=self.id, title=self.title, kpis=kpis,
                           tables=[table_from_df("Rate by vendor", g)],
                           meta={"item_code": p.item_code, "row_count": int(len(d))})


@register
class PurchasePriceVariance:
    id = "purchase_price_variance"
    title = "Purchase price variance (PPV)"
    description = ("Rupee price variance per item = (actual rate − baseline rate) × quantity, "
                  "favourable/unfavourable. Params: baseline(prior_month|first_month|period_avg), top_n.")

    class Params(PriceParams):
        baseline: str = "prior_month"  # prior_month | first_month | period_avg

    def run(self, df, p) -> SkillResult:
        d = apply_common_filters(df, p)
        months = months_in_order(d)
        stats = _apply_min_qty(_item_month_stats(d), p.min_qty)

        recs = []
        for (code, desc), g in stats.groupby(["item_code", "item_desc"]):
            g = g.set_index("source_month").reindex(months)
            rates, qtys = g["wavg"], g["qty"]
            ppv = 0.0
            baseline_disp = None
            if p.baseline == "period_avg":
                base = float((g.spend.sum() / g.qty.sum())) if g.qty.sum() else 0.0
                for m in months:
                    if pd.notna(rates[m]):
                        ppv += (rates[m] - base) * (qtys[m] or 0)
                baseline_disp = base
            elif p.baseline == "first_month":
                present = rates.dropna()
                if len(present) < 2:
                    continue
                base = present.iloc[0]
                for m in months:
                    if pd.notna(rates[m]) and rates[m] != base:
                        ppv += (rates[m] - base) * (qtys[m] or 0)
                baseline_disp = base
            else:  # prior_month (rolling)
                prev = None
                for m in months:
                    if pd.notna(rates[m]):
                        if prev is not None:
                            ppv += (rates[m] - prev) * (qtys[m] or 0)
                        prev = rates[m]
                        baseline_disp = prev
                # baseline_disp ends as last rate; show the prior of last instead
                present = rates.dropna()
                if len(present) < 2:
                    continue
                baseline_disp = present.iloc[-2]
            present = rates.dropna()
            recs.append({
                "item_code": code, "item_desc": desc,
                "actual_rate": present.iloc[-1] if len(present) else None,
                "baseline_rate": baseline_disp,
                "total_qty": float(qtys.sum()),
                "ppv": ppv,
                "verdict": "favourable" if ppv < 0 else ("unfavourable" if ppv > 0 else "flat"),
            })

        res = pd.DataFrame(recs)
        kpis = [KPI(label="Baseline", value=p.baseline, fmt="number")]
        if len(res):
            kpis += [
                KPI(label="Total PPV", value=r2(res.ppv.sum()), unit="₹", fmt="money"),
                KPI(label="Unfavourable PPV", value=r2(res.loc[res.ppv > 0, "ppv"].sum()),
                    unit="₹", fmt="money"),
                KPI(label="Favourable PPV", value=r2(res.loc[res.ppv < 0, "ppv"].sum()),
                    unit="₹", fmt="money"),
            ]
            res = (res.assign(_a=res.ppv.abs()).sort_values("_a", ascending=False)
                   .drop(columns="_a").head(p.top_n))
        return SkillResult(skill_id=self.id, title=self.title, kpis=kpis,
                           tables=[table_from_df("PPV by item", res)] if len(res) else [],
                           meta={"baseline": p.baseline, "row_count": int(len(d))})
