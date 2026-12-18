"""business-ontology O6：反馈回流（v19 迁移 + 全字段写入 + 归集清单 + 漂移修复）。"""
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ai_kb import AIKB
from ai_kb.api import AIKBService
from ai_kb.feedback_report import build_optimization_report


def _cols(db, table):
    return [r[1] for r in db.execute(f"PRAGMA table_info({table})")]


@pytest.fixture()
def kb(tmp_path):
    db = AIKB(str(tmp_path / "o6.db"))
    db.init_db()
    db.init_feedback_domain_column()
    return db


@pytest.fixture()
def did(kb):
    return kb.get_or_create_domain("Product", "product", "t")


# ---------- 迁移 v19 ----------

def test_fresh_db_has_domain_id(kb):
    assert "domain_id" in _cols(kb, "kb_feedback")


def test_legacy_db_alter_adds_column(tmp_path):
    """模拟旧库（kb_feedback 无 domain_id）→ 迁移补列、幂等。"""
    path = str(tmp_path / "legacy.db")
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE domain (id INTEGER PRIMARY KEY, code TEXT UNIQUE, name TEXT)")
    raw.execute("CREATE TABLE kb_migration (version INTEGER PRIMARY KEY, name TEXT, applied_at DATETIME)")
    raw.execute("""
    CREATE TABLE kb_feedback (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query_text TEXT NOT NULL, answer_text TEXT, feedback_type TEXT NOT NULL,
        feedback_comment TEXT, entity_id INTEGER, doc_id INTEGER,
        chunk_id INTEGER, user_id TEXT, created_at DATETIME NOT NULL)
    """)
    # 旧数据一行（domain_id 缺列）
    raw.execute("INSERT INTO kb_feedback (query_text, feedback_type, created_at) "
                "VALUES ('q', 'useful', '2026-01-01')")
    raw.commit(); raw.close()

    db = AIKB(path)
    before = db.execute("SELECT COUNT(*) FROM kb_feedback").fetchone()[0]
    db.init_feedback_domain_column()
    db.init_feedback_domain_column()  # 幂等：二次不报错
    assert "domain_id" in _cols(db, "kb_feedback")
    after = db.execute("SELECT COUNT(*) FROM kb_feedback").fetchone()[0]
    assert before == after == 1  # 数据零丢失
    # 旧行 domain_id 为 NULL
    assert db.execute("SELECT domain_id FROM kb_feedback").fetchone()[0] is None
    # 版本登记到 19
    assert db.get_current_migration_version() >= 19


# ---------- 写入 ----------

def test_add_feedback_full_fields(kb, did):
    fid = kb.add_feedback(
        "P-001 状态?", "active", "not_useful",
        feedback_comment="没连到合同", entity_id=None,
        user_id="rex", domain_id=did,
    )
    row = kb.execute("SELECT * FROM kb_feedback WHERE id=?", (fid,)).fetchone()
    assert row["domain_id"] == did
    assert row["feedback_comment"] == "没连到合同"
    assert row["user_id"] == "rex"


def test_api_defaults_to_service_domain(tmp_path):
    path = str(tmp_path / "api.db")
    base = AIKB(path); base.init_db(); base.init_feedback_domain_column()
    did = base.get_or_create_domain("Product", "product", "t")
    svc = AIKBService(path, "product")
    r = svc.add_feedback("q", "useful")
    row = svc.kb.execute("SELECT * FROM kb_feedback WHERE id=?",
                         (r["feedback_id"],)).fetchone()
    assert row["domain_id"] == did  # 默认落当前域


# ---------- 归集 ----------

def test_report_empty(kb, did):
    """无数据：合法 JSON 空清单，不报错。"""
    rep = build_optimization_report(kb, did)
    assert rep["total"] == 0
    assert rep["low_score_entities"] == []
    assert rep["incorrect"] == []
    assert rep["negative_comments"] == []


def test_report_aggregates(kb, did):
    # 建一个 entity 承接差评
    kb.execute(
        "INSERT INTO entity (domain_id, entity_type, name, code, status, created_at) "
        "VALUES (?, 'product', '产品X', 'P-X', 'active', ?)",
        (did, kb.get_now()),
    )
    kb.commit()
    eid = kb.execute("SELECT id FROM entity WHERE code='P-X'").fetchone()[0]
    kb.add_feedback("q1", "incorrect", "旧状态", feedback_comment="状态早变了",
                    entity_id=eid, user_id="rex", domain_id=did)
    kb.add_feedback("q2", "not_useful", None, feedback_comment="没连合同",
                    entity_id=eid, user_id="rex", domain_id=did)
    kb.add_feedback("q3", "useful", None, domain_id=did)  # 好评不进负评清单

    rep = build_optimization_report(kb, did)
    assert rep["total"] == 3
    assert rep["counts"].get("incorrect") == 1
    low = rep["low_score_entities"]
    assert len(low) == 1 and low[0]["code"] == "P-X"
    assert low[0]["incorrect_n"] == 1 and low[0]["not_useful_n"] == 1
    assert rep["incorrect"][0]["feedback_comment"] == "状态早变了"
    assert len(rep["negative_comments"]) == 2


# ---------- schema 漂移修复（feedback_cluster）----------

def test_feedback_cluster_get_all_no_longer_crashes(kb, did):
    """O6 前 get_all_feedback 查不存在的 domain_id 列必崩；迁移后正常。"""
    from ai_kb.feedback_cluster import FeedbackClustering
    kb.add_feedback("q", "not_useful", domain_id=did)

    class _FakeEmb:
        pass
    fc = FeedbackClustering(kb, _FakeEmb())
    rows = fc.get_all_feedback(did)
    assert len(rows) == 1 and rows[0]["query_text"] == "q"
