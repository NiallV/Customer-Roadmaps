"""
test_disclosure.py — Tests for the disclosure classification filter.

Architecture doc rule: internal items NEVER reach customer-facing output.
Requirement 4 from the problem statement.
"""

import pytest


def test_public_items_always_included(all_initiatives):
    """All 'public' initiatives should pass through the filter."""
    from roadmap.disclosure import filter_initiatives

    filtered = filter_initiatives(all_initiatives, allow_limited=False)
    public_ids = {i.id for i in all_initiatives if i.disclosure == "public"}
    filtered_ids = {i.id for i in filtered}

    assert public_ids == filtered_ids, (
        "All public initiatives should appear in filtered output"
    )


def test_internal_items_always_excluded(all_initiatives):
    """'internal' initiatives must NEVER appear in any output."""
    from roadmap.disclosure import filter_initiatives

    # Without allow_limited
    filtered = filter_initiatives(all_initiatives, allow_limited=False)
    assert all(i.disclosure != "internal" for i in filtered), (
        "No internal item should appear with allow_limited=False"
    )

    # Even with allow_limited=True
    filtered_limited = filter_initiatives(all_initiatives, allow_limited=True)
    assert all(i.disclosure != "internal" for i in filtered_limited), (
        "No internal item should EVER appear even with allow_limited=True"
    )


def test_limited_items_excluded_by_default(all_initiatives):
    """'limited' items should NOT appear unless allow_limited=True."""
    from roadmap.disclosure import filter_initiatives

    limited_ids = {i.id for i in all_initiatives if i.disclosure == "limited"}
    if not limited_ids:
        pytest.skip("No limited initiatives in fixture data")

    filtered = filter_initiatives(all_initiatives, allow_limited=False)
    filtered_ids = {i.id for i in filtered}

    assert limited_ids.isdisjoint(filtered_ids), (
        "Limited items should NOT appear when allow_limited=False"
    )


def test_limited_items_included_when_flag_set(all_initiatives):
    """'limited' items SHOULD appear when allow_limited=True."""
    from roadmap.disclosure import filter_initiatives

    limited_ids = {i.id for i in all_initiatives if i.disclosure == "limited"}
    if not limited_ids:
        pytest.skip("No limited initiatives in fixture data")

    filtered = filter_initiatives(all_initiatives, allow_limited=True)
    filtered_ids = {i.id for i in filtered}

    assert limited_ids.issubset(filtered_ids), (
        "All limited items should appear when allow_limited=True"
    )


def test_roadmap_items_filter_removes_internal():
    """
    filter_roadmap_items must remove any 'internal' RoadmapItem that
    (should not exist but) slips through.
    """
    from roadmap.disclosure import filter_roadmap_items
    from roadmap.models import RoadmapItem

    items = [
        RoadmapItem(
            account_id="ACC-001",
            initiative_id="INIT-X",
            initiative_key="TAX-9999",
            summary="Public item",
            description="",
            capability_ids=[],
            quarter="2026 Q3",
            disclosure="public",
            confidence="High",
        ),
        RoadmapItem(
            account_id="ACC-001",
            initiative_id="INIT-Y",
            initiative_key="TAX-9998",
            summary="Limited item",
            description="",
            capability_ids=[],
            quarter="2026 Q3",
            disclosure="limited",
            confidence="High",
        ),
    ]

    # By default, only public
    filtered = filter_roadmap_items(items, allow_limited=False)
    assert len(filtered) == 1
    assert filtered[0].disclosure == "public"

    # With allow_limited
    filtered_all = filter_roadmap_items(items, allow_limited=True)
    assert len(filtered_all) == 2


def test_disclosure_filter_applied_before_assembly(sf_source, jira_source, capabilities):
    """
    End-to-end: generate_roadmap must not include any 'internal' items.
    INIT-014 (microservice rewrite) is internal — it must never appear in output.
    """
    from roadmap.generate import generate_roadmap

    items, _ = generate_roadmap(
        account_id="ACC-001",
        sf_source=sf_source,
        jira_source=jira_source,
        capabilities=capabilities,
        ai_layer=None,
        allow_limited=False,
        include_low_confidence=True,  # include everything else
    )

    internal_items = [i for i in items if i.disclosure == "internal"]
    assert not internal_items, (
        f"Internal items found in output: {[i.initiative_key for i in internal_items]}"
    )

    # Specifically confirm INIT-014 (internal) is absent
    init_014_items = [i for i in items if i.initiative_id == "INIT-014"]
    assert not init_014_items, "INIT-014 is internal and must never appear in roadmap output"
