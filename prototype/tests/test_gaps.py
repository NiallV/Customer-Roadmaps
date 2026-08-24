"""
test_gaps.py — Tests for gap detection by set arithmetic.

Architecture doc rule: gap detection is set arithmetic, NOT generation.
AI only ranks the resulting set.
"""

import pytest


def test_gap_is_set_subtraction(sf_source, capabilities, all_accounts):
    """
    Gaps = peer capabilities - account capabilities.
    This is a mathematical property test: verify gap ⊆ peer and gap ∩ account = ∅.
    """
    from roadmap.entitlements import resolve_entitlements
    from roadmap.gaps import detect_gaps

    target = next(a for a in all_accounts if a.id == "ACC-001")

    resolutions = {
        a.id: resolve_entitlements(a.id, sf_source, capabilities)
        for a in all_accounts
        if a.segment == target.segment
    }

    result = detect_gaps(
        target_account=target,
        all_accounts=all_accounts,
        resolutions=resolutions,
        capabilities=capabilities,
    )

    # Gaps must be a subset of peer capabilities
    assert result.gap_caps.issubset(result.peer_caps), (
        "All gap capabilities must be in the peer set"
    )

    # Gaps must not overlap with account capabilities
    assert result.gap_caps.isdisjoint(result.account_caps), (
        "Gap capabilities must NOT be in the account's own set"
    )


def test_no_gaps_when_account_equals_peers(sf_source, capabilities, all_accounts):
    """If an account has the same capabilities as all peers combined, gaps should be empty."""
    from roadmap.entitlements import EntitlementResolution
    from roadmap.gaps import detect_gaps

    target = next(a for a in all_accounts if a.id == "ACC-001")

    # Manufacture a situation where all accounts (including target) have the same caps
    fake_cap_set = {"CAP-001", "CAP-003"}
    fake_resolutions = {
        a.id: EntitlementResolution(account_id=a.id, capability_ids=fake_cap_set.copy())
        for a in all_accounts
        if a.segment == target.segment
    }

    result = detect_gaps(
        target_account=target,
        all_accounts=all_accounts,
        resolutions=fake_resolutions,
        capabilities=capabilities,
    )

    assert result.gap_caps == set(), (
        "No gaps expected when account has all peer capabilities"
    )


def test_gaps_are_ranked(sf_source, capabilities, all_accounts):
    """ranked_gaps should be a list with the same IDs as gap_caps (just ordered)."""
    from roadmap.entitlements import resolve_entitlements
    from roadmap.gaps import detect_gaps

    target = next(a for a in all_accounts if a.id == "ACC-003")

    resolutions = {
        a.id: resolve_entitlements(a.id, sf_source, capabilities)
        for a in all_accounts
        if a.segment == target.segment
    }

    result = detect_gaps(
        target_account=target,
        all_accounts=all_accounts,
        resolutions=resolutions,
        capabilities=capabilities,
    )

    # ranked_gaps should contain the same IDs as gap_caps
    assert set(result.ranked_gaps) == result.gap_caps, (
        "ranked_gaps must contain exactly the gap_caps, just in ranked order"
    )
