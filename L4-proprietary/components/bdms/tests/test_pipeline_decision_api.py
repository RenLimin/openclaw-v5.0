# -*- coding: utf-8 -*-
"""Pipeline 人工决策 API 真实 HTTP 测试（DESIGN-FORECAST-PIPELINE-DRILL-v1.0 · g3）。

铁律：真实 uvicorn（随机端口 + BDMS_DB 临时库），禁 TestClient/ASGITransport；
写接口仅本机 loopback。覆盖：明细 GET（置信度/分桶）、决策 POST（排定/剔除→
全口径守恒）、非法月 400、留痕 schema_change_log。
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
for _p in (str(_SRC), str(_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    db = str(tmp_path_factory.mktemp("pipe") / "bdms.db")
    from bdms.modules.revenue_forecast.repository import ForecastRepository
    r = ForecastRepository(db)
    r.ensure_schema()
    r.conn.execute(
        "INSERT INTO forecast_period(period,forecast_year,source_file,is_current,"
        "locked_total,dynamic_total,actual_ytd,line_count,created_at) "
        "VALUES('202611',2026,'x',1,0,0,0,2,datetime('now'))")
    for ob, amt, due in (("P1", 6000.0, "2026-11-01"), ("P2", 4000.0, "")):
        r.conn.execute(
            "INSERT INTO forecast_line(period,obligation_id,category_group,locked_year,"
            "actual_ytd,dyn_category,amount_future,dyn_in_plan,dyn_counted,source,"
            "contract_no,due_date,raw_due) "
            "VALUES('202611',?,'新签',0,0,'IN_PIPELINE',?,0,?,'report',?,?,'')",
            (ob, amt, amt, ob, due))
    r.conn.commit(); r.close()

    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    env = dict(os.environ, BDMS_DB=db, PYTHONPATH=str(_SRC))
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bdms.web.main:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=str(_ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            urllib.request.urlopen(base + "/api/health", timeout=1); break
        except Exception:
            time.sleep(0.2)
    yield base, db
    proc.terminate()
    try: proc.wait(timeout=5)
    except Exception: proc.kill()


def _get(base, path):
    with urllib.request.urlopen(base + path, timeout=5) as x:
        return json.loads(x.read())


def _post(base, path, obj):
    req = urllib.request.Request(
        base + path, data=json.dumps(obj).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as x:
            return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_detail_and_confidence_and_buckets(server):
    base, _ = server
    d = _get(base, "/api/forecast/pipeline-detail?period=202611&page_size=5")
    assert d["total"] == 2 and d["unit"] == "元"
    it = {x["obligation_id"]: x for x in d["items"]}
    assert it["P1"]["confidence_effective"] == "high"   # 有明确 due_date
    assert it["P2"]["confidence_effective"] == "low"    # 无日期线索
    b = d["buckets"]
    assert b["gross_pipeline"] == 10000.0
    assert b["unsigned"] + b["scheduled_total"] + b["excluded_total"] == 10000.0


def test_decision_conservation_and_log(server):
    base, db = server
    st, body = _post(base, "/api/forecast/pipeline-decision", {
        "period": "202611", "obligation_id": "P1", "decision": "scheduled",
        "scheduled_month": 11, "confidence": "high",
        "reviewer": "Rex", "review_date": "2026-12-28", "note": "人工排定11月"})
    assert st == 200 and body["decision"] == "scheduled" and body["scheduled_month"] == 11
    st, body = _post(base, "/api/forecast/pipeline-decision", {
        "period": "202611", "obligation_id": "P2", "decision": "excluded"})
    assert st == 200 and body["decision"] == "excluded"
    br = _get(base, "/api/forecast/fivepart?period=202611")["bridge"]
    # 排定仍在全口径、剔除移出；守恒
    assert br["pipeline_scheduled_total"] == 6000.0
    assert br["pipeline_excluded_total"] == 4000.0
    assert br["report_pipeline_unsigned"] == 0.0
    assert br["full_year_forecast_total"] == 6000.0
    import sqlite3
    c = sqlite3.connect(db)
    n = c.execute("SELECT COUNT(*) FROM schema_change_log "
                  "WHERE scope='pipeline_decision'").fetchone()[0]
    assert n >= 2


def test_bad_month_rejected(server):
    base, _ = server
    st, _ = _post(base, "/api/forecast/pipeline-decision", {
        "period": "202611", "obligation_id": "P2",
        "decision": "scheduled", "scheduled_month": 13})
    assert st == 400
