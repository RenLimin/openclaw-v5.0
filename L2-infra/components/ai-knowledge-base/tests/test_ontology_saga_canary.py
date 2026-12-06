"""P4 capability: multi-step Saga per-step readback evidence + first-step
canary gate (DESIGN-DETAIL-p4-oa-writeback-capability-v1.0 §3.1/§5).
"""
import os
import tempfile

import pytest

from ai_kb.db import AIKB
from ai_kb.ontology import (
    ActionRegistry, AssemblyGate, IdentityService, ProposalService,
)
from ai_kb.ontology.connectors.saga import (
    CanaryHalt, SagaOrchestrator, SagaStep,
)
from tests.ont_handlers import CompensationUnavailable


class RbConnector:
    """Duck-type connector with configurable apply/readback/compensate."""
    def __init__(self, name, *, matched=True, readable=True,
                 not_compensable=False, fail_apply=False):
        self.name = name
        self._matched = matched
        self._readable = readable
        self._not_compensable = not_compensable
        self._fail_apply = fail_apply
        self.applied = 0
        self.compensated = 0
        # external/non-compensable-style connector: first step must confirm
        self.requires_confirm = True

    def apply(self, ctx):
        self.applied += 1
        if self._fail_apply:
            raise RuntimeError(f"{self.name} apply failed")
        ctx.mark_success(self.name, {"written_back": True})

    def readback(self, ctx):
        if not self._readable:
            return None
        return {"matched": self._matched, "receipt": "rcp-" + self.name,
                "payload": '{"ok":true}'}

    def compensate(self, ctx):
        if self._not_compensable:
            raise CompensationUnavailable(f"{self.name} non-compensable")
        self.compensated += 1


def _orchestrate(c1, c2, hook=None):
    steps = [
        SagaStep(name="s0", connector=c1),
        SagaStep(name="s1", connector=c2),
    ]
    return SagaOrchestrator(steps).run(step_effect_hook=hook)


def test_hook_runs_after_each_successful_apply():
    seen = []
    c1, c2 = RbConnector("a"), RbConnector("b")
    rep = _orchestrate(c1, c2, hook=lambda step, ctx, seq: seen.append(seq))
    assert rep.ok is True
    assert seen == [0, 1]
    assert c1.applied == 1 and c2.applied == 1


def test_canary_halt_at_first_step_stops_later_steps_and_compensates():
    # first step readback mismatch -> hook halts; second step never applies
    c1 = RbConnector("a", matched=False, not_compensable=True)
    c2 = RbConnector("b")

    def hook(step, ctx, seq):
        rb = step.connector.readback(ctx)
        if seq == 0 and not (rb and rb.get("matched")):
            raise CanaryHalt("canary_unconfirmed")

    rep = _orchestrate(c1, c2, hook=hook)
    assert rep.ok is False
    assert rep.failed_step == "s0"
    assert "canary" in rep.error
    assert c2.applied == 0                      # later step NOT executed
    assert c1.applied == 1                      # canary step did apply
    assert rep.reconciliation_required is True  # OA-like non-compensable
    assert "s0" in rep.compensation_unavailable


def test_canary_halt_when_first_step_unreadable():
    c1 = RbConnector("a", readable=False, not_compensable=True)
    c2 = RbConnector("b")

    def hook(step, ctx, seq):
        rb = None
        try:
            rb = step.connector.readback(ctx)
        except Exception:
            rb = None
        if seq == 0 and not (rb and rb.get("matched")):
            raise CanaryHalt("canary_unconfirmed")

    rep = _orchestrate(c1, c2, hook=hook)
    assert rep.ok is False
    assert c2.applied == 0
    assert rep.reconciliation_required is True


def test_all_confirmed_runs_every_step():
    c1, c2 = RbConnector("a"), RbConnector("b")
    rep = _orchestrate(c1, c2, hook=lambda s, c, q: None)
    assert rep.ok is True
    assert rep.executed_steps == ["s0", "s1"]


