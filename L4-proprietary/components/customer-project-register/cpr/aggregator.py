"""CPR ledger assembly + mandatory validate_ledger wiring (slice 6, pure).

Receives the gate0-resolved entity and S3-materialized source data (NO IO),
applies 口径 A filing bucketing, attaches pre-linker explicit ``none``
placeholder Links (I-NONE-EXPLICIT), then mandatorily calls
``pdl.validate_ledger`` with injected now/thresholds.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional, Sequence

from pdl import (Contract, CustomerEntity, Evidenced, EvidenceGrade, FetchProof,
                 Ledger, Link, LinkConfidence, PerformanceObligation, Project,
                 Report, Thresholds, Violation, WorkItem)
from pdl.invariants import validate_ledger

from .identity.resolver import VOID_STATUSES, FilingClass, classify_contract_filing

SPEC_VERSION = "1.0.0-slice7"
OA_SOURCE, ONES_SOURCE, EXPECTED_SOURCES = "oa", "ones", ("oa", "ones")

@dataclass
class FilingResult:
    """口径 A buckets: valid/void/dup rows enter the ledger; pending does not."""
    ledger_contracts: list[Contract] = field(default_factory=list)
    pending: list[dict[str, Any]] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)

def _is_dup(c: Contract) -> bool:
    return getattr(c.dedup_status, "value", c.dedup_status) == "duplicate_of"

def bucket_contracts_filing(contracts: Sequence[Contract]) -> FilingResult:
    """口径 A (CPR-REQ-14): effective = archived AND not void/invalid.
    valid/void/duplicate rows enter the ledger (validate recomputes money &
    lists exclusions); not-yet-archived rows never enter it and are reported
    separately — never counted, never silently dropped.
    """
    r = FilingResult(counts={"total": 0, "valid": 0, "invalid": 0,
                             "pending": 0, "duplicate": 0})
    for c in contracts:
        r.counts["total"] += 1
        filing, dup = classify_contract_filing(c), _is_dup(c)
        if not dup and filing == FilingClass.PENDING:
            r.pending.append({"contract_no": c.contract_no, "currency": c.currency,
                              "amount": c.amount, "status": c.status,
                              "filing": filing, "duplicate_of": c.duplicate_of,
                              "reason": "not_archived"})
            r.counts["pending"] += 1
            continue
        r.ledger_contracts.append(c)
        r.counts["invalid"] += int(dup or filing != FilingClass.VALID)
        r.counts["valid"] += int(not dup and filing == FilingClass.VALID)
        r.counts["duplicate"] += int(dup)
    return r

def _none_placeholders(contracts: Sequence[Contract], projects: Sequence[Project],
                       at: str, links: Sequence[Link] = ()) -> list[Link]:
    """Two-sided explicit none placeholders (I-NONE-EXPLICIT) for every side
    not covered by a non-none pair link (slice 7: linker output decides which
    explicit placeholders are still required)."""
    ev = Evidenced(EvidenceGrade.INFERRED, "cpr:aggregator", at,
                   "explicit confidence=none placeholder: no reconciled pair")
    linked_c = {l.contract_no for l in links
                if getattr(l.confidence, "value", l.confidence)
                != LinkConfidence.NONE.value}
    linked_p = {l.project_no for l in links
                if getattr(l.confidence, "value", l.confidence)
                != LinkConfidence.NONE.value}
    out = [Link(c.contract_no, None, LinkConfidence.NONE, None, ev)
           for c in contracts if c.contract_no not in linked_c]
    out += [Link(None, p.project_no, LinkConfidence.NONE, None, ev)
            for p in projects if p.project_no not in linked_p]
    return out

@dataclass
class AssemblyResult:
    ledger: Ledger
    report: Report
    filing: FilingResult
    timing: dict[str, float]

def assemble_and_validate(
    *, customer: CustomerEntity, contracts: Sequence[Contract],
    projects: Sequence[Project], work_items: Sequence[WorkItem],
    obligations: Sequence[PerformanceObligation], proofs: dict[str, FetchProof],
    now: datetime, ambiguity=None, links: Optional[Sequence[Link]] = None,
    fuzzy_links: Optional[Sequence[Link]] = None,
    expected_sources: Sequence[str] = EXPECTED_SOURCES,
    thresholds: Optional[Thresholds] = None, timing: Optional[dict] = None,
    spec_version: str = SPEC_VERSION) -> AssemblyResult:
    """Assemble the Ledger (口径 A + none placeholders) and run S4 validate."""
    at, filing = now.isoformat(timespec="seconds"), \
        bucket_contracts_filing(contracts)
    pair_links = list(links if links is not None else (fuzzy_links or []))
    # Declared money MUST equal validate recomputation (I-AMOUNT): void/dup
    # excluded; pending rows were never put in the ledger.
    amounts: dict[str, float] = {}
    for c in filing.ledger_contracts:
        if not _is_dup(c) and (c.status or "").strip() not in VOID_STATUSES \
                and c.amount is not None:
            amounts[c.currency] = amounts.get(c.currency, 0.0) + float(c.amount)
    links = (_none_placeholders(filing.ledger_contracts, projects, at,
                                pair_links) + pair_links)
    n = filing.counts
    ledger = Ledger(
        customer=customer, ambiguity=ambiguity, generated_at=at,
        spec_version=spec_version, contracts=list(filing.ledger_contracts),
        projects=list(projects), work_items=list(work_items),
        obligations=list(obligations), links=links, proofs=dict(proofs),
        referenced_sources=list(expected_sources),
        metrics={"amounts_by_currency": amounts, "oa_contract_recalled": n["total"],
                 "valid_contract_count": n["valid"], "invalid_count": n["invalid"],
                 "pending_count": n["pending"], "duplicate_count": n["duplicate"],
                 "projects_count": len(projects), "work_items_count": len(work_items),
                 "obligations_count": len(obligations),
                 "links_none_placeholder": len(links) - len(pair_links),
                 "links_pair": len(pair_links),
                 "links_fuzzy_pending_gate1": sum(
                     1 for l in pair_links
                     if getattr(l.confidence, "value", l.confidence)
                     == LinkConfidence.FUZZY.value and not l.gate1_decided),
                 "collect_elapsed_ms": dict(timing or {})},
        quality={"filing_buckets": {"valid": n["valid"], "invalid": n["invalid"],
                                    "pending": n["pending"]},
                 "pending_contracts": filing.pending})
    report = validate_ledger(ledger, now=now, thresholds=thresholds)
    ledger.quality["violations"] = [
        {"code": v.code, "severity": v.severity, "message": v.message,
         "ref": dict(v.ref)} for v in report.violations]
    ledger.quality["error_codes"] = report.codes("error")
    ledger.quality["warn_codes"] = report.codes("warn")
    ledger.quality["has_errors"] = report.has_errors
    ledger.quality["excluded_contracts"] = [*report.excluded_contracts, *(
        {"contract_no": p["contract_no"], "currency": p["currency"],
         "amount": p["amount"], "reason": p["reason"], "duplicate_of": None}
        for p in filing.pending)]
    return AssemblyResult(ledger, report, filing, dict(timing or {}))
