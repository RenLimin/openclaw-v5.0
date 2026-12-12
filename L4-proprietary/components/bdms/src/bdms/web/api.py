"""BDMS Web API 路由。

按模块分组：
  /api/report/*       交付月报
  /api/revenue/*      确认收入
  /api/master-data/*  基础数据
  /api/dashboard/*    统计看板
  /api/settings/*     系统设定
"""

from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from bdms.core import db as _db
from bdms.core.db import normalize_month

router = APIRouter(prefix="/api")


# ========== 请求模型 ==========

class GenerateRequest(BaseModel):
    month: str
    mode: str = "auto"


class SettingUpdate(BaseModel):
    key: str
    value: Any


class DriftQuery(BaseModel):
    month: str
    dimension: str
    value: str
    sheet: str = "签约"


# ========== 1. 交付月报 ==========

@router.get("/report/months")
async def report_months():
    from bdms.modules.delivery_report.service import DeliveryReportService
    return {"months": DeliveryReportService().list_months()}


@router.get("/report/generate-progress/{job_id}")
async def report_generate_progress(job_id: int):
    from bdms.core import db as _db
    from bdms.core.db import get_connection
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM job WHERE id = ?", (job_id,)
        ).fetchone()
        if row:
            return dict(row)
        return {"id": job_id, "status": "not_found"}
    finally:
        conn.close()


class GenerateRequest(BaseModel):
    month: str
    mode: str = "auto"  # auto | read | regenerate
    refetch_sources: bool = True  # 默认从源系统重新拉取原始数据


@router.post("/report/generate")
async def report_generate(req: GenerateRequest):
    """生成月报（异步）— 立即返回 job_id，后台执行，前端轮询进度。

    进度条铁律：>10s 的操作必须有实时进度条。
    """
    import threading
    from bdms.modules.delivery_report.service import DeliveryReportService
    from bdms.core import db as _db

    month = normalize_month(req.month)
    mode = req.mode
    refetch = req.refetch_sources

    # 先创建 job，立即返回 job_id（让前端马上能轮询进度）
    conn = _db.get_connection()
    try:
        job_id = _db.create_job(conn, "delivery_report", month, mode)
        conn.commit()
    finally:
        conn.close()

    # 后台线程执行生成
    def _run():
        try:
            svc = DeliveryReportService()
            svc.generate_with_job(job_id, month, mode, refetch_sources=refetch)
        except Exception as e:
            conn2 = _db.get_connection()
            try:
                _db.update_job_status(conn2, job_id, "failed", 0,
                                      message=str(e)[:500],
                                      finished_at="datetime('now','localtime')")
                # 手动设置 finished_at 用 SQL 函数有坑，这里重新更新一下
                conn2.execute(
                    "UPDATE job SET status='failed', progress=0, message=?, "
                    "finished_at=datetime('now','localtime') WHERE id=?",
                    (str(e)[:500], job_id))
                conn2.commit()
            finally:
                conn2.close()

    t = threading.Thread(target=_run, daemon=True)
    t.start()

    return {"job_id": job_id, "month": month, "mode": mode,
            "status": "running", "progress": 0, "message": "已提交，准备生成..."}


@router.get("/report/export/{month}")
async def report_export(month: str):
    month = normalize_month(month)
    from bdms.modules.delivery_report.exporter import DeliveryReportExporter
    try:
        path = DeliveryReportExporter().export(month)
    except Exception as e:
        raise HTTPException(500, str(e))
    return FileResponse(path, filename=f"交付月报_{month}.xlsx",
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/report/export-sheet/{month}/{sheet}")
async def report_export_sheet(month: str, sheet: str, search: str = ""):
    """导出单个 Sheet 为 CSV（支持搜索过滤）。"""
    import io
    import csv
    month = normalize_month(month)
    from bdms.modules.delivery_report.engine import DeliveryReportEngine
    from bdms.modules.delivery_report.calibration import CalibrationService
    engine = DeliveryReportEngine()
    raw = engine.load(month)
    if sheet not in raw:
        raise HTTPException(404, f"{month} 无 {sheet} 数据")
    # BR-07：导出与浏览同口径，统一经校准解析层
    eff_all = CalibrationService().apply_overlays(month, raw)
    data = {k: v for k, v in eff_all.items()
            if not str(k).startswith("__")}
    df = data[sheet]
    
    # 搜索过滤
    if search and search.strip():
        keyword = search.strip()
        mask = df.apply(
            lambda row: any(keyword.lower() in str(v).lower() for v in row.values),
            axis=1
        )
        df = df[mask]
    
    # 导出 CSV
    output = io.StringIO()
    df.fillna("").to_csv(output, index=False, quoting=csv.QUOTE_ALL)
    content = output.getvalue().encode('utf-8-sig')
    
    from fastapi.responses import Response
    filename = f"{month}_{sheet}{'_筛选' if search else ''}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=\"{filename}\""}
    )




