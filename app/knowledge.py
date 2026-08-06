"""Playbook knowledge — background domain notes for the LLM only (ADR 0001, decision 4).

The 6 metric playbooks in `knowledge/playbooks/*.md` (ported from skill_dashboard) are
human-readable KPI notes: what a metric means, thresholds, actions, caveats. They are NEVER
executed and NEVER shown to the user. Here they are condensed into one bounded string that is
injected into the LLM's routing and narration prompts, so the model interprets questions and
results with domain awareness. All *numbers* still come only from executed skills.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

# knowledge/playbooks lives at the repo root, one level above app/.
PLAYBOOKS_DIR = Path(__file__).resolve().parents[1] / "knowledge" / "playbooks"

# Sections worth feeding the model; skip boilerplate like exact endpoints/columns.
_KEEP_HEADINGS = ("definition", "what this kpi means", "actions when this fires",
                  "thresholds", "caveats")
_PER_FILE_CAP = 700     # chars kept per playbook
_TOTAL_CAP = 5000       # chars for the whole brief (keeps prompt cost bounded)


def _strip_frontmatter(text: str) -> str:
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return parts[2]
    return text


def _condense(text: str) -> str:
    """Keep only the useful headed sections, collapse whitespace, cap length."""
    body = _strip_frontmatter(text)
    blocks: list[str] = []
    current_keep = False
    buf: list[str] = []

    def flush():
        if current_keep and buf:
            blocks.append(" ".join(" ".join(buf).split()))

    for line in body.splitlines():
        h = re.match(r"^#{1,3}\s+(.*)", line)
        if h:
            flush()
            buf = []
            title = h.group(1).strip().lower()
            current_keep = any(k in title for k in _KEEP_HEADINGS)
            if current_keep:
                buf.append(f"[{h.group(1).strip()}]")
        else:
            if current_keep:
                # Drop machine noise (endpoint / route lines) — this brief is interpretation prose.
                if "endpoint" in line.lower() or "/api/" in line:
                    continue
                buf.append(line)
    flush()
    joined = " ".join(blocks)
    return joined[:_PER_FILE_CAP].rstrip()


@lru_cache(maxsize=1)
def domain_brief() -> str:
    """One bounded string of condensed playbook knowledge, or '' if no playbooks are present."""
    if not PLAYBOOKS_DIR.exists():
        return ""
    parts: list[str] = []
    for md in sorted(PLAYBOOKS_DIR.glob("*.md")):
        name = md.stem.replace("metric-", "").replace("-", " ")
        condensed = _condense(md.read_text(encoding="utf-8"))
        if condensed:
            parts.append(f"- {name}: {condensed}")
    brief = "\n".join(parts)
    return brief[:_TOTAL_CAP].rstrip()


def playbook_count() -> int:
    return len(list(PLAYBOOKS_DIR.glob("*.md"))) if PLAYBOOKS_DIR.exists() else 0
