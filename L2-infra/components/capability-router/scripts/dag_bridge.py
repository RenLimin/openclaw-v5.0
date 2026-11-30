"""F-6 DAG 适配桥：plan → workflow YAML + inputs → 调 dag-orchestrator/scripts/runner.py。

契约（DESIGN-v1.0 §2.6 裁定）：直接复用 runner.py CLI + 其 --dispatch agent 后端；
RuntimeAdapter 只用于直连单 skill/agent 场景（planner 的 agent mode）。
不在本组件内再造派发层；子进程一律绝对路径兜底（AGENTS.md 2026-11-19 教训）。

用法:
  python3 dag_bridge.py --plan '{"top1":"customer-delivery-intelligence","inputs":{...}}'
  python3 dag_bridge.py customer-delivery-intelligence --dispatch echo
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

COMPONENT_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = COMPONENT_ROOT.parent.parent.parent
RUNNER = REPO_ROOT / "L2-infra" / "skills" / "dag-orchestrator" / "scripts" / "runner.py"
WORKFLOWS_DIR = REPO_ROOT / "L2-infra" / "skills" / "dag-orchestrator" / "workflows"

# workflow 名 → 固化 YAML 文件映射（planner 的 dag_workflow 字段引用）
WORKFLOW_MAP = {
    "customer-delivery-intelligence": "delivery-monthly-report.yaml",
    "bdms-revenue-forecast": "revenue-monthly-report.yaml",
    "system-governor": "system-health-check.yaml",
    "contract-approval": "data-quality-audit.yaml",
}


@dataclass
class DagRunResult:
    ok: bool
    run_id: str
    summary: str
    stdout: str = ""
    error: str = ""

    def to_dict(self) -> dict:
        return {"ok": self.ok, "run_id": self.run_id, "summary": self.summary,
                "stdout_tail": self.stdout[-800:], "error": self.error[:300]}


def resolve_workflow(top1: str) -> Path | None:
    """按 planner top1 解析固化 workflow 文件。"""
    name = WORKFLOW_MAP.get(top1)
    if not name:
        return None
    wf = WORKFLOWS_DIR / name
    return wf if wf.is_file() else None


def run_dag(top1: str, inputs: dict | None = None, dispatch: str = "echo",
            max_workers: int = 3, run_id: str | None = None) -> DagRunResult:
    """调 runner.py 执行 workflow。

    dispatch: echo=框架演示（默认，零副作用）；agent=openclaw CLI 真实派发。
    v1.0 测试默认 echo；agent 派发需显式开启（真实执行有副作用）。
    """
    wf = resolve_workflow(top1)
    if wf is None:
        return DagRunResult(ok=False, run_id="", summary="",
                            error=f"未找到 workflow: {top1}（可用: {list(WORKFLOW_MAP)}）")
    runner = shutil.which("python3") or "/opt/homebrew/bin/python3"
    cmd = [runner, str(RUNNER), str(wf), "--max-workers", str(max_workers),
           "--dispatch", dispatch]
    if run_id:
        cmd += ["--run-id", run_id]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        out = proc.stdout
        # runner 的 JSON 输出通常在 stdout 尾部
        summary = out.strip().splitlines()[-1] if out.strip() else ""
        return DagRunResult(ok=proc.returncode == 0, run_id=run_id or "",
                            summary=summary, stdout=out, error=proc.stderr)
    except subprocess.TimeoutExpired:
        return DagRunResult(ok=False, run_id="", summary="", error="runner 超时(60s)")
    except OSError as e:
        return DagRunResult(ok=False, run_id="", summary="", error=f"调用失败: {e}")


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if "--plan" in args:
        plan = json.loads(args[args.index("--plan") + 1])
        top1 = plan.get("top1", "")
        inputs = plan.get("inputs", {})
    elif args:
        top1 = args[0]
        inputs = {}
    else:
        print(__doc__)
        return 2
    dispatch = "agent" if "--dispatch" in args and args[args.index("--dispatch") + 1] == "agent" else "echo"
    r = run_dag(top1, inputs=inputs, dispatch=dispatch)
    print(json.dumps(r.to_dict(), ensure_ascii=False, indent=2))
    return 0 if r.ok else 1


if __name__ == "__main__":
    sys.exit(main())
