#!/usr/bin/env python3
"""SKILL.md frontmatter 门禁 —— 防止「资产完全不可见」复发（事故 2026-11-29）。

为什么需要它
------------
L1 加载器 `loadSingleSkillDirectory`（`dist/skill-paths-*.mjs`）是**硬门禁**：

    const name = frontmatter.name?.trim() || fallbackName;   // name 缺省回退目录名
    const description = frontmatter.description?.trim();
    if (!name || !description) { ...onDiagnostic("invalid")...; return null; }

即 **`description` 必须存在**，且 frontmatter 解析失败（`parseSkillFrontmatter`
抛错）同样 `return null`。任何一种情况都会让该 skill 在
`skills list` / `skills check` / `skills info` / 会话 `<available_skills>` **全部查无**——
不是「降级」，是资产消失。

2026-11-29 实测：5 份自建 SKILL.md 无 frontmatter（model-scheduling /
system-governor / system-health-check / web-ui-design / bdms-web-ui-design），
全部不可见。当时**没有任何 pre-commit 门禁**能拦住，缺陷可复发 —— 本脚本补上。

判定口径与 L1 加载器一致（避免两套口径说谎）：
  - 硬错误（exit 1）：无 frontmatter / YAML 解析失败 / 缺 `description`。
  - 提示（不阻断）：缺 `name`（L1 回退目录名，仍可见）、frontmatter 重复键。

用法
----
    python3 skill_frontmatter_check.py            # 全仓扫描（含工作树）
    python3 skill_frontmatter_check.py --staged   # 只扫暂存区（pre-commit 用）
    python3 skill_frontmatter_check.py --json     # 结构化输出
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]

FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.DOTALL)
# 去掉 YAML 值后的行内 `# 注释`（模板里大量存在，会污染值）—— 与 kb_index 同口径
INLINE_COMMENT_RE = re.compile(r"\s+#\s.*$")

SKILL_DIRS = (
    REPO_ROOT / "L4-proprietary" / "skills",
    REPO_ROOT / "L3-business" / "skills",
    REPO_ROOT / "L2-infra" / "skills",
    REPO_ROOT / "skills",
)
# 组件本地 SKILL.md（非 skills/ 目录）也受同一加载器约束
COMPONENT_SKILL_GLOBS = ("L2-infra", "L3-business", "L4-proprietary")

# 历史备份/废弃不翻旧账
EXCLUDE_PARTS = ("backups/", "/.deprecated/", "/node_modules/", "/__pycache__/")


def _strip_comments(raw: str) -> str:
    out = []
    for line in raw.splitlines():
        if line.lstrip().startswith("#"):
            continue
        out.append(INLINE_COMMENT_RE.sub("", line))
    return "\n".join(out)


def _staged_skill_files() -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
            cwd=REPO_ROOT, capture_output=True, text=True, check=True,
        ).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return []
    return [
        REPO_ROOT / ln.strip()
        for ln in out.splitlines()
        if ln.strip().endswith("SKILL.md")
    ]


def _repo_skill_files() -> list[Path]:
    found: list[Path] = []
    for sdir in SKILL_DIRS:
        if not sdir.is_dir():
            continue
        for child in sorted(sdir.iterdir()):
            if child.is_dir() and (child / "SKILL.md").is_file():
                found.append(child / "SKILL.md")
    # 组件本地 SKILL.md（如 customer-delivery-intelligence）
    for layer in COMPONENT_SKILL_GLOBS:
        base = REPO_ROOT / layer
        if not base.is_dir():
            continue
        for p in base.rglob("SKILL.md"):
            if p.is_file() and p not in found:
                found.append(p)
    return sorted(set(found))


def check_file(path: Path) -> dict:
    """返回单份 SKILL.md 的校验结果。errors 非空 = 硬错误（L1 会丢弃该 skill）。"""
    rel = str(path.relative_to(REPO_ROOT)) if REPO_ROOT in path.parents else str(path)
    result = {"path": rel, "errors": [], "warnings": []}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        result["errors"].append(f"读取失败: {exc}")
        return result

    m = FRONTMATTER_RE.match(text)
    if not m:
        result["errors"].append(
            "无 frontmatter —— L1 加载器 parseSkillFrontmatter 抛错并 return null，"
            "该 skill 完全不可见"
        )
        return result

    raw_fm = m.group(1)
    # 重复键检测：yaml.safe_load 按「后值覆盖」静默处理（与 kb_index 同口径）
    seen: dict[str, int] = {}
    for line in _strip_comments(raw_fm).splitlines():
        if not line or line[0] in " \t-":
            continue
        if ":" not in line:
            continue
        key = line.split(":", 1)[0].strip()
        if key:
            seen[key] = seen.get(key, 0) + 1
    for key, n in seen.items():
        if n > 1:
            result["warnings"].append(f"frontmatter 重复键 `{key}`（{n} 次，后值静默覆盖）")

    import yaml
    try:
        meta = yaml.safe_load(_strip_comments(raw_fm)) or {}
    except yaml.YAMLError as exc:
        result["errors"].append(f"frontmatter YAML 解析失败: {exc}")
        return result
    if not isinstance(meta, dict):
        result["errors"].append("frontmatter 不是映射结构")
        return result

    name = str(meta.get("name") or "").strip()
    description = str(meta.get("description") or "").strip()
    if not name:
        result["warnings"].append("缺 `name`（L1 回退目录名，仍可见；建议显式声明）")
    if not description:
        # 与 L1 `if (!name || !description) return null` 对齐：description 是硬门禁
        result["errors"].append(
            "缺 `description` —— L1 加载器 return null，该 skill 完全不可见"
        )
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SKILL.md frontmatter 门禁")
    ap.add_argument("--staged", action="store_true", help="只扫暂存区（pre-commit 用）")
    ap.add_argument("--json", action="store_true", help="结构化输出")
    args = ap.parse_args(argv)

    files = _staged_skill_files() if args.staged else _repo_skill_files()
    files = [p for p in files if not any(x in str(p) for x in EXCLUDE_PARTS)]

    if not files:
        if args.json:
            print(json.dumps({"checked": 0, "errors": [], "warnings": []}, ensure_ascii=False))
        else:
            print("✅ 无 SKILL.md 需要校验")
        return 0

    results = [check_file(p) for p in files]
    errors = [r for r in results if r["errors"]]
    warnings = [r for r in results if r["warnings"] and not r["errors"]]

    if args.json:
        print(json.dumps({
            "checked": len(results),
            "errors": errors,
            "warnings": warnings,
        }, ensure_ascii=False, indent=2))
        return 1 if errors else 0

    for r in errors:
        for e in r["errors"]:
            print(f"❌ {r['path']}: {e}")
    for r in warnings:
        for w in r["warnings"]:
            print(f"⚠️  {r['path']}: {w}")

    if errors:
        print("")
        print(f"❌ SKILL.md frontmatter 门禁失败：{len(errors)}/{len(results)} 份不可被 L1 加载。")
        print("   修法：在 SKILL.md 顶部补最小 frontmatter（name + description）：")
        print("     ---")
        print("     name: <目录名>")
        print("     description: <一句话能力描述>")
        print("     ---")
        print("   注意：`requires.bins` 等加载期硬门禁字段需逐份核实外部命令后再加，勿盲补。")
        return 1

    print(f"✅ SKILL.md frontmatter 门禁通过（{len(results)} 份，含 L1 硬门禁 `description`）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
