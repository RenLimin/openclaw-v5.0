"""确认收入管理 —— 计算引擎适配层。

复用策略（重要）：
revenue-recognition 的引擎直接操作强类型 SQLite 表（plan_draft/budget_exec/
monthly_summary/performance_summary），列映射定义在 config.py（PlanCol/BudgetCol）。
重写为 BDMS 宽表会引入二次转换风险。

因此本模块**直接复用原引擎与 DB schema**，只增加：
  1. 统一的 DB 路径管理（BDMS 可指定独立 DB）
  2. 幂等语义包装（auto/read/regenerate）
  3. 与 BDMS 元数据表（job/report_month）的对接

原始实现位于 L4-proprietary/components/revenue-recognition/。
"""

import sys
from pathlib import Path
from typing import Optional

from bdms.core import db as _db
from bdms.core.paths import find_revenue_source, month_dir

# ─── 复用 revenue-recognition 的引擎 ───
_REVENUE_DIR = Path(__file__).resolve().parents[5] / "revenue-recognition" / "src"
if str(_REVENUE_DIR) not in sys.path:
    sys.path.insert(0, str(_REVENUE_DIR))

try:
    from revenue_recognition.v1 import engine as _rr_engine
    from revenue_recognition.v1 import importer as _rr_importer
    from revenue_recognition.v1 import config as _rr_config
    from revenue_recognition.v1 import db as _rr_db
    _HAS_REVENUE = True
except ImportError as e:  # pragma: no cover
    _rr_engine = _rr_importer = _rr_config = _rr_db = None
    _HAS_REVENUE = False
    _REVENUE_IMPORT_ERROR = str(e)


# 本模块产出的 Sheet 清单（对齐源实现）
SHEETS = [
    "计划确收底稿", "预算执行表", "汇总", "汇总分析",
    "月度汇总记录", "履约汇总记录", "确收差异分析",
    "预算趋势分析", "图例", "重拆履约",
]


