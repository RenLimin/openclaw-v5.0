#!/usr/bin/env python3
"""伪 UTC 时间戳门禁 —— 禁止用本地时钟硬标 UTC 偏移（事故 2026-12-02）。

为什么需要它
------------
model-scheduling 曾用 ``time.strftime("%Y-%m-%dT%H:%M:%S+00:00")`` 写 provider
健康状态的 ``last_checked``。``strftime`` 取的是**本地时钟**（北京 UTC+8），格式
串里却把偏移硬写成 ``+00:00``（UTC）—— 时间戳因此被写到「未来 8 小时」。读取侧
``age > 3600`` 的 1 小时自愈 TTL 永不成立，DNS 闪断后被标记 unreachable 的火山
账号被锁死约 9 小时，Auto 路由链塌缩到唯一的 longCat，其账户侧 402 后无模型可切，
新会话直接报 HTTP 402。

判别口径（AST，零网络、零误报）
------------------------------
只拦**可证明是本地时钟却硬标 UTC** 的两种精确形态，避免误伤 tz-aware 代码：

  * ``time.strftime("...+00:00")``                  —— time.strftime 默认本地时钟 → 违规
  * ``datetime.now().strftime("...+00:00")``        —— now() 无 tz 参数=本地时钟 → 违规
  * ``datetime.today().strftime("...+00:00")``      —— today() 恒为本地时钟 → 违规

正确写法（不拦）：
  * ``datetime.now(timezone.utc).strftime("...+00:00")`` —— 真 UTC，接收者带 tz
  * ``datetime.now(timezone.utc).isoformat()``            —— 真 UTC
  * ``time.strftime("%Y-%m-%dT%H:%M:%S%z")``             —— %z 输出真实偏移（+0800），自洽
  * 接收者是变量/其它调用（无法静态证明本地时钟）→ 不拦，宁可不报也不误伤

刻意例外（如固化某 UTC 常量做测试夹具）登记到 utc-timestamp.allowlist：
每行 `相对路径:行号 [# 理由]`，行号缺失则按整文件豁免。

用法
----
    python3 utc_timestamp_check.py             # 扫暂存区 .py（pre-commit 用）
    python3 utc_timestamp_check.py --all       # 扫全仓已跟踪 .py（基线/巡检）
    python3 utc_timestamp_check.py --paths a.py b.py
    python3 utc_timestamp_check.py --json
"""
from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ALLOWLIST = Path(__file__).resolve().parent / "utc-timestamp.allowlist"

_FAKE_UTC_MARKER = "+00:00"


def list_staged_python(repo: Path) -> list[str]:
    """暂存区中新增/修改的 .py（ACM），-z 保留中文路径。"""
    p = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM", "-z"],
        cwd=repo, capture_output=True,
    )
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace").strip() or "git diff 失败")
    return [b.decode("utf-8") for b in p.stdout.split(b"\x00")
            if b and b.decode("utf-8", "replace").endswith(".py")]


