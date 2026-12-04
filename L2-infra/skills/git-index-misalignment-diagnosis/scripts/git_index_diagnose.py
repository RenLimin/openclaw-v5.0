#!/usr/bin/env python3
"""
git-index-misalignment-diagnosis —— Git 跟踪状态三连证诊断器

固化事故 2026-12-02 教训（AGENTS.md「调试路径假象当事实红线」）：
在子目录里用「相对仓库根」的错误路径查 git，会静默落空，得到
「0 跟踪 / N 文件从未提交」的假象；据此建议补提交，会造出空 commit。

本脚本在输出「未跟踪 / 未提交 / 丢失 / 需补提交」这类强结论前，
强制在**仓库根**用**仓库根相对路径**做三连证：

  1. git ls-files <path>                 —— 跟踪了多少
  2. git ls-files --others --exclude-standard <path> —— 有无未跟踪
  3. git diff HEAD -- <path> 是否为空     —— 有无未提交改动
     + git log --diff-filter=A --reverse  —— 首个入库提交

任一证据与「未跟踪」初判矛盾，即判定为 FALSE_PREMISE（路径假象），
退出码 3，阻止后续写操作。

用法:
    python3 git_index_diagnose.py <path> [<path> ...] [--json] [--repo DIR]
    python3 git_index_diagnose.py finance-engine --claim untracked

退出码:
    0  CLEAN            已跟踪且无未提交改动
    1  CHANGES_PRESENT  确有未跟踪文件或未提交改动（结论属实）
    2  GIT_ERROR        不在 git 仓库 / git 不可用 / 路径不存在
    3  FALSE_PREMISE    声称 untracked 但证据矛盾（路径口径假象）
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Callable, List, Optional

# --- 退出码（稳定契约，供门禁/脚本消费）---
RC_CLEAN = 0
RC_CHANGES_PRESENT = 1
RC_GIT_ERROR = 2
RC_FALSE_PREMISE = 3

GitRunner = Callable[[List[str], Path], "GitResult"]


@dataclass
class GitResult:
    args: List[str]
    returncode: int
    stdout: str
    stderr: str


def run_git(args: List[str], cwd: Path) -> GitResult:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=30,
        )
    except FileNotFoundError:
        return GitResult(args, 127, "", "git executable not found")
    except subprocess.TimeoutExpired:
        return GitResult(args, 124, "", "git timed out")
    return GitResult(args, proc.returncode, proc.stdout, proc.stderr)


@dataclass
class PathVerdict:
    requested_path: str
    repo_relative_path: str
    exists_on_disk: bool
    tracked_files: List[str] = field(default_factory=list)
    untracked_files: List[str] = field(default_factory=list)
    diff_nonempty: bool = False
    diff_stat: str = ""
    first_add_commit: Optional[str] = None
    status: str = "unknown"          # clean | changes | false_premise | error
    reasons: List[str] = field(default_factory=list)


@dataclass
class Diagnosis:
    repo_root: Optional[str]
    cwd: str
    claim: Optional[str]
    paths: List[PathVerdict]
    overall_status: str
    exit_code: int


def find_repo_root(start: Path, runner: GitRunner = run_git) -> Optional[Path]:
    """git rev-parse --show-toplevel，失败返回 None。"""
    r = runner(["rev-parse", "--show-toplevel"], start)
    if r.returncode != 0:
        return None
    root = r.stdout.strip()
    return Path(root) if root else None


def to_repo_relative(path_str: str, repo_root: Path, cwd: Path) -> Optional[str]:
    """
    把用户给的路径（可能相对 cwd，也可能相对 repo root）规整为
    **仓库根相对、正斜杠、无 ./ 前缀** 的形式。

    事故根因防护：依次尝试两种解析口径，取磁盘上真实存在的那个；
    若都不存在，保留原始形式并标记 exists_on_disk=False。
    """
    raw = Path(path_str)

    # 口径 A：相对当前 cwd 解析（最常见的正确口径）
    cand_a = (cwd / raw).resolve() if not raw.is_absolute() else raw.resolve()
    rel_a = None
    try:
        rel_a = cand_a.relative_to(repo_root.resolve())
    except ValueError:
        rel_a = None
    if rel_a is not None and cand_a.exists():
        return rel_a.as_posix()

    # 口径 B：调用者其实给的是「相对仓库根」的路径（事故中的错误用法，
    # 但人在子目录）。把它当 repo-root-relative 再试一次。
    cand_b = (repo_root / raw)
    if cand_b.exists():
        try:
            return cand_b.resolve().relative_to(repo_root.resolve()).as_posix()
        except ValueError:
            pass

    # 都不存在：回传口径 A 的相对形式（用于在仓库根执行时报错/落空可见）
    if rel_a is not None:
        return rel_a.as_posix()
    return raw.as_posix()


def diagnose_path(path_str: str, repo_root: Path, cwd: Path,
                  runner: GitRunner = run_git) -> PathVerdict:
    rel = to_repo_relative(path_str, repo_root, cwd)
    disk = repo_root / rel
    v = PathVerdict(requested_path=path_str, repo_relative_path=rel,
                    exists_on_disk=disk.exists())

    if not v.exists_on_disk:
        v.status = "error"
        v.reasons.append(f"路径在仓库根下不存在: {rel}（检查 cwd/路径口径）")
        return v

    # 连证 1：跟踪了哪些文件
    r1 = runner(["ls-files", "--", rel], repo_root)
    if r1.returncode != 0:
        v.status = "error"
        v.reasons.append(f"git ls-files 失败: {r1.stderr.strip()}")
        return v
    v.tracked_files = [ln for ln in r1.stdout.splitlines() if ln]

    # 连证 2：有无未跟踪文件
    r2 = runner(["ls-files", "--others", "--exclude-standard", "--", rel],
                repo_root)
    if r2.returncode != 0:
        v.status = "error"
        v.reasons.append(f"git ls-files --others 失败: {r2.stderr.strip()}")
        return v
    v.untracked_files = [ln for ln in r2.stdout.splitlines() if ln]

    # 连证 3a：工作区/暂存区相对 HEAD 有无改动
    r3 = runner(["diff", "HEAD", "--stat", "--", rel], repo_root)
    v.diff_stat = r3.stdout.strip()
    v.diff_nonempty = bool(r3.stdout.strip())

    # 连证 3b：首个把该路径加入版本库的提交（--diff-filter=A 反向取最早）
    r4 = runner(
        ["log", "--diff-filter=A", "--reverse", "--format=%h %ad %s",
         "--date=short", "-n", "1", "--", rel],
        repo_root,
    )
    first = r4.stdout.strip().splitlines()
    v.first_add_commit = first[0] if first else None

    # ---- 判定 ----
    if v.untracked_files:
        v.status = "changes"
        v.reasons.append(
            f"确有 {len(v.untracked_files)} 个未跟踪文件")
    if v.diff_nonempty:
        v.status = "changes"
        v.reasons.append("相对 HEAD 存在未提交改动（git diff HEAD 非空）")
    if not v.untracked_files and not v.diff_nonempty and v.tracked_files:
        v.status = "clean"
        v.reasons.append(
            f"{len(v.tracked_files)} 个文件已跟踪、无未提交改动"
            + (f"；最早入库 {v.first_add_commit}" if v.first_add_commit else ""))
    if not v.tracked_files and not v.untracked_files:
        # 路径存在但 git 完全不认识：可能是空目录（git 不跟踪空目录）
        v.status = "changes"
        v.reasons.append(
            "git 既无跟踪也无未跟踪记录（可能是空目录——git 不跟踪空目录）")
    return v


def apply_claim(diag: Diagnosis, claim: Optional[str]) -> int:
    """
    若调用者声明了写操作前提（--claim untracked），用三连证结果复核：
    声称「未跟踪/丢失/需补提交」但证据显示已跟踪且干净 → FALSE_PREMISE。
    """
    if not claim:
        return diag.exit_code

    untracked_claims = {"untracked", "uncommitted", "lost", "needs-add",
                        "missing"}
    if claim in untracked_claims:
        for p in diag.paths:
            if p.status == "clean":
                p.status = "false_premise"
                p.reasons.append(
                    f"⚠️ 与 --claim {claim} 矛盾：该路径已干净入库，"
                    "「未跟踪/需补提交」是路径口径假象，禁止空 add/commit")
                return RC_FALSE_PREMISE
    return diag.exit_code


def diagnose(paths: List[str], cwd: Path, claim: Optional[str] = None,
             runner: GitRunner = run_git,
             repo_override: Optional[Path] = None) -> Diagnosis:
    repo_root = repo_override or find_repo_root(cwd, runner)
    if repo_root is None:
        return Diagnosis(
            repo_root=None, cwd=str(cwd), claim=claim, paths=[],
            overall_status="git_error", exit_code=RC_GIT_ERROR)

    verdicts = [diagnose_path(p, repo_root, cwd, runner) for p in paths]

    if any(v.status == "error" for v in verdicts):
        overall, code = "git_error", RC_GIT_ERROR
    elif any(v.status == "changes" for v in verdicts):
        overall, code = "changes_present", RC_CHANGES_PRESENT
    else:
        overall, code = "clean", RC_CLEAN

    diag = Diagnosis(
        repo_root=str(repo_root), cwd=str(cwd), claim=claim,
        paths=verdicts, overall_status=overall, exit_code=code)
    diag.exit_code = apply_claim(diag, claim)
    if diag.exit_code == RC_FALSE_PREMISE:
        diag.overall_status = "false_premise"
    return diag


def format_report(d: Diagnosis) -> str:
    L = []
    L.append("=" * 64)
    L.append("🔍 Git 跟踪状态三连证诊断")
    L.append("=" * 64)
    L.append(f"仓库根: {d.repo_root}")
    L.append(f"cwd   : {d.cwd}")
    if d.claim:
        L.append(f"复核前提: --claim {d.claim}")
    if not d.paths:
        L.append("❌ 不在 git 仓库内（git rev-parse --show-toplevel 失败）")
        return "\n".join(L)

    for p in d.paths:
        L.append("")
        L.append(f"■ 路径: {p.requested_path}")
        L.append(f"  仓库根相对: {p.repo_relative_path}")
        L.append(f"  磁盘存在: {'是' if p.exists_on_disk else '否'}")
        L.append(f"  ① 已跟踪文件数: {len(p.tracked_files)}")
        L.append(f"  ② 未跟踪文件数: {len(p.untracked_files)}")
        L.append(f"  ③ diff HEAD 非空: {'是' if p.diff_nonempty else '否'}")
        L.append(f"     最早入库: {p.first_add_commit or '（无）'}")
        L.append(f"  判定: {p.status.upper()}")
        for r in p.reasons:
            L.append(f"    · {r}")
        for u in p.untracked_files[:10]:
            L.append(f"      untracked: {u}")
        if len(p.untracked_files) > 10:
            L.append(f"      …另有 {len(p.untracked_files) - 10} 个")

    L.append("")
    L.append("-" * 64)
    L.append(f"总体结论: {d.overall_status}（exit {d.exit_code}）")
    return "\n".join(L)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Git 跟踪状态三连证，防止路径口径假象导致空提交")
    ap.add_argument("paths", nargs="+", help="待诊断路径（1~N 个）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--repo", help="显式指定仓库根（默认自动探测）")
    ap.add_argument("--claim",
                    choices=["untracked", "uncommitted", "lost",
                             "needs-add", "missing"],
                    help="声明写操作前提；与证据矛盾时返回 exit 3")
    args = ap.parse_args(argv)

    cwd = Path.cwd()
    repo_override = Path(args.repo).resolve() if args.repo else None
    d = diagnose(args.paths, cwd, claim=args.claim,
                 repo_override=repo_override)

    if args.json:
        print(json.dumps(asdict(d), ensure_ascii=False, indent=2))
    else:
        print(format_report(d))
    return d.exit_code


if __name__ == "__main__":
    sys.exit(main())
