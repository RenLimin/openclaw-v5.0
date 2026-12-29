#!/usr/bin/env python3
"""LEV-02 回填器 v2：按 lev02-binding-scan.json 给 registry.yaml 补字段（安全版）。

v1 教训：整文件按 `  - id:` 切块重排会把头部注释/allow 块误当 entry，破坏结构。
v2 策略：**逐行精确锚定**，只做三类最小改动：
  1. 每条 `  - id: <id>` 的 entry 块内，在 `entry:` 行前插两行
     （runtime_binding / native_deps），其余行原样保留。
  2. 已存在 runtime_binding 的块跳过（幂等）。
  3. 绝不重排、绝不删行、绝不动 allow/scope_exemptions/注释。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path("/Users/bangcle/.openclaw/workspace")
REG = REPO / "L2-infra/components/config/capability-registry/registry.yaml"
SCAN = REPO / "reports/system-inventory/lev02-binding-scan.json"

scan = {o["id"]: o for o in json.loads(SCAN.read_text(encoding="utf-8"))}
text = REG.read_text(encoding="utf-8")
lines = text.splitlines(keepends=True)

changed = 0
skipped = 0
out: list[str] = []
i = 0
n = len(lines)
while i < n:
    line = lines[i]
    m = re.match(r"^  - id: (\S+)$", line)
    if not m:
        out.append(line)
        i += 1
        continue
    cid = m.group(1)
    # 收集该 entry 块直到下一个 "  - id:" 或非缩进行（保持缩进 2 空格者为块成员）
    block: list[str] = [line]
    i += 1
    while i < n:
        nxt = lines[i]
        if re.match(r"^  - id: ", nxt):
            break
        # 块结束：遇到顶层键（allow:/scope_exemptions:/version: 等非缩进行）
        if nxt and not nxt.startswith(" ") and not nxt.startswith("\n"):
            break
        block.append(nxt)
        i += 1
    if cid not in scan:
        out.extend(block)
        continue
    if any("runtime_binding:" in b for b in block):
        out.extend(block)
        skipped += 1
        continue
    info = scan[cid]
    binding = info["binding"]
    deps = info["native_deps"]
    dep_str = "[]" if not deps else "[" + ", ".join(deps) + "]"
    # 插入点：entry: 行前（保持 4 空格缩进）
    insert_at = next((j for j, b in enumerate(block) if b.strip().startswith("entry:")), len(block))
    new_block = block[:insert_at] + [
        f"    runtime_binding: {binding}\n",
        f"    native_deps: {dep_str}\n",
    ] + block[insert_at:]
    out.extend(new_block)
    changed += 1

REG.write_text("".join(out), encoding="utf-8")
print(f"回填 {changed} 条 / 跳过 {skipped} 条（共 {len(scan)} 扫描）")
