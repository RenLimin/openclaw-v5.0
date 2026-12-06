"""P8.1 Write Evidence Boundary tests (DESIGN-DETAIL-p8 §5 #3-#6).

B1 content_hash exact binding; B2 writeback effect/readback/indeterminate/
canary; B3 tamper-evident audit hash chain.
"""
import json
import os
import tempfile

import pytest

from ai_kb.db import AIKB
from ai_kb.ontology import (
    ActionRegistry, AssemblyGate, IdentityService, ProposalService,
)
from ai_kb.ontology.connectors.base import CompensationUnavailable
from ai_kb.ontology.evidence import (
    EvidenceMismatch, AuditChain, WriteEffectRecorder,
    compute_content_hash, verify_content_hash, classify_outcome,
)

PARAMS_SCHEMA = {
    "type": "object",
    "properties": {
        "contract_no": {"type": "string", "minLength": 1},
        "target_state": {"type": "string", "enum": ["submitted"]},
        "amount": {"type": "number"},
    },
    "required": ["contract_no", "target_state"],
}


@pytest.fixture()
def kb():
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    p = f.name; f.close()
    db = AIKB(p)
    db.init_db()
    db.init_ontology_tables()
    db.get_or_create_domain("Test Domain", "test-domain", "Test")
    yield db
    db.close(); os.unlink(p)


@pytest.fixture()
def wired(kb):
    gate = AssemblyGate(); gate.open()
    reg = ActionRegistry(kb, gate=gate)
    reg.register_function(
        "test-domain", "validate_submit_state", "rule",
        "tests.ont_handlers:validate_submit_state", deterministic=True)
    reg.register_function(
        "test-domain", "contract_state_machine", "state_machine",
        "tests.ont_handlers:contract_state_machine", deterministic=True)
    reg.register_action_type(
        "test-domain", "submit_contract", "contract", PARAMS_SCHEMA,
        precondition={"fn": "validate_submit_state",
                      "state_machine": "contract_state_machine"},
        required_approval="human", writeback_target=None)
    ids = IdentityService(kb)
    ident = ids.register_identity("test-domain", "contract", "HT-001",
                                  "oa", "Contract 1")
    kb.execute("UPDATE ont_identity SET metadata=? WHERE id=?",
               (json.dumps({"state": "draft"}), ident))
    kb.commit()
    return ProposalService(kb, reg)


def _approved(proposals):
    p = proposals.propose_action(
        "test-domain", "submit_contract", ["HT-001"],
        {"contract_no": "HT-001", "target_state": "submitted", "amount": 10},
        caller_id="agent-1", caller_kind="agent", rationale="ev")
    proposals.validate(p["id"])
    proposals.review(p["id"], "approve", "rex", reviewer_kind="human",
                     auto_commit=False)
    return p["id"]


# ---------- B1: content hash primitives ----------

def test_hash_stable_and_value_sensitive():
    h1 = compute_content_hash(7, ["HT-001"], {"a": 1, "b": 2})
    h2 = compute_content_hash(7, ["HT-001"], {"b": 2, "a": 1})  # key order
    assert h1 == h2
    h3 = compute_content_hash(7, ["HT-001"], {"a": 1, "b": 3})   # value change
    assert h1 != h3
    h4 = compute_content_hash(7, ["HT-001", "X"], {"a": 1, "b": 2})
    h5 = compute_content_hash(7, ["X", "HT-001"], {"a": 1, "b": 2})
    assert h4 == h5  # ref order normalized
    assert h1 != h4


def test_verify_null_hash_is_legacy_compatible():
    assert verify_content_hash(None, 7, ["HT-001"], {"a": 1}) is True
    h = compute_content_hash(7, ["HT-001"], {"a": 1})
    assert verify_content_hash(h, 7, ["HT-001"], {"a": 1}) is True
    assert verify_content_hash(h, 7, ["HT-001"], {"a": 2}) is False


# ---------- B1: propose binds hash, commit verifies ----------

