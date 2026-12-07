"""K15 成熟产品清单仓储 + Web UI 落库闭环 + K6/K7/K15 重算（真实 HTTP）。

owner 2026-12-06：成熟产品清单改 Web UI 维护、落库，不手改 yaml。
- 仓储：增 / 撤销 / 重新生效 / active 名单（contains/exact）
- recompute_latest：清单空→K15 live-partial 且不冒充；加入清单→K15 可算
真实 TCP HTTP（子进程 uvicorn），不用 TestClient。
"""
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request, urllib.parse, urllib.error
from datetime import datetime
from pathlib import Path

import pytest

COMP = Path(__file__).resolve().parents[2]
SRC = COMP / "src"


def ts(y, mo, d):
    return int(datetime(y, mo, d).timestamp())


# --------------------------------------------------------------------------
# 仓储纯单元（内存库）
# --------------------------------------------------------------------------
@pytest.fixture()
def conn():
    from bdms.modules.cockpit.schema import COCKPIT_SCHEMA
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(COCKPIT_SCHEMA)
    yield c
    c.close()


def test_repo_add_list_active(conn):
    from bdms.modules.cockpit.mature_products import (
        add_mature_product, list_mature_products, active_names)
    add_mature_product(conn, product_name="威胁感知")
    add_mature_product(conn, product_name="  漏洞扫描 ", match_mode="exact")
    rows = list_mature_products(conn, 2026)
    assert {r["product_name"] for r in rows} == {"威胁感知", "漏洞扫描"}
    names, match = active_names(conn, 2026)
    assert set(names) == {"威胁感知", "漏洞扫描"}
    assert match == "contains"  # 模式不一致→安全默认 contains


def test_repo_all_exact_match(conn):
    from bdms.modules.cockpit.mature_products import add_mature_product, active_names
    add_mature_product(conn, product_name="A", match_mode="exact")
    add_mature_product(conn, product_name="B", match_mode="exact")
    _, match = active_names(conn, 2026)
    assert match == "exact"


def test_repo_empty_name_and_bad_mode_rejected(conn):
    from bdms.modules.cockpit.mature_products import add_mature_product
    with pytest.raises(ValueError):
        add_mature_product(conn, product_name="   ")
    with pytest.raises(ValueError):
        add_mature_product(conn, product_name="A", match_mode="regex")


def test_repo_revoke_excludes_active_and_reactivate(conn):
    from bdms.modules.cockpit.mature_products import (
        add_mature_product, revoke_mature_product, active_names)
    pid = add_mature_product(conn, product_name="威胁感知")["id"]
    assert revoke_mature_product(conn, pid) is True
    assert active_names(conn, 2026)[0] == []
    # 再撤销同一条 → False（已撤销）
    assert revoke_mature_product(conn, pid) is False
    # 重新加入同名 → 重新激活而非新增
    r = add_mature_product(conn, product_name="威胁感知")
    assert r["reactivated"] is True and r["id"] == pid
    assert active_names(conn, 2026)[0] == ["威胁感知"]


