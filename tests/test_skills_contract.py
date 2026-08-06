"""Dataset-agnostic contract & invariant tests for all skills (tickets 2 & 3)."""
import json

import pytest
from pydantic import ValidationError

import app.skills as sk


ALL_IDS = [
    "purchase_overview", "monthly_purchase_trend", "supplier_spend", "item_spend",
    "supplier_concentration", "payment_status_summary", "tax_tds_summary",
    "item_price_mom", "item_price_volatility", "price_index_cumulative",
    "vendor_price_comparison", "purchase_price_variance",
]


def _run(skill_id, frame, data_version, **params):
    if skill_id == "vendor_price_comparison" and "item_code" not in params:
        params["item_code"] = frame.gross_amount_dc.groupby(frame.item_code).sum().idxmax()
    return sk.run_skill(skill_id, params, frame, data_version)


def test_all_twelve_registered():
    assert sorted(s.id for s in sk.all_skills()) == sorted(ALL_IDS)


def test_catalog_exposes_param_schemas():
    cat = {c["id"]: c for c in sk.catalog()}
    assert set(cat) == set(ALL_IDS)
    for c in cat.values():
        assert "properties" in c["params_schema"]  # a JSON schema
        assert c["title"] and c["description"]


@pytest.mark.parametrize("skill_id", ALL_IDS)
def test_skill_runs_and_is_json_serialisable(skill_id, frame, data_version):
    r = _run(skill_id, frame, data_version)
    assert r.skill_id == skill_id
    assert r.kpis, "every skill emits at least one KPI"
    assert r.narration_facts, "narration_facts auto-derived from KPIs"
    # narration facts never leak raw rows: only scalar strings/numbers
    assert all(isinstance(v, (str, int, float)) for v in r.narration_facts.values())
    # fully JSON serialisable (API contract)
    json.dumps(r.model_dump())
    assert r.meta.get("data_version") == data_version


@pytest.mark.parametrize("skill_id", ALL_IDS)
def test_tables_are_rectangular(skill_id, frame, data_version):
    r = _run(skill_id, frame, data_version)
    for t in r.tables:
        assert all(len(row) == len(t.columns) for row in t.rows)


def test_vendor_price_requires_item_code():
    with pytest.raises(ValidationError):
        sk.get("vendor_price_comparison").Params()  # missing required item_code


def test_period_filter_narrows(frame, data_version):
    full = _run("purchase_overview", frame, data_version)
    one = _run("purchase_overview", frame, data_version, period_from="Apr-26", period_to="Apr-26")
    full_spend = next(k.value for k in full.kpis if k.label == "Total spend")
    one_spend = next(k.value for k in one.kpis if k.label == "Total spend")
    assert one_spend < full_spend


def test_supplier_spend_total_matches_overview(frame, data_version):
    ov = {k.label: k.value for k in _run("purchase_overview", frame, data_version).kpis}
    ss = {k.label: k.value for k in _run("supplier_spend", frame, data_version).kpis}
    assert abs(ov["Total spend"] - ss["Total spend"]) < 1.0


def test_monthly_trend_sums_to_total(frame, data_version):
    r = _run("monthly_purchase_trend", frame, data_version)
    t = r.tables[0]
    spend_i = t.columns.index("spend")
    total = sum(row[spend_i] for row in t.rows if row[spend_i] is not None)
    ov = {k.label: k.value for k in _run("purchase_overview", frame, data_version).kpis}
    assert abs(total - ov["Total spend"]) < 1.0


def test_mom_direction_filter(frame, data_version):
    up = _run("item_price_mom", frame, data_version, direction="up")
    t = up.tables[0]
    pct_i = t.columns.index("first_to_last_pct")
    assert all(row[pct_i] > 0 for row in t.rows)


def test_ppv_baselines_run(frame, data_version):
    for baseline in ("prior_month", "first_month", "period_avg"):
        r = _run("purchase_price_variance", frame, data_version, baseline=baseline)
        labels = [k.label for k in r.kpis]
        assert "Total PPV" in labels
