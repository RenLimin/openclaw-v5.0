"""revenue_forecast Phase 4 — service 编排 + /api/forecast/* 真实 HTTP 测试。

铁律（AGENTS.md 测试规范）：Web 功能验收必须用真实 HTTP。
本套件启动真实 uvicorn 子进程（BDMS_DB 指向 tmp 临时库），用 httpx 打本机端口，
禁用 FastAPI TestClient / ASGITransport。

覆盖：
  - POST /api/forecast/upload（真实财报 multipart）→ job_id，轮询 progress 到 done；
  - periods / overview / monthly / lines / provider-status 契约与黄金金额；
  - period 缺省由文件名推断；显式 period 与 year 表单字段；
  - 恒等式 issues 不阻断（真实财报 issues=0）；
  - 错误文件（非 xlsx）upload → job failed 且 current 不被破坏；
  - 未指定 period 且无 current → 400。

黄金锚点（元，DESIGN-DETAIL §9）：
  locked ≈ 1.384 亿、dynamic ≈ 1.710 亿、actual ≈ .945 亿、
  gap ≈ +.326 百万、pipeline ≈ .841 亿。
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import httpx
import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
for p in (str(_SRC), str(_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from bdms.core import db as _db  # noqa: E402

REAL_REPORT = Path(
    "/Users/bangcle/Bangcle Workspace/01. Management/2026/2026团队报告/202609/"
    "2026年计划确收&实际确收对比表202601-09-1017-差异分析.xlsx"
)
YI = 1e8


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _wait_up(url: str, timeout: float = 25) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=2)
            return True
        except Exception:
            time.sleep(0.3)
    return False


@pytest.fixture()
def server(tmp_path):
    """真实 uvicorn + 独立临时库；不污染 data/bdms.db。"""
    db_path = tmp_path / "forecast_api.db"
    _db.init_db(db_path)   # job 等公共表

    port = _free_port()
    env = dict(os.environ, BDMS_DB=str(db_path), PYTHONPATH=str(_SRC))
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bdms.web.main:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=str(_SRC), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        assert _wait_up(base + "/api/health"), "uvicorn 未在限时内启动"
        with httpx.Client(base_url=base, timeout=30) as client:
            yield client, db_path
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except Exception:
            proc.kill()


def _poll_done(client: httpx.Client, job_id: int, timeout: float = 60) -> dict:
    end = time.time() + timeout
    last = {}
    while time.time() < end:
        last = client.get(f"/api/forecast/progress/{job_id}").json()
        if last["status"] in ("done", "failed"):
            return last
        time.sleep(0.5)
    raise AssertionError(f"job {job_id} 超时未结束: {last}")


# ─────────────────────── 主路径：真实财报 upload→progress→读模型 ───────────────────────

@pytest.mark.skipif(not REAL_REPORT.is_file(), reason="真实财报 fixture 不存在")
def test_upload_real_report_full_flow(server):
    client, db_path = server
    content = REAL_REPORT.read_bytes()

    # period 缺省：文件名含 202601-09，正则取末尾 6 位 → 202609（若推断歧义则显式传）
    resp = client.post(
        "/api/forecast/upload",
        files={"file": (REAL_REPORT.name, content,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"period": "202609", "year": "2026"},
    )
    assert resp.status_code == 200, resp.text
    started = resp.json()
    assert started["period"] == "202609"
    job_id = started["job_id"]

    progress = _poll_done(client, job_id)
    assert progress["status"] == "done", progress
    assert progress["pct"] == 100
    assert progress["error"] is None

    # periods
    periods = client.get("/api/forecast/periods").json()
    assert periods["current"] == "202609"
    assert any(p["period"] == "202609" for p in periods["periods"])

    # overview —— 黄金金额（元）
    overview = client.get("/api/forecast/overview", params={"period": "202609"}).json()
    assert overview["locked"]["total"] == pytest.approx(1.384 * YI, rel=2e-3)
    assert overview["dynamic"]["total"] == pytest.approx(1.710 * YI, rel=2e-3)
    assert overview["actual"] == pytest.approx(0.945 * YI, rel=2e-3)
    assert overview["gap"] == pytest.approx(3.26e7, abs=1e7)  # +.326 亿
    assert overview["dynamic"]["pipeline"] == pytest.approx(0.841 * YI, rel=2e-3)
    # by_group：新签/递延
    assert set(overview["locked"]["by_group"]) == {"新签", "递延"}
    assert overview["locked"]["by_group"]["新签"] == pytest.approx(0.67 * YI, rel=3e-2)
    assert overview["dynamic"]["by_group"]["新签"] == pytest.approx(0.851 * YI, rel=3e-2)

    # monthly locked：12 月合计 ≈ locked total
    monthly_l = client.get(
        "/api/forecast/monthly", params={"period": "202609", "basis": "locked"}
    ).json()
    assert sorted(monthly_l["months"].keys()) == [f"{m:02d}" for m in range(1, 13)]
    assert sum(monthly_l["months"].values()) == pytest.approx(1.384 * YI, rel=2e-3)

    # monthly dynamic：DUE 12 月 + pipeline
    monthly_d = client.get(
        "/api/forecast/monthly", params={"period": "202609", "basis": "dynamic"}
    ).json()
    assert monthly_d["pipeline"] == pytest.approx(0.841 * YI, rel=2e-3)
    assert sum(monthly_d["months"].values()) + monthly_d["pipeline"] == pytest.approx(
        1.710 * YI, rel=2e-3)

    # lines 分页 + 过滤实际生效
    page1 = client.get(
        "/api/forecast/lines",
        params={"period": "202609", "page": 1, "page_size": 50},
    ).json()
    assert page1["total"] > 30000
    assert len(page1["items"]) == 50

    in_plan = client.get(
        "/api/forecast/lines",
        params={"period": "202609", "in_plan": "true", "page_size": 5},
    ).json()
    assert all(it["dyn_in_plan"] for it in in_plan["items"])
    assert in_plan["total"] < page1["total"]

    by_cat = client.get(
        "/api/forecast/lines",
        params={"period": "202609", "category": "DUE_2026", "page_size": 5},
    ).json()
    assert all(it["dyn_category"] == "DUE_2026" for it in by_cat["items"])

    # provider-status（2026-12-20 ONES 接入：有缓存 → ready；无缓存 → not_configured fail-closed）
    pstatus = client.get("/api/forecast/provider-status").json()
    assert pstatus["part_b"]["name"] == "ones"
    assert pstatus["part_b"]["status"] in ("ready", "not_configured")


@pytest.mark.skipif(not REAL_REPORT.is_file(), reason="真实财报 fixture 不存在")
def test_period_inferred_from_filename(server):
    """不传 period：用真实财报文件名（含 202609 段）推断。"""
    client, _ = server
    # 原始名中 202601-09 会被 6 位正则匹配为 202601（首个命中），
    # 因此这里用明确含 202609 的文件名验证推断机制本身。
    resp = client.post(
        "/api/forecast/upload",
        files={"file": ("收入预算执行对比表202609.xlsx", REAL_REPORT.read_bytes(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"year": "2026"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["period"] == "202609"
    progress = _poll_done(client, resp.json()["job_id"])
    assert progress["status"] == "done", progress


def test_bad_file_does_not_switch_current(server):
    """错误文件 upload → job failed 且 current 不被建立/破坏。"""
    client, _ = server

    # 初始无 current
    assert client.get("/api/forecast/periods").json()["current"] is None

    resp = client.post(
        "/api/forecast/upload",
        files={"file": ("bad.xlsx", b"this is not an xlsx file at all",
                        "application/octet-stream")},
        data={"period": "202609"},
    )
    assert resp.status_code == 200
    job_id = resp.json()["job_id"]

    progress = _poll_done(client, job_id)
    assert progress["status"] == "failed"
    assert progress["error"]

    # current 仍为空；overview 400
    assert client.get("/api/forecast/periods").json()["current"] is None
    ov = client.get("/api/forecast/overview", params={"period": "202609"})
    assert ov.status_code == 400


def test_missing_period_without_current_400(server):
    """无法确定 period（无表单字段 + 文件名无期间）且无 current → 400。"""
    client, _ = server
    resp = client.post(
        "/api/forecast/upload",
        files={"file": ("随便起的名字.xlsx", b"abc", "application/octet-stream")},
        data={"year": "2026"},
    )
    assert resp.status_code == 400
    assert "period" in resp.json()["error"] or "账期" in resp.json()["error"]


def test_invalid_basis_400(server):
    client, _ = server
    resp = client.get("/api/forecast/monthly", params={"basis": "bogus"})
    assert resp.status_code == 400


# ───────── 合并口径 API（DESIGN §11.6 v1.5，2026-12-24）─────────

@pytest.mark.skipif(not REAL_REPORT.is_file(), reason="真实财报 fixture 不存在")
def test_combined_api_endpoints(server):
    client, db_path = server
    content = REAL_REPORT.read_bytes()
    resp = client.post(
        "/api/forecast/upload",
        files={"file": (REAL_REPORT.name, content,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"period": "202609", "year": "2026"},
    )
    assert resp.status_code == 200
    job_id = resp.json()["job_id"]
    assert _poll_done(client, job_id)["status"] == "done"

    # 注入 supplement 行（走 repository 生产路径，模拟已落库）
    from bdms.modules.revenue_forecast.repository import ForecastRepository
    from bdms.modules.revenue_forecast.ones_supplement import SupplementLine
    repo = ForecastRepository(db_path)
    try:
        repo.ensure_schema()
        lines = [
            SupplementLine(period="202609", obligation_id="#S1",
                           bi_obligation_id="#S1", contract_no="SUP1",
                           contract_name="补充", product_code="P1",
                           category_group="新签", revenue_method="时段法",
                           dyn_category="DUE_2026", dyn_month=12,
                           amount=88888.0, confidence="high", basis="test",
                           human_review=None),
            SupplementLine(period="202609", obligation_id="#S2",
                           bi_obligation_id="#S2", contract_no="SUP2",
                           contract_name="补充2", product_code="P2",
                           category_group="新签", revenue_method="时段法",
                           dyn_category="IN_PIPELINE", dyn_month=None,
                           amount=12345.0, confidence="high", basis="test",
                           human_review="future_period"),
        ]
        repo.save_supplement_result("202609", lines)
    finally:
        repo.close()

    # 合并总览
    ov = client.get("/api/forecast/combined-overview",
                    params={"period": "202609"}).json()
    assert ov["supplement"]["due"] == pytest.approx(88888.0)
    assert ov["supplement"]["placeholder"] == pytest.approx(12345.0)
    base_due = ov["report"]["dynamic_due"]
    assert ov["combined"]["dynamic_due"] == pytest.approx(base_due + 88888.0)
    assert ov["combined"]["pipeline"] == pytest.approx(
        ov["report"]["pipeline"] + 12345.0)
    # adjust 口径（v1.7）：无调整行时为 0
    assert ov["adjust"]["line_count"] == 0
    assert ov["adjust"]["due"] == 0.0
    assert ov["adjust"]["canceled"] == 0.0
    assert ov["combined_adjusted"]["dynamic_due"] == pytest.approx(
        ov["combined"]["dynamic_due"])

    # 合并逐月：12 月 = 财报12月 + 88888
    m = client.get("/api/forecast/combined-monthly",
                   params={"period": "202609"}).json()
    r12 = client.get("/api/forecast/monthly",
                     params={"period": "202609", "basis": "dynamic"}).json()
    assert m["months"]["12"] == pytest.approx(r12["months"]["12"] + 88888.0)
    assert m["pipeline"] == pytest.approx(r12["pipeline"] + 12345.0)

    # supplement 明细（source 过滤）
    sup = client.get("/api/forecast/supplement-lines",
                     params={"period": "202609"}).json()
    assert sup["total"] == 2
    codes = {it["product_code"] for it in sup["items"]}
    assert codes == {"P1", "P2"}

    # 财报明细不受 supplement 污染（默认 source=report）
    rep = client.get("/api/forecast/lines",
                     params={"period": "202609", "page_size": 50}).json()
    assert all(it["obligation_id"] not in ("#S1", "#S2")
               for it in rep["items"])

    # supplement-lines 拒绝非法 source
    bad = client.get("/api/forecast/supplement-lines",
                     params={"period": "202609", "source": "bogus"})
    assert bad.status_code == 400

    # ones_adjust 查询（当前 0 行 → 空列表，契约可用）
    adj = client.get("/api/forecast/supplement-lines",
                     params={"period": "202609", "source": "ones_adjust"})
    assert adj.status_code == 200
    assert adj.json()["total"] == 0

    # 合并导出
    ex = client.get("/api/forecast/combined-export",
                    params={"period": "202609"})
    assert ex.status_code == 200
    assert len(ex.content) > 5000


# ───────── ④ 穿透明细端点（#4 补交，2026-12-26）─────────

@pytest.mark.skipif(not REAL_REPORT.is_file(), reason="真实财报 fixture 不存在")
def test_expect_adj_detail_endpoint(server):
    """GET /api/forecast/expect-adj-detail 可用，且净效应口径 = −跨年移出 + 年内重排 + 提前调入。"""
    client, db_path = server
    content = REAL_REPORT.read_bytes()
    resp = client.post(
        "/api/forecast/upload",
        files={"file": (REAL_REPORT.name, content,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"period": "202609", "year": "2026"},
    )
    assert resp.status_code == 200
    assert _poll_done(client, resp.json()["job_id"])["status"] == "done"

    # 注入 ones_adjust 行（生产路径）：跨年移出 + 提前调入
    from bdms.modules.revenue_forecast.repository import ForecastRepository
    repo = ForecastRepository(db_path)
    try:
        repo.ensure_schema()
        repo.conn.executemany(
            """INSERT INTO forecast_line
               (period, obligation_id, contract_no, category_group, revenue_method,
                locked_year, actual_ytd, dyn_category, amount_future, dyn_in_plan,
                dyn_counted, source, dyn_month, human_review, confidence, archive_month)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            [
                ("202609", "#A1", "C1", "新签", "时点法", 0.0, 0.0,
                 "IN_PIPELINE", 50000.0, 1, 50000.0, "ones_adjust", None,
                 "adjust_cross_year:2027-01-01", "med", "202609"),
                ("202609", "#A2", "C2", "新签", "时点法", 0.0, 0.0,
                 "DUE_2026", 0.0, 1, 30000.0, "ones_adjust", 12,
                 "adjust_early:2026-12-31", "med", "202609"),
            ])
        repo.conn.commit()
    finally:
        repo.close()

    r = client.get("/api/forecast/expect-adj-detail", params={"period": "202609"})
    assert r.status_code == 200
    d = r.json()
    assert d["row_count"] == 2
    assert d["cross_year_moved_out"] == pytest.approx(50000.0)
    assert d["early_brought_in"] == pytest.approx(30000.0)
    assert d["total"] == pytest.approx(-50000.0 + 0.0 + 30000.0)
    assert d["month_rearrange_net"] == pytest.approx(0.0)
    # 契约与 ②③ 一致：显式 period 直接归一化（不校验存在性），返回空明细
    empty = client.get("/api/forecast/expect-adj-detail",
                       params={"period": "199901"})
    assert empty.status_code == 200
    assert empty.json()["row_count"] == 0
    assert empty.json()["total"] == 0.0
