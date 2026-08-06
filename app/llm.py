"""Thin LLM layer — the ONLY two places the app calls OpenAI (ticket 4 & 5).

1. narrate()        — 2-3 sentence summary over already-computed KPI facts (never rows).
2. route_question() — natural-language question -> {skill_id, params} via structured output.

Both degrade gracefully: with no OPENAI_API_KEY the app still serves numbers/tables; narration
is skipped and NL routing returns an unavailable signal (use the form).
"""
from __future__ import annotations

import json
import logging
import os
from functools import lru_cache

from . import knowledge

log = logging.getLogger("app.llm")

_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

# Up to this many skills may be triggered by a single natural-language question (ADR 0002).
MAX_ROUTED_SKILLS = 3

# Last LLM error message (e.g. invalid model), surfaced to callers/UI for diagnosis.
last_error: str | None = None


def _fail(where: str, exc: Exception):
    """Record + log an LLM failure so a bad model/key degrades instead of 500-ing."""
    global last_error
    last_error = f"{type(exc).__name__}: {exc}"
    log.warning("LLM %s failed: %s", where, last_error)


@lru_cache(maxsize=1)
def _client():
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        return None
    from openai import OpenAI
    return OpenAI(api_key=key)


def available() -> bool:
    return _client() is not None


# --------------------------------------------------------------------------- narration
def narrate(title: str, period: str, facts: dict) -> tuple[str | None, int]:
    """Return (narrative, tokens_used). (None, 0) if LLM unavailable."""
    client = _client()
    if client is None or not facts:
        return None, 0
    system = (
        "You are a procurement finance analyst. Write 2-3 plain-English sentences "
        "highlighting the most important figures and notable price movements from the facts "
        "given. Use only the numbers provided; do not invent or infer beyond them. "
        "Amounts are Indian Rupees (INR)."
    )
    brief = knowledge.domain_brief()
    if brief:
        system += (
            "\n\nBackground domain notes (use ONLY to interpret and prioritise — never introduce "
            "any number that is not in the facts):\n" + brief
        )
    user = json.dumps({"report": title, "period": period, "facts": facts}, ensure_ascii=False)
    try:
        resp = client.chat.completions.create(
            model=_MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            max_tokens=120,
            temperature=0.3,
        )
    except Exception as e:  # noqa: BLE001 - degrade gracefully on any API failure
        _fail("narrate", e)
        return None, 0
    text = (resp.choices[0].message.content or "").strip()
    tokens = resp.usage.total_tokens if resp.usage else 0
    return text, tokens


# --------------------------------------------------------------------------- NL routing
def _route_schema(skill_ids: list[str]) -> dict:
    """A question may map to 1-3 skills, each with its own params (ADR 0002)."""
    return {
        "name": "skill_route",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "routes": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "skill_id": {"type": "string", "enum": skill_ids},
                            # params carried as a JSON string so the strict schema stays closed;
                            # parsed + validated against each skill's Pydantic model afterwards.
                            "params_json": {"type": "string"},
                        },
                        "required": ["skill_id", "params_json"],
                    },
                },
                "confidence": {"type": "number"},
            },
            "required": ["routes", "confidence"],
        },
    }


def _parse_params(params_json: str | None) -> dict:
    try:
        params = json.loads(params_json or "{}")
    except json.JSONDecodeError:
        return {}
    return params if isinstance(params, dict) else {}


def route_question(question: str, catalog: list[dict]) -> dict | None:
    """Return {routes: [{skill_id, params}, ...], confidence, tokens} or None if LLM unavailable.

    `routes` holds 1..MAX_ROUTED_SKILLS entries — one per skill the question needs — deduped and
    capped. Each carries only the params the user actually specified.
    """
    client = _client()
    if client is None:
        return None
    skill_ids = [c["id"] for c in catalog]
    brief = [
        {"id": c["id"], "title": c["title"], "description": c["description"],
         "params": list(c["params_schema"].get("properties", {}))}
        for c in catalog
    ]
    system = (
        f"Map the user's purchasing question to 1-{MAX_ROUTED_SKILLS} available skills and their "
        "params. Return one route per distinct thing the question asks about — a single-topic "
        "question yields exactly one route; a multi-part question (e.g. price movement AND "
        "supplier spend) yields one route per part. Do not pad with unrelated skills. "
        "Only use listed skills and their param names. Months look like 'Apr-26'. "
        "Each route's params_json is a compact JSON object of param name -> value; include a param "
        "only when the user gave a concrete value, else use {}. Never invent placeholder values. "
        "Set confidence 0-1 for how sure you are overall."
    )
    kb = knowledge.domain_brief()
    if kb:
        system += ("\n\nBackground domain notes (to help you choose the right skills; do not treat "
                   "as params):\n" + kb)
    user = json.dumps({"question": question, "skills": brief}, ensure_ascii=False)
    try:
        resp = client.chat.completions.create(
            model=_MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format={"type": "json_schema", "json_schema": _route_schema(skill_ids)},
            temperature=0,
            max_tokens=400,
        )
        raw = json.loads(resp.choices[0].message.content)
    except Exception as e:  # noqa: BLE001 - degrade gracefully on any API failure
        _fail("route_question", e)
        return None

    routes: list[dict] = []
    seen: set[str] = set()
    for r in raw.get("routes", []):
        sid = r.get("skill_id")
        if not sid or sid in seen:
            continue
        seen.add(sid)
        routes.append({"skill_id": sid, "params": _parse_params(r.get("params_json"))})
        if len(routes) >= MAX_ROUTED_SKILLS:
            break
    if not routes:
        return None
    return {
        "routes": routes,
        "confidence": float(raw.get("confidence", 0.0)),
        "tokens": resp.usage.total_tokens if resp.usage else 0,
    }
