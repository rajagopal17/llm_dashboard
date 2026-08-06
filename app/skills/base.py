"""Finance-skill contract (ticket 2) + shared helpers.

A skill is a class with `id`/`title`/`description`, a Pydantic `Params` model, and a pure
`run(df, params) -> SkillResult`. No IO, no network, no LLM inside a skill — that is what
makes them deterministic, cacheable and unit-testable.
"""
from __future__ import annotations

from typing import ClassVar, Protocol, runtime_checkable

import pandas as pd
from pydantic import BaseModel, field_validator

# canonical month ordering helper -------------------------------------------------
_MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def month_key(label: str) -> tuple[int, int]:
    """'Apr-26' -> (2026, 4) for sorting/range comparison."""
    mon, yy = str(label).split("-")
    return (2000 + int(yy), _MONTHS[mon[:3].title()])


# --------------------------------------------------------------------------- types
class SkillParams(BaseModel):
    """Common filters. Skills subclass to add their own fields."""
    period_from: str | None = None   # e.g. "Apr-26" (inclusive)
    period_to: str | None = None     # e.g. "Jun-26" (inclusive)
    supplier_code: str | None = None
    item_code: str | None = None

    @field_validator("period_from", "period_to")
    @classmethod
    def _valid_month_label(cls, v):
        """Reject anything that isn't a 'Mon-YY' label (e.g. '2026-04-01', 'month-on-month').

        The LLM occasionally emits a malformed period; a plain `str` field would let it through
        and crash `month_key` at run time. Failing validation here means the caller's coercion
        drops this optional filter and the skill still runs (just unfiltered on period)."""
        if v is None:
            return v
        try:
            month_key(v)
        except Exception as exc:  # noqa: BLE001 - any parse failure is an invalid label
            raise ValueError(f"not a 'Mon-YY' month label: {v!r}") from exc
        return v


class KPI(BaseModel):
    label: str
    value: float | int | str
    unit: str | None = None          # "₹", "kg", "%", "₹/kg"
    fmt: str | None = None           # "money" | "int" | "pct" | "rate" | "number"


class Table(BaseModel):
    name: str
    columns: list[str]
    rows: list[list]                 # JSON-safe cells


class SkillResult(BaseModel):
    skill_id: str
    title: str
    kpis: list[KPI] = []
    tables: list[Table] = []
    narration_facts: dict = {}       # auto-derived from kpis; never contains raw rows
    meta: dict = {}


@runtime_checkable
class Skill(Protocol):
    id: ClassVar[str]
    title: ClassVar[str]
    description: ClassVar[str]
    Params: ClassVar[type[SkillParams]]

    def run(self, df: pd.DataFrame, params: SkillParams) -> SkillResult: ...


# ----------------------------------------------------------------------- helpers
def apply_common_filters(df: pd.DataFrame, p: SkillParams) -> pd.DataFrame:
    out = df
    if p.period_from:
        lo = month_key(p.period_from)
        out = out[out["source_month"].map(month_key) >= lo]
    if p.period_to:
        hi = month_key(p.period_to)
        out = out[out["source_month"].map(month_key) <= hi]
    if p.supplier_code:
        out = out[out["supplier_code"] == p.supplier_code]
    if p.item_code:
        out = out[out["item_code"] == p.item_code]
    return out


def wavg_rate(sub: pd.DataFrame) -> float:
    """Quantity-weighted rate = total gross spend / total quantity (the canonical ₹/kg)."""
    qty = sub["quantity_kg"].sum()
    return float(sub["gross_amount_dc"].sum() / qty) if qty else 0.0


def months_in_order(df: pd.DataFrame) -> list[str]:
    return sorted(df["source_month"].unique(), key=month_key)


def r2(x) -> float:
    try:
        return round(float(x), 2)
    except (TypeError, ValueError):
        return x


def _cell(v):
    """Coerce a cell to a JSON-native scalar (handles numpy, NaN, Timestamp)."""
    if v is None:
        return None
    if isinstance(v, float) and pd.isna(v):
        return None
    try:
        import numpy as np
        if isinstance(v, np.integer):
            return int(v)
        if isinstance(v, np.floating):
            return None if np.isnan(v) else round(float(v), 2)
        if isinstance(v, np.bool_):
            return bool(v)
    except ImportError:  # pragma: no cover
        pass
    if isinstance(v, float):
        return round(v, 2)
    if isinstance(v, pd.Timestamp):
        return v.isoformat()
    return v


def table_from_df(name: str, df: pd.DataFrame) -> Table:
    """Build a JSON-safe Table with all-native cell types, floats rounded to 2dp."""
    rows = [[_cell(v) for v in rec] for rec in df.itertuples(index=False, name=None)]
    return Table(name=name, columns=[str(c) for c in df.columns], rows=rows)


def facts_from_kpis(result: SkillResult) -> dict:
    """The only numbers the narrator ever sees: {kpi.label: value(+unit)}."""
    out = {}
    for k in result.kpis:
        out[k.label] = f"{k.value}{(' ' + k.unit) if k.unit else ''}"
    return out