# ========== 人机协作审核 API ==========

class ReviewApproveRequest(BaseModel):
    reviewer: str = ""

class ReviewRejectRequest(BaseModel):
    reason: str = ""
    reviewer: str = ""


@router.get("/report/review-status/{month}")
async def report_review_status(month: str):
    """获取某月审核状态。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.service import DeliveryReportService
    return DeliveryReportService().get_review_status(month)


@router.get("/report/review-months")
async def report_review_months():
    """列出所有已生成月份的审核状态。"""
    from bdms.modules.delivery_report.service import DeliveryReportService
    return {"months": DeliveryReportService().list_review_months()}


@router.get("/report/review-issues/{month}")
async def report_review_issues(month: str, status_filter: str = None):
    """列出某月的校验问题。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.service import DeliveryReportService
    return DeliveryReportService().list_review_issues(month, status_filter)


@router.post("/report/review-approve/{month}")
async def report_review_approve(month: str, req: ReviewApproveRequest):
    """人工审批通过。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.service import DeliveryReportService
    try:
        return DeliveryReportService().approve_review(month, req.reviewer)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/report/review-reject/{month}")
async def report_review_reject(month: str, req: ReviewRejectRequest):
    """人工驳回。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.service import DeliveryReportService
    try:
        return DeliveryReportService().reject_review(month, req.reason, req.reviewer)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/report/revalidate/{month}")
async def report_revalidate(month: str):
    """人工触发重新校验。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.service import DeliveryReportService
    return DeliveryReportService().revalidate(month)


@router.get("/report/compare/{month}")
async def report_compare(month: str):
    """与手工报表逐项对比。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.service import DeliveryReportService
    try:
        return DeliveryReportService().compare_with_manual(month)
    except Exception as e:
        raise HTTPException(500, str(e))


class IssueResolveRequest(BaseModel):
    action: str  # confirm | reject
    operator: str = ""


class IssueBatchResolveRequest(BaseModel):
    issue_ids: list[int]
    action: str  # confirm | reject
    operator: str = ""


@router.post("/report/review-issues/{month}/{issue_id}/resolve")
async def report_resolve_issue(month: str, issue_id: int, req: IssueResolveRequest):
    """单条 issue 状态流转：confirm（确认）或 reject（驳回/误报）。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.service import DeliveryReportService
    try:
        return DeliveryReportService().resolve_issue(
            month, issue_id, req.action, req.operator)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/report/review-issues/{month}/batch-resolve")
async def report_batch_resolve_issues(month: str, req: IssueBatchResolveRequest):
    """批量处理 issue。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.service import DeliveryReportService
    try:
        return DeliveryReportService().batch_resolve_issues(
            month, req.issue_ids, req.action, req.operator)
    except ValueError as e:
        raise HTTPException(400, str(e))


# ========== 人工校准 API（v1.0）==========

class CalibrationRequest(BaseModel):
    sheet: str
    row_index: int
    column_name: str
    corrected_value: str
    reason: str
    operator: str = "gateway-owner"
    issue_id: Optional[int] = None


class CalibrationRevokeRequest(BaseModel):
    sheet: str
    row_index: int
    column_name: str
    operator: str = "gateway-owner"


