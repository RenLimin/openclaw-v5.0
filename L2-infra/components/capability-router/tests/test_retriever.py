"""F-3 检索器测试：对齐 M-1（Hit@5 ≥90%）/ M-2（误召回 ≤10%）。

基准：intent-benchmark-20.yaml（Q-2 冻结）。每条意图检索 top-5 必须含 expected_top1；
误召回判定：top-5 中出现与 expected_set 无关且与意图明显无关的条目。

另测：非 skill 组件不进 top-k、intent 锚点优先。
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

COMPONENT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(COMPONENT / "scripts"))

import retriever  # noqa: E402

FIXTURES = COMPONENT / "tests" / "fixtures" / "intent-benchmark-20.yaml"
TOP_K = 5


def load_fixtures() -> list[dict]:
    return yaml.safe_load(FIXTURES.read_text(encoding="utf-8"))["fixtures"]


def test_hit_at_5_all_20():
    """M-1：20 条全部 top-5 命中 expected_top1。"""
    misses = []
    for fx in load_fixtures():
        results = retriever.retrieve(fx["intent"], k=TOP_K)
        ids = [r.id for r in results]
        if fx["expected_top1"] not in ids:
            misses.append((fx["id"], fx["expected_top1"], ids[:3]))
    assert not misses, f"Hit@5 未达标: {misses}"


def test_hit_rate_at_least_90pct():
    """M-1 数值化：≥18/20。"""
    hits = 0
    for fx in load_fixtures():
        ids = [r.id for r in retriever.retrieve(fx["intent"], k=TOP_K)]
        if fx["expected_top1"] in ids:
            hits += 1
    assert hits >= 18, f"命中率 {hits}/20 < 90%"


def test_top1_priority():
    """intent 候选必须排首位（B-4 等争议项已定标）。"""
    for fx in load_fixtures():
        results = retriever.retrieve(fx["intent"], k=TOP_K)
        assert results[0].id == fx["expected_top1"], f"{fx['id']}: top1={results[0].id} 应为 {fx['expected_top1']}"


def test_no_non_skill_components():
    """非 skill 组件（无 skill- 前缀、不在 index）不进 top-k。"""
    for fx in load_fixtures():
        for r in retriever.retrieve(fx["intent"], k=TOP_K):
            assert r.source == "self-built-skill", f"{fx['id']}: {r.id} source={r.source}"


def test_b1_semantic_arbitration():
    """B-1 定标：top1=retrospective（rectification 是不同产出物，算竞品但排后）。"""
    results = retriever.retrieve("生成项目复盘报告", k=TOP_K)
    ids = [r.id for r in results]
    assert results[0].id == "bangcle-project-retrospective"
    assert "customer-rectification-report" in ids  # 竞品应进候选集


def test_b4_governor_over_dag():
    """B-4 定标：governor 优先于 dag-orchestrator。"""
    results = retriever.retrieve("梳理系统架构缺陷并出整改方案", k=TOP_K)
    ids = [r.id for r in results]
    assert results[0].id == "system-governor"
    assert "dag-orchestrator" not in ids[:3]  # dag 引擎不应进前三


def test_b7_component_first():
    """B-7 定标：product-kb 直达优先于入口类 product-manager-expert。"""
    results = retriever.retrieve("查某个产品/功能的官方口径与SKU信息", k=TOP_K)
    ids = [r.id for r in results]
    assert results[0].id == "product-kb"
    assert ids.index("product-kb") < ids.index("product-manager-expert")


def test_a4_selfbuilt_first():
    """A-4 定标：自建 wecomcli-contact 优先（plugin 兜底不参与检索）。"""
    results = retriever.retrieve("查一下张三的企业微信联系方式", k=TOP_K)
    assert results[0].id == "wecomcli-contact"


def test_k_param():
    results = retriever.retrieve("生成项目复盘报告", k=3)
    assert len(results) <= 3
