"""生产库变更日志 schema_change_log — append-only + 记录器。

隔离：全部走 tmp_path 临时库，不触碰生产 data/bdms.db。
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
for p in (str(_SRC), str(_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from bdms.core.change_log import log_change, list_changes, TABLE  # noqa: E402


def _conn(path: str):
    return sqlite3.connect(path)


def test_table_created_on_write(tmp_path):
    db = str(tmp_path / "cl.db")
    lid = log_change("verdict", "202611/X", "update", reason="测试", db_path=db)
    assert lid == 1
    c = _conn(db)
    n = c.execute(f"SELECT count(*) FROM {TABLE}").fetchone()[0]
    assert n == 1
    c.close()


def test_append_only_rows_preserved(tmp_path):
    """日志只追加：多次写入后历史行不丢失（禁止 UPDATE/DELETE 历史）。"""
    db = str(tmp_path / "cl.db")
    for i in range(5):
        log_change("verdict", f"202611/X{i}", "update", reason=f"测试{i}", db_path=db)
    c = _conn(db)
    assert c.execute(f"SELECT count(*) FROM {TABLE}").fetchone()[0] == 5
    ids = [r[0] for r in c.execute(f"SELECT id FROM {TABLE} ORDER BY id")]
    assert ids == [1, 2, 3, 4, 5]  # 单调递增，无覆盖
    c.close()


def test_detail_json_and_rows(tmp_path):
    db = str(tmp_path / "cl.db")
    log_change("verdict", "202611/X", "update", reason="测试",
               rows_before=3, rows_after=1, detail={"verdict": "剔除本年"},
               db_path=db)
    c = _conn(db)
    r = c.execute(f"SELECT rows_before, rows_after, detail FROM {TABLE}").fetchone()
    assert r[0] == 3 and r[1] == 1
    assert '"verdict": "剔除本年"' in r[2]
    c.close()


def test_list_changes_order_and_scope(tmp_path):
    db = str(tmp_path / "cl.db")
    log_change("verdict", "202611/A", "update", reason="a", db_path=db)
    log_change("job", "job1", "update", reason="j", db_path=db)
    allrows = list_changes(10, db_path=db)
    assert len(allrows) == 2
    assert allrows[0]["id"] > allrows[1]["id"]  # 倒序（最新在前）
    vs = list_changes(10, scope="verdict", db_path=db)
    assert len(vs) == 1 and vs[0]["scope"] == "verdict"


def test_no_production_db_touch(tmp_path):
    """记录器不指定 db_path 时才用生产库；测试显式传 db_path，验证隔离。"""
    db = str(tmp_path / "cl.db")
    log_change("verdict", "202611/X", "update", reason="隔离验证", db_path=db)
    c = _conn(db)
    assert c.execute(f"SELECT count(*) FROM {TABLE}").fetchone()[0] == 1
    c.close()
