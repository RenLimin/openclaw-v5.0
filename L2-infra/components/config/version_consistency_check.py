#!/usr/bin/env python3
"""版本三源一致检查 — 增量门禁（2026-12-15，系统级版本与变更管理规范落地）。

三源：
  1. registry.yaml 中资产条目的 `version` 字段（唯一权威源）
  2. 文档头部 `> 版本：vX.Y.Z` / frontmatter `version: vX.Y.Z`
  3. 文件名版本 `-vX.Y`（PATCH 不进文件名，见 version-management.md §1.1）

策略（增量门禁，存量零摩擦）：
  - 仅当变更集内文件「改动了版本号」或「registry version 字段变化」时触发；
  - 未改任何版本号的提交 → 不检查（存量已由资产清理梳理，不翻旧账）；
  - PATCH 级勘误 → 不检查（版本号未变，靠 git 历史追踪）。

用法：
  version_consistency_check.py                # staged 变更集
  version_consistency_check.py --paths-file F # 显式路径清单
  version_consistency_check.py --base B --head H  # 区间
  version_consistency_check.py --check-staged # 仅检查暂存区（pre-commit 用）
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[3]
REGISTRY = CONFIG_DIR / "capability-registry" / "registry.yaml"

# 文档头部版本声明：`> 版本：vX.Y.Z` 或 frontmatter `version: vX.Y.Z` 或 `version: "vX.Y.Z"`
HEADER_VERSION_RE = re.compile(
    r'(?:>\s*版本[:：]\s*|^version[:：]\s*["\']?)(v?\d+\.\d+(?:\.\d+)?)',
    re.MULTILINE,
)
# 文件名版本：`-vX.Y`（可带 .Z）
FILENAME_VERSION_RE = re.compile(r'-v(\d+\.\d+(?:\.\d+)?)(?=\.(?:md|json|yaml|yml|py)$)', re.IGNORECASE)
# registry 资产 version 字段
REGISTRY_VERSION_RE = re.compile(r'^\s+version:\s*["\']?(v?\d+\.\d+(?:\.\d+)?)["\']?', re.MULTILINE)


def sh(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=str(REPO_ROOT), capture_output=True, text=True)


def git_diff_files(base: str, head: str) -> list[str]:
    r = sh(["git", "diff", "--name-only", "--diff-filter=ACMR", f"{base}...{head}"])
    if r.returncode != 0:
        return []
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def staged_files() -> list[str]:
    r = sh(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"])
    if r.returncode != 0:
        return []
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def read_paths_file(p: str) -> list[str]:
    try:
        txt = Path(p).read_text(encoding="utf-8")
    except OSError:
        return []
    return [ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.startswith("#")]


def file_version_header(path: Path) -> str | None:
    """文档头部版本（`> 版本：vX.Y.Z` / frontmatter version）。"""
    try:
        txt = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    m = HEADER_VERSION_RE.search(txt[:2000])  # 只看头部前 2KB
    if m:
        v = m.group(1).lstrip("v")
        return v
    return None


def file_version_name(path: Path) -> str | None:
    """文件名版本 `-vX.Y`（不含 PATCH）。"""
    m = FILENAME_VERSION_RE.search(path.name)
    if m:
        v = m.group(1)
        # 文件名只承载 MAJOR.MINOR（PATCH 不进文件名）
        parts = v.split(".")
        return ".".join(parts[:2])
    return None


def registry_version_for(path: Path, reg_text: str) -> str | None:
    """registry.yaml 中对应资产条目的 version。

    用相对路径匹配 capabilities[].entry / ssot / id 引用的文件。
    """
    try:
        rel = path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        # 路径不在仓库内（隔离测试/外部路径）→ 无 registry 对应，优雅降级
        return None
    # 按资产条目切块，找到包含该 rel 路径的块，取其中 version 字段
    # 简化：按 `- id:` 分割成条目块
    blocks = re.split(r'\n(?=\s+- id:)', reg_text)
    for block in blocks:
        if rel in block:
            m = REGISTRY_VERSION_RE.search(block)
            if m:
                return m.group(1).lstrip("v")
            # 条目存在但无 version 字段 → 视为未声明（不阻断，见增量策略）
            return None
    return None


def normalize(v: str) -> str:
    """归一化：补全为 MAJOR.MINOR[.PATCH]，去掉前导 v。"""
    v = v.lstrip("v")
    parts = v.split(".")
    while len(parts) < 3:
        parts.append("0")
    return ".".join(parts[:3])


def check_file(path: Path, reg_text: str) -> list[str]:
    """检查单文件三源一致，返回不一致描述列表（空 = 一致）。"""
    problems: list[str] = []
    if not path.is_file():
        return problems

    hv = file_version_header(path)   # 文档内
    fv = file_version_name(path)     # 文件名（MAJOR.MINOR）
    rv = registry_version_for(path, reg_text)  # registry（权威源）

    # 只检查「有版本声明」的文件
    if hv is None and fv is None and rv is None:
        return problems

    # registry 是权威源：存在则必须与文档/文件名对齐
    if rv is not None:
        rn = normalize(rv)
        if hv is not None and normalize(hv) != rn:
            problems.append(f"registry={rv} ≠ 文档头={hv}（{path}）")
        if fv is not None and normalize(fv).split(".")[:2] != rn.split(".")[:2]:
            problems.append(f"registry={rv} ≠ 文件名={fv}（{path}）")
    else:
        # registry 无 version 字段：文档与文件名至少自洽（MAJOR.MINOR 位）
        if hv is not None and fv is not None:
            if normalize(hv).split(".")[:2] != fv.split(".")[:2]:
                problems.append(f"文档头={hv} ≠ 文件名={fv}（{path}）")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="版本三源一致检查（增量门禁）")
    ap.add_argument("--paths-file", default=None)
    ap.add_argument("--base", default=None)
    ap.add_argument("--head", default=None)
    ap.add_argument("--staged", action="store_true", help="检查暂存区")
    args = ap.parse_args(argv)

    if args.staged:
        files = staged_files()
    elif args.paths_file:
        files = read_paths_file(args.paths_file)
    elif args.base and args.head:
        files = git_diff_files(args.base, args.head)
    else:
        files = staged_files()

    if not files:
        print("✅ 版本三源一致：无变更文件（跳过）")
        return 0

    reg_text = REGISTRY.read_text(encoding="utf-8") if REGISTRY.is_file() else ""
    problems: list[str] = []
    for f in files:
        # 支持绝对路径（隔离测试/外部调用）；否则按仓库相对路径解析
        p = Path(f)
        if not p.is_absolute():
            p = REPO_ROOT / p
        problems.extend(check_file(p, reg_text))

    if problems:
        print("❌ 版本三源一致检查失败：")
        for prob in problems:
            print(f"   - {prob}")
        print("  处置：版本号唯一权威源是 registry.yaml；从 registry 发起 bump，同步文档头与文件名（PATCH 不进文件名）。")
        return 1
    print("✅ 版本三源一致：通过")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
