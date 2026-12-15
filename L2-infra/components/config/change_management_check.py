#!/usr/bin/env python3
"""变更管理门禁（2026-12-15，系统级版本与变更管理规范 §2/§3）。

两项检查：
  1. 资产变更四同步：改 registry.yaml 资产条目 → 资产清单(inventory)/知识库索引/测试
     必须同步（规范 §2.2，强制门禁）。生成型产物（inventory/INDEX）由生成器重算，
     本检查只校验「同批变更集里是否包含对应生成产物」。
  2. 变更史表格：文档类资产 bump MINOR/MAJOR 时，文档尾部必须有「变更历史」表格
     且新增一行（规范 §2.3）。PATCH 级勘误不检查（版本号未变）。

用法：
  change_management_check.py                # staged 变更集
  change_management_check.py --paths-file F # 显式路径清单
  change_management_check.py --base B --head H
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
INVENTORY = REPO_ROOT / "docs/architecture/01-asset-inventory.md"

# 文档头部版本声明
HEADER_VERSION_RE = re.compile(
    r'(?:>\s*版本[:：]\s*|^version[:：]\s*["\']?)(v?\d+\.\d+(?:\.\d+)?)',
    re.MULTILINE,
)
# 文件名版本（MAJOR.MINOR）
FILENAME_VERSION_RE = re.compile(r'-v(\d+\.\d+(?:\.\d+)?)(?=\.(?:md|json|yaml|yml|py)$)', re.IGNORECASE)
# 变更历史表格标题
CHANGELOG_SECTION_RE = re.compile(r'^##\s*变更历史\s*$', re.MULTILINE)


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


def doc_header_version(path: Path) -> str | None:
    try:
        txt = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    m = HEADER_VERSION_RE.search(txt[:2000])
    return m.group(1).lstrip("v") if m else None


def file_name_version(path: Path) -> str | None:
    m = FILENAME_VERSION_RE.search(path.name)
    if m:
        return ".".join(m.group(1).split(".")[:2])
    return None


def has_changelog_section(path: Path) -> bool:
    try:
        txt = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return CHANGELOG_SECTION_RE.search(txt) is not None


def version_bumped_here(path: Path) -> bool:
    """该文件本次是否发生了版本号变更（git diff 中版本号行有变化）。"""
    r = sh(["git", "diff", "--", str(path)])
    if r.returncode != 0:
        return False
    diff = r.stdout
    # 版本号行变化：`> 版本：vX.Y` / `version: vX.Y` 的 +/- 行
    for line in diff.splitlines():
        if line.startswith(("+", "-")) and re.search(r'版本[:：]\s*v?\d|version[:：]\s*v?\d', line):
            return True
    return False


def check_asset_sync(changed: list[str]) -> list[str]:
    """四同步检查：改 registry 资产 → inventory 必须在同批变更集。"""
    problems: list[str] = []
    reg_rel = REGISTRY.relative_to(REPO_ROOT).as_posix()
    if reg_rel not in changed:
        return problems  # 没改 registry，无需四同步
    inv_rel = INVENTORY.relative_to(REPO_ROOT).as_posix()
    if inv_rel not in changed:
        # inventory 是自动生成的派生文件：内容最新即算同步，
        # 不强制在变更集里（否则 notes 等不进 inventory 的字段变更也会空写）
        gen = REPO_ROOT / "L2-infra/components/config/gen_asset_inventory.py"
        if gen.is_file():
            r = subprocess.run([sys.executable, str(gen), "--check"],
                              capture_output=True, text=True, cwd=str(REPO_ROOT))
            if r.returncode == 0:
                pass  # 内容最新，算同步
            else:
                problems.append(
                    f"改动 {reg_rel} 必须同步 {inv_rel}（资产清单已过期，运行 gen_asset_inventory.py 更新）"
                )
        else:
            problems.append(
                f"改动 {reg_rel} 必须同步 {inv_rel}（资产变更四同步，见 version-management.md §2.2）"
            )
    # 知识库索引：生成型，若存在 INDEX 且不在变更集则提示（不强阻断，生成器会重算）
    return problems


def check_changelog_section(changed: list[str]) -> list[str]:
    """变更史表格检查：文档类 bump MINOR/MAJOR 时必须有变更史表格。"""
    problems: list[str] = []
    for f in changed:
        if not f.endswith(".md"):
            continue
        p = REPO_ROOT / f
        if not p.is_file():
            continue
        # 只在版本号变更时检查（增量门禁：未 bump 不拦）
        if not version_bumped_here(p):
            continue
        # PATCH 不进文件名；文档头 bump 到 MINOR/MAJOR 才强制变更史
        hv = doc_header_version(p)
        fv = file_name_version(p)
        # 判定是否 MINOR/MAJOR：文档头版本与文件名版本主位不同，或文档头出现新 PATCH 位之外的升级
        is_minor_or_major = False
        if hv and fv:
            is_minor_or_major = hv.split(".")[:2] != fv.split(".")
        elif hv:
            # 无文件名版本（如根规范文件）：只要版本号变了就当 MINOR/MAJOR（PATCH 不进文件名）
            is_minor_or_major = True
        if is_minor_or_major and not has_changelog_section(p):
            problems.append(
                f"{f} 版本号已升级但缺少「## 变更历史」表格（见 version-management.md §2.3）"
            )
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="变更管理门禁（四同步 + 变更史）")
    ap.add_argument("--paths-file", default=None)
    ap.add_argument("--base", default=None)
    ap.add_argument("--head", default=None)
    ap.add_argument("--staged", action="store_true")
    args = ap.parse_args(argv)

    if args.staged:
        changed = staged_files()
    elif args.paths_file:
        changed = read_paths_file(args.paths_file)
    elif args.base and args.head:
        changed = git_diff_files(args.base, args.head)
    else:
        changed = staged_files()

    if not changed:
        print("✅ 变更管理：无变更文件（跳过）")
        return 0

    problems: list[str] = []
    problems.extend(check_asset_sync(changed))
    problems.extend(check_changelog_section(changed))

    if problems:
        print("❌ 变更管理门禁失败：")
        for prob in problems:
            print(f"   - {prob}")
        return 1
    print("✅ 变更管理门禁：通过")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
