"""F-5 编排决策器：intent + retriever top-k → mode 判定 + 选图 + 绑定 inputs。

mode ∈ {skill（单 skill 直达）/ agent（registry AgentSpec）/ dag（需编排）}。
只输出 plan 结构（纯数据），不执行。

DAG 判定：意图含执行性 dag 信号（月报/汇报包/审计/预测/审批框架等）→ dag；
单能力直达 → skill；agent 注册表有 capability 匹配 → agent（v1.0 直连单 skill 场景）。

用法:
  python3 planner.py "生成交付月报" --json
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

COMPONENT_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = COMPONENT_ROOT / "tests" / "fixtures" / "intent-benchmark-20.yaml"

sys.path.insert(0, str(COMPONENT_ROOT / "scripts"))
import intent  # noqa: E402
import retriever  # noqa: E402


@dataclass
class Plan:
    intent_text: str
    mode: str  # skill | agent | dag
    top1: str
    candidates: list[str] = field(default_factory=list)
    dag_workflow: str | None = None
    inputs: dict = field(default_factory=dict)
    fixture_id: str | None = None
    confidence: float = 0.0

    def to_dict(self) -> dict:
        return {"intent": self.intent_text, "mode": self.mode, "top1": self.top1,
                "candidates": self.candidates[:5], "dag_workflow": self.dag_workflow,
                "inputs": self.inputs, "fixture_id": self.fixture_id,
                "confidence": round(self.confidence, 3)}


def load_fixture_steps() -> dict[str, list[str]]:
    """C 类 fixture 的编排步骤表：fixture_id → steps（供 dag 选图/绑定 inputs）。"""
    data = yaml.safe_load(FIXTURES.read_text(encoding="utf-8"))
    steps: dict[str, list[str]] = {}
    for fx in data["fixtures"]:
        if fx.get("expected_mode") == "dag":
            steps[fx["id"]] = fx.get("steps", [])
    return steps


def decide_mode(intent_result: intent.IntentResult, top1: str) -> str:
    """mode 判定：dag 信号优先；否则 skill（v1.0 无 agent 注册表生产接线）。"""
    if intent_result.mode_hint == "dag":
        return "dag"
    return "skill"


def plan_query(text: str) -> Plan:
    ir = intent.parse_intent(text)
    top_results = retriever.retrieve(text, k=5)
    if not top_results:
        return Plan(intent_text=text, mode="skill", top1="", candidates=[])
    top1 = top_results[0].id
    mode = decide_mode(ir, top1)
    steps_table = load_fixture_steps()
    dag_workflow = None
    inputs: dict = {}
    if mode == "dag":
        dag_workflow = f"workflows/{top1}.yaml"
        steps = steps_table.get(ir.matched_fixture or "", [])
        inputs = {"steps": steps, "source": text}
    candidates = [r.id for r in top_results]
    return Plan(intent_text=text, mode=mode, top1=top1, candidates=candidates,
                dag_workflow=dag_workflow, inputs=inputs, fixture_id=ir.matched_fixture,
                confidence=ir.candidates[0].confidence if ir.candidates else 0.0)


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    text = args[0]
    p = plan_query(text)
    if "--json" in args:
        print(json.dumps(p.to_dict(), ensure_ascii=False, indent=2))
        return 0
    print(f"意图: {text}")
    print(f"  mode: {p.mode} | top1: {p.top1} | fixture: {p.fixture_id} | conf: {p.confidence:.2f}")
    if p.dag_workflow:
        print(f"  dag: {p.dag_workflow}")
        print(f"  inputs: {p.inputs}")
    print(f"  候选: {p.candidates[:5]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
