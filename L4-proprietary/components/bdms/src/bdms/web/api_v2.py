# 🔒 NO_TOKEN — 纯代码，零 AI 依赖
"""BDMS Web API v2.1 — 新模块路由（project / profit / integration / dashboard-v2）。

对齐各模块 DESIGN-DETAIL 的 Web API 定义。
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from bdms.core import db as _db
from bdms.core.db import get_connection
from bdms.modules.base import BDMSBaseError, NotFoundError, ValidationError

router = APIRouter(prefix="/api/v2")






def _svc_integration(db_path=None):
    from bdms.modules.integration import IntegrationService
    return IntegrationService(db_path=db_path)




# ============================================================
# 数据集成
# ============================================================

@router.get("/integration/connectors")
async def integration_connectors():
    svc = _svc_integration()
    return {"connectors": svc.list_connectors()}


@router.get("/integration/connectors/{name}/status")
async def integration_connector_status(name: str):
    svc = _svc_integration()
    try:
        return svc.get_connector_status(name)
    except KeyError:
        raise HTTPException(404, f"未知连接器: {name}")


@router.post("/integration/sync/{connector_name}")
async def integration_sync(connector_name: str, body: dict = None):
    svc = _svc_integration()
    body = body or {}
    try:
        return svc.sync(connector_name, **body)
    except KeyError:
        raise HTTPException(404, f"未知连接器: {connector_name}")
    except Exception as e:
        raise HTTPException(400, str(e))


@router.get("/integration/history")
async def integration_history(
    connector_name: Optional[str] = None,
    limit: int = 20,
):
    svc = _svc_integration()
    return {"history": svc.get_sync_history(connector_name, limit=limit)}


