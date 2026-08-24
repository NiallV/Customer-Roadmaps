"""
models.py — The 11 core entities from section 4 of the architecture document.

All entities are plain Python dataclasses.  No database, no ORM.  These are
the "conformed" in-memory objects that the rest of the prototype works with.
Every field maps to something from one of the source fixtures.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


# ---------------------------------------------------------------------------
# Commercial domain (Salesforce-shaped)
# ---------------------------------------------------------------------------

@dataclass
class Account:
    """A Salesforce Account — the entry point for the whole experience."""
    id: str                       # Salesforce Account ID, e.g. "ACC-001"
    name: str
    segment: str                  # "enterprise" | "mid-market"
    region: str                   # "EMEA" | "Americas" | "APAC"
    annual_revenue: float
    industry: str
    csm_email: str
    renewal_date: str             # ISO date string "YYYY-MM-DD"
    strategic_objectives: str


@dataclass
class Contract:
    """A Salesforce Contract that belongs to one Account."""
    id: str                       # e.g. "CON-001"
    account_id: str
    start_date: str
    end_date: str
    status: str                   # "Active" | "Expired" | "Cancelled"
    total_value: float
    currency: str


@dataclass
class SKU:
    """
    A sellable product unit (Salesforce Product2 / PricebookEntry).

    Includes deliberate messiness flags so the coverage report can surface
    duplicates and retired products.
    """
    id: str                       # e.g. "SKU-001"
    name: str
    product_code: str
    family: str
    is_active: bool
    is_bundle: bool
    is_retired: bool
    description: str
    bundled_skus: List[str] = field(default_factory=list)  # child SKU IDs if bundle


@dataclass
class Entitlement:
    """
    Links a Contract to a SKU with quantity, term and status.
    This is the FACTUAL basis of "what the customer owns".
    Only Active entitlements for non-retired SKUs are used in roadmap generation.
    """
    id: str                       # e.g. "ENT-001"
    contract_id: str
    sku_id: str
    quantity: int
    status: str                   # "Active" | "Expired" | "Suspended"
    start_date: str
    end_date: str


@dataclass
class Product:
    """
    A commercial grouping of SKUs, owned by a named product manager.
    Derived from SKU families in the fixture data (no separate fixture needed).
    """
    id: str
    name: str
    product_manager: str
    sku_ids: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Capability model — the ONE new artefact (section 5)
# ---------------------------------------------------------------------------

@dataclass
class CapabilitySkuLink:
    """Many-to-many link between a SKU and a Capability."""
    sku_id: str
    curated: bool                 # True = human-approved; False = AI-suggested


@dataclass
class CapabilityInitiativeLink:
    """Many-to-many link between a Capability and a Jira Initiative."""
    initiative_id: str
    curated: bool                 # True = human-approved; False = AI-suggested
    rationale: str                # Why this link exists


@dataclass
class Capability:
    """
    The bridge between the commercial catalogue and the delivery backlog.
    This is the only entity CREATED by this programme (not inherited from a source).
    """
    id: str                       # e.g. "CAP-001"
    name: str
    description: str
    sku_links: List[CapabilitySkuLink] = field(default_factory=list)
    initiative_links: List[CapabilityInitiativeLink] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Delivery domain (Jira-shaped)
# ---------------------------------------------------------------------------

@dataclass
class Release:
    """
    A Jira fix version, expressed externally as a quarter ("2026 Q3").
    Sprint dates are NEVER shown in customer-facing output.
    """
    id: str                       # e.g. "REL-001"
    name: str
    quarter: str                  # "2026 Q3" — the only date format shown externally
    release_date: str             # ISO date, used internally for ordering only
    status: str
    description: str


@dataclass
class Epic:
    """A Jira Epic, child of an Initiative, assigned to a Release via fix version."""
    id: str                       # e.g. "EPIC-001"
    initiative_id: str
    key: str                      # Jira key, e.g. "TAX-1001-E1"
    summary: str
    fix_version: str              # Quarter string matching Release.quarter
    status: str


@dataclass
class Initiative:
    """
    A Jira Initiative — advances one or more Capabilities.
    The disclosure field is MANDATORY and enforced before any customer-facing output.
    """
    id: str                       # e.g. "INIT-001"
    key: str                      # Jira key, e.g. "TAX-1001"
    summary: str
    description: str
    status: str
    disclosure: str               # "public" | "limited" | "internal"
    components: List[str]
    fix_version: str              # Quarter string, e.g. "2026.Q3"
    priority: str
    labels: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Derived / output entities
# ---------------------------------------------------------------------------

@dataclass
class EvidenceRecord:
    """
    Provenance for one link in the roadmap.
    Every RoadmapItem carries a list of these so any claim can be traced.
    """
    source_system: str            # "salesforce" | "jira" | "capability_map" | "engagement_notes"
    record_id: str                # The ID of the source record
    record_type: str              # e.g. "Entitlement", "Initiative", "EngagementNote"
    confidence: str               # "High" | "Medium" | "Low"
    note: str = ""                # Human-readable explanation of why this record supports the item


@dataclass
class RoadmapItem:
    """
    The customer-facing projection of an Initiative for one Account.
    Assembled deterministically; AI may add narrative but cannot change entitlements or dates.
    """
    account_id: str
    initiative_id: str
    initiative_key: str
    summary: str
    description: str
    capability_ids: List[str]     # Which capabilities this item advances
    quarter: str                  # e.g. "2026 Q3" — always a quarter, never a sprint date
    disclosure: str               # "public" | "limited" (internal never reaches here)
    confidence: str               # "High" | "Medium" | "Low"
    evidence: List[EvidenceRecord] = field(default_factory=list)
    narrative: str = ""           # AI-generated (optional); reviewed before customer export
    source: str = "curated"       # "curated" deterministic link or "suggested" AI link