@router.post("/report/calibrations/{month}")
async def report_calibration_submit(month: str, req: CalibrationRequest):
    """提交/修改校准；小批量同步重校验，大批量返回 job_id 走轮询。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.calibration import (
        CalibrationService, CalibrationError)
    from bdms.modules.delivery_report.service import (
        DeliveryReportService, SYNC_LIMIT)
    try:
        result = CalibrationService().upsert(
            month, req.sheet, req.row_index, req.column_name,
            req.corrected_value, req.reason, req.operator, req.issue_id)
    except CalibrationError as e:
        # to_dict() 返回 {"detail": {...}}；HTTPException 会再包一层，
        # 这里取内层保证响应体为 {"detail": {"code", "message"}}（对齐 §4.9）
        raise HTTPException(400, detail=e.to_dict()["detail"]
                            if hasattr(e, "to_dict") else str(e))

    affected = [(req.sheet, req.row_index)]
    if len(affected) <= SYNC_LIMIT:
        recalc = DeliveryReportService().recalculate_after_calibration(
            month, affected, operator=req.operator)
        return {"ok": True, "calibration": result, "recalculation": recalc}
    else:
        async_result = DeliveryReportService().recalculate_after_calibration_async(
            month, affected, operator=req.operator)
        return {"ok": True, "calibration": result, **async_result}


@router.post("/report/calibrations/{month}/revoke")
async def report_calibration_revoke(month: str, req: CalibrationRevokeRequest):
    """撤销校准（同步重校验）。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.calibration import (
        CalibrationService, CalibrationError)
    from bdms.modules.delivery_report.service import DeliveryReportService
    try:
        result = CalibrationService().revoke(
            month, req.sheet, req.row_index, req.column_name, req.operator)
    except CalibrationError as e:
        raise HTTPException(400, detail=str(e))
    recalc = DeliveryReportService().recalculate_after_calibration(
        month, [(req.sheet, req.row_index)], operator=req.operator)
    return {"ok": True, "calibration": result, "recalculation": recalc}


@router.get("/report/calibrations/{month}")
async def report_calibration_list(month: str, sheet: str = None,
                                  row_index: int = None, status: str = None):
    """查询校准记录（支持 sheet/row/status 过滤）。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.calibration import CalibrationService
    return CalibrationService().list_calibrations(
        month, sheet=sheet, row_index=row_index, status=status)


@router.get("/report/calibrations/{month}/overview")
async def report_calibration_overview(month: str):
    """校准总览/KPI。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.calibration import CalibrationService
    return CalibrationService().overview(month)


@router.get("/report/sheets/{month}")
async def report_sheets(month: str):
    """动态返回当月实际 Sheet 列表（补齐 15 个，供数据浏览下拉）。

    附加每个 Sheet 的待审核(pending)单元格数，前端据此在下拉中提示
    哪些 Sheet 有问题需处理，无需逐个点入。
    """
    month = normalize_month(month)
    conn = _db.get_connection()
    try:
        rows = conn.execute(
            "SELECT sheet, row_count FROM dr_sheet_meta "
            "WHERE month = ? ORDER BY rowid", (month,)
        ).fetchall()
        # 各 Sheet 待审核数（仅 status='pending'）
        try:
            pend_rows = conn.execute(
                "SELECT sheet, COUNT(*) AS c FROM dr_import_validation "
                "WHERE month = ? AND status = 'pending' GROUP BY sheet",
                (month,)
            ).fetchall()
            pending_map = {r["sheet"]: r["c"] for r in pend_rows}
        except Exception:
            pending_map = {}
    finally:
        conn.close()
    if not rows:
        raise HTTPException(404, f"{month} 无 Sheet 数据")
    return {"month": month,
            "sheets": [{"name": r["sheet"], "rows": r["row_count"],
                        "pending": pending_map.get(r["sheet"], 0)}
                       for r in rows]}


