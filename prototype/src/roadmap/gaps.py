"""
gaps.py — Gap detection by set arithmetic (section 4 of the architecture doc).

Rule: gap detection is SET ARITHMETIC, not generation.
  gaps = peer_capabilities - account_capabilities

AI only RANKS the resulting set — it does not identify the gaps.

A "peer" is an account in the same segment (enterprise / mid-market).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Set

from roadmap.models import Account, Capability, EvidenceRecord
from roadmap.entitlements import EntitlementResolution


@dataclass
class GapResult:
    """
    The gap detection result for one account.

    account_id:         the account analysed
    account_caps:       capabilities this account already holds
    peer_caps:          union of capabilities held by peers in the same segment
    gap_caps:           peer_caps - account_caps (the gaps)
    peer_account_ids:   which accounts contributed to peer_caps
    ranked_gaps:        gap capability IDs ordered by relevance (AI or fallback)
    """
    account_id: str
    account_caps: Set[str] = field(default_factory=set)
    peer_caps: Set[str] = field(default_factory=set)
    gap_caps: Set[str] = field(default_factory=set)
    peer_account_ids: List[str] = field(default_factory=list)
    ranked_gaps: List[str] = field(default_factory=list)  # capability IDs, ordered


def detect_gaps(
    target_account: Account,
    all_accounts: List[Account],
    resolutions: Dict[str, EntitlementResolution],
    capabilities: List[Capability],
    ai_layer=None,
) -> GapResult:
    """
    Compute the gap set for one account against its segment peers.

    Parameters
    ----------
    target_account:  the account whose gaps we're detecting
    all_accounts:    full list of accounts (to find peers)
    resolutions:     mapping of account_id → EntitlementResolution
    capabilities:    full capability list (for ranking and names)
    ai_layer:        optional SimilarityEngine; if provided, ranks the gap set
    """
    target_res = resolutions.get(target_account.id)
    account_caps: Set[str] = target_res.capability_ids if target_res else set()

    # Find peers: same segment, different account
    peers = [
        a for a in all_accounts
        if a.segment == target_account.segment and a.id != target_account.id
    ]

    peer_caps: Set[str] = set()
    peer_ids: List[str] = []
    for peer in peers:
        peer_res = resolutions.get(peer.id)
        if peer_res:
            peer_caps |= peer_res.capability_ids
            peer_ids.append(peer.id)

    # Set arithmetic: gaps = what peers have that this account doesn't
    gap_caps = peer_caps - account_caps

    # Rank the gaps
    ranked_gaps = _rank_gaps(
        gap_caps=gap_caps,
        account=target_account,
        capabilities=capabilities,
        ai_layer=ai_layer,
    )

    return GapResult(
        account_id=target_account.id,
        account_caps=account_caps,
        peer_caps=peer_caps,
        gap_caps=gap_caps,
        peer_account_ids=peer_ids,
        ranked_gaps=ranked_gaps,
    )


def _rank_gaps(
    gap_caps: Set[str],
    account: Account,
    capabilities: List[Capability],
    ai_layer=None,
) -> List[str]:
    """
    Rank the gap capabilities by relevance to the account's strategic objectives.

    Online:  AI compares capability descriptions to the account's strategic objectives.
    Offline: simple keyword overlap between capability description and strategic objectives.
    """
    if not gap_caps:
        return []

    cap_index = {cap.id: cap for cap in capabilities}
    gap_list = [cap_index[cid] for cid in gap_caps if cid in cap_index]

    if ai_layer is not None and ai_layer.is_online:
        # Use AI to rank — it only RANKS, does not add/remove items
        ranked = ai_layer.rank_capabilities_for_initiative(
            initiative_summary=account.strategic_objectives,
            initiative_description=account.industry,
            capabilities=gap_list,
        )
        return [cap.id for cap, _, _ in ranked]
    else:
        # Offline: sort by keyword overlap with strategic objectives
        import re
        obj_tokens = {
            t for t in re.sub(r"[^a-z0-9 ]", " ", account.strategic_objectives.lower()).split()
            if len(t) > 2
        }

        def _overlap_score(cap: Capability) -> float:
            cap_tokens = {
                t for t in re.sub(r"[^a-z0-9 ]", " ", (cap.name + " " + cap.description).lower()).split()
                if len(t) > 2
            }
            return len(obj_tokens & cap_tokens) / max(len(cap_tokens), 1)

        sorted_gaps = sorted(gap_list, key=_overlap_score, reverse=True)
        return [cap.id for cap in sorted_gaps]
