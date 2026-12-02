#!/usr/bin/env python3
"""utc_timestamp_check 回归测试。

核心保证：用本地时钟 strftime 硬编码 +00:00（伪 UTC）必须被硬失败拦住；
真 UTC（datetime.now(timezone.utc)）与真实偏移（%z）不得误伤。
事故依据：2026-12-02 model-scheduling 健康时间戳写到未来 8h，TTL 锁死 ~9h，
DNS 闪断后 Auto fallback 链塌缩，新会话 HTTP 402（提交 1a405fd）。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import utc_timestamp_check as utc


# ── 纯逻辑：AST 扫描口径 ───────────────────────────────────────

def test_time_strftime_fake_utc_detected(tmp_path):
    f = tmp_path / "a.py"
    f.write_text(
        'import time\n'
        'ts = time.strftime("%Y-%m-%dT%H:%M:%S+00:00")\n',
        encoding="utf-8",
    )
    hits = utc.scan_file(f)
    assert len(hits) == 1 and hits[0][0] == 2


def test_datetime_now_strftime_fake_utc_detected(tmp_path):
    f = tmp_path / "a.py"
    f.write_text(
        'from datetime import datetime\n'
        'ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S+00:00")\n',
        encoding="utf-8",
    )
    hits = utc.scan_file(f)
    assert len(hits) == 1 and hits[0][0] == 2


def test_real_utc_isoformat_not_flagged(tmp_path):
    f = tmp_path / "a.py"
    f.write_text(
        'from datetime import datetime, timezone\n'
        'ts = datetime.now(timezone.utc).isoformat(timespec="seconds")\n'
        'ts2 = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")\n',
        encoding="utf-8",
    )
    # 接收者带 timezone.utc = 真 UTC，即使硬标 +00:00 也正确，不得误伤。
    assert utc.scan_file(f) == []


def test_datetime_today_fake_utc_detected(tmp_path):
    f = tmp_path / "a.py"
    f.write_text(
        'from datetime import datetime\n'
        'ts = datetime.today().strftime("%Y-%m-%dT%H:%M:%S+00:00")\n',
        encoding="utf-8",
    )
    hits = utc.scan_file(f)
    assert len(hits) == 1 and hits[0][0] == 2


def test_variable_receiver_not_flagged(tmp_path):
    # 接收者是变量，无法静态证明是本地时钟 → 不拦（宁可不报也不误伤）
    f = tmp_path / "a.py"
    f.write_text(
        'ts = some_dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")\n',
        encoding="utf-8",
    )
    assert utc.scan_file(f) == []


def test_percent_z_real_offset_not_flagged(tmp_path):
    f = tmp_path / "a.py"
    f.write_text(
        'import time\n'
        'ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")  # 真实本地偏移，自洽\n',
        encoding="utf-8",
    )
    assert utc.scan_file(f) == []


def test_no_timezone_display_strftime_not_flagged(tmp_path):
    f = tmp_path / "a.py"
    f.write_text(
        'from datetime import datetime\n'
        'name = datetime.now().strftime("%Y-%m-%d")  # 文件名/展示，不参与 TTL\n',
        encoding="utf-8",
    )
    assert utc.scan_file(f) == []


def test_syntax_error_file_skipped(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("def oops(:\n", encoding="utf-8")
    assert utc.scan_file(f) == []


# ── allowlist ──────────────────────────────────────────────────

def test_load_allowlist_parses_file_and_fileline(tmp_path):
    f = tmp_path / "allow.txt"
    f.write_text(
        "# 注释\n"
        "\n"
        "comp/x.py:42 # 固化 UTC 夹具\n"
        "comp/y.py\n",
        encoding="utf-8",
    )
    assert utc.load_allowlist(f) == {"comp/x.py:42", "comp/y.py"}


def test_allowlist_suppresses_violation(tmp_path):
    f = tmp_path / "a.py"
    f.write_text('import time\nts = time.strftime("%H:%M:%S+00:00")\n', encoding="utf-8")
    allow = {"a.py:2"}
    violations, allowed = utc.scan(tmp_path, ["a.py"], allow)
    assert violations == []
    assert allowed == ["a.py:2"]


# ── 真实 git 仓库端到端（暂存区口径）──────────────────────────

def _git(repo: Path, *args: str) -> None:
    import subprocess
    subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True)


def test_staged_fake_utc_blocked_in_real_git_repo(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q")
    bad = repo / "bad.py"
    bad.write_text(
        'import time\nx = time.strftime("%Y-%m-%dT%H:%M:%S+00:00")\n',
        encoding="utf-8",
    )
    good = repo / "good.py"
    good.write_text(
        'from datetime import datetime, timezone\n'
        'x = datetime.now(timezone.utc).isoformat()\n',
        encoding="utf-8",
    )
    _git(repo, "add", "bad.py", "good.py")

    # 无 allowlist → 阻断
    assert utc.main(["--repo", str(repo), "--allowlist", str(tmp_path / "none")]) == 1

    allow = tmp_path / "allow.txt"
    allow.write_text("bad.py:2 # 刻意 UTC 常量\n", encoding="utf-8")
    assert utc.main(["--repo", str(repo), "--allowlist", str(allow)]) == 0


# ── 防复发：本仓全仓基线必须永远为 0 违规 ─────────────────────

def test_repo_baseline_has_zero_fake_utc():
    rc = utc.main(["--all"])
    assert rc == 0, "全仓存在伪 UTC 写法：改用真 UTC 或登记 utc-timestamp.allowlist"