# --------------------------------------------------------------------------
# 真实 HTTP E2E：UI 维护 → recompute → K15 联动
# --------------------------------------------------------------------------
def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def _wait(port):
    end = time.time() + 20
    while time.time() < end:
        try:
            urllib.request.urlopen(
                f"http://127.0.0.1:{port}/cockpit/api/health", timeout=2).read()
            return
        except OSError:
            time.sleep(0.3)
    raise RuntimeError("server not ready")


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("bclasshttp")
    db_path = tmp / "t.db"
    env = dict(os.environ, PYTHONPATH=str(SRC), BDMS_DB=str(db_path))
    # 建库 + registry + 两期 ones 快照（impl/ticket），含成熟产品与 2025 基准
    setup = (
        "import sqlite3;"
        f"c=sqlite3.connect(r'{db_path}');c.row_factory=sqlite3.Row;"
        "from bdms.modules.cockpit.schema import COCKPIT_SCHEMA;"
        "from bdms.modules.cockpit.kpi_registry import seed_registry;"
        "from bdms.modules.cockpit.snapshot import create_batch;"
        "c.executescript(COCKPIT_SCHEMA);seed_registry(c);"
        "from datetime import datetime as D;"
        "ts=lambda y,m,d:int(D(y,m,d).timestamp());"
        "bi=create_batch(c,source_kind='ones_bclass_impl',cutoff_date='2026-12-06',"
        "file_sha256='test-impl-1',row_count=1);"
        "bt=create_batch(c,source_kind='ones_bclass_ticket',cutoff_date='2026-12-06',"
        "file_sha256='test-ticket-1',row_count=4);"
        # 一条窗内、提前完成的实施任务 → K6 timely
        "c.execute('INSERT INTO ones_impl_task_snapshot "
        "(batch_id,task_number,task_name,status_category,status_name,plan_start,"
        "plan_end,actual_start,actual_finish,create_time,extra_json) VALUES "
        "(?,?,?,?,?,?,?,?,?,?,?)',"
        "(bi,1,'impl','done','已完成',ts(2026,10,1),ts(2026,11,10),"
        "ts(2026,10,1),ts(2026,11,5),ts(2026,9,1),'{}'));"
        # 2026 窗内 2 条成熟产品工单（普通档168h，24h 解决→timely）
        "c.execute('INSERT INTO ones_ticket_snapshot "
        "(batch_id,task_number,task_name,status_category,status_name,priority,"
        "product,actual_start,actual_finish,create_time,extra_json) VALUES "
        "(?,?,?,?,?,?,?,?,?,?,?)',"
        "(bt,10,'t1','resolved','已解决','普通','建行威胁感知平台',"
        "ts(2026,11,1),ts(2026,11,2),ts(2026,10,1),'{}'));"
        "c.execute('INSERT INTO ones_ticket_snapshot "
        "(batch_id,task_number,task_name,status_category,status_name,priority,"
        "product,actual_start,actual_finish,create_time,extra_json) VALUES "
        "(?,?,?,?,?,?,?,?,?,?,?)',"
        "(bt,11,'t2','resolved','已解决','普通','威胁感知运营版',"
        "ts(2026,11,3),ts(2026,11,4),ts(2026,10,1),'{}'));"
        # 2025 基准（更长 100h）→ change 为负
        "c.execute('INSERT INTO ones_ticket_snapshot "
        "(batch_id,task_number,task_name,status_category,status_name,priority,"
        "product,actual_start,actual_finish,create_time,extra_json) VALUES "
        "(?,?,?,?,?,?,?,?,?,?,?)',"
        "(bt,12,'b1','resolved','已解决','普通','建行威胁感知平台',"
        "ts(2025,11,1),ts(2025,11,5)+4*3600,ts(2025,10,1),'{}'));"
        "c.commit();c.close()")
    subprocess.run([sys.executable, "-c", setup], env=env, check=True, cwd=str(COMP))

    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn",
         "bdms.modules.cockpit.web.app:app", "--host", "127.0.0.1",
         "--port", str(port), "--log-level", "warning"],
        env=env, cwd=str(COMP), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        _wait(port)
        yield port
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def _req(port, method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", data=data,
        headers={"Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_mp_crud_and_k15_linkage(server):
    # 初始清单空
    st, d = _req(server, "GET", "/cockpit/api/mature-products?year=2026")
    assert st == 200 and d["items"] == []

    # 清单空时重算：K15 不得冒充，None + live-partial
    st, d = _req(server, "POST", "/cockpit/api/bclass/recompute")
    assert st == 200 and d["cutoff"] == "2026-12-06"
    assert d["K6"]["value"] == 1.0 and d["K7"]["value"] == 1.0
    assert d["K15"]["value"] is None and d["K15"]["data_status"] == "live-partial"

    # 空产品名 → 400
    st, _ = _req(server, "POST", "/cockpit/api/mature-products",
                 {"product_name": "   "})
    assert st == 400

    # UI 加入成熟产品
    st, d = _req(server, "POST", "/cockpit/api/mature-products",
                 {"product_name": "威胁感知", "match_mode": "contains",
                  "designated_by": "Rex", "note": "e2e"})
    assert st == 200 and d["ok"] is True
    pid = d["id"]

    st, d = _req(server, "GET", "/cockpit/api/mature-products?year=2026")
    assert st == 200 and d["items"][0]["product_name"] == "威胁感知"
    assert d["items"][0]["status"] == "active"

    # 重算：K15 现可算（2026 中位 24h vs 2025 100h → -0.76）
    st, d = _req(server, "POST", "/cockpit/api/bclass/recompute")
    assert st == 200 and d["K15"]["value"] == -0.76
    assert d["K15"]["n_current"] == 2 and d["K15"]["n_baseline"] == 1

    # 撤销后 K15 回到未核定
    st, d = _req(server, "POST",
                 f"/cockpit/api/mature-products/{pid}/revoke", {"operator": "Rex"})
    assert st == 200 and d["ok"] is True
    st, d = _req(server, "POST", "/cockpit/api/bclass/recompute")
    assert d["K15"]["value"] is None

    # 重复撤销 → 404
    st, _ = _req(server, "POST",
                 f"/cockpit/api/mature-products/{pid}/revoke", {"operator": "Rex"})
    assert st == 404


def test_recompute_without_snapshot_400(tmp_path_factory):
    """无快照库调 recompute → 400（显式缺陷，不静默）。"""
    tmp = tmp_path_factory.mktemp("bclassempty")
    db_path = tmp / "e.db"
    env = dict(os.environ, PYTHONPATH=str(SRC), BDMS_DB=str(db_path))
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn",
         "bdms.modules.cockpit.web.app:app", "--host", "127.0.0.1",
         "--port", str(port), "--log-level", "warning"],
        env=env, cwd=str(COMP), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        _wait(port)
        st, d = _req(port, "POST", "/cockpit/api/bclass/recompute")
        assert st == 400 and "快照" in d["detail"]
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
