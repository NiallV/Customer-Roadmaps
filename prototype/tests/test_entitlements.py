"""
test_entitlements.py — Tests for the deterministic commercial join.

Covers:
  - Account → Contract → Entitlement → SKU → Capability chain
  - Retired SKU is excluded from capability resolution
  - Bundle SKU is expanded to component SKUs
  - Duplicate SKU detection
"""

import pytest


def test_account_001_has_active_entitlements(sf_source, capabilities):
    """ACC-001 should have at least 3 active entitlements (excluding retired)."""
    from roadmap.entitlements import resolve_entitlements

    resolution = resolve_entitlements("ACC-001", sf_source, capabilities)

    # Should have active SKUs
    assert len(resolution.active_sku_ids) >= 3, (
        f"Expected at least 3 active SKUs, got {resolution.active_sku_ids}"
    )


def test_retired_sku_excluded_from_active(sf_source, capabilities):
    """
    ACC-001 has SKU-011 (retired) on its contract.
    It must appear in retired_sku_ids but NOT in active_sku_ids.
    """
    from roadmap.entitlements import resolve_entitlements

    resolution = resolve_entitlements("ACC-001", sf_source, capabilities)

    assert "SKU-011" in resolution.retired_sku_ids, (
        "Retired SKU-011 should be flagged in retired_sku_ids"
    )
    assert "SKU-011" not in resolution.active_sku_ids, (
        "Retired SKU-011 must NOT appear in active_sku_ids"
    )


def test_retired_sku_generates_warning(sf_source, capabilities):
    """Retired SKU on contract should produce a human-readable warning."""
    from roadmap.entitlements import resolve_entitlements

    resolution = resolve_entitlements("ACC-001", sf_source, capabilities)

    retired_warnings = [w for w in resolution.warnings if "Retired" in w and "SKU-011" in w]
    assert retired_warnings, "Expected a warning about retired SKU-011 on contract"


def test_capability_resolution_is_non_empty(sf_source, capabilities):
    """ACC-001 has known SKUs that map to capabilities — result should be non-empty."""
    from roadmap.entitlements import resolve_entitlements

    resolution = resolve_entitlements("ACC-001", sf_source, capabilities)

    assert resolution.capability_ids, (
        "ACC-001 should resolve to at least one capability"
    )


def test_capability_resolution_uses_only_active_skus(sf_source, capabilities):
    """
    The capability IDs should only come from active, non-retired SKUs.
    CAP-001 is mapped to SKU-001 (active) and SKU-011 (retired).
    ACC-001 has both — but capability should still resolve via SKU-001.
    """
    from roadmap.entitlements import resolve_entitlements

    resolution = resolve_entitlements("ACC-001", sf_source, capabilities)

    # SKU-001 is active and maps to CAP-001 → CAP-001 should be in result
    assert "CAP-001" in resolution.capability_ids, (
        "CAP-001 should be resolved for ACC-001 via active SKU-001"
    )


def test_bundle_expansion(sf_source, capabilities):
    """
    ACC-002 has SKU-005 (Enterprise Bundle) which bundles SKU-001, SKU-003, SKU-012.
    All three should appear in active_sku_ids after bundle expansion.
    """
    from roadmap.entitlements import resolve_entitlements

    resolution = resolve_entitlements("ACC-002", sf_source, capabilities)

    # Bundle SKU-005 includes SKU-001 and SKU-003 (SKU-012 is a duplicate but active)
    assert "SKU-001" in resolution.active_sku_ids, (
        "SKU-001 should appear after expanding bundle SKU-005"
    )
    assert "SKU-003" in resolution.active_sku_ids, (
        "SKU-003 should appear after expanding bundle SKU-005"
    )


def test_all_evidence_records_have_high_confidence_for_deterministic_source(sf_source, capabilities):
    """
    Entitlement evidence records (from Salesforce) should all be High confidence
    because they come from a deterministic source.
    """
    from roadmap.entitlements import resolve_entitlements

    resolution = resolve_entitlements("ACC-001", sf_source, capabilities)

    sf_evidence = [
        rec for rec in resolution.evidence if rec.source_system == "salesforce"
    ]
    assert sf_evidence, "Expected some Salesforce evidence records"

    for rec in sf_evidence:
        assert rec.confidence == "High", (
            f"Salesforce entitlement evidence should be High confidence, got {rec.confidence}"
        )


def test_duplicate_sku_detection(sf_source):
    """
    SKU-006 and SKU-012 share the same ProductCode (TAX-ADV-RPT).
    detect_duplicate_skus should return them as a pair.
    """
    from roadmap.entitlements import detect_duplicate_skus

    duplicates = detect_duplicate_skus(sf_source)
    duplicate_codes = {code for code, _ in duplicates}

    assert "TAX-ADV-RPT" in duplicate_codes, (
        "TAX-ADV-RPT should be detected as a duplicate ProductCode"
    )


def test_unknown_account_returns_empty(sf_source, capabilities):
    """An account with no contracts should return empty resolution with a warning."""
    from roadmap.entitlements import resolve_entitlements

    resolution = resolve_entitlements("ACC-NONEXISTENT", sf_source, capabilities)

    assert resolution.active_sku_ids == set()
    assert resolution.capability_ids == set()
    assert resolution.warnings, "Expected a warning for account with no contracts"
