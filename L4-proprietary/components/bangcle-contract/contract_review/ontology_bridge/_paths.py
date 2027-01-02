#!/usr/bin/env python3
"""ontology_bridge 依赖路径单点（W7-C 收敛 + C7 L3 端口化）。

原：L4 → L2 ai-knowledge-base 直接 sys.path 注入（ADR-041 cat1 例外）。
C7 后：L4 只注入 L3 contract-management 根（L4 → L3 合法），
L2 ai-knowledge-base 路径由 L3 端口 `contract_management.ontology_runtime`
内部注入（L3 → L2 合法）。L4 侧不再出现 L2 层路径字面量，
ADR-041 类别1 消除。

幂等：import 即完成注入。
"""
import os
import sys

# L4 自身组件根目录 + L3 contract-management 根（L4 → L3 合法依赖）
_here = os.path.dirname(os.path.abspath(__file__))
_comp = os.path.dirname(os.path.dirname(_here))                 # .../bangcle-contract
_l4_components = os.path.dirname(_comp)                          # .../components
_root = os.path.abspath(os.path.join(_l4_components, "..", ".."))  # workspace root
_l3_contract = os.path.join(_root, "L3-business", "components", "contract-management")

for _p in (_comp, _l3_contract):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

# C7：L2 路径注入委托 L3 端口（L4 不直指 L2）
from contract_management.ontology_runtime import ensure_l2_paths as _ensure_l2_paths  # noqa: E402

_ensure_l2_paths()


def _ensure_paths() -> None:
    """兼容旧调用签名：委托 L3 端口（幂等）。"""
    _ensure_l2_paths()
