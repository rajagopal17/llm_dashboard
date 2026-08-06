# llm_dashboard

An interactive finance dashboard over the raw-material purchase register. It offers **two
options** on one page:

- **Build from criteria** (static): pick a report or skill and set filters drawn from your data
  (months, suppliers, items). Deterministic, no LLM needed.
- **Ask in plain English** (dynamic): type a requirement; an LLM routes it to **1–3** execution
  skills, runs them, and writes one summary. Every number comes only from the executed skills —
  the LLM never invents figures.

See [CONTEXT.md](CONTEXT.md) for the vocabulary and [docs/adr](docs/adr) for the two key
architectural decisions.

## Architecture

```
source/*.xlsx  --app.ingest-->  data/purchases.parquet + data/_meta.json
                                        |
                                 app.data.provider (cached by data_version)
                                        |
                                 app/skills/*.py   (11 pure, deterministic KPI/table skills)
                                        |
              app/reports.py  (bundles skills; one narration call)
                 |                                   ^
   /api/report (static form)          /api/ask (LLM routes to 1–3 skills)
                                                     |
                              app/llm.py  route_question + narrate
                                                     ^
                              app/knowledge.py  (6 metric playbooks -> LLM background only)
```

- **Skills** are pure `run(df, params) -> SkillResult` — no I/O, no LLM inside a skill. Ported
  verbatim from `dynamic_dashboard`; **no new skills were authored**.
- **Playbooks** (`knowledge/playbooks/*.md`, from `skill_dashboard`) are condensed into the
  routing and narration prompts as background domain knowledge. They are never executed and
  never shown to the user.
- **LLM is optional.** With no `OPENAI_API_KEY` the static option works fully; the dynamic
  option reports that it needs a key.

## Run on Docker

```bash
docker compose up --build
```

Then open <http://localhost:8090>. The container ingests `./source` at startup, so **dropping a
new `*Raw Material Purchases*.xlsx` (or a new monthly sheet) into `source/` and restarting
refreshes the data** — no rebuild, no code change.

- Host port **8090** → container 8000 (8000/8080 are taken on the host; change in
  `docker-compose.yml`).
- The OpenAI key/model come from `.env` (`env_file`), never baked into the image. Copy
  `.env.example` to `.env` to set them.

## Run locally (without Docker)

```bash
pip install -r requirements.txt
python -m app.ingest
uvicorn app.main:app --reload --port 8090
```

## Test

```bash
python -m app.ingest        # tests that assert real numbers need the canonical store
python -m pytest -q
```

LLM routing is unit-tested with a fake client and monkeypatched endpoints, so the suite needs no
API key.

## Adding more data later

Drop additional workbooks matching `*Raw Material Purchases*.xlsx` into `source/` (or add monthly
sheets like `Jul 26` to an existing one) and restart the container. The column map lives in
`app/config/ingestion.yaml` and only changes if the ERP export layout itself changes.
