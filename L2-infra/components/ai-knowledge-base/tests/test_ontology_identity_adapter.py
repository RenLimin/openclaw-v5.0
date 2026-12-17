"""business-ontology O4.5：类型作用域身份（v18）+ 状态映射 + product-kb 适配器。"""
import json
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ai_kb import AIKB
from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH
from ai_kb.ontology import objectify as obf
from ai_kb.ontology import linkify as lkf
from ai_kb.ontology.adapters.product_kb_source import ProductKBSource


def _make_source_db(path):
    """造一个与真实 product_kb 同构、含全部边界情况的源库。"""
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE product_line (id INTEGER PRIMARY KEY, name TEXT, code TEXT,
        description TEXT, created_at TEXT, updated_at TEXT);
    CREATE TABLE product_category (id INTEGER PRIMARY KEY, line_id INTEGER,
        name TEXT, parent_id INTEGER, created_at TEXT, updated_at TEXT);
    CREATE TABLE product (id INTEGER PRIMARY KEY, line_id INTEGER, category_id INTEGER,
        family TEXT, name TEXT, aliases TEXT, code TEXT, version_latest TEXT,
        type TEXT, status TEXT, summary TEXT, created_at TEXT, updated_at TEXT);
    CREATE TABLE sku (id INTEGER PRIMARY KEY, product_id INTEGER, sku_code TEXT,
        model TEXT, unit_price REAL, price_base TEXT, discount_type TEXT,
        sale_mode TEXT, sale_status TEXT, notes TEXT, service_desc TEXT,
        created_at TEXT, updated_at TEXT);
    """)
    # 两条产品线，各有一个同名分类"增值服务"（跨线重名，不得合并）
    c.execute("INSERT INTO product_line VALUES (1,'安全监测线','security_monitor',NULL,NULL,NULL)")
    c.execute("INSERT INTO product_line VALUES (2,'安全检测线','security_detect',NULL,NULL,NULL)")
    c.execute("INSERT INTO product_category VALUES (1,1,'增值服务',NULL,NULL,NULL)")
    c.execute("INSERT INTO product_category VALUES (2,2,'增值服务',NULL,NULL,NULL)")
    # 产品：P1 有 code（其 SKU 共码）；P2 无 code（身份孤儿）；P3 报备销售
    c.execute("INSERT INTO product VALUES (1,1,1,'fam','监测软件V6',NULL,'SHARED-CODE',"
              "'6','product','正常销售','s',NULL,NULL)")
    c.execute("INSERT INTO product VALUES (2,1,1,'fam','无码定制服务',NULL,NULL,"
              "NULL,'service','受控销售','s',NULL,NULL)")
    c.execute("INSERT INTO product VALUES (3,2,2,'fam','检测平台',NULL,'DET-1.0',"
              "'1','product','报备销售','s',NULL,NULL)")
    # SKU：S1 与 P1 共码（核心边界），S2 独立码
    c.execute("INSERT INTO sku VALUES (1,1,'SHARED-CODE','默认许可',100,'/年','无','产品','启用','','',NULL,NULL)")
    c.execute("INSERT INTO sku VALUES (2,3,'DET-1.0-SKU','专业版',200,'/年','无','产品','启用','','',NULL,NULL)")
    c.commit()
    c.close()


@pytest.fixture()
def source_db(tmp_path):
    p = tmp_path / "product_kb.db"
    _make_source_db(str(p))
    return str(p)


@pytest.fixture()
def kb(tmp_path):
    db = AIKB(str(tmp_path / "o45.db"))
    db.init_db()
    db.init_object_candidate_tables()
    db.init_link_candidate_tables()
    db.init_entity_scoped_identity()
    return db


@pytest.fixture()
def registry():
    return ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)


# ---------- migration v18 ----------

def test_fresh_db_allows_cross_type_same_code(kb):
    did = kb.get_or_create_domain("Product", "product", "t")
    i1 = kb.create_entity(domain_id=did, collection_id=None, entity_type="product",
                          family="product", name="P", aliases=None, code="X",
                          version_latest=None, status="active", summary=None, metadata=None)
    i2 = kb.create_entity(domain_id=did, collection_id=None, entity_type="sku",
                          family="sku", name="S", aliases=None, code="X",
                          version_latest=None, status="active", summary=None, metadata=None)
    assert i1 != i2
    # 同类型重复 code 仍被拒
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError):
        kb.create_entity(domain_id=did, collection_id=None, entity_type="product",
                         family="product", name="P2", aliases=None, code="X",
                         version_latest=None, status="active", summary=None, metadata=None)


def test_v18_rebuild_preserves_ids_and_relaxes_constraint(tmp_path):
    """旧库（全局 code 唯一）经 v18 重建：id 不变 + 跨类型可同码。"""
    path = str(tmp_path / "legacy.db")
    raw = sqlite3.connect(path)
    raw.executescript("""
    CREATE TABLE domain (id INTEGER PRIMARY KEY, name TEXT, code TEXT UNIQUE,
        description TEXT, created_at TEXT, updated_at TEXT);
    CREATE TABLE entity (id INTEGER PRIMARY KEY AUTOINCREMENT, domain_id INTEGER,
        collection_id INTEGER, entity_type TEXT, family TEXT, name TEXT, aliases TEXT,
        code TEXT UNIQUE, version_latest TEXT, status TEXT, summary TEXT, metadata TEXT,
        created_at TEXT, updated_at TEXT);
    CREATE TABLE kb_migration (version INTEGER PRIMARY KEY, name TEXT, applied_at TEXT);
    INSERT INTO domain VALUES (1,'Product','product','',NULL,NULL);
    INSERT INTO entity (id, domain_id, entity_type, name, code) VALUES
        (10,1,'product','P','SHARED');
    INSERT INTO kb_migration VALUES (17,'link_candidate_staging',NULL);
    """)
    raw.commit(); raw.close()

    db = AIKB(path)
    db.init_entity_scoped_identity()
    # id 保留
    row = db.execute("SELECT id, entity_type, code FROM entity WHERE code='SHARED'").fetchone()
    assert row["id"] == 10
    assert db.get_current_migration_version() >= 18
    # 重建后跨类型可同码
    db.execute("INSERT INTO entity (domain_id, entity_type, name, code) VALUES (1,'sku','S','SHARED')")
    db.commit()
    n = db.execute("SELECT COUNT(*) FROM entity WHERE code='SHARED'").fetchone()[0]
    assert n == 2
    # 幂等：再跑不报错
    db.init_entity_scoped_identity()


# ---------- 状态映射 ----------

def test_status_map(registry):
    assert registry.normalize_status("product", "正常销售") == "active"
    assert registry.normalize_status("product", "active") == "active"
    with pytest.raises(Exception):
        registry.normalize_status("product", "火星态")


# ---------- 适配器：对象候选 ----------

def test_adapter_objects_dry_run_then_stage(kb, registry, source_db):
    did = kb.get_or_create_domain("Product", "product", "t")
    src = ProductKBSource(source_db)
    # dry-run 不写
    dr = src.stage_object_candidates(kb, registry, domain_id=did, dry_run=True)
    assert kb.execute("SELECT COUNT(*) FROM obj_candidate").fetchone()[0] == 0
    rep = src.stage_object_candidates(kb, registry, domain_id=did)
    src.close()

    staged = {(s["type"], s["key"]) for s in rep["staged"]}
    # 2 line + 2 category + 3 product + 2 sku = 9
    assert len(rep["staged"]) == 9
    # SKU 与 product 共码都进了（核心：不撞）
    assert ("product", "SHARED-CODE") in staged
    assert ("sku", "SHARED-CODE") in staged
    # 无 code 产品 → 派生键 + identity_derived
    assert ("product", "product-2") in staged
    assert any(d["key"] == "product-2" for d in rep["identity_derived"])
    # 中文状态全部映射成功
    assert rep["status_unmapped"] == []
    # 跨线同名分类不合并：两个不同派生键
    cat_keys = [k for (t, k) in staged if t == "product_category"]
    assert "cat-security_monitor-1" in cat_keys
    assert "cat-security_detect-2" in cat_keys
    assert len(set(cat_keys)) == 2


def test_adapter_source_db_untouched_and_readonly(kb, registry, source_db):
    import hashlib
    before = hashlib.sha256(open(source_db, "rb").read()).hexdigest()
    did = kb.get_or_create_domain("Product", "product", "t")
    src = ProductKBSource(source_db)
    src.stage_object_candidates(kb, registry, domain_id=did)
    src.close()  # 内含行数自检
    after = hashlib.sha256(open(source_db, "rb").read()).hexdigest()
    assert before == after


# ---------- 两阶段：对象 confirm 后才产 link ----------

def test_adapter_links_require_confirmation(kb, registry, source_db):
    did = kb.get_or_create_domain("Product", "product", "t")
    src = ProductKBSource(source_db)
    src.stage_object_candidates(kb, registry, domain_id=did)
    # 阶段二（尚未确认任何对象）→ 全部 endpoint_unconfirmed
    rep0 = src.stage_link_candidates(kb, registry, domain_id=did)
    assert rep0["staged"] == [] and rep0["endpoint_unconfirmed"]
    # 全量确认对象候选
    for c in kb.execute("SELECT id FROM obj_candidate").fetchall():
        obf.confirm_candidate(kb, registry, domain_id=did,
                              candidate_id=c["id"], confirmed_by="rex")
    rep = src.stage_link_candidates(kb, registry, domain_id=did)
    src.close()
    rels = sorted(s["relation"] for s in rep["staged"])
    assert "belongs_to" in rels and "categorized_in" in rels
    # link 仍只在 staging，未落 kb_relation
    assert kb.execute("SELECT COUNT(*) FROM kb_relation").fetchone()[0] == 0
    # 确认一条 link → 落边
    first = rep["staged"][0]["candidate_id"]
    lkf.confirm_link(kb, registry, candidate_id=first, confirmed_by="rex")
    assert kb.execute("SELECT COUNT(*) FROM kb_relation").fetchone()[0] == 1


def test_adapter_idempotent_rescan(kb, registry, source_db):
    did = kb.get_or_create_domain("Product", "product", "t")
    src = ProductKBSource(source_db)
    r1 = src.stage_object_candidates(kb, registry, domain_id=did)
    r2 = src.stage_object_candidates(kb, registry, domain_id=did)
    src.close()
    assert len(r1["staged"]) == len(r2["staged"]) == 9
    assert kb.execute("SELECT COUNT(*) FROM obj_candidate").fetchone()[0] == 9
