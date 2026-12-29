#!/usr/bin/env python3
"""tracked-but-ignored 门禁 —— 防止生成物 / 客户数据被 force-add 入库。

为什么需要它（事故三连，2026-11 ~ 2026-12）
-------------------------------------------
同一个根因反复出现：文件已经写进 `.gitignore`（意思是「这类东西不该入库」），
但历史上用 `git add -f` / 共享 index 污染把它们塞进了版本库：

  1. 2026-12-01 office-generation/tests/output/ 48 个测试产物 force-add，每次
     pytest 同秒重写 → 永久脏工作树（提交 5fb74ba 脱管）。
  2. 2026-12-01 bdms 两个运行时日志 force-add（提交 933c71b 脱管）。
  3. 2026-12-01 contract-approval/output/ 20 个**真实客户合同 OCR 文本/审计
     报告** force-add（提交 56dc388 脱管）。
  4. 2026-12-02 revenue-recognition/output/ 客户报表 xlsx + 3 个零引用 .bak
     同型脱管。

规则说「不该跟踪」、文件却在版本库里 = 自相矛盾。`git ls-files -i -c` 正是这个
矛盾的机器信号，pre-commit step 10 用它 fail-closed。

两类**结构性合法例外**（不报警）：
  - 任何 `.gitignore` 本体：忽略规则载体（如 output/.gitignore 内容为 `*` 时
    会自匹配），它不是生成物；
  - allowlist 中逐行精确登记、附理由的刻意保留项（见
    tracked-artifact.allowlist，如 MEMORY.md 历史刻意入库）。

用法
----
    python3 tracked_artifact_check.py                 # 全仓检查（pre-commit 用）
    python3 tracked_artifact_check.py --json          # 结构化输出
    python3 tracked_artifact_check.py --repo <path>   # 指定仓库（测试用）
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ALLOWLIST = Path(__file__).resolve().parent / "tracked-artifact.allowlist"

_ALLOW_RE = re.compile(r"^(\S+)(?:\s+#\s*(.+))?$")


def list_tracked_ignored(repo: Path) -> list[str]:
    """返回仓库中「已跟踪且命中 .gitignore 规则」的路径（-z：原样保留中文路径）。"""
    p = subprocess.run(
        ["git", "ls-files", "-i", "-c", "--exclude-standard", "-z"],
        cwd=repo, capture_output=True,
    )
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace").strip() or "git ls-files 失败")
    return [b.decode("utf-8") for b in p.stdout.split(b"\x00") if b]


def load_allowlist(path: Path) -> dict[str, str]:
    """逐行 `相对路径 [# 理由)`；空行/整行注释跳过。路径精确匹配，不支持 glob。"""
    entries: dict[str, str] = {}
    if not path.is_file():
        return entries
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = _ALLOW_RE.match(s)
        if not m:
            raise ValueError(f"{path}:{i}: 无法解析（应为 `路径 [# 理由]`）: {line!r}")
        entries[m.group(1)] = (m.group(2) or "").strip()
    return entries


def is_rule_carrier(path: str) -> bool:
    """`.gitignore` 本体是忽略规则载体，结构性豁免（output/.gitignore 会自匹配）。"""
    return Path(path).name == ".gitignore"


def list_changed_files(repo: Path, base: str, head: str) -> list[str]:
    """range 模式变更集（三点 diff，与 asset_gate.git_diff_files 同口径，-z 保中文）。"""
    p = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=ACMR", "-z", f"{base}...{head}"],
        cwd=repo, capture_output=True,
    )
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace").strip() or "git diff 失败")
    return [b.decode("utf-8") for b in p.stdout.split(b"\x00") if b]


def classify(tracked: list[str], allow: dict[str, str], scope: set[str] | None = None):
    """把 tracked-but-ignored 分成 (违规, 刻意保留, 规则载体) 三类。

    scope 非 None（range 模式）时，只判定变更集内的路径；范围外矛盾不问责本次提交。
    """
    violations, allowed, carriers = [], [], []
    for p in tracked:
        if scope is not None and p not in scope:
            continue
        if is_rule_carrier(p):
            carriers.append(p)
        elif p in allow:
            allowed.append(p)
        else:
            violations.append(p)
    return violations, allowed, carriers


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="tracked-but-ignored 生成物门禁")
    ap.add_argument("--repo", default=str(REPO_ROOT), help="仓库根（默认自动探测）")
    ap.add_argument("--allowlist", default=str(DEFAULT_ALLOWLIST), help="刻意保留清单")
    ap.add_argument("--json", action="store_true", help="结构化输出")
    ap.add_argument("--changed-base", default=None, help="range 模式：区间起点 ref")
    ap.add_argument("--changed-head", default=None, help="range 模式：区间终点 ref")
    args = ap.parse_args(argv)

    repo = Path(args.repo)
    allow = load_allowlist(Path(args.allowlist))
    tracked = list_tracked_ignored(repo)

    scope = None
    changed_count = 0
    if args.changed_base or args.changed_head:
        if not (args.changed_base and args.changed_head):
            print("❌ --changed-base 与 --changed-head 必须同时提供")
            return 2
        changed = list_changed_files(repo, args.changed_base, args.changed_head)
        changed_count = len(changed)
        scope = set(changed)

    violations, allowed, carriers = classify(tracked, allow, scope)

    # allowlist 里登记了但仓库里实际不命中的路径 = 陈旧条目，提示清理
    stale = sorted(p for p in allow if p not in tracked)

    if args.json:
        print(json.dumps({
            "tracked_ignored": len(tracked),
            "range_scoped": scope is not None,
            "changed_count": changed_count,
            "violations": sorted(violations),
            "allowlisted": sorted(allowed),
            "rule_carriers": sorted(carriers),
            "stale_allowlist": stale,
        }, ensure_ascii=False, indent=2))
        return 1 if violations else 0

    for p in sorted(violations):
        print(f"❌ {p}: 已跟踪但命中 .gitignore —— force-add 生成物/客户数据信号")
    if violations:
        print("")
        print(f"❌ tracked-but-ignored 门禁失败：{len(violations)} 个文件自相矛盾。")
        print("   规则已声明「不该入库」，文件却在版本库（多为 git add -f / index 污染）。")
        print("   处理: git rm --cached <path>（磁盘文件保留），由既有忽略规则接管。")
        print("   确属刻意保留: 在 tracked-artifact.allowlist 逐行登记路径 + 理由。")
        return 1

    _scope_note = "（range 变更集内）" if scope is not None else ""
    print(
        f"✅ tracked-but-ignored 门禁通过{_scope_note}"
        f"（检查 {len(tracked)} 个命中项：刻意保留 {len(allowed)}、规则本体 {len(carriers)}）"
    )
    for p in stale:
        print(f"⚠️  allowlist 陈旧条目（仓库已不命中，可删）: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
