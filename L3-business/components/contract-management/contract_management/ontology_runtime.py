"""L3 → L2 ai-knowledge-base 运营本体运行时端口（C7，ADR-202701-041 消除类别1）。

设计约束（兼容 test_purity.py AST 扫描）：
- 顶层**零副作用**：不 import os/sys/pathlib，不注入 sys.path（保 L3 纯逻辑契约）；
- 所有路径注入与 L2 符号装载均在**函数内**完成，import 本模块零副作用；
- 本端口只被 L4 业务调用方（合同审查 ontology_bridge）显式 import；
  本模块自身归属 L3 → L2 合法依赖（L3 可依赖 L2）。

调用方向：L4 → L3（本端口）→ L2 ai-knowledge-base。
消除路径：L2 ai-kb 打包为可安装包后，本端口退化为纯 re-export（去掉 sys.path）。
"""

from __future__ import annotations

from typing import Any


def ensure_l2_paths() -> None:
    """注入 L2 ai-knowledge-base 组件根目录（幂等，函数内副作用，不影响顶层纯净性）。"""
    import os
    import sys

    here = os.path.dirname(os.path.abspath(__file__))          # .../contract_management
    comp = os.path.dirname(here)                                # .../contract-management
    workspace = os.path.abspath(os.path.join(comp, "..", "..", ".."))  # workspace root
    l2_root = os.path.join(workspace, "L2-infra", "components", "ai-knowledge-base")
    for p in (comp, l2_root):
        if os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)


def load_ontology() -> dict[str, Any]:
    """延迟装载 L2 运营本体符号（调用方拿到 dict 后自行解包）。"""
    ensure_l2_paths()
    from ai_kb.db import AIKB
    from ai_kb.ontology import (
        ActionRegistry,
        AssemblyGate,
        DecisionService,
        IdentityService,
        ProposalService,
    )
    from ai_kb.ontology.agent_toolchain import OntologyToolchain
    from ai_kb.ontology.identity_token import IdentityAuthority, operator_token

    return {
        "AIKB": AIKB,
        "ActionRegistry": ActionRegistry,
        "AssemblyGate": AssemblyGate,
        "DecisionService": DecisionService,
        "IdentityService": IdentityService,
        "ProposalService": ProposalService,
        "OntologyToolchain": OntologyToolchain,
        "IdentityAuthority": IdentityAuthority,
        "operator_token": operator_token,
    }
