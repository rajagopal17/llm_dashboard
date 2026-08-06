# 0001 — Reuse dynamic_dashboard's Python skills as the execution engine

- Status: accepted
- Date: 2026-08-06

## Context

Three sibling dashboards already exist for the same raw-material purchase data:

- `dynamic_dashboard` — a FastAPI app with 11 pure **Python skill classes**
  (`run(df, params) -> SkillResult`), a form path (`/api/report`) and an LLM natural-language
  path (`/api/ask`) that routes a question to a skill. No Docker.
- `skill_dashboard` — a FastAPI metric-registry app plus 6 **markdown Claude Skills**
  (`metric-*/SKILL.md`) authored by `kpi-creator`. Has Docker, but only a static metric selector.
- `idashboard` — an empty stub.

The new `llm_dashboard` must offer **two options** (a static selection-criterion path and a
dynamic LLM path), reuse existing skills without authoring new ones, and run on Docker. The word
"skill" was overloaded across these repos: an executable Python class, a markdown playbook, and
the informal "static/dynamic skill" of the request.

## Decision

Use `dynamic_dashboard`'s **Python skill classes as the executable engine**, copied verbatim into
`llm_dashboard` (no new skills authored, no cross-folder imports). Retain `skill_dashboard`'s 6
markdown playbooks as **background knowledge for the LLM only** — condensed into the routing and
narration prompts, never executed and never shown verbatim to the user.

## Alternatives considered

- **Make `skill_dashboard`'s metric skills the engine.** Rejected: they are markdown playbooks,
  not directly runnable by a web request, and the app has only a static selector — it would mean
  building the LLM path from scratch, which `dynamic_dashboard` already has and tests.
- **Merge both engines.** Rejected: the two use different canonical schemas
  (`gross_amount_dc`/`item_desc` vs `net_amount`/`item_description`) and different metric sets;
  reconciling them is new work with no payoff for this deliverable.

## Consequences

- The LLM and form paths come nearly for free — `dynamic_dashboard` already implements both, so
  the remaining work is Docker, the mode toggle, multi-skill routing, and playbook injection.
- The playbooks' schema mismatch with the engine is harmless because they contribute prose hints
  only, not columns or numbers.
- We inherit `dynamic_dashboard`'s canonical schema and ingest config as the project's own.
