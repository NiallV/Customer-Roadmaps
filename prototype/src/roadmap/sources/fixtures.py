"""
sources/fixtures.py — Fixture implementations of the source adapters.

Reads the committed JSON and YAML files in data/fixtures/ and returns the
same objects that a real Salesforce/Jira/Confluence client would return.

To connect real systems:  subclass SalesforceSource / JiraSource in a new
file (e.g. sources/salesforce_live.py) and replace the FixtureSalesforceSource
instance in cli.py.  Nothing else changes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

import yaml  # PyYAML — only external dependency

from roadmap.models import (
    Account, Contract, Entitlement, SKU,
    Initiative, Epic, Release,
    Capability, CapabilitySkuLink, CapabilityInitiativeLink,
)
from roadmap.sources.base import SalesforceSource, JiraSource, ConfluenceSource


# Resolve the data directory relative to this file so the prototype can be
# run from any working directory.
_DATA_DIR = Path(__file__).parent.parent.parent.parent / "data"
_FIXTURES_DIR = _DATA_DIR / "fixtures"


def _load_json(filename: str) -> list:
    """Load a JSON fixture file and return the parsed list."""
    path = _FIXTURES_DIR / filename
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# Salesforce fixture implementation
# ---------------------------------------------------------------------------

class FixtureSalesforceSource(SalesforceSource):
    """Reads Salesforce-shaped data from the committed JSON fixtures."""

    def __init__(self) -> None:
        # Load everything once at construction time — cheap for fixture sizes.
        self._accounts = _load_json("accounts.json")
        self._contracts = _load_json("contracts.json")
        self._entitlements = _load_json("entitlements.json")
        self._skus = _load_json("skus.json")

    def get_accounts(self) -> List[Account]:
        return [
            Account(
                id=row["Id"],
                name=row["Name"],
                segment=row["Segment__c"],
                region=row["Region__c"],
                annual_revenue=row["AnnualRevenue"],
                industry=row["Industry"],
                csm_email=row["CSM__c"],
                renewal_date=row["RenewalDate__c"],
                strategic_objectives=row["StrategicObjectives__c"],
            )
            for row in self._accounts
        ]

    def get_contracts(self, account_id: str) -> List[Contract]:
        return [
            Contract(
                id=row["Id"],
                account_id=row["AccountId"],
                start_date=row["StartDate"],
                end_date=row["EndDate"],
                status=row["Status"],
                total_value=row["TotalValue"],
                currency=row["Currency"],
            )
            for row in self._contracts
            if row["AccountId"] == account_id
        ]

    def get_entitlements(self, contract_id: str) -> List[Entitlement]:
        return [
            Entitlement(
                id=row["Id"],
                contract_id=row["ContractId"],
                sku_id=row["SkuId"],
                quantity=row["Quantity"],
                status=row["Status"],
                start_date=row["StartDate"],
                end_date=row["EndDate"],
            )
            for row in self._entitlements
            if row["ContractId"] == contract_id
        ]

    def get_skus(self) -> List[SKU]:
        return [
            SKU(
                id=row["Id"],
                name=row["Name"],
                product_code=row["ProductCode"],
                family=row["Family"],
                is_active=row["IsActive"],
                is_bundle=row["IsBundle"],
                is_retired=row["IsRetired"],
                description=row["Description"],
                bundled_skus=row.get("BundledSkus", []),
            )
            for row in self._skus
        ]


# ---------------------------------------------------------------------------
# Jira fixture implementation
# ---------------------------------------------------------------------------

class FixtureJiraSource(JiraSource):
    """Reads Jira-shaped data from the committed JSON fixtures."""

    def __init__(self) -> None:
        self._initiatives = _load_json("initiatives.json")
        self._epics = _load_json("epics.json")
        self._releases = _load_json("releases.json")

    def get_initiatives(self) -> List[Initiative]:
        return [
            Initiative(
                id=row["Id"],
                key=row["Key"],
                summary=row["Summary"],
                description=row["Description"],
                status=row["Status"],
                disclosure=row["Disclosure"],
                components=row["Components"],
                fix_version=row["FixVersion"],
                priority=row["Priority"],
                labels=row.get("Labels", []),
            )
            for row in self._initiatives
        ]

    def get_epics(self, initiative_id: str) -> List[Epic]:
        return [
            Epic(
                id=row["Id"],
                initiative_id=row["InitiativeId"],
                key=row["Key"],
                summary=row["Summary"],
                fix_version=row["FixVersion"],
                status=row["Status"],
            )
            for row in self._epics
            if row["InitiativeId"] == initiative_id
        ]

    def get_releases(self) -> List[Release]:
        return [
            Release(
                id=row["Id"],
                name=row["Name"],
                quarter=row["Quarter"],
                release_date=row["ReleaseDate"],
                status=row["Status"],
                description=row["Description"],
            )
            for row in self._releases
        ]


# ---------------------------------------------------------------------------
# Confluence fixture implementation (stub — no Confluence fixture needed yet)
# ---------------------------------------------------------------------------

class FixtureConfluenceSource(ConfluenceSource):
    """
    Stub implementation — returns empty results.
    In the real system this would call the Confluence Cloud REST API.
    """

    def get_page_text(self, page_id: str) -> str:
        # No Confluence fixture data in the MVP.
        return ""

    def get_pages_linking_to_jira_key(self, jira_key: str) -> List[str]:
        return []


# ---------------------------------------------------------------------------
# Capability map loader (not a source adapter — loaded from YAML)
# ---------------------------------------------------------------------------

def load_capability_map() -> List[Capability]:
    """
    Load the capability_map.yaml and return a list of Capability objects.
    This is the one new artefact — it lives in data/capability_map.yaml.
    """
    cap_map_path = _DATA_DIR / "capability_map.yaml"
    with cap_map_path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)

    capabilities = []
    for item in raw.get("capabilities", []):
        sku_links = [
            CapabilitySkuLink(
                sku_id=link["sku_id"],
                curated=link["curated"],
            )
            for link in (item.get("skus") or [])
        ]
        initiative_links = [
            CapabilityInitiativeLink(
                initiative_id=link["initiative_id"],
                curated=link["curated"],
                rationale=link.get("rationale", ""),
            )
            for link in (item.get("initiatives") or [])
        ]
        capabilities.append(
            Capability(
                id=item["id"],
                name=item["name"],
                description=item["description"],
                sku_links=sku_links,
                initiative_links=initiative_links,
            )
        )
    return capabilities


def load_engagement_notes() -> list:
    """Load engagement notes fixture (used by generate.py for evidence enrichment)."""
    return _load_json("engagement_notes.json")