class RevenueEngineAdapter:
    """确认收入引擎适配器。

    将 revenue-recognition 的 RevenueEngine 包装为 BDMS 统一接口。
    """

    def __init__(self, db_path: Optional[Path] = None):
        # 确认收入使用独立 DB（保持与原实现 schema 兼容）
        from bdms.core.paths import DATA_DIR
        self.db_path = Path(db_path) if db_path else (DATA_DIR / "revenue.db")

    def _engine(self):
        if not _HAS_REVENUE:
            raise RuntimeError(f"无法加载 revenue-recognition: {_REVENUE_IMPORT_ERROR}")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        return _rr_engine.RevenueEngine(self.db_path)

    # ─── 数据源 ───

    def check_sources(self, month: str) -> dict:
        return {"manual_report": find_revenue_source(month)}

    def sources_available(self, month: str) -> bool:
        return find_revenue_source(month) is not None

    # ─── 导入（原始 xlsx → DB）───

    def import_source(self, month: str, excel_path: Optional[Path] = None,
                      wide_db_path: Optional[Path] = None) -> dict:
        """导入原始确收对比表到 DB。

        合并链路（v1.0）：xlsx → 宽表 rr_sheet_row（单一解析）→ 投影回语义表。
        旧 v1 链路为显式后备（backend=fallback_legacy，绝不静默回退）。
        wide_db_path 供测试注入 tmp 库；生产默认 canonical bdms.db。
        """
        if not _HAS_REVENUE:
            raise RuntimeError(f"无法加载 revenue-recognition: {_REVENUE_IMPORT_ERROR}")

        path = Path(excel_path) if excel_path else find_revenue_source(month)
        if not path or not Path(path).exists():
            raise FileNotFoundError(f"{month} 找不到确收对比表")

        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        # 合并链路（DESIGN-DETAIL-IMPORTER-MERGE v1.0，2026-12-01）：
        #   单一解析：RevenueAnalysisImporter（xlsx → rr_sheet_row 宽表）
        #   + 投影：RevenueSemanticProjector（宽表 → revenue.db 语义表）。
        # 旧 revenue-recognition v1 双解析保留为显式后备（绝不静默回退）。
        wide_db = Path(wide_db_path) if wide_db_path else _db.DB_PATH
        try:
            counts = self._import_via_wide(month, path, wide_db)
            counts["backend"] = "wide_projector"
            return counts
        except Exception as e:
            # 旧 v1 链路需要 v1 schema（budget_exec 仅 a202601-a202606 六列）：
            # 仅在回退路径初始化，避免污染合并链路的语义库表结构。
            _rr_db.init_db(self.db_path)
            counts = {}
            for name, fn in [
                ("plan_draft", _rr_importer.import_plan_draft),
                ("budget_exec", _rr_importer.import_budget_exec),
                ("monthly_summary", _rr_importer.import_monthly_summary),
                ("performance_summary", _rr_importer.import_performance_summary),
            ]:
                try:
                    counts[name] = fn(Path(path), self.db_path)
                except Exception as e2:
                    counts[name] = f"error: {str(e2)[:100]}"
            counts["backend"] = "fallback_legacy"
            counts["fallback_reason"] = str(e)[:200]
            return counts

    def _import_via_wide(self, month: str, path: Path, wide_db: Path) -> dict:
        """宽表单一摄取 + 语义表投影（合并链路核心，供 import_source 使用）。

        年份路由（2026-12-19）：2026 → RevenueSemanticProjector（主表 budget_exec）；
        2025 → YearSemanticProjector（年度表 budget_exec_2025）。此前无路由导致 2025
        数据写进 2026 主表（事故 2026-12-19），且缺底稿时整条链路回退 fallback_legacy
        污染库。2025 早期版式无底稿 sheet，导入时 required=False 容错跳过。
        """
        from bdms.modules.revenue_analysis.importer import RevenueAnalysisImporter

        year = int(month[:4])
        imp = RevenueAnalysisImporter(db_path=wide_db)
        imp.import_budget_exec(path, month)
        # 2026 版式必须含底稿（强校验）；2025 早期版式无底稿 sheet 时容错
        imp.import_plan_draft(path, month, required=(year == 2026))
        imp.import_ledgers(path, month)

        if year == 2026:
            from bdms.modules.revenue.projector import RevenueSemanticProjector
            proj = RevenueSemanticProjector(wide_db=wide_db, semantic_db=self.db_path)
            res = proj.project_all(month)
            return {
                "plan_draft": {"rows": res["draft"]["rows"]},
                "budget_exec": {"rows": res["budget"]["rows"]},
                "monthly_summary": {"rows": res["monthly"]["rows"]},
                "performance_summary": {"rows": res["performance"]["rows"]},
            }
        # 2025/2024：年度语义表（budget_exec_{year}，2025 另有 plan_draft_2025）
        from bdms.modules.revenue.projector_year import YearSemanticProjector
        proj = YearSemanticProjector(wide_db=wide_db, semantic_db=self.db_path)
        res = proj.project_all(month, year)
        draft = res.get("draft") or {}
        return {
            "plan_draft": {"rows": draft.get("rows", 0)},
            "budget_exec": {"rows": res["budget"]["rows"]},
            "monthly_summary": {"rows": 0},
            "performance_summary": {"rows": 0},
            "year_table": res["budget"].get("table"),
        }

    # ─── 计算 ───

    def compute(self, period: str) -> dict:
        """计算全部确收报表数据。"""
        eng = self._engine()
        result = {}
        for name, method in [
            ("summary", eng.compute_summary),
            ("monthly_detail", eng.compute_monthly_detail),
            ("performance_summary", eng.compute_performance_summary),
            ("variance_analysis", eng.compute_variance_analysis),
            ("budget_trend", eng.compute_budget_trend),
            ("yoy_comparison", eng.compute_yoy_comparison),
        ]:
            try:
                result[name] = method(period)
            except Exception as e:
                result[name] = {"error": str(e)[:200]}
        try:
            result["rebuild_perf"] = eng.compute_rebuild_perf()
        except Exception as e:
            result["rebuild_perf"] = {"error": str(e)[:200]}
        return result

    def get_reference_data(self, data_type: str) -> list:
        """读取图例等参考数据。"""
        return self._engine().get_reference_data(data_type)

    def upsert_reference_data(self, data_type: str, code: str, label: str,
                              extra: str = None) -> None:
        """写入参考数据。"""
        self._engine().upsert_reference_data(data_type, code, label, extra)

    def has_data(self, month: str) -> bool:
        """检查指定月份的确认收入数据是否已落盘。

        注意：必须按 month 过滤。早期实现忽略 month 参数、只查“是否有任意行”，
        导致 --mode read 对空月份也返回成功（数据完整性问题）。
        """
        if not _HAS_REVENUE:
            return False
        if not self.db_path.exists():
            return False
        conn = _db.get_connection(self.db_path)
        try:
            if not _db.table_exists(conn, "budget_exec"):
                return False
            row = conn.execute(
                """SELECT COUNT(*) AS n FROM budget_exec
                   WHERE archive_month = ?""",
                (month,),
            ).fetchone()
            return bool(row and row["n"] > 0)
        except Exception:
            return False
        finally:
            conn.close()
