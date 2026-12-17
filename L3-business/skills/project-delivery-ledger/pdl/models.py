"""PDL §3 data models (source-neutral, zero IO).

Implemented as stdlib dataclasses mirroring the TypedDict-style contract in
contracts/ledger-schema.json. Enum fields accept either the enum or its plain
string value so plain JSON-shaped dicts map 1:1 onto these types.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .enums import (
    DedupStatus,
    EvidenceGrade,
    LinkConfidence,
    ObligationState,
    ProjectType,
    ResolveState,
)


@dataclass
class Evidenced:
    """PDL-REQ-03: every fact carries grade + source + observed_at + note."""

    grade: EvidenceGrade
    source: Optional[str]
    observed_at: Optional[str]
    note: Optional[str]


@dataclass
class CustomerEntity:
    canonical_name: str
    aliases: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    resolve_state: ResolveState = ResolveState.RESOLVED
    evidence: Optional[Evidenced] = None


@dataclass
class AmbiguityReport:
    """Gate0 ambiguity contract: distinct non-mergeable candidates."""

    customer_ref: str
    candidates: list[CustomerEntity] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    exclude_hits: list[str] = field(default_factory=list)
    evidence: Optional[Evidenced] = None


@dataclass
class Contract:
    contract_no: str
    name: str
    buyer: str
    seller: str
    end_user: str
    amount: Optional[float]
    currency: str
    status: str
    service_start: Optional[str]
    service_end: Optional[str]
    dedup_status: DedupStatus
    duplicate_of: Optional[str]
    evidence: Evidenced
    vendor_ext: dict[str, Any] = field(default_factory=dict)


@dataclass
class Project:
    project_no: str
    name: str
    ptype: ProjectType
    status_raw: str
    year: Optional[int]
    evidence: Evidenced
    vendor_ext: dict[str, Any] = field(default_factory=dict)


@dataclass
class WorkItem:
    number: str
    project_no: str
    name: str
    status_raw: str
    owner: Optional[str]
    issue_type: str
    attachment_count: int
    discussion_count: int
    evidence: Evidenced


@dataclass
class PerformanceObligation:
    obligation_no: str
    project_no: str
    name: str
    product_line: Optional[str]
    product_line_grade: EvidenceGrade
    state: ObligationState
    status_raw: str
    evidence: Evidenced


@dataclass
class Link:
    contract_no: Optional[str]
    project_no: Optional[str]
    confidence: LinkConfidence
    score: Optional[float]
    evidence: Evidenced
    matched_by: list[str] = field(default_factory=list)
    gate1_decided: bool = False


@dataclass
class FetchProof:
    """Per-source fetch evidence. Keyed by arbitrary source id in Ledger.proofs."""

    source: str
    source_id: str
    fetched_at: str
    page_capped: bool
    last_page_size: int
    page_size: int
    has_next_explicit: Optional[bool]
    uri: str


@dataclass
class Ledger:
    customer: CustomerEntity
    ambiguity: Optional[AmbiguityReport]
    generated_at: str
    spec_version: str
    contracts: list[Contract] = field(default_factory=list)
    projects: list[Project] = field(default_factory=list)
    work_items: list[WorkItem] = field(default_factory=list)
    obligations: list[PerformanceObligation] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    # B2: open mapping — source ids are named by L4 (jira/salesforce/...), never
    # hardcoded here.
    proofs: dict[str, FetchProof] = field(default_factory=dict)
    referenced_sources: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    quality: dict[str, Any] = field(default_factory=dict)
