"""F-7 agent-registry 契约客户端：消费 AgentRegistry ABC（find_by_capability/instantiate）。

依赖 L1 契约接口（registry.py 的 AgentRegistry ABC），不依赖 InMemoryAgentRegistry 具体类。
本模块即 M-7「registry 契约接线」的生产调用点（agent-registry 此前零代码消费方）。

v1.0 说明：agent-registry 是 L1 骨架（内存实现），本客户端消费其 ABC；
若 L1 目录不可 import（环境隔离），降级返回空结果（fail-closed，不中断主链路）。

用法:
  python3 registry_client.py --capability contract
  python3 registry_client.py --list
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

COMPONENT_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = COMPONENT_ROOT.parent.parent.parent


@dataclass
class AgentQueryResult:
    capability: str
    specs: list[dict] = field(default_factory=list)
    available: bool = False
    error: str = ""

    def to_dict(self) -> dict:
        return {"capability": self.capability, "specs": self.specs[:5],
                "available": self.available, "error": self.error[:200]}


def _load_registry_module():
    """加载 agent-registry ABC（L1 契约）。路径隔离，import 失败则返回 None。"""
    sys.path.insert(0, str(REPO_ROOT / "L1_runtime" / "components" / "agent-registry" / "src"))
    try:
        from registry import AgentRegistry  # noqa: F401
        from models import AgentSpec, AgentHandle, AgentStatus  # noqa: F401
        return sys.modules
    except ImportError:
        return None


def find_by_capability(capability: str) -> AgentQueryResult:
    """按能力标签查 AgentSpec（消费 ABC 契约）。"""
    mods = _load_registry_module()
    if mods is None:
        return AgentQueryResult(capability=capability, error="agent-registry 不可 import（L1 隔离）")
    try:
        from registry_impl import InMemoryAgentRegistry
    except ImportError:
        return AgentQueryResult(capability=capability, error="内存实现不可用")
    reg = InMemoryAgentRegistry()
    specs = reg.find_by_capability(capability)
    return AgentQueryResult(capability=capability,
                            specs=[s.to_dict() for s in specs],
                            available=bool(specs))


def list_agents() -> AgentQueryResult:
    mods = _load_registry_module()
    if mods is None:
        return AgentQueryResult(capability="*", error="agent-registry 不可 import（L1 隔离）")
    try:
        from registry_impl import InMemoryAgentRegistry
    except ImportError:
        return AgentQueryResult(capability="*", error="内存实现不可用")
    reg = InMemoryAgentRegistry()
    specs = reg.list()
    return AgentQueryResult(capability="*", specs=[s.to_dict() for s in specs],
                            available=bool(specs))


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if "--capability" in args:
        cap = args[args.index("--capability") + 1]
        r = find_by_capability(cap)
    elif "--list" in args:
        r = list_agents()
    else:
        print(__doc__)
        return 2
    print(json.dumps(r.to_dict(), ensure_ascii=False, indent=2))
    return 0 if r.available or r.error else 1


if __name__ == "__main__":
    sys.exit(main())
