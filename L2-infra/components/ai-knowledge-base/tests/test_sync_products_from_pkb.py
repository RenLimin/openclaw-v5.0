"""
Tests for sync_products_from_pkb.py — product_kb → ai-kb 产品登记册同步。

契约（2026-12-13）：
1. 幂等：重复执行零副作用（新增 0 · 更新 0）
2. lifecycle 语义保护：ai-kb entity.status 保持 active，销售状态存 metadata.sale_status
3. sale_status 对齐：product_kb 的 status（正常销售/报备销售）写入 metadata，不覆盖 status
4. code 确定性：同 name 生成同 code（md5 前缀，非 hash() 随机）
5. 新增实体带 source=product_kb 标记
"""
import json
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import sync_products_from_pkb as sync


def _make_db(path, tables, rows):
    """建最小 sqlite 库：product_kb 侧 product/product_identity + ai-kb 侧 domain/entity"""
    con = sqlite3.connect(path)
    for table, ddl in tables.items():
        con.execute(ddl)
    for table, data in rows.items():
        for r in data:
            con.execute(f"INSERT INTO {table} VALUES ({','.join(['?']*len(r))})", r)
    con.commit()
    con.close()


PK_TABLES = {
    "product": """CREATE TABLE product (
        id INTEGER PRIMARY KEY, line_id INTEGER, category_id INTEGER, family TEXT,
        name TEXT, aliases TEXT, code TEXT, version_latest TEXT, type TEXT, status TEXT,
        summary TEXT, created_at DATETIME, updated_at DATETIME)""",
    "product_identity": """CREATE TABLE product_identity (
        id INTEGER PRIMARY KEY, product_id INTEGER, canonical_key TEXT, display_name TEXT,
        status TEXT, merged_into INTEGER, metadata TEXT, created_at DATETIME, updated_at DATETIME)""",
    "product_alias": """CREATE TABLE product_alias (
        id INTEGER PRIMARY KEY, identity_id INTEGER, source_key TEXT)""",
}
AIKB_TABLES = {
    "domain": "CREATE TABLE domain (id INTEGER PRIMARY KEY, name TEXT)",
    "entity": """CREATE TABLE entity (
        id INTEGER PRIMARY KEY AUTOINCREMENT, domain_id INTEGER NOT NULL, collection_id INTEGER,
        entity_type TEXT NOT NULL, family TEXT, name TEXT NOT NULL, aliases TEXT,
        code TEXT UNIQUE, version_latest TEXT, status TEXT, summary TEXT, metadata TEXT,
        created_at DATETIME, updated_at DATETIME)""",
}


def _setup(pk_path, aikb_path, pk_rows, aikb_rows):
    _make_db(pk_path, PK_TABLES, pk_rows)
    _make_db(aikb_path, AIKB_TABLES, aikb_rows)


def _run_sync(pk_path, aikb_path, dry=False, stats=False):
    old_pk, old_aikb = sync.PK_DB, sync.AIKB_DB
    sync.PK_DB, sync.AIKB_DB = pk_path, aikb_path
    try:
        if stats:
            return sync.main(["--stats"])
        if dry:
            return sync.main(["--dry-run"])
        return sync.main([])
    finally:
        sync.PK_DB, sync.AIKB_DB = old_pk, old_aikb


def test_sync_inserts_and_marks_source(tmp_path):
    pk = str(tmp_path / "pk.db")
    aikb = str(tmp_path / "aikb.db")
    _setup(
        pk, aikb,
        pk_rows={"product": [(1, 1, None, None, "API安全平台软件V3.0", "", "AP-1", "V3.0", "product", "正常销售", None, None, None)]},
        aikb_rows={"domain": [(1, "Bangcle产品知识库")], "entity": []},
    )
    _run_sync(pk, aikb)
    con = sqlite3.connect(aikb)
    row = con.execute("SELECT entity_type, name, status, metadata FROM entity").fetchone()
    con.close()
    assert row[0] == "product"
    assert row[1] == "API安全平台软件V3.0"
    assert row[2] == "active", "lifecycle status 必须保持 active"
    meta = json.loads(row[3])
    assert meta["sale_status"] == "正常销售"
    assert meta["source"] == "product_kb"


def test_sync_idempotent(tmp_path):
    pk = str(tmp_path / "pk.db")
    aikb = str(tmp_path / "aikb.db")
    rows = {"product": [(1, 1, None, None, "测试产品", "别名A,别名B", None, None, "product", "正常销售", None, None, None)]}
    _setup(pk, aikb, rows, {"domain": [(1, "d")], "entity": []})
    _run_sync(pk, aikb)
    con = sqlite3.connect(aikb)
    n1 = con.execute("SELECT count(*) FROM entity").fetchone()[0]
    con.close()
    _run_sync(pk, aikb)
    con = sqlite3.connect(aikb)
    n2 = con.execute("SELECT count(*) FROM entity").fetchone()[0]
    row = con.execute("SELECT aliases, status, metadata FROM entity").fetchone()
    con.close()
    assert n1 == n2 == 1
    assert row[1] == "active"
    assert json.loads(row[2])["sale_status"] == "正常销售"


def test_sync_does_not_overwrite_lifecycle_status(tmp_path):
    """已有实体的 status='active'，即使 pkb 侧是其他销售状态也不被覆盖。"""
    pk = str(tmp_path / "pk.db")
    aikb = str(tmp_path / "aikb.db")
    rows = {"product": [(1, 1, None, None, "旧产品", "", None, None, "product", "停产", None, None, None)]}
    _setup(
        pk, aikb,
        rows,
        {"domain": [(1, "d")], "entity": [
            (1, 1, None, "product", None, "旧产品", "旧别名", "OLD-1", None, "active", None, None, None, None),
        ]},
    )
    _run_sync(pk, aikb)
    con = sqlite3.connect(aikb)
    row = con.execute("SELECT status, aliases, metadata FROM entity WHERE name='旧产品'").fetchone()
    con.close()
    assert row[0] == "active", "生命周期 status 不得被销售状态覆盖"
    assert json.loads(row[2])["sale_status"] == "停产"


def test_code_deterministic(tmp_path):
    """同产品名两次生成相同 code（md5 前缀，跨进程稳定）。"""
    pk = str(tmp_path / "pk.db")
    aikb = str(tmp_path / "aikb.db")
    rows = {"product": [(1, 1, None, None, "鸿蒙应用加固软件V1.0（混合双框架）", "", None, None, "product", "正常销售", None, None, None)]}
    _setup(pk, aikb, rows, {"domain": [(1, "d")], "entity": []})
    _run_sync(pk, aikb)
    con = sqlite3.connect(aikb)
    c1 = con.execute("SELECT code FROM entity").fetchone()[0]
    con.close()

    # 重建 ai-kb 库（模拟另一进程/干净环境），再同步（pk 库已存在，只建 aikb2）
    aikb2 = str(tmp_path / "aikb2.db")
    _make_db(aikb2, AIKB_TABLES, {"domain": [(1, "d")], "entity": []})
    _run_sync(pk, aikb2)
    con = sqlite3.connect(aikb2)
    c2 = con.execute("SELECT code FROM entity").fetchone()[0]
    con.close()
    assert c1 == c2, "code 必须确定性生成（md5），不得用 hash() 随机"
    assert c1.startswith("pkb_")
