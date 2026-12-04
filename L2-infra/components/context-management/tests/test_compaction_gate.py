#!/usr/bin/env python3
"""compaction-gate 回归测试：把「压缩静默失败」变成可判定的退出码。

覆盖：
1. 干净日志 → ok(rc=0)
2. 窗口内失败达阈值且无成功补偿 → alert(rc=1)
3. 失败后窗口内有成功补偿 → ok(rc=0)（2026-11-26 修复：补偿判定此前形同虚设）
4. 失败数达 2×阈值 → critical(rc=2)
5. safeguard 截断事件被统计但不单独升级状态
6. --fix 对告警会话发起 compact（stub 掉 subprocess）
7. state 落盘全局成功（修复 remember_success 死代码）
8. --exclude 跳过前台会话（agent:main:main）
9. --fix-cooldown-minutes 冷却期内不重复 fix
10. --silent-ok 空输出（供 automation 投递抑制）
"""

import contextlib
import importlib.util
import io
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "compaction_gate.py"
TZ8 = timezone(timedelta(hours=8))


def _load():
    spec = importlib.util.spec_from_file_location("compaction_gate", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _iso(dt: datetime) -> str:
    return dt.astimezone(TZ8).isoformat(timespec="milliseconds")


def _diag(ts, key, diag, outcome="failed", detail="Session_maintenance_yielded_to_a_foreground_turn"):
    return (
        f"{ts} [agent/embedded] [compaction-diag] end runId=r1 sessionKey={key} "
        f"diagId={diag} trigger=budget provider=p/m attempt=1 maxAttempts=1 "
        f"outcome={outcome} reason=unknown detail={detail} durationMs=1000"
    )


def _ok_line(ts, model="model-scheduling/auto"):
    return f"{ts} [agent/embedded] auto-compaction succeeded for {model}; retrying prompt"


def _guard(ts):
    return (
        f"{ts} [compaction-safeguard] Compaction safeguard: "
        f"finalized artifact truncated; loss=summary-tail"
    )


def _write_log(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _run(mod, log_path: Path, state_dir: Path, *extra):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = mod.main(
            ["--log", str(log_path), "--state-dir", str(state_dir), *extra]
        )
    return rc, buf.getvalue()


def test_clean_is_ok(tmp_path):
    mod = _load()
    log = tmp_path / "gw.log"
    _write_log(log, [_ok_line(_iso(datetime.now(TZ8)))])
    rc, out = _run(mod, log, tmp_path)
    assert rc == 0, out


def test_failures_without_recovery_alert(tmp_path):
    mod = _load()
    now = datetime.now(TZ8)
    log = tmp_path / "gw.log"
    _write_log(
        log,
        [
            _diag(_iso(now - timedelta(minutes=30)), "agent:main:main", "cmp-a"),
            _diag(_iso(now - timedelta(minutes=10)), "agent:main:main", "cmp-b"),
        ],
    )
    rc, out = _run(mod, log, tmp_path)
    assert rc == 1, out


def test_recovery_after_failure_is_ok(tmp_path):
    mod = _load()
    now = datetime.now(TZ8)
    log = tmp_path / "gw.log"
    _write_log(
        log,
        [
            _diag(_iso(now - timedelta(minutes=30)), "agent:main:main", "cmp-a"),
            _ok_line(_iso(now - timedelta(minutes=5))),
        ],
    )
    rc, out = _run(mod, log, tmp_path)
    # 成功晚于最近失败 → 已补偿 → ok（修复前此断言只能接受 rc in (0,1)）。
    assert rc == 0, out


def test_double_threshold_is_critical(tmp_path):
    mod = _load()
    now = datetime.now(TZ8)
    log = tmp_path / "gw.log"
    _write_log(
        log,
        [
            _diag(_iso(now - timedelta(minutes=40 - i)), "agent:main:main", f"cmp-{i}")
            for i in range(4)
        ],
    )
    rc, out = _run(mod, log, tmp_path)
    assert rc == 2, out


def test_truncation_counted_but_not_escalating(tmp_path):
    mod = _load()
    now = datetime.now(TZ8)
    log = tmp_path / "gw.log"
    _write_log(log, [_guard(_iso(now - timedelta(minutes=2)))])
    rc, out = _run(mod, log, tmp_path, "--json")
    assert rc == 0, out
    payload = json.loads(out)
    assert len(payload["truncation_events"]) == 1


def test_fix_invokes_compact_only_when_alert(tmp_path, monkeypatch=None):
    mod = _load()
    now = datetime.now(TZ8)
    log = tmp_path / "gw.log"
    _write_log(
        log,
        [
            _diag(_iso(now - timedelta(minutes=20)), "agent:main:main", "cmp-a"),
            _diag(_iso(now - timedelta(minutes=5)), "agent:main:main", "cmp-b"),
        ],
    )
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)

        class R:
            returncode = 0
            stdout = "ok"
            stderr = ""

        return R()

    monkeypatch = monkeypatch or _MonkeyPatch()
    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    rc, out = _run(mod, log, tmp_path, "--fix")
    assert any("sessions" in c and "compact" in c for c in calls), calls
    monkeypatch.undo()


class _MonkeyPatch:
    """极简 stub：无 pytest 时也能跑 __main__ 路径。"""

    def __init__(self):
        self._undo = []

    def setattr(self, target, name, value):
        self._undo.append((target, name, getattr(target, name)))
        setattr(target, name, value)

    def undo(self):
        for target, name, old in reversed(self._undo):
            setattr(target, name, old)


def test_state_persists_global_success(tmp_path):
    """修复死代码：窗口内成功必须落盘 state（此前 remember_success 从未被调用）。"""
    mod = _load()
    now = datetime.now(TZ8)
    log = tmp_path / "gw.log"
    _write_log(log, [_ok_line(_iso(now - timedelta(minutes=5)))])
    _run(mod, log, tmp_path)
    state_path = tmp_path / "compaction-gate-state.json"
    assert state_path.exists(), "state 文件应已落盘"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert "*global*" in state["last_success"]


def test_fix_excludes_main_session(tmp_path, monkeypatch=None):
    """--exclude 必须跳过前台会话：只修 dashboard，不碰 agent:main:main。"""
    mod = _load()
    now = datetime.now(TZ8)
    log = tmp_path / "gw.log"
    _write_log(
        log,
        [
            _diag(_iso(now - timedelta(minutes=30)), "agent:main:main", "cmp-m1"),
            _diag(_iso(now - timedelta(minutes=20)), "agent:main:main", "cmp-m2"),
            _diag(_iso(now - timedelta(minutes=15)), "agent:main:dashboard:x", "cmp-d1"),
            _diag(_iso(now - timedelta(minutes=5)), "agent:main:dashboard:x", "cmp-d2"),
        ],
    )
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)

        class R:
            returncode = 0
            stdout = "ok"
            stderr = ""

        return R()

    monkeypatch = monkeypatch or _MonkeyPatch()
    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    _run(mod, log, tmp_path, "--fix", "--exclude", "agent:main:main")
    compacted = [c for c in calls if "compact" in c]
    assert len(compacted) == 1, calls
    assert any("agent:main:dashboard:x" in c for c in compacted[0]), compacted
    assert "--agent" in compacted[0] and "main" in compacted[0], compacted
    monkeypatch.undo()


