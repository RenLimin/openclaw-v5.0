"""PDL error hierarchy. Pure logic, zero IO."""
from __future__ import annotations


class PDLError(Exception):
    """Base class for all PDL errors."""


class SourceUnavailable(PDLError):
    """Raised by L4 adapters when a source cannot be fetched.

    Adapters must never swallow errors or pretend an empty set means success
    (port contract P-cov-4). L3 defines the exception type; L4 raises it.
    """


class InvalidLedger(PDLError):
    """Raised on structurally invalid ledger construction, if callers opt in."""
