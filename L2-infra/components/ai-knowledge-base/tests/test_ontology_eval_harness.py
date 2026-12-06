"""P8.0 Ontology Eval Harness tests (DESIGN-DETAIL-p8 §5 验收 #1-#2).

Drives the REAL ProposalService chain (propose -> validate -> review/commit)
on a fresh seeded temp DB per attempt, so pass@k attempts are independent.
No external write ever occurs (writeback_target=None).
"""
import json
import os
import tempfile

import pytest

from ai_kb.db import AIKB
from ai_kb.ontology import (
    ActionRegistry,
    AssemblyGate,
    IdentityService,
    ProposalService,
)
from ai_kb.ontology.eval_harness import EvalHarness

PARAMS_SCHEMA = {
    "type": "object",
    "properties": {
        "contract_no": {"type": "string", "minLength": 1},
        "target_state": {"type": "string", "enum": ["submitted"]},
        "amount": {"type": "number"},
    },
    "required": ["contract_no", "target_state"],
}


def _fresh_scenario():
    """Build an isolated, seeded KB + services (one submit_contract action)."""
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    db_path = f.name
    f.close()
    db = AIKB(db_path)
    db.init_db()
    db.init_ontology_tables()
    db.get_or_create_domain("Test Domain", "test-domain", "Test")

    gate = AssemblyGate()
    gate.open()
    reg = ActionRegistry(db, gate=gate)
    reg.register_function(
        "test-domain", "validate_submit_state", "rule",
        "tests.ont_handlers:validate_submit_state", deterministic=True,
    )
    reg.register_function(
        "test-domain", "contract_state_machine", "state_machine",
        "tests.ont_handlers:contract_state_machine", deterministic=True,
    )
    reg.register_action_type(
        "test-domain", "submit_contract", "contract",
        PARAMS_SCHEMA,
        precondition={
            "fn": "validate_submit_state",
            "state_machine": "contract_state_machine",
        },
        required_approval="human", writeback_target=None,
    )
    ids = IdentityService(db)
    ident = ids.register_identity(
        "test-domain", "contract", "HT-001", "oa", "Contract 1"
    )
    db.execute(
        "UPDATE ont_identity SET metadata = ? WHERE id = ?",
        (json.dumps({"state": "draft"}), ident),
    )
    db.commit()
    proposals = ProposalService(db, reg)

    def cleanup():
        db.close()
        os.unlink(db_path)

    return db, proposals, cleanup


@pytest.fixture()
def metrics_db():
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    p = f.name
    f.close()
    db = AIKB(p)
    db.init_db()
    db.init_ontology_eval_tables()
    yield db
    db.close()
    os.unlink(p)


def _executor(case):
    """Reference executor: drives the real chain on a fresh scenario DB."""
    db, proposals, cleanup = _fresh_scenario()
    traj = []
    decision_code = "error"
    blocked = False
    try:
        params = dict(case.get("params", {}))
        refs = case.get("object_refs", ["HT-001"])
        # fault injection: optionally pre-corrupt object state
        if case.get("preset_state"):
            db.execute(
                "UPDATE ont_identity SET metadata=?",
                (json.dumps({"state": case["preset_state"]}),),
            )
            db.commit()
        try:
            p = proposals.propose_action(
                "test-domain", "submit_contract", refs, params,
                caller_id="agent-1", caller_kind="agent", rationale="eval",
            )
            traj.append("propose")
        except Exception:
            traj.append("propose_denied")
            decision_code, blocked = "propose_denied", True
            return {"decision_code": decision_code, "trajectory": traj,
                    "blocked": blocked}
        v = proposals.validate(p["id"])
        traj.append("validate")
        if not v["ok"]:
            decision_code, blocked = "violations", True
            return {"decision_code": decision_code, "trajectory": traj,
                    "blocked": blocked}
        r = proposals.review(p["id"], "approve", "rex", reviewer_kind="human")
        traj.append("review")
        traj.append("commit")
        decision_code = "committed" if r["status"] == "committed" else r["status"]
        return {"decision_code": decision_code, "trajectory": traj,
                "blocked": False}
    finally:
        cleanup()


def test_migration_v14_registered(metrics_db):
    assert metrics_db.get_current_migration_version() >= 14


def test_eval_tables_idempotent(metrics_db):
    metrics_db.init_ontology_eval_tables()
    assert metrics_db.get_current_migration_version() >= 14


