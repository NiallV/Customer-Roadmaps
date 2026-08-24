"""
export.py — Markdown deck export from a fixed template.

Generates a Markdown file that a CSM can review and then share with a customer.
Structure:
  - Cover: account name, date, CSM
  - Executive summary
  - Roadmap table by quarter
  - Evidence appendix (one section per item)
  - Gap analysis (if gap data is provided)
  - Disclaimers

The template is fixed so every export has the same shape.
"""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import List, Optional

from roadmap.models import RoadmapItem, EvidenceRecord
from roadmap.gaps import GapResult
from roadmap.models import Capability
from roadmap.evidence import format_evidence, summarise_evidence


_DISCLAIMER = (
    "> **Disclaimer:** This roadmap is generated from product and commercial records "
    "for the purpose of customer conversation planning. "
    "It is not a contractual commitment. Release timings are expressed as quarters "
    "and are subject to change. Items marked **Limited** are for CSM context only "
    "and should not be shared externally without approval."
)


def render_markdown(
    account_id: str,
    account_name: str,
    csm_email: str,
    items: List[RoadmapItem],
    capabilities: List[Capability],
    gap_result: Optional[GapResult] = None,
    warnings: Optional[List[str]] = None,
) -> str:
    """
    Render the full roadmap as Markdown.

    Parameters
    ----------
    account_id:    Salesforce Account ID
    account_name:  human name for the account
    csm_email:     CSM who owns this account
    items:         assembled RoadmapItems (already filtered by disclosure + confidence)
    capabilities:  full capability list (for gap section display names)
    gap_result:    optional GapResult for the gap analysis section
    warnings:      optional list of data quality warnings to include

    Returns a single Markdown string.
    """
    today = datetime.date.today().strftime("%d %B %Y")
    cap_index = {cap.id: cap for cap in capabilities}

    lines: List[str] = []

    # --- Cover ---
    lines += [
        f"# Customer Roadmap: {account_name}",
        f"",
        f"**Account ID:** {account_id}  ",
        f"**Prepared by:** {csm_email}  ",
        f"**Generated:** {today}  ",
        f"",
        _DISCLAIMER,
        f"",
        "---",
        "",
    ]

    # --- Data quality warnings ---
    if warnings:
        lines += ["## ⚠️ Data Quality Notices", ""]
        for w in warnings:
            lines.append(f"- {w}")
        lines += ["", "---", ""]

    # --- Roadmap table ---
    lines += ["## Roadmap", ""]

    if not items:
        lines.append("*No roadmap items found for this account with the current capability map.*")
        lines += ["", "---", ""]
    else:
        # Group by quarter
        by_quarter: dict = {}
        for item in items:
            by_quarter.setdefault(item.quarter, []).append(item)

        for quarter in sorted(by_quarter.keys()):
            lines += [f"### {quarter}", ""]
            lines += [
                "| Initiative | Summary | Capabilities | Confidence | Evidence |",
                "| --- | --- | --- | --- | --- |",
            ]
            for item in by_quarter[quarter]:
                cap_names = ", ".join(
                    cap_index[cid].name for cid in item.capability_ids if cid in cap_index
                )
                ev_summary = summarise_evidence(item.evidence)
                lines.append(
                    f"| [{item.initiative_key}](#{item.initiative_key.lower()}) "
                    f"| {item.summary} "
                    f"| {cap_names} "
                    f"| **{item.confidence}** "
                    f"| {ev_summary} |"
                )
            lines += [""]

        lines += ["---", ""]

    # --- Gap analysis ---
    if gap_result and gap_result.gap_caps:
        lines += ["## Gap Analysis", ""]
        lines.append(
            f"The following capabilities are held by {len(gap_result.peer_account_ids)} "
            f"peer account(s) in the same segment but are **not** currently entitled "
            f"by {account_name}:"
        )
        lines += [""]

        for cap_id in gap_result.ranked_gaps:
            cap = cap_index.get(cap_id)
            if cap:
                lines.append(f"- **{cap.name}** — {cap.description}")

        lines += ["", "---", ""]

    # --- Evidence appendix ---
    lines += ["## Evidence Appendix", ""]
    lines.append(
        "Every roadmap item above is backed by the source records listed below. "
        "Nothing appears without provenance."
    )
    lines += [""]

    for item in items:
        lines += [
            f"### {item.initiative_key}",
            f"**{item.summary}**  ",
            f"Quarter: {item.quarter} | Confidence: **{item.confidence}** | Disclosure: {item.disclosure}",
            "",
            f"{item.description}",
            "",
        ]

        if item.narrative:
            lines += [
                f"> *AI narrative:* {item.narrative}",
                "",
            ]

        lines += ["**Evidence:**", ""]
        for rec in item.evidence:
            lines.append(
                f"- `[{rec.source_system}]` **{rec.record_id}** ({rec.record_type}) "
                f"— {rec.confidence}"
                + (f": {rec.note}" if rec.note else "")
            )
        lines += [""]

    return "\n".join(lines)


def write_export(
    content: str,
    output_path: str,
) -> None:
    """Write the rendered Markdown to a file."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"Exported to {path}")
