"""PDL §4 invariant validator — fail-closed, pure function (slice 2).

``validate_ledger`` performs NO IO, reads NO system clock and calls no LLM.
``now`` and all thresholds are injected: replaying the same ledger with the
same ``now`` always yields an identical :class:`Report`.

ERROR rules (block delivery; codes match DETAIL §4): I-ENTITY / I-WI-COUNT /
I-OBL-SUM / I-LINK-BUCKET / I-EXACT-KEY / I-FUZZY-GATE / I-NONE-EXPLICIT /
I-NO-DUP-PROJ / I-PROOF / I-EVIDENCE / I-AMOUNT.
WARN rules (quality signals): W-STALE-SOURCE / W-PRODUCT-INFERRED /
W-OWNER-MISSING / W-DEDUP.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional

from .enums import (
    DedupStatus,
    EvidenceGrade,
    LinkConfidence,
    ObligationState,
    ResolveState,
)
from .models import AmbiguityReport, Ledger

VOID_STATUSES = frozenset({"作废", "无效"})
_PLACEHOLDER_OWNERS = frozenset(
    {"", "-", "--", "tbd", "n/a", "na", "none", "null", "未分配", "待定", "无"}
)
_AMOUNT_REL_TOL = 1e-9
_AMOUNT_ABS_TOL = 1e-6


@dataclass(frozen=True)
class Severity:
    ERROR = "error"
    WARN = "warn"


@dataclass(frozen=True)
class Violation:
    code: str
    severity: str  # "error" | "warn"
    message: str
    ref: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Thresholds:
    """Injected thresholds; defaults are vendor-neutral (DETAIL §4)."""

    stale_days: float = 7.0
    product_inferred_ratio: float = 0.20
    owner_missing_ratio: float = 0.30


@dataclass
class Report:
    violations: list[Violation] = field(default_factory=list)
    # Recomputed money view: valid sums per currency plus the contracts
    # excluded from the valid total (void/invalid/duplicate), listed
    # separately (PDL-REQ-14: never double-counted, never silently dropped).
    valid_amounts: dict[str, float] = field(default_factory=dict)
    excluded_contracts: list[dict[str, Any]] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(v.severity == Severity.ERROR for v in self.violations)

    @property
    def ok(self) -> bool:
        """Deliverable only when no ERROR-level violation exists."""
        return not self.has_errors

    def codes(self, severity: Optional[str] = None) -> list[str]:
        return [v.code for v in self.violations
                if severity is None or v.severity == severity]


def _enum(value, enum_cls) -> str:
    return value.value if isinstance(value, enum_cls) else str(value)


def _is_void(contract) -> bool:
    return (contract.status or "").strip() in VOID_STATUSES


def _amount_equal(a: float, b: float) -> bool:
    return abs(a - b) <= max(_AMOUNT_ABS_TOL, _AMOUNT_REL_TOL * max(abs(a), abs(b)))


def validate_ledger(
    ledger: Ledger,
    *,
    now: datetime,
    thresholds: Optional[Thresholds] = None,
) -> Report:
    """Validate a ledger against every DETAIL §4 invariant (pure; no clock)."""
    if not isinstance(now, datetime):
        raise TypeError("now must be a datetime.datetime instance")
    th = thresholds if thresholds is not None else Thresholds()

    report = Report()
    err = report.violations.append  # fixed rule order => deterministic output

    contracts = list(ledger.contracts)
    projects = list(ledger.projects)
    work_items = list(ledger.work_items)
    obligations = list(ledger.obligations)
    links = list(ledger.links)
    contract_nos = {c.contract_no for c in contracts}
    project_nos = {p.project_no for p in projects}

    # --- I-ENTITY: ambiguous entities may only carry an ambiguity list --- #
    if _enum(ledger.customer.resolve_state, ResolveState) == ResolveState.AMBIGUOUS.value:
        kind = "without" if ledger.ambiguity is None else "with"
        err(Violation(
            "I-ENTITY", Severity.ERROR,
            f"customer resolve_state=ambiguous ({kind} AmbiguityReport): only "
            "the ambiguity list is allowed, formal ledger forbidden",
            {"customer": ledger.customer.canonical_name},
        ))

    # --- I-NO-DUP-PROJ --------------------------------------------------- #
    seen_projects: set[str] = set()
    for project in projects:
        if project.project_no in seen_projects:
            err(Violation("I-NO-DUP-PROJ", Severity.ERROR,
                          f"duplicate project_no {project.project_no!r}",
                          {"project_no": project.project_no}))
        seen_projects.add(project.project_no)

    # --- I-WI-COUNT ------------------------------------------------------ #
    wi_groups: dict[str, int] = {}
    for wi in work_items:
        wi_groups[wi.project_no] = wi_groups.get(wi.project_no, 0) + 1
        if wi.project_no not in project_nos:
            err(Violation(
                "I-WI-COUNT", Severity.ERROR,
                f"work item {wi.number!r} belongs to unknown project_no "
                f"{wi.project_no!r}",
                {"work_item": wi.number, "project_no": wi.project_no}))
    if sum(wi_groups.values()) != len(work_items):
        err(Violation(
            "I-WI-COUNT", Severity.ERROR,
            "work items grouped by project_no do not sum to total work items",
            {"grouped": sum(wi_groups.values()), "total": len(work_items)}))

    # --- I-OBL-SUM (per project and global; done+open == total) ---------- #
    obl_groups: dict[str, dict[str, int]] = {}
    for obl in obligations:
        b = obl_groups.setdefault(obl.project_no, {"total": 0, "done": 0, "open": 0})
        b["total"] += 1
        state = _enum(obl.state, ObligationState)
        if state == ObligationState.DONE.value:
            b["done"] += 1
        elif state == ObligationState.OPEN.value:
            b["open"] += 1
        if obl.project_no not in project_nos:
            err(Violation(
                "I-OBL-SUM", Severity.ERROR,
                f"obligation {obl.obligation_no!r} belongs to unknown "
                f"project_no {obl.project_no!r}",
                {"obligation_no": obl.obligation_no, "project_no": obl.project_no}))
    for pno, b in obl_groups.items():
        if b["done"] + b["open"] != b["total"]:
            err(Violation(
                "I-OBL-SUM", Severity.ERROR,
                f"project {pno!r}: done+open ({b['done']}+{b['open']}) != total "
                f"obligations ({b['total']})", {"project_no": pno, **b}))
    g_total = len(obligations)
    g_done = sum(1 for o in obligations
                 if _enum(o.state, ObligationState) == ObligationState.DONE.value)
    g_open = g_total - g_done - sum(
        1 for o in obligations
        if _enum(o.state, ObligationState) not in
        {ObligationState.DONE.value, ObligationState.OPEN.value})
    if g_done + g_open != g_total:
        err(Violation(
            "I-OBL-SUM", Severity.ERROR,
            f"global: done+open ({g_done}+{g_open}) != total obligations ({g_total})",
            {"total": g_total, "done": g_done, "open": g_open}))

    # --- I-LINK-BUCKET: Link rows are the reconciliation unit ------------ #
    bucket_counts = {c.value: 0 for c in LinkConfidence}
    for index, link in enumerate(links):
        conf = _enum(link.confidence, LinkConfidence)
        ref = {"link_index": index, "contract_no": link.contract_no,
               "project_no": link.project_no}
        if conf in bucket_counts:
            bucket_counts[conf] += 1
        else:
            err(Violation(
                "I-LINK-BUCKET", Severity.ERROR,
                f"link #{index} has invalid confidence {conf!r}: each link must "
                "carry exactly one of exact/fuzzy/none", ref))
        if link.contract_no is not None and link.contract_no not in contract_nos:
            err(Violation(
                "I-LINK-BUCKET", Severity.ERROR,
                f"link #{index} references unknown contract_no "
                f"{link.contract_no!r}: link-side/contract-side counts do not "
                "reconcile", ref))
        if link.project_no is not None and link.project_no not in project_nos:
            err(Violation(
                "I-LINK-BUCKET", Severity.ERROR,
                f"link #{index} references unknown project_no {link.project_no!r}: "
                "link-side/project-side counts do not reconcile", ref))
    if sum(bucket_counts.values()) != len(links):
        err(Violation(
            "I-LINK-BUCKET", Severity.ERROR,
            "exact+fuzzy+none row counts do not sum to total links",
            {**bucket_counts, "total": len(links)}))

    # --- I-EXACT-KEY / I-FUZZY-GATE ------------------------------------- #
    for index, link in enumerate(links):
        conf = _enum(link.confidence, LinkConfidence)
        ref = {"link_index": index, "contract_no": link.contract_no,
               "project_no": link.project_no}
        if conf == LinkConfidence.EXACT.value:
            problems = []
            if not link.contract_no:
                problems.append("exact link has no contract_no key")
            elif link.contract_no not in link.matched_by:
                problems.append("matched_by does not contain the contract_no key; "
                                "a score can never produce exact")
            if link.contract_no and link.contract_no not in contract_nos:
                problems.append("contract_no not present in contracts")
            if _enum(link.evidence.grade, EvidenceGrade) != EvidenceGrade.VERIFIED.value:
                problems.append("link evidence grade is not verified")
            for problem in problems:
                err(Violation("I-EXACT-KEY", Severity.ERROR, problem, ref))
        elif conf == LinkConfidence.FUZZY.value and not link.gate1_decided:
            err(Violation(
                "I-FUZZY-GATE", Severity.ERROR,
                f"fuzzy link #{index} has gate1_decided!=true; undecided fuzzy "
                "matches must not enter the formal ledger", ref))

    # --- I-NONE-EXPLICIT (two-sided explicit placeholders) --------------- #
    linked_projects = {l.project_no for l in links
                       if _enum(l.confidence, LinkConfidence) != LinkConfidence.NONE.value
                       and l.project_no is not None}
    linked_contracts = {l.contract_no for l in links
                        if _enum(l.confidence, LinkConfidence) != LinkConfidence.NONE.value
                        and l.contract_no is not None}
    none_project_ph = {l.project_no for l in links
                       if _enum(l.confidence, LinkConfidence) == LinkConfidence.NONE.value
                       and l.project_no is not None and l.contract_no is None}
    none_contract_ph = {l.contract_no for l in links
                        if _enum(l.confidence, LinkConfidence) == LinkConfidence.NONE.value
                        and l.contract_no is not None and l.project_no is None}
    for project in projects:
        if project.project_no not in linked_projects and \
                project.project_no not in none_project_ph:
            err(Violation(
                "I-NONE-EXPLICIT", Severity.ERROR,
                f"project {project.project_no!r} has no non-none link and no "
                "confidence=none, contract_no=null placeholder row",
                {"project_no": project.project_no, "side": "project"}))
    for contract in contracts:
        if contract.contract_no not in linked_contracts and \
                contract.contract_no not in none_contract_ph:
            err(Violation(
                "I-NONE-EXPLICIT", Severity.ERROR,
                f"contract {contract.contract_no!r} has no non-none link and no "
                "confidence=none, project_no=null placeholder row",
                {"contract_no": contract.contract_no, "side": "contract"}))

    # --- I-PROOF: per referenced_sources; source ids open; fail-closed --- #
    proofs = dict(ledger.proofs)
    for source_id in list(ledger.referenced_sources):
        proof = proofs.get(source_id)
        if proof is None:
            err(Violation(
                "I-PROOF", Severity.ERROR,
                f"referenced source {source_id!r} has no FetchProof: source "
                "defect, not a degradation", {"source_id": source_id}))
        elif proof.page_capped:
            err(Violation(
                "I-PROOF", Severity.ERROR,
                f"source {source_id!r} fetch is page_capped=true (full snapshot "
                "not proven): source defect, delivery blocked",
                {"source_id": source_id}))

    # --- I-EVIDENCE: verified needs source+observed_at; inferred note ----- #
    targets: list[tuple[str, str, Any]] = [
        ("customer", ledger.customer.canonical_name, ledger.customer.evidence)]
    if isinstance(ledger.ambiguity, AmbiguityReport):
        if ledger.ambiguity.evidence is not None:
            targets.append(("ambiguity", ledger.ambiguity.customer_ref,
                            ledger.ambiguity.evidence))
        for cand in ledger.ambiguity.candidates:
            targets.append(("ambiguity_candidate", cand.canonical_name, cand.evidence))
    targets += [("contract", c.contract_no, c.evidence) for c in contracts]
    targets += [("project", p.project_no, p.evidence) for p in projects]
    targets += [("work_item", w.number, w.evidence) for w in work_items]
    targets += [("obligation", o.obligation_no, o.evidence) for o in obligations]
    targets += [("link", str(i), l.evidence) for i, l in enumerate(links)]
    for kind, key, evr in targets:
        ref = {"kind": kind, "ref": key}
        if evr is None:
            err(Violation("I-EVIDENCE", Severity.ERROR,
                          f"{kind} {key!r} carries no evidence record", ref))
            continue
        grade = _enum(evr.grade, EvidenceGrade)
        if grade == EvidenceGrade.VERIFIED.value and (not evr.source or not evr.observed_at):
            err(Violation(
                "I-EVIDENCE", Severity.ERROR,
                f"{kind} {key!r}: verified evidence requires source and observed_at",
                ref))
        elif grade == EvidenceGrade.INFERRED.value and not evr.note:
            err(Violation(
                "I-EVIDENCE", Severity.ERROR,
                f"{kind} {key!r}: inferred evidence requires a note", ref))

    # --- I-AMOUNT: per-currency sums; void/invalid/duplicate listed ------ #
    valid_amounts: dict[str, float] = {}
    excluded: list[dict[str, Any]] = []
    for contract in contracts:
        is_dupe = _enum(contract.dedup_status, DedupStatus) == DedupStatus.DUPLICATE_OF.value
        if is_dupe or _is_void(contract):
            excluded.append({
                "contract_no": contract.contract_no, "currency": contract.currency,
                "amount": contract.amount,
                "reason": "duplicate_of" if is_dupe
                          else f"void_status:{contract.status.strip()}",
                "duplicate_of": contract.duplicate_of})
        elif contract.amount is not None:
            valid_amounts[contract.currency] = \
                valid_amounts.get(contract.currency, 0.0) + float(contract.amount)
    report.valid_amounts = valid_amounts
    report.excluded_contracts = excluded

    declared = ledger.metrics.get("amounts_by_currency") if ledger.metrics else None
    if declared is not None:
        for currency, value in dict(declared).items():
            actual = valid_amounts.get(currency, 0.0)
            if not _amount_equal(float(value), actual):
                err(Violation(
                    "I-AMOUNT", Severity.ERROR,
                    f"currency {currency!r}: declared aggregate {value} != sum of "
                    f"valid contract details {actual}",
                    {"currency": currency, "declared": float(value),
                     "recomputed": actual}))
        for currency, actual in valid_amounts.items():
            if currency not in declared and not _amount_equal(actual, 0.0):
                err(Violation(
                    "I-AMOUNT", Severity.ERROR,
                    f"currency {currency!r}: valid details sum to {actual} but no "
                    "aggregate is declared",
                    {"currency": currency, "recomputed": actual}))

    # ------------------------------------------------------------------ #
    # WARNs (quality signals; never block delivery)
    # ------------------------------------------------------------------ #
    warn = report.violations.append

    # W-STALE-SOURCE: spread between any two source fetch times.
    fetched: list[tuple[str, datetime]] = []
    for source_id in list(ledger.referenced_sources):
        proof = proofs.get(source_id)
        if proof is None:
            continue
        try:
            fetched.append((source_id, datetime.fromisoformat(proof.fetched_at)))
        except ValueError:
            warn(Violation(
                "W-STALE-SOURCE", Severity.WARN,
                f"source {source_id!r} fetched_at is not ISO-parseable: "
                f"{proof.fetched_at!r}", {"source_id": source_id}))
    if len(fetched) >= 2:
        aware = [dt for _, dt in fetched if dt.tzinfo is not None]
        if aware and len(aware) != len(fetched):  # normalize naive timestamps
            tz = aware[0].tzinfo
            fetched = [(sid, dt if dt.tzinfo is not None else dt.replace(tzinfo=tz))
                       for sid, dt in fetched]
        oldest_sid, oldest = min(fetched, key=lambda x: x[1])
        newest_sid, newest = max(fetched, key=lambda x: x[1])
        if newest - oldest > timedelta(days=th.stale_days):
            warn(Violation(
                "W-STALE-SOURCE", Severity.WARN,
                f"sources {newest_sid!r} and {oldest_sid!r} fetched more than "
                f"{th.stale_days} days apart; degraded-snapshot notice required",
                {"newest_source": newest_sid, "oldest_source": oldest_sid,
                 "spread_days": (newest - oldest).total_seconds() / 86400.0}))

    # W-PRODUCT-INFERRED.
    if obligations:
        inferred = sum(
            1 for o in obligations
            if _enum(o.product_line_grade, EvidenceGrade) == EvidenceGrade.INFERRED.value)
        ratio = inferred / len(obligations)
        if ratio > th.product_inferred_ratio:
            warn(Violation(
                "W-PRODUCT-INFERRED", Severity.WARN,
                f"{inferred}/{len(obligations)} obligations have inferred "
                f"product_line (ratio {ratio:.2f} > {th.product_inferred_ratio})",
                {"inferred": inferred, "total": len(obligations), "ratio": ratio}))

    # W-OWNER-MISSING.
    if work_items:
        missing = sum(
            1 for wi in work_items
            if wi.owner is None or str(wi.owner).strip().lower() in _PLACEHOLDER_OWNERS)
        ratio = missing / len(work_items)
        if ratio > th.owner_missing_ratio:
            warn(Violation(
                "W-OWNER-MISSING", Severity.WARN,
                f"{missing}/{len(work_items)} work items have empty/placeholder "
                f"owner (ratio {ratio:.2f} > {th.owner_missing_ratio})",
                {"missing": missing, "total": len(work_items), "ratio": ratio}))

    # W-DEDUP.
    dupes = [c.contract_no for c in contracts
             if _enum(c.dedup_status, DedupStatus) == DedupStatus.DUPLICATE_OF.value]
    if dupes:
        warn(Violation(
            "W-DEDUP", Severity.WARN,
            f"{len(dupes)} contract(s) marked duplicate_of; verify the "
            f"de-duplication scope: {dupes}", {"contract_nos": dupes}))

    return report
