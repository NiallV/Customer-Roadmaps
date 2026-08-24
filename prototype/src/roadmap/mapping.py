"""
mapping.py — Capability → Initiative resolution.

Implements the Hybrid Option E mapping strategy from section 5:
  - Curated links (human-approved in capability_map.yaml) resolve at High confidence.
  - Un-curated links resolve at Medium confidence and go to the review queue.
  - Unmapped initiatives are collected for the coverage report.
  - AI suggestions (from ai.py) can propose new links; accepted ones are written
    back to capability_map.yaml as curated facts.

This file NEVER touches entitlement data — only capability-to-initiative joins.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set

import yaml

from roadmap.models import Capability, Initiative, EvidenceRecord
from roadmap.ai import _tokenise as _ai_tokenise


# Path to the live capability map YAML (for write-back of accepted suggestions)
_CAP_MAP_PATH = (
    Path(__file__).parent.parent.parent / "data" / "capability_map.yaml"
)


@dataclass
class MappedInitiative:
    """
    An initiative resolved to one or more capabilities.
    """
    initiative_id: str
    capability_ids: List[str]
    confidence: str               # "High" | "Medium" | "Low"
    evidence: List[EvidenceRecord] = field(default_factory=list)
    source: str = "curated"


@dataclass
class SuggestedLink:
    """
    An AI-suggested capability→initiative link awaiting human review.
    """
    capability_id: str
    capability_name: str
    initiative_id: str
    initiative_key: str
    initiative_summary: str
    confidence: str               # Always "Low" or "Medium" for AI suggestions
    similarity_score: float       # 0.0 – 1.0 (keyword overlap or embedding cosine)
    rationale: str                # Why the model thinks these are related
    source: str = "suggested"


def build_initiative_index(
    capabilities: List[Capability],
    initiatives: List[Initiative],
    ai_layer=None,                # Optional ai.SimilarityEngine instance
) -> Dict[str, MappedInitiative]:
    """
    Build a mapping from initiative_id → MappedInitiative.

    1. Walk all capability initiative_links in the capability map.
    2. For each initiative, check if it has at least one curated link (High)
       or only un-curated links (Medium).
    3. If ai_layer is provided and an initiative has no link at all, ask the
       AI to suggest a capability → put it in the suggestion queue (Low/Medium).

    Returns a dict keyed by initiative_id.
    """
    # Build inverted index: initiative_id → list of (capability, link)
    from collections import defaultdict
    inv: Dict[str, list] = defaultdict(list)

    for cap in capabilities:
        for link in cap.initiative_links:
            inv[link.initiative_id].append((cap, link))

    result: Dict[str, MappedInitiative] = {}

    for init in initiatives:
        links = inv.get(init.id, [])

        if not links:
            # No mapping at all — will appear in coverage report
            continue

        # Determine overall confidence: High if ANY link is curated, else Medium
        has_curated = any(link.curated for _, link in links)
        confidence = "High" if has_curated else "Medium"

        cap_ids = [cap.id for cap, _ in links]
        evidence = [
            EvidenceRecord(
                source_system="capability_map",
                record_id=cap.id,
                record_type="Capability",
                confidence=confidence,
                note=(
                    f"{'Curated' if link.curated else 'AI-suggested'} link: "
                    f"{cap.name} → {init.key} ({init.summary[:60]})"
                ),
            )
            for cap, link in links
        ]

        result[init.id] = MappedInitiative(
            initiative_id=init.id,
            capability_ids=cap_ids,
            confidence=confidence,
            evidence=evidence,
            source="curated" if has_curated else "suggested",
        )

    return result


def get_unmapped_initiatives(
    capabilities: List[Capability],
    initiatives: List[Initiative],
) -> List[Initiative]:
    """
    Return initiatives that appear in no capability's initiative_links.
    Used by the coverage command.
    """
    mapped_ids: Set[str] = set()
    for cap in capabilities:
        for link in cap.initiative_links:
            mapped_ids.add(link.initiative_id)

    return [i for i in initiatives if i.id not in mapped_ids]


def get_unmapped_skus(
    capabilities: List[Capability],
    all_sku_ids: List[str],
) -> List[str]:
    """
    Return SKU IDs that appear in no capability's sku_links.
    Used by the coverage command.
    """
    mapped_ids: Set[str] = set()
    for cap in capabilities:
        for link in cap.sku_links:
            mapped_ids.add(link.sku_id)

    return [s for s in all_sku_ids if s not in mapped_ids]


def build_suggestion_queue(
    capabilities: List[Capability],
    initiatives: List[Initiative],
    ai_layer=None,
) -> List[SuggestedLink]:
    """
    For each unmapped initiative, ask the AI layer (or keyword fallback)
    to suggest the best-matching capability.

    Returns a list of SuggestedLink objects for the 'review' command.
    """
    # Internal planning work is not a customer capability candidate and should
    # not enter the review queue even when it shares generic delivery terms.
    unmapped = [
        initiative for initiative in get_unmapped_initiatives(capabilities, initiatives)
        if initiative.disclosure != "internal"
    ]
    if not unmapped:
        return []

    suggestions: List[SuggestedLink] = []

    for init in unmapped:
        if ai_layer is not None:
            # Delegate to the AI layer (could be LLM or keyword fallback)
            ranked = ai_layer.rank_capabilities_for_initiative(
                initiative_summary=init.summary,
                initiative_description=init.description,
                capabilities=capabilities,
            )
        else:
            # Fallback: simple keyword overlap scoring
            ranked = _keyword_rank(init, capabilities)

        # Offline scores are calibrated against the fixture set: .35 marks a
        # useful Medium semantic match, .15-.34 remains Low for review, and
        # High is reserved for curated links. Below .15 is noise and omitted.
        if ranked:
            best_cap, score, rationale = ranked[0]
            if score >= 0.15:
                suggestions.append(
                    SuggestedLink(
                        capability_id=best_cap.id,
                        capability_name=best_cap.name,
                        initiative_id=init.id,
                        initiative_key=init.key,
                        initiative_summary=init.summary,
                        confidence="Medium" if score >= 0.35 else "Low",
                        similarity_score=round(score, 3),
                        rationale=rationale,
                    )
                )

    return suggestions


def accept_suggestion(suggestion: SuggestedLink) -> None:
    """
    Write an accepted AI suggestion back to capability_map.yaml as a curated fact.

    This implements the "monotonic improvement" principle from section 5:
    accepted suggestions become High-confidence curated links on next run.
    """
    with _CAP_MAP_PATH.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)

    for cap_entry in data.get("capabilities", []):
        if cap_entry["id"] == suggestion.capability_id:
            # Ensure the initiatives list exists
            if "initiatives" not in cap_entry or cap_entry["initiatives"] is None:
                cap_entry["initiatives"] = []

            # Don't duplicate
            existing_ids = [
                link["initiative_id"] for link in cap_entry["initiatives"]
            ]
            if suggestion.initiative_id not in existing_ids:
                cap_entry["initiatives"].append(
                    {
                        "initiative_id": suggestion.initiative_id,
                        "curated": True,  # human accepted it → now a curated fact
                        "rationale": suggestion.rationale,
                    }
                )
            break

    with _CAP_MAP_PATH.open("w", encoding="utf-8") as fh:
        yaml.dump(data, fh, allow_unicode=True, sort_keys=False)


# ---------------------------------------------------------------------------
# Private: keyword-overlap fallback scorer
# ---------------------------------------------------------------------------

def _keyword_rank(
    initiative: Initiative,
    capabilities: List[Capability],
) -> List[tuple]:
    """
    Score each capability against an initiative using simple token overlap.
    Returns [(Capability, score, rationale), ...] sorted descending by score.

    This is the DEFAULT offline fallback — no API key required.
    """
    # Combine initiative text into one bag of words
    init_tokens = _tokenise(
        initiative.summary + " " + initiative.description + " " + " ".join(initiative.labels)
    )

    results = []
    for cap in capabilities:
        cap_tokens = _tokenise(cap.name + " " + cap.description)
        if not cap_tokens:
            continue

        overlap = init_tokens & cap_tokens
        score = len(overlap) / (len(cap_tokens) + 1e-9)

        if overlap:
            rationale = (
                f"Shared product concepts ({len(overlap)}): "
                + ", ".join(sorted(overlap)[:5])
            )
        else:
            rationale = "No keyword overlap found."

        results.append((cap, score, rationale))

    results.sort(key=lambda x: (-x[1], x[0].id))
    return results


def _tokenise(text: str) -> set:
    """Lower-case, remove punctuation, split on whitespace, drop short words."""
    return _ai_tokenise(text)
