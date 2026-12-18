"""business-ontology O5：entity→ont_identity 投影 + set_product_status 动作。"""
import json
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ai_kb import AIKB
from ai_kb.ontology import (
    ActionRegistry, AssemblyGate, ObjectRegistry,
    ProposalService, DEFAULT_SCHEMA_PATH,
)
from ai_kb.ontology.connectors import NullConnector
from ai_kb.ontology.projection import reconcile_identities
from ai_kb.ontology import objectify as obf
from ai_kb.ontology import linkify as lkf


@pytest.fixture()
def kb(tmp_path):
    db = AIKB(str(tmp_path / "o5.db"))
    db.init_db()
    db.init_object_candidate_tables()
    db.init_link_candidate_tables()
    db.init_entity_scoped_identity()
    db.init_ontology_identity_tables()
    db.init_ontology_kinetic_tables()
    db.init_ontology_proposal_tables()
    db.init_ontology_saga_tables()
    return db


@pytest.fixture()
def registry():
    return ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)


def _seed_product(kb, registry, code="P-001", status="active", confirmed_by="rex"):
    """建一条 product 候选并确认（走真实 O2 管线）。"""
    did = kb.get_or_create_domain("Product", "product", "t")
    cid = obf.stage_candidate(
        kb, registry, domain_id=did, object_type="product", object_key=code,
        display_name=f"产品{code}", attrs={"status": status},
        evidence={"source": "test", "grade": "A"}, proposer="test",
        instance_status=status,
    )
    obf.confirm_candidate(kb, registry, domain_id=did, candidate_id=cid,
                          confirmed_by=confirmed_by)
    return did


# ---------- 投影 ----------

def test_reconcile_projects_only_confirmed(kb, registry):
    did = _seed_product(kb, registry, "P-001")
    # 加一条 pending 候选（不确认）
    cid = obf.stage_candidate(
        kb, registry, domain_id=did, object_type="product", object_key="P-PENDING",
        display_name="未确认", attrs={"status": "active"},
        evidence={"source": "test", "grade": "A"}, proposer="test",
        instance_status="active",
    )
    out = reconcile_identities(kb, registry, did)
    assert out["projected"], "至少投影 1 个"
    # P-001 投影；P-PENDING 不投影
    codes = [x["code"] for x in out["projected"]]
    assert "P-001" in codes and "P-PENDING" not in codes
    # 全部 identity 的 canonical_key 都来自已确认 entity
    assert out["skipped"] == []
    # 46-pending 语义：obj_candidate pending 的不产生 identity
    n_pending = kb.execute(
        "SELECT COUNT(*) FROM obj_candidate WHERE status='pending'"
    ).fetchone()[0]
    assert n_pending == 1


def test_reconcile_idempotent(kb, registry):
    did = _seed_product(kb, registry, "P-001")
    r1 = reconcile_identities(kb, registry, did)
    r2 = reconcile_identities(kb, registry, did)
    assert r2["projected"] == [] and r2["updated"] == []
    assert r2["in_sync"] == r1["projected"]
    n = kb.execute("SELECT COUNT(*) FROM ont_identity").fetchone()[0]
    assert n == 1


def test_reconcile_cross_type_same_code(kb, registry):
    """product 与 sku 共码：投影到 ont_identity 按 (domain,type,key) 不撞。"""
    did = kb.get_or_create_domain("Product", "product", "t")
    for t, key in (("product", "SHARED"), ("sku", "SHARED")):
        cid = obf.stage_candidate(
            kb, registry, domain_id=did, object_type=t, object_key=key,
            display_name=t, attrs={"status": "active"},
            evidence={"source": "t", "grade": "A"}, proposer="t",
            instance_status="active",
        )
        obf.confirm_candidate(kb, registry, domain_id=did, candidate_id=cid,
                              confirmed_by="rex")
    out = reconcile_identities(kb, registry, did)
    assert len(out["projected"]) == 2
    rows = kb.execute(
        "SELECT object_type, canonical_key FROM ont_identity ORDER BY object_type"
    ).fetchall()
    assert [(r["object_type"], r["canonical_key"]) for r in rows] == [
        ("product", "SHARED"), ("sku", "SHARED"),
    ]


def test_reconcile_alias_and_metadata(kb, registry):
    did = _seed_product(kb, registry, "P-001")
    reconcile_identities(kb, registry, did)
    ident = kb.execute(
        "SELECT * FROM ont_identity WHERE canonical_key='P-001'"
    ).fetchone()
    md = json.loads(ident["metadata"])
    assert md["entity_id"] and md["status"] == "active"
    assert md["authoritative_source"] == "product-kb:product"
    alias = kb.execute(
        "SELECT * FROM ont_identity_alias WHERE identity_id=?",
        (ident["id"],),
    ).fetchall()
    assert alias, "alias 已建"


