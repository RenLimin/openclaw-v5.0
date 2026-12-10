"""JIRA REST API v2 只读客户端（bangcle 内网 Server 版）。

设计要点
--------
- **API 优先，非浏览器**：Basic Auth + ``/rest/api/2``。实测内网证书过期且需绕过
  本机 7897 代理（172.16.0.0/12 在 NO_PROXY），故强制直连 + 不校验证书。
- **凭据不入库**：只从 ① 环境变量 ``JIRA_BASE_URL/JIRA_USER/JIRA_TOKEN``
  或 ② 仓库外 ``~/.openclaw/data/jira/config.json``（chmod 600）读取。
- **fail-closed**：认证失败、网络不可达、解析异常都显式上抛，绝不返回空冒充"无记录"。
- 只读：仅 GET（search / issue / attachment），不提供任何写方法。

实测（2026-12-10）：base=https://jira.bangcle.com ，``text ~ "赛迪"`` total=50。
"""
from __future__ import annotations

import base64
import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_BASE_URL = "https://jira.bangcle.com"
DEFAULT_CONFIG_PATH = Path.home() / ".openclaw" / "data" / "jira" / "config.json"
SEARCH_PAGE = 100


class JiraError(RuntimeError):
    """JIRA 取数通用错误（fail-closed，不得被当成"查无记录"）。"""


class JiraAuthError(JiraError):
    """认证/授权失败（401/403）。"""


class JiraUnavailable(JiraError):
    """网络不可达 / 超时 / 5xx。"""


def load_credentials(config_path: Optional[Path] = None) -> Dict[str, str]:
    """从环境变量或仓库外配置读取 JIRA 连接信息。绝不把凭据写回仓库。

    优先级：环境变量 > config.json。返回 {base_url, user, token}。
    缺失即抛 JiraError（不静默用空凭据）。
    """
    cfg_path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    cfg: Dict[str, str] = {}
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise JiraError(f"JIRA 配置无法解析: {cfg_path} ({exc})") from exc

    base_url = os.environ.get("JIRA_BASE_URL") or cfg.get("base_url") or DEFAULT_BASE_URL
    user = os.environ.get("JIRA_USER") or cfg.get("user")
    token = os.environ.get("JIRA_TOKEN") or cfg.get("token")

    if not user or not token:
        raise JiraError(
            "缺少 JIRA 凭据：设置环境变量 JIRA_USER/JIRA_TOKEN，"
            f"或在仓库外 {DEFAULT_CONFIG_PATH} 写入 {user and '' or ''}"
            "{\"base_url\",\"user\",\"token\"}（chmod 600）。"
        )
    return {"base_url": base_url.rstrip("/"), "user": user, "token": token}


class JiraClient:
    """最小只读 REST 客户端：搜索（自动分页）、取单 issue、下载附件。"""

    def __init__(
        self,
        base_url: Optional[str] = None,
        user: Optional[str] = None,
        token: Optional[str] = None,
        *,
        config_path: Optional[Path] = None,
        timeout: float = 30.0,
        max_retries: int = 2,
    ) -> None:
        if not (base_url and user and token):
            loaded = load_credentials(config_path)
            base_url = base_url or loaded["base_url"]
            user = user or loaded["user"]
            token = token or loaded["token"]
        assert base_url and user and token
        self.base_url = base_url.rstrip("/")
        self._auth = "Basic " + base64.b64encode(
            f"{user}:{token}".encode("utf-8")
        ).decode("ascii")
        self.timeout = timeout
        self.max_retries = max_retries
        self._ctx = ssl.create_default_context()
        self._ctx.check_hostname = False
        self._ctx.verify_mode = ssl.CERT_NONE
        # 强制直连：JIRA 是内网地址，绕过本机 HTTP(S)_PROXY，否则 Connection refused。
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=self._ctx),
        )

    # ---- 内部 ----
    def _get_json(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(
            url,
            headers={"Authorization": self._auth, "Accept": "application/json"},
        )
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            try:
                with self._opener.open(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403):
                    raise JiraAuthError(
                        f"JIRA 认证失败 HTTP {exc.code}（检查 user/token 是否有效）"
                    ) from exc
                if exc.code >= 500 and attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    last_exc = exc
                    continue
                raise JiraError(f"JIRA HTTP {exc.code}: {url}") from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    last_exc = exc
                    continue
                raise JiraUnavailable(f"JIRA 不可达: {url} ({exc})") from exc
            except json.JSONDecodeError as exc:
                raise JiraError(f"JIRA 返回非 JSON: {url}") from exc
        raise JiraUnavailable(f"JIRA 请求失败: {url} ({last_exc})")

    # ---- 只读 API ----
    def search(
        self,
        jql: str,
        fields: str = "summary,status,project,created,updated",
        limit: int = 5000,
    ) -> Dict[str, Any]:
        """按 JQL 搜索并自动分页。返回 {total, issues:[...]}。

        fail-closed：网络/认证错误上抛；空结果是合法业务结果（total=0）。
        """
        out: List[Dict[str, Any]] = []
        start = 0
        total = None
        while True:
            data = self._get_json(
                "/rest/api/2/search",
                {
                    "jql": jql,
                    "startAt": start,
                    "maxResults": SEARCH_PAGE,
                    "fields": fields,
                },
            )
            issues = data.get("issues", [])
            total = data.get("total", 0)
            out.extend(issues)
            if start + len(issues) >= total or not issues or len(out) >= limit:
                break
            start += SEARCH_PAGE
            time.sleep(0.15)
        return {"total": total if total is not None else len(out), "issues": out[:limit]}

    def get_issue(self, key: str, fields: str = "*all") -> Dict[str, Any]:
        """取单个 issue 全字段（含 description / comments / attachments 视 fields）。"""
        return self._get_json(
            f"/rest/api/2/issue/{urllib.parse.quote(key)}",
            {"fields": fields},
        )

    def ping(self) -> bool:
        """连通+认证探针：访问 mypermissions。失败抛错，不返回 False 冒充。"""
        self._get_json("/rest/api/2/mypermissions")
        return True
