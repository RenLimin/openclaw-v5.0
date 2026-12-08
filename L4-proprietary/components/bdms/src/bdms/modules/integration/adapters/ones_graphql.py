"""ONES GraphQL 直采连接器（cookie 鉴权，纯 HTTP，无人值守）。

DESIGN-BCLASS-ONES-SLA-v1.0.md §2/§6：
- 纯 HTTP + cookie（oa-live 专用 Chrome 经 CDP 导出缓存，过期自动刷新兜底）。
- 只读 ONES；失败显式返回/抛错（数据源不可用=缺陷），不静默产 placeholder。
- 字段映射唯一权威：config/cockpit/ones_sla.yaml。
"""
from __future__ import annotations

import json
import logging
import os
import time
import urllib.request
from urllib.request import ProxyHandler, build_opener
from dataclasses import dataclass, field
from typing import Any, Optional

log = logging.getLogger(__name__)

ONES_BASE = os.environ.get("ONES_BASE", "https://ones.bangcle.com")
TEAM_UUID = os.environ.get("ONES_TEAM_UUID", "RZxvwUZ8")
GRAPHQL_URL = f"{ONES_BASE}/project/api/project/team/{TEAM_UUID}/items/graphql"
COOKIE_FILE = os.environ.get("ONES_COOKIE_FILE",
                             os.path.expanduser("~/.openclaw/data/ones_cookie.json"))


class OnesSourceError(RuntimeError):
    """数据源不可用（cookie 失效/网络/接口错误）→ 调用方必须显式处理，不得静默降级。"""


@dataclass
class OnesTask:
    number: Optional[int] = None
    name: str = ""
    status_category: str = ""
    status_name: str = ""
    priority: str = ""          # 中文：最高/较高/普通/较低
    product: str = ""           # 所属产品
    plan_start: Optional[int] = None
    plan_end: Optional[int] = None
    actual_start: Optional[int] = None   # 实施：D7DEhUBB；工单：SnMd7pEp
    actual_finish: Optional[int] = None  # 实施：3H1oSw7B；工单：SHhoWvPT
    create_time: Optional[int] = None
    extra: dict = field(default_factory=dict)


