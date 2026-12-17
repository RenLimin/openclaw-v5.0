"""PDL §3 enumerations. Source-neutral; no vendor vocabulary."""
from __future__ import annotations

from enum import Enum


class EvidenceGrade(str, Enum):
    """Three-grade evidence per PDL-REQ-03."""

    VERIFIED = "verified"
    INFERRED = "inferred"
    MISSING = "missing"


class ResolveState(str, Enum):
    RESOLVED = "resolved"
    AMBIGUOUS = "ambiguous"


class ProjectType(str, Enum):
    FORMAL = "formal"
    POC = "poc"
    PRE_SALES = "pre_sales"
    SUPPLEMENT = "supplement"
    UNKNOWN = "unknown"


class LinkConfidence(str, Enum):
    EXACT = "exact"
    FUZZY = "fuzzy"
    NONE = "none"


class ObligationState(str, Enum):
    DONE = "done"
    OPEN = "open"


class DedupStatus(str, Enum):
    UNIQUE = "unique"
    DUPLICATE_OF = "duplicate_of"
