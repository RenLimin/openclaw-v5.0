"""驾驶舱 Web 真实 HTTP E2E（AC9）：子进程 uvicorn + 临时库 + urllib。

不用 FastAPI TestClient——起真实 TCP HTTP 服务，模拟人工/浏览器访问路径。
"""
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request, urllib.parse, urllib.error
from datetime import date
from pathlib import Path

import pytest

COMP = Path(__file__).resolve().parents[2]
SRC = COMP / "src"


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _wait(port, timeout=15.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                # 再确认应用就绪
                urllib.request.urlopen(f"http://127.0.0.1:{port}/cockpit/api/health", timeout=2).read()
                return
        except OSError:
            time.sleep(0.3)
    raise RuntimeError("cockpit web server not ready")


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("cockpithttp")
    db_path = tmp / "t.db"
    csv_path = tmp / "ones.csv"
    header = ("BI-履约ID,标题,所属项目,项目状态,责任销售所属团队,负责人,客户名称,"
              "最终用户名称,状态,履约项异常/变更备注,预算-预估交付完成日期,"
              "预算-预估验收完成日期,基线-预估结项日期,ID\n")
    csv_path.write_text(
        header
        + "B1,逾期交付,【SSXM-2026-1-1】P,实施已完成,交付部,张三,代理,最终X,实施已完成,,2026-05-01,,,#1\n"
        + "B2,交付异常,【SSXM-2026-1-2】P,实施进行中,交付部,李四,代理,最终Y,实施进行中,履约项交付异常,,,,#2\n"
        + "B3,正常,【SSXM-2026-1-3】P,实施未开始,交付部,王五,代理,最终Z,实施未开始,,,,,,#3\n",
        encoding="utf-8")

    env = dict(os.environ, PYTHONPATH=str(SRC), BDMS_DB=str(db_path))
    # 用同一解释器先建库装载（隔离脚本，避免 import 顺序导致 env 失效）
    setup = (
        "from datetime import date;"
        "import sqlite3;"
        "from bdms.modules.cockpit.schema import COCKPIT_SCHEMA;"
        "from bdms.modules.cockpit.kpi_registry import seed_registry;"
        "from bdms.modules.cockpit.importer import import_ones_snapshot;"
        "from bdms.modules.cockpit import risk_engine as R;"
        f"c=sqlite3.connect(r'{db_path}');c.row_factory=sqlite3.Row;"
        "c.executescript(COCKPIT_SCHEMA);seed_registry(c);"
        f"import_ones_snapshot(c,r'{csv_path}',date(2026,6,30));"
        "R.regenerate_for_cutoff(c,'2026-06-30');c.close()")
    subprocess.run([sys.executable, "-c", setup], env=env, check=True, cwd=str(COMP))

    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn",
         "bdms.modules.cockpit.web.app:app", "--host", "127.0.0.1",
         "--port", str(port), "--log-level", "warning"],
        env=env, cwd=str(COMP),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        _wait(port)
        yield port
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def _get(port, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
        return r.status, r.headers.get("content-type", ""), r.read()


def test_health_real_http(server):
    st, _, body = _get(server, "/cockpit/api/health")
    assert st == 200 and json.loads(body)["ok"] is True


def test_overview_distribution_and_risks(server):
    st, _, body = _get(server, "/cockpit/api/overview")
    d = json.loads(body)
    assert st == 200 and d["cutoff"] == "2026-06-30"
    assert d["total_obligations"] == 3
    # B1 应交未交(中) + B2 交付异常(高) = 2 风险
    assert d["risk_total"] == 2
    assert d["risk_by_level"] == {"高": 1, "中": 1}
    codes = {x["state_code"]: x["count"] for x in d["distribution"]}
    assert codes[2] == 1 and codes[3] == 1 and codes[1] == 1


def test_kpi_registry_served_with_placeholder_null_status(server):
    st, _, body = _get(server, "/cockpit/api/kpis")
    d = json.loads(body)
    assert st == 200 and len(d["items"]) == 15
    # 无值快照 → status/value 均为 None（不显假色）
    assert all(it["status"] is None and it["value"] is None for it in d["items"])


def test_risk_list_filters_and_order(server):
    st, _, body = _get(server, "/cockpit/api/risks?level=" + urllib.parse.quote("高"))
    d = json.loads(body)
    assert st == 200 and d["total"] == 1
    assert d["items"][0]["rule_code"] == "R_DELIVERY_EXCEPTION"
    assert d["items"][0]["bi_pob_id"] == "B2"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def test_legacy_page_url_redirects(server):
    """旧版深色页已停用：/cockpit/ 首响应必须 302->/，不再直出旧页面。"""
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        resp = opener.open(f"http://127.0.0.1:{server}/cockpit/", timeout=5)
        code, loc = resp.status, resp.headers.get("Location")
    except urllib.error.HTTPError as e:
        code, loc = e.code, e.headers.get("Location")
    assert code == 302 and loc == "/", f"期望 302->/，实际 {code} {loc}"


# ── 风险三动作写 API（真实 HTTP POST，AC5 的 HTTP 闭环）──
def _post(port, key, payload):
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/cockpit/api/risks/{urllib.parse.quote(key)}/action",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_risk_action_ack_escalate_suppress_and_audit(server):
    # fixture 中 B2=交付异常(高) open；取其 key
    _, _, body = _get(server, "/cockpit/api/risks?level=" + urllib.parse.quote("高"))
    key = json.loads(body)["items"][0]["risk_key"]

    # suppress 缺到期日 → 400（不支持永久忽略）
    st, d = _post(server, key, {"action": "suppress", "operator": "Rex",
                                "reason": "x", "suppress_until": None})
    assert st == 400

    # 正常 suppress → 留痕 + 状态
    st, d = _post(server, key, {"action": "suppress", "operator": "Rex",
                                "reason": "已知悉下季处理", "suppress_until": "2026-07-31"})
    assert st == 200 and d["status"] == "suppressed" and len(d["audit_hash"]) == 16

    # 不存在的 key → 404
    st, _ = _post(server, "2026-06-30|NOPE|R_X",
                  {"action": "ack", "operator": "Rex", "reason": "y"})
    assert st == 404

    # 非法动作 → 422（pydantic 枚举前）或经引擎 ValueError 400；这里动作自由字符串，
    # 引擎 ValueError → 400
    st, _ = _post(server, key, {"action": "drop", "operator": "Rex", "reason": "y"})
    assert st == 400
