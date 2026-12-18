"""驾驶舱独立 FastAPI 子应用（M4）。

端点（全部只读；写动作 ack/escalate/suppress 一期不暴露 HTTP，留 CLI/后续）：
  GET /cockpit/                 （已停用）302 → 统一首页 /
  GET /cockpit/api/overview     九级分布 + 风险汇总
  GET /cockpit/api/kpis         受控指标注册表 + 最近期值
  GET /cockpit/api/risks        风险清单（level/status/rule/key/分页）
  GET /cockpit/api/health       健康探针
刻意独立：不改 bdms/web/main.py。
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.requests import Request as _Request

from bdms.core import db as _db
from . import queries as Q


class RiskActionIn(BaseModel):
    action: str
    operator: str
    reason: str = ""
    suppress_until: str | None = None


class MatureProductIn(BaseModel):
    product_name: str
    match_mode: str = "contains"
    year: int = 2026
    designated_by: str = "Rex"
    note: str = ""


class MatureRevokeIn(BaseModel):
    operator: str = "Rex"



def init_cockpit_schema(conn) -> None:
    """确保 cockpit 表存在（幂等 CREATE IF NOT EXISTS + registry 种子）。

    独立子应用由自身 lifespan 调用；并入主应用（单端口）时由主 lifespan 调用。
    """
    from bdms.modules.cockpit.schema import COCKPIT_SCHEMA
    from bdms.modules.cockpit.kpi_registry import seed_registry
    conn.executescript(COCKPIT_SCHEMA)
    seed_registry(conn)
    conn.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    conn = _db.get_connection()
    try:
        init_cockpit_schema(conn)
    finally:
        conn.close()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="交付经营驾驶舱", version="0.4.0", lifespan=lifespan)

    @app.get("/cockpit/api/health")
    def health():
        return {"ok": True}

    @app.get("/cockpit/api/overview")
    def overview(cutoff: str | None = None):
        conn = _db.get_connection()
        try:
            conn.row_factory = __import__("sqlite3").Row
            return Q.overview(conn, cutoff)
        finally:
            conn.close()

    @app.get("/cockpit/api/kpis")
    def kpis(cutoff: str | None = None):
        conn = _db.get_connection()
        try:
            conn.row_factory = __import__("sqlite3").Row
            return {"cutoff": cutoff or Q.latest_cutoff(conn),
                    "items": Q.kpi_board(conn, cutoff)}
        finally:
            conn.close()

    @app.get("/cockpit/api/risks")
    def risks(
        cutoff: str | None = None,
        level: str | None = Query(None, pattern="^(高|中)$"),
        status_filter: str | None = Query(None, alias="status"),
        rule_code: str | None = None,
        key_only: bool = False,
        end_user: str | None = None,
        state_code: int | None = Query(None, ge=1, le=9),
        limit: int = Query(100, ge=1, le=500),
        offset: int = Query(0, ge=0),
    ):
        conn = _db.get_connection()
        try:
            conn.row_factory = __import__("sqlite3").Row
            return Q.risk_list(conn, cutoff, level, status_filter, rule_code,
                               key_only, end_user, state_code, limit, offset)
        finally:
            conn.close()

    @app.get("/cockpit/api/key-account-candidates")
    def key_account_candidates(
        year: str = "2026",
        all_years: bool = False,
        cutoff: str | None = None,
        period: str = "202606",
    ):
        conn = _db.get_connection()
        try:
            conn.row_factory = __import__("sqlite3").Row
            return Q.key_account_candidates(
                conn, year=None if all_years else year,
                cutoff=cutoff, period=period, include_designated=True)
        finally:
            conn.close()

    @app.post("/cockpit/api/risks/{risk_key}/action")
    def risk_action(risk_key: str, body: RiskActionIn):
        from bdms.modules.cockpit import risk_engine as R
        conn = _db.get_connection()
        try:
            conn.row_factory = __import__("sqlite3").Row
            try:
                return R.take_action(
                    conn, risk_key, body.action, body.operator,
                    reason=body.reason, suppress_until=body.suppress_until)
            except KeyError:
                raise HTTPException(status_code=404, detail="风险不存在")
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
        finally:
            conn.close()

    @app.get("/cockpit/api/mature-products")
    def mature_products_list(year: int = 2026):
        from bdms.modules.cockpit.mature_products import list_mature_products
        conn = _db.get_connection()
        try:
            conn.row_factory = __import__("sqlite3").Row
            return {"year": year,
                    "items": list_mature_products(conn, year, include_revoked=True)}
        finally:
            conn.close()

    @app.post("/cockpit/api/mature-products")
    def mature_products_add(body: MatureProductIn):
        from bdms.modules.cockpit.mature_products import add_mature_product
        conn = _db.get_connection()
        try:
            conn.row_factory = __import__("sqlite3").Row
            try:
                r = add_mature_product(
                    conn, product_name=body.product_name,
                    match_mode=body.match_mode, year=body.year,
                    designated_by=body.designated_by, note=body.note)
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
            return {"ok": True, **r}
        finally:
            conn.close()

    @app.post("/cockpit/api/mature-products/{product_id}/revoke")
    def mature_products_revoke(product_id: int, body: MatureRevokeIn):
        from bdms.modules.cockpit.mature_products import revoke_mature_product
        conn = _db.get_connection()
        try:
            conn.row_factory = __import__("sqlite3").Row
            ok = revoke_mature_product(conn, product_id, body.operator)
            if not ok:
                raise HTTPException(status_code=404, detail="清单条目不存在或已撤销")
            return {"ok": True}
        finally:
            conn.close()

    @app.post("/cockpit/api/bclass/recompute")
    def bclass_recompute():
        """基于最新一期 ones 快照重算 K6/K7/K15（不重新采集；采集另行触发）。"""
        from bdms.modules.cockpit.bclass_runner import recompute_latest
        conn = _db.get_connection()
        try:
            conn.row_factory = __import__("sqlite3").Row
            try:
                return recompute_latest(conn)
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
        finally:
            conn.close()

    @app.post("/cockpit/api/pob/recut")
    def pob_recut(cutoff: str | None = None):
        """用最新周报 POB 明细，按 cutoff（默认今天）重算九级态并写新分区。

        周报未更新但日期推进时，把驾驶舱「截止日」与逾期态推进到当天（D6）。
        不重新采集、不篡改明细，只新增一个 cutoff 分区（幂等可重跑）。
        """
        from bdms.modules.cockpit.snapshot import recompute_pob_snapshot
        conn = _db.get_connection()
        try:
            conn.row_factory = __import__("sqlite3").Row
            try:
                return recompute_pob_snapshot(conn, target_cutoff=cutoff)
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
        finally:
            conn.close()

    # 旧版独立深色驾驶舱已并入统一框架首页 "/"（见 cockpit.html）。
    # 旧地址 302 到统一首页，避免书签死链并彻底停用旧 UI；数据接口 /cockpit/api/* 保留。
    @app.get("/cockpit/", include_in_schema=False)
    def page(request: _Request):
        return RedirectResponse(url="/", status_code=302)

    @app.get("/cockpit", include_in_schema=False)
    def page_slash(request: _Request):
        return RedirectResponse(url="/", status_code=302)

    return app


app = create_app()
