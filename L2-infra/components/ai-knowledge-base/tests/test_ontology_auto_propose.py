"""business-ontology O4：自动提议测试（机器提议 → pending → 人确认）。

确定性优先：已确认对象词典 + O1 注册 pair 反查。零 LLM 依赖。
"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ai_kb import AIKB
from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH
from ai_kb.ontology import auto_propose as ap
from ai_kb.ontology import linkify as lkf
from ai_kb.ontology import objectify as obf


@pytest.fixture()
def kb(tmp_path):
    db = AIKB(str(tmp_path / "o4.db"))
    db.init_db()
    db.init_object_candidate_tables()
    db.init_link_candidate_tables()
    db._cd = db.get_or_create_domain("Contract", "contract", "O4")
    db._pd = db.get_or_create_domain("Product", "product", "O4")
    return db


@pytest.fixture()
def registry():
    return ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)


def _confirm_obj(kb, registry, *, domain_id, type_, key, name,
                 aliases=None, attrs=None):
    cid = obf.stage_candidate(
        kb, registry, domain_id=domain_id, object_type=type_,
        object_key=key, display_name=name, attrs=attrs or {"status": "active"},
        evidence={"source": f"seed:{key}"}, proposer="seed",
    )
    out = obf.confirm_candidate(kb, registry, domain_id=domain_id,
                                candidate_id=cid, confirmed_by="seed")
    ent_id = out["entity_id"]
    if aliases:
        kb.execute("UPDATE entity SET aliases=? WHERE id=?",
                   (json.dumps(aliases, ensure_ascii=False), ent_id))
        kb.commit()
    return ent_id


def _attach_doc(kb, *, domain_id, entity_id, text):
    doc_id = kb.create_doc_asset(
        entity_id=entity_id, doc_type="pdf", original_path="/tmp/o4.pdf",
        relative_path=None, file_name="o4.pdf", version="1", format_="pdf",
        md5="m",
    )
    kb.create_doc_chunk(doc_id=doc_id, chunk_index=0, title=None, text=text,
                        embedding=None, permissions=None)
    return doc_id


# ---------- 词典 / 提及识别 ----------

def test_dictionary_excludes_unconfirmed(kb, registry):
    # 只 stage 不 confirm → 不应进词典
    obf.stage_candidate(
        kb, registry, domain_id=kb._pd, object_type="product",
        object_key="P-009", display_name="幽灵网关",
        attrs={"status": "active"}, evidence={"source": "x"},
    )
    dic = ap.load_object_dictionary(kb)
    assert all(e["object_key"] != "P-009" for e in dic)


def test_link_mentions_alias_and_longest(kb, registry):
    _confirm_obj(kb, registry, domain_id=kb._pd, type_="product",
                 key="P-001", name="梆梆安全网关",
                 aliases=["安全网关", "梆梆网关"])
    text = "本合同采购安全网关与另一套系统，安全网关提供边界防护。"
    mentions = ap.link_mentions(kb, registry, text=text)
    keys = [m["object_key"] for m in mentions]
    assert "P-001" in keys
    # 别名"安全网关"出现两次，应各被识别（不重叠）
    assert keys.count("P-001") == 2


def test_word_boundary_avoids_substring(kb, registry):
    _confirm_obj(kb, registry, domain_id=kb._pd, type_="product",
                 key="P-001", name="Gateway", attrs={"status": "active"})
    # "GatewayX" 不应被误命中（词界保护）
    mentions = ap.link_mentions(kb, registry, text="GatewayX 不是 Gateway")
    keys = [m["name"] for m in mentions]
    assert keys == ["Gateway"]


# ---------- pair 反查 fail-closed ----------

def test_resolve_link_type_direction(kb, registry):
    # contract->product 唯一 → references，方向 a->b
    rel, sk, ok, reason = ap._resolve_link_type(registry, "contract", "product")
    assert rel == "references" and sk == "a" and ok == "b" and reason is None
    # 反方向也合法（pair 是 contract->product，故 product->contract 命中同 pair 反向）
    rel2, sk2, ok2, _ = ap._resolve_link_type(registry, "product", "contract")
    assert rel2 == "references" and sk2 == "b" and ok2 == "a"


def test_resolve_link_type_no_pair(kb, registry):
    # product->product 无注册 pair
    rel, *_ = ap._resolve_link_type(registry, "product", "product")
    assert rel is None


# ---------- link 自动提议 ----------

def test_propose_links_creates_pending_not_edge(kb, registry):
    _confirm_obj(kb, registry, domain_id=kb._cd, type_="contract",
                 key="C-001", name="梆梆服务合同")
    _confirm_obj(kb, registry, domain_id=kb._pd, type_="product",
                 key="P-001", name="梆梆安全网关")
    text = "依据梆梆服务合同第3条，本次交付梆梆安全网关并附三年维保。"
    rep = ap.propose_links_from_text(
        kb, registry, text=text, source_doc_id=42, chunk_span="0",
    )
    assert rep["staged"], f"应提议 1 条，实际 {rep}"
    cid = rep["staged"][0]["candidate_id"]
    assert rep["staged"][0]["relation_type"] == "references"
    # 关键：只入 pending，不产生 kb_relation 边
    assert kb.execute("SELECT COUNT(*) FROM kb_relation").fetchone()[0] == 0
    cand = kb.execute("SELECT status FROM link_candidate WHERE id=?", (cid,)).fetchone()
    assert cand["status"] == "pending"


def test_propose_links_no_pair_skipped(kb, registry):
    _confirm_obj(kb, registry, domain_id=kb._pd, type_="product",
                 key="P-001", name="梆梆安全网关")
    _confirm_obj(kb, registry, domain_id=kb._pd, type_="product",
                 key="P-002", name="梆梆安全审计")
    text = "梆梆安全网关与梆梆安全审计同属一个产品包。"
    rep = ap.propose_links_from_text(
        kb, registry, text=text, source_doc_id=1, chunk_span="0",
    )
    assert rep["staged"] == []
    assert any(s["reason"] == "no_registered_pair" for s in rep["skipped"])
    assert kb.execute("SELECT COUNT(*) FROM link_candidate").fetchone()[0] == 0


def test_propose_links_idempotent_rescan(kb, registry):
    _confirm_obj(kb, registry, domain_id=kb._cd, type_="contract",
                 key="C-001", name="梆梆服务合同")
    _confirm_obj(kb, registry, domain_id=kb._pd, type_="product",
                 key="P-001", name="梆梆安全网关")
    text = "梆梆服务合同 涉及 梆梆安全网关。"
    r1 = ap.propose_links_from_text(kb, registry, text=text,
                                    source_doc_id=7, chunk_span="0")
    r2 = ap.propose_links_from_text(kb, registry, text=text,
                                    source_doc_id=7, chunk_span="0")
    # 二次扫描 stage_link 幂等返回同一候选 id，不新增
    assert len({s["candidate_id"] for s in r1["staged"]}) == 1
    assert kb.execute("SELECT COUNT(*) FROM link_candidate").fetchone()[0] == 1


def test_proposed_link_can_be_confirmed_e2e(kb, registry):
    """提议出的 pending link，能用现有 linkify confirm 落库（端到端串通）。"""
    _confirm_obj(kb, registry, domain_id=kb._cd, type_="contract",
                 key="C-001", name="梆梆服务合同")
    _confirm_obj(kb, registry, domain_id=kb._pd, type_="product",
                 key="P-001", name="梆梆安全网关")
    text = "梆梆服务合同 采购 梆梆安全网关。"
    rep = ap.propose_links_from_text(kb, registry, text=text,
                                     source_doc_id=9, chunk_span="2")
    cid = rep["staged"][0]["candidate_id"]
    out = lkf.confirm_link(kb, registry, candidate_id=cid, confirmed_by="rex")
    assert out["created"] is True
    assert kb.execute("SELECT COUNT(*) FROM kb_relation").fetchone()[0] == 1


# ---------- object 自动提议 ----------

def test_propose_objects_new_key(kb, registry):
    pid = kb.get_or_create_domain("Project", "project", "O4p")
    text = "本期涉及项目 P-2026-001 与 P-2026-002，另有历史项目 P-2026-001。"
    rep = ap.propose_objects_from_text(
        kb, registry, domain_id=pid,
        object_type="project", text=text, pattern=r"P-\d{4}-\d+",
    )
    keys = sorted(s["object_key"] for s in rep["staged"])
    assert keys == ["P-2026-001", "P-2026-002"]
    # 全部 pending
    rows = kb.execute("SELECT status FROM obj_candidate").fetchall()
    assert all(r["status"] == "pending" for r in rows)


def test_propose_objects_existing_skipped(kb, registry):
    # 先确认 P-2026-007 为正式对象
    pid = kb.get_or_create_domain("Project2", "project2", "O4p2")
    _confirm_obj(kb, registry, domain_id=pid, type_="project",
                 key="P-2026-007", name="P-2026-007",
                 attrs={"status": "active"})
    rep = ap.propose_objects_from_text(
        kb, registry, domain_id=pid, object_type="project",
        text="P-2026-007 再次出现", pattern=r"P-\d{4}-\d+",
    )
    assert rep["staged"] == []
    assert any(s["reason"] == "entity_exists" for s in rep["skipped"])


# ---------- 批处理 propose_from_doc ----------

def test_propose_from_doc_aggregates(kb, registry):
    cid_e = _confirm_obj(kb, registry, domain_id=kb._cd, type_="contract",
                         key="C-100", name="框架采购合同")
    _confirm_obj(kb, registry, domain_id=kb._pd, type_="product",
                 key="P-100", name="梆梆零信任网关")
    doc_id = kb.create_doc_asset(
        entity_id=cid_e, doc_type="pdf", original_path="/tmp/d.pdf",
        relative_path=None, file_name="d.pdf", version="1", format_="pdf", md5="x")
    kb.create_doc_chunk(doc_id=doc_id, chunk_index=0, title=None,
                        text="框架采购合同约定采购梆梆零信任网关。",
                        embedding=None, permissions=None)
    kb.create_doc_chunk(doc_id=doc_id, chunk_index=1, title=None,
                        text="本段无对象提及。",
                        embedding=None, permissions=None)
    rep = ap.propose_from_doc(kb, registry, doc_id=doc_id)
    assert rep["chunks_scanned"] == 2
    assert rep["staged_unique"] == 1
    # 仍未落正式边
    assert kb.execute("SELECT COUNT(*) FROM kb_relation").fetchone()[0] == 0


def test_propose_from_doc_missing_raises(kb, registry):
    with pytest.raises(ValueError):
        ap.propose_from_doc(kb, registry, doc_id=99999)
