"""Report assembly (ticket 4): bundle skill results + one merged narration call."""
from __future__ import annotations

import time

from . import llm
from .data import provider
from .skills import run_skill

# The default report shown first (ticket 3).
DEFAULT_REPORT = ["purchase_overview", "monthly_purchase_trend", "supplier_spend", "item_price_mom"]
REPORTS = {"default": {"title": "Purchase dashboard", "skills": DEFAULT_REPORT}}


def build_report(skill_ids: list[str], params: dict | None, narrate: bool = True,
                 report_id: str | None = None, title: str | None = None) -> dict:
    t0 = time.perf_counter()
    df = provider.frame()
    dv = provider.data_version

    results = [run_skill(sid, params, df, dv) for sid in skill_ids]
    period = next((r.meta.get("period") for r in results if r.meta.get("period")), "—")
    title = title or (results[0].title if len(results) == 1 else "Report")

    narration, tokens, narration_error = None, 0, None
    if narrate and llm.available():
        merged = {r.title: r.narration_facts for r in results}
        narration, tokens = llm.narrate(title, period, merged)
        if narration is None:
            narration_error = llm.last_error  # e.g. invalid model — numbers still returned

    return {
        "report_id": report_id,
        "title": title,
        "period": period,
        "results": [r.model_dump() for r in results],
        "narration": narration,
        "meta": {
            "data_version": dv,
            "cached": False,             # ticket 10 wraps this in Redis
            "tokens": tokens,
            "llm_available": llm.available(),
            "narration_error": narration_error,
            "ms": round((time.perf_counter() - t0) * 1000, 1),
        },
    }


def build_multi_report(routes: list[dict], narrate: bool = True) -> dict:
    """Build one report from several LLM-routed skills, each with its OWN params (ADR 0002).

    `routes` = [{"skill_id": str, "params": dict}, ...] (already validated/coerced by the caller).
    Differs from build_report, which applies one shared params dict to every skill — here each
    routed skill carries the params the LLM extracted for it. All numbers still come only from the
    executed skills; the single narration summarises their combined facts.
    """
    t0 = time.perf_counter()
    df = provider.frame()
    dv = provider.data_version

    results = [run_skill(r["skill_id"], r.get("params"), df, dv) for r in routes]
    period = next((r.meta.get("period") for r in results if r.meta.get("period")), "—")
    title = results[0].title if len(results) == 1 else "Answer"

    narration, tokens, narration_error = None, 0, None
    if narrate and llm.available():
        merged = {r.title: r.narration_facts for r in results}
        narration, tokens = llm.narrate(title, period, merged)
        if narration is None:
            narration_error = llm.last_error

    return {
        "report_id": None,
        "title": title,
        "period": period,
        "results": [r.model_dump() for r in results],
        "narration": narration,
        "meta": {
            "data_version": dv,
            "cached": False,
            "tokens": tokens,
            "llm_available": llm.available(),
            "narration_error": narration_error,
            "ms": round((time.perf_counter() - t0) * 1000, 1),
        },
    }