@router.get("/report/enum-options/{month}/{sheet}/{column}")
async def report_enum_options(month: str, sheet: str, column: str):
    """枚举列合法值（校准对话框下拉数据源，DESIGN-DETAIL §4.6）。

    仅对 ENUM_COLS 映射列返回非空 options；非映射列返回空数组，
    前端据此渲染 <input> 而非 <select>。
    """
    month = normalize_month(month)
    from bdms.modules.delivery_report.validator import get_enum_options
    options = get_enum_options(None, sheet, column)  # None → 默认生产库路径
    return {"month": month, "sheet": sheet, "column": column,
            "options": options}


@router.get("/report/calibration-ledger/{month}")
async def report_calibration_ledger(month: str, format: str = "json"):
    """校准台账（JSON 预览 / xlsx 导出）。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.calibration import CalibrationService
    rows = CalibrationService().ledger_rows(month)
    columns = ["月份", "Sheet", "行号", "列名", "原始值", "校准值",
               "操作人", "校准时间", "校准原因", "状态"]
    if format == "xlsx":
        import io
        import pandas as pd
        from fastapi.responses import Response
        buf = io.BytesIO()
        df = pd.DataFrame(rows, columns=columns)
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="校准台账")
        buf.seek(0)
        filename = f"校准台账_{month}.xlsx"
        return Response(
            content=buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    return {"month": month, "columns": columns, "rows": rows}


@router.get("/report/data/{month}/{sheet}")
async def report_data(month: str, sheet: str, page: int = 1, page_size: int = 50, search: str = ""):
    """获取某月某 Sheet 的数据（分页 + 搜索）。"""
    month = normalize_month(month)
    from bdms.modules.delivery_report.engine import DeliveryReportEngine
    from bdms.modules.delivery_report.calibration import CalibrationService
    engine = DeliveryReportEngine()
    raw = engine.load(month)
    if sheet not in raw:
        raise HTTPException(404, f"{month} 无 {sheet} 数据")
    # 统一走校准解析层（数据浏览展示校准后值，口径与导出一致）
    eff_all = CalibrationService().apply_overlays(month, raw)
    data = {k: v for k, v in eff_all.items()
            if not str(k).startswith("__")}
    df = data[sheet]
    
    # 搜索过滤（全字段模糊匹配）
    if search and search.strip():
        keyword = search.strip()
        mask = df.apply(
            lambda row: any(keyword.lower() in str(v).lower() for v in row.values),
            axis=1
        )
        df = df[mask]
    
    total = len(df)
    start = (page - 1) * page_size
    end = start + page_size
    page_df = df.iloc[start:end]
    # 暴露原始行号（0-based，定位校准单元格用；搜索过滤后 index 仍指向原始位置）
    page_rows = page_df.fillna("").to_dict(orient="records")
    for rec, idx in zip(page_rows, page_df.index):
        rec["row_index"] = int(idx)
    return {
        "month": month,
        "sheet": sheet,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
        "columns": list(page_df.columns) + ["row_index"],
        "rows": page_rows,
    }


# ========== 2. 确认收入 ==========

@router.get("/revenue/months")
async def revenue_months():
    """确收报表可用期间：扫描 revenue.db 的 budget_exec + 年度快照表（budget_exec_2024/2025）。"""
    import sqlite3
    from bdms.core.paths import DATA_DIR
    out = []
    conn = sqlite3.connect(DATA_DIR / "revenue.db")
    try:
        names = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        for table in ("budget_exec", "budget_exec_2024", "budget_exec_2025"):
            if table not in names:
                continue
            for (m,) in conn.execute(
                f"SELECT DISTINCT comparison_source FROM {table} "
                "WHERE comparison_source IS NOT NULL AND comparison_source != ''"):
                if m and str(m).isdigit() and len(str(m)) == 6:
                    out.append(str(m))
    finally:
        conn.close()
    return {"months": sorted(set(out), reverse=True)}


@router.get("/revenue/summary/{month}")
async def revenue_summary(month: str):
    month = normalize_month(month)
    from bdms.modules.revenue.summary_engine import SummaryEngine
    r = SummaryEngine().compute_summary(month)
    if "error" in r:
        raise HTTPException(400, r["error"])
    return r


@router.get("/revenue/export/{month}")
async def revenue_export(month: str):
    """导出确收汇总为 Excel。"""
    month = normalize_month(month)
    from bdms.modules.revenue.exporter import RevenueReportExporter, RevenueSummaryError
    try:
        path = RevenueReportExporter().export(month)
    except RevenueSummaryError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"导出失败: {e}")
    return FileResponse(path, filename=f"确收汇总_{month}.xlsx",
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

@router.post("/revenue/generate")
async def revenue_generate(req: GenerateRequest):
    """生成/读取确认收入（幂等，受 mode 控制）。"""
    from bdms.modules.revenue.service import RevenueService
    svc = RevenueService()
    try:
        return svc.generate(normalize_month(req.month), getattr(req, "mode", "auto") or "auto")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/revenue/import")
async def revenue_import(req: GenerateRequest):
    from bdms.modules.revenue.service import RevenueService
    try:
        return RevenueService().import_source(normalize_month(req.month))
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/revenue/compare/{month}")
async def revenue_compare(month: str, manual: Optional[str] = None):
    month = normalize_month(month)
    from pathlib import Path
    from bdms.core import paths
    from bdms.modules.revenue.summary_engine import SummaryEngine
    s = SummaryEngine()
    mine = s.compute_summary(month)
    if "error" in mine:
        raise HTTPException(400, mine["error"])
    manual_path = Path(manual) if manual else None
    if manual_path is None:
        # 在团队报告目录下查找该月的差异分析表
        mdir = paths.month_dir(month)
        if mdir.exists():
            hits = sorted(mdir.glob("*差异分析*.xlsx"))
            manual_path = hits[0] if hits else None
    if not manual_path or not Path(manual_path).exists():
        return {"mine": mine, "manual": None,
                "note": f"未找到 {month} 手工报表，仅返回本方计算"}
    manual = s.read_manual_summary(manual_path)
    mrows = {r.get("period"): r for r in manual.get("rows", []) if r.get("period")}
    compare = []
    for row in mine["rows"]:
        m = mrows.get(row["period"])
        in_scope = row["period"] <= month  # 同口径：手工报表月份及之前
        entry = {"period": row["period"], "categories": {}, "in_scope": in_scope}
        for cat, mkey in [("递延", "deferred"), ("新签", "new_sign"), ("合计", "total")]:
            op = row["categories"][cat]["plan"]
            oa = row["categories"][cat]["actual"]
            if m and in_scope:
                mp = (m[mkey]["plan"] or 0) * 10000
                ma = (m[mkey]["actual"] or 0) * 10000
                entry["categories"][cat] = {
                    "ours": {"plan": op, "actual": oa},
                    "manual": {"plan": mp, "actual": ma},
                    "match": abs(op - mp) < 1 and abs(oa - ma) < 1,
                }
            else:
                entry["categories"][cat] = {"ours": {"plan": op, "actual": oa}, "manual": None}
        compare.append(entry)
    ok = sum(1 for e in compare if e["in_scope"]
             for c in e["categories"].values() if c.get("match"))
    total = sum(1 for e in compare if e["in_scope"]
                for c in e["categories"].values() if c.get("manual") is not None)
    return {"mine": mine, "compare": compare, "matched": ok, "comparable": total,
            "all_match": ok == total and total > 0, "scope_month": month}


# ========== 3. 基础数据 ==========

@router.get("/master-data/types")
async def master_types():
    try:
        from bdms.modules.master_data.service import MasterDataService
        svc = MasterDataService()
        return {"types": svc.list_types()}
    except ImportError:
        raise HTTPException(503, "模块3（基础数据）尚未完成")


@router.get("/master-data/list/{data_type}")
async def master_list(data_type: str, include_disabled: bool = False):
    try:
        from bdms.modules.master_data.service import MasterDataService
        svc = MasterDataService()
        # 兼容不同命名：优先 list_items，回退 list_reference
        fn = getattr(svc, "list_items", None) or getattr(svc, "list_reference", None)
        if fn is None:
            raise HTTPException(500, "MasterDataService 缺少列表方法")
        try:
            items = fn(data_type, include_disabled=include_disabled)
        except TypeError:
            items = fn(data_type)
        return {"data_type": data_type, "items": items}
    except ImportError:
        raise HTTPException(503, "模块3（基础数据）尚未完成")


# ========== 4. 统计看板 ==========

@router.get("/dashboard/{month}")
async def dashboard(month: str, refresh: bool = False):
    try:
        from bdms.modules.dashboard.service import DashboardService
    except ImportError:
        raise HTTPException(503, "模块4（统计看板）尚未完成")
    svc = DashboardService()
    try:
        if refresh:
            svc.refresh_snapshot(month)
        return svc.get_dashboard(month)
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/dashboard/drill-down")
async def dashboard_drill(req: DriftQuery):
    try:
        from bdms.modules.dashboard.service import DashboardService
    except ImportError:
        raise HTTPException(503, "模块4（统计看板）尚未完成")
    try:
        return DashboardService().drill_down(req.month, req.dimension, req.value,
                                             sheet=req.sheet)
    except Exception as e:
        raise HTTPException(500, str(e))


# ========== 5. 系统设定 ==========

@router.get("/settings")
async def settings_get():
    try:
        from bdms.modules.settings.service import SettingsService
        return SettingsService().get_all()
    except ImportError:
        # 降级：直接用 core
        return _db.get_all_settings()


@router.post("/settings")
async def settings_set(req: SettingUpdate):
    try:
        from bdms.modules.settings.service import SettingsService
        return SettingsService().set(req.key, req.value)
    except ImportError:
        _db.upsert_settings({req.key: req.value})
        return {"ok": True, "key": req.key, "value": req.value}


# ========== 7. 确收分析报告（revenue_analysis）==========

class RARequest(BaseModel):
    period: str
    mode: str = "auto"


@router.get("/revenue-analysis/periods")
async def ra_periods():
    """已登记账期（倒序）。"""
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    try:
        return {"periods": RevenueAnalysisService().list_periods()}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/revenue-analysis/sources/{period}")
async def ra_sources(period: str):
    """源文件可用性（fail-closed：缺失返回 False，不伪造）。"""
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    resolved = normalize_month(period)
    try:
        svc = RevenueAnalysisService()
        detail = svc.engine.check_sources(resolved)
        # A3-HTTP：除 available 外回传依赖明细，前端据此精确提示卡点（如交付月报未编制）
        return {
            "period": resolved,
            "available": svc.sources_available(resolved),
            "has_budget": detail["has_budget"],
            "has_draft": detail["has_draft"],
            "has_delivery_report": detail["has_delivery_report"],
            "delivery_report_generated_at": detail["delivery_report_generated_at"],
        }
    except Exception as e:
        raise HTTPException(400, str(e))


@router.post("/revenue-analysis/generate")
async def ra_generate(req: RARequest):
    """生成/读取确收分析数据（异步）→ job_id，前端轮询进度。"""
    import threading
    from bdms.core import db as _db
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService

    period = normalize_month(req.period)
    mode = req.mode or "auto"
    if mode not in ("auto", "read", "regenerate"):
        raise HTTPException(400, f"未知模式: {mode}")

    conn = _db.get_connection()
    try:
        job_id = _db.create_job(conn, "revenue_analysis", period, mode)
        conn.commit()
    finally:
        conn.close()

    def _run():
        try:
            RevenueAnalysisService().generate_with_job(job_id, period, mode)
        except Exception as e:
            conn2 = _db.get_connection()
            try:
                _db.update_job_status(
                    conn2, job_id, "failed", 0, message=str(e)[:500])
                conn2.commit()
            finally:
                conn2.close()

    threading.Thread(target=_run, daemon=True).start()
    return {"job_id": job_id, "period": period, "mode": mode,
            "status": "running", "progress": 0, "message": "已提交，准备生成..."}


@router.get("/revenue-analysis/progress/{job_id}")
async def ra_progress(job_id: int):
    conn = _db.get_connection()
    try:
        row = conn.execute("SELECT * FROM job WHERE id = ?", (job_id,)).fetchone()
    finally:
        conn.close()
    if not row:
        return {"id": job_id, "status": "not_found"}
    d = dict(row)
    return {
        "id": d["id"], "status": d["status"], "progress": d["progress"],
        "message": d["message"], "step": None, "pct": d["progress"],
        "output_path": d.get("output_path"),
    }


@router.post("/revenue-analysis/export")
async def ra_export(req: RARequest):
    """导出 Excel（异步）→ job_id，完成时 output_path 带下载链接。"""
    import threading
    from bdms.core import db as _db
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService

    period = normalize_month(req.period)
    conn = _db.get_connection()
    try:
        job_id = _db.create_job(conn, "revenue_analysis", period, "export")
        conn.commit()
    finally:
        conn.close()

    def _run():
        try:
            RevenueAnalysisService().export_with_job(job_id, period)
        except Exception as e:
            conn2 = _db.get_connection()
            try:
                _db.update_job_status(
                    conn2, job_id, "failed", 0, message=str(e)[:500])
                conn2.commit()
            finally:
                conn2.close()

    threading.Thread(target=_run, daemon=True).start()
    return {"job_id": job_id, "period": period, "mode": "export",
            "status": "running", "progress": 0, "message": "已提交，准备导出..."}


@router.get("/revenue-analysis/download/{job_id}")
async def ra_download(job_id: int):
    """按 job_id 下载导出产物（只允许本模块产物）。"""
    conn = _db.get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM job WHERE id = ? AND module = 'revenue_analysis'",
            (job_id,),
        ).fetchone()
    finally:
        conn.close()
    if not row or not row["output_path"]:
        raise HTTPException(404, "产物不存在或任务未完成")
    path = Path(row["output_path"])
    if not path.is_file():
        raise HTTPException(404, f"文件已不存在: {path.name}")
    return FileResponse(
        path, filename=path.name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/revenue-analysis/summary/{period}")
async def ra_summary(period: str):
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    try:
        return RevenueAnalysisService().summary(normalize_month(period))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/revenue-analysis/trend/{period}")
async def ra_trend(period: str):
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    try:
        return {"period": normalize_month(period),
                "rows": RevenueAnalysisService().trend(normalize_month(period))}
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/revenue-analysis/attribution/{period}")
async def ra_attribution(period: str):
    """Q1 归因 + 待人工核实清单（含 D4 manual_review 冲突行）。"""
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    try:
        return RevenueAnalysisService().attribution(normalize_month(period))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/revenue-analysis/alerts/{period}")
async def ra_alerts(period: str):
    """Q4 预警清单。"""
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    try:
        return {"period": normalize_month(period),
                "alerts": RevenueAnalysisService().alerts(normalize_month(period))}
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/revenue-analysis/buckets/{period}")
async def ra_buckets(period: str):
    """Q2/Q3 分桶结果（预算填报/预算趋势 + 来源分布）。"""
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    try:
        return {"period": normalize_month(period),
                "buckets": RevenueAnalysisService().buckets(normalize_month(period))}
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/revenue-analysis/overview/{period}")
async def ra_overview(period: str):
    """P6 单页概览（DESIGN v1.1 §16.4）：主口径 fail-closed，增量模块降级不阻断。"""
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    p = normalize_month(period)
    try:
        return RevenueAnalysisService().overview(p)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/revenue-analysis/forecast/{period}")
async def ra_forecast(period: str):
    """P7 预测快照（DESIGN v1.1 §8.3）：双口径 + future 桶 + 实际 + 差距 + 风险清单。"""
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    try:
        return RevenueAnalysisService().forecast(normalize_month(period))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/revenue-analysis/annual-targets")
async def ra_annual_targets():
    """Q8 年度目标列表（人工维护）。"""
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    try:
        return {"targets": RevenueAnalysisService().annual_targets()}
    except Exception as e:
        raise HTTPException(500, str(e))

@router.get("/revenue-analysis/snapshots/{period}")
async def ra_snapshots(period: str):
    """Q6/Q7 台账时序快照（月度汇总记录 + 履约汇总记录）。"""
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    try:
        return RevenueAnalysisService().ledger_snapshot(normalize_month(period))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/revenue-analysis/snapshot-periods")
async def ra_snapshot_periods():
    """Q6 已登记台账快照的账期（缺月连续性检查）。"""
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    try:
        return {"periods": RevenueAnalysisService().snapshot_periods()}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/revenue-analysis/annual-targets")
async def ra_annual_targets_set(req: dict):
    """Q8 设置年度目标：{"year": 2026, "amount_wan": 23000.0}。"""
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    year = req.get("year")
    amount = req.get("amount_wan")
    if not isinstance(year, int) or not isinstance(amount, (int, float)):
        raise HTTPException(400, "year(int) 与 amount_wan(数字) 必填")
    try:
        return RevenueAnalysisService().set_annual_target(year, amount)
    except Exception as e:
        raise HTTPException(500, str(e))


# ========== 健康检查 ==========

@router.get("/health")
async def health():
    return {"status": "ok", "component": "bdms-web"}


# ========== 6. 实时动态确认收入预估（revenue_forecast Phase 4）==========

@router.post("/forecast/upload")
async def forecast_upload(
    file: UploadFile = File(...),
    period: Optional[str] = Form(default=None),
    year: int = Form(default=2026),
):
    """上传财报（multipart，异步解析）→ {job_id, period}。

    表单字段：file（.xlsx）、可选 period=YYYYMM（缺省由文件名推断）、year=2026。
    后台：保存文件 → parser.parse → engine.forecast → repository.save_result；
    失败 job=failed 且不切换 current。
    """
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    content = await file.read()
    try:
        return ForecastService().start_upload(
            content, filename=file.filename or "upload.xlsx",
            period=period, year=year,
        )
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/progress/{job_id}")
async def forecast_progress(job_id: int):
    from bdms.modules.revenue_forecast.service import ForecastService
    return ForecastService().get_progress(job_id)


@router.get("/forecast/periods")
async def forecast_periods():
    from bdms.modules.revenue_forecast.service import ForecastService
    return ForecastService().list_periods()


@router.get("/forecast/overview")
async def forecast_overview(period: Optional[str] = None):
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    try:
        return ForecastService().get_overview(period)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/monthly")
async def forecast_monthly(period: Optional[str] = None, basis: str = "locked"):
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    try:
        return ForecastService().get_monthly(period, basis=basis)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/lines")
async def forecast_lines(
    period: Optional[str] = None,
    category: Optional[str] = None,
    in_plan: Optional[bool] = None,
    page: int = 1,
    page_size: int = 20,
):
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    try:
        return ForecastService().get_lines(
            period, category=category, in_plan=in_plan,
            page=page, page_size=page_size,
        )
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/provider-status")
async def forecast_provider_status():
    from bdms.modules.revenue_forecast.providers import NotConfiguredProvider
    status = NotConfiguredProvider().get_status()
    return {"part_b": status.to_dict()}


@router.get("/forecast/export")
async def forecast_export(period: Optional[str] = None):
    """导出双口径预估 Excel（多 Sheet），文件名含 period。"""
    from bdms.modules.revenue_forecast.exporter import ForecastExporter
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    # period 缺省时取 current（与 overview/monthly 一致）
    svc = ForecastService()
    from bdms.core.paths import DB_PATH
    try:
        if period:
            resolved = _db.normalize_month(period)
        else:
            from bdms.modules.revenue_forecast.repository import ForecastRepository
            repo = ForecastRepository(DB_PATH)
            try:
                repo.ensure_schema()
                current = repo.get_current_period()
            finally:
                repo.close()
            if current is None:
                raise ForecastServiceError("未指定 period 且当前无生效账期")
            resolved = current["period"]
        from bdms.modules.revenue_forecast.repository import ForecastRepository as _FR
        _repo = _FR(DB_PATH)
        try:
            _repo.ensure_schema()
            if _repo.get_totals(resolved) is None:
                raise ForecastServiceError(
                    f"账期 {resolved} 不存在，请先上传财报")
        finally:
            _repo.close()
        path = ForecastExporter().export(resolved)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"导出失败: {e}")
    return FileResponse(
        path, filename=f"收入预估_{resolved}.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
