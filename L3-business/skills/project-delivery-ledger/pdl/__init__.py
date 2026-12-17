"""PDL — Project Delivery Ledger methodology, L3 pure-logic package."""
from .enums import (
    DedupStatus,
    EvidenceGrade,
    LinkConfidence,
    ObligationState,
    ProjectType,
    ResolveState,
)
from .errors import InvalidLedger, PDLError, SourceUnavailable
from .invariants import Report, Severity, Thresholds, Violation, validate_ledger
from .models import (
    AmbiguityReport,
    Contract,
    CustomerEntity,
    Evidenced,
    FetchProof,
    Ledger,
    Link,
    PerformanceObligation,
    Project,
    WorkItem,
)

__all__ = [
    "DedupStatus",
    "EvidenceGrade",
    "LinkConfidence",
    "ObligationState",
    "ProjectType",
    "ResolveState",
    "PDLError",
    "SourceUnavailable",
    "InvalidLedger",
    "validate_ledger",
    "Violation",
    "Severity",
    "Thresholds",
    "Report",
    "Evidenced",
    "CustomerEntity",
    "AmbiguityReport",
    "Contract",
    "Project",
    "WorkItem",
    "PerformanceObligation",
    "Link",
    "FetchProof",
    "Ledger",
]

__version__ = "1.0.0-slice2"
