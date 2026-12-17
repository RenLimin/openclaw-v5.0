"""business-ontology O2：对象化管线测试（staging → confirm/reject）。

用临时 sqlite 库 + 真实 ontology_schema.yaml（含 O2 注册的 project 类型）。
"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ai_kb import AIKB
from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH, RegistryError
from ai_kb.ontology import objectify as objf
from ai_kb.ontology.objectify import ObjectifyError


@pytest.fixture()
def kb(tmp_path):
    db = AIKB(str(tmp_path / "o2.db"))
    db.init_db()
    db.init_object_candidate_tables()
    domain_id = db.get_or_create_domain("Project Domain", "project", "O2 test")
    db._o2_domain_id = domain_id
    return db


@pytest.fixture()
def registry():
    return ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)


EV = {"source": "pdl:ledger-2026Q4", "grade": "A", "observed_at": "2026-12-17"}


# ---------- migration / 表 ----------

def test_migration_v16_registered(kb):
    assert kb.get_current_migration_version() >= 16
    row = kb.execute(
        "SELECT name FROM kb_migration WHERE version=16"
    ).fetchone()
    assert row is not None
    kb.execute("SELECT 1 FROM obj_candidate LIMIT 1")  # 表存在


# ---------- stage：fail-closed ----------

def test_stage_unregistered_type_rejected(kb, registry):
    with pytest.raises(RegistryError):
        objf.stage_candidate(
            kb, registry, domain_id=kb._o2_domain_id,
            object_type="customer", object_key="C1", display_name="某客户",
            attrs={}, evidence=EV,
        )


def test_stage_unknown_attr_rejected(kb, registry):
    with pytest.raises(RegistryError):
        objf.stage_candidate(
            kb, registry, domain_id=kb._o2_domain_id,
            object_type="project", object_key="P-001", display_name="示范项目",
            attrs={"owner_personal_id": "x"}, evidence=EV,
        )


def test_stage_illegal_instance_status_rejected(kb, registry):
    with pytest.raises(RegistryError):
        objf.stage_candidate(
            kb, registry, domain_id=kb._o2_domain_id,
            object_type="project", object_key="P-001", display_name="示范项目",
            attrs={"status": "deleted"}, evidence=EV,
        )


def test_stage_requires_evidence(kb, registry):
    with pytest.raises(ObjectifyError):
        objf.stage_candidate(
            kb, registry, domain_id=kb._o2_domain_id,
            object_type="project", object_key="P-001", display_name="示范项目",
            attrs={}, evidence={"grade": "A"},  # 缺 source
        )


def test_stage_valid_is_pending(kb, registry):
    cid = objf.stage_candidate(
        kb, registry, domain_id=kb._o2_domain_id,
        object_type="project", object_key="P-001", display_name="示范项目",
        attrs={"name": "示范项目", "ptype": "delivery", "status": "active", "year": "2026"},
        evidence=EV, source_doc_id=7, proposer="pdl-import",
    )
    row = kb.execute("SELECT status FROM obj_candidate WHERE id=?", (cid,)).fetchone()
    assert row["status"] == "pending"
    # pending 阶段不写正式 entity
    assert objf._find_entity_by_code(kb, kb._o2_domain_id, "project", "P-001") is None


def test_stage_idempotent_upsert(kb, registry):
    kw = dict(domain_id=kb._o2_domain_id, object_type="project",
              object_key="P-002", attrs={"status": "active"}, evidence=EV)
    cid1 = objf.stage_candidate(kb, registry, display_name="旧名", **kw)
    cid2 = objf.stage_candidate(kb, registry, display_name="新名", **kw)
    assert cid1 == cid2
    row = kb.execute("SELECT display_name FROM obj_candidate WHERE id=?", (cid1,)).fetchone()
    assert row["display_name"] == "新名"


# ---------- confirm ----------

def _stage_one(kb, registry, key="P-100", name="邦梆交付项目"):
    return objf.stage_candidate(
        kb, registry, domain_id=kb._o2_domain_id,
        object_type="project", object_key=key, display_name=name,
        attrs={"name": name, "ptype": "delivery", "status": "active", "year": "2026"},
        evidence=EV, source_doc_id=7, proposer="pdl-import",
    )


def test_confirm_creates_entity_attrs_and_evidence(kb, registry):
    cid = _stage_one(kb, registry)
    out = objf.confirm_candidate(
        kb, registry, domain_id=kb._o2_domain_id,
        candidate_id=cid, confirmed_by="rex",
    )
    assert out["created"] is True
    ent = kb.execute("SELECT * FROM entity WHERE id=?", (out["entity_id"],)).fetchone()
    assert ent["entity_type"] == "project"
    assert ent["code"] == "P-100"
    assert ent["status"] == "active"
    meta = json.loads(ent["metadata"])
    assert meta["ontology"]["evidence"]["source"] == EV["source"]
    assert meta["ontology"]["source_doc_id"] == 7
    assert meta["ontology"]["confirmed_by"] == "rex"
    attrmap = {r["attr_key"]: r["attr_value"]
               for r in kb.get_entity_attrs(out["entity_id"])}
    assert attrmap["ptype"] == "delivery"
    assert attrmap["year"] == "2026"
    cand = kb.execute("SELECT status, confirmed_by FROM obj_candidate WHERE id=?",
                      (cid,)).fetchone()
    assert cand["status"] == "confirmed" and cand["confirmed_by"] == "rex"


def test_confirm_is_idempotent_on_entity(kb, registry):
    cid = _stage_one(kb, registry, key="P-101")
    out1 = objf.confirm_candidate(kb, registry, domain_id=kb._o2_domain_id,
                                  candidate_id=cid, confirmed_by="rex")
    # 回退候选到 pending 再确认同一 key：应复用同一 entity，不新建
    kb.execute("UPDATE obj_candidate SET status='pending' WHERE id=?", (cid,))
    out2 = objf.confirm_candidate(kb, registry, domain_id=kb._o2_domain_id,
                                  candidate_id=cid, confirmed_by="rex")
    assert out1["entity_id"] == out2["entity_id"]
    assert out2["created"] is False


def test_confirm_twice_rejected(kb, registry):
    cid = _stage_one(kb, registry, key="P-102")
    objf.confirm_candidate(kb, registry, domain_id=kb._o2_domain_id,
                           candidate_id=cid, confirmed_by="rex")
    with pytest.raises(ObjectifyError):
        objf.confirm_candidate(kb, registry, domain_id=kb._o2_domain_id,
                               candidate_id=cid, confirmed_by="rex")


def test_reject_does_not_create_entity(kb, registry):
    cid = _stage_one(kb, registry, key="P-103")
    objf.reject_candidate(kb, domain_id=kb._o2_domain_id, candidate_id=cid,
                          rejected_by="rex", reason="重复项目")
    assert objf._find_entity_by_code(kb, kb._o2_domain_id, "project", "P-103") is None
    with pytest.raises(ObjectifyError):
        objf.confirm_candidate(kb, registry, domain_id=kb._o2_domain_id,
                               candidate_id=cid, confirmed_by="rex")


def test_restage_confirmed_is_protected(kb, registry):
    cid = _stage_one(kb, registry, key="P-104")
    objf.confirm_candidate(kb, registry, domain_id=kb._o2_domain_id,
                           candidate_id=cid, confirmed_by="rex")
    with pytest.raises(ObjectifyError):
        objf.stage_candidate(
            kb, registry, domain_id=kb._o2_domain_id,
            object_type="project", object_key="P-104", display_name="覆盖",
            attrs={"status": "active"}, evidence=EV,
        )


def test_list_candidates_filters_by_status(kb, registry):
    c1 = _stage_one(kb, registry, key="P-200")
    c2 = _stage_one(kb, registry, key="P-201")
    objf.confirm_candidate(kb, registry, domain_id=kb._o2_domain_id,
                           candidate_id=c1, confirmed_by="rex")
    pending = objf.list_candidates(kb, domain_id=kb._o2_domain_id, status="pending")
    confirmed = objf.list_candidates(kb, domain_id=kb._o2_domain_id, status="confirmed")
    assert {r["object_key"] for r in pending} == {"P-201"}
    assert {r["object_key"] for r in confirmed} == {"P-200"}


def test_project_type_is_registered(registry):
    assert registry.is_registered_object_type("project")
    ot = registry.require_object_type("project")
    assert ot.domain == "project"
    assert "project_no" in ot.identity_keys
