"""BDMS Web API 路由。

按模块分组（2026-12-18 组件精简后）：
  /api/revenue/*        确认收入
  /api/master-data/*    基础数据
  /api/settings/*       系统设定
  /api/revenue-analysis/*  确收分析
  /api/forecast/*       收入预估
"""

from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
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


@router.get("/revenue/compare-trend/{month}")
async def revenue_compare_trend(month: str):
    """对比分析：财报数据环比（MoM）/同比（YoY）。

    基于 SummaryEngine.compute_summary（28 期落盘财报）跨期计算：
    - mom: 本期 vs 上期（202611 → 202610）
    - yoy: 本期 vs 去年同期（202611 → 202511）
    纯计算，无手工报表参与。
    """
    month = normalize_month(month)
    from bdms.modules.revenue.summary_engine import SummaryEngine
    from bdms.modules.revenue.trend_compare import compare
    s = SummaryEngine()
    out = compare(month, summary_fn=s.compute_summary)
    return out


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
        # 2026-12-18 精简：移除已下线的交付月报依赖；只回预算表/底稿可用性。
        return {
            "period": resolved,
            "available": svc.sources_available(resolved),
            "has_budget": detail["has_budget"],
            "has_draft": detail["has_draft"],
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


@router.post("/forecast/repredict")
async def forecast_repredict(request: Request, payload: dict = None):
    """预测 / 重新预测：用已落盘财报 + 最新 ONES 全量重跑补充与调整覆盖层。

    本机限制：写操作仅允许 127.0.0.1（owner 2026-12-24：变更仅本机）。
    """
    client = request.client.host if request.client else None
    if client not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "变更仅允许本机（127.0.0.1）操作")
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    period = (payload or {}).get("period")
    from starlette.concurrency import run_in_threadpool

    def _run():
        # 整个 service 构造 + repredict 放 worker 线程：
        # repredict 会 in-process 跑 ONES 采集器（Playwright **Sync** API），
        # 在 asyncio 事件循环线程里直接调用必抛
        # "Playwright Sync API inside the asyncio loop"（真实 HTTP 复现，
        # TestClient/同步上下文测不到）。ForecastService 无线程间共享状态、
        # 连接按 thread-local 各自创建，可安全下移到线程池。
        return ForecastService().repredict(period)

    try:
        return await run_in_threadpool(_run)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/verdicts")
async def forecast_verdicts(period: Optional[str] = None, source: Optional[str] = None):
    """人工裁决列表（只读）。join forecast_line 带金额/合同/置信度，供页面行级展示。"""
    from bdms.modules.revenue_forecast.service import ForecastService, ForecastServiceError
    try:
        return ForecastService().list_verdicts(period, source)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/verdict-summary")
async def forecast_verdict_summary(period: Optional[str] = None, source: Optional[str] = None):
    """裁决结论分布 + 时效告警（只读）。"""
    from bdms.modules.revenue_forecast.service import ForecastService, ForecastServiceError
    try:
        return ForecastService().verdict_summary(period, source)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/notes")
async def forecast_notes(period: Optional[str] = None, source: Optional[str] = None):
    """读明细备注（只读，不限本机）。"""
    from bdms.modules.revenue_forecast.service import ForecastService, ForecastServiceError
    try:
        return ForecastService().list_notes(period, source)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.post("/forecast/verdicts")
async def forecast_verdict_save(request: Request, payload: dict):
    """保存人工裁决（写操作，仅本机）。
    payload: {period, source, obligation_id, verdict, review_date, reviewer, note}
    verdict ∈ 确认计入本年/剔除本年/转人工再核/待议；counted 由 verdict 推导。
    """
    client = request.client.host if request.client else None
    if client not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "变更仅允许本机（127.0.0.1）操作")
    from bdms.modules.revenue_forecast.service import ForecastService, ForecastServiceError
    verdict = (payload.get("verdict") or "").strip()
    if verdict not in ForecastService.VERDICT_ENUM:
        raise HTTPException(400, f"verdict 必须 ∈ {ForecastService.VERDICT_ENUM}")
    try:
        from bdms.core.change_log import log_change
        log_change("verdict", f"{payload.get('period')}/{payload.get('obligation_id')}",
                   "update", reason="人工裁决保存（页面/API）",
                   actor="user", detail={"verdict": verdict,
                                         "review_date": payload.get("review_date"),
                                         "reviewer": payload.get("reviewer")})
        return ForecastService().upsert_verdict(
            payload.get("period"), payload.get("source", "ones_adjust"),
            payload.get("obligation_id"), verdict,
            review_date=(payload.get("review_date") or "").strip(),
            reviewer=(payload.get("reviewer") or "").strip(),
            note=(payload.get("note") or "").strip())
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/pipeline-detail")
async def forecast_pipeline_detail(
    period: Optional[str] = None,
    source: str = "report",
    page: int = 1,
    page_size: int = 20,
    kw: str = "",
    decision: Optional[str] = None,
):
    """未排定 Pipeline 合同级明细分页（含自动/人工置信度、决策、备注、分桶守恒）。"""
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    try:
        return ForecastService().get_pipeline_detail(
            period, source=source, page=page, page_size=page_size,
            kw=kw, decision=decision)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.post("/forecast/pipeline-decision")
