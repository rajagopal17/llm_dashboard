"""Skill registry — self-registration + a single run entry point.

`catalog()` feeds both the form and the NL router (ticket 5).
`run_skill()` validates params, executes the pure skill, and auto-fills narration_facts.
"""
from __future__ import annotations

import pandas as pd

from .base import Skill, SkillResult, facts_from_kpis

_REGISTRY: dict[str, Skill] = {}


def register(cls):
    """Class decorator: instantiate and register a skill by its `id`."""
    inst = cls()
    if inst.id in _REGISTRY:
        raise ValueError(f"duplicate skill id: {inst.id}")
    _REGISTRY[inst.id] = inst
    return cls


def get(skill_id: str) -> Skill:
    if skill_id not in _REGISTRY:
        raise KeyError(f"unknown skill: {skill_id}")
    return _REGISTRY[skill_id]


def all_skills() -> list[Skill]:
    return list(_REGISTRY.values())


def catalog() -> list[dict]:
    """Machine-readable catalog for the form + NL router."""
    return [
        {
            "id": s.id,
            "title": s.title,
            "description": s.description,
            "params_schema": s.Params.model_json_schema(),
        }
        for s in all_skills()
    ]


def run_skill(skill_id: str, params: dict | None, df: pd.DataFrame,
              data_version: str | None = None) -> SkillResult:
    skill = get(skill_id)
    p = skill.Params(**(params or {}))
    result = skill.run(df, p)
    if not result.narration_facts:
        result.narration_facts = facts_from_kpis(result)
    result.meta.setdefault("filters", p.model_dump(exclude_none=True))
    if data_version:
        result.meta["data_version"] = data_version
    return result
