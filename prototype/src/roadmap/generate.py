"""
generate.py — Assembles RoadmapItems for one account.

This is the main pipeline orchestrator.  It calls the other modules in order:
  1. Resolve entitlements (entitlements.py)
  2. Get initiatives from Jira source
  3. Filter by disclosure (disclosure.py) BEFORE assembling items
  4. Match initiatives to the account via capability map (mapping.py)
  5. Add evidence records (evidence.py)
  6. Optionally enrich with AI narrative (ai.py)
  7. Exclude Low-confidence items from customer-facing output

AI may ONLY write to the `narrative` field of RoadmapItem.
It cannot touch entitlements, capability_ids, quarter, or evidence.
"""

from __future__ import annotations

import json
from typing import Dict, List, Optional, Tuple

from roadmap.models import (
    Account, Capability, Initiative, RoadmapItem, EvidenceRecord,
)
from roadmap.sources.base import SalesforceSource, JiraSource
from roadmap.entitlements import resolve_entitlements, EntitlementResolution
from roadmap.mapping import build_initiative_index
from roadmap.disclosure import filter_initiatives
from roadmap.evidence import confidence_from_evidence
from roadmap.sources.fixtures import load_engagement_notes


def generate_roadmap(
    account_id: str,
    sf_source: SalesforceSource,
    jira_source: JiraSource,
    capabilities: List[Capability],
    ai_layer=None,
    allow_limited: bool = False,
    include_low_confidence: bool = False,
) -> Tuple[List[RoadmapItem], EntitlementResolution]:
    """
    Generate a list of RoadmapItems for one account.

    Returns (items, entitlement_resolution) so the caller can also display
    the evidence and warnings from the commercial join.

    Parameters
    ----------
    account_id:             the account to generate for
    sf_source:              Salesforce data source (fixture or real)
    jira_source:            Jira data source (fixture or real)
    capabilities:           loaded capability map
    ai_layer:               optional SimilarityEngine (None = offline)
    allow_limited:          include 'limited' disclosure items (CSM view only)
    include_low_confidence: include Low-confidence items in output (default: False)
                            Low items are always excluded from customer-facing export.
    """
    # --- Step 1: Resolve entitlements ---
    resolution = resolve_entitlements(account_id, sf_source, capabilities)

    if not resolution.capability_ids:
        # No capabilities found — return empty roadmap with warnings intact
        return [], resolution

    # --- Step 2: Get all initiatives ---
    all_initiatives: List[Initiative] = jira_source.get_initiatives()

    # --- Step 3: Filter by disclosure BEFORE anything else ---
    # 'internal' items are NEVER assembled into RoadmapItems.
    visible_initiatives = filter_initiatives(all_initiatives, allow_limited=allow_limited)

    # --- Step 4: Build initiative → capability mapping ---
    initiative_map = build_initiative_index(capabilities, visible_initiatives, ai_layer)

    # --- Step 5: Load engagement notes for evidence enrichment ---
    all_notes = load_engagement_notes()
    account_notes = [n for n in all_notes if n.get("AccountId") == account_id]

    # --- Step 6: Assemble RoadmapItems ---
    items: List[RoadmapItem] = []

    for initiative in visible_initiatives:
        mapped = initiative_map.get(initiative.id)
        if mapped is None:
            continue  # no capability link → not relevant to this account

        # Check if ANY of the initiative's capabilities are entitled by this account
        relevant_caps = [
            cap_id for cap_id in mapped.capability_ids
            if cap_id in resolution.capability_ids
        ]
        if not relevant_caps:
            continue  # account doesn't hold any of these capabilities

        # Gather evidence for this item
        item_evidence = list(resolution.evidence)  # start with entitlement evidence
        item_evidence.extend(mapped.evidence)       # add capability map evidence

        # Add engagement note evidence if any notes mention these capabilities
        cap_names = _get_cap_names(relevant_caps, capabilities)
        for note in account_notes:
            note_body = note.get("Body", "").lower()
            if any(cname.lower()[:12] in note_body for cname in cap_names):
                item_evidence.append(
                    EvidenceRecord(
                        source_system="engagement_notes",
                        record_id=note["Id"],
                        record_type="EngagementNote",
                        confidence="Medium",
                        note=f"{note['Type']} on {note['Date']}: {note['Subject']}",
                    )
                )

        # Compute overall confidence
        confidence = confidence_from_evidence(item_evidence)

        # Normalise quarter format: "2026.Q3" → "2026 Q3"
        quarter = initiative.fix_version.replace(".", " ")

        item = RoadmapItem(
            account_id=account_id,
            initiative_id=initiative.id,
            initiative_key=initiative.key,
            summary=initiative.summary,
            description=initiative.description,
            capability_ids=relevant_caps,
            quarter=quarter,
            disclosure=initiative.disclosure,
            confidence=confidence,
            evidence=item_evidence,
            narrative="",  # AI fills this below — nothing else changes
            source=mapped.source,
        )
        items.append(item)

    # --- Step 7: Optionally generate AI narrative ---
    # AI ONLY writes to item.narrative — nothing structural changes.
    if ai_layer is not None:
        accounts = sf_source.get_accounts()
        account_name = next((a.name for a in accounts if a.id == account_id), account_id)
        for item in items:
            item.narrative = ai_layer.generate_narrative(item, account_name)

    # --- Step 8: Exclude Low-confidence items unless explicitly requested ---
    if not include_low_confidence:
        items = [i for i in items if i.confidence != "Low"]

    # Sort by quarter then initiative key for deterministic ordering
    items.sort(key=lambda x: (x.quarter, x.initiative_key))

    return items, resolution


def _get_cap_names(cap_ids: List[str], capabilities: List[Capability]) -> List[str]:
    """Look up display names for a list of capability IDs."""
    index = {cap.id: cap.name for cap in capabilities}
    return [index[cid] for cid in cap_ids if cid in index]
