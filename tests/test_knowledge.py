"""Playbook knowledge loads, is bounded, and is background-only (decision 4)."""
from app import knowledge


def test_playbooks_present():
    # The 6 metric playbooks were vendored under knowledge/playbooks/.
    assert knowledge.playbook_count() == 6


def test_domain_brief_nonempty_and_bounded():
    brief = knowledge.domain_brief()
    assert brief, "expected a non-empty domain brief from the playbooks"
    # Bounded so it never blows up the prompt.
    assert len(brief) <= 5000
    # Condensed content should mention real KPI vocabulary drawn from the playbooks.
    lowered = brief.lower()
    assert any(term in lowered for term in ("spend", "vendor", "supplier", "item"))


def test_domain_brief_has_no_frontmatter_or_endpoints():
    brief = knowledge.domain_brief()
    # Frontmatter and machine details are stripped — it's interpretation prose, not a spec.
    assert "disable-model-invocation" not in brief
    assert "/api/metrics" not in brief