async def forecast_pipeline_decision_save(request: Request, payload: dict):
    """保存 Pipeline 人工排月/留待/剔除决策（写操作，仅本机）。

    payload: {period, obligation_id, decision, scheduled_month?, confidence?,
              source?, reviewer, review_date, note}
    decision ∈ scheduled | keep_pipeline | excluded；scheduled 必带 1..12 月。
    """
    client = request.client.host if request.client else None
    if client not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "变更仅允许本机（127.0.0.1）操作")
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    decision = (payload.get("decision") or "").strip()
    if decision not in ("scheduled", "keep_pipeline", "excluded"):
        raise HTTPException(400, "decision 必须 ∈ scheduled/keep_pipeline/excluded")
    try:
        from bdms.core.change_log import log_change
        log_change(
            "pipeline_decision",
            f"{payload.get('period')}/{payload.get('obligation_id')}",
            "update", reason="人工 Pipeline 排月/审核（页面/API）",
            actor="user",
            detail={"decision": decision,
                    "scheduled_month": payload.get("scheduled_month"),
                    "confidence": payload.get("confidence"),
                    "review_date": payload.get("review_date"),
                    "reviewer": payload.get("reviewer")})
        sm = payload.get("scheduled_month")
        return ForecastService().save_pipeline_decision(
            payload.get("period"), payload.get("obligation_id"), decision,
            scheduled_month=int(sm) if sm is not None and sm != "" else None,
            source=payload.get("source") or "report",
            confidence=payload.get("confidence"),
            reviewer=(payload.get("reviewer") or "").strip(),
            review_date=(payload.get("review_date") or "").strip(),
            note=(payload.get("note") or "").strip())
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.post("/forecast/notes")
async def forecast_note_save(request: Request, payload: dict):
    """保存明细备注（写操作，仅本机）。payload: {period, source, obligation_id, note}"""
    client = request.client.host if request.client else None
    if client not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "变更仅允许本机（127.0.0.1）操作")
    from bdms.modules.revenue_forecast.service import ForecastService, ForecastServiceError
    try:
        return ForecastService().upsert_note(
            payload.get("period"), payload.get("source", "report"),
            payload.get("obligation_id"), payload.get("note", ""))
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.post("/forecast/ai-suggest")
async def forecast_ai_suggest(request: Request, payload: dict):
    """AI 建议（写操作，仅本机）：对单行明细生成重排/移出/终止建议，只建议不自动应用。"""
    client = request.client.host if request.client else None
    if client not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "变更仅允许本机（127.0.0.1）操作")
    from bdms.modules.revenue_forecast.service import ForecastService, ForecastServiceError
    try:
        return ForecastService().ai_suggest(
            payload.get("period"), payload.get("source", "report"),
            payload.get("obligation_id"), payload.get("question", ""))
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.post("/forecast/ai-apply")
async def forecast_ai_apply(request: Request, payload: dict):
    """采纳/忽略 AI 建议（写操作，仅本机）。payload: {period, source, obligation_id, accept}"""
    client = request.client.host if request.client else None
    if client not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "变更仅允许本机（127.0.0.1）操作")
    from bdms.modules.revenue_forecast.service import ForecastService, ForecastServiceError
    try:
        return ForecastService().apply_suggestion(
            payload.get("period"), payload.get("source", "report"),
            payload.get("obligation_id"), bool(payload.get("accept")))
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.post("/forecast/ai-chat")
async def forecast_ai_chat(request: Request, payload: dict):
    """BDMS 内置 AI 对话（答疑，只读；变更类操作仅本机）。

    规则引擎答疑：基于该账期已落盘数据回答口径/调整/明细类问题。
    如需模型推理可在此接入 model-scheduling（当前先规则引擎，可审计）。
    """
    from bdms.modules.revenue_forecast.service import ForecastService, ForecastServiceError
    try:
        return ForecastService().ai_chat(
            payload.get("period"), payload.get("question", ""))
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/fivepart")
async def forecast_fivepart(period: Optional[str] = None):
    """五段式确认收入预算总览（①财报已确收 ②财报预计确收 ③已确收调整 ④预计确收调整 ⑤ONES预计确收）。"""
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    try:
        return ForecastService().get_fivepart_overview(period)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/expect-detail")