def test_reconcile_orphan_report(kb, registry):
    did = _seed_product(kb, registry, "P-001")
    reconcile_identities(kb, registry, did)
    # 人为撤回：obj_candidate 从 confirmed 改回 rejected（模拟确认后又撤回）
    # → 投影 identity 失去 confirmed 依据 → orphan 检出
    kb.execute("UPDATE obj_candidate SET status='rejected' WHERE object_key='P-001'")
    kb.commit()
    out = reconcile_identities(kb, registry, did)
    assert out["orphan"], "应检出孤儿 identity"
    assert out["orphan"][0]["canonical_key"] == "P-001"


# ---------- 动作 ----------

def _proposal_svc(kb, registry):
    """打开 ProposalService（NullConnector：仅库内变更，L4 零写）。"""
    gate = AssemblyGate(open_by_default=False)
    reg = ActionRegistry(kb, gate=gate)
    return ProposalService(kb, reg, default_connector=NullConnector())


def _register_actions(kb):
    """装配 set_product_status（幂等；open gate → close）。"""
    from ontology_actions.register_product_actions import register_all
    # 装配脚本自己开/关 gate；这里直接调用
    summary = register_all(kb.db_path)
    return summary


def test_action_set_status_valid_transition(kb, registry):
    did = _seed_product(kb, registry, "P-001", status="active")
    _register_actions(kb)
    reconcile_identities(kb, registry, did)
    svc = _proposal_svc(kb, registry)

    # agent propose（human 级动作：propose 允许）
    prop = svc.propose_action(
        did, "set_product_status", ["P-001"],
        {"target_status": "controlled"},
        caller_id="agent-o5", caller_kind="agent",
        rationale="O5 test",
    )
    assert prop["status"] == "pending"
    pid = prop["id"]

    # validate：合法转移通过
    vr = svc.validate(pid, {
        "user_id": "agent-o5", "role": "agent-o5", "clearance": "internal",
    })
    assert vr["ok"], vr["violations"]

    # preflight dry-run 零副作用
    pf = svc.preflight(pid)
    assert pf["ok"] and pf["dry_run"]

    # agent 审 human 级 → PermissionError（agent 不可 commit）
    with pytest.raises(Exception):
        svc.review(pid, "approve", "agent-o5",
                   reviewer_kind="agent", auto_commit=True)

    # human review + commit（NullConnector：仅本体 metadata 变更）
    rr = svc.review(pid, "approve", "rex",
                    reviewer_kind="human", auto_commit=True)
    assert rr["status"] == "committed"
    # 编排层同步：动作生效（镜像 + 图谱 SSOT）
    from ai_kb.ontology.projection import apply_status_change
    sync = apply_status_change(
        kb, registry, domain_id=did, object_type="product",
        canonical_key="P-001", new_status="controlled", operator="rex",
    )
    assert sync["prev_status"] == "active" and sync["new_status"] == "controlled"
    # 状态已写回 identity metadata（可审计）
    ident = kb.execute(
        "SELECT metadata FROM ont_identity WHERE canonical_key='P-001'"
    ).fetchone()
    md = json.loads(ident["metadata"])
    assert md["status"] == "controlled"
    # decision 链可回放
    rec = svc.decisions.replay(kb.get_or_create_domain("Product", "product", "t"),
                               "product", "P-001")
    assert rec, "决策链留痕"


def test_action_illegal_transition_rejected(kb, registry):
    did = _seed_product(kb, registry, "P-001", status="retired")
    _register_actions(kb)
    reconcile_identities(kb, registry, did)
    svc = _proposal_svc(kb, registry)
    # retired 是终态，任何转移非法
    prop = svc.propose_action(
        did, "set_product_status", ["P-001"], {"target_status": "active"},
        caller_id="agent-o5", caller_kind="agent", rationale="t",
    )
    vr = svc.validate(prop["id"], {
        "user_id": "a", "role": "a", "clearance": "internal",
    })
    assert not vr["ok"]
    assert any(v["rule"] == "illegal_transition" for v in vr["violations"])


def test_action_closed_world_unknown_object(kb, registry):
    did = kb.get_or_create_domain("Product", "product", "t")
    _register_actions(kb)
    svc = _proposal_svc(kb, registry)
    # 未投影对象：propose 即封闭世界拒绝
    with pytest.raises(Exception) as ei:
        svc.propose_action(
            did, "set_product_status", ["NO-SUCH"], {"target_status": "active"},
            caller_id="a", caller_kind="agent", rationale="t",
        )
    assert "closed world" in str(ei.value) or "not found" in str(ei.value)


def test_action_unknown_action_rejected(kb, registry):
    did = kb.get_or_create_domain("Product", "product", "t")
    _register_actions(kb)
    svc = _proposal_svc(kb, registry)
    with pytest.raises(Exception):
        svc.propose_action(
            did, "no_such_action", ["X"], {},
            caller_id="a", caller_kind="agent", rationale="t",
        )
