#!/usr/bin/env python3
from __future__ import annotations  # 兼容 automation 的 /usr/bin/python3 3.9（PEP604 str|None）
"""
notify.py — model-scheduling 状态翻转企微通知（v1.6）

触发事件：provider 耗尽 / 恢复 healthy / enabled:false 自动再准入 / 全链不可用。
通道：系统既定 `openclaw message send --channel wecom --target 1313`
（2026-12-20 实测：budget_alert 旧默认 `user:1313` 报 93006 invalid chatid，
纯数字 `1313` 可用，owner 既有会话 label `wecom:g-1313`）。

去重：quota_state.json 的 notify_log 记录 event_key → last_ts，
同一事件 dedup_ttl_seconds（默认 24h）内不重复发送，避免探活每 6h 轰炸。

设计：L2-infra/components/model-scheduling/DESIGN-DETAIL-v1.6-auto-restore-notify.md
"""

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_YAML = BASE_DIR / "config" / "config.yaml"
STATE_JSON = BASE_DIR / "config" / "quota_state.json"

# 通知事件类型
EVENT_EXHAUSTED = "exhausted"        # provider 耗尽/隔离
EVENT_RESTORED = "restored"          # provider 恢复 healthy
EVENT_REENABLED = "reenabled"        # enabled:false 自动再准入
EVENT_ALL_DOWN = "all_down"          # 全链不可用


def _load_config() -> dict:
    """读 config.yaml 的 notify / auto_restore 段。缺省容错。"""
    try:
        import yaml
        cfg = yaml.safe_load(CONFIG_YAML.read_text(encoding="utf-8")) or {}
    except Exception:
        cfg = {}
    notify = cfg.get("notify", {}) or {}
    return {
        "enabled": bool(notify.get("enabled", True)),
        "channel": str(notify.get("channel", "wecom") or "wecom"),
        "target": str(notify.get("target", "1313") or "1313"),
        "dedup_ttl_seconds": int(notify.get("dedup_ttl_seconds", 86400)),
        "dry_run": bool(notify.get("dry_run", False)),
    }


def _load_notify_log() -> dict:
    try:
        data = json.loads(STATE_JSON.read_text(encoding="utf-8"))
        return dict(data.get("notify_log", {}) or {})
    except Exception:
        return {}


def _save_notify_log(log: dict):
    try:
        # 保留 quota_state.json 既有键（exhausted/updated），只更新 notify_log
        try:
            data = json.loads(STATE_JSON.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        data["notify_log"] = log
        data["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        STATE_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    except Exception:
        pass


def _dedup_ok(event_key: str, ttl_seconds: int) -> bool:
    """判断该事件是否应发送（TTL 内不重复）。返回 True=发送。"""
    log = _load_notify_log()
    last = log.get(event_key, {}).get("last_ts", "")
    if not last:
        return True
    try:
        last_dt = datetime.fromisoformat(last)
        age = (datetime.now(timezone.utc) - last_dt.astimezone(timezone.utc)).total_seconds()
        if 0 <= age < ttl_seconds:
            return False
    except Exception:
        pass
    return True


def _mark_sent(event_key: str):
    log = _load_notify_log()
    log[event_key] = {"last_ts": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    _save_notify_log(log)


def notify(event: str, message: str, event_key: str | None = None, force: bool = False) -> bool:
    """发送状态翻转通知。返回 True=已发送（或 dry-run 模拟发送）。

    - event_key 缺省 = f"{event}"（全局去重）；调用方可传 provider 前缀细化。
    - force=True 忽略去重（用于测试）。
    - 发送失败不抛异常，记 WARNING 返回 False。
    """
    cfg = _load_config()
    if not cfg["enabled"]:
        return False

    key = event_key or event
    if not force and not _dedup_ok(key, cfg["dedup_ttl_seconds"]):
        print(f"[notify] 去重跳过 {key}（{cfg['dedup_ttl_seconds']}s 内已发）")
        return False

    if cfg["dry_run"]:
        print(f"[notify][DRY-RUN] {cfg['channel']} → {cfg['target']}: {message}")
        _mark_sent(key)
        return True

    cmd = [
        "openclaw", "message", "send",
        "--channel", cfg["channel"],
        "--target", cfg["target"],
        "--message", message,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except Exception as e:
        print(f"[notify] ⚠️ 发送异常: {e}")
        return False
    if r.returncode != 0:
        print(f"[notify] ⚠️ 发送失败 (rc={r.returncode}): {(r.stderr or r.stdout)[:200]}")
        return False
    _mark_sent(key)
    print(f"[notify] ✅ {event} → {cfg['target']}")
    return True


def format_message(event: str, provider: str, detail: str = "") -> str:
    """统一消息格式。"""
    icon = {
        EVENT_EXHAUSTED: "⚠️",
        EVENT_RESTORED: "✅",
        EVENT_REENABLED: "✅",
        EVENT_ALL_DOWN: "🚨",
    }.get(event, "ℹ️")
    head = {
        EVENT_EXHAUSTED: f"{icon} [{provider}] 已隔离",
        EVENT_RESTORED: f"{icon} [{provider}] 已恢复",
        EVENT_REENABLED: f"{icon} [{provider}] 自动再准入",
        EVENT_ALL_DOWN: f"{icon} 全部 provider 不可用",
    }.get(event, f"{icon} [{provider}]")
    return f"{head}\n{detail}".strip()


if __name__ == "__main__":
    # 手动测试入口：python3 notify.py <event> <provider> <detail>
    ev = sys.argv[1] if len(sys.argv) > 1 else EVENT_RESTORED
    prov = sys.argv[2] if len(sys.argv) > 2 else "test-provider"
    det = sys.argv[3] if len(sys.argv) > 3 else "手动测试"
    ok = notify(ev, format_message(ev, prov, det), event_key=f"test:{ev}", force=True)
    sys.exit(0 if ok else 1)
