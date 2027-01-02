"""跨组件 sys.path 引导（L4 -> L3，L4 同级 product-kb；C7 后不再直指 L2）。

组件自包含运行：import 本模块即把所需组件根目录加入 sys.path。
C7（ADR-202701-041 类别1 消除）：L2 ai-knowledge-base 路径注入委托
L3 端口 contract_management.ontology_runtime（L4→L3→L2 合法链）。
"""
import os
import sys

_COMP = os.path.dirname(os.path.abspath(__file__))          # .../bangcle-contract
_L4 = os.path.dirname(_COMP)                                 # .../components
_ROOT = os.path.abspath(os.path.join(_COMP, "..", "..", ".."))  # workspace root

_PATHS = {
    "l3_contract": os.path.join(_ROOT, "L3-business", "components", "contract-management"),
    "l4_product_kb": os.path.join(_L4, "product-kb"),
}

for _p in _PATHS.values():
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

# C7：L2 路径注入委托 L3 端口
from contract_management.ontology_runtime import ensure_l2_paths as _ensure_l2_paths  # noqa: E402

_ensure_l2_paths()
