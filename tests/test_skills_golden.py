"""Exact-value tests against the reference dataset (skipped on any other data_version)."""
import pytest

import app.skills as sk


@pytest.fixture(autouse=True)
def _require_golden(golden):
    if not golden:
        pytest.skip("not the reference dataset (data_version differs)")


def _kpis(skill_id, frame, dv, **p):
    return {k.label: k.value for k in sk.run_skill(skill_id, p, frame, dv).kpis}


def test_overview_headline_numbers(frame, data_version):
    k = _kpis("purchase_overview", frame, data_version)
    assert k["Total spend"] == pytest.approx(1_564_502_974.3, rel=1e-6)
    assert k["Vouchers"] == 1051
    assert k["Suppliers"] == 42
    assert k["Items"] == 164


def test_monthly_trend_april_spend(frame, data_version):
    r = sk.run_skill("monthly_purchase_trend", {}, frame, data_version)
    t = r.tables[0]
    mi, si = t.columns.index("source_month"), t.columns.index("spend")
    apr = next(row[si] for row in t.rows if row[mi] == "Apr-26")
    assert apr == pytest.approx(538_341_221.6, rel=1e-6)


def test_hov30c_monthly_rates(frame, data_version):
    # item_price_mom filtered to one item -> a single row with per-month wavg rates
    r = sk.run_skill("item_price_mom", {"item_code": "HOV 30C"}, frame, data_version)
    t = r.tables[0]
    assert len(t.rows) == 1
    row = dict(zip(t.columns, t.rows[0]))
    assert row["Apr-26"] == pytest.approx(478.77, abs=0.01)
    assert row["May-26"] == pytest.approx(465.57, abs=0.01)
    assert row["Jun-26"] == pytest.approx(444.05, abs=0.01)
    assert row["first_to_last_pct"] == pytest.approx((444.0522 - 478.7682) / 478.7682 * 100, abs=0.05)


def test_vendor_price_comparison_hov30c(frame, data_version):
    r = sk.run_skill("vendor_price_comparison", {"item_code": "HOV 30C"}, frame, data_version)
    labels = {kp.label: kp.value for kp in r.kpis}
    assert labels["Benchmark rate"] == pytest.approx(467.72, abs=0.01)
    assert len(r.tables[0].rows) == 18  # 18 vendors supply HOV 30C
    # cheapest rate <= benchmark <= dearest rate
    rate_i = r.tables[0].columns.index("wavg_rate")
    rates = [row[rate_i] for row in r.tables[0].rows]
    assert min(rates) <= 467.72 <= max(rates)


def test_top_supplier_share(frame, data_version):
    k = _kpis("supplier_spend", frame, data_version)
    assert k["Top supplier share"] == pytest.approx(28.23, abs=0.05)
