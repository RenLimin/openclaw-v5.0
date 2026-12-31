"""service — revenue_forecast 编排层（Phase 4）。

职责（DESIGN-DETAIL-REVENUE-FORECAST §5/§7/§8）：
  - 上传异步 job：保存文件 → parser.parse → engine.forecast → repository.save_result，
    全程把步骤/百分比写 job 行（进度条铁律）；
  - 读模型：periods / overview / monthly / lines，透传 repository；
  - 失败边界：任何异常 job=failed，save_result 只在成功后调用，current 绝不被半成品切换；
  - 恒等式不符（ParseReport.issues）可读但不阻断，除非解析后无有效行。

金额单位：元。不引第三方依赖；SQLite 路径复用 core.paths.DB_PATH（支持 BDMS_DB 覆盖）。
"""

from __future__ import annotations

import re
import threading
import time
from pathlib import Path
from typing import Optional, Union

from bdms.core import db as _db
from bdms.core.paths import DB_PATH

from .engine import forecast
from .report_parser import parse_report
from .repository import (
    ForecastRepository,
    BASIS_LOCKED,
    BASIS_DYNAMIC_DUE,
    BASIS_PIPELINE,
    PIPELINE_MONTH_KEY,
    MONTH_KEYS,
)
from .fivepart import (
    FIVEPART_ORDER, FIVEPART_KEYS, FIVEPART_META, SEG_ACTUAL, SEG_EXPECT,
    SEG_ACTUAL_ADJ, SEG_EXPECT_ADJ, SEG_ONES, aggregate_fivepart,
    apply_financial_calibration,
)
from .summary_expect import (
    get_expect_detail as _expect_detail,
    get_disappeared_detail as _disappear_detail,
)


MODULE_NAME = "revenue_forecast"
DEFAULT_YEAR = 2026

# 进度步骤（step, pct）
STEP_QUEUED = ("等待处理", 0)
STEP_PARSE = ("解析财报（预算执行表/底稿）", 25)
STEP_CLASSIFY = ("关联履约项并分类", 55)
STEP_CALC = ("计算双口径预估", 75)
STEP_SAVE = ("结果落库并切换账期", 95)
STEP_DONE = ("完成", 100)

_PERIOD_RE = re.compile(r"(20\d{4})")


def _count_source_obligations() -> int:
    """⑤ 源 ONES 履约义务条数（ones_202612_obligations.json，合同归档≥账期次月）。

    与 owner 的「应为 522」同一口径；文件缺失返回 0（不阻断预测）。
    """
    import json as _json
    from bdms.core.paths import oa_exports_dir
    f = oa_exports_dir() / "ones_202612_obligations.json"
    try:
        return len(_json.loads(f.read_text(encoding="utf-8")))
    except Exception:
        return 0


def _latest_ones_items_csv() -> Path:
    """④调整层输入：取 ones_exports 下最新的「签约项目统计_*.csv」工作项全量导出。

    回退到历史固定文件，保证旧资产可复现；忽略 manual_ 临时前缀文件。
    """
    from bdms.core.paths import ones_dir
    base = ones_dir()
    cands = sorted(
        (p for p in base.glob("签约项目统计_*.csv") if p.is_file()),
        key=lambda p: p.stat().st_mtime, reverse=True,
    )
    if cands:
        return cands[0]
    legacy = base / "签约项目统计_1791429914.csv"

def _latest_contract_items_raw() -> Path:
    """⑤补充层输入：取 oa_exports 下最新的「contract_items_*.json」合同分项金额表。

    回退到历史固定文件，保证旧资产可复现。
    """
    from bdms.core.paths import oa_exports_dir
    base = oa_exports_dir()
    cands = sorted(
        (p for p in base.glob("contract_items_*.json") if p.is_file()),
        key=lambda p: p.stat().st_mtime, reverse=True,
    )
    if cands:
        return cands[0]
    legacy = base / "contract_items_202612_api_raw.json"
    if legacy.exists():
        return legacy
    raise ForecastServiceError("OA 合同分项金额表缺失")


class ForecastServiceError(ValueError):
    """service 层业务错误（API 层映射 400）。"""


