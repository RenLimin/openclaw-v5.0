"""确收导入器合并 — engine 级端到端测试（切生产委托的验收门禁）。

合并链路（DESIGN-DETAIL-IMPORTER-MERGE v1.0）：
  xlsx → RevenueAnalysisImporter(rr_sheet_row 宽表，单一解析)
       → RevenueSemanticProjector(revenue.db 语义表)
旧 revenue-recognition v1 双解析保留为显式后备（backend=fallback_legacy）。

规范：
- 真实 xlsx 数据（find_revenue_source），非 TestClient
- BDMS_DB/wide 库指向 tmp，不污染 canonical data/bdms.db / data/revenue.db
"""

import shutil
import sqlite3
import warnings
from pathlib import Path

import pytest

from bdms.core.paths import find_revenue_source
from bdms.modules.revenue.engine import RevenueEngineAdapter

warnings.filterwarnings("ignore", message="Data Validation extension.*")


@pytest.fixture(scope="module")
def tmp_env(tmp_path_factory):
    d = tmp_path_factory.mktemp("engine_merge")
    wide_db = d / "bdms.db"
    sem_db = d / "revenue.db"
    return d, wide_db, sem_db


def _close(a, b):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 0.01
    return str(a) == str(b)


def test_import_source_wide_merge(tmp_env):
    """合并链路导入：4 表行数精确 + 语义表 parity 对 canonical（只读）。"""
    d, wide_db, sem_db = tmp_env
    src = find_revenue_source("202606")
    assert src is not None, "202606 源 xlsx 必须存在"

    adapter = RevenueEngineAdapter(db_path=sem_db)
    counts = adapter.import_source("202606", Path(src), wide_db_path=wide_db)

    assert counts["backend"] == "wide_projector", f"应走合并链路: {counts}"
    assert counts["budget_exec"]["rows"] == 8985
    assert counts["plan_draft"]["rows"] == 36397
    assert counts["monthly_summary"]["rows"] == 264
    assert counts["performance_summary"]["rows"] == 125

    # 宽表确有摄取（单一解析落点）
    c = sqlite3.connect(wide_db)
    n = c.execute("SELECT COUNT(*) FROM rr_sheet_row WHERE period='202606' AND sheet='预算执行表'").fetchone()[0]
    c.close()
    assert n == 8985

    # 语义表 parity（对 canonical revenue.db 只读；行数/键集合/数值）
    prod = sqlite3.connect("data/revenue.db")
    prod.row_factory = sqlite3.Row
    new = sqlite3.connect(sem_db)
    new.row_factory = sqlite3.Row

    # 修复 2026-12-20：parity 改为按 period 过滤（原来整表比较，canonical 含
    # 202605-202611 七期 + 2024/2025 年度表，新库只有 202606，键集合必差，
    # 造成「假回归」。现只比较目标期 202606 的行。）
    PERIOD = "202606"

    def keyed(conn, t, cols, period_col):
        return {tuple(r[c] for c in cols[:2]): r
                for r in conn.execute(
                    f"SELECT {','.join(cols)} FROM {t} WHERE {period_col}=?",
                    (PERIOD,))}

    specs = {
        "budget_exec": (["contract_no", "perf_id", "perf_amount", "rev_prior",
                         "rev_future", "archive_month", "category", "rev_method"],
                        "comparison_source"),
        "plan_draft": (["contract_no", "perf_id", "perf_amount", "confirm_amount",
                        "contract_amount", "archive_month", "customer"],
                       "comparison_source"),
        "monthly_summary": (["stat_period", "contract_period", "new_amount",
                             "total_actual_rev", "adj_plan", "adj_actual"],
                            "stat_period"),
        "performance_summary": (["stat_period", "category", "new_value", "total_value"],
                                "stat_period"),
    }
    for t, (cols, pcol) in specs.items():
        P = keyed(prod, t, cols, pcol)
        N = keyed(new, t, cols, pcol)
        assert set(P) == set(N), f"{t} 键集合差（period={PERIOD}）"
        mm = [(k, c2, P[k][c2], N[k][c2])
              for k, nr in N.items() for c2 in cols[2:]
              if not _close(P[k][c2], nr[c2])]
        assert not mm, f"{t} cell mismatch（前5）: {mm[:5]}"
    prod.close()
    new.close()


def test_import_source_fallback_kept(tmp_env):
    """旧 v1 链路显式后备仍在（不静默回退，但保留能力）。"""
    from bdms.modules.revenue import engine as eng
    assert eng._HAS_REVENUE
    assert callable(eng._rr_importer.import_plan_draft)
    assert callable(eng._rr_importer.import_budget_exec)