async def forecast_expect_detail(period: Optional[str] = None):
    """②财报预计确收穿透明细（预算执行表合同级原始行，同源可查）。"""
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    try:
        return ForecastService().get_expect_detail(period)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/actual-adj-detail")
async def forecast_actual_adj_detail(period: Optional[str] = None):
    """③ONES调整-已确收 穿透（财报 AR 终止/消失明细为主，全自动）。"""
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    try:
        return ForecastService().get_actual_adj_detail(period)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/expect-adj-detail")
async def forecast_expect_adj_detail(period: Optional[str] = None):
    """④ONES调整-预计确收 穿透明细（ones_adjust 逐行：跨年移出/年内重排/提前调入）。"""
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    try:
        return ForecastService().get_expect_adj_detail(period)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/combined-overview")
async def forecast_combined_overview(period: Optional[str] = None):
    """合并预算总览（财报 report + ONES ones_supplement）。"""
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    try:
        return ForecastService().get_combined_overview(period)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/combined-monthly")
async def forecast_combined_monthly(period: Optional[str] = None):
    """合并动态逐月（财报 DUE + ONES 补充 DUE + 合并 pipeline）。"""
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    try:
        return ForecastService().get_combined_monthly(period)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/recognition-rules")
async def forecast_recognition_rules(
    period: Optional[str] = None,
    only_flagged: bool = False,
    page: int = 1,
    page_size: int = 50,
):
    """确收公式实例穿透（§2）：时点法/时段法公式、派生应确认、与财报 AD 差异。"""
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    try:
        return ForecastService().get_recognition_rules(
            period, only_flagged=only_flagged, page=page, page_size=page_size)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/supplement-lines")
async def forecast_supplement_lines(
    period: Optional[str] = None,
    source: str = "ones_supplement",
    page: int = 1,
    page_size: int = 100,
):
    """ONES 补充/调整明细（source 过滤：ones_supplement / ones_adjust，分页）。"""
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    if source not in ("ones_supplement", "ones_adjust"):
        raise HTTPException(400, "source 仅支持 ones_supplement / ones_adjust")
    try:
        period_resolved = ForecastService()._require_period(period)
        return ForecastService().get_lines(
            period_resolved, source=source,
            page=page, page_size=page_size)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))


@router.get("/forecast/combined-export")
async def forecast_combined_export(period: Optional[str] = None):
    """导出合并确认收入预算 Excel（4 sheet：汇总/逐月/ONES明细/人工红冲）。"""
    from bdms.modules.revenue_forecast.service import (
        ForecastService, ForecastServiceError,
    )
    from bdms.modules.revenue_forecast.combined_exporter import CombinedBudgetExporter
    from bdms.core.paths import DB_PATH
    from bdms.modules.revenue_forecast.repository import ForecastRepository
    try:
        if period:
            resolved = _db.normalize_month(period)
        else:
            repo = ForecastRepository(DB_PATH)
            try:
                repo.ensure_schema()
                current = repo.get_current_period()
            finally:
                repo.close()
            if current is None:
                raise ForecastServiceError("未指定 period 且当前无生效账期")
            resolved = current["period"]
        repo = ForecastRepository(DB_PATH)
        try:
            repo.ensure_schema()
            if repo.get_totals(resolved) is None:
                raise ForecastServiceError(
                    f"账期 {resolved} 不存在，请先上传财报")
        finally:
            repo.close()
        path = CombinedBudgetExporter(DB_PATH).export(resolved)
    except ForecastServiceError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"合并导出失败: {e}")
    return FileResponse(
        path, filename=f"确认收入预算_{resolved}_财报+ONES.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/forecast/provider-status")
async def forecast_provider_status():
    from bdms.modules.revenue_forecast.providers.ones_provider import OnesProvider
    status = OnesProvider().get_status()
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
