"""JIRA（bangcle 内网 Server 版）只读取数能力。

API 优先：JIRA Server/Data Center 提供 REST API v2 + Basic Auth，比浏览器自动化
更稳定、可分页、可单测、可审计。浏览器仅在管理员禁用 REST 时作降级（本期不实现）。
"""
from .client import (
    JiraClient,
    JiraError,
    JiraAuthError,
    JiraUnavailable,
    load_credentials,
)

__all__ = [
    "JiraClient",
    "JiraError",
    "JiraAuthError",
    "JiraUnavailable",
    "load_credentials",
]
