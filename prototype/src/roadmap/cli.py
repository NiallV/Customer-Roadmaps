"""
cli.py — Command-line interface entrypoint.

Usage (run from the prototype/ directory):
    python -m roadmap accounts
    python -m roadmap roadmap --account ACC-001
    python -m roadmap roadmap --account ACC-001 --export out/acc-001.md
    python -m roadmap roadmap --account ACC-001 --allow-limited
    python -m roadmap gaps --account ACC-001
    python -m roadmap coverage
    python -m roadmap review

All commands run entirely on fixture data.  No real API calls are made.
Set OPENAI_API_KEY to enable AI narrative generation.
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from roadmap.sources.fixtures import (
    FixtureSalesforceSource,
    FixtureJiraSource,
    FixtureConfluenceSource,
    load_capability_map,
    load_engagement_notes,
)
from roadmap.entitlements import resolve_entitlements, detect_duplicate_skus
from roadmap.mapping import (
    get_unmapped_initiatives,
    get_unmapped_skus,
    build_suggestion_queue,
    accept_suggestion,
)
from roadmap.evaluate import evaluate_fixture, format_evaluation
from roadmap.generate import generate_roadmap
from roadmap.gaps import detect_gaps
from roadmap.export import render_markdown, write_export
from roadmap.evidence import format_evidence
from roadmap.ai import get_engine


# ---------------------------------------------------------------------------
# Shared setup — load all data sources once
# ---------------------------------------------------------------------------

def _build_sources():
    sf = FixtureSalesforceSource()
    jira = FixtureJiraSource()
    confluence = FixtureConfluenceSource()
    capabilities = load_capability_map()
    return sf, jira, confluence, capabilities


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------

def cmd_accounts(args, sf, jira, confluence, capabilities):
    """List all pilot accounts."""
    accounts = sf.get_accounts()
    print(f"\n{'ID':<10} {'Name':<35} {'Segment':<15} {'Region':<12} {'Renewal':<12}")
    print("-" * 85)
    for a in accounts:
        print(f"{a.id:<10} {a.name:<35} {a.segment:<15} {a.region:<12} {a.renewal_date:<12}")
    print(f"\n{len(accounts)} accounts total.")


def cmd_roadmap(args, sf, jira, confluence, capabilities):
    """Generate and print a roadmap for one account."""
    account_id = args.account
    allow_limited = getattr(args, "allow_limited", False)
    export_path = getattr(args, "export", None)

    # Find the account
    accounts = sf.get_accounts()
    account = next((a for a in accounts if a.id == account_id), None)
    if account is None:
        print(f"Error: account '{account_id}' not found. Use 'accounts' to list valid IDs.")
        sys.exit(1)

    # Optionally enable AI
    ai_layer = get_engine()
    if ai_layer.is_online:
        print(f"[ai] LLM available — narrative generation enabled.")
    else:
        print(f"[ai] No OPENAI_API_KEY set — running in offline mode (keyword fallback).")

    # Generate
    items, resolution = generate_roadmap(
        account_id=account_id,
        sf_source=sf,
        jira_source=jira,
        capabilities=capabilities,
        ai_layer=ai_layer,
        allow_limited=allow_limited,
    )

    # Print header
    print(f"\n{'=' * 70}")
    print(f"  Roadmap for: {account.name} ({account_id})")
    print(f"  Segment: {account.segment}  |  Region: {account.region}")
    print(f"  CSM: {account.csm_email}")
    print(f"{'=' * 70}")

    # Print warnings from entitlement resolution
    if resolution.warnings:
        print("\n⚠️  Data quality notices:")
        for w in resolution.warnings:
            print(f"   {w}")

    print(f"\nEntitled capabilities ({len(resolution.capability_ids)}): "
          f"{', '.join(sorted(resolution.capability_ids))}")

    if not items:
        print("\nNo roadmap items found for this account.")
        return

    # Group by quarter
    by_quarter: dict = {}
    for item in items:
        by_quarter.setdefault(item.quarter, []).append(item)

    for quarter in sorted(by_quarter.keys()):
        print(f"\n┌─ {quarter} {'─' * (60 - len(quarter))}")
        for item in by_quarter[quarter]:
            _print_item(item, capabilities)

    print(f"\n{len(items)} roadmap items total.")

    # Export if requested
    if export_path:
        gap_result = detect_gaps(
            target_account=account,
            all_accounts=accounts,
            resolutions={
                a.id: resolve_entitlements(a.id, sf, capabilities)
                for a in accounts
            },
            capabilities=capabilities,
        )
        md = render_markdown(
            account_id=account_id,
            account_name=account.name,
            csm_email=account.csm_email,
            items=items,
            capabilities=capabilities,
            gap_result=gap_result,
            warnings=resolution.warnings,
        )
        write_export(md, export_path)


def cmd_gaps(args, sf, jira, confluence, capabilities):
    """Show capability gaps for one account vs segment peers."""
    account_id = args.account
    accounts = sf.get_accounts()
    account = next((a for a in accounts if a.id == account_id), None)
    if account is None:
        print(f"Error: account '{account_id}' not found.")
        sys.exit(1)

    print(f"[gaps] Resolving entitlements for all {account.segment} accounts...")

    # Resolve all accounts in the same segment (needed for peer comparison)
    resolutions = {}
    for a in accounts:
        if a.segment == account.segment:
            resolutions[a.id] = resolve_entitlements(a.id, sf, capabilities)

    ai_layer = get_engine()
    result = detect_gaps(
        target_account=account,
        all_accounts=accounts,
        resolutions=resolutions,
        capabilities=capabilities,
        ai_layer=ai_layer,
    )

    cap_index = {cap.id: cap for cap in capabilities}

    print(f"\n{'=' * 70}")
    print(f"  Gap Analysis: {account.name} ({account_id})")
    print(f"  Compared against {len(result.peer_account_ids)} peer accounts in '{account.segment}'")
    print(f"{'=' * 70}")
    print(f"\nThis account holds: {', '.join(sorted(result.account_caps)) or 'none'}")
    print(f"Peers collectively hold: {', '.join(sorted(result.peer_caps)) or 'none'}")
    print(f"\nCapability gaps ({len(result.gap_caps)}):")

    if not result.gap_caps:
        print("  No gaps detected — this account holds all capabilities present in peer set.")
    else:
        for i, cap_id in enumerate(result.ranked_gaps, 1):
            cap = cap_index.get(cap_id)
            if cap:
                print(f"  {i:2}. [{cap.id}] {cap.name}")
                print(f"       {cap.description}")


def cmd_coverage(args, sf, jira, confluence, capabilities):
    """Report unmapped SKUs and unmapped initiatives (section 9 risk table)."""
    all_initiatives = jira.get_initiatives()
    all_skus = sf.get_skus()
    all_sku_ids = [s.id for s in all_skus]

    # Unmapped initiatives
    unmapped_inits = get_unmapped_initiatives(capabilities, all_initiatives)

    # Unmapped SKUs
    unmapped_skus_ids = get_unmapped_skus(capabilities, all_sku_ids)
    sku_index = {s.id: s for s in all_skus}

    # Duplicate SKUs
    duplicates = detect_duplicate_skus(sf)

    print(f"\n{'=' * 70}")
    print(f"  Coverage Report")
    print(f"{'=' * 70}")
    print(f"\nTotal initiatives: {len(all_initiatives)}")
    print(f"Unmapped initiatives ({len(unmapped_inits)}):")
    if unmapped_inits:
        for i in unmapped_inits:
            print(f"  [{i.key}] {i.summary} ({i.disclosure})")
    else:
        print("  None — all initiatives are mapped to at least one capability.")

    print(f"\nTotal SKUs: {len(all_skus)}")
    print(f"Unmapped SKUs ({len(unmapped_skus_ids)}):")
    if unmapped_skus_ids:
        for sid in unmapped_skus_ids:
            sku = sku_index.get(sid)
            label = f"{'[RETIRED] ' if sku and sku.is_retired else ''}"
            print(f"  {label}{sid}: {sku.name if sku else '?'}")
    else:
        print("  None.")

    print(f"\nDuplicate SKUs (same ProductCode) ({len(duplicates)}):")
    if duplicates:
        for code, skus in duplicates:
            names = ", ".join(f"{s.id} ({s.name})" for s in skus)
            print(f"  ProductCode {code}: {names}")
    else:
        print("  None detected.")


def cmd_review(args, sf, jira, confluence, capabilities):
    """Interactive review queue for AI-suggested capability→initiative links."""
    all_initiatives = jira.get_initiatives()
    ai_layer = get_engine()

    suggestions = build_suggestion_queue(capabilities, all_initiatives, ai_layer)

    if not suggestions:
        print("\nNo unmapped initiatives to suggest links for. Coverage is complete.")
        return

    print(f"\n{'=' * 70}")
    print(f"  AI Suggestion Review Queue ({len(suggestions)} item(s))")
    print(f"{'=' * 70}")
    print("For each suggestion, type: a = accept, r = reject, s = skip\n")

    for i, sug in enumerate(suggestions, 1):
        print(f"\n[{i}/{len(suggestions)}]")
        print(f"  Initiative: [{sug.initiative_key}] {sug.initiative_summary}")
        print(f"  Suggested capability: [{sug.capability_id}] {sug.capability_name}")
        print(f"  Confidence: {sug.confidence}  |  Similarity: {sug.similarity_score:.2f}")
        print(f"  Source: {sug.source}")
        print(f"  Rationale: {sug.rationale}")

        try:
            choice = input("  Accept / Reject / Skip (a/r/s): ").strip().lower()
        except (KeyboardInterrupt, EOFError):
            print("\nReview cancelled.")
            break

        if choice == "a":
            accept_suggestion(sug)
            print(f"  ✓ Accepted and written to capability_map.yaml as a curated fact.")
        elif choice == "r":
            print(f"  ✗ Rejected.")
        else:
            print(f"  → Skipped.")


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _print_item(item, capabilities):
    """Pretty-print one RoadmapItem to stdout."""
    cap_index = {cap.id: cap for cap in capabilities}
    cap_names = ", ".join(
        cap_index[cid].name for cid in item.capability_ids if cid in cap_index
    )
    print(f"│  [{item.initiative_key}] {item.summary}")
    print(f"│    Capabilities: {cap_names}")
    print(f"│    Confidence: {item.confidence}  |  Disclosure: {item.disclosure}")
    print(f"│    Source: {item.source}")
    if item.narrative:
        print(f"│    Narrative: {item.narrative}")
    print(f"│    Evidence: {len(item.evidence)} record(s)")
    for rec in item.evidence[:3]:  # show first 3 for brevity
        print(f"│      [{rec.source_system}] {rec.record_id} ({rec.record_type}) — {rec.confidence}")
    if len(item.evidence) > 3:
        print(f"│      … and {len(item.evidence) - 3} more (use --export for full detail)")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        prog="roadmap",
        description="Customer-Specific Roadmap Intelligence — Prototype",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # accounts
    subparsers.add_parser("accounts", help="List all pilot accounts")

    # roadmap
    rmap = subparsers.add_parser("roadmap", help="Generate roadmap for one account")
    rmap.add_argument("--account", required=True, help="Account ID, e.g. ACC-001")
    rmap.add_argument("--export", metavar="FILE", help="Export to Markdown file")
    rmap.add_argument("--allow-limited", action="store_true",
                      help="Include 'limited' disclosure items (CSM view)")

    # gaps
    gaps_p = subparsers.add_parser("gaps", help="Gap analysis for one account")
    gaps_p.add_argument("--account", required=True, help="Account ID, e.g. ACC-001")

    # coverage
    subparsers.add_parser("coverage", help="Report unmapped SKUs and initiatives")

    # review
    subparsers.add_parser("review", help="Review AI suggestion queue")

    # evaluate
    subparsers.add_parser("evaluate", help="Score matcher against labelled fixture mappings")

    args = parser.parse_args()
    sf, jira, confluence, capabilities = _build_sources()

    dispatch = {
        "accounts": cmd_accounts,
        "roadmap": cmd_roadmap,
        "gaps": cmd_gaps,
        "coverage": cmd_coverage,
        "review": cmd_review,
        "evaluate": lambda args, sf, jira, confluence, capabilities: print(
            format_evaluation(evaluate_fixture(capabilities, jira.get_initiatives()))
        ),
    }

    dispatch[args.command](args, sf, jira, confluence, capabilities)


if __name__ == "__main__":
    main()
