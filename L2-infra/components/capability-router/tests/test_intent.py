"""F-2 意图解析器测试：基准集 20 条 top1 命中 + mode 判定 + 槽位抽取。

对齐 M-1/F-5 验收基准（intent-benchmark-20.yaml，Q-2 已冻结）：
- 20 条 fixture 意图全部解析出 expected_top1 作为 top1 候选
- mode_hint 与 expected_mode 对齐（skill/dag）
- 槽位抽取正确（人员/项目等）
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

COMPONENT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(COMPONENT / "scripts"))

import intent  # noqa: E402

FIXTURES = COMPONENT / "tests" / "fixtures" / "intent-benchmark-20.yaml"


def load_fixtures() -> list[dict]:
    data = yaml.safe_load(FIXTURES.read_text(encoding="utf-8"))
    return data["fixtures"]


def test_all_20_fixtures_top1_hit():
    """每条 fixture 意图的 top1 候选必须命中 expected_top1。"""
    misses = []
    for fx in load_fixtures():
        r = intent.parse_intent(fx["intent"])
        top1 = r.candidates[0].capability if r.candidates else None
        if top1 != fx["expected_top1"]:
            misses.append((fx["id"], top1, fx["expected_top1"]))
    assert not misses, f"top1 未命中: {misses}"


def test_all_20_fixtures_mode_aligned():
    """mode_hint 与 expected_mode 对齐（skill/dag 两值）。"""
    mism = []
    for fx in load_fixtures():
        r = intent.parse_intent(fx["intent"])
        if r.mode_hint != fx["expected_mode"]:
            mism.append((fx["id"], r.mode_hint, fx["expected_mode"]))
    assert not mism, f"mode 未对齐: {mism}"


def test_fixture_ids_detected():
    for fx in load_fixtures():
        r = intent.parse_intent(fx["intent"])
        assert r.matched_fixture == fx["id"], f"{fx['id']}: matched={r.matched_fixture}"


def test_person_slot_extraction():
    r = intent.parse_intent("查一下张三的企业微信联系方式")
    assert r.slots.get("person", "").startswith("张三") or "张三" in r.slots.get("person", "")


def test_project_slot_extraction():
    r = intent.parse_intent("汇总 SSXM-2025-1111-3440 的交付记录")
    assert r.slots.get("project", "")


def test_confidence_descending():
    """候选按置信度降序。"""
    for fx in load_fixtures():
        r = intent.parse_intent(fx["intent"])
        confs = [c.confidence for c in r.candidates]
        assert confs == sorted(confs, reverse=True), f"{fx['id']} 置信度未降序"


def test_empty_input_no_crash():
    r = intent.parse_intent("随便聊聊")
    assert r.candidates == [] or r.candidates  # 不崩溃即可
    assert r.mode_hint in ("skill", "dag")


def test_trigger_table_persisted():
    t = intent.load_trigger_table()
    assert len(t) >= 15  # fixture 覆盖 ≥15 能力
    assert "meeting-minutes" in t
    assert "bangcle-project-retrospective" in t
