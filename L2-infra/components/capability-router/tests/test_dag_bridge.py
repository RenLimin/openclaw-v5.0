"""P3 测试：dag_bridge 端到端 + registry_client 契约接线 + M-8 运行时隔离。

- M-4：dag_bridge echo 后端真实跑通 ≥2 张固化图
- M-7：registry_client 消费 AgentRegistry ABC（find_by_capability/list）
- M-8：全组件 0 处 `import openclaw`
"""

from __future__ import annotations

import sys
from pathlib import Path

COMPONENT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(COMPONENT / "scripts"))

import dag_bridge  # noqa: E402
import registry_client  # noqa: E402


def test_dag_bridge_runs_two_workflows():
    """M-4：至少 2 张固化图 echo 后端真实跑通。"""
    ok_count = 0
    for top1 in ("customer-delivery-intelligence", "bdms-revenue-forecast"):
        r = dag_bridge.run_dag(top1, dispatch="echo")
        assert r.ok, f"{top1}: {r.error}"
        assert "success" in r.summary or r.ok
        ok_count += 1
    assert ok_count >= 2


def test_dag_bridge_workflow_map():
    """4 张固化图全部可解析。"""
    for top1 in dag_bridge.WORKFLOW_MAP:
        wf = dag_bridge.resolve_workflow(top1)
        assert wf is not None and wf.is_file(), f"{top1} workflow 缺失"


def test_dag_bridge_unknown_workflow_fails_closed():
    r = dag_bridge.run_dag("unknown-skill")
    assert not r.ok
    assert "未找到 workflow" in r.error


def test_registry_client_contract():
    """M-7：能 import AgentRegistry ABC + 调 find_by_capability（不抛异常）。"""
    mods = registry_client._load_registry_module()
    assert mods is not None, "agent-registry ABC 不可 import"
    r = registry_client.find_by_capability("contract")
    assert r.available is False  # L1 空表，fail-closed 预期
    assert isinstance(r.specs, list)


def test_registry_client_list():
    r = registry_client.list_agents()
    assert isinstance(r.specs, list)


def test_runtime_isolation_no_openclaw_import():
    """M-8：全组件 0 处 `import openclaw`（scripts 目录全部扫描）。"""
    scripts_dir = COMPONENT / "scripts"
    violations = []
    for f in scripts_dir.glob("*.py"):
        src = f.read_text(encoding="utf-8")
        for line in src.splitlines():
            stripped = line.strip()
            if stripped.startswith("import openclaw") or stripped.startswith("from openclaw"):
                violations.append(f"{f.name}: {stripped}")
    assert not violations, f"违反 M-8: {violations}"


def test_runtime_isolation_no_bare_openclaw_cli():
    """子进程不裸调 openclaw CLI（须绝对路径/which 兜底）。"""
    for f in (COMPONENT / "scripts").glob("*.py"):
        src = f.read_text(encoding="utf-8")
        assert "subprocess.run([\"openclaw\"" not in src
        assert "subprocess.run(['openclaw'" not in src