def test_propose_binds_content_hash(kb, wired):
    p = wired.propose_action(
        "test-domain", "submit_contract", ["HT-001"],
        {"contract_no": "HT-001", "target_state": "submitted", "amount": 10},
        caller_id="agent-1", caller_kind="agent", rationale="ev")
    row = kb.execute("SELECT content_hash FROM ont_proposal WHERE id=?",
                     (p["id"],)).fetchone()
    assert row["content_hash"].startswith("sha256:")


def test_happy_path_commit_hash_matches(kb, wired):
    pid = _approved(wired)
    rec = wired.commit(pid)
    assert rec["result"] == "allowed"


def test_tampered_params_after_approval_rejected(kb, wired):
    pid = _approved(wired)
    # attacker mutates approved params after human approval
    row = kb.execute("SELECT params FROM ont_proposal WHERE id=?",
                     (pid,)).fetchone()
    tampered = json.loads(row["params"]); tampered["amount"] = 999999
    kb.execute("UPDATE ont_proposal SET params=? WHERE id=?",
               (json.dumps(tampered), pid))
    kb.commit()
    with pytest.raises(EvidenceMismatch):
        wired.commit(pid)
    # not committed
    assert kb.execute("SELECT status FROM ont_proposal WHERE id=?",
                      (pid,)).fetchone()["status"] == "validated"


def test_tampered_refs_after_approval_rejected(kb, wired):
    pid = _approved(wired)
    # register a second object and retarget the approved proposal
    ids = IdentityService(kb)
    ids.register_identity("test-domain", "contract", "HT-002", "oa", "C2")
    kb.commit()
    snap = json.loads(kb.execute(
        "SELECT target_snapshot FROM ont_proposal WHERE id=?", (pid,)
    ).fetchone()["target_snapshot"])
    snap["identities"].append({
        "canonical_key": "HT-002", "object_type": "contract",
        "metadata": {"state": "draft"}})
    kb.execute("UPDATE ont_proposal SET target_snapshot=? WHERE id=?",
               (json.dumps(snap), pid))
    kb.commit()
    with pytest.raises(EvidenceMismatch):
        wired.commit(pid)


def test_legacy_null_hash_still_commits(kb, wired):
    pid = _approved(wired)
    kb.execute("UPDATE ont_proposal SET content_hash=NULL WHERE id=?", (pid,))
    kb.commit()
    rec = wired.commit(pid)  # old path
    assert rec["result"] == "allowed"


# ---------- B2: outcome classification ----------

def test_classify_outcome_states():
    assert classify_outcome(receiver_receipt="signed", readback_matched=True) == "confirmed"
    # readback says mismatch even with a receipt -> failed
    assert classify_outcome(receiver_receipt="signed", readback_matched=False) == "failed"
    # no receipt and cannot read back -> indeterminate (NOT success/failure)
    assert classify_outcome(receiver_receipt=None, readback_matched=None) == "indeterminate"
    # readback matched alone (no external receipt) -> confirmed
    assert classify_outcome(receiver_receipt=None, readback_matched=True) == "confirmed"


def test_effect_recorder_persists_and_canary_gate(kb):
    pid = _approved(wired) if False else 1  # recorder test uses dummy id
    rec = WriteEffectRecorder(kb)
    rid = rec.record(proposal_id=pid, step_seq=0, connector_key="oa",
                     outcome="indeterminate", receiver_receipt=None,
                     readback_payload=None, readback_matched=None,
                     canary=1)
    row = kb.execute("SELECT * FROM ont_writeback_effect WHERE id=?",
                     (rid,)).fetchone()
    assert row["outcome"] == "indeterminate"
    assert row["readback_matched"] is None
    # canary gate: first step not confirmed -> must stop
    assert rec.canary_may_continue(pid) is False
    # after a confirmed canary -> may continue
    rec.record(proposal_id=pid, step_seq=0, connector_key="oa",
               outcome="confirmed", receiver_receipt=None,
               readback_payload="{}", readback_matched=True, canary=1)
    assert rec.canary_may_continue(pid) is True


