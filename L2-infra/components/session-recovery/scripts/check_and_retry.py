#!/usr/bin/env python3
"""
会话失败自动重试检测器

职责：
1. 扫描主会话及其子会话的最近运行状态
2. 检测到失败 + 有未完成 current-task + 失败次数 < 2 → 自动唤醒重试
3. 超过阈值 → 标记 blocked，等人工介入

用法：
    python3 check_and_retry.py                # 检测并自动重试（dry-run）
    python3 check_and_retry.py --apply        # 实际执行重试
    python3 check_and_retry.py --session agent:main:main  # 指定会话

设计原则：
- 最多自动重试 2 次（防止死循环）
- 重试间隔 >= 5 分钟（避免风暴）
- 每次重试前 increment-fail
- 所有操作写入日志：memory/session-retry.log
"""
import json
import os
import sys
import argparse
import subprocess
from pathlib import Path
from datetime import datetime, timedelta

WORKSPACE = Path(__file__).resolve().parents[4]  # session-recovery/scripts → workspace
TRACKER_SCRIPT = WORKSPACE / "L2-infra/components/session-recovery/scripts/task_tracker.py"
LOG_FILE = WORKSPACE / "memory" / "session-retry.log"
STATE_DIR = Path(os.path.expanduser("~/.openclaw/state"))
BLOCK_NOTIFY_FILE = STATE_DIR / "session-retry-blocked-notified.json"

# 配置
MAX_RETRIES = 2
MIN_RETRY_INTERVAL_MIN = 5  # 两次重试最小间隔

# ── P1-b：会话卡住识别（running 但 turn 超时）──────────────
# 独立游标，避免与 error-scan(15min) 抢行消费新增日志。
STALL_SILENT_MIN = 10          # 超时后静默多久判卡住
STALL_STATE_FILE = STATE_DIR / "session-stall-state.json"
STALL_CURSOR_FILE = STATE_DIR / "session-stall-cursor.json"
STALL_LOG = os.path.expanduser("~/Library/Logs/openclaw/gateway.log")
ERROR_HANDLER_DIR = WORKSPACE / "L2-infra/scripts/error_handler"

# 仅收集需要推送给 Rex 的精简事件；正常巡检保持静默。
NOTIFICATIONS = []


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _log(msg):
    """写日志文件，不进 stdout（避免正常巡检刷屏/推送）。"""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    line = f"[{_now()}] {msg}\n"
    with open(LOG_FILE, "a") as f:
        f.write(line)


def notify(msg):
    """登记一条需要让 Rex 看到的精简通知。"""
    NOTIFICATIONS.append(msg)
    _log(f"NOTIFY: {msg}")


def _run(cmd, timeout=30):
    """运行命令，返回 (stdout, returncode)"""
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip(), r.returncode
    except subprocess.TimeoutExpired:
        return "TIMEOUT", -1
    except Exception as e:
        return str(e), -1


def get_current_task(session_key=""):
    """读取某会话绑定的 active 任务，返回 dict 或 None。

    指定 session_key 时只取该会话任务（多会话隔离）；未命中时回退到
    「全局唯一 active」以兼容旧巡检；仍不唯一则返回 None。
    """
    if session_key:
        out, rc = _run(
            f"python3 {TRACKER_SCRIPT} current --session-key {session_key} --json")
        if rc == 0 and out:
            try:
                data = json.loads(out)
                if data.get("active"):
                    return data
            except json.JSONDecodeError:
                pass
        # fallback: 全局唯一 active（兼容旧单任务巡检）
    out, rc = _run(f"python3 {TRACKER_SCRIPT} current --json")
    if rc != 0 or not out:
        return None
    try:
        data = json.loads(out)
        if not data.get("active"):
            return None
        return data
    except json.JSONDecodeError:
        return None


def increment_fail(task_id, session_key, reason):
    """增加失败计数（按归属条件更新）。"""
    _run(
        f"python3 {TRACKER_SCRIPT} increment-fail "
        f"--task-id {task_id} --session-key {session_key} --reason '{reason}'")


def check_session_failed(session_key, lookback_minutes=30):
    """检查指定会话最近是否失败。返回 (is_failed, last_error, last_run_at)

    新版 CLI: openclaw sessions send/history 已移除,改用 sessions --json 查状态。
    注意: 状态为 running 表示正在执行(不视为失败); failed/error 视为失败。
    """
    cmd = f"openclaw sessions --agent main --json 2>/dev/null"
    out, rc = _run(cmd)
    if rc != 0 or not out:
        return False, None, None
    try:
        data = json.loads(out)
        sessions = data.get("sessions", []) if isinstance(data, dict) else []
        for s in sessions:
            if s.get("key") == session_key:
                status = s.get("status", "")
                # 失败判定: failed/error; running/active 不算失败
                is_failed = status in ("failed", "error")
                updated_at = s.get("updatedAt", 0) / 1000 if s.get("updatedAt") else None
                # 会话有活跃 run 时 status=running,不做失败处理
                if status == "running":
                    return False, "session running", updated_at
                return is_failed, f"status={status}", updated_at
    except Exception:
        pass
    return False, None, None