def list_tracked_python(repo: Path) -> list[str]:
    p = subprocess.run(["git", "ls-files", "*.py", "-z"], cwd=repo, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace").strip() or "git ls-files 失败")
    return [b.decode("utf-8") for b in p.stdout.split(b"\x00") if b]


def load_allowlist(path: Path) -> set[str]:
    """`path:lineno [# 理由]` 或 `path [# 理由]`；空行/注释跳过。"""
    entries: set[str] = set()
    if not path.is_file():
        return entries
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        key = s.split("#", 1)[0].strip()
        if key:
            entries.add(key)
    return entries


def _is_provable_local_clock(func: ast.expr) -> bool:
    """判断 strftime 的接收者是否可证明为本地时钟。

    只在能静态坐实「本地时钟」时返回 True，把误报率压到 0：
      - time.strftime(...)：模块函数，func 是 Attribute(value=Name('time'))。
      - datetime.now()/datetime.today() 无 tz 实参：返回 naive 本地时间。
    其它接收者（tz-aware now(timezone.utc)、变量、astimezone(...) 等）不算。
    """
    # 形态 1：time.strftime（模块级函数，默认本地时钟）
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        if func.value.id == "time":
            return True
        return False
    if not isinstance(func, ast.Attribute):
        return False
    recv = func.value
    # 形态 2/3：<dt>.now() / <dt>.today() 链式调用，且 now 无 tz 实参
    if isinstance(recv, ast.Call) and isinstance(recv.func, ast.Attribute):
        if recv.func.attr == "today":
            return True  # datetime.today() 恒为本地 naive
        if recv.func.attr == "now" and not recv.args and not recv.keywords:
            return True  # datetime.now() 无 tz → 本地 naive
    return False


def scan_file(path: Path) -> list[tuple[int, str]]:
    """返回 [(行号, 硬编码 +00:00 的本地时钟 strftime 格式串), ...]。"""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (SyntaxError, UnicodeDecodeError):
        return []  # 语法错误交给解释器/其它门禁处理，这里不吞
    hits: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if getattr(func, "attr", "") != "strftime":
            continue
        if not node.args:
            continue
        fmt = node.args[0]
        if not (isinstance(fmt, ast.Constant) and isinstance(fmt.value, str)
                and _FAKE_UTC_MARKER in fmt.value):
            continue
        if _is_provable_local_clock(func):
            hits.append((node.lineno, fmt.value))
    return hits


def scan(repo: Path, rel_paths: list[str], allow: set[str]):
    violations, allowed = [], []
    for rel in rel_paths:
        full = repo / rel
        if not full.is_file():
            continue
        for lineno, fmt in scan_file(full):
            if rel in allow or f"{rel}:{lineno}" in allow:
                allowed.append(f"{rel}:{lineno}")
            else:
                violations.append((rel, lineno, fmt))
    return violations, allowed


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="伪 UTC 时间戳门禁（禁止本地时钟硬标 +00:00）")
    ap.add_argument("--repo", default=str(REPO_ROOT))
    ap.add_argument("--allowlist", default=str(DEFAULT_ALLOWLIST))
    ap.add_argument("--all", action="store_true", help="扫全仓已跟踪 .py（基线）")
    ap.add_argument("--paths", nargs="*", help="显式文件（测试用）")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    repo = Path(args.repo)
    allow = load_allowlist(Path(args.allowlist))

    if args.paths:
        rel_paths = [str(Path(p)) if Path(p).is_absolute() else p for p in args.paths]
    elif args.all:
        rel_paths = list_tracked_python(repo)
    else:
        rel_paths = list_staged_python(repo)

    violations, allowed_hits = scan(repo, rel_paths, allow)

    if args.json:
        print(json.dumps({
            "scanned": len(rel_paths),
            "violations": [{"file": f, "line": ln, "format": fmt}
                           for f, ln, fmt in violations],
            "allowlisted": sorted(allowed_hits),
        }, ensure_ascii=False, indent=2))
        return 1 if violations else 0

    for f, ln, fmt in violations:
        print(f"❌ {f}:{ln}: strftime 格式串硬编码 {_FAKE_UTC_MARKER} —— 本地时钟被当 UTC（伪 UTC）")
        print(f"    格式串: {fmt}")
    if violations:
        print("")
        print(f"❌ 伪 UTC 门禁失败：{len(violations)} 处。strftime 取本地时钟（北京 UTC+8），")
        print("   硬标 +00:00 会把时间戳写到未来 8 小时，导致 TTL 自愈永久失效（事故 2026-12-02）。")
        print("   正确: datetime.now(timezone.utc).isoformat()；或用 %z 输出真实偏移。")
        print("   刻意例外: 在 utc-timestamp.allowlist 登记 `路径:行号 # 理由`。")
        return 1

    print(f"✅ 伪 UTC 门禁通过（扫描 {len(rel_paths)} 个 Python 文件"
          + (f"，allowlist 命中 {len(allowed_hits)}" if allowed_hits else "") + "）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
