# 0002 — LLM boundary: multi-skill routing, facts only from skills

- Status: accepted
- Date: 2026-08-06

## Context

The dynamic option lets a user type a natural-language requirement and have the LLM decide what to
run. Two questions shape how much authority the LLM gets: how many skills a question may trigger,
and whether the LLM may produce numbers of its own. `dynamic_dashboard` today routes to exactly
one skill and lets the LLM only *narrate* facts it is handed. The request's wording
("skill/skills") implies more than one skill per question.

## Decision

- The router returns an **ordered list of 1–3** `{skill_id, params}`; the app executes all of them
  and stacks the result panels, then writes **one** narration over the combined facts.
- **All numbers come only from executed skills.** The LLM never invents or infers figures. It
  routes, and it narrates facts it is given. Metric playbooks may shape *interpretation*
  (what a movement means, what to do about it) but never supply data.
- Cap at 3 to bound latency, token cost, and UI noise.

## Alternatives considered

- **Single-skill routing (status quo).** Rejected: multi-part questions ("how did prices move and
  who drove spend?") genuinely need two skills; single routing forces a lossy closest-match.
- **Let the LLM compose a free-form answer beyond the skills' numbers.** Rejected: it breaks the
  trust guarantee — every figure on screen must be traceable to a deterministic skill. This is the
  property that makes the dashboard auditable.

## Consequences

- `reports.build_report` already accepts a list of skill ids, so the plumbing largely exists; the
  change is the LLM response schema (array) and the `/api/ask` handler.
- Confidence gating and required-param fallback still bounce ambiguous questions to the form.
- A wrong figure can only ever be a skill bug, never a hallucination — narrowing where to look
  when a number is disputed.
