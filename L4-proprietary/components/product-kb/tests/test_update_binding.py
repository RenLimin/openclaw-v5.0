"""回归测试：update_product / update_doc_asset 动态 UPDATE 占位符绑定。

背景（2026-12-28）：两方法先拼 SET 子句后补 updated_at，导致占位符数比参数少 1，
sqlite3 抛 "uses N, supplied N+1"。oa-sync 每日「扫描入库」对同路径文档触发
update_doc_asset，必崩 exit 1——定时链路假接线。本测试固定「先补键再拼子句」。
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from product_kb.db import ProductKBDB  # noqa: E402


def _db(tmp_path):
    db = ProductKBDB(str(tmp_path / "t.db"))
    db.init_db()
    return db


def test_update_doc_asset_binding(tmp_path):
    db = _db(tmp_path)
    db.execute(
        "INSERT INTO doc_asset (product_id, doc_type, original_path, file_name, format) "
        "VALUES (1, 'other', '/tmp/a.doc', 'a.doc', 'doc')")
    doc_id = db.execute("SELECT id FROM doc_asset").fetchone()[0]
    # 原崩溃路径：传多个业务字段（同 oa-sync scan 的 md5/doc_type/version/file_name/relative_path）
    db.update_doc_asset(
        doc_id, md5="deadbeef", doc_type="manual", version="V1.0",
        file_name="a.doc", relative_path="rel/a.doc")
    row = db.execute(
        "SELECT md5, doc_type, version, relative_path, updated_at "
        "FROM doc_asset WHERE id=?", (doc_id,)).fetchone()
    assert row[0] == "deadbeef"
    assert row[1] == "manual"
    assert row[2] == "V1.0"
    assert row[3] == "rel/a.doc"
    assert row[4]  # updated_at 被写入


def test_update_product_binding(tmp_path):
    db = _db(tmp_path)
    db.execute(
        "INSERT INTO product (line_id, name, type, status) VALUES (1, 'p', 'product', 'normal')")
    pid = db.execute("SELECT id FROM product").fetchone()[0]
    db.update_product(pid, name="p2", summary="s", version_latest="V2")
    row = db.execute(
        "SELECT name, summary, version_latest, updated_at FROM product WHERE id=?",
        (pid,)).fetchone()
    assert row[0] == "p2"
    assert row[1] == "s"
    assert row[2] == "V2"
    assert row[3]


def test_update_no_kwargs_is_noop(tmp_path):
    db = _db(tmp_path)
    db.execute(
        "INSERT INTO product (line_id, name, type, status) VALUES (1, 'p', 'product', 'normal')")
    pid = db.execute("SELECT id FROM product").fetchone()[0]
    db.update_product(pid)  # 不应抛异常
    db.update_doc_asset(999)  # 不存在也不应因空 kwargs 抛错
