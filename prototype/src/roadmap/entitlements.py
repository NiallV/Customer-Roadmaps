"""
entitlements.py — Deterministic account → capability resolution.

This module does the commercial join:
    Account → Contract → Entitlement → SKU → Capability

It is PURELY deterministic — no AI, no inference, no probabilities.
Every result can be traced back to specific fixture (or Salesforce) records.

Key rule enforced here (from architecture doc section 2):
  - Retired SKUs are flagged but NOT used for capability resolution.
  - Duplicate SKUs (same ProductCode, different Id) are reported.
  - Bundle SKUs are expanded to their component SKUs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple

from roadmap.models import (
    Account, Capability, Contract, Entitlement, SKU, EvidenceRecord,
)
from roadmap.sources.base import SalesforceSource


@dataclass
class EntitlementResolution:
    """
    The result of resolving one account's entitlements through to capabilities.

    account_id:        the account that was resolved
    active_sku_ids:    SKUs from active, non-retired entitlements
    retired_sku_ids:   SKUs still on contract but marked retired (flagged for review)
    capability_ids:    capabilities the account is entitled to (via active SKUs)
    evidence:          provenance records for every step of the join
    warnings:          human-readable messages about data quality issues found
    """
    account_id: str
    active_sku_ids: Set[str] = field(default_factory=set)
    retired_sku_ids: Set[str] = field(default_factory=set)
    capability_ids: Set[str] = field(default_factory=set)
    evidence: List[EvidenceRecord] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def resolve_entitlements(
    account_id: str,
    sf_source: SalesforceSource,
    capabilities: List[Capability],
) -> EntitlementResolution:
    """
    Walk the full commercial join for one account and return an
    EntitlementResolution with capabilities and evidence.

    Steps:
    1. Get contracts for the account
    2. Get entitlements for each contract
    3. Look up each SKU; skip retired ones (but record them as warnings)
    4. Expand bundle SKUs to their component SKU IDs
    5. Match active SKU IDs to capabilities via the capability map
    """
    result = EntitlementResolution(account_id=account_id)

    # Build a quick lookup from SKU ID → SKU object
    sku_index: Dict[str, SKU] = {s.id: s for s in sf_source.get_skus()}

    # Step 1 — contracts
    contracts: List[Contract] = sf_source.get_contracts(account_id)
    if not contracts:
        result.warnings.append(f"No active contracts found for account {account_id}.")
        return result

    # Step 2 & 3 — entitlements and SKU resolution
    raw_sku_ids: Set[str] = set()

    for contract in contracts:
        if contract.status != "Active":
            continue  # skip expired or cancelled contracts

        entitlements: List[Entitlement] = sf_source.get_entitlements(contract.id)

        for ent in entitlements:
            if ent.status != "Active":
                continue

            sku = sku_index.get(ent.sku_id)
            if sku is None:
                result.warnings.append(
                    f"Entitlement {ent.id} references unknown SKU {ent.sku_id}."
                )
                continue

            # Record the entitlement as evidence regardless
            result.evidence.append(
                EvidenceRecord(
                    source_system="salesforce",
                    record_id=ent.id,
                    record_type="Entitlement",
                    confidence="High",  # deterministic source
                    note=f"Contract {contract.id} → Entitlement {ent.id} → SKU {sku.id} ({sku.name})",
                )
            )

            if sku.is_retired:
                # Flag but do NOT include in active resolution
                result.retired_sku_ids.add(sku.id)
                result.warnings.append(
                    f"Retired SKU {sku.id} ({sku.name}) is still on contract {contract.id} "
                    f"(entitlement {ent.id}). Excluding from roadmap resolution."
                )
                continue

            raw_sku_ids.add(sku.id)

            # Step 4 — expand bundles
            if sku.is_bundle:
                for child_sku_id in sku.bundled_skus:
                    child_sku = sku_index.get(child_sku_id)
                    if child_sku and not child_sku.is_retired:
                        raw_sku_ids.add(child_sku_id)
                        result.evidence.append(
                            EvidenceRecord(
                                source_system="salesforce",
                                record_id=child_sku_id,
                                record_type="SKU",
                                confidence="High",
                                note=f"Expanded from bundle SKU {sku.id} ({sku.name})",
                            )
                        )

    result.active_sku_ids = raw_sku_ids

    # Step 5 — match SKUs to capabilities via the capability map
    for cap in capabilities:
        for link in cap.sku_links:
            if link.sku_id in raw_sku_ids:
                result.capability_ids.add(cap.id)
                result.evidence.append(
                    EvidenceRecord(
                        source_system="capability_map",
                        record_id=cap.id,
                        record_type="Capability",
                        confidence="High" if link.curated else "Medium",
                        note=f"SKU {link.sku_id} → Capability {cap.id} ({cap.name})",
                    )
                )
                break  # one link is enough to include the capability

    return result


def detect_duplicate_skus(sf_source: SalesforceSource) -> List[Tuple[str, List[SKU]]]:
    """
    Find SKUs that share the same ProductCode (duplicates in the catalogue).
    Returns a list of (product_code, [list of duplicate SKUs]).
    Used by the coverage command.
    """
    from collections import defaultdict

    by_code: Dict[str, List[SKU]] = defaultdict(list)
    for sku in sf_source.get_skus():
        by_code[sku.product_code].append(sku)

    return [
        (code, skus)
        for code, skus in by_code.items()
        if len(skus) > 1
    ]
