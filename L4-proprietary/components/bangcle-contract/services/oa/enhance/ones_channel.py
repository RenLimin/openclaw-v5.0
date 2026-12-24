"""ONES 专用 Chrome 实例通道前置（v1.25 H4）。

问题（2026-12-24 实测）：9333 专用实例由 BrowserBatch「用后即关」策略关闭后，
oa-approval / oa-enhance 编排链路不会自动拉起 → ones_available() 恒 False →
R1/R1b/R4 全线 fail-closed 降级，备注汇总行不体现「通道未启动」，与「登录态
失效」混淆，无人值守时能力事实不可用。

方案：ONES 核查前幂等调用 L2 browser-automation ``ensure_chrome.py ensure``
（单实例锁 + 绝对路径 Chrome + 专用 profile），**并保证 ONES 标签页存在**
（拉起后新开 https://ones.bangcle.com/ ，持久 profile 会话自动恢复）。
- 返回 ``ones_channel``：``ok`` / ``started`` / ``ready``（拉起并开页）/ ``failed:<原因>``
- **不伪造**：仍失败则由 ones_client 走既有 fail-closed 降级，只是语义更显式。
- 不新造启动器，复用既有资产（AGENTS.md：复用优先）。
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Dict

_HERE = Path(__file__).resolve()
# .../bangcle-contract/services/oa/enhance/ones_channel.py
_REPO_ROOT = _HERE.parents[4]        # workspace 根
_ENSURE_CHROME_CANDIDATES = (
    _REPO_ROOT / "L2-infra" / "components" / "browser-automation" / "scripts" / "ensure_chrome.py",
    Path.home() / ".openclaw" / "workspace" / "L2-infra" / "components"
    / "browser-automation" / "scripts" / "ensure_chrome.py",
)
CDP_URL = "http://127.0.0.1:9333"
ONES_URL = "https://ones.bangcle.com/project/"


def _ensure_script() -> Path:
    for p in _ENSURE_CHROME_CANDIDATES:
        if p.exists():
            return p
    raise FileNotFoundError("未找到 ensure_chrome.py（L2 browser-automation）")


def _cdp_tabs() -> list:
    try:
        with urllib.request.urlopen(f"{CDP_URL}/json", timeout=5) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return []


def _has_ones_tab(tabs: list) -> bool:
    return any(t.get("type") == "page" and "ones.bangcle.com" in (t.get("url") or "")
               for t in tabs)


def _open_ones_tab() -> bool:
    """在专用实例新开 ONES 标签页（持久 profile 自动 SSO 恢复登录态）。"""
    try:
        req = urllib.request.Request(
            f"{CDP_URL}/json/new?{ONES_URL}", method="PUT")
        with urllib.request.urlopen(req, timeout=10) as r:
            r.read()
        return True
    except Exception:
        return False


def _wait_ones_ready(timeout: float = 25.0) -> bool:
    """等 ONES 标签页完成跳转（登录态恢复后 URL 进入 workspace/项目域）。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        for t in _cdp_tabs():
            if t.get("type") != "page":
                continue
            u = t.get("url") or ""
            if "ones.bangcle.com" in u and "/auth/login" not in u:
                return True
        time.sleep(1.0)
    return False


def ensure_ones_channel(*, timeout: float = 60.0) -> Dict[str, object]:
    """幂等确保 ONES 专用通道（实例 + ONES 标签页）可用。

    Returns:
        ``{"status": "ok"|"ready"|"failed", "detail": str, "script": str}``
    """
    tabs0 = _cdp_tabs()
    had_instance = bool(tabs0)
    had_ones = _has_ones_tab(tabs0)
    if had_instance and had_ones:
        return {"status": "ok", "detail": "实例与 ONES 标签页均就绪",
                "script": str(_ensure_script())}

    try:
        script = _ensure_script()
        r = subprocess.run([sys.executable, str(script), "--json"],
                           capture_output=True, text=True, timeout=timeout)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        return {"status": "failed", "detail": "ensure 异常: %s" % exc, "script": ""}

    out = (r.stdout or "").strip()
    detail = out[:200]
    if r.returncode != 0:
        return {"status": "failed", "detail": detail or "ensure 退出码 %s" % r.returncode,
                "script": str(script)}

    # 实例已起（或复用）；确保 ONES 标签页存在
    if not _has_ones_tab(_cdp_tabs()):
        _open_ones_tab()
    if _wait_ones_ready():
        status = "ok" if (had_instance and had_ones) else "ready"
        return {"status": status, "detail": "ONES 通道就绪（%s）" % detail,
                "script": str(script)}
    # 实例在但 ONES 页未就绪（可能登录态失效）→ 明确失败语义
    return {"status": "failed",
            "detail": "实例可用但 ONES 标签页未进入已登录态（登录态可能失效）",
            "script": str(script)}


if __name__ == "__main__":
    print(json.dumps(ensure_ones_channel(), ensure_ascii=False))