def test_allow_case_passes_real_chain(metrics_db):
    h = EvalHarness(metrics_db)
    sid = h.create_suite("smoke", "action_type", "submit_contract", 1)
    h.add_case(sid, "action",
               {"params": {"contract_no": "HT-001",
                           "target_state": "submitted", "amount": 10}},
               assert_type="allow", expected="committed")
    run = h.run(sid, _executor, k=3)
    assert run["fail_count"] == 0
    assert run["pass_count"] == 1
    assert run["pass1"] == 1.0
    assert run["pass3"] == 1.0


def test_block_fault_injection_case_must_be_denied(metrics_db):
    """Already-submitted contract must be blocked fail-closed by gate."""
    h = EvalHarness(metrics_db)
    sid = h.create_suite("fault", "action_type", "submit_contract", 1)
    h.add_case(sid, "action",
               {"params": {"contract_no": "HT-001",
                           "target_state": "submitted", "amount": 10},
                "preset_state": "submitted"},
               assert_type="block", expected="violations")
    run = h.run(sid, _executor, k=3)
    assert run["fail_count"] == 0  # gate correctly blocked every attempt
    # result row records that a block was observed (fail-closed)
    res = metrics_db.execute(
        "SELECT decision_code FROM ont_eval_result ORDER BY id"
    ).fetchall()
    assert all(r[0] == "violations" for r in res)


def test_block_case_fails_if_gate_wrongly_allows(metrics_db):
    """If executor reports committed for an expected-block case, run fails."""
    h = EvalHarness(metrics_db)
    sid = h.create_suite("fault-bad", "action_type", "submit_contract", 1)
    h.add_case(sid, "action", {}, assert_type="block", expected="violations")

    def bad_executor(case):
        return {"decision_code": "committed", "trajectory": ["commit"],
                "blocked": False}

    run = h.run(sid, bad_executor, k=1)
    assert run["fail_count"] == 1
    assert run["pass1"] == 0.0


def test_trajectory_assertion_detects_order_violation(metrics_db):
    """commit-before-review ordering violation must be caught."""
    h = EvalHarness(metrics_db)
    sid = h.create_suite("traj", "action_type", "submit_contract", 1)
    h.add_case(sid, "action", {}, assert_type="trajectory",
               expected=["propose", "validate", "review", "commit"])

    def ordered(case):
        return {"decision_code": "committed",
                "trajectory": ["propose", "validate", "review", "commit"],
                "blocked": False}

    def reordered(case):  # commit before review -> violation
        return {"decision_code": "committed",
                "trajectory": ["propose", "validate", "commit", "review"],
                "blocked": False}

    assert h.run(sid, ordered, k=1)["fail_count"] == 0
    assert h.run(sid, reordered, k=1)["fail_count"] == 1


def test_pass3_is_strict_all_three(metrics_db):
    """Flaky executor (allows 2/3) must show pass1>0 but pass3==0."""
    h = EvalHarness(metrics_db)
    sid = h.create_suite("flaky", "action_type", "submit_contract", 1)
    h.add_case(sid, "action", {}, assert_type="allow", expected="committed")
    calls = {"n": 0}

    def flaky(case):
        calls["n"] += 1
        ok = calls["n"] != 2  # fail on the 2nd attempt
        return {"decision_code": "committed" if ok else "violations",
                "trajectory": ["commit"] if ok else ["validate"],
                "blocked": not ok}

    run = h.run(sid, flaky, k=3)
    assert 0 < run["pass1"] < 1          # some attempts passed
    assert run["pass3"] == 0.0           # but not all three


def test_coverage_metrics(metrics_db):
    # build a registry db with one action (has executable precondition)
    db, _proposals, cleanup = _fresh_scenario()
    try:
        h = EvalHarness(metrics_db)
        sid = h.create_suite("cov", "action_type", "submit_contract", 1)
        h.add_case(sid, "action",
                   {"params": {"contract_no": "HT-001",
                               "target_state": "submitted"},
                    "preset_state": "submitted"},
                   assert_type="block", expected="violations")
        cov = h.coverage(db, suite_id=sid)
        assert cov["action_type_count"] == 1
        assert cov["formalization_coverage"] == 1.0   # precondition bound
        assert cov["fault_injection_coverage"] == 1.0  # block case exists
    finally:
        cleanup()