def find_failed_sessions():
    """查找所有失败的子会话（主会话派生的）"""
    failed = []
    cmd = "openclaw sessions --agent main --json 2>/dev/null"
    out, rc = _run(cmd)
    if rc != 0:
        return failed
    try:
        data = json.loads(out)
        sessions = data.get("sessions", []) if isinstance(data, dict) else []
        for s in sessions:
            status = s.get("status", "")
            if status in ("failed", "error"):
                key = s.get("key", "")
                name = s.get("displayName") or s.get("label") or key
                updated_at = s.get("updatedAt", 0) / 1000
                failed.append({
                    "key": key,
                    "name": name,
                    "status": status,
                    "updated_at": updated_at,
                })
    except:
        pass
    return failed


def wake_session(session_key, task_info, retry_count, reason):
    """通过 sessions_send 唤醒会话，带上恢复提示"""
    task_name = task_info.get("name", "未完成任务")
    task_id = task_info.get("task_id", "")
    phase = task_info.get("phase", "")
    step = task_info.get("step_index", 0)
    total = task_info.get("total_steps", "?")
    progress_entries = task_info.get("progress_entries_recent", [])
    progress_summary = ""
    if progress_entries:
        # 取最近 3 条
        recent = progress_entries[-3:]
        lines = [f"  - {e.get('text', '')}" for e in recent]
        progress_summary = "\n".join(lines)

    message = f"""⚠️ **自动重试（第 {retry_count} 次）**

检测到上次运行失败，自动恢复未完成任务。

**任务**: {task_name} ({task_id})
**当前阶段**: {phase} (步骤 {step}/{total})
**失败原因**: {reason}

**最近进度**:
{progress_summary}

请从断点继续。任务状态已在 tasks.db 更新失败计数，你可以用以下命令查看：
```
python3 L2-infra/components/session-recovery/scripts/task_tracker.py current --session-key {session_key}
```

继续干活。"""

    cmd = f"openclaw agent --agent main --session-key {session_key} --message {json.dumps(message)} --json 2>/dev/null"
    # 新版 CLI: openclaw agent --session-key 唤醒(旧的 sessions send 已移除)
    _log(f"  → 唤醒会话 {session_key} (retry #{retry_count})")
    out, rc = _run(cmd, timeout=30)
    if rc != 0:
        _log(f"  ⚠️ 唤醒失败: {out[:200]}")
        return False
    try:
        result = json.loads(out)
        if result.get("ok"):
            _log(f"  ✅ 唤醒成功")
            return True
        err = result.get("error", {}).get("message", str(result)[:200])
        # 会话忙/排队不算失败
        if "busy" in str(err).lower() or "queue" in str(err).lower():
            _log(f"  ⏳ 会话忙,唤醒已入队: {err[:150]}")
            return True
        _log(f"  ⚠️ 唤醒返回错误: {err[:200]}")
        return False
    except Exception:
        _log(f"  ⚠️ 无法解析唤醒结果: {out[:200]}")
        return False


def _mark_blocked_notified(task_id):
    """记录已对某任务发过 blocked 通知；返回是否为首次。"""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    notified = set()
    if BLOCK_NOTIFY_FILE.exists():
        try:
            notified = set(json.loads(BLOCK_NOTIFY_FILE).get("tasks", []))
        except Exception:
            notified = set()
    first = task_id not in notified
    if first:
        notified.add(task_id)
        BLOCK_NOTIFY_FILE.write_text(json.dumps({"tasks": sorted(notified)}, ensure_ascii=False))
    return first


