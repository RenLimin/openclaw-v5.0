#!/usr/bin/env python3
"""tracked_artifact_check 回归测试。

核心保证：「已跟踪但命中 .gitignore」的文件（force-add 生成物/客户数据信号）
必须被硬失败拦住；两类合法例外（.gitignore 本体、allowlist 登记项）不误伤。
事故依据：office 48 测试产物 / bdms 2 日志 / contract 20 客户合同文件
（2026-12-01，提交 5fb74ba / 933c71b / 56dc388）。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tracked_artifact_check as tac


# ── 纯逻辑：分类口径 ───────────────────────────────────────────

def test_classify_violations_vs_exemptions():
    tracked = [
        "MEMORY.md",                                  # allowlist
        "memory/2026-09-03.md",                       # allowlist
        "comp/tests/output/.gitignore",               # 规则本体，自匹配 *
        "comp/output/client_report.xlsx",             # 违规：客户生成物
        "comp/run/app.log",                           # 违规：运行时日志
    ]
    allow = {"MEMORY.md": "刻意", "memory/2026-09-03.md": "先例"}
    violations, allowed, carriers = tac.classify(tracked, allow)
    assert violations == ["comp/output/client_report.xlsx", "comp/run/app.log"]
    assert sorted(allowed) == ["MEMORY.md", "memory/2026-09-03.md"]
    assert carriers == ["comp/tests/output/.gitignore"]


def test_gitignore_carrier_structurally_exempt_without_allowlist():
    # 即使 allowlist 为空，.gitignore 本体也不得报警
    v, a, c = tac.classify(["x/output/.gitignore"], {})
    assert v == [] and a == [] and c == ["x/output/.gitignore"]


# ── allowlist 解析 ─────────────────────────────────────────────

def test_load_allowlist_parses_paths_and_reasons(tmp_path):
    f = tmp_path / "allow.txt"
    f.write_text(
        "# 整行注释\n"
        "\n"
        "MEMORY.md # 主记忆\n"
        "memory/2026-09-03.md\n",
        encoding="utf-8",
    )
    entries = tac.load_allowlist(f)
    assert entries == {"MEMORY.md": "主记忆", "memory/2026-09-03.md": ""}


def test_load_allowlist_missing_file_is_empty(tmp_path):
    assert tac.load_allowlist(tmp_path / "nope") == {}


def test_load_allowlist_bad_line_raises(tmp_path):
    f = tmp_path / "allow.txt"
    f.write_text("   bad line with spaces\n", encoding="utf-8")
    try:
        tac.load_allowlist(f)
    except ValueError as e:
        assert "无法解析" in str(e)
    else:
        raise AssertionError("非法行必须抛错")


# ── 真实 git 仓库端到端（tmp repo）─────────────────────────────

def _git(repo: Path, *args: str) -> None:
    import subprocess
    subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True)


def test_force_added_artifact_detected_in_real_git_repo(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q")
    # 规则声明 output/ 不该入库
    (repo / ".gitignore").write_text("output/\n", encoding="utf-8")
    out = repo / "output"
    out.mkdir()
    (out / "client.xlsx").write_bytes(b"fake")
    # 规则本体放在 output 内（内容 *），自匹配但必须结构性豁免
    (out / ".gitignore").write_text("*\n", encoding="utf-8")
    _git(repo, "add", "-f", "output/client.xlsx", "output/.gitignore")

    # 无 allowlist → xlsx 违规
    assert tac.main(["--repo", str(repo), "--allowlist", str(tmp_path / "none")]) == 1

    # 登记 xlsx 为刻意保留 → 通过
    allow = tmp_path / "allow.txt"
    allow.write_text("output/client.xlsx # 测试例外\n", encoding="utf-8")
    assert tac.main(["--repo", str(repo), "--allowlist", str(allow)]) == 0


# ── 防复发：本仓基线必须永远为 0 违规 ──────────────────────────

def test_repo_baseline_has_zero_violations():
    rc = tac.main([])
    assert rc == 0, "仓库存在 tracked-but-ignored 文件：git rm --cached 脱管或登记 allowlist"
