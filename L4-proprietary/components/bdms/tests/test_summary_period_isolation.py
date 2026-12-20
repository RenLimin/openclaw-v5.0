"""monthly_summary/performance_summary 跨期导入隔离测试。

问题：projector._write_snapshot 全表 DELETE + 覆盖。2026 补导 202605-202609 时，
202607-202610 源文件缺「月度汇总记录/履约汇总记录」sheet → 投影 0 行 →
DELETE 全表把 202605/202606 已有数据也清空（canonical 曾 264/119 行 → 0 行）。
修复：按 stat_period 删除（保留其他期）。
"""
import sqlite3
from pathlib import Path
import pytest

from bdms.core.paths import find_revenue_source
from bdms.modules.revenue.engine import RevenueEngineAdapter


@pytest.fixture(scope="module")
def tmp_env(tmp_path_factory):
    d = tmp_path_factory.mktemp("summary_iso")
    return d / "bdms.db", d / "revenue.db"


def _counts(sem_db, table, period):
    con = sqlite3.connect(sem_db)
    n = con.execute(
        f"SELECT COUNT(*) FROM {table} WHERE stat_period=?", (period,)).fetchone()[0]
    con.close()
    return n


@pytest.mark.skipif(not find_revenue_source("202605"), reason="202605 源不存在")
def test_import_202605_writes_summary(tmp_env):
    """202605（有月度/履约记录 sheet）投影后 monthly_summary 有行。"""
    wide_db, sem_db = tmp_env
    src = find_revenue_source("202605")
    c = RevenueEngineAdapter(db_path=sem_db).import_source("202605", Path(src), wide_db_path=wide_db)
    assert c["backend"] == "wide_projector"
    assert c["monthly_summary"]["rows"] > 0, f"202605 应有月度汇总: {c}"
    assert c["performance_summary"]["rows"] > 0


@pytest.mark.skipif(not find_revenue_source("202607"), reason="202607 源不存在")
def test_import_202607_does_not_wipe_202605(tmp_env):
    """202607（缺月度/履约 sheet）导入后不得清空 202605 的 summary。"""
    wide_db, sem_db = tmp_env
    src607 = find_revenue_source("202607")
    c607 = RevenueEngineAdapter(db_path=sem_db).import_source("202607", Path(src607), wide_db_path=wide_db)
    assert c607["backend"] == "wide_projector"
    # 202605 数据仍在（本测试先导 202605 再导 202607）
    n605 = _counts(sem_db, "monthly_summary", "202605")
    assert n605 > 0, f"202607 导入清空了 202605 的 monthly_summary: {n605}"
    n605p = _counts(sem_db, "performance_summary", "202605")
    assert n605p > 0, f"202607 导入清空了 202605 的 performance_summary: {n605p}"