def check_and_retry(apply=False, session_key="agent:main:main"):
    """主流程：检测指定会话失败并尝试重试。正常巡检静默，只输出关键事件。"""
    _log("=== 会话失败检测 ===")

    # 1. 读该会话绑定的 active 任务
    task = get_current_task(session_key)
    if not task:
        _log("没有进行中的任务，静默跳过")
        return True

    task_id = task.get("task_id")
    fail_count = task.get("failure_count", 0)
    task_name = task.get("name", "")
    _log(f"当前任务: {task_name} ({task_id}), 已失败 {fail_count} 次")

    # 2. 检查是否已达最大重试次数
    # 达到上限是正常终态（等人工介入），非脚本错误 → 返回 True（exit 0）
    # 避免被 OpenClaw 计为 consecutiveErrors 导致自动化自动禁用；仅首次推送提醒
    if fail_count >= MAX_RETRIES:
        _log(f"已达最大重试次数 ({MAX_RETRIES})，停止自动重试，等人工介入")
        if _mark_blocked_notified(task_id):
            notify(f"🛑 任务「{task_name}」已自动重试 {MAX_RETRIES} 次仍失败，已暂停，需人工介入。")
        return True

    # 3. 检查目标会话状态
    is_failed, error, last_run = check_session_failed(session_key)

    # 子会话失败只做信息记录，不触发主会话重试（子会话有自己的任务卡）
    failed_subs = find_failed_sessions()
    if failed_subs:
        _log(f"发现 {len(failed_subs)} 个失败子会话（仅记录，不自动重试）")

    if not is_failed:
        _log("主会话运行正常，无需重试")
        return True

    # 4. 检查最小间隔（距离上次失败）
    if last_run:
        elapsed = datetime.now().timestamp() - last_run
        if elapsed < MIN_RETRY_INTERVAL_MIN * 60:
            _log(f"距上次失败仅 {int(elapsed)}s，小于 {MIN_RETRY_INTERVAL_MIN}min，再等等")
            return True

    # 5. 执行重试
    _log(f"准备重试（当前失败计数: {fail_count}, 上限: {MAX_RETRIES}）")

    if not apply:
        _log("[dry-run] 跳过实际重试，加 --apply 执行")
        return True

    fail_reason = error or "检测到会话运行失败"
    increment_fail(task_id, session_key, fail_reason)

    task["failure_count"] = fail_count + 1
    ok = wake_session(session_key, task, task["failure_count"], fail_reason)
    _log(f"重试触发结果: {'ok' if ok else 'failed'}")
    if ok:
        notify(f"🔄 任务「{task_name}」检测到失败，已自动重试（第 {task['failure_count']} 次）。")
    else:
        notify(f"⚠️ 任务「{task_name}」失败且自动唤醒未成功，需人工查看。")
    return True


def detect_stalled_sessions(auto_wake=False, session_key="agent:main:main"):
    """检测"running 但 turn 超时卡住"的会话（P1-b）。

    独立游标 + 跨轮状态机（stall_detect.py）——不消费 error-scan 的增量行，
    避免两个巡检器抢行。默认只通知不自动代跑；--auto-wake 才唤醒会话。
    无任务绑定的卡住仅记录日志，不通知（避免噪音）。
    """
    try:
        import stall_detect  # 同目录
        if str(ERROR_HANDLER_DIR) not in sys.path:
            sys.path.insert(0, str(ERROR_HANDLER_DIR))
        from log_cursor import LogCursorStore
    except Exception as e:
        _log(f"stall detect init failed: {e}")
        return

    # 增量读取 gateway 日志（独立游标）
    try:
        cursor = LogCursorStore(str(STALL_CURSOR_FILE))
        lines = cursor.read_new_lines(STALL_LOG)
        cursor.save()
    except Exception as e:
        _log(f"stall detect cursor failed: {e}")
        return

    # 更新跨轮状态机
    state = {}
    try:
        if STALL_STATE_FILE.exists():
            state = json.loads(STALL_STATE_FILE.read_text())
    except Exception:
        state = {}
    new_state = stall_detect.update_stall_state(state, lines)
    try:
        STALL_STATE_FILE.write_text(json.dumps(new_state, ensure_ascii=False))
    except Exception:
        pass

    stalled = stall_detect.stalled_sessions(
        new_state, datetime.now(), silent_min=STALL_SILENT_MIN)
    if not stalled:
        return

    # 按任务归属决定通知 vs 仅记录
    task = get_current_task(session_key)
    task_sessions = set()
    if task and task.get("session_key"):
        task_sessions.add(task["session_key"])
    for key, evidence in stalled:
        if key in task_sessions and task:
            notify(f"⚠️ 会话 {key} 疑似卡住（LLM 超时后静默 ≥ {STALL_SILENT_MIN}min），"
                   f"任务可能中断：{evidence[:120]}")
            if auto_wake:
                _log(f"  → auto-wake {key}")
                wake_session(key, task, int(task.get("failure_count", 0)) + 1,
                             "stall detected (LLM timeout)")
        else:
            _log(f"会话 {key} 疑似卡住（无任务绑定或非当前任务，仅记录）: {evidence[:120]}")


def main():

    parser = argparse.ArgumentParser(description="会话失败自动重试检测器（正常巡检静默）")
    parser.add_argument("--apply", action="store_true", help="实际执行重试（默认 dry-run）")
    parser.add_argument("--session", default="agent:main:main", help="要检测的会话 key")
    parser.add_argument("--auto-wake", action="store_true",
                        help="卡住会话自动唤醒（默认只通知，防重复副作用）")
    args = parser.parse_args()

    try:
        ok = check_and_retry(apply=args.apply, session_key=args.session)
        # P1-b：卡住识别默认只通知；--auto-wake 才唤醒（默认保守，防重复副作用）
        detect_stalled_sessions(auto_wake=args.auto_wake, session_key=args.session)
        # 仅输出关键通知；无事件则零输出（不推送）
        if NOTIFICATIONS:
            print("\n".join(NOTIFICATIONS))
        sys.exit(0 if ok else 1)
    except Exception as e:
        _log(f"检测脚本异常: {e}")
        import traceback
        _log(traceback.format_exc())
        print(f"⚠️ 会话重试检测脚本异常: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
