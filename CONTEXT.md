# CONTEXT — llm_dashboard

Ubiquitous language for the interactive LLM dashboard. Glossary only — no implementation
detail, no spec. Update the moment a term is resolved.

## Glossary

### Skill (execution skill)
An executable **Python skill class** in `app/skills/*.py`, ported verbatim from
`dynamic_dashboard`. Contract: `id`/`title`/`description`, a Pydantic `Params` model, and a
pure `run(df, params) -> SkillResult`. No I/O, no network, no LLM inside a skill — that is what
makes them deterministic and testable. This is the engine that produces every number and table.
There are 12: `purchase_overview`, `monthly_purchase_trend`, `supplier_spend`, `item_spend`,
`supplier_concentration`, `payment_status_summary`, `tax_tds_summary`, `item_price_mom`,
`item_price_volatility`, `price_index_cumulative`, `vendor_price_comparison`,
`purchase_price_variance`. **No new skills are authored** for this project.

### Metric playbook
A **markdown Claude Skill** (`metric-*/SKILL.md`) ported from `skill_dashboard`. Human-readable
prose: what a KPI means, thresholds, "actions when it fires", caveats. NOT executable by the web
app. Its role here is **background knowledge for the LLM** — context the model can draw on when
routing a question and when narrating results. It never runs; it is read.

### Option (dashboard mode)
The dashboard offers two options; the user picks either.
- **Static option** (a.k.a. *selection-criterion* path): the user selects a skill and fills
  parameters from controls populated by the actual data (months, suppliers, items). Deterministic,
  no LLM required.
- **Dynamic option** (a.k.a. *LLM* path): the user types a natural-language requirement; the LLM
  identifies which execution skill(s) to trigger and with what params, then those run.

### Canonical dataset
The single deduped purchase register (parquet) produced by ingesting the Excel file(s) in the
`source/` folder. All skills read this frame.

## Decisions
- Engine = `dynamic_dashboard` Python execution skills (see [ADR 0001]).
- Metric playbooks (`skill_dashboard`) are retained as LLM background knowledge only.
- UI = one page, mode toggle (Static ⟷ Dynamic), single shared results renderer.
- Dynamic option routes to **1–3** execution skills (multi-skill). All numbers come **only**
  from executed skills; the LLM never invents figures. Playbooks add interpretation, not data.
- The 6 metric playbooks are injected as a condensed "domain knowledge" string into the
  `route_question` and `narrate` prompts only — never shown to the user (background-only).
- Ingestion pipeline (`ingest.py` + `ingestion.yaml` + `data.py`) ported verbatim from
  `dynamic_dashboard`. Runs **at container startup** against a mounted `source/` volume, then
  uvicorn starts. Dropping a new monthly Excel + restart refreshes data (no image rebuild).
- Docker = single `dashboard` service (python:3.11-slim), `env_file: .env` for the OpenAI key
  (never baked in), volumes `./source` and `./data`, host port 8090→8000 (8000/8080 taken on host). No Redis (dropped from
  requirements too). App degrades gracefully with no key: static option works, dynamic asks for key.
- Standalone repo: `dynamic_dashboard/app/*` copied in verbatim (no cross-folder imports). The 6
  playbooks copied as flat markdown under `knowledge/playbooks/`, read at startup by `knowledge.py`.
- Ported test suite + new tests for multi-skill routing and playbook injection; LLM mocked in
  tests. One live `/api/ask` smoke-test at the end using the real key.
- **Out of scope:** charts/graphs (KPIs + tables only), auth. **In scope for later:** additional
  Excel files dropped into `source/` are auto-ingested at startup via the config glob (multi-file).
