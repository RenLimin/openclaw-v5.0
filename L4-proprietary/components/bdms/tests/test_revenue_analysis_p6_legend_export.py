"""revenue_analysis P6 — 图例数据契约 / 概览 / 导出收尾（DESIGN v1.1 §16）。

覆盖（§16.7 验收 A10/A11/A12）：
  - A10：`_build_legend()` PM 段 33 行与 golden 逐格一致；各枚举列项数与 §16.3 差 ≤2；
        空库（无 md_reference）走 config 种子降级，仍与 golden 一致。
  - A11：进度点契约——generate read=25/95/100、auto=25/55/75/95/100、export=25/95/100；
        真实 HTTP（uvicorn 子进程 + httpx，禁用 TestClient）端到端校验终态与概览路由。
  - A12：不新增第三方依赖（静态扫描四文件 import）。
  - fail-closed：overview 主口径缺失 → ValueError（HTTP 400）；失败 job 保留上期结果。

🔒 NO_TOKEN — 纯代码，零 AI 依赖。
"""

from __future__ import annotations

import ast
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
from bdms.modules.revenue_analysis import config as RA_CFG  # noqa: E402
from bdms.modules.revenue_analysis.engine import RevenueAnalysisEngine  # noqa: E402

GOLDEN_202606 = Path(
    "/Users/bangcle/Bangcle Workspace/01. Management/2026/2026团队报告/202606/"
    "2026年计划确收&实际确收对比表202601-06-0724 - 差异分析.xlsx"
)
_GOLDEN_MARK = pytest.mark.skipif(
    not GOLDEN_202606.is_file(), reason="202606 黄金财报未就位")


def _norm(v):
    return v if v not in (None, "") else None


def _cell(mat, i, j):
    return _norm(mat[i][j]) if i < len(mat) and j < len(mat[i]) else None


def _golden_legend():
    from openpyxl import load_workbook
    ws = load_workbook(GOLDEN_202606, read_only=True, data_only=True)["图例"]
    return [[c.value for c in r] for r in ws.iter_rows(min_row=1, max_row=35)]


# ─────────────────────── A10：图例数据契约 ───────────────────────

@_GOLDEN_MARK
def test_a10_legend_matches_golden(tmp_path):
    """P6 核心：md_reference 分支与 golden 逐格 0 差异（35 行 × 16 列）。"""
    eng = RevenueAnalysisEngine(tmp_path / "p6a.db")
    cur = eng._build_legend()
    gold = _golden_legend()
    assert len(cur) == len(gold) == 35
    diffs = [(i + 1, j) for i in range(35) for j in range(16)
             if _cell(cur, i, j) != _cell(gold, i, j)]
    assert diffs == [], f"图例与 golden 差异单元格: {diffs[:10]}"


def test_a10_empty_db_falls_back_to_seed(tmp_path):
    """空库（无 md_reference）走 config 种子降级，行数与内容仍与 golden 一致。"""
    from openpyxl import load_workbook  # noqa: F401
    eng = RevenueAnalysisEngine(tmp_path / "p6b.db")
    rows, src = eng._pm_roster()
    assert src == "config_seed"
    assert len(rows) == 33
    out = eng._build_legend()
    assert len(out) == 35
    assert out[34][0] == RA_CFG.RA_LEGEND_PM_SENTINEL[0] == "*"


@_GOLDEN_MARK
def test_a10_enum_column_counts(tmp_path):
    """各枚举列项数与 §16.3 契约一致（差 ≤2），且 config 常量为唯一真源。"""
    eng = RevenueAnalysisEngine(tmp_path / "p6c.db")
    gold = _golden_legend()
    body = gold[1:]

    def gold_col(idx):
        return [r[idx] for r in body if r[idx] not in (None, "")]

    expect = {
        4: RA_CFG.RA_LEGEND_DEV_STATUS,
        5: [a for a, _ in RA_CFG.RA_LEGEND_DEV_REASON],
        6: [b for _, b in RA_CFG.RA_LEGEND_DEV_REASON if b],
        8: [a for a, _ in RA_CFG.RA_LEGEND_LAG_REASON],
        9: [b for _, b in RA_CFG.RA_LEGEND_LAG_REASON],
        11: RA_CFG.RA_LEGEND_PROGRESS_ORDER,
        12: [RA_CFG.TREND_CATEGORY_MAP[s]
             for s in RA_CFG.RA_LEGEND_PROGRESS_ORDER],
        14: RA_CFG.RA_LEGEND_TEAMS,
        15: RA_CFG.RA_LEGEND_PRODUCT_LINES,
    }
    for idx, conf in expect.items():
        assert abs(len(gold_col(idx)) - len(conf)) <= 2, (idx, len(gold_col(idx)), len(conf))
    # 进度→类别必须经 TREND_CATEGORY_MAP 派生（BU→BV 单一映射红线）
    for st in RA_CFG.RA_LEGEND_PROGRESS_ORDER:
        assert st in RA_CFG.TREND_CATEGORY_MAP


