"""年度路由回归（2026-12-19）：2025 财报导入必须写 budget_exec_2025，禁止污染 2026 主表。

背景（事故 2026-12-19）：engine._import_via_wide 只调 2026 投影器 RevenueSemanticProjector，
2025 源导入时 import_plan_draft 抛「缺少 Sheet: 计划确收底稿」→ 整个 wide 链路失败 →
静默落入 fallback_legacy → 2025 数据写进 budget_exec（2026 主表）+ rr_sheet_row。
修复：按 period 年份路由（2026→RevenueSemanticProjector，2025→YearSemanticProjector）。

验收标准：
1. 2025 源导入 backend=wide_projector，不触发 fallback_legacy。
2. 产出写 budget_exec_2025（comparison_source=period），不写 budget_exec（2026 主表）。
3. 缺底稿的 202503 不抛异常、不污染（plan_draft 允许 0 行）。
"""

import sqlite3
import warnings
from pathlib import Path

import pytest

from bdms.modules.revenue.engine import RevenueEngineAdapter

warnings.filterwarnings("ignore", message="Data Validation extension.*")

SRC_202503 = Path(
    "/Users/bangcle/Bangcle Workspace/01. Management/2025/2025 团队报告/202503/"
    "2024年计划确收&实际确收对比表202501-03-0409 - 差异分析 v1.0.xlsx"
)
SRC_202507 = Path(
    "/Users/bangcle/Bangcle Workspace/01. Management/2025/2025 团队报告/202507/"
    "2025年计划确收&实际确收对比表202501-07-0807 - 差异分析v1.6.xlsx"
)


@pytest.fixture()
def tmp_env(tmp_path):
    return tmp_path / "bdms.db", tmp_path / "revenue.db"


def _snapshot(db: Path) -> dict:
    """语义表快照：各表各 comparison_source 行数。"""
    out = {}
    if not db.exists():
        return out
    c = sqlite3.connect(db)
    for t in ("budget_exec", "budget_exec_2025", "budget_exec_2024",
              "plan_draft", "plan_draft_2025"):
        try:
            rows = c.execute(
                f"SELECT comparison_source, COUNT(*) FROM {t} "
                "GROUP BY comparison_source ORDER BY 1").fetchall()
            out[t] = dict(rows)
        except sqlite3.OperationalError:
            out[t] = {}
    c.close()
    return out


@pytest.mark.skipif(not SRC_202503.exists(), reason="202503 源文件不存在")
def test_2025_import_routes_to_year_table_not_2026(tmp_env):
    """2025 导入：写 budget_exec_2025，backend=wide_projector，不碰 budget_exec。"""
    wide_db, sem_db = tmp_env
    before = _snapshot(sem_db)
    assert before == {}, "tmp 库应为空"

    adapter = RevenueEngineAdapter(db_path=sem_db)
    counts = adapter.import_source("202503", SRC_202503, wide_db_path=wide_db)

    # 1) 走合并链路，不回退
    assert counts["backend"] == "wide_projector", f"回退了: {counts}"

    # 2) 产出在年度表
    after = _snapshot(sem_db)
    assert after.get("budget_exec_2025", {}).get("202503", 0) > 0, f"202503 未入年度表: {after}"
    # 3) 2026 主表必须保持空（不被污染）
    assert after.get("budget_exec", {}) == {}, f"2026 主表被污染: {after}"

    # 4) 宽表 rr_sheet_row 已摄取
    c = sqlite3.connect(wide_db)
    n = c.execute("SELECT COUNT(*) FROM rr_sheet_row WHERE period='202503' AND sheet='预算执行表'").fetchone()[0]
    c.close()
    assert n > 0


@pytest.mark.skipif(not SRC_202507.exists(), reason="202507 源文件不存在")
def test_2025_with_draft_projects_plan_draft_2025(tmp_env):
    """有底稿的 2025 期：plan_draft_2025 有行，仍不碰 2026 主表。"""
    wide_db, sem_db = tmp_env
    adapter = RevenueEngineAdapter(db_path=sem_db)
    counts = adapter.import_source("202507", SRC_202507, wide_db_path=wide_db)

    assert counts["backend"] == "wide_projector", f"回退了: {counts}"
    after = _snapshot(sem_db)
    assert after.get("budget_exec_2025", {}).get("202507", 0) > 0
    assert after.get("plan_draft_2025", {}).get("202507", 0) > 0, f"底稿未投影: {after}"
    assert after.get("budget_exec", {}) == {}, f"2026 主表被污染: {after}"


def test_2026_import_still_writes_main_table(tmp_env):
    """2026 导入不受影响：仍写 budget_exec 主表。"""
    from bdms.core.paths import find_revenue_source
    src = find_revenue_source("202606")
    if not src:
        pytest.skip("202606 源不存在")
    wide_db, sem_db = tmp_env
    adapter = RevenueEngineAdapter(db_path=sem_db)
    counts = adapter.import_source("202606", Path(src), wide_db_path=wide_db)
    assert counts["backend"] == "wide_projector", f"回退了: {counts}"
    after = _snapshot(sem_db)
    assert after.get("budget_exec", {}).get("202606", 0) > 0, f"2026 主表未写: {after}"
    assert after.get("budget_exec_2025", {}) == {}, f"年度表被误写: {after}"