class OnesGraphqlClient:
    def __init__(self, cookie_header: Optional[str] = None):
        self.cookie_header = cookie_header

    # ---------------- cookie ----------------
    @staticmethod
    def load_cookie_file() -> Optional[str]:
        try:
            with open(COOKIE_FILE) as f:
                return json.load(f).get("cookie")
        except (OSError, ValueError, KeyError):
            return None

    @staticmethod
    def export_cookie_via_cdp(cdp_url: str = "http://127.0.0.1:9333") -> Optional[str]:
        """经 oa-live 专用 Chrome（CDP）导出 cookie；失败返回 None（调用方决定是否抛错）。"""
        from bdms.modules.integration.adapters.browser_adapter import BrowserAdapter
        ad = BrowserAdapter(headless=False)
        ad.launch(cdp_url=cdp_url)
        try:
            p = ad._page
            p.goto(f"{ONES_BASE}/project/#/workspace/team/{TEAM_UUID}",
                   wait_until="networkidle", timeout=60000)
            time.sleep(5)
            cli = p.context.new_cdp_session(p)
            cookies = cli.send("Network.getCookies", {"urls": [ONES_BASE]})["cookies"]
            header = "; ".join(f"{c['name']}={c['value']}" for c in cookies)
            os.makedirs(os.path.dirname(COOKIE_FILE), exist_ok=True)
            with open(COOKIE_FILE, "w") as f:
                json.dump({"cookie": header, "exported_at": time.time()}, f)
            return header
        except Exception as e:  # noqa: BLE001
            log.warning("cookie export via CDP failed: %s", e)
            return None

    def _cookie(self) -> str:
        if self.cookie_header:
            return self.cookie_header
        c = self.load_cookie_file()
        if c:
            self.cookie_header = c
            return c
        c = self.export_cookie_via_cdp()
        if c:
            self.cookie_header = c
            return c
        raise OnesSourceError("ONES cookie 不可用（缓存缺失且 CDP 导出失败）")

    def _post(self, path: str, payload: dict, timeout: int = 30) -> Any:
        body = json.dumps(payload).encode()
        req = urllib.request.Request(
            f"{ONES_BASE}/project/api/project/team/{TEAM_UUID}{path}",
            data=body, headers={
                "Cookie": self._cookie(),
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0",
            })
        # ONES 为国内直连站点：显式禁用环境代理（HTTP(S)_PROXY 指向本地 Clash 7897，
        # 若 Clash 未运行会 Connection refused → 数据源不可用误报）。
        _opener = build_opener(ProxyHandler({}))
        try:
            with _opener.open(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode())
        except Exception as e:  # noqa: BLE001
            raise OnesSourceError(f"ONES {path} 请求失败: {e}") from e

    # ---------------- GraphQL ----------------
    def query_tasks(self, *, issue_type: str, fields: list[str],
                    limit: int = 2000, offset: Optional[int] = None,
                    status_category: Optional[str] = None,
                    extra_filter: Optional[dict] = None) -> list[dict]:
        """按 issueType 直查任务。fields 为 GraphQL 选择子（如 _D7DEhUBB、planStartDate）。"""
        sel = " ".join(fields)
        q = ("query($fg:[TaskFilterGroup!],$pg:PagePagination!){"
             f" tasks(filterGroup:$fg,pagination:$pg){{ number {sel} }} }}")
        fg: dict = {"issueType": {"uuid_in": [issue_type]}}
        if status_category:
            fg["status"] = {"category_in": [status_category]}
        if extra_filter:
            fg.update(extra_filter)
        pg = {"limit": limit}
        if offset:
            pg["offset"] = offset
        d = self._post("/items/graphql?t=bclass", {"query": q,
                        "variables": {"fg": [fg], "pg": pg}})
        if "data" not in d:
            raise OnesSourceError(f"GraphQL 失败: {d.get('desc', d)}")
        return d["data"]["tasks"]

    # ---------------- 语义封装 ----------------
    def fetch_impl_tasks(self, limit: int = 5000) -> list[OnesTask]:
        cfg = _cfg()
        fields = cfg["field"]
        tasks = self.query_tasks(
            issue_type=cfg["issue_type_impl"],
            fields=["name", "status{name category}", "createTime",
                    f"_{fields['impl_start']}", f"_{fields['impl_finish']}",
                    "planStartDate", "planEndDate"],
            limit=limit)
        out = []
        for t in tasks:
            out.append(_to_ones_task(t, kind="impl", cfg=cfg))
        return out

    def fetch_ticket_tasks(self, limit: int = 5000) -> list[OnesTask]:
        cfg = _cfg()
        fields = cfg["field"]
        tasks = self.query_tasks(
            issue_type=cfg["issue_type_ticket"],
            fields=["name", "status{name category}", "createTime",
                    f"_{fields['ticket_start']}", f"_{fields['ticket_finish']}",
                    "priority{value}", f"_{fields['product']}{{value}}"],
            limit=limit)
        out = []
        for t in tasks:
            out.append(_to_ones_task(t, kind="ticket", cfg=cfg))
        return out


def _cfg() -> dict:
    import yaml
    here = os.path.dirname(__file__)
    # config 在组件根 config/cockpit/ones_sla.yaml
    for root in (os.path.join(here, "..", "..", "..", "..", ".."),
                 os.path.join(os.getcwd(), "config")):
        p = os.path.join(root, "config", "cockpit", "ones_sla.yaml")
        if os.path.exists(p):
            with open(p) as f:
                return yaml.safe_load(f)["ones"]
    raise OnesSourceError("ones_sla.yaml 未找到")


def _to_ones_task(t: dict, *, kind: str, cfg: dict) -> OnesTask:
    fields = cfg["field"]
    st = t.get("status") or {}
    def _o(field: str) -> str:
        v = t.get("_" + field)
        if isinstance(v, dict):
            return str(v.get("value") or "")
        return ""
    if kind == "impl":
        return OnesTask(
            number=t.get("number"), name=t.get("name") or "",
            status_category=st.get("category", ""), status_name=st.get("name", ""),
            plan_start=t.get("planStartDate"), plan_end=t.get("planEndDate"),
            actual_start=t.get(f"_{fields['impl_start']}"),
            actual_finish=t.get(f"_{fields['impl_finish']}"),
            create_time=t.get("createTime"),
            extra={"plan": bool(t.get("planStartDate") and t.get("planEndDate"))})
    pri = t.get("priority")
    pri_v = str(pri.get("value") or "") if isinstance(pri, dict) else ""
    prod = t.get(f"_{fields['product']}")
    prod_v = str(prod.get("value") or "") if isinstance(prod, dict) else ""
    return OnesTask(
        number=t.get("number"), name=t.get("name") or "",
        status_category=st.get("category", ""), status_name=st.get("name", ""),
        priority=pri_v, product=prod_v,
        actual_start=t.get(f"_{fields['ticket_start']}"),
        actual_finish=t.get(f"_{fields['ticket_finish']}"),
        create_time=t.get("createTime"),
        extra={"customer_grade": None})
