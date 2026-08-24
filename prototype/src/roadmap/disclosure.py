"""
disclosure.py — Disclosure classification filter.

Every initiative carries a disclosure classification:
    public    — can appear in any customer-facing export
    limited   — shown to the account's CSM for context, excluded from exports
                unless explicitly allowed by a flag
    internal  — NEVER shown to customers; filtered out before any output

This module enforces that filter.  It is called by generate.py BEFORE
RoadmapItems are assembled, so restricted items never reach the output stage.

Architecture doc reference: section 3 ("One control deserves to be called out
separately…") and section 6 (confidence banding).
"""

from __future__ import annotations

from typing import List

from roadmap.models import Initiative, RoadmapItem


# Ordered from most to least permissive.
DISCLOSURE_LEVELS = ["public", "limited", "internal"]


def filter_initiatives(
    initiatives: List[Initiative],
    allow_limited: bool = False,
) -> List[Initiative]:
    """
    Return only the initiatives that may appear in output.

    Parameters
    ----------
    initiatives:    the full list of initiatives from the Jira source
    allow_limited:  if True, include 'limited' items (for CSM working view);
                    if False (default), only 'public' items are returned

    'internal' items are ALWAYS excluded.
    """
    allowed = {"public"}
    if allow_limited:
        allowed.add("limited")

    return [i for i in initiatives if i.disclosure in allowed]


def filter_roadmap_items(
    items: List[RoadmapItem],
    allow_limited: bool = False,
) -> List[RoadmapItem]:
    """
    Filter assembled RoadmapItems by disclosure level.
    'internal' items should never have been assembled (generate.py prevents it),
    but this is a belt-and-suspenders check.
    """
    allowed = {"public"}
    if allow_limited:
        allowed.add("limited")

    filtered = [item for item in items if item.disclosure in allowed]

    # Belt-and-suspenders: assert no internal items slipped through
    for item in filtered:
        assert item.disclosure != "internal", (
            f"INTERNAL item {item.initiative_key} reached the output filter — "
            "this is a bug in generate.py."
        )

    return filtered
