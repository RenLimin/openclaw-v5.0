"""business-ontology O3：跨域类型化 Link 管线测试。

用临时 sqlite 库 + 真实 ontology_schema.yaml（O1 已注册 contract/product/references）。
覆盖：migration v17、stage fail-closed、confirm 幂等去重、reject、
跨域图检索（link 后能检出对端域档案）。
"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ai_kb import AIKB
from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH, RegistryError
from ai_kb.ontology import linkify as lkf
from ai_kb.ontology.linkify import LinkifyError


@pytest.fixture()
def kb(tmp_path):
    db = AIKB(str(tmp_path / "o3.db"))
    db.init_db()
    db.init_object_candidate_tables()
    db.init_link_candidate_tables()
    db._contract_dom = db.get_or_create_domain("Contract", "contract", "O3 test")
    db._product_dom = db.get_or_create_domain("Product", "product", "O3 test")
    return db


@pytest.fixture()
def registry():
    return ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)


def _make_object(kb, registry, *, domain_id, type_, key, name, attrs):
    """经 O2 通道确认一个正式对象（link 端点必须是 confirmed 对象）。"""
    from ai_kb.ontology.objectify import stage_candidate, confirm_candidate
    cid = stage_candidate(
        kb, registry, domain_id=domain_id, object_type=type_,
        object_key=key, display_name=name, attrs=attrs,
        evidence={"source": f"seed:{key}"}, proposer="seed",
    )
    out = confirm_candidate(kb, registry, domain_id=domain_id,
                            candidate_id=cid, confirmed_by="seed")
    return out["entity_id"]


EV = {"source": "contract:C-001-clause-3.1", "grade": "A",
      "evidence_doc_id": 42, "chunk_span": "3.1-3.2"}


@pytest.fixture()
def seeded(kb, registry):
    """两个域各一个 confirmed 对象：contract C-001 + product P-001。"""
    _make_object(kb, registry, domain_id=kb._contract_dom, type_="contract",
                 key="C-001", name="梆梆服务合同", attrs={"status": "active"})
    _make_object(kb, registry, domain_id=kb._product_dom, type_="product",
                 key="P-001", name="梆梆安全网关", attrs={"status": "active"})
    return kb


# ---------- migration ----------

def test_migration_v17_registered(kb):
    assert kb.get_current_migration_version() >= 17
    row = kb.execute("SELECT name FROM kb_migration WHERE version=17").fetchone()
    assert row is not None and row["name"] == "link_candidate_staging"
    kb.execute("SELECT 1 FROM link_candidate LIMIT 1")  # 表存在


# ---------- stage fail-closed ----------

def test_stage_unregistered_relation_rejected(kb, registry):
    with pytest.raises(RegistryError):
        lkf.stage_link(
            kb, registry,
            subject={"domain_id": kb._contract_dom, "type": "contract", "key": "C-001"},
            relation_type="owns",   # 未注册 link_type
            object={"domain_id": kb._product_dom, "type": "product", "key": "P-001"},
            evidence=EV,
        )


def test_stage_illegal_pair_rejected(kb, registry):
    # contract->contract 非法（references 只允许 contract->product）
    with pytest.raises(RegistryError):
        lkf.stage_link(
            kb, registry,
            subject={"domain_id": kb._contract_dom, "type": "contract", "key": "C-001"},
            relation_type="references",
            object={"domain_id": kb._contract_dom, "type": "contract", "key": "C-002"},
            evidence=EV,
        )


def test_stage_missing_evidence_fields_rejected(kb, registry):
    with pytest.raises(RegistryError):
        lkf.stage_link(
            kb, registry,
            subject={"domain_id": kb._contract_dom, "type": "contract", "key": "C-001"},
            relation_type="references",
            object={"domain_id": kb._product_dom, "type": "product", "key": "P-001"},
            evidence={"source": "x", "grade": "A"},  # 缺 evidence_doc_id/chunk_span
        )


def test_stage_dangling_object_rejected(kb, registry):
    # product P-999 从未确认 → 拒
    with pytest.raises(LinkifyError):
        lkf.stage_link(
            kb, registry,
            subject={"domain_id": kb._contract_dom, "type": "contract", "key": "C-001"},
            relation_type="references",
            object={"domain_id": kb._product_dom, "type": "product", "key": "P-999"},
            evidence=EV,
        )


def test_stage_valid_is_pending(seeded, registry):
    cid = lkf.stage_link(
        seeded, registry,
        subject={"domain_id": seeded._contract_dom, "type": "contract", "key": "C-001"},
        relation_type="references",
        object={"domain_id": seeded._product_dom, "type": "product", "key": "P-001"},
        evidence=EV, proposer="pdl-import",
    )
    row = seeded.execute("SELECT status FROM link_candidate WHERE id=?", (cid,)).fetchone()
    assert row["status"] == "pending"
    # pending 不落 kb_relation
    assert seeded.execute("SELECT COUNT(*) FROM kb_relation").fetchone()[0] == 0


# ---------- confirm ----------

def _stage_ref(kb, registry):
    return lkf.stage_link(
        kb, registry,
        subject={"domain_id": kb._contract_dom, "type": "contract", "key": "C-001"},
        relation_type="references",
        object={"domain_id": kb._product_dom, "type": "product", "key": "P-001"},
        evidence=EV, proposer="pdl-import",
    )


def test_confirm_creates_single_relation(seeded, registry):
    cid = _stage_ref(seeded, registry)
    out = lkf.confirm_link(seeded, registry, candidate_id=cid, confirmed_by="rex")
    assert out["created"] is True
    rows = seeded.execute(
        "SELECT * FROM kb_relation WHERE subject_type='contract' AND object_type='product'"
    ).fetchall()
    assert len(rows) == 1
    assert rows[0]["relation_type"] == "references"
    meta = json.loads(rows[0]["metadata"])
    assert meta["evidence"]["evidence_doc_id"] == 42
    assert meta["confirmed_by"] == "rex"
    cand = seeded.execute(
        "SELECT status, confirmed_by FROM link_candidate WHERE id=?", (cid,)
    ).fetchone()
    assert cand["status"] == "confirmed" and cand["confirmed_by"] == "rex"


def test_confirm_dedupe_no_duplicate_edge(seeded, registry):
    cid = _stage_ref(seeded, registry)
    lkf.confirm_link(seeded, registry, candidate_id=cid, confirmed_by="rex")
    # 回退候选 pending 再确认同一 link → 复用已有边，不新增
    seeded.execute("UPDATE link_candidate SET status='pending' WHERE id=?", (cid,))
    out2 = lkf.confirm_link(seeded, registry, candidate_id=cid, confirmed_by="rex")
    assert out2["created"] is False
    assert seeded.execute("SELECT COUNT(*) FROM kb_relation").fetchone()[0] == 1


def test_confirm_twice_rejected(seeded, registry):
    cid = _stage_ref(seeded, registry)
    lkf.confirm_link(seeded, registry, candidate_id=cid, confirmed_by="rex")
    with pytest.raises(LinkifyError):
        lkf.confirm_link(seeded, registry, candidate_id=cid, confirmed_by="rex")


def test_reject_does_not_create_edge(seeded, registry):
    cid = _stage_ref(seeded, registry)
    lkf.reject_link(seeded, candidate_id=cid, rejected_by="rex", reason="无实际关联")
    assert seeded.execute("SELECT COUNT(*) FROM kb_relation").fetchone()[0] == 0
    with pytest.raises(LinkifyError):
        lkf.confirm_link(seeded, registry, candidate_id=cid, confirmed_by="rex")


def test_restage_confirmed_is_protected(seeded, registry):
    cid = _stage_ref(seeded, registry)
    lkf.confirm_link(seeded, registry, candidate_id=cid, confirmed_by="rex")
    with pytest.raises(LinkifyError):
        _stage_ref(seeded, registry)


def test_list_links_filters(seeded, registry):
    _make_object(seeded, registry, domain_id=seeded._product_dom, type_="product",
                 key="P-002", name="梆梆安全审计", attrs={"status": "active"})
    c1 = _stage_ref(seeded, registry)
    c2 = lkf.stage_link(
        seeded, registry,
        subject={"domain_id": seeded._contract_dom, "type": "contract", "key": "C-001"},
        relation_type="references",
        object={"domain_id": seeded._product_dom, "type": "product", "key": "P-002"},
        evidence=EV, proposer="manual",
    )
    lkf.confirm_link(seeded, registry, candidate_id=c1, confirmed_by="rex")
    pending = lkf.list_links(seeded, status="pending")
    confirmed = lkf.list_links(seeded, status="confirmed")
    assert {r["object_key"] for r in pending} == {"P-002"}
    assert {r["object_key"] for r in confirmed} == {"P-001"}


# ---------- 跨域图检索 ----------

def _attach_doc(kb, entity_id, text):
    """给实体挂一份档案（直挂 doc_asset + chunk），模拟 product 域档案。"""
    doc_id = kb.create_doc_asset(
        entity_id=entity_id, doc_type="pdf", original_path="/tmp/o3-white-paper.pdf",
        relative_path=None, file_name="o3-white-paper.pdf", version="1.0",
        format_="pdf", md5="abc123",
    )
    kb.create_doc_chunk(doc_id=doc_id, chunk_index=0, title=None, text=text,
                        embedding=None, permissions=None)
    return doc_id


def test_cross_domain_search_finds_target_domain_doc(seeded, registry):
    """contract C-001 --references--> product P-001；给 P-001 挂档案。

    cross_domain=True 应从 C-001 出发检到 product 域的档案 chunk；
    cross_domain=False（单域）检不到——证明跨域修复有效且默认行为不变。
    """
    from ai_kb.graphrag import GraphRAG
    cid = _stage_ref(seeded, registry)
    lkf.confirm_link(seeded, registry, candidate_id=cid, confirmed_by="rex")

    prod_ent = seeded.execute(
        "SELECT id FROM entity WHERE domain_id=? AND code=?",
        (seeded._product_dom, "P-001"),
    ).fetchone()
    _attach_doc(seeded, prod_ent["id"], "梆梆安全网关是新一代边界防护产品，支持零信任架构。")

    graph = GraphRAG(seeded)
    # 跨域：从 C-001 出发，应能扩展到 P-001 并检到其档案
    results = graph.graph_enhanced_search_cross_domain(
        "安全网关", start_entity_name="梆梆服务合同", top_k=5,
    )
    chunks = [r["chunk"]["text"] for r in results]
    assert any("安全网关" in t for t in chunks), f"跨域应检到 product 档案，实际 {chunks}"

    # 单域（旧行为）：从 C-001 出发，contract 域内无 product 档案 → 检不到
    results_single = graph.graph_enhanced_search(
        seeded._contract_dom, "安全网关", start_entity_name="梆梆服务合同", top_k=5,
    )
    chunks_single = [r["chunk"]["text"] for r in results_single]
    assert not any("安全网关" in t for t in chunks_single), \
        f"单域不应检到 product 档案（默认行为不变），实际 {chunks_single}"


def test_cross_domain_permission_filtered(seeded, registry):
    """权限过滤：跨域检索仍逐条过权限（user 无权限的文档被剔除）。"""
    from ai_kb.graphrag import GraphRAG
    cid = _stage_ref(seeded, registry)
    lkf.confirm_link(seeded, registry, candidate_id=cid, confirmed_by="rex")
    prod_ent = seeded.execute(
        "SELECT id FROM entity WHERE domain_id=? AND code=?",
        (seeded._product_dom, "P-001"),
    ).fetchone()
    doc_id = _attach_doc(seeded, prod_ent["id"], "梆梆安全网关机密特性说明")
    # 设文档权限：仅 admin 可读
    seeded.execute(
        "UPDATE doc_asset SET permissions=? WHERE id=?",
        (json.dumps({"allowed_roles": ["admin"]}), doc_id),
    )
    seeded.commit()

    class FakePerms:
        def can_access_doc(self, user_attrs, doc_permissions):
            return user_attrs.get("role") == "admin"

    graph = GraphRAG(seeded)
    # viewer 无权限 → 该档案 chunk 被过滤
    results = graph.graph_enhanced_search_cross_domain(
        "机密特性", start_entity_name="梆梆服务合同", top_k=5,
        permission_checker=FakePerms(), user_attrs={"role": "viewer"},
    )
    assert all("机密特性" not in r["chunk"]["text"] for r in results)
    # admin 有权限 → 检出
    results_admin = graph.graph_enhanced_search_cross_domain(
        "机密特性", start_entity_name="梆梆服务合同", top_k=5,
        permission_checker=FakePerms(), user_attrs={"role": "admin"},
    )
    assert any("机密特性" in r["chunk"]["text"] for r in results_admin)


def test_bootstrap_chain_includes_v17(tmp_path):
    """bootstrap 一键建 v8→v18 完整链，二次幂等无重复登记。"""
    db = AIKB(str(tmp_path / "chain.db"))
    db.init_db()
    db.init_ontology_tables()
    vers = [r[0] for r in db.execute(
        "SELECT version FROM kb_migration ORDER BY version"
    ).fetchall()]
    assert vers == [8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18], vers
    db.init_ontology_tables()
    vers2 = [r[0] for r in db.execute(
        "SELECT version FROM kb_migration ORDER BY version"
    ).fetchall()]
    assert vers == vers2
