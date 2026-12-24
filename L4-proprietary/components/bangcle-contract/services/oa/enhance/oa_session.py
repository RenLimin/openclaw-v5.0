"""OA ecology 会话自愈前置（R2 用），带持久化节流。

背景（2026-12-24 v1.25 收口）：
- R2 概算卡片读 OA Cube（storage_state cookie），与 ONES 9333 是两套独立会话；
  OA cookie 过期 → ``check_estimate`` 返回 skipped=session_expired。
- ``heal_session()`` 是**完整 IAM headless 登录**（账密 + IMAP 验证码 + SSO 换票），
  属较重操作且消耗验证码、有风控风险，**绝不允许在编排里高频自动触发**。

故本模块封装「过期 → 检查节流 → 至多自愈一次 → 重试一次」：
- 持久化 marker 记录最近一次自愈**尝试**时间（成功/失败都写），跨进程生效；
- 冷却窗口（默认 600s）内不重复自愈，直接降级；
- 单次编排最多自愈一次，无重试循环。
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from ..browser_fallback import heal_session
from ..cube import DEFAULT_STORAGE_STATE

# 冷却窗口：距上次自愈尝试至少 N 秒（10 分钟，避免高频完整登录触发风控）
HEAL_COOLDOWN_SECONDS = 600
# 自愈 marker（与 state.json 同目录）
_HEAL_MARKER = DEFAULT_STORAGE_STATE.parent / ".last_oa_heal"


def _last_heal_ts(marker: Optional[Path] = None) -> Optional[float]:
    marker = _HEAL_MARKER if marker is None else marker
    try:
        return float(marker.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def _record_heal(marker: Optional[Path] = None) -> None:
    marker = _HEAL_MARKER if marker is None else marker
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass


def heal_cooldown_remaining(now: Optional[float] = None,
                            marker: Optional[Path] = None) -> int:
    marker = _HEAL_MARKER if marker is None else marker
    """距可再次自愈的剩余冷却秒数（0=可自愈）。"""
    last = _last_heal_ts(marker)
    if last is None:
        return 0
    now = time.time() if now is None else now
    return max(0, int(HEAL_COOLDOWN_SECONDS - (now - last)))


def ensure_oa_session(*, force: bool = False,
                      marker: Optional[Path] = None) -> dict:
    marker = _HEAL_MARKER if marker is None else marker
    """必要时自愈一次 OA 会话。

    Returns:
        {"status": "ready"|"healed"|"cooldown"|"failed",
         "detail": str, "cooldown_remaining": int}
    - ready    ：冷却窗口内（近期已尝试过），调用方直接复用现有会话，不重复登录；
    - healed   ：本次自愈成功，会话已落盘并经真实读路径验证；
    - cooldown ：冷却中且不强制 → 不应再登录；
    - failed   ：尝试自愈但失败（无凭据/验证码/网络/风控）。
    """
    remaining = heal_cooldown_remaining(marker=marker)
    if remaining > 0 and not force:
        return {"status": "cooldown",
                "detail": "距上次 OA 登录自愈 %ds，冷却中（%ds 窗口，防风控）"
                          % (HEAL_COOLDOWN_SECONDS - remaining, HEAL_COOLDOWN_SECONDS),
                "cooldown_remaining": remaining}
    _record_heal(marker)
    try:
        ok = bool(heal_session())
    except Exception as exc:  # noqa: BLE001
        return {"status": "failed", "detail": "OA 会话自愈异常: %s" % exc,
                "cooldown_remaining": 0}
    if ok:
        return {"status": "healed", "detail": "OA 会话已重建（IAM 登录 + SSO 换票）",
                "cooldown_remaining": 0}
    return {"status": "failed",
            "detail": "OA 会话自愈失败（无凭据/验证码/网络/风控），维持降级",
            "cooldown_remaining": 0}