# ---------- integration through ProposalService.commit (multi-step) ----------

PARAMS_SCHEMA = {
    "type": "object",
    "properties": {
        "contract_no": {"type": "string", "minLength": 1},
        "target_state": {"type": "string", "enum": ["submitted"]},
    },
    "required": ["contract_no", "target_state"],
}


@pytest.fixture()
def kb():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        p = f.name
    db = AIKB(p)
    db.init_db()
    db.init_ontology_tables()
    db.get_or_create_domain("Test Domain", "test-domain", "Test")
    yield db
    db.close()
    os.unlink(p)


def _make_action(kb, target="oa"):
    gate = AssemblyGate(); gate.open()
    reg = ActionRegistry(kb, gate=gate)
    reg.register_function(
        "test-domain", "validate_submit_state", "rule",
        "tests.ont_handlers:validate_submit_state", deterministic=True)
    aid = reg.register_action_type(
        "test-domain", "submit_multi", "contract", PARAMS_SCHEMA,
        precondition={"fn": "validate_submit_state"},
        required_approval="none", writeback_target=target)
    return reg, aid


def _seed_object(kb):
    import json
    ids = IdentityService(kb)
    ident = ids.register_identity("test-domain", "contract", "HT-C1",
                                  "oa", "Contract C1")
    kb.execute("UPDATE ont_identity SET metadata=? WHERE id=?",
               (json.dumps({"state": "draft"}), ident))
    kb.commit()


def _add_steps(kb, aid, keys):
    for seq, key in enumerate(keys):
        kb.execute(
            "INSERT INTO ont_writeback_step "
            "(action_type_id, seq, connector_key, created_at) "
            "VALUES (?, ?, ?, ?)", (aid, seq, key, kb.get_now()))
    kb.commit()


def _approved(kb, reg, connectors):
    svc = ProposalService(kb, reg, connectors=connectors)
    p = svc.propose_action(
        "test-domain", "submit_multi", ["HT-C1"],
        {"contract_no": "HT-C1", "target_state": "submitted"},
        caller_id="agent-1", caller_kind="agent", rationale="canary-it")
    svc.validate(p["id"])
    svc.review(p["id"], "approve", "rex", reviewer_kind="human",
               auto_commit=False)
    return svc, p["id"]


def test_commit_multistep_records_effect_per_step_with_canary(kb):
    reg, aid = _make_action(kb)
    _seed_object(kb)
    _add_steps(kb, aid, ["oa", "ledger"])
    svc, pid = _approved(kb, reg, {
        "oa": RbConnector("oa"), "ledger": RbConnector("ledger")})
    svc.commit(pid)
    rows = kb.execute(
        "SELECT step_seq, connector_key, outcome, canary "
        "FROM ont_writeback_effect WHERE proposal_id=? ORDER BY step_seq",
        (pid,)).fetchall()
    assert [r["outcome"] for r in rows] == ["confirmed", "confirmed"]
    assert [r["step_seq"] for r in rows] == [0, 1]
    assert rows[0]["canary"] == 1 and rows[1]["canary"] == 0


def test_commit_multistep_canary_fail_aborts_and_no_commit(kb):
    reg, aid = _make_action(kb)
    _seed_object(kb)
    _add_steps(kb, aid, ["oa", "ledger"])
    svc, pid = _approved(kb, reg, {
        "oa": RbConnector("oa", matched=False, not_compensable=True),
        "ledger": RbConnector("ledger")})
    with pytest.raises(Exception):
        svc.commit(pid)
    # second step must never have applied
    assert svc.connectors["ledger"].applied == 0
    eff = kb.execute(
        "SELECT outcome, canary FROM ont_writeback_effect "
        "WHERE proposal_id=? AND step_seq=0", (pid,)).fetchone()
    assert eff["canary"] == 1 and eff["outcome"] == "failed"
    # proposal not committed
    st = kb.execute("SELECT status FROM ont_proposal WHERE id=?",
                    (pid,)).fetchone()["status"]
    assert st != "committed"
