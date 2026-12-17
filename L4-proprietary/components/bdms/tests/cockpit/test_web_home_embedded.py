"""系统首页=经营驾驶舱：主应用真实 HTTP 覆盖（非 TestClient）。

起真实 uvicorn bdms.web.main:app（随机端口 + 临时库），断言：
- GET /            → 200，web-common 标准布局内嵌驾驶舱（侧栏 + 面板 + cutoff 节点）
- GET /overview    → 200，旧首页概览内容（功能导航 + 服务状态 + 动态账期）
- GET /cockpit/    → 200，standalone 全屏版保留
- /cockpit/api/*   → 在主应用单端口下可用
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import urllib.error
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


def _wait(port, timeout=20.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/cockpit/api/health", timeout=2).read()
                return
        except OSError:
            time.sleep(0.3)
    raise RuntimeError("bdms main server not ready")


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("bdmshome")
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
         "bdms.web.main:app", "--host", "127.0.0.1",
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


def test_home_is_embedded_cockpit(server):
    st, ctype, body = _get(server, "/")
    assert st == 200 and "text/html" in ctype
    html = body.decode()
    # 标准系统布局
    assert 'class="sidebar"' in html
    assert 'id="sidebar"' in html
    # 顶栏标题
    assert "经营驾驶舱" in html
    # 侧栏首项为驾驶舱
    assert '>经营驾驶舱</span>' in html
    # 驾驶舱主体片段（嵌入版，无 standalone header 返回链接）
    assert 'id="panels"' in html
    assert 'id="cutoff"' in html
    assert 'id="riskbody"' in html
    assert 'data-cockpit' in html
    # 旧首页内容不应出现在 /
    assert "功能导航" not in html


def test_sidebar_has_overview_and_no_duplicate_cockpit_entry(server):
    _, _, body = _get(server, "/")
    html = body.decode()
    assert 'href="/overview"' in html
    # 统计看板组已移除重复的 /cockpit/ 侧栏入口（正文 API 路径不算）
    # 侧栏导航块内不得出现 href="/cockpit/"
    nav = html[html.find('<nav class="sidebar-nav"'):html.find('</nav>')]
    assert '/cockpit/' not in nav
    assert 'href="/"' in nav


def test_overview_serves_legacy_home(server):
    st, ctype, body = _get(server, "/overview")
    assert st == 200 and "text/html" in ctype
    html = body.decode()
    assert "首页概览" in html
    assert "功能导航" in html
    assert 'id="sys-status"' in html


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None  # 不跟随，保留首响应


def test_legacy_cockpit_url_redirects_to_home(server):
    """旧版独立深色驾驶舱已停用：/cockpit(/)->302 统一首页 /。"""
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        resp = opener.open(f"http://127.0.0.1:{server}/cockpit/", timeout=5)
        code, loc = resp.status, resp.headers.get("Location")
    except urllib.error.HTTPError as e:
        code, loc = e.code, e.headers.get("Location")
    assert code == 302 and loc == "/", f"期望 302->/，实际 {code} {loc}"


def test_cockpit_apis_on_main_port(server):
    st, _, body = _get(server, "/cockpit/api/overview")
    assert st == 200
    d = json.loads(body)
    assert d["total_obligations"] == 3
    assert d["cutoff"] == "2026-06-30"