def test_fix_cooldown_blocks_rerun(tmp_path, monkeypatch=None):
    """冷却期内不得对同一会话重复 fix（fix 失败也记录尝试，防止反复打）。"""
    mod = _load()
    now = datetime.now(TZ8)
    log = tmp_path / "gw.log"
    _write_log(
        log,
        [
            _diag(_iso(now - timedelta(minutes=30)), "agent:main:dashboard:x", "cmp-d1"),
            _diag(_iso(now - timedelta(minutes=20)), "agent:main:dashboard:x", "cmp-d2"),
        ],
    )
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)

        class R:
            returncode = 1
            stdout = ""
            stderr = "compact failed"

        return R()

    monkeypatch = monkeypatch or _MonkeyPatch()
    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    _run(mod, log, tmp_path, "--fix")
    assert len([c for c in calls if "compact" in c]) == 1
    _run(mod, log, tmp_path, "--fix")
    assert len([c for c in calls if "compact" in c]) == 1, "冷却期内不得重复 fix"
    monkeypatch.undo()


def test_silent_ok_suppresses_output(tmp_path):
    """--silent-ok：ok 且无修复动作时零输出（automation 空输出抑制投递）。"""
    mod = _load()
    now = datetime.now(TZ8)
    log = tmp_path / "gw.log"
    _write_log(log, [_ok_line(_iso(now - timedelta(minutes=5)))])
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = mod.main(["--log", str(log), "--state-dir", str(tmp_path), "--silent-ok"])
    assert rc == 0
    assert buf.getvalue().strip() == ""