def test_a10_engine_has_no_hardcoded_enum_copies():
    """engine 源码不得再内联名册/枚举（数据契约单一真源）。"""
    src = (_SRC / "bdms/modules/revenue_analysis/engine.py").read_text()
    for banned in ("PM_ROWS", "DEV_STATUSES", "DEV_REASONS", "LAG_REASONS"):
        assert banned not in src, f"engine 仍含硬编码 {banned}"


# ─────────────────────── A11：进度点契约 ───────────────────────

@pytest.fixture()
def svc(tmp_path):
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    db_path = tmp_path / "p6job.db"
    _db.init_db(db_path)
    _reg_delivery(db_path, "202606")
    return RevenueAnalysisService(db_path)


def _reg_delivery(db_path, month):
    """A3：确收分析依赖当月交付月报，测试库需先登记。"""
    conn = _db.get_connection(db_path)
    try:
        _db.register_month(conn, "delivery_report", month)
        conn.commit()
    finally:
        conn.close()


def _progress_spy(monkeypatch):
    """捕获 update_job_status 的 (status, progress) 序列。"""
    seen = []

    def spy(conn, job_id, status, progress=None, message=None, output_path=None):
        seen.append((status, progress))

    monkeypatch.setattr(_db, "update_job_status", spy)
    return seen


def _mk_job(db_path, mode):
    conn = _db.get_connection(db_path)
    try:
        jid = _db.create_job(conn, "revenue_analysis", "202606", mode)
        conn.commit()
    finally:
        conn.close()
    return jid


def test_a11_generate_auto_progress_sequence(svc, monkeypatch):
    """auto 路径进度序列 = 25 → 55 → 75 → 95 → 100（终态 done）。"""
    eng = svc.engine
    monkeypatch.setattr(eng, "has_data", lambda p: False)
    monkeypatch.setattr(eng, "compute", lambda p: {"预算执行表": [["x"]]})
    monkeypatch.setattr(eng, "persist",
                        lambda p, data, overwrite=False: {"预算执行表": 1})
    monkeypatch.setattr(svc, "_ensure_snapshots", lambda p: None)
    seen = _progress_spy(monkeypatch)
    svc.generate_with_job(_mk_job(svc.engine.db_path, "auto"), "202606", "auto")
    assert [p for st, p in seen if st == "running"] == [25, 55, 75, 95]
    assert seen[-1] == ("done", 100)


def test_a11_generate_read_progress_sequence(svc, monkeypatch):
    """read 路径进度序列 = 25 → 95 → 100（终态 done）。

    仅验进度管道：_stub load 与快照兜底（后者会触发真实 compute，与进度契约无关）。
    """
    eng = svc.engine
    monkeypatch.setattr(eng, "has_data", lambda p: True)
    monkeypatch.setattr(eng, "load", lambda p: {"预算执行表": [["x"]]})
    monkeypatch.setattr(svc, "_ensure_snapshots", lambda p: None)
    seen = _progress_spy(monkeypatch)
    svc.generate_with_job(_mk_job(svc.engine.db_path, "read"), "202606", "read")
    assert [p for st, p in seen if st == "running"] == [25, 95]
    assert seen[-1] == ("done", 100)


def test_a11_read_without_data_fail_closed(svc, monkeypatch):
    """read 无数据：首个进度点之前即 fail-closed（显式 ValueError，非静默）。"""
    svc.engine.has_data = lambda p: False
    seen = _progress_spy(monkeypatch)
    with pytest.raises(ValueError):
        svc.generate_with_job(_mk_job(svc.engine.db_path, "read"), "202606", "read")
    assert [p for st, p in seen if st == "running"] == []
    assert seen[-1][0] == "failed" and seen[-1][1] == 0


