#!/usr/bin/env python3
"""subagent_ctx_guard 回归测试。

事故 2026-12-04 防护：
- fork/embedded 继承基线（71k+）必须被计入，不再用写死 8k 给虚假安全结论；
- 单轮 tool call 硬上限 15 强制分段；
- 基线逼近上限时标记 baseline_overflow，建议换 fresh/isolated。
"""
import importlib.util
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "subagent_ctx_guard.py"


def _load():
    spec = importlib.util.spec_from_file_location("sag", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["sag"] = mod
    spec.loader.exec_module(mod)
    return mod


sag = _load()
MODEL = "model-scheduling/auto"   # 有效 ctx 200k


def test_fresh_small_task_no_segmentation():
    r = sag.calc_budget("小任务", 5, MODEL, mode="fresh")
    assert r["baseline_tokens"] == 8000
    assert r["needs_segmentation"] is False
    assert r["segments"] == 1


def test_fork_baseline_counted_not_hardcoded():
    """fork 模式基线必须是 70k，不是旧的写死 8000。"""
    r = sag.calc_budget("任务", 5, MODEL, mode="fork")
    assert r["baseline_tokens"] == 70000
    assert r["baseline_tokens"] != 8000


def test_tool_call_hard_limit_forces_segmentation():
    """20 步 > 15 硬上限 → 即使总 token 没爆也必须分段。"""
    r = sag.calc_budget("任务", 20, MODEL, mode="fresh")
    assert r["needs_segmentation"] is True
    assert r["per_segment_steps"] <= sag.MAX_TOOL_CALLS_PER_TURN
    assert r["segments"] >= 2


def test_explicit_max_tool_calls_respected():
    r = sag.calc_budget("任务", 10, MODEL, mode="fresh",
                        max_tool_calls_per_turn=5)
    assert r["per_segment_steps"] == 5
    assert r["segments"] == 2


def test_baseline_overflow_flags_fork_on_small_ctx_model():
    """基线 ≥ 有效上限 → baseline_overflow，强制换模式。"""
    r = sag.calc_budget("任务", 3, "coding-plan/doubao-seed-2-1-turbo",
                        mode="fork", baseline_tokens=200000)
    assert r["baseline_overflow"] is True
    assert r["needs_segmentation"] is True
    assert any("isolated/fresh" in x or "禁止用" in x for x in r["recommendations"])


def test_fork_over_half_warns_but_not_overflow():
    """fork 70k 基线超 50%(100k? 否；200k 的一半=100k) → 用显式基线压过 50%。"""
    r = sag.calc_budget("任务", 3, MODEL, mode="fork",
                        baseline_tokens=120000)
    # 120k > 100k safe_threshold，但 < 170k usable_ceiling → 警告非溢出
    assert r["baseline_overflow"] is False
    assert any("50% 安全线" in x for x in r["recommendations"])


def test_segments_cover_all_steps():
    r = sag.calc_budget("任务", 40, MODEL, mode="fresh")
    assert r["per_segment_steps"] * r["segments"] >= 40


def test_explicit_baseline_overrides_mode():
    r = sag.calc_budget("任务", 3, MODEL, mode="fresh",
                        baseline_tokens=50000)
    assert r["baseline_tokens"] == 50000