if __name__ == "__main__":
    import tempfile

    failures = 0
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in tests:
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            kw = {"monkeypatch": _MonkeyPatch()} if fn.__code__.co_argcount > 1 else {}
            try:
                fn(tmp, **kw)
                print(f"✅ {fn.__name__}")
            except AssertionError as exc:
                failures += 1
                print(f"❌ {fn.__name__}: {exc}")
    print("全部通过" if not failures else f"{failures} 个失败")
    sys.exit(1 if failures else 0)


# ---------- 2026-12-04: midturn-overflow（轮内溢出）检测 ----------

def _overflow_line(ts, run_id="r9", session_key="agent:main:subagent:abc123"):
    return (
        f"{ts} [agent/embedded] embedded run agent end: runId={run_id} "
        f"isError=true model=auto provider=model-scheduling "
        f"error=Context overflow: prompt too large for the model. "
        f"Try /reset (or /new) to start a fresh session, or use a larger-context model. "
        f"rawError=Context overflow: prompt too large for the model (mid-turn precheck). "
        f"sessionKey={session_key}"
    )


def test_midturn_overflow_single_event_is_alert(tmp_path):
    """轮内溢出一次即 alert（等效达到阈值）—— 任务直接中断，比普通失败更重。"""
    log = tmp_path / "gateway.log"
    now = datetime.now(timezone.utc)
    _write_log(log, [_overflow_line(_iso(now - timedelta(minutes=1)))])
    mod = _load()
    report = mod.build_report(log, now=now, window_minutes=60, threshold=2)
    assert report["overall"] == "alert"
    s = report["sessions"][0]
    assert s["status"] == "alert"
    assert s["overflow_count"] == 1
    assert any(f["reason"] == "midturn-context-overflow" for f in s["failures"])


def test_midturn_overflow_twice_is_critical(tmp_path):
    """两次轮内溢出 → 达到 2×阈值 → critical。"""
    log = tmp_path / "gateway.log"
    now = datetime.now(timezone.utc)
    lines = [
        _overflow_line(_iso(now - timedelta(minutes=10)), run_id="r1"),
        _overflow_line(_iso(now - timedelta(minutes=2)), run_id="r2"),
    ]
    _write_log(log, lines)
    mod = _load()
    report = mod.build_report(log, now=now, window_minutes=60, threshold=2)
    assert report["overall"] == "critical"
    assert report["sessions"][0]["status"] == "critical"


def test_midturn_overflow_ignored_outside_window(tmp_path):
    """窗口外溢出不计入。"""
    log = tmp_path / "gateway.log"
    now = datetime.now(timezone.utc)
    _write_log(log, [_overflow_line(_iso(now - timedelta(hours=2)))])
    mod = _load()
    report = mod.build_report(log, now=now, window_minutes=60, threshold=2)
    assert report["overall"] == "ok"
    assert report["overflow_events"] == []


def test_midturn_overflow_session_key_attributed(tmp_path):
    """真实日志格式：sessionKey 在 error= 之后，必须归到该会话而非 unknown。"""
    log = tmp_path / "gateway.log"
    now = datetime.now(timezone.utc)
    line = (
        f"{_iso(now - timedelta(minutes=1))} [agent/embedded] "
        "embedded run agent end: runId=c4643a9b isError=true model=auto "
        "provider=model-scheduling error=Context overflow: prompt too large for "
        "the model. rawError=Context overflow: prompt too large for the model "
        "(mid-turn precheck). sessionKey=agent:main:main"
    )
    _write_log(log, [line])
    mod = _load()
    report = mod.build_report(log, now=now, window_minutes=60, threshold=2)
    keys = [s["session_key"] for s in report["sessions"]]
    assert "agent:main:main" in keys
    assert "unknown" not in keys
    main = [s for s in report["sessions"] if s["session_key"] == "agent:main:main"][0]
    assert main["overflow_count"] == 1