class ForecastService:
    """上传 job 编排 + 读模型。线程内各自开连接，无线程间共享状态。"""

    VERDICT_ENUM = ("确认计入本年", "剔除本年", "转人工再核", "待议")

    # ─── 上传：创建 job + 后台线程 ───

    def start_upload(
        self,
        file_bytes: bytes,
        filename: str,
        period: Optional[str] = None,
        year: int = DEFAULT_YEAR,
    ) -> dict:
        """保存上传文件、创建 job、起后台线程；立即返回 {job_id, period}。"""
        if not file_bytes:
            raise ForecastServiceError("上传文件为空")

        period = self._resolve_period(period, filename or "")
        # xlsx 魔数简单校验留给 parser 抛明确错误；这里先保存
        saved_path = self._save_upload(file_bytes, period, filename or "upload.xlsx")

        conn = _db.get_connection()
        try:
            job_id = _db.create_job(conn, MODULE_NAME, period, "upload")
            _db.update_job_status(conn, job_id, "running", STEP_QUEUED[1],
                                  STEP_QUEUED[0])
            conn.commit()
        finally:
            conn.close()

        thread = threading.Thread(
            target=self._run_guarded,
            args=(job_id, str(saved_path), period, int(year), filename or ""),
            daemon=True,
        )
        thread.start()
        return {"job_id": job_id, "period": period}

    def _run_guarded(self, job_id: int, saved_path: str, period: str,
                     year: int, original_name: str) -> None:
        """后台线程外壳：兜底所有异常写 failed，绝不抛出线程。"""
        try:
            self.run_upload_job(job_id, saved_path, period, year, original_name)
        except Exception as exc:  # noqa: BLE001 — 边界要求：任何异常落 failed
            self._set_failed(job_id, exc)

    # ─── 上传 job 主体（也可单测直接调用）───

    def run_upload_job(
        self,
        job_id: int,
        saved_path: Union[str, Path],
        period: str,
        year: int = DEFAULT_YEAR,
        original_name: str = "",
    ) -> None:
        """编排：parse → forecast → save_result，分阶段更新进度。

        - ParseReport.issues（恒等式不符）不阻断；
        - 无有效行（无任何关联上预算执行表的行）视为失败；
        - save_result 成功后 job 才置 done；失败时 current 不切换。
        """
        self._set_progress(job_id, *STEP_PARSE)
        report = parse_report(saved_path, forecast_year=year)

        self._set_progress(job_id, *STEP_CLASSIFY)
        valid_rows = [r for r in report.rows if r.matched_budget]
        if not valid_rows:
            raise ForecastServiceError(
                "财报解析后无有效履约行（底稿与预算执行表零关联），"
                "请确认上传的是收入预算执行对比表"
            )

        self._set_progress(job_id, *STEP_CALC)
        result = forecast(report.rows, period=period, forecast_year=year)

        # 落库前确保 forecast 四张表存在
        repo = self._repository()
        try:
            repo.ensure_schema()
            self._set_progress(job_id, *STEP_SAVE)
            repo.save_result(
                period, report.rows, result,
                source_file=original_name or Path(str(saved_path)).name,
            )
        finally:
            repo.close()

        self._set_done(job_id, report, result)

    # ─── 读模型（透传 repository）───

    def list_periods(self) -> dict:
        """{current, periods[]}。"""
        repo = self._repository()
        try:
            repo.ensure_schema()
            current_row = repo.get_current_period()
            rows = repo.list_periods()
        finally:
            repo.close()
        return {
            "current": current_row["period"] if current_row else None,
            "periods": rows,
        }

    def get_overview(self, period: Optional[str] = None) -> dict:
        """锁定/动态/实际/差异 + 各自 by_group。金额单位元。"""
        period = self._require_period(period)
        repo = self._repository()
        try:
            totals = repo.get_totals(period)
        finally:
            repo.close()
        if totals is None:
            raise ForecastServiceError(f"账期 {period} 不存在，请先上传财报")
        return {
            "period": period,
            "forecast_year": totals.get("forecast_year"),
            "locked": {
                "total": totals["locked_total"],
                "by_group": totals["locked_by_group"],
            },
            "dynamic": {
                "total": totals["dynamic_total"],
                "by_group": totals["dynamic_by_group"],
                "pipeline": totals["dynamic_pipeline"],
            },
            "actual": totals["actual_ytd"],
            "gap": totals["gap"],
        }

    def get_monthly(self, period: Optional[str] = None,
                    basis: str = "locked") -> dict:
        """逐月 + pipeline。

        basis=locked → 锁定 12 月；
        basis=dynamic → DUE_2026 12 月 + pipeline 桶。
        """
        period = self._require_period(period)
        if basis not in ("locked", "dynamic"):
            raise ForecastServiceError("basis 必须为 locked 或 dynamic")
        repo_basis = BASIS_LOCKED if basis == "locked" else BASIS_DYNAMIC_DUE
        repo = self._repository()
        try:
            months = repo.get_monthly(period, repo_basis)
            pipeline = repo.get_monthly(period, BASIS_PIPELINE)["pipeline"]
        finally:
            repo.close()
        return {
            "period": period,
            "basis": basis,
            "months": months,
            "pipeline": pipeline,
        }

    def get_lines(
        self,
        period: Optional[str] = None,
        category: Optional[str] = None,
        in_plan: Optional[bool] = None,
        page: int = 1,
        page_size: int = 20,
        source: Optional[str] = "report",
    ) -> dict:
        """明细分页，透传 repository.query_lines（默认 report 口径）。

        source='ones_supplement' 取 ONES 补充行；source=None 取全部。
        """
        period = self._require_period(period)
        repo = self._repository()
        try:
            return repo.query_lines(
                period, category=category, in_plan=in_plan,
                page=page, page_size=page_size, source=source,
            )
        finally:
            repo.close()

    # ─── 数据源2（ONES supplement）+ 合并预算 ───

    def save_supplement(self, period: str, lines) -> dict:
        """持久化 ONES 补充行（source 隔离、幂等）。透传 repository。"""
        period = _db.normalize_month(period)
        repo = self._repository()
        try:
            repo.ensure_schema()
            return repo.save_supplement_result(period, lines)
        finally:
            repo.close()

    def contract_revenue_methods(self, period: str) -> dict:
        """财报合同级收入确认方法（B 组优先级1，供 supplement 引擎接入）。"""
        period = _db.normalize_month(period)
        repo = self._repository()
        try:
            repo.ensure_schema()
            return repo.contract_revenue_methods(period)
        finally:
            repo.close()

    def get_combined_overview(self, period: Optional[str] = None) -> dict:
        """合并预算总览（report + ones_supplement）。"""
        period = self._require_period(period)
        repo = self._repository()
        try:
            ov = repo.get_combined_overview(period)
        finally:
            repo.close()
        if ov is None:
            raise ForecastServiceError(f"账期 {period} 不存在，请先上传财报")
        return ov

    def get_combined_monthly(self, period: Optional[str] = None) -> dict:
        """合并动态逐月（report dynamic_due + supplement DUE + 合并 pipeline）。"""
        period = self._require_period(period)
        repo = self._repository()
        try:
            return repo.get_combined_dynamic_monthly(period)
        finally:
            repo.close()

    def get_fivepart_overview(self, period: Optional[str] = None) -> dict:
        """五段式确认收入预算总览（owner 2026-12-24 确认口径）。

        返回 {period, generated_at, segments:[{key,name,total,by_group}...], total}。
        金额单位：元；segments 顺序即五段顺序。
        """
        period = self._require_period(period)
        repo = self._repository()
        try:
            rows = repo.all_lines_for_fivepart(period)
            # 持续规则：注入当前 active 人工剔除键集；stale（条件已变待重核）
            # 不在集合内，自动回归规则（不静默沿用旧裁决）。
            excluded_keys = repo.active_excluded_keys(period)
            segs = aggregate_fivepart(rows, excluded_keys=excluded_keys)
            period_row = repo.get_period(period)
            # ①②③ 财报权威校准（①AD列权威分组 / ②净额剩余义务法 / ③叠加财报AR终止消失），金额元
            apply_financial_calibration(
                repo.conn, segs, period,
                actual_ytd=period_row.get("actual_ytd") if period_row else None,
            )
            # ⑤ ONES 新增明细落盘预测行数
            crow = repo.conn.execute(
                "SELECT COUNT(*) n FROM forecast_line "
                "WHERE period=? AND source='ones_supplement'",
                (period,)).fetchone()
            ones_count = crow[0] if crow else 0
            # 源义务条数（owner 的 522 口径=合同归档≥账期次月的 ONES 履约义务）
            ones_obligation_count = _count_source_obligations()

            # 点4 全口径桥接标量（须在 close 前查询）
            def _scalar(sql, *a):
                return float(repo.conn.execute(sql, a).fetchone()[0] or 0.0)
            pbuckets = repo.pipeline_buckets(period, "report")
            future_year_amt = _scalar(
                "SELECT COALESCE(SUM(amount_future),0) FROM forecast_line "
                "WHERE period=? AND source='report' AND dyn_category='FUTURE_YEAR'", period)
            cross_year_out = _scalar(
                "SELECT COALESCE(SUM(amount_future),0) FROM forecast_line "
                "WHERE period=? AND source='ones_adjust' "
                "AND human_review LIKE 'adjust_cross_year%'", period)
            early_in = _scalar(
                "SELECT COALESCE(SUM(dyn_counted),0) FROM forecast_line "
                "WHERE period=? AND source='ones_adjust' "
                "AND human_review LIKE 'adjust_early%'", period)
            missing_date_n = int(_scalar(
                "SELECT COUNT(*) FROM forecast_line WHERE period=? "
                "AND source='ones_supplement' AND human_review='missing_deliver_date'", period))
            monthly_12_gross = repo.get_monthly(period, BASIS_LOCKED).get("12", 0.0)
        finally:
            repo.close()
        locked_total = float((period_row or {}).get("locked_total") or 0.0)
        actual_ytd_v = float((period_row or {}).get("actual_ytd") or 0.0)
        segments = []
        for key in FIVEPART_KEYS:
            meta = FIVEPART_META.get(key, {})
            seg_out = {
                "key": key,
                "name": FIVEPART_ORDER[FIVEPART_KEYS.index(key)],
                "total": segs[key]["total"],
                "by_group": segs[key]["by_group"],
                "unit": "元",
                "source_unit": meta.get("source_unit"),
                "source_name": meta.get("source_name"),
                "logic": meta.get("logic"),
            }
            # ② 毛额/抵扣提前确收（剩余义务法）透传给前端展示（owner 2026-12-28）
            for _k in ("gross_total", "already_total", "gross_by_group", "already_by_group",
                       "group_source", "net_source"):
                if _k in segs[key]:
                    seg_out[_k] = segs[key][_k]
            segments.append(seg_out)
        # 财报明细缺失等降级告警（owner 2026-12-28：禁止静默回退，必须显式提示）
        calib_warnings = segs.get("_warnings", [])
        total = sum(seg["total"] for seg in segments)
        # Pipeline 人工决策分桶：未排定 / 已人工排定（by 月）/ 已剔除。
        # 全口径 = 五段 + 未排定 + 已排定（剔除移出本年；守恒见 pipeline_buckets）。
        pipe_unsigned = float(pbuckets["unsigned"])
        pipe_scheduled = float(pbuckets["scheduled_total"])
        bridge = {
            "unit": "元",
            "fivepart_total": total,
            "report_pipeline_unsigned": pipe_unsigned,
            "pipeline_gross": float(pbuckets["gross_pipeline"]),
            "pipeline_scheduled_total": pipe_scheduled,
            "pipeline_scheduled_by_month": pbuckets["scheduled_by_month"],
            "pipeline_excluded_total": float(pbuckets["excluded_total"]),
            "pipeline_row_count": pbuckets["row_count"],
            "pipeline_stale_count": pbuckets["stale_count"],
            "pipeline_n_unsigned": pbuckets["n_unsigned"],
            "pipeline_n_scheduled": pbuckets["n_scheduled"],
            "pipeline_n_excluded": pbuckets["n_excluded"],
            "full_year_forecast_total": total + pipe_unsigned + pipe_scheduled,
            "memo_cross_year_moved_out": cross_year_out,
            "memo_future_year_scheduled": future_year_amt,
            "memo_early_brought_in": early_in,
            "manual_verdict_excluded": segs.get("excluded_amount", 0.0),
            "missing_deliver_date_count": missing_date_n,
            "locked_year_total": locked_total,
            "actual_ytd": actual_ytd_v,
            "monthly_12_gross": monthly_12_gross,
        }
        return {
            "calibration_warnings": calib_warnings,
            "period": period,
            # 五段表头「最近预估生成」改用真实预测时刻；created_at 仅作兜底
            "generated_at": (period_row.get("last_predicted_at")
                             or period_row["created_at"]) if period_row else None,
            "period_created_at": period_row["created_at"] if period_row else None,
            "last_predicted_at": period_row.get("last_predicted_at") if period_row else None,
            "segments": segments,
            "total": total,
            "bridge": bridge,
            "ones_supplement_count": ones_count,
            "ones_obligation_count": ones_obligation_count,
            "manual_excluded_count": segs.get("excluded_count", 0),
            "manual_excluded_amount": segs.get("excluded_amount", 0.0),
            "unit": "元",
        }

    def get_expect_detail(self, period: Optional[str] = None) -> dict:
        """②财报预计确收穿透明细：回到财报「预算执行表」合同级原始行（同源可查）。"""
        period = self._require_period(period)
        repo = self._repository()
        try:
            from .summary_expect import get_summary_expect
            summary = get_summary_expect(repo.conn, period)
            rows = _expect_detail(repo.conn, period)
        finally:
            repo.close()
        return {
            "period": period,
            "unit": "元",
            "caliber": "remaining_obligation_net",
            "source_sheet": "预算执行表",
            "source_coord": "预算执行表!列AA(202612毛) − 已提前确收（I−J−AD 封顶）",
            "expect_new": summary["expect_new"] if summary else 0.0,
            "expect_defer": summary["expect_defer"] if summary else 0.0,
            "expect_total": summary["expect_total"] if summary else 0.0,
            "gross_total": (summary or {}).get("gross_total", 0.0),
            "already_total": (summary or {}).get("already_total", 0.0),
            "row_count": len(rows),
            "rows": rows,
        }

    def get_actual_adj_detail(self, period: Optional[str] = None) -> dict:
        """③ ONES调整-已确收 穿透：主=财报 AR 终止/消失明细（全自动）；ONES 取消为补充例外。"""
        from .summary_expect import get_disappeared
        period = self._require_period(period)
        repo = self._repository()
        try:
            disp = get_disappeared(repo.conn, period)
            rows = _disappear_detail(repo.conn, period)
            try:
                oc = repo.conn.execute(
                    "SELECT COUNT(*) n FROM forecast_line WHERE period=? "
                    "AND source='ones_adjust' AND human_review LIKE 'adjust_cancel%'",
                    (period,)).fetchone()
                ones_cancel_n = oc[0] if oc else 0
            except Exception:
                ones_cancel_n = 0
        finally:
            repo.close()
        return {
            "period": period, "unit": "元", "source_sheet": "预算执行表",
            "source_col": "AR(2026消失金额)",
            "total": (disp or {}).get("disappear_total", 0.0),
            "row_count": len(rows), "ones_cancel_count": ones_cancel_n, "rows": rows,
        }

    def get_expect_adj_detail(self, period: Optional[str] = None) -> dict:
        """④ ONES调整-预计确收 穿透明细（镜像 /forecast/expect-adj-detail）。

        ④段 = 跨年移出（负） + 年内重排净额 + 提前调入（正，adjust_early）。
        此处返回逐行明细：source=ones_adjust 的行，附 dyn_category 与调整标记，
        供页面穿透查看、人工核对。
        """
        period = self._require_period(period)
        repo = self._repository()
        try:
            rows = [dict(r) for r in repo.conn.execute(
                """SELECT l.obligation_id, l.contract_no, l.contract_name, l.category_group,
                          l.revenue_method, l.dyn_category, l.dyn_month, l.amount_future,
                          l.dyn_counted, l.human_review, l.basis, l.confidence,
                          l.archive_month,
                          v.verdict AS v_verdict, v.verdict_status AS v_status,
                          v.review_date AS v_review_date, v.reviewer AS v_reviewer,
                          v.stale_reason AS v_stale_reason
                   FROM forecast_line l
                   LEFT JOIN forecast_verdict v
                     ON v.period=l.period AND v.source=l.source
                    AND v.obligation_id=l.obligation_id
                   WHERE l.period=? AND l.source='ones_adjust'
                   ORDER BY CASE WHEN v.verdict_status='stale' THEN 0 ELSE 1 END,
                            l.human_review, l.dyn_month, l.contract_no, l.obligation_id""",
                (period,))]
            # 来源三列（owner 2026-12-28：每行可追来源/字段/规则，避免逻辑混淆）
            for r in rows:
                hr = r.get("human_review") or ""
                if hr.startswith("adjust_cross_year"):
                    rule = "ONES 交付日期跨年(≥次年) → 移出本年口径，金额保留"
                elif hr.startswith("adjust_early"):
                    rule = "ONES 提前调入：财报原排次年、实际本年确认"
                elif hr.startswith("adjust_month"):
                    rule = "ONES 交付日期与财报不同 → 重排 dyn_month"
                elif hr.startswith("adjust_cancel"):
                    rule = "ONES 异常/取消 → 冲减"
                else:
                    rule = "ONES 交付日期重排/调整"
                r["source_system"] = "ONES·工作项"
                r["source_field"] = "预估交付完成日期"
                r["include_rule"] = rule
            # 行级裁决信息直接带出（v_verdict 等），供页面行内展示/操作，免并行请求
            # ④段净效应口径（与 fivepart 聚合一致，单位元）：
            #   cross_year 行：dyn_counted==amount_future → 净=0，其移出额由 −cross_year_out 计入
            #   early / month 行：净 = dyn_counted − amount_future
            cross_year_out = sum(float(r["amount_future"] or 0) for r in rows
                                 if (r["human_review"] or "").startswith("adjust_cross_year"))
            early = sum(float(r["dyn_counted"] or 0) for r in rows
                        if (r["human_review"] or "").startswith("adjust_early"))
            month_net = sum((float(r["dyn_counted"] or 0) - float(r["amount_future"] or 0))
                            for r in rows
                            if not (r["human_review"] or "").startswith("adjust_cross_year")
                            and not (r["human_review"] or "").startswith("adjust_early"))
            total = -cross_year_out + month_net + early
        finally:
            repo.close()
        return {
            "period": period, "unit": "元",
            "source": "ones_adjust",
            "source_desc": "ONES·预计交付日期｜按 ONES 交付日期重排；跨年移出，提前调入",
            "total": total,
            "row_count": len(rows),
            "cross_year_moved_out": cross_year_out,
            "early_brought_in": early,
            "month_rearrange_net": month_net,
            "caliber": "net_adjustment = −cross_year_out + month_net + early_brought_in",
            "rows": rows,
        }

    def repredict(self, period: Optional[str] = None) -> dict:
        """预测 / 重新预测：用已落盘财报 + 最新 ONES 全量重跑补充与调整覆盖层。

        owner 2026-12-24：财报数据取自已落盘确收汇总（不做导入）；
        本操作只重生成 ONES 补充（ones_supplement）与调整（ones_adjust）两层，
        幂等（source 隔离重写），绝不碰 report 行。
        """
        import json
        from pathlib import Path

        from .ones_supplement import Obligation, generate_supplement
        from .ones_adjust import OnesRow, ReportLine, adjust_report

        period = self._require_period(period)

        # ── 步骤 0：全量实时刷新 ONES（owner 2026-12-28 决策 3；失败即停，不静默用旧快照）──
        from .ones_refresh import refresh_ones
        try:
            fetch_meta = refresh_ones(period)
        except Exception as e:
            raise ForecastServiceError(
                f"ONES 实时刷新失败，已中止（不使用旧快照）: {e}") from e
        ones_csv = Path(fetch_meta["ones_source_files"]["csv"])
        ones_json = Path(fetch_meta["ones_source_files"]["obligations"])
        raw_json = Path(fetch_meta["ones_source_files"]["contract_items"])
        missing = [p for p in (ones_csv, ones_json, raw_json) if not p.exists()]
        if missing:
            raise ForecastServiceError(f"ONES 数据源缺失: {[str(p) for p in missing]}")

        repo = self._repository()
        try:
            repo.ensure_schema()
            history_methods = repo.contract_revenue_methods(period)

            # ── 1) ONES 调整覆盖层（全量 CSV，BI-履约ID 匹配）──
            report_rows = repo.conn.execute(
                "SELECT obligation_id, contract_no, contract_name, product_code, "
                "category_group, revenue_method, dyn_category, dyn_month, "
                "dyn_counted, raw_due, due_date, amount_future, dyn_in_plan, "
                "report_plan_month "
                "FROM forecast_line WHERE source='report' AND period=?",
                (period,),
            ).fetchall()
            report_lines = [
                ReportLine(
                    obligation_id=r[0], contract_no=r[1] or "", contract_name=r[2] or "",
                    product_code=r[3] or "", category_group=r[4] or "",
                    revenue_method=r[5] or "", dyn_category=r[6] or "",
                    dyn_month=r[7], dyn_counted=float(r[8] or 0.0),
                    raw_due=r[9] or "", due_date=r[10],
                    amount_future=float(r[11] or 0.0),
                    report_plan_month=r[13] or "", dyn_in_plan=bool(r[12]),
                )
                for r in report_rows
            ]
            import csv as _csv
            with open(ones_csv, newline="", encoding="utf-8-sig") as f:
                ones_data = list(_csv.DictReader(f))
            ones_rows = [
                OnesRow(
                    id=r.get("ID") or "", bi_obligation_id=r.get("BI-履约ID") or "",
                    contract_no=r.get("销售合同编号") or "", title=r.get("标题") or "",
                    product_code=r.get("标准产品/服务序号") or "",
                    est_deliver=r.get("预估交付完成日期") or "",
                    est_deliver_budget=r.get("预算-预估交付完成日期") or "",
                    est_accept=r.get("预估验收完成日期") or "",
                    exception_note=r.get("履约项异常/变更备注") or "",
                    status=r.get("状态") or "", ltype=r.get("履约类型") or "",
                    note=r.get("备注") or "", pmo_note=r.get("PMO备注") or "",
                    amount=0.0,
                )
                for r in ones_data
            ]
            adj_lines = adjust_report(report_lines, ones_rows, period, 2026)
            adj_stats = repo.save_adjust_result(period, adj_lines) if adj_lines else {
                "deleted": repo.conn.execute(
                    "DELETE FROM forecast_line WHERE period=? AND source='ones_adjust'",
                    (period,),
                ).rowcount, "inserted": 0, "supplement_due_total": 0.0,
                "supplement_placeholder_total": 0.0,
            }
            if not adj_lines:
                repo.conn.commit()

            # ── 2) ONES 补充确收（OA 原始分项 + 义务）──
            obs_data = json.loads(ones_json.read_text(encoding="utf-8"))
            raw = json.loads(raw_json.read_text(encoding="utf-8"))
            obs = [
                Obligation(
                    obligation_id=str(o.get("BI-履约ID") or o.get("ID") or "").strip(),
                    contract_no=(o.get("销售合同编号") or "").strip(),
                    product_code=(o.get("标准产品/服务序号") or "").strip(),
                    title=(o.get("标题") or "").strip(),
                    ltype=(o.get("履约类型") or "").strip(),
                    accept_point=(o.get("验收时点") or "").strip(),
                    service_start=(o.get("实际服务/授权开始日期")
                                   or o.get("交付服务开始日期") or "").strip(),
                    service_end=(o.get("实际服务/授权结束日期")
                                 or o.get("交付服务结束日期") or "").strip(),
                    est_deliver=(o.get("预估交付完成日期")
                                 or o.get("预算-预估交付完成日期") or "").strip(),
                    est_deliver_reported=(o.get("预估交付完成日期") or "").strip(),
                )
                for o in obs_data
            ]
            confirmed, review, _agg = generate_supplement(
                obs, raw, period=period, forecast_year=2026,
                history_methods=history_methods)
            sup_stats = repo.save_supplement_result(period, confirmed + review)

            # ── 2.5) 确收公式落盘（§2：从预算执行表派生时点/时段公式实例，与 AD 对账）──
            from .recognition_rule import build_rules, load_ones_service_dates
            try:
                svc_dates = load_ones_service_dates(str(ones_json))
            except Exception:
                svc_dates = {}
            rule_rows = build_rules(repo.conn, period, svc_dates)
            rule_stats = repo.save_recognition_rules(period, rule_rows)
            repo.conn.commit()
            rule_recon = repo.recognition_rule_reconcile(period)
            try:
                from bdms.core.change_log import log_change
                log_change(
                    "forecast", "revenue_recognition_rule", "rebuild",
                    reason="repredict 派生确收公式实例并与财报 AD 对账（DESIGN §2）",
                    rows_before=rule_stats.get("deleted"),
                    rows_after=rule_stats.get("inserted"),
                    detail={"period": period, **rule_recon},
                    conn=repo.conn)
                repo.conn.commit()
            except Exception:
                pass

            # ── 3) 持续规则：重算后对人工裁决做条件对账 ──
            # 规则固定、数据每次重判：active 裁决若底层条件指纹变化（或行进出调整层）
            # 即置 stale，回归自动规则并要求重核，绝不静默沿用过期裁决。
            fingerprints = repo.adjust_basis_fingerprints(period)
            verdict_recon = repo.reconcile_verdicts_after_repredict(period, fingerprints)
            # 人工 Pipeline 排月/剔除决策同理对账：report 行已重解析，按最新
            # IN_PIPELINE 指纹比对，底层变化/行消失 → stale（绝不静默沿用）。
            pipe_fps = repo.pipeline_basis_fingerprints(period, "report")
            pipe_recon = repo.reconcile_pipeline_decisions_after_repredict(
                period, pipe_fps, "report")
            # 「上次预测日期」语义修正：记录本次预测落盘时刻（不动 created_at）
            last_predicted_at = repo.mark_predicted(period)
        finally:
            repo.close()

        return {
            "period": period,
            "last_predicted_at": last_predicted_at,
            "ones_fetched_at": fetch_meta["ones_fetched_at"],
            "ones_row_count": fetch_meta["ones_row_count"],
            "contract_items_count": fetch_meta["contract_items_count"],
            "contract_items_source": fetch_meta.get("contract_items_source", "unknown"),
            "ones_source_files": fetch_meta["ones_source_files"],
            "supplement_count": sup_stats["inserted"],
            "supplement_due_total": sup_stats["supplement_due_total"],
            "adjust_count": adj_stats["inserted"],
            "adjust_due_total": adj_stats.get("supplement_due_total", 0.0),
            "verdict_reconcile": verdict_recon,
            "pipeline_reconcile": pipe_recon,
        }

    # ─── 明细备注 + AI 人机互动（owner 2026-12-24） ───

    # ─── 人工裁决（structured verdict）───

    def list_verdicts(self, period: Optional[str] = None,
                      source: Optional[str] = None) -> list:
        period = self._require_period(period)
        repo = self._repository()
        try:
            repo.ensure_schema()
            return repo.list_verdicts(period, source)
        finally:
            repo.close()

    # 行不在调整层时对账用哨兵（须与 repository.reconcile 内一致）
    _NOT_IN_ADJUST = "NOT_IN_ADJUST"

    def upsert_verdict(self, period: str, source: str, obligation_id: str,
                       verdict: str = "", review_date: str = "",
                       reviewer: str = "", note: str = "",
                       counted: Optional[int] = None) -> dict:
        period = self._require_period(period)
        repo = self._repository()
        try:
            repo.ensure_schema()
            # 持续规则：保存「剔除本年」时自动捕获当前条件指纹，使下一次
            # repredict 可比对（行在调整层→指纹；不在→NOT_IN_ADJUST）。
            # 人工（重新）保存即视为一次重核：重置 active、清 stale_reason。
            basis_snapshot = ""
            if verdict == "剔除本年":
                fps = repo.adjust_basis_fingerprints(period)
                basis_snapshot = fps.get((source, obligation_id),
                                         self._NOT_IN_ADJUST)
            return repo.upsert_verdict(
                period, source, obligation_id, verdict,
                review_date, reviewer, note, counted,
                basis_snapshot=basis_snapshot, verdict_status="active",
                stale_reason="")
        finally:
            repo.close()

    def verdict_summary(self, period: Optional[str] = None,
                        source: Optional[str] = None) -> dict:
        period = self._require_period(period)
        repo = self._repository()
        try:
            repo.ensure_schema()
            return repo.verdict_summary(period, source)
        finally:
            repo.close()

    def list_notes(self, period: Optional[str] = None, source: Optional[str] = None) -> list:
        period = self._require_period(period)
        repo = self._repository()
        try:
            repo.ensure_schema()
            return repo.list_notes(period, source)
        finally:
            repo.close()

    def upsert_note(self, period: str, source: str, obligation_id: str, note: str) -> dict:
        period = self._require_period(period)
        repo = self._repository()
        try:
            repo.ensure_schema()
            return repo.upsert_note(period, source, obligation_id, note)
        finally:
            repo.close()

    # ─── Pipeline 人工排月/审核（DESIGN-FORECAST-PIPELINE-DRILL-v1.0）───

    @staticmethod
    def _auto_pipeline_confidence(line: dict) -> str:
        """report IN_PIPELINE 行自动置信度（本地可审计纯函数）。

        high：财报行带可解析的明确履约日期（due_date 含年内月）；
        med ：无 due_date 但 raw_due 有日期线索；
        low ：仅「已提交资料」、无任何日期线索（典型未排定 pipeline）。
        首期不跨接 ONES 交付计划（后续迭代可升级为匹配 ONES→high）。
        """
        import re as _re
        due = (line.get("due_date") or "").strip()
        raw = (line.get("raw_due") or "").strip()
        if due and _re.search(r"20\d{2}[-/]\d{1,2}", due):
            return "high"
        if raw and _re.search(r"(20\d{2}|\d{1,2}\s*月)", raw):
            return "med"
        return "low"

    def get_recognition_rules(self, period: Optional[str] = None,
                                only_flagged: bool = False,
                                page: int = 1, page_size: int = 50) -> dict:
        """确收公式实例（§2）：分页 + 与财报 AD 对账汇总。"""
        period = self._require_period(period)
        repo = self._repository()
        try:
            repo.ensure_schema()
            return repo.query_recognition_rules(
                period, only_flagged=only_flagged, page=page, page_size=page_size)
        finally:
            repo.close()

    def get_pipeline_detail(
        self, period: Optional[str] = None, source: str = "report",
        page: int = 1, page_size: int = 20, kw: str = "",
        decision: Optional[str] = None,
    ) -> dict:
        """未排定 Pipeline 合同级明细分页（含自动/人工置信度 + 决策 + 备注）。"""
        period = self._require_period(period)
        repo = self._repository()
        try:
            repo.ensure_schema()
            out = repo.query_pipeline_detail(
                period, source=source, page=page, page_size=page_size,
                kw=kw, decision=decision)
            for it in out["items"]:
                auto = self._auto_pipeline_confidence(it)
                it["auto_confidence"] = auto
                # 展示置信度：人工覆盖优先，否则自动
                it["confidence_effective"] = it.get("manual_confidence") or auto
            out["period"] = period
            out["source"] = source
            out["unit"] = "元"
            out["buckets"] = repo.pipeline_buckets(period, source)
            return out
        finally:
            repo.close()

    def save_pipeline_decision(
        self, period: str, obligation_id: str, decision: str,
        scheduled_month: Optional[int] = None, source: str = "report",
        confidence: Optional[str] = None, reviewer: str = "",
        review_date: str = "", note: str = "",
    ) -> dict:
        """保存一条 Pipeline 人工决策（叠加层 + 留痕 + 当前指纹快照）。

        重存即一次重核（仓储层重置 active）；basis_snapshot 捕获保存时刻底层
        指纹，供下次 repredict 后 reconcile 判断是否 stale。
        """
        period = self._require_period(period)
        if decision not in ("scheduled", "keep_pipeline", "excluded"):
            raise ForecastServiceError(
                "decision 必须 ∈ scheduled/keep_pipeline/excluded")
        if confidence is not None and confidence not in ("high", "med", "low"):
            raise ForecastServiceError("confidence 必须 ∈ high/med/low")
        repo = self._repository()
        try:
            repo.ensure_schema()
            line = repo.conn.execute(
                "SELECT obligation_id FROM forecast_line "
                "WHERE period=? AND source=? AND obligation_id=? "
                "AND dyn_category='IN_PIPELINE' LIMIT 1",
                (period, source, obligation_id)).fetchone()
            if line is None:
                raise ForecastServiceError(
                    f"未找到未排定 Pipeline 明细: {obligation_id}")
            fps = repo.pipeline_basis_fingerprints(period, source)
            snap = fps.get((source, obligation_id), "")
            out = repo.upsert_pipeline_decision(
                period, obligation_id, decision,
                scheduled_month=scheduled_month, source=source,
                confidence=confidence, reviewer=reviewer,
                review_date=review_date, note=note, basis_snapshot=snap)
            # 若同时带了备注，落通用备注表（明细备注列以 note 表为准）
            if note.strip():
                repo.upsert_note(period, source, obligation_id, note.strip(),
                                 created_by=reviewer or "local")
            return out
        finally:
            repo.close()

    def ai_suggest(self, period: str, source: str, obligation_id: str, question: str = "") -> dict:
        """AI 建议：基于该行数据 + 用户问题，生成建议（只建议、不自动应用）。

        规则引擎（本地可审计，不依赖外部模型）：
          - 该行 ONES 预估交付日期 < 账期月 → 建议保持（已交付历史不回填）
          - 该行有异常/变更备注（终止/取消）→ 建议终止（③已确收调整）
          - 该行预估交付日期跨年 → 建议移出 2026（④跨年移出）
          - 其余 → 建议按预估交付日期重排月份（④重排）
        """
        period = self._require_period(period)
        repo = self._repository()
        try:
            repo.ensure_schema()
            line = repo.conn.execute(
                "SELECT * FROM forecast_line WHERE period=? AND source=? AND obligation_id=?",
                (period, source, obligation_id),
            ).fetchone()
            if line is None:
                raise ForecastServiceError(f"明细不存在: {obligation_id}")
            d = dict(line)
            human = d.get("human_review") or ""
            due = d.get("raw_due") or d.get("due_date") or ""
            if human.startswith("adjust_cross_year"):
                action, suggestion, reason = "move_out",                     "建议移出 2026（跨年）", f"ONES 交付日期 {due} 已跨年，DUE→IN_PIPELINE，金额保留"
            elif human.startswith("adjust_cancel"):
                action, suggestion, reason = "cancel",                     "建议终止冲减已确收", f"ONES 异常/变更备注标记终止，冲减原额 {d.get('amount_future')}"
            elif human.startswith("adjust_month"):
                action, suggestion, reason = "remonth",                     f"建议重排到 {human.split(':')[-1]} 月", f"ONES 预估交付日期 {due}，重排月份"
            else:
                action, suggestion, reason = "keep",                     "建议保持当前口径", f"无 ONES 异常/跨年标记，维持 {d.get('dyn_category')}"
            return repo.save_suggestion(period, source, obligation_id, suggestion, reason, action)
        finally:
            repo.close()

    def ai_chat(self, period: Optional[str], question: str) -> dict:
        """BDMS 内置 AI 答疑（规则引擎，基于已落盘数据，可审计）。

        支持问题：五段口径/某账期概况/调整逻辑/ONES 覆盖/明细备注。
        """
        period = self._require_period(period)
        question = (question or "").strip()
        repo = self._repository()
        try:
            repo.ensure_schema()
            ov = repo.get_period(period)
            totals = repo.get_totals(period)
            segs = aggregate_fivepart(repo.all_lines_for_fivepart(period))
            apply_financial_calibration(
                repo.conn, segs, period,
                actual_ytd=ov.get("actual_ytd") if ov else None,
            )
            q = question.lower()
            y = lambda v: f"{v/1e8:.4f} 亿"
            if "五段" in question or "口径" in question:
                ans = "五段式确认收入预算：①财报已确收 %.4f 亿｜②财报预计确收(净) %.4f 亿｜③ONES调整-已确收 %.4f 亿｜④ONES调整-预计确收 %.4f 亿｜⑤预计确收新增(ONES) %.4f 亿｜合计 %.4f 亿。" % (
                    segs[SEG_ACTUAL]["total"]/1e8, segs[SEG_EXPECT]["total"]/1e8,
                    segs[SEG_ACTUAL_ADJ]["total"]/1e8, segs[SEG_EXPECT_ADJ]["total"]/1e8,
                    segs[SEG_ONES]["total"]/1e8,
                    sum(segs[k]["total"] for k in FIVEPART_KEYS)/1e8)
            elif "预计确收" in question or "0.27" in question or "1.30" in question:
                ans = (f"财报已确收（①）={y(segs[SEG_ACTUAL]['total'])}（新签 {y(segs[SEG_ACTUAL]['by_group']['新签'])} / 递延 {y(segs[SEG_ACTUAL]['by_group']['递延'])}）；"
                       f"财报预计确收（②，账期月后未来月·预算执行表明细聚合，汇总行15同源）={y(segs[SEG_EXPECT]['total'])}（新签 {y(segs[SEG_EXPECT]['by_group']['新签'])} / 递延 {y(segs[SEG_EXPECT]['by_group']['递延'])}）。"
                       "注：0.27 亿口径若来自财务确收汇总表，需该数据源接入后对齐。")
            elif "调整" in question or "跨年" in question or "移出" in question:
                ans = (f"已确收调整（③）={y(segs[SEG_ACTUAL_ADJ]['total'])}（终止冲减）；"
                       f"预计确收调整（④）={y(segs[SEG_EXPECT_ADJ]['total'])}（重排净额+跨年移出，当前含跨年移出 -{y(-segs[SEG_EXPECT_ADJ]['total']) if segs[SEG_EXPECT_ADJ]['total']<0 else '0'}）。"
                       "跨年移出=DUE→IN_PIPELINE 金额保留但移出 2026；仅明确终止才冲减已确收。")
            elif "ones" in question.lower() or "补充" in question or "覆盖" in question:
                sup = repo.conn.execute(
                    "SELECT COUNT(*) n, SUM(dyn_counted) v FROM forecast_line WHERE period=? AND source='ones_supplement'",
                    (period,)).fetchone()
                ans = (f"ONES 补充确收（⑤）={y(segs[SEG_ONES]['total'])}（{sup['n']} 行）；"
                       "ONES 调整覆盖层不写 report 行，只生成 ones_adjust 覆盖层，幂等可重跑。")
            elif "备注" in question:
                notes = repo.list_notes(period)
                ans = f"当前账期已保存 {len(notes)} 条备注。备注仅记录、不改金额。"
            elif "合同" in question or "为什么" in question or "?" in question or "？" in question:
                ans = "请提供履约ID（如 XSZS..._03_01_001），我可查该行的调整原因、ONES 交付日期与备注。"
            else:
                ans = (f"BDMS 收入预估助手（账期 {period}）：①已确收 {y(segs[SEG_ACTUAL]['total'])}｜②预计确收 {y(segs[SEG_EXPECT]['total'])}｜"
                       f"③调整 {y(segs[SEG_ACTUAL_ADJ]['total'])}｜④调整 {y(segs[SEG_EXPECT_ADJ]['total'])}｜⑤ONES {y(segs[SEG_ONES]['total'])}｜"
                       f"合计 {y(sum(segs[k]['total'] for k in FIVEPART_KEYS))}。可问：五段口径 / 预计确收 / 调整逻辑 / 某合同原因。")
        finally:
            repo.close()
        return {"period": period, "question": question, "answer": ans}

    def apply_suggestion(self, period: str, source: str, obligation_id: str, accept: bool) -> dict:
        period = self._require_period(period)
        repo = self._repository()
        try:
            repo.ensure_schema()
            return repo.apply_suggestion(period, source, obligation_id, accept)
        finally:
            repo.close()

    def get_progress(self, job_id: int) -> dict:
        """读 job 行 → 契约 {status, step, pct, error}。"""
        conn = _db.get_connection()
        try:
            row = conn.execute("SELECT * FROM job WHERE id = ?", (job_id,)).fetchone()
        finally:
            conn.close()
        if row is None:
            return {"status": "not_found", "step": None, "pct": 0,
                    "error": f"job {job_id} 不存在"}
        d = dict(row)
        failed = d.get("status") == "failed"
        return {
            "status": d.get("status"),
            "step": d.get("message"),
            "pct": d.get("progress") or 0,
            "error": d.get("message") if failed else None,
        }

    # ─── 内部工具 ───

    def _repository(self) -> ForecastRepository:
        return ForecastRepository(DB_PATH)

    def _require_period(self, period: Optional[str]) -> str:
        if period:
            return _db.normalize_month(period)
        repo = self._repository()
        try:
            repo.ensure_schema()
            current = repo.get_current_period()
        finally:
            repo.close()
        if current is None:
            raise ForecastServiceError("未指定 period 且当前无生效账期")
        return current["period"]

    @staticmethod
    def _resolve_period(period: Optional[str], filename: str) -> str:
        """period 缺省时从文件名提取 6 位期间（如 ...202601-09... → 202609）；否则 400。"""
        if period:
            normalized = _db.normalize_month(period)
            if not (len(normalized) == 6 and normalized.isdigit()):
                raise ForecastServiceError(f"period 格式非法: {period!r}，应为 YYYYMM")
            return normalized
        hits = _PERIOD_RE.findall(filename or "")
        if hits:
            return hits[-1]
        raise ForecastServiceError(
            "无法确定账期：请显式传入 period=YYYYMM，或使用含账期的财报文件名"
        )

    @staticmethod
    def _save_upload(file_bytes: bytes, period: str, filename: str) -> Path:
        """保存上传文件到数据目录 forecast_uploads/，返回路径。"""
        from bdms.core.paths import DATA_DIR

        upload_dir = DATA_DIR / "forecast_uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        safe_name = Path(filename).name
        stamp = time.strftime("%Y%m%d%H%M%S")
        target = upload_dir / f"{period}_{stamp}_{safe_name}"
        target.write_bytes(file_bytes)
        return target

    @staticmethod
    def _set_progress(job_id: int, step: str, pct: int) -> None:
        conn = _db.get_connection()
        try:
            _db.update_job_status(conn, job_id, "running", pct, step)
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _set_done(job_id: int, report, result) -> None:
        issue_n = len(report.issues)
        note = f"完成：{result.line_count} 行；恒等式差异 {issue_n} 处" if issue_n else "完成"
        conn = _db.get_connection()
        try:
            _db.update_job_status(conn, job_id, "done", STEP_DONE[1], note)
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _set_failed(job_id: int, exc: Exception) -> None:
        message = f"{type(exc).__name__}: {exc}"[:500]
        conn = _db.get_connection()
        try:
            _db.update_job_status(conn, job_id, "failed", 0, message)
            conn.commit()
        finally:
            conn.close()