# ---------- B3: tamper-evident audit chain ----------

def test_audit_chain_append_and_verify(kb):
    chain = AuditChain(kb)
    chain.append("commit", "allowed", "human approved", actor_kind="human")
    chain.append("commit", "allowed", "ok", actor_kind="human")
    chain.append("evaluate", "denied", "marking", actor_kind="agent")
    assert chain.verify()["ok"] is True
    assert chain.tail()["seq"] == 3


def test_audit_chain_detects_tampering(kb):
    chain = AuditChain(kb)
    chain.append("commit", "allowed", "one", actor_kind="human")
    chain.append("commit", "allowed", "two", actor_kind="human")
    assert chain.verify()["ok"] is True
    # tamper the middle decision
    kb.execute("UPDATE ont_audit_chain SET decision='allowed' WHERE seq=1")
    kb.commit()
    res = chain.verify()
    assert res["ok"] is False
    assert res["broken_at_seq"] == 1


def test_migration_v15_and_idempotent(kb):
    assert kb.get_current_migration_version() >= 15
    cols = [r[1] for r in kb.execute("PRAGMA table_info(ont_proposal)")]
    assert "content_hash" in cols
    kb.init_ontology_evidence_tables()
    assert kb.get_current_migration_version() >= 15


# ---------- B2: effect evidence through the real commit path ----------

def test_commit_records_confirmed_effect_for_null_connector(kb, wired):
    pid = _approved(wired)
    wired.commit(pid)
    row = kb.execute(
        "SELECT outcome, readback_matched, connector_key "
        "FROM ont_writeback_effect WHERE proposal_id=?", (pid,)
    ).fetchone()
    assert row["outcome"] == "confirmed"
    assert row["readback_matched"] == 1


def test_commit_records_indeterminate_when_no_readback(kb):
    """A connector that cannot independently verify its own write
    (readback returns None) must produce indeterminate, not confirmed."""
    from ai_kb.ontology.connectors.base import WritebackConnector

    class BlindConnector(WritebackConnector):
        name = "blind"
        def apply(self, ctx):
            ctx.mark_success(self.name, {"written_back": True})
        def compensate(self, ctx):
            raise CompensationUnavailable("external, non-compensable")
        def readback(self, ctx):
            return None  # external system offers no read path yet (P4)

    gate = AssemblyGate(); gate.open()
    reg = ActionRegistry(kb, gate=gate)
    reg.register_function(
        "test-domain", "validate_submit_state", "rule",
        "tests.ont_handlers:validate_submit_state", deterministic=True)
    reg.register_function(
        "test-domain", "contract_state_machine", "state_machine",
        "tests.ont_handlers:contract_state_machine", deterministic=True)
    reg.register_action_type(
        "test-domain", "submit_ext", "contract", PARAMS_SCHEMA,
        precondition={"fn": "validate_submit_state",
                      "state_machine": "contract_state_machine"},
        required_approval="human", writeback_target="blind")
    ids = IdentityService(kb)
    ident = ids.register_identity("test-domain", "contract", "HT-009",
                                  "oa", "Contract 9")
    kb.execute("UPDATE ont_identity SET metadata=? WHERE id=?",
               (json.dumps({"state": "draft"}), ident))
    kb.commit()

    svc = ProposalService(kb, reg, connectors={"blind": BlindConnector()})
    p = svc.propose_action(
        "test-domain", "submit_ext", ["HT-009"],
        {"contract_no": "HT-009", "target_state": "submitted", "amount": 1},
        caller_id="agent-1", caller_kind="agent", rationale="ev")
    svc.validate(p["id"])
    svc.review(p["id"], "approve", "rex", reviewer_kind="human",
               auto_commit=False)
    svc.commit(p["id"])
    row = kb.execute(
        "SELECT outcome FROM ont_writeback_effect WHERE proposal_id=?",
        (p["id"],)).fetchone()
    assert row["outcome"] == "indeterminate"
