#!/usr/bin/env python3
"""manifest_reconcile.py — registry ↔ manifest ↔ 磁盘三向对账（v8.0 机器守卫）

设计：docs/architecture/v8/14-portability.md §3/§7（日级守卫）
- registry：capability-registry/registry.yaml（唯一资产模型）
- manifest：docs/architecture/v8/system-manifest.yaml（生成物）
- 磁盘：各层 components/ 目录 + skills/ 目录

三向一致性：registry 全量 entry 应包含所有磁盘组件/skill；manifest 应由
registry 生成（手工改 manifest 视为漂移）；磁盘组件/skill 未登记 = 缺口。

用法：
  python3 manifest_reconcile.py            # 对账并输出报告（默认不阻断）
  python3 manifest_reconcile.py --strict   # 有漂移即 rc=1（CI/门禁用）
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
REGISTRY = REPO_ROOT / "L2-infra/components/config/capability-registry/registry.yaml"
MANIFEST = REPO_ROOT / "docs/architecture/v8/system-manifest.yaml"
LAYER_DIRS = {
    "L2": REPO_ROOT / "L2-infra/components",
    "L3": REPO_ROOT / "L3-business/components",
    "L4": REPO_ROOT / "L4-proprietary/components",
}
SKILL_DIRS = {
    "L2": REPO_ROOT / "L2-infra/skills",
    "L3": REPO_ROOT / "L3-business/skills",
    "L4": REPO_ROOT / "L4-proprietary/skills",
}


def load_registry() -> dict:
    import yaml
    return yaml.safe_load(REGISTRY.read_text(encoding="utf-8")) or {}


def load_manifest() -> dict:
    import yaml
    return yaml.safe_load(MANIFEST.read_text(encoding="utf-8")) or {}


def main() -> int:
    ap = argparse.ArgumentParser(description="registry ↔ manifest ↔ 磁盘三向对账")
    ap.add_argument("--strict", action="store_true", help="有漂移即 rc=1")
    args = ap.parse_args()

    reg = load_registry()
    man = load_manifest()
    drift: list[str] = []

    reg_caps = {c.get("id"): c for c in reg.get("capabilities", []) if c.get("id")}
    man_ids = {c.get("id") for c in man.get("components", []) if c.get("id")}
    reg_ids = set(reg_caps)
    # skill 目录名 ↔ registry id 的归一：目录 `xxx` ↔ 条目 `skill-xxx` 等价
    reg_ids_norm = {rid.removeprefix("skill-") for rid in reg_ids}

    # ① registry ↔ manifest
    reg_not_man = reg_ids - man_ids
    man_not_reg = man_ids - reg_ids
    if reg_not_man:
        drift.append(f"registry 有但 manifest 无（{len(reg_not_man)}）：{sorted(reg_not_man)[:10]}…")
    if man_not_reg:
        drift.append(f"manifest 有但 registry 无（{len(man_not_reg)}）：{sorted(man_not_reg)[:10]}…")

    # ② registry ↔ 磁盘组件（registry entry 命令/路径中含目录名 = 已登记）
    for layer, path in LAYER_DIRS.items():
        if not path.is_dir():
            continue
        disk_names = {p.name for p in path.iterdir() if p.is_dir() and not p.name.startswith(".")}
        missing = set()
        for name in disk_names:
            hit = name in reg_ids
            if not hit:
                # 放宽：entry 命令或 ssot 中含该目录名
                hit = any(
                    name in " ".join(c.get("entry", []) or []) + " " + c.get("ssot", "")
                    for c in reg_caps.values()
                )
            if not hit:
                missing.add(name)
        if missing:
            drift.append(f"磁盘 {layer} 组件未登记 registry（{len(missing)}）：{sorted(missing)[:10]}…")

    # ③ registry ↔ 磁盘 skills（目录名归一去 skill- 前缀）
    for layer, path in SKILL_DIRS.items():
        if not path.is_dir():
            continue
        disk_skills = {p.name for p in path.iterdir() if p.is_dir() and not p.name.startswith(".")}
        missing = {n for n in disk_skills if n not in reg_ids_norm}
        if missing:
            drift.append(f"磁盘 {layer} skills 未登记 registry（{len(missing)}）：{sorted(missing)[:10]}…")

    if drift:
        print(f"❌ 漂移 {len(drift)} 项：")
        for d in drift:
            print(f"   - {d}")
        return 1 if args.strict else 0
    print(f"✅ 三向对账一致（registry {len(reg_ids)} · manifest {len(man_ids)} · 磁盘全对齐）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
