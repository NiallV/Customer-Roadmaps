"""
sources/base.py — Abstract base classes (interfaces) for data sources.

These ABCs define EXACTLY what each source adapter must return.  The fixture
implementation in sources/fixtures.py reads from committed JSON/YAML files.
A production implementation would make API calls to Salesforce, Jira, and
Confluence instead — but the rest of the codebase would not change at all.

This file is the SEAM between the prototype and real systems.
See prototype/README.md § "For engineers: how to connect real data" for the
specific API calls and OAuth scopes each method requires.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List

# Import the models these sources must return.
from roadmap.models import (
    Account, Contract, Entitlement, SKU,
    Initiative, Epic, Release,
    Capability,
)


class SalesforceSource(ABC):
    """
    Interface for the Salesforce commercial data source.

    A real implementation would use the Salesforce REST or Bulk API.
    The fixture implementation reads from data/fixtures/*.json.
    """

    @abstractmethod
    def get_accounts(self) -> List[Account]:
        """
        Return all pilot accounts.

        Salesforce objects: Account
        Fields needed: Id, Name, Segment__c, Region__c, AnnualRevenue,
                       Industry, CSM__c, RenewalDate__c, StrategicObjectives__c
        OAuth scope required: api (read-only)
        """
        ...

    @abstractmethod
    def get_contracts(self, account_id: str) -> List[Contract]:
        """
        Return all active contracts for one account.

        Salesforce objects: Contract
        Fields needed: Id, AccountId, StartDate, EndDate, Status,
                       TotalContractValue, CurrencyIsoCode
        OAuth scope required: api (read-only)
        """
        ...

    @abstractmethod
    def get_entitlements(self, contract_id: str) -> List[Entitlement]:
        """
        Return all entitlement lines for one contract.

        Salesforce objects: Asset OR OrderItem / EntitlementLine (depends on your org)
        Fields needed: Id, ContractId, Product2Id (= SKU ID), Quantity,
                       Status, StartDate, EndDate
        OAuth scope required: api (read-only)
        """
        ...

    @abstractmethod
    def get_skus(self) -> List[SKU]:
        """
        Return the full product catalogue (all SKUs, including retired).

        Salesforce objects: Product2, PricebookEntry
        Fields needed: Id, Name, ProductCode, Family, IsActive,
                       Description, (custom) IsBundle__c, IsRetired__c
        OAuth scope required: api (read-only)
        """
        ...


class JiraSource(ABC):
    """
    Interface for the Jira delivery data source.

    A real implementation would use the Jira Cloud REST API v3.
    The fixture implementation reads from data/fixtures/*.json.
    """

    @abstractmethod
    def get_initiatives(self) -> List[Initiative]:
        """
        Return all product initiatives.

        Jira REST endpoint: GET /rest/api/3/search (JQL: issuetype = Initiative)
        Fields needed: id, key, summary, description, status, fixVersions,
                       components, priority, labels,
                       (custom field) Disclosure Classification
        OAuth scope required: read:jira-work
        Note: "Initiative" may be a custom issue type; confirm the type name
              for your Jira instance during the discovery sprint.
        """
        ...

    @abstractmethod
    def get_epics(self, initiative_id: str) -> List[Epic]:
        """
        Return all epics that are children of one initiative.

        Jira REST endpoint: GET /rest/api/3/search
          JQL: issuetype = Epic AND "Epic Link" = <initiative_key>
               OR parent = <initiative_key>  (for next-gen projects)
        Fields needed: id, key, summary, fixVersions, status
        OAuth scope required: read:jira-work
        """
        ...

    @abstractmethod
    def get_releases(self) -> List[Release]:
        """
        Return all release fix versions.

        Jira REST endpoint: GET /rest/api/3/project/{projectKey}/versions
        Fields needed: id, name, releaseDate, released, archived, description
        OAuth scope required: read:jira-work
        Note: Map the release date to a quarter string (e.g. "2026 Q3") before
              returning — never pass raw sprint or release dates to the output.
        """
        ...


class ConfluenceSource(ABC):
    """
    Interface for Confluence engagement / strategy content.

    A real implementation would use the Confluence Cloud REST API.
    The fixture implementation returns empty lists (no Confluence fixture needed
    for the MVP — engagement notes substitute for it).
    """

    @abstractmethod
    def get_page_text(self, page_id: str) -> str:
        """
        Return the plain-text body of one Confluence page.

        Confluence REST endpoint:
          GET /wiki/rest/api/content/{id}?expand=body.storage
        OAuth scope required: read:confluence-content.all
        """
        ...

    @abstractmethod
    def get_pages_linking_to_jira_key(self, jira_key: str) -> List[str]:
        """
        Return IDs of Confluence pages that reference a Jira issue key.

        Confluence REST endpoint:
          GET /wiki/rest/api/search?cql=text ~ "{jira_key}"
        OAuth scope required: read:confluence-content.all
        Note: This supplies the narrative context for delivery items.
        """
        ...
