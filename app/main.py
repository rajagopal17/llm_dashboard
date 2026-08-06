"""FastAPI app (ticket 9): endpoints + light JS frontend.

Endpoints:
  GET  /api/catalog   -> skills + param schemas (drives the form and the NL router)
  GET  /api/options   -> dropdown values (months, suppliers, items)
  POST /api/report    -> {skill_id | report_id, params, narrate} -> Report
  POST /api/ask       -> {question, narrate} -> routed Report (or needs_input)

Run:  uvicorn app.main:app --reload
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # load .env before anything reads os.environ

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, ValidationError  # noqa: E402

from . import knowledge, llm, reports  # noqa: E402
from .data import provider  # noqa: E402
from .skills import catalog, get  # noqa: E402
from .skills.base import months_in_order  # noqa: E402

app = FastAPI(title="Dynamic Finance Dashboard")
STATIC = Path(__file__).parent / "static"


# ------------------------------------------------------------------- request models
class ReportRequest(BaseModel):
    skill_id: str | None = None
    report_id: str | None = None
    params: dict = {}
    narrate: bool = True


class AskRequest(BaseModel):
    question: str
    narrate: bool = True


_JUNK = (None, "", "{}", "[]", "null", {}, [])


def _coerce_params(params_cls, params: dict):
    """Keep only known, non-junk params; drop values that fail validation, falling back to
    defaults. Returns (clean_params, error) where error is a ValidationError only if a
    genuinely REQUIRED param is still missing/invalid."""
    fields = set(params_cls.model_fields)
    clean = {k: v for k, v in (params or {}).items() if k in fields and v not in _JUNK}
    try:
        params_cls(**clean)
        return clean, None
    except ValidationError as e:
        bad = {str(err["loc"][0]) for err in e.errors()}
        retry = {k: v for k, v in clean.items() if k not in bad}
        try:
            params_cls(**retry)          # succeeds if the bad keys were all optional
            return retry, None
        except ValidationError as e2:     # a required field is missing/invalid
            return retry, e2


# --------------------------------------------------------------------------- options
@lru_cache(maxsize=4)
def _options(data_version: str) -> dict:
    df = provider.frame()
    sup = (df[["supplier_code", "supplier_name"]].drop_duplicates()
           .sort_values("supplier_name"))
    itm = (df[["item_code", "item_desc"]].drop_duplicates().sort_values("item_code"))
    return {
        "months": months_in_order(df),
        "suppliers": [{"code": c, "name": n} for c, n in sup.itertuples(index=False)],
        "items": [{"code": c, "desc": d} for c, d in itm.itertuples(index=False)],
    }


# --------------------------------------------------------------------------- routes
@app.get("/api/catalog")
def api_catalog():
    return {"skills": catalog(), "reports": [
        {"id": rid, "title": r["title"], "skills": r["skills"]} for rid, r in reports.REPORTS.items()
    ], "llm_available": llm.available(),
        "playbooks": knowledge.playbook_count(),
        "max_routed_skills": llm.MAX_ROUTED_SKILLS}


@app.get("/api/options")
def api_options():
    try:
        return _options(provider.data_version)
    except FileNotFoundError:
        raise HTTPException(503, "No ingested data. Run `python -m app.ingest` first.")


@app.post("/api/report")
def api_report(req: ReportRequest):
    if req.report_id:
        rep = reports.REPORTS.get(req.report_id)
        if not rep:
            raise HTTPException(404, f"unknown report_id: {req.report_id}")
        skills, title = rep["skills"], rep["title"]
    elif req.skill_id:
        try:
            get(req.skill_id)
        except KeyError:
            raise HTTPException(404, f"unknown skill_id: {req.skill_id}")
        skills, title = [req.skill_id], None
    else:
        raise HTTPException(400, "provide skill_id or report_id")
    try:
        return reports.build_report(skills, req.params, narrate=req.narrate,
                                    report_id=req.report_id, title=title)
    except ValidationError as e:
        raise HTTPException(422, f"invalid params: {e.errors()}")
    except FileNotFoundError:
        raise HTTPException(503, "No ingested data. Run `python -m app.ingest` first.")


@app.post("/api/ask")
def api_ask(req: AskRequest):
    if not llm.available():
        return {"needs_input": True,
                "message": "Natural-language routing needs an OpenAI API key. Use the form instead."}
    routed = llm.route_question(req.question, catalog())
    if not routed:
        reason = f" ({llm.last_error})" if llm.last_error else ""
        return {"needs_input": True,
                "message": f"The language model call failed — check OPENAI_MODEL is a model your "
                           f"account can access. Use the form meanwhile.{reason}"}

    # The question may map to up to 3 skills (ADR 0002). Validate/coerce each independently:
    # the LLM sometimes emits junk/partial params, so drop unknown keys and values that fail
    # validation, falling back to defaults. A route whose REQUIRED params are still missing is a
    # "needs input" candidate; other, complete routes still run.
    valid: list[dict] = []
    needs: list[dict] = []
    for r in routed["routes"]:
        try:
            skill = get(r["skill_id"])
        except KeyError:
            continue
        clean, err = _coerce_params(skill.Params, r.get("params") or {})
        if err is not None:
            needs.append({"skill_id": r["skill_id"], "params": clean,
                          "fields": [str(e["loc"][0]) for e in err.errors()]})
        else:
            valid.append({"skill_id": r["skill_id"], "params": clean})

    if not valid:
        if needs:
            first = needs[0]
            return {"needs_input": True, "skill_id": first["skill_id"], "params": first["params"],
                    "confidence": routed.get("confidence"),
                    "message": f"Please complete the required fields in the form: "
                               f"{', '.join(first['fields'])}."}
        return {"needs_input": True,
                "message": "Could not match your question to a skill — use the form."}

    if routed["confidence"] < 0.5:
        first = valid[0]
        return {"needs_input": True, "skill_id": first["skill_id"], "params": first["params"],
                "confidence": routed["confidence"],
                "message": "Low confidence — please confirm in the form."}

    report = reports.build_multi_report(valid, narrate=req.narrate)
    report["routed"] = {"skills": [v["skill_id"] for v in valid],
                        "confidence": routed["confidence"]}
    if needs:  # some parts of the question couldn't be answered without more input
        report["routed"]["skipped"] = [n["skill_id"] for n in needs]
    return report


# --------------------------------------------------------------------------- frontend
@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
