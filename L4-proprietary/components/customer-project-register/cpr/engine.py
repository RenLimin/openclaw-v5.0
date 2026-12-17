"""CPR S1..S5 state machine (slice 6) — pure steps + checkpointed runner.

DETAIL §6 S1_INIT→S2_IDENTITY→S3_COLLECT→S4_VALIDATE→S5_READY; gate0/gate1
never skippable. Failure/pause states S2_AMBIGUOUS / S3_SOURCE_UNAVAILABLE /
S4_FUZZY_PENDING (gate1 hook) / S4_FAILED (validate ERRORs; fail-closed,
never raised). Steps pure (state,ctx)->state with injected clock/timer;
Engine only persists transitions.
"""
from __future__ import annotations

import time
from dataclasses import fields, is_dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Callable, Optional, Sequence
from pdl import (AmbiguityReport, Contract, CustomerEntity, DedupStatus,
                 Evidenced, EvidenceGrade, FetchProof, Link, LinkConfidence,
                 ObligationState, PerformanceObligation, Project, ProjectType,
                 ResolveState, SourceUnavailable, Thresholds, WorkItem)
from .aggregator import AssemblyResult, assemble_and_validate, bucket_contracts_filing
from .identity.resolver import EntityRegistry, approve_gate0
from .linker import LinkThresholds, gate1_decide as linker_gate1, match as linker_match
from .state import CheckpointStore

SHANGHAI_TZ = timezone(timedelta(hours=8))
(S1_INIT, S2_IDENTITY, S2_AMBIGUOUS, S3_COLLECT, S3_SOURCE_UNAVAILABLE, S4_VALIDATE,
 S4_FUZZY_PENDING, S4_FAILED, S5_READY) = (
    "S1_INIT", "S2_IDENTITY", "S2_AMBIGUOUS", "S3_COLLECT", "S3_SOURCE_UNAVAILABLE",
    "S4_VALIDATE", "S4_FUZZY_PENDING", "S4_FAILED", "S5_READY")
PAUSE_STATES = frozenset({S2_AMBIGUOUS, S3_SOURCE_UNAVAILABLE, S4_FUZZY_PENDING,
                          S4_FAILED, S5_READY})
OA, ONES = "oa", "ones"

_ENUM_FIELDS = {"Evidenced": {"grade": EvidenceGrade},
    "CustomerEntity": {"resolve_state": ResolveState},
    "Contract": {"dedup_status": DedupStatus}, "Project": {"ptype": ProjectType},
    "PerformanceObligation": {"product_line_grade": EvidenceGrade, "state": ObligationState},
    "Link": {"confidence": LinkConfidence}}
_TYPES = {c.__name__: c for c in (Evidenced, CustomerEntity, AmbiguityReport,
          Contract, Project, WorkItem, PerformanceObligation, Link, FetchProof)}

