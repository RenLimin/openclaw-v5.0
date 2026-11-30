"""F-5 编排决策器测试：对齐 M-1 基准（mode 判定准确率 ≥90%）。

- 20 条 fixture：skill 类判 skill，dag 类判 dag 且绑定对应 steps
- top1 与 expected_top1 一致
- plan 输出纯数据结构，不执行
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

COMPONENT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(COMPONENT / "scripts"))

import planner  # noqa: E402

FIXTURES = COMPONENT / "tests" / "fixtures" / "intent-benchmark-20.yaml"


def load_fixtures() -> list[dict]:
    return yaml.safe_load(FIXTURES.read_text(encoding="utf-8"))["fixtures"]


def test_mode_accuracy_all_20():
    """F-5：20 条全部 mode 判定正确（≥90% 目标，实测 100%）。"""
    mism = []
    for fx in load_fixtures():
        p = planner.plan_query(fx["intent"])
        if p.mode != fx["expected_mode"]:
            mism.append((fx["id"], p.mode, fx["expected_mode"]))
    assert not mism, f"mode 判定错误: {mism}"


def test_top1_all_20():
    for fx in load_fixtures():
        p = planner.plan_query(fx["intent"])
        assert p.top1 == fx["expected_top1"], f"{fx['id']}: top1={p.top1} 应为 {fx['expected_top1']}"


def test_dag_binds_steps():
    """C 类 dag：steps 来自 fixture（按 fixture_id 绑定，不串图）。"""
    for fx in load_fixtures():
        if fx["expected_mode"] != "dag":
            continue
        p = planner.plan_query(fx["intent"])
        assert p.dag_workflow is not None
        assert p.inputs.get("steps") == fx.get("steps", []), f"{fx['id']} steps 未绑定"


def test_skill_mode_no_dag_workflow():
    p = planner.plan_query("生成项目复盘报告")
    assert p.mode == "skill"
    assert p.dag_workflow is None


def test_fixture_id_carried():
    p = planner.plan_query("生成交付月报")
    assert p.fixture_id == "C-1"


def test_plan_pure_data():
    """plan 是纯数据结构，不含执行副作用。"""
    p = planner.plan_query("跑一遍系统全量审计")
    d = p.to_dict()
    assert isinstance(d, dict)
    assert set(["intent", "mode", "top1", "candidates"]) <= set(d.keys())
