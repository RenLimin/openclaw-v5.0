# -*- coding: utf-8 -*-
"""repredict 不得在 asyncio 事件循环线程内跑 Playwright Sync 采集器（真实 HTTP）。

事故 2026-12-29 人工验收：POST /api/forecast/repredict 返回 400
  "It looks like you are using Playwright Sync API inside the asyncio loop."
根因：endpoint 是 async def，却在事件循环线程里同步调用 ForecastService.repredict()，
后者 in-process 跑 ones_collector.collect()（Playwright **Sync** API）。
修复：service 构造 + 调用整体 run_in_threadpool 下移到 worker 线程。

铁律：真实事件循环 + 真实 loopback HTTP（禁 TestClient/ASGITransport/同步上下文）——
该缺陷只在真实事件循环里复现。测试不真跑浏览器：注入 fake 模块替换 refresh_ones 为探针桩
（有 running loop 的线程抛 Playwright 同款错；worker 线程抛哨兵 WORKER_THREAD_OK）。
"""
from __future__ import annotations

import json
import os
import runpy
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import types
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
for _p in (str(_SRC), str(_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_FAKE_SRC = '''\
import asyncio


def refresh_ones(month):
    """探针桩：模拟 Playwright Sync API 的硬约束。"""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        raise RuntimeError("WORKER_THREAD_OK")
    raise RuntimeError(
        "It looks like you are using Playwright Sync API inside the asyncio loop.")
'''


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    work = tmp_path_factory.mktemp("repredict")
    db = str(work / "bdms.db")

    # 1) 注入 fake 模块到测试进程 sys.path
    fake = work / "bdms_fake_refresh.py"
    fake.write_text(_FAKE_SRC, encoding="utf-8")
    sys.path.insert(0, str(work))
    fake_mod = types.ModuleType("bdms_fake_refresh")
    fake_mod.__file__ = str(fake)
    exec(compile(_FAKE_SRC, str(fake), "exec"), fake_mod.__dict__)
    sys.modules["bdms_fake_refresh"] = fake_mod

    # 2) 建库 + 预置账期（在测试进程，供同进程 server 用）
    from bdms.modules.revenue_forecast.repository import ForecastRepository
    r = ForecastRepository(db)
    r.ensure_schema()
    r.conn.execute(
        "INSERT INTO forecast_period(period,forecast_year,source_file,is_current,"
        "locked_total,dynamic_total,actual_ytd,line_count,created_at) "
        "VALUES('202611',2026,'x',1,0,0,0,0,datetime('now'))")
    r.conn.commit(); r.close()
    # 替换 refresh_ones 为探针桩
    import bdms.modules.revenue_forecast.ones_refresh as _m
    _m.refresh_ones = fake_mod.refresh_ones

    # 3) 同进程 runpy 启动 uvicorn（真实事件循环 + 真实 loopback HTTP）
    port_sock = socket.socket(); port_sock.bind(("127.0.0.1", 0))
    port = port_sock.getsockname()[1]; port_sock.close()
    os.environ["BDMS_DB"] = db
    argv = sys.argv
    sys.argv = ["uvicorn", "bdms.web.main:app", "--host", "127.0.0.1",
                "--port", str(port), "--log-level", "warning"]
    t = threading.Thread(target=runpy.run_module,
                        args=("uvicorn",), kwargs={"run_name": "__main__"},
                        daemon=True)
    base = f"http://127.0.0.1:{port}"
    t.start()
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(base + "/api/health", timeout=1); break
            except Exception:
                time.sleep(0.2)
        else:
            pytest.fail("uvicorn 未就绪")
        yield base
    finally:
        sys.argv = argv


def _post(base, path, obj):
    req = urllib.request.Request(
        base + path, data=json.dumps(obj).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as x:
            return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_repredict_runs_collector_outside_event_loop(server):
    """采集阶段必须在 worker 线程（无 running loop）；不得在事件循环线程触发 Playwright 错。"""
    code, body = _post(server, "/api/forecast/repredict", {"period": "202611"})
    assert code == 400
    detail = body.get("detail") or body.get("error") or ""
    assert "WORKER_THREAD_OK" in detail, f"未进入 worker 线程，detail={detail}"
    assert "Playwright Sync API inside the asyncio loop" not in detail
