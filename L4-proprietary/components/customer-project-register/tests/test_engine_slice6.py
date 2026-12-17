"""CPR slice 6 — S1..S5 engine + aggregator + checkpoint (strict TDD).

All sources are injected fakes / ReplayTransport; ZERO network, ZERO real
browser, ZERO real customer data. now/timer are injected for determinism.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pdl import (
    Contract, CustomerEntity, DedupStatus, Evidenced, EvidenceGrade,
    FetchProof, Ledger, Link, LinkConfidence, ObligationState,
    PerformanceObligation, Project, ProjectType, ResolveState,
    SourceUnavailable, WorkItem,
)

from cpr import (
    CheckpointSchemaError, CheckpointStore, Engine, EngineContext,
    S1_INIT, S2_AMBIGUOUS, S2_IDENTITY, S3_COLLECT, S3_SOURCE_UNAVAILABLE,
    S4_FAILED, S4_FUZZY_PENDING, S4_VALIDATE, S5_READY, SCHEMA_VERSION,
    advance, assemble_and_validate, bucket_contracts_filing, gate1_decide,
    new_state, step_collect, step_identity, step_validate,
)
from cpr.identity.resolver import load_entity_registry

SH = timezone(timedelta(hours=8))
FIXED_NOW = datetime(2026, 12, 17, 12, 0, 0, tzinfo=SH)
OBS = "2026-12-17T12:00:00+08:00"
HEFEI = "合肥梆梆信息科技有限公司"
HUBEI = "湖北梆梆安全科技有限公司"
SHENZHEN = "深圳梆梆安全科技有限公司"
PNO = "SSXM-2026-0001"


def clock():
    return FIXED_NOW


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def perf(self):
        return self.t


# ── synthetic sources (implement the PDL ports by hand) ────────────────
def _ev(note, source="oa"):
    return Evidenced(EvidenceGrade.VERIFIED, source, OBS, note)


def make_contract(no, amount, status="已归档", *, dup=False, source="oa"):
    return Contract(
        contract_no=no, name=f"合同-{no}", buyer=HEFEI, seller=HEFEI,
        end_user=HEFEI, amount=amount, currency="CNY", status=status,
        service_start="2026-01-01", service_end="2026-12-31",
        dedup_status=DedupStatus.DUPLICATE_OF if dup else DedupStatus.UNIQUE,
        duplicate_of="XSZS-OTHER" if dup else None,
        evidence=_ev(f"synthetic {no}", source),
        vendor_ext={"archive_status": status})


def make_project():
    return Project(project_no=PNO, name="合肥梆梆正式项目 SSXM-2026-0001",
                   ptype=ProjectType.FORMAL, status_raw="进行中", year=2026,
                   evidence=_ev("synthetic project", "ones"),
                   vendor_ext={"ones_uuid": "SynProj01"})


def make_wi():
    return WorkItem(number="900001", project_no=PNO, name="交付工作项",
                    status_raw="进行中", owner="张三", issue_type="任务",
                    attachment_count=0, discussion_count=0,
                    evidence=_ev("synthetic wi", "ones"))


def make_obl():
    return PerformanceObligation(
        obligation_no="900101", project_no=PNO, name="项目履约义务",
        product_line="安全检测", product_line_grade=EvidenceGrade.VERIFIED,
        state=ObligationState.OPEN, status_raw="进行中",
        evidence=_ev("synthetic obligation", "ones"))


def proof(source):
    return FetchProof(source=source, source_id=source, fetched_at=OBS,
                      page_capped=False, last_page_size=1, page_size=1,
                      has_next_explicit=False, uri=f"synthetic://{source}")


class FakeOASource:
    def __init__(self, contracts=None, *, fail_at=None, candidates=None):
        self._contracts = contracts if contracts is not None else []
        self.fail_at = fail_at
        self._candidates = candidates

    def resolve_candidates(self, ref):
        if self.fail_at == "resolve":
            raise SourceUnavailable("oa boom")
        if self._candidates is not None:
            return self._candidates
        return [CustomerEntity(
            canonical_name=HEFEI, aliases=["合肥梆梆"],
            resolve_state=ResolveState.RESOLVED,
            evidence=_ev("oa candidate", "oa"))]

    def enumerate_contracts(self, client):
        if self.fail_at == "enumerate":
            raise SourceUnavailable("oa ledger missing")
        return list(self._contracts)

    def snapshot_proof(self):
        if self.fail_at == "proof":
            raise SourceUnavailable("oa no proof")
        return proof("oa")


class FakeONESSource:
    def __init__(self, *, projects=True, fail_at=None, candidates=None):
        self.projects_on = projects
        self.fail_at = fail_at
        self._candidates = candidates

    def resolve_candidates(self, ref):
        if self.fail_at == "resolve":
            raise SourceUnavailable("ones boom")
        if self._candidates is not None:
            return self._candidates
        return [CustomerEntity(
            canonical_name=HEFEI, resolve_state=ResolveState.RESOLVED,
            evidence=_ev("ones candidate", "ones"))]

    def enumerate_projects(self, customer):
        if self.fail_at == "projects":
            raise SourceUnavailable("ones transport down")
        return [make_project()] if self.projects_on else []

    def enumerate_work_items(self, project):
        if self.fail_at == "tasks":
            raise SourceUnavailable("ones tasks down")
        return [make_wi()]

    def enumerate_obligations(self, project):
        if self.fail_at == "obligations":
            raise SourceUnavailable("ones obligations down")
        return [make_obl()]

    def snapshot_proof(self):
        if self.fail_at == "proof":
            raise SourceUnavailable("ones no proof")
        return proof("ones")


def healthy_contracts():
    # valid 10000 (archived); pending 5000 (not archived); invalid 3000 (void)
    return [make_contract("XSZS-001", 10000.0, "已归档"),
            make_contract("XSZS-002", 5000.0, "未归档"),
            make_contract("XSZS-003", 3000.0, "无效")]


def make_ctx(oa=None, ones=None, *, timer=None, thresholds=None):
    return EngineContext(
        oa or FakeOASource(healthy_contracts()),
        ones or FakeONESSource(),
        load_entity_registry(),
        clock=clock, timer=timer or (lambda: 0.0), thresholds=thresholds)


def make_engine(tmp_path, oa=None, ones=None, *, timer=None, thresholds=None,
                db="cpr-test.sqlite3"):
    store = CheckpointStore(tmp_path / db)
    return Engine(make_ctx(oa, ones, timer=timer, thresholds=thresholds), store)


# ── ① happy path → S5_READY ─────────────────────────────────────────────
def test_happy_path_reaches_s5(tmp_path):
    engine = make_engine(tmp_path)
    state = engine.start("t-happy", "合肥梆梆")
    assert state["current_state"] == S5_READY
    assert state["s4"]["error_codes"] == []
    assert state["s4"]["valid_amounts"] == {"CNY": 10000.0}
    m = state["s4"]["metrics"]
    assert m["valid_contract_count"] == 1
    assert m["invalid_count"] == 1
    assert m["pending_count"] == 1
    assert m["projects_count"] == 1
    assert m["work_items_count"] == 1
    assert m["obligations_count"] == 1
    assert set(state["collected"]["available_sources"]) == {"oa", "ones"}
    assert state["collected"]["missing_sources"] == []
    assert state["error"] is None


# ── ② gate0 ambiguous → S2_AMBIGUOUS, S3 never runs ─────────────────────
def test_gate0_ambiguous_blocks(tmp_path):
    multi = [
        CustomerEntity(canonical_name=n, resolve_state=ResolveState.RESOLVED,
                       evidence=_ev(f"cand {n}", "oa"))
        for n in (HEFEI, HUBEI, SHENZHEN)]
    oa = FakeOASource([], candidates=multi)
    engine = make_engine(tmp_path, oa=oa)
    state = engine.start("t-amb", "梆梆")
    assert state["current_state"] == S2_AMBIGUOUS
    assert state["gate0"]["approved"] is False
    assert state["gate0"]["ambiguity"] is not None
    assert state["collected"]["contracts"] == []
    assert state["collected"]["projects"] == []
    assert state["collected"]["available_sources"] == []


# ── ③ S4 validate ERROR → S4_FAILED (fail-closed), no exception ─────────
def test_validate_error_stops_at_s4_failed(tmp_path):
    class BrokenONES(FakeONESSource):
        def enumerate_projects(self, customer):
            # project claims a different number than the WI belongs to
            return [Project(project_no="SSXM-OTHER", name="x",
                            ptype=ProjectType.FORMAL, status_raw="x", year=2026,
                            evidence=_ev("p", "ones"))]
    engine = make_engine(tmp_path, ones=BrokenONES())
    state = engine.start("t-fail", "合肥梆梆")
    assert state["current_state"] == S4_FAILED
    assert "I-WI-COUNT" in state["s4"]["error_codes"]
    # fail-closed: no S5 render state, still recorded as a normal state
    assert S5_READY not in state["current_state"]


# ── ④ checkpoint round-trip / schema / resume ───────────────────────────
def test_checkpoint_save_load_roundtrip(tmp_path):
    store = CheckpointStore(tmp_path / "cp.sqlite3")
    engine = Engine(make_ctx(), store)
    state = engine.start("t-rt", "合肥梆梆")
    assert state["current_state"] == S5_READY
    again = store.load("t-rt")
    assert again["current_state"] == S5_READY
    assert again["task_id"] == "t-rt"
    assert again["s4"]["valid_amounts"] == {"CNY": 10000.0}
    # collected contracts survive the dataclass JSON codec
    nos = {c["contract_no"] for c in again["collected"]["contracts"]}
    assert nos == {"XSZS-001", "XSZS-002", "XSZS-003"}
    assert again["collected"]["proofs"]["oa"]["source"] == "oa"
    assert store.list_states()[0]["current_state"] == S5_READY


def test_checkpoint_schema_version_recognized(tmp_path):
    db = tmp_path / "v.sqlite3"
    store = CheckpointStore(db)
    engine = Engine(make_ctx(), store)
    engine.start("t-v", "合肥梆梆")
    assert store.schema_version_of("t-v") == SCHEMA_VERSION
    # simulate a checkpoint written by future code
    import sqlite3
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE cpr_checkpoints SET schema_version=99")
        conn.commit()
    with pytest.raises(CheckpointSchemaError):
        store.load("t-v")


def test_resume_continues_from_recorded_state(tmp_path):
    db = tmp_path / "r.sqlite3"
    store = CheckpointStore(db)
    # interrupted mid-way: gate0 approved, sitting at S3_COLLECT, nothing run
    state = new_state("t-resume", "合肥梆梆")
    state["current_state"] = S3_COLLECT
    state["gate0"] = {"approved": True, "decided_at": OBS,
                      "canonical_name": HEFEI, "ambiguity": None,
                      "basis": [], "excluded": []}
    state["resolved"] = {
        "__type__": "CustomerEntity", "canonical_name": HEFEI,
        "aliases": ["合肥梆梆"], "exclude": [], "resolve_state": "resolved",
        "evidence": {"__type__": "Evidenced", "grade": "verified",
                     "source": "gate0", "observed_at": OBS, "note": "x"}}
    store.save(state)
    engine = Engine(make_ctx(), CheckpointStore(db))
    resumed = engine.resume("t-resume")
    assert resumed["current_state"] == S5_READY
    assert resumed["collected"]["available_sources"] == ["oa", "ones"]


# ── ⑤ now-injection determinism ─────────────────────────────────────────
def test_same_now_same_ledger_and_report():
    contracts = healthy_contracts()
    customer = CustomerEntity(
        canonical_name=HEFEI, resolve_state=ResolveState.RESOLVED,
        evidence=_ev("c", "oa"))
    kw = dict(customer=customer, contracts=contracts,
              projects=[make_project()], work_items=[make_wi()],
              obligations=[make_obl()],
              proofs={"oa": proof("oa"), "ones": proof("ones")},
              now=FIXED_NOW, expected_sources=["oa", "ones"])
    r1 = assemble_and_validate(**kw)
    r2 = assemble_and_validate(**kw)
    import dataclasses
    assert dataclasses.asdict(r1.ledger) == dataclasses.asdict(r2.ledger)
    assert [v.code for v in r1.report.violations] == \
           [v.code for v in r2.report.violations]
    assert r1.report.valid_amounts == r2.report.valid_amounts
    assert r1.report.has_errors is False


# ── ⑥ one side SourceUnavailable → stop, never fake empty ───────────────
def test_ones_unavailable_stops_at_s3(tmp_path):
    engine = make_engine(tmp_path, ones=FakeONESSource(fail_at="projects"))
    state = engine.start("t-src", "合肥梆梆")
    assert state["current_state"] == S3_SOURCE_UNAVAILABLE
    assert state["error"]["side"] == "ones"
    assert "SourceUnavailable" in state["error"]["type"]
    assert state["error"]["message"]
    assert "ones" in state["collected"]["missing_sources"]
    # OA side already collected honestly; ONES side not faked empty
    assert len(state["collected"]["contracts"]) == 3
    assert state["collected"]["projects"] == []
    assert "ones" not in state["collected"]["proofs"]


def test_oa_unavailable_stops_at_s3(tmp_path):
    engine = make_engine(tmp_path, oa=FakeOASource(fail_at="enumerate"))
    state = engine.start("t-src2", "合肥梆梆")
    assert state["current_state"] == S3_SOURCE_UNAVAILABLE
    assert state["error"]["side"] == "oa"
    assert state["collected"]["contracts"] == []
    assert state["collected"]["available_sources"] == []


# ── ⑦ 口径 A: pending/invalid excluded from valid money, metrics counted ─
def test_filing_bucket_a():
    result = bucket_contracts_filing(healthy_contracts())
    assert [c.contract_no for c in result.ledger_contracts] == \
           ["XSZS-001", "XSZS-003"]
    assert [p["contract_no"] for p in result.pending] == ["XSZS-002"]
    assert result.counts == {"total": 3, "valid": 1, "invalid": 1,
                             "pending": 1, "duplicate": 0}


def test_assembly_amount_obey_filing_a():
    customer = CustomerEntity(
        canonical_name=HEFEI, resolve_state=ResolveState.RESOLVED,
        evidence=_ev("c", "oa"))
    r = assemble_and_validate(
        customer=customer, contracts=healthy_contracts(),
        projects=[make_project()], work_items=[make_wi()],
        obligations=[make_obl()],
        proofs={"oa": proof("oa"), "ones": proof("ones")},
        now=FIXED_NOW)
    assert r.report.has_errors is False
    assert r.report.valid_amounts == {"CNY": 10000.0}  # 5000 pending excluded
    reasons = {e["contract_no"]: e["reason"]
               for e in r.ledger.quality["excluded_contracts"]}
    assert reasons["XSZS-002"] == "not_archived"
    assert reasons["XSZS-003"].startswith("void_status")


# ── ⑧ event log carries gate0 + validate entries ────────────────────────
def test_event_log_auditable(tmp_path):
    engine = make_engine(tmp_path)
    state = engine.start("t-log", "合肥梆梆")
    kinds = [e["kind"] for e in state["event_log"]]
    assert "gate0" in kinds
    assert "validate" in kinds
    gate0 = next(e for e in state["event_log"] if e["kind"] == "gate0")
    assert gate0["approved"] is True
    assert gate0["canonical_name"] == HEFEI
    validate = next(e for e in state["event_log"] if e["kind"] == "validate")
    assert validate["errors"] == []


# ── ⑨ pure transition: same state + input → same output ─────────────────
def test_advance_is_pure():
    ctx = make_ctx(timer=FakeClock().perf)
    s1 = new_state("t-pure", "合肥梆梆")
    s1["current_state"] = S2_IDENTITY
    s2 = copy.deepcopy(s1)
    out1 = advance(s1, ctx)
    out2 = advance(s2, ctx)
    assert out1["current_state"] == out2["current_state"] == S3_COLLECT
    assert out1["gate0"] == out2["gate0"]
    # feed S3 twice from identical states → identical collected payloads
    a = copy.deepcopy(out1)
    b = copy.deepcopy(out2)
    ra = advance(a, ctx)
    rb = advance(b, ctx)
    assert ra["current_state"] == rb["current_state"] == S4_VALIDATE
    assert ra["collected"]["available_sources"] == rb["collected"]["available_sources"]


# ── fuzzy gate1 hook: S4_FUZZY_PENDING → adjudicate → re-validate → S5 ──
def test_fuzzy_pending_then_gate1_adjudication(tmp_path):
    fuzzy = Link(
        contract_no="XSZS-001", project_no=PNO,
        confidence=LinkConfidence.FUZZY, score=0.62,
        evidence=_ev("matcher candidate", "cpr:linker"),
        matched_by=["fuzzy:name"], gate1_decided=False)
    engine = make_engine(tmp_path)
    state = engine.start("t-fuzzy", "合肥梆梆", fuzzy_links=[fuzzy])
    assert state["current_state"] == S4_FUZZY_PENDING
    kinds = [e["kind"] for e in state["event_log"]]
    assert "fuzzy_pending" in kinds
    state = engine.decide_gate1("t-fuzzy", [{
        "contract_no": "XSZS-001", "project_no": PNO,
        "confidence": LinkConfidence.NONE, "note": "人工裁决无对应"}])
    assert state["current_state"] == S5_READY
    assert any(e["kind"] == "gate1" for e in state["event_log"])
    # validate was RE-RUN after the decision
    validates = [e for e in state["event_log"] if e["kind"] == "validate"]
    assert len(validates) == 1


# ── integration: real ReplayTransport (slice 4) through S1→S5 ───────────
def test_engine_with_replay_transport_integration(tmp_path):
    """ONES source is the slice-4 ReplayTransport (zero network); OA side is
    an empty-but-available fake (no faked SourceUnavailable). gate0 resolves
    against a synthetic single-entity whitelist."""
    reg_yaml = tmp_path / "entities.yaml"
    reg_yaml.write_text(
        "version: 1\n"
        "entities:\n"
        "  - canonical_name: 合成示例\n"
        "    aliases: []\n"
        "    type: company\n"
        "    region: 合成\n"
        "    exclude_keywords: []\n", encoding="utf-8")
    from cpr.identity.resolver import load_entity_registry as load_reg
    from cpr.adapters.ones_replay import ONESProjectSource, ReplayTransport
    fixture_dir = Path(__file__).resolve().parent / "fixtures" / "ones" / "acme"
    replay = ONESProjectSource(
        transport=ReplayTransport(fixture_dir), team_uuid="SynTeamUUID0001",
        obligation_uuids=("SynTypeObl0001",),
        clock=clock, sleeper=lambda _s: None)

    class EmptyOA(FakeOASource):
        def resolve_candidates(self, ref):
            return []  # nothing on the contract side; still healthy

    store = CheckpointStore(tmp_path / "integ.sqlite3")
    ctx = EngineContext(EmptyOA([]), replay, load_reg(reg_yaml),
                        clock=clock, timer=lambda: 0.0)
    engine = Engine(ctx, store)
    state = engine.start("t-integ", "合成示例")
    assert state["current_state"] == S5_READY, state["s4"]
    assert state["s4"]["error_codes"] == []
    assert state["collected"]["available_sources"] == ["oa", "ones"]
    assert state["s4"]["metrics"]["projects_count"] == 6
