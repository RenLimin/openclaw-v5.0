#!/usr/bin/env python3
"""隔离测试脚本防误触门禁（2026-12-08 事故门禁）

背景事故：自测脚本用 `$$` 跨 exec 调用取临时目录（PID 每次不同）→ `cd /tmp/rule-self-test-<新PID>`
失败后脚本未 set -e → 在错误 cwd（真实主仓）继续执行 → 覆盖 registry.yaml（52KB→17B）+ 删除 .gitignore。

门禁职责（对新增/修改的 .sh / shell 测试脚本）：
  1. 必须含 `set -euo pipefail`（或等价 `set -eu` + `set -o pipefail`）——cd 失败/命令失败即终止
  2. 出现 `cd "$T"` / `cd "$TESTDIR"` / `cd "${TESTDIR"` 等临时目录跳转时，必须带 `|| exit` 保护
     （cd 失败不得继续执行）
  3. 出现 `> file` / `rm -rf` / `rm -f` / `git checkout` 等写操作时，必须位于 `cd` 保护之后
     （不强制顺序，但 cd 失败即 exit 已保证不会打到错误 cwd）

判定：
  - 通过 = exit 0
  - 命中任一违规 = exit 1（阻断提交）

用法：
  python3 isolation_test_safety_check.py              # 全仓扫描（pre-commit 全量）
  python3 isolation_test_safety_check.py --staged     # 只扫暂存区
  python3 isolation_test_safety_check.py --path X     # 指定文件
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent  # L2-infra/components/config → workspace

# 被检查的文件类型：shell 测试脚本
TARGET_SUFFIXES = (".sh", ".bash", ".zsh")
# 跳过目录
SKIP_DIRS = {".git", "node_modules", "__pycache__", "venv", ".venv", "tests/output"}

SETE_PATTERNS = [
    re.compile(r"\bset\s+-[a-z]*e[a-z]*\b"),              # set -e / set -eu / set -euo
    re.compile(r"\bset\s+-o\s+pipefail\b"),               # set -o pipefail
]

CD_PROTECT_PATTERN = re.compile(
    r"\bcd\s+[\"']?(?:\$[A-Za-z_][A-Za-z0-9_]*|\$\{[A-Za-z_][A-Za-z0-9_]*\}|/tmp/)[\"']?(?:\s+\|\|\s+(?:exit|return)\b)?",
)
# cd 后带 || exit / || return 视为保护
CD_UNPROTECTED_PATTERN = re.compile(
    r"\bcd\s+[\"']?(?:\$[A-Za-z_][A-Za-z0-9_]*|\$\{[A-Za-z_][A-Za-z0-9_]*\}|/tmp/)[\"']?\s*(?:\n|;|&&)",
)


def get_changed_scripts(staged: bool) -> list[Path]:
    """收集待检查的脚本路径。"""
    if staged:
        out = subprocess.run(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
            capture_output=True, text=True, cwd=REPO_ROOT,
        )
        names = out.stdout.splitlines()
    else:
        out = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard"],
            capture_output=True, text=True, cwd=REPO_ROOT,
        )
        names = out.stdout.splitlines()
        # 全仓模式也检查已跟踪的 shell 脚本
        out2 = subprocess.run(
            ["git", "ls-files"], capture_output=True, text=True, cwd=REPO_ROOT,
        )
        names = list(set(names) | set(out2.stdout.splitlines()))

    paths = []
    for n in names:
        p = REPO_ROOT / n
        if not p.is_file() or not p.name.endswith(TARGET_SUFFIXES):
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        # 只关注测试类脚本（文件名含 test / 路径含 tests / 以 run_ 开头）
        if "test" not in p.name.lower() and "tests" not in str(p).lower() and not p.name.startswith("run_"):
            continue
        paths.append(p)
    return paths


def check_script(path: Path) -> list[str]:
    """检查单个脚本，返回违规列表。"""
    violations: list[str] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [f"无法读取: {exc}"]

    # 1. set -euo pipefail 检查（对包含 cd 的脚本）
    if "cd " in text or "cd\t" in text:
        has_sete = any(p.search(text) for p in SETE_PATTERNS)
        if not has_sete:
            violations.append(f"缺少 set -euo pipefail（含 cd 的测试脚本必须 cd 失败即终止）")

    # 2. cd 保护检查：cd 到临时目录后必须 || exit/return
    for m in CD_UNPROTECTED_PATTERN.finditer(text):
        # 跳过注释行
        line_start = text.rfind("\n", 0, m.start()) + 1
        line = text[line_start:m.start()]
        if line.lstrip().startswith("#"):
            continue
        # 后面没跟 || exit/return 即违规
        after = text[m.end():m.end() + 60]
        if not re.search(r"\|\|\s*(exit|return)", after):
            violations.append(f"第 {text.count(chr(10), 0, m.start()) + 1} 行: cd 到临时目录后未带 || exit 保护")

    # 3. 裸相对路径写操作检查（cd 失败时打到错误 cwd）
    # 注意：字符类必须排除换行符 ([^\n>] 而非 [^>])，否则会跨行吃到后面行的 >
    for m in re.finditer(r"^\s*(?:echo\s+[^\n>]*>|cat\s+[^\n>]*>|cp\s+[^\n\s]+\s+\.|rm\s+-rf\s+\.?[a-zA-Z])", text, re.M):
        line_no = text.count("\n", 0, m.start()) + 1
        line_txt = m.group(0)
        # 排除安全场景：目标是 $TESTDIR/$T//tmp/ 等绝对路径变量
        full_line = text[text.rfind("\n", 0, m.start()) + 1:text.find("\n", m.end())]
        if re.search(r"\$TESTDIR|\$T\b|/tmp/|\$\{[A-Z_]+\}", full_line):
            continue
        violations.append(f"第 {line_no} 行: 疑似裸相对路径写操作 '{line_txt.strip()[:60]}'（应使用绝对路径 $TESTDIR/...）")

    return violations


def main() -> int:
    ap = argparse.ArgumentParser(description="隔离测试脚本防误触门禁")
    ap.add_argument("--staged", action="store_true", help="只扫暂存区")
    ap.add_argument("--path", type=str, help="指定文件检查")
    args = ap.parse_args()

    if args.path:
        paths = [REPO_ROOT / args.path]
    else:
        paths = get_changed_scripts(args.staged)

    if not paths:
        print("✅ 隔离测试防误触：无 shell 测试脚本需要检查")
        return 0

    all_violations: dict[str, list[str]] = {}
    for p in paths:
        v = check_script(p)
        if v:
            try:
                label = str(p.relative_to(REPO_ROOT))
            except ValueError:
                label = str(p)
            all_violations[label] = v

    if all_violations:
        print("❌ 隔离测试防误触门禁失败（cd 失败必须终止，禁止在错误 cwd 写真实仓库）:")
        for f, vs in all_violations.items():
            print(f"  {f}:")
            for v in vs:
                print(f"    - {v}")
        print("\n修复要求: set -euo pipefail + cd \"$TESTDIR\" || exit 1 + 绝对路径写操作")
        return 1

    print(f"✅ 隔离测试防误触：检查 {len(paths)} 个 shell 测试脚本，全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
