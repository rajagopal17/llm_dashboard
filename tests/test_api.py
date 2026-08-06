"""API contract tests (ticket 9). Narration off -> no LLM calls."""
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _has_store():
    from app.data import provider
    try:
        return not provider.frame().empty
    except FileNotFoundError:
        return False


pytestmark = pytest.mark.skipif(not _has_store(), reason="no ingested store")


def test_catalog_lists_twelve_skills():
    d = client.get("/api/catalog").json()
    assert len(d["skills"]) == 12
    assert any(r["id"] == "default" for r in d["reports"])


def test_options_populated():
    d = client.get("/api/options").json()
    assert d["months"] and d["suppliers"] and d["items"]
    assert {"code", "name"} <= set(d["suppliers"][0])


def test_default_report_zero_tokens_when_not_narrating():
    d = client.post("/api/report", json={"report_id": "default", "narrate": False}).json()
    assert [r["skill_id"] for r in d["results"]] == \
        ["purchase_overview", "monthly_purchase_trend", "supplier_spend", "item_price_mom"]
    assert d["meta"]["tokens"] == 0
    assert d["narration"] is None


def test_single_skill_report():
    d = client.post("/api/report",
                    json={"skill_id": "supplier_spend", "params": {"top_n": 5}, "narrate": False}).json()
    assert len(d["results"]) == 1
    assert len(d["results"][0]["tables"][0]["rows"]) == 5


def test_vendor_requires_item_code_422():
    r = client.post("/api/report", json={"skill_id": "vendor_price_comparison", "narrate": False})
    assert r.status_code == 422


def test_unknown_skill_404():
    r = client.post("/api/report", json={"skill_id": "nope", "narrate": False})
    assert r.status_code == 404


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200
    assert "Purchase Finance Dashboard" in r.text


# --- NL routing robustness (no live LLM: route_question is monkeypatched) ---

def test_coerce_params_drops_junk():
    from app.main import _coerce_params
    from app.skills.standard import TopNParams
    clean, err = _coerce_params(TopNParams, {"top_n": "{}", "bogus": 1})
    assert err is None and clean == {}          # junk + unknown dropped -> defaults used


def test_coerce_params_keeps_valid():
    from app.main import _coerce_params
    from app.skills.standard import TopNParams
    clean, err = _coerce_params(TopNParams, {"top_n": 5})
    assert err is None and clean == {"top_n": 5}


def test_coerce_params_flags_missing_required():
    from app.main import _coerce_params
    from app.skills.price import VendorPriceComparison
    clean, err = _coerce_params(VendorPriceComparison.Params, {"item_code": "{}"})
    assert err is not None                       # required item_code still missing


def test_ask_recovers_from_junk_params(monkeypatch):
    # simulate the model returning junk params for a valid question (new multi-route shape)
    monkeypatch.setattr("app.main.llm.available", lambda: True)
    monkeypatch.setattr("app.main.llm.route_question",
                        lambda q, c: {"routes": [{"skill_id": "supplier_spend",
                                                  "params": {"top_n": "{}"}}],
                                      "confidence": 0.9, "tokens": 0})
    d = client.post("/api/ask", json={"question": "total spend per supplier", "narrate": False}).json()
    assert "needs_input" not in d                # runs instead of erroring
    assert d["results"][0]["skill_id"] == "supplier_spend"
    assert d["routed"]["skills"] == ["supplier_spend"]   # junk stripped, defaults applied


def test_ask_asks_for_required_param(monkeypatch):
    monkeypatch.setattr("app.main.llm.available", lambda: True)
    monkeypatch.setattr("app.main.llm.route_question",
                        lambda q, c: {"routes": [{"skill_id": "vendor_price_comparison",
                                                  "params": {}}],
                                      "confidence": 0.9, "tokens": 0})
    d = client.post("/api/ask", json={"question": "vendor prices", "narrate": False}).json()
    assert d["needs_input"] is True
    assert d["skill_id"] == "vendor_price_comparison"
