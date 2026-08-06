"""Multi-skill LLM routing (ADR 0002) — parsing/capping is unit-tested with a fake OpenAI
client (no network); the /api/ask endpoint is tested with routing monkeypatched, so no key is
needed. Report-building assertions skip when no canonical store has been ingested.
"""
import json

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.main import app
from app.skills import catalog

client = TestClient(app)


# --------------------------------------------------------------- fake OpenAI plumbing
class _Msg:
    def __init__(self, content):
        self.message = type("M", (), {"content": content})


class _Resp:
    def __init__(self, content, tokens=42):
        self.choices = [_Msg(content)]
        self.usage = type("U", (), {"total_tokens": tokens})


class _FakeClient:
    def __init__(self, payload):
        self._payload = payload

        class _CC:
            def create(_self, **kw):
                return _Resp(json.dumps(payload))

        self.chat = type("Chat", (), {"completions": _CC()})()


def _use_fake(monkeypatch, payload):
    monkeypatch.setattr(llm, "_client", lambda: _FakeClient(payload))


# ----------------------------------------------------------------------- route_question
def test_route_parses_multiple_skills(monkeypatch):
    _use_fake(monkeypatch, {
        "routes": [
            {"skill_id": "monthly_purchase_trend", "params_json": "{}"},
            {"skill_id": "supplier_spend", "params_json": "{\"top_n\": 5}"},
        ],
        "confidence": 0.9,
    })
    out = llm.route_question("price trend and top suppliers", catalog())
    assert [r["skill_id"] for r in out["routes"]] == ["monthly_purchase_trend", "supplier_spend"]
    assert out["routes"][1]["params"] == {"top_n": 5}
    assert out["confidence"] == 0.9


def test_route_dedupes_and_caps_at_three(monkeypatch):
    _use_fake(monkeypatch, {
        "routes": [
            {"skill_id": "purchase_overview", "params_json": "{}"},
            {"skill_id": "purchase_overview", "params_json": "{}"},   # dup -> dropped
            {"skill_id": "supplier_spend", "params_json": "{}"},
            {"skill_id": "item_spend", "params_json": "{}"},
            {"skill_id": "supplier_concentration", "params_json": "{}"},  # 4th unique -> capped
        ],
        "confidence": 0.8,
    })
    out = llm.route_question("everything", catalog())
    ids = [r["skill_id"] for r in out["routes"]]
    assert ids == ["purchase_overview", "supplier_spend", "item_spend"]
    assert len(ids) == llm.MAX_ROUTED_SKILLS


def test_route_bad_params_json_falls_back_to_empty(monkeypatch):
    _use_fake(monkeypatch, {
        "routes": [{"skill_id": "purchase_overview", "params_json": "not json"}],
        "confidence": 0.7,
    })
    out = llm.route_question("overview", catalog())
    assert out["routes"][0]["params"] == {}


# --------------------------------------------------------- malformed-month hardening
def test_coerce_drops_malformed_month():
    from app.main import _coerce_params
    from app.skills.base import SkillParams
    # An LLM emitting a full date (extra '-') must not crash the skill: the optional filter is
    # dropped and the skill runs unfiltered on period.
    clean, err = _coerce_params(SkillParams, {"period_from": "2026-04-01"})
    assert err is None and "period_from" not in clean


def test_valid_month_label_kept():
    from app.main import _coerce_params
    from app.skills.base import SkillParams
    clean, err = _coerce_params(SkillParams, {"period_from": "Apr-26"})
    assert err is None and clean == {"period_from": "Apr-26"}


# ------------------------------------------------------------------------------ /api/ask
def test_ask_without_llm_asks_for_key(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: False)
    r = client.post("/api/ask", json={"question": "hi", "narrate": False})
    assert r.status_code == 200 and r.json()["needs_input"] is True


def _has_store():
    from app.data import provider
    try:
        provider.frame()
        return True
    except Exception:
        return False


def test_ask_runs_multiple_skills(monkeypatch):
    if not _has_store():
        pytest.skip("no ingested store — run `python -m app.ingest` first")
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "route_question", lambda q, c: {
        "routes": [{"skill_id": "monthly_purchase_trend", "params": {}},
                   {"skill_id": "supplier_spend", "params": {"top_n": 3}}],
        "confidence": 0.95, "tokens": 0,
    })
    r = client.post("/api/ask", json={"question": "trend and suppliers", "narrate": False})
    body = r.json()
    assert r.status_code == 200
    assert body.get("routed", {}).get("skills") == ["monthly_purchase_trend", "supplier_spend"]
    assert len(body["results"]) == 2


def test_ask_missing_required_param_bounces_to_form(monkeypatch):
    if not _has_store():
        pytest.skip("no ingested store — run `python -m app.ingest` first")
    monkeypatch.setattr(llm, "available", lambda: True)
    # vendor_price_comparison REQUIRES item_code; omitting it must send the user to the form.
    monkeypatch.setattr(llm, "route_question", lambda q, c: {
        "routes": [{"skill_id": "vendor_price_comparison", "params": {}}],
        "confidence": 0.9, "tokens": 0,
    })
    r = client.post("/api/ask", json={"question": "vendor prices", "narrate": False})
    body = r.json()
    assert body["needs_input"] is True
    assert body["skill_id"] == "vendor_price_comparison"
