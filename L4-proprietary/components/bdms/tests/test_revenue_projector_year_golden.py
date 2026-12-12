"""多年份投影黄金对账（2025/2024 年度语义表 vs 权威「汇总」sheet）。

WIP 收尾（2026-12-12）：projector_year.py 此前无专门测试，补黄金对账。
权威口径（DESIGN v1.1 A 节，Rex 拍板）：「汇总」sheet 合计为权威；主表逐行
月度实际节奏为准，汇总差异以汇总 sheet 为准复核。

实测结论（2026-12-12）：
- 202412：投影实际合计 21,214.23 万 = 权威 1-12月合计 21,214.23 万 ✅
- 202512：新签 10,545.57 万 = 权威 10,545.57 万 ✅
          递延 8,225.76 万 vs 权威 8,438.16 万，差 212.40 万 = 权威备注
          行17「递延合同完成比预计减少212万（消失305/转贸易18/递延757/提前868）」
          属财务汇总口径 vs 主表逐行口径的固有差异，非投影缺陷。
覆盖：投影正确性（新签=权威）、2024=权威、递延差额=财务备注、幂等。
"""
from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

import pytest

from bdms.modules.revenue.projector_year import YearSemanticProjector

BDMS_DB = Path(__file__).resolve().parents[1] / "data" / "bdms.db"

AUTHORITY = {
    # 权威「汇总」合计（万元）——2025 源文件 202501-12-0116 / 2024 源文件 202401-1231-0121
    "202512": {"new_actual": 10545.57, "def_actual": 8438.16, "def_note_diff": 212.40},
    "202412": {"new_actual": 11589.84, "def_actual": 9624.39, "total_actual": 21214.23},
}


@pytest.fixture(scope="module")
def wide_db():
    if not BDMS_DB.exists():
        pytest.skip("现役宽表库不存在")
    return BDMS_DB


def _sum(conn, table: str, year: int, period: str, prefix: str) -> float:
    cols = [f"{prefix}{year}{m:02d}" for m in range(1, 13)]
    sel = ",".join(f"COALESCE(SUM({c}),0)" for c in cols)
    row = conn.execute(
        f"SELECT {sel} FROM {table} WHERE comparison_source=?", (period,)
    ).fetchone()
    return sum(row) / 10000.0  # 元→万元


def _sum_by_cat(conn, table, year, period, prefix, cat):
    cols = [f"{prefix}{year}{m:02d}" for m in range(1, 13)]
    sel = ",".join(f"COALESCE(SUM({c}),0)" for c in cols)
    row = conn.execute(
        f"SELECT {sel} FROM {table} WHERE comparison_source=? AND category=?",
        (period, cat),
    ).fetchone()
    return sum(row) / 10000.0


@pytest.mark.parametrize("period,year,table", [
    ("202512", 2025, "budget_exec_2025"),
    ("202412", 2024, "budget_exec_2024"),
])
def test_year_projection_new_signing_equals_authority(wide_db, period, year, table):
    """新签实际合计必须与权威完全一致（容差 0.02 万）。"""
    sem = Path(tempfile.mkdtemp()) / "sem.db"
    proj = YearSemanticProjector(wide_db=wide_db, semantic_db=sem)
    res = proj.project_budget(period, year)
    assert res["rows"] > 0
    conn = sqlite3.connect(sem)
    got = _sum_by_cat(conn, table, year, period, "a", "新签")
    conn.close()
    auth = AUTHORITY[period]["new_actual"]
    assert abs(got - auth) <= 0.02, \
        f"{period} 新签实际 {got:.2f}万 ≠ 权威 {auth}万"


def test_year_projection_2024_total(wide_db):
    """2024 投影实际合计 = 权威（新签+递延）。"""
    sem = Path(tempfile.mkdtemp()) / "sem.db"
    proj = YearSemanticProjector(wide_db=wide_db, semantic_db=sem)
    proj.project_budget("202412", 2024)
    conn = sqlite3.connect(sem)
    got = _sum(conn, "budget_exec_2024", 2024, "202412", "a")
    conn.close()
    auth = AUTHORITY["202412"]["total_actual"]
    assert abs(got - auth) <= 0.02, \
        f"202412 实际合计 {got:.2f}万 ≠ 权威 {auth}万"


def test_year_projection_2025_deferred_note_diff(wide_db):
    """2025 递延差额 = 权威备注（212.40 万），可解释、非投影缺陷。"""
    sem = Path(tempfile.mkdtemp()) / "sem.db"
    proj = YearSemanticProjector(wide_db=wide_db, semantic_db=sem)
    proj.project_budget("202512", 2025)
    conn = sqlite3.connect(sem)
    got = _sum_by_cat(conn, "budget_exec_2025", 2025, "202512", "a", "递延")
    conn.close()
    auth = AUTHORITY["202512"]["def_actual"]
    diff = auth - got
    assert abs(diff - AUTHORITY["202512"]["def_note_diff"]) <= 0.05, \
        f"递延差额 {diff:.2f}万 ≠ 权威备注 212.40 万（应可解释）"


def test_year_projection_idempotent(wide_db):
    """同期二次投影行数不变（幂等覆盖）。"""
    sem = Path(tempfile.mkdtemp()) / "sem.db"
    proj = YearSemanticProjector(wide_db=wide_db, semantic_db=sem)
    r1 = proj.project_budget("202512", 2025)
    r2 = proj.project_budget("202512", 2025)
    assert r1["rows"] == r2["rows"] > 0
