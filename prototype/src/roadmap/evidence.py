"""
evidence.py — Provenance records and confidence band assignment.

Architecture doc rule: every roadmap item lists its source records.
Nothing appears without provenance.

Confidence bands (section 6):
    High   — link rests on a system foreign key OR a steward-approved (curated) mapping
    Medium — curated mapping exists but supporting evidence is partial
    Low    — AI-proposed, not yet reviewed; excluded from customer-facing export

This module provides helpers to:
  - Compute the overall confidence band for a RoadmapItem given its evidence list.
  - Format evidence records for display.
"""

from __future__ import annotations

from typing import List

from roadmap.models import EvidenceRecord, RoadmapItem


# Band hierarchy: index 0 is strongest
_BAND_ORDER = ["High", "Medium", "Low"]


def confidence_from_evidence(evidence: List[EvidenceRecord]) -> str:
    """
    Derive the single overall confidence band for a set of evidence records.

    Rule: the WEAKEST link sets the band for the item as a whole,
    unless there is at least one High-confidence record AND no Low records,
    in which case the band is Medium.

    In practice:
      - All High               → High
      - Mix of High and Medium → Medium
      - Any Low record         → Low
    """
    if not evidence:
        return "Low"

    bands = {rec.confidence for rec in evidence}

    if "Low" in bands:
        return "Low"
    if "Medium" in bands:
        return "Medium"
    return "High"


def format_evidence(evidence: List[EvidenceRecord], indent: int = 2) -> str:
    """
    Format a list of EvidenceRecords as a human-readable string for CLI output.

    Example output:
        [salesforce] ENT-001 (Entitlement) — High — Contract CON-001 → ...
    """
    pad = " " * indent
    lines = []
    for rec in evidence:
        lines.append(
            f"{pad}[{rec.source_system}] {rec.record_id} "
            f"({rec.record_type}) — {rec.confidence}"
            + (f"\n{pad}    {rec.note}" if rec.note else "")
        )
    return "\n".join(lines)


def summarise_evidence(evidence: List[EvidenceRecord]) -> str:
    """
    Return a one-line summary like "3 Salesforce + 2 capability_map records".
    Used in compact output modes.
    """
    from collections import Counter
    counts = Counter(rec.source_system for rec in evidence)
    parts = [f"{v} {k}" for k, v in sorted(counts.items())]
    return " + ".join(parts) if parts else "no evidence"
