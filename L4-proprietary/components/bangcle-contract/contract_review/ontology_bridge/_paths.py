#!/usr/bin/env python3
"""ontology_bridge 依赖路径单点（W7-C 收敛：原四份 _ensure_paths 重复）。

跨层 sys.path 注入（L4 → L2 ai-knowledge-base / L3 contract-management）集中在此，
幂等：模块级调用一次即可；各引用方 import 本模块即完成注入。
"""
import os
import sys

def _ensure_paths() -> None:
    """集中注入同仓 L2/L3 依赖路径（幂等，isdir + 去重）。"""
    here = os.path.dirname(os.path.abspath(__file__))          # .../ontology_bridge
    comp = os.path.dirname(os.path.dirname(here))              # .../bangcle-contract
    l4_components = os.path.dirname(comp)
    root = os.path.abspath(os.path.join(l4_components, "..", ".."))  # workspace root
    paths = [
        comp,
        os.path.join(root, "L2-infra", "components", "ai-knowledge-base"),
        os.path.join(root, "L3-business", "components", "contract-management"),
    ]
    for p in paths:
        if os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)


# 模块级幂等注入（import 即生效，与旧行为一致）
_ensure_paths()