def _encode(o: Any) -> Any:
    if is_dataclass(o) and not isinstance(o, type):
        return {"__type__": type(o).__name__,
                **{f.name: _encode(getattr(o, f.name)) for f in fields(o)}}
    if isinstance(o, Enum):
        return o.value
    if isinstance(o, dict):
        return {k: _encode(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_encode(v) for v in o]
    return o

def _decode(o: Any) -> Any:
    if isinstance(o, dict):
        kind = o.get("__type__")
        if kind in _TYPES:
            kw = {k: _decode(v) for k, v in o.items() if k != "__type__"}
            for n, ec in _ENUM_FIELDS.get(kind, {}).items():
                if kw.get(n) is not None:
                    kw[n] = ec(kw[n])
            return _TYPES[kind](**kw)
        return {k: _decode(v) for k, v in o.items()}
    return [_decode(v) for v in o] if isinstance(o, list) else o

def new_state(task_id: str, customer_ref: str,
              fuzzy_links: Optional[Sequence[Link]] = None) -> dict[str, Any]:
    return {"task_id": task_id, "current_state": S1_INIT, "customer_ref": customer_ref,
            "gate0": None, "resolved": None,
            "collected": {"contracts": [], "projects": [], "work_items": [],
                          "obligations": [], "proofs": {}, "available_sources": [],
                          "missing_sources": [], "timing_ms": {}},
            # slice 7: full pair-link set (exact/fuzzy/none). Pre-seeding
            # links at start is an injection seam (tests): they stand in for
            # the S4 linker output and are not overwritten.
            "links": [_encode(l) for l in (fuzzy_links or [])],
            "links_computed": bool(fuzzy_links),
            "s4": None, "error": None, "event_log": [], "gate1_decisions": []}

def _log(state, now: datetime, kind: str, **detail) -> None:
    state["event_log"].append({"seq": len(state["event_log"]) + 1,
        "at": now.isoformat(timespec="seconds"),
        "from": state["current_state"], "kind": kind, **detail})

def step_identity(state: dict, ctx: "EngineContext") -> dict:
    """S2: candidate recall + gate0 (never skippable)."""
    now = ctx.clock()
    try:
        oa = ctx.oa_source.resolve_candidates(state["customer_ref"])
        ones = ctx.ones_source.resolve_candidates(state["customer_ref"])
    except SourceUnavailable as exc:
        state["error"] = {"stage": S2_IDENTITY, "type": type(exc).__name__,
                          "message": str(exc)}
        _log(state, now, "source_unavailable", stage=S2_IDENTITY, detail=str(exc))
        return state
    d = approve_gate0(state["customer_ref"], oa, ones, ctx.registry, clock=ctx.clock)
    state["gate0"] = {"approved": d.approved, "decided_at": d.decided_at,
        "canonical_name": d.resolved.canonical_name if d.resolved else None,
        "ambiguity": _encode(d.ambiguity), "basis": list(d.basis), "excluded": list(d.excluded)}
    state["resolved"] = _encode(d.resolved) if d.resolved else None
    _log(state, now, "gate0", approved=d.approved,
         canonical_name=state["gate0"]["canonical_name"],
         reasons=(d.ambiguity.reasons if d.ambiguity else []))
    state["current_state"] = S3_COLLECT if d.approved else S2_AMBIGUOUS
    return state

def _collect_side(state, ctx, side: str) -> None:
    """Materialize one side into state['collected'] (may raise SourceUnavailable)."""
    now, t0, name = ctx.clock(), ctx.timer(), state["gate0"]["canonical_name"]
    c = state["collected"]
    if side == OA:
        contracts = list(ctx.oa_source.enumerate_contracts(name))
        c["contracts"], c["proofs"][OA] = contracts, ctx.oa_source.snapshot_proof()
        counts = {"contracts": len(contracts)}
    else:
        projects = list(ctx.ones_source.enumerate_projects(
            CustomerEntity(canonical_name=name)))
        wi = [w for p in projects for w in ctx.ones_source.enumerate_work_items(p)]
        obl = [o for p in projects for o in ctx.ones_source.enumerate_obligations(p)]
        c["projects"], c["work_items"], c["obligations"] = projects, wi, obl
        c["proofs"][ONES] = ctx.ones_source.snapshot_proof()
        counts = {"projects": len(projects), "work_items": len(wi), "obligations": len(obl)}
    c["timing_ms"][side] = round((ctx.timer() - t0) * 1000, 3)
    c["available_sources"].append(side)
    _log(state, now, "collect_side", side=side, counts=counts)

def step_collect(state: dict, ctx: "EngineContext") -> dict:
    """S3: both sides; a SourceUnavailable side stops (never fakes empty)."""
    now = ctx.clock()
    for side in (OA, ONES):
        try:
            _collect_side(state, ctx, side)
        except SourceUnavailable as exc:
            state["error"] = {"stage": S3_COLLECT, "side": side,
                              "type": type(exc).__name__, "message": str(exc)}
            state["collected"]["missing_sources"].append(side)
            _log(state, now, "source_unavailable", side=side, detail=str(exc))
            state["current_state"] = S3_SOURCE_UNAVAILABLE
            return state
    state["current_state"] = S4_VALIDATE
    return state

def assemble_from_state(state: dict, ctx: "EngineContext", *,
                        now: Optional[datetime] = None) -> AssemblyResult:
    c = state["collected"]
    return assemble_and_validate(
        customer=_decode(state["resolved"]), contracts=c["contracts"],
        projects=c["projects"], work_items=c["work_items"],
        obligations=c["obligations"], proofs=c["proofs"], now=now or ctx.clock(),
        links=_decode(state.get("links")),
        expected_sources=c["available_sources"], thresholds=ctx.thresholds,
        timing=c["timing_ms"])


def run_linker(state: dict, ctx: "EngineContext") -> list[Link]:
    """S4 linker pass over the 口径 A ledger contracts (pure, no clock)."""
    filing = bucket_contracts_filing(state["collected"]["contracts"])
    return linker_match(filing.ledger_contracts, state["collected"]["projects"],
                        weights=ctx.linker_weights,
                        thresholds=ctx.linker_thresholds)

def _fuzzy_pending(link: Link) -> bool:
    return getattr(link.confidence, "value", link.confidence) \
        == LinkConfidence.FUZZY.value and not link.gate1_decided

def step_validate(state: dict, ctx: "EngineContext") -> dict:
    """S4 mandatory validate; an undecided fuzzy link pauses at gate1."""
    now = ctx.clock()
    if not state.get("links_computed"):
        state["links"] = _encode(run_linker(state, ctx))
        state["links_computed"] = True
    links = _decode(state.get("links"))
    pending = [l for l in links if _fuzzy_pending(l)]
    if pending:
        _log(state, now, "fuzzy_pending", count=len(pending))
        state["current_state"] = S4_FUZZY_PENDING
        return state
    r = assemble_from_state(state, ctx, now=now)
    _log(state, now, "validate", errors=r.report.codes("error"),
         warns=r.report.codes("warn"), valid_amounts=dict(r.report.valid_amounts))
    state["s4"] = {"error_codes": r.report.codes("error"), "warn_codes": r.report.codes("warn"),
                   "valid_amounts": dict(r.report.valid_amounts),
                   "metrics": dict(r.ledger.metrics), "quality": dict(r.ledger.quality)}
    state["current_state"] = S4_FAILED if r.report.has_errors else S5_READY
    return state

def gate1_decide(state: dict, decisions: Sequence[dict[str, Any]],
                 ctx: "EngineContext") -> dict:
    """Gate1 HITL hook: adjudicate fuzzy links then re-enter S4 (validate is
    re-run after write-back, DETAIL §6 C8/E-6)."""
    if state["current_state"] != S4_FUZZY_PENDING:
        raise RuntimeError(f"not at {S4_FUZZY_PENDING}")
    now = ctx.clock()
    by_key = {(l.contract_no, l.project_no): l for l in _decode(state.get("links"))}
    decided = []
    for d in decisions:
        link = by_key.get((d.get("contract_no"), d.get("project_no")))
        if link is None:
            raise KeyError(f"no fuzzy link for {d}")
        adjudicated = linker_gate1(link, d["confidence"], d.get("note", ""))
        # stamp the adjudication instant onto the (clock-injected) evidence
        adjudicated.evidence.observed_at = now.isoformat(timespec="seconds")
        decided.append(adjudicated)
    rest = [l for l in _decode(state.get("links"))
            if (l.contract_no, l.project_no) not in
            {(d.get("contract_no"), d.get("project_no")) for d in decisions}]
    state["links"] = _encode(rest + decided)
    state["gate1_decisions"].append({"at": now.isoformat(timespec="seconds"),
                                     "decisions": [dict(d) for d in decisions]})
    _log(state, now, "gate1", count=len(decided))
    state["current_state"] = S4_VALIDATE
    return state

_STEPS = {S2_IDENTITY: step_identity, S3_COLLECT: step_collect,
          S4_VALIDATE: step_validate}

def advance(state: dict, ctx: "EngineContext") -> dict:
    """Pure one-step transition; pause/terminal/error states return unchanged."""
    if state["current_state"] in PAUSE_STATES or state.get("error"):
        return state
    if state["current_state"] == S1_INIT:
        state["current_state"] = S2_IDENTITY
        _log(state, ctx.clock(), "transition", to=S2_IDENTITY)
        return state
    step = _STEPS.get(state["current_state"])
    if step is None:
        raise RuntimeError(f"no step for state {state['current_state']!r}")
    return step(state, ctx)

class EngineContext:
    def __init__(self, oa_source, ones_source, registry: EntityRegistry, *,
                 clock: Optional[Callable[[], datetime]] = None,
                 timer: Optional[Callable[[], float]] = None,
                 thresholds: Optional[Thresholds] = None,
                 linker_weights: Optional[dict] = None,
                 linker_thresholds: Optional[LinkThresholds] = None) -> None:
        self.oa_source, self.ones_source, self.registry = oa_source, ones_source, registry
        self.clock = clock or (lambda: datetime.now(tz=SHANGHAI_TZ))
        self.timer, self.thresholds = timer or time.perf_counter, thresholds
        self.linker_weights, self.linker_thresholds = linker_weights, linker_thresholds

class Engine:
    """Persists each pure transition to the checkpoint; resumable."""
    def __init__(self, ctx: EngineContext, store: CheckpointStore) -> None:
        self.ctx, self.store = ctx, store
    def start(self, task_id: str, customer_ref: str, *,
              fuzzy_links: Optional[Sequence[Link]] = None) -> dict:
        if self.store.load(task_id) is not None:
            raise ValueError(f"task already exists: {task_id}")
        self.store.save(new_state(task_id, customer_ref, fuzzy_links))
        return self.run_until_pause(task_id)
    def run_until_pause(self, task_id: str) -> dict:
        encoded = self.store.load(task_id)
        if encoded is None:
            raise KeyError(task_id)
        state = _decode(encoded)
        while state["current_state"] not in PAUSE_STATES and not state.get("error"):
            state = advance(state, self.ctx)
            self.store.save(_encode(state))
        return state
    def resume(self, task_id: str) -> dict:
        return self.run_until_pause(task_id)
    def get(self, task_id: str) -> Optional[dict]:
        encoded = self.store.load(task_id)
        return None if encoded is None else _decode(encoded)
    def decide_gate1(self, task_id: str,
                     decisions: Sequence[dict[str, Any]]) -> dict:
        encoded = self.store.load(task_id)
        if encoded is None:
            raise KeyError(task_id)
        self.store.save(_encode(
            gate1_decide(_decode(encoded), decisions, self.ctx)))
        return self.run_until_pause(task_id)