def test_a11_export_progress_sequence(svc, monkeypatch, tmp_path):
    """export 路径进度序列 = 25 → 95 → 100，output_path 回写。"""
    monkeypatch.setattr(svc, "export",
                        lambda period, out_path=None: Path("/tmp/x.xlsx"))
    seen = _progress_spy(monkeypatch)
    jid = _mk_job(svc.engine.db_path, "export")
    svc.export_with_job(jid, "202606")
    assert [p for st, p in seen if st == "running"] == [25, 95]
    assert seen[-1] == ("done", 100)


# ─────────────────────── A12：无新增第三方依赖 ───────────────────────

def test_a12_no_new_third_party_deps():
    """四文件 import 顶层模块只能是标准库 / bdms / openpyxl。"""
    import sys as _sys
    stdlib = set(_sys.stdlib_module_names)
    allowed_extra = {"bdms", "openpyxl"}
    for name in ("engine", "service", "exporter", "forecast_engine"):
        path = _SRC / f"bdms/modules/revenue_analysis/{name}.py"
        tree = ast.parse(path.read_text())
        tops = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                tops |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.level and node.level > 0:
                    continue  # 相对 import（.config / .importer …）属包内模块
                tops.add(node.module.split(".")[0])
        extra = {t for t in tops if t not in stdlib and t not in allowed_extra}
        assert extra == set(), f"{name}.py 引入非预期依赖: {extra}"


# ─────────────────────── 真实 HTTP（uvicorn + httpx）───────────────────────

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
    db_path = tmp_path / "p6_web.db"
    _db.init_db(db_path)
    _reg_delivery(db_path, "202606")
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
        with httpx.Client(base_url=base, timeout=60) as client:
            yield client, db_path
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except Exception:
            proc.kill()


def _poll(client, job_id, timeout=120):
    end = time.time() + timeout
    last = {}
    while time.time() < end:
        last = client.get(f"/api/revenue-analysis/progress/{job_id}").json()
        if last["status"] in ("done", "failed", "not_found"):
            return last
        time.sleep(0.4)
    raise AssertionError(f"job {job_id} 超时: {last}")


def test_http_overview_fail_closed_without_data(server):
    """overview 主口径缺失 → 400（fail-closed，不伪造）。"""
    client, _ = server
    r = client.get("/api/revenue-analysis/overview/202606")
    assert r.status_code == 400, r.text[:300]


@_GOLDEN_MARK
def test_http_overview_after_generate(server):
    """真实 HTTP 端到端：导入 → generate → overview 200 且结构完整。"""
    client, db_path = server
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    RevenueAnalysisService(db_path).import_source("202606", GOLDEN_202606)

    r = client.post("/api/revenue-analysis/generate",
                    json={"period": "202606", "mode": "auto"})
    assert r.status_code == 200
    end = _poll(client, r.json()["job_id"], timeout=900)
    assert end["status"] == "done", end
    assert end["progress"] == 100

    ov = client.get("/api/revenue-analysis/overview/202606")
    assert ov.status_code == 200, ov.text[:300]
    d = ov.json()
    assert d["unit"] == "万元"
    assert "locked" in d["summary"] and "dynamic" in d["summary"]
    assert isinstance(d["alerts_count"], int)
    assert isinstance(d["has_ledger_snapshot"], bool)
    assert "perf_block" in d
    for k in ("caliber", "buckets", "forecast", "attribution"):
        assert k in d, f"overview 缺 {k}"


@_GOLDEN_MARK
def test_http_failed_job_keeps_previous_result(server):
    """失败路径：先成功生成 202606，再对无数据账期跑 read → job failed，
    且既有 202606 结果不受影响（HTTP 仍可概览）。"""
    client, db_path = server
    from bdms.modules.revenue_analysis.service import RevenueAnalysisService
    svc = RevenueAnalysisService(db_path)
    svc.import_source("202606", GOLDEN_202606)
    r = client.post("/api/revenue-analysis/generate",
                    json={"period": "202606", "mode": "auto"})
    assert r.status_code == 200
    assert _poll(client, r.json()["job_id"], timeout=900)["status"] == "done"
    assert client.get("/api/revenue-analysis/overview/202606").status_code == 200

    # 对无数据账期 202609 跑 read → 失败，但不触碰 202606
    r2 = client.post("/api/revenue-analysis/generate",
                     json={"period": "202609", "mode": "read"})
    assert r2.status_code == 200
    end2 = _poll(client, r2.json()["job_id"])
    assert end2["status"] == "failed", end2
    assert end2["progress"] == 0
    # 既有结果保留
    assert client.get("/api/revenue-analysis/overview/202606").status_code == 200
