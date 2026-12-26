"""五段式确认收入预算 — 纯内核单元测试（TDD，先写测试）。

覆盖（DESIGN-FORECAST-FIVEPART-UI-v3.0 §1）：
  - 五段命名与顺序（owner 14:04 确认：仅保留名称）
  - 各段金额聚合 + 新签/递延拆分
  - 已确收=actual_ytd（历史事实）；预计确收=财报汇总列（方案甲）
  - 调整段=ones_adjust 覆盖层（终止/重排/跨年移出）
  - ONES 预计确收=ones_supplement 增量
  - 守恒：总额=①+②+③净+④重排后+⑤
"""

from __future__ import annotations

import pytest

from bdms.modules.revenue_forecast.fivepart import (
    FIVEPART_ORDER, FIVEPART_KEYS,
    SEG_ACTUAL, SEG_EXPECT, SEG_ACTUAL_ADJ, SEG_EXPECT_ADJ, SEG_ONES,
    aggregate_fivepart,
)

YI = 1e8


# ─── 段命名与顺序（owner 确认） ───

def test_fivepart_names_and_order():
    assert FIVEPART_ORDER == [
        "财报已确收", "财报预计确收", "ONES调整-已确收", "ONES调整-预计确收", "预计确收新增（ONES）",
    ]


# ─── 纯聚合：五段金额 + 新签/递延拆分 ───

def _row(cat: str, group: str, actual=0.0, locked=0.0,
         dyn_counted=0.0, source="report", amount_future=0.0,
         human_review=None) -> dict:
    return {
        "category_group": group, "actual_ytd": actual, "locked_year": locked,
        "dyn_counted": dyn_counted, "source": source,
        "amount_future": amount_future, "dyn_in_plan": 1,
        "human_review": human_review,
    }


def test_aggregate_actual_is_ytd_split_by_group():
    rows = [
        _row("新签", "新签", actual=65_000_000),
        _row("递延", "递延", actual=65_000_000),
    ]
    out = aggregate_fivepart(rows)
    seg = out[SEG_ACTUAL]
    assert seg["total"] == pytest.approx(130_000_000)
    assert seg["by_group"]["新签"] == pytest.approx(65_000_000)
    assert seg["by_group"]["递延"] == pytest.approx(65_000_000)


def test_aggregate_expect_from_locked_scheme_a():
    """方案甲：预计确收取财报汇总 sheet 预计确收列（这里用 locked 代表该列落库值）。"""
    rows = [
        _row("新签", "新签", actual=65_000_000, locked=14_000_000),
        _row("递延", "递延", actual=65_000_000, locked=13_000_000),
    ]
    out = aggregate_fivepart(rows)
    seg = out[SEG_EXPECT]
    assert seg["total"] == pytest.approx(27_000_000)
    assert seg["by_group"]["新签"] == pytest.approx(14_000_000)
    assert seg["by_group"]["递延"] == pytest.approx(13_000_000)


def test_aggregate_adjust_segments_from_ones_adjust():
    """③已确收调整：终止类冲减；④预计确收调整：重排净额。"""
    rows = [
        # ③ 终止：human_review=adjust_cancel → 冲减已确收（amount_future 为原额）
        _row("新签", "新签", actual=5_000_000, source="ones_adjust",
             amount_future=1_000_000, human_review="adjust_cancel"),
        # ④ 重排：调整后 dyn_counted 与 原额差
        _row("递延", "递延", actual=0, source="ones_adjust",
             amount_future=2_000_000, dyn_counted=1_500_000,
             human_review="adjust_month:12"),
        _row("递延", "递延", actual=0, source="ones_adjust",
             amount_future=2_000_000, dyn_counted=0,
             human_review="adjust_cross_year"),
    ]
    out = aggregate_fivepart(rows)
    seg3 = out[SEG_ACTUAL_ADJ]
    # 终止冲减 = -原额
    assert seg3["total"] == pytest.approx(-1_000_000)
    seg4 = out[SEG_EXPECT_ADJ]
    # 重排净额 = Σ(dyn_counted - amount_future) + 跨年移出(-原额)
    assert seg4["total"] == pytest.approx((1_500_000 - 2_000_000) + (0 - 2_000_000))


def test_aggregate_ones_from_supplement():
    rows = [
        _row("新签", "新签", source="ones_supplement", dyn_counted=8_000_000),
        _row("递延", "递延", source="ones_supplement", dyn_counted=7_000_000),
    ]
    out = aggregate_fivepart(rows)
    seg = out[SEG_ONES]
    assert seg["total"] == pytest.approx(15_000_000)
    assert seg["by_group"]["新签"] == pytest.approx(8_000_000)
    assert seg["by_group"]["递延"] == pytest.approx(7_000_000)


def test_aggregate_totals_constant():
    """守恒：总额 = ①+②+③+④+⑤。"""
    rows = [
        _row("新签", "新签", actual=65_000_000, locked=14_000_000),
        _row("递延", "递延", actual=65_000_000, locked=13_000_000),
        _row("新签", "新签", source="ones_adjust", amount_future=1_000_000,
             human_review="adjust_cancel"),
        _row("递延", "递延", source="ones_adjust", amount_future=2_000_000,
             dyn_counted=1_500_000, human_review="adjust_month:12"),
        _row("递延", "递延", source="ones_supplement", dyn_counted=8_000_000),
    ]
    out = aggregate_fivepart(rows)
    total = sum(out[k]["total"] for k in FIVEPART_KEYS)
    assert total == pytest.approx(
        130_000_000 + 27_000_000 - 1_000_000 + (1_500_000 - 2_000_000) + 8_000_000)


def test_aggregate_excludes_empty_category():
    """category_group 为空的行不进入任何段（与 report 现行口径一致）。"""
    rows = [
        _row("新签", "", actual=10_000_000),
        _row("递延", "递延", actual=5_000_000),
    ]
    out = aggregate_fivepart(rows)
    assert out[SEG_ACTUAL]["total"] == pytest.approx(5_000_000)


def test_aggregate_adjust_early_brings_amount_in():
    """点2b：adjust_early（原排次年→本年交付）在④段净效应 = +调入额。

    落库形态：amount_future（原额列）=0、dyn_counted=调入额 → 净额 = dyn - amount_future。
    """
    rows = [
        _row("新签", "新签", actual=0, source="ones_adjust",
             amount_future=0.0, dyn_counted=1_600_000.0,
             human_review="adjust_early:2026-12-04"),
    ]
    out = aggregate_fivepart(rows)
    assert out[SEG_EXPECT_ADJ]["by_group"]["新签"] == pytest.approx(1_600_000.0)
    assert out[SEG_EXPECT_ADJ]["total"] == pytest.approx(1_600_000.0)


def test_aggregate_early_and_cross_year_are_symmetric():
    """调增（+）与跨年移出（−）在④段方向相反、符号正确。"""
    rows = [
        _row("新签", "新签", source="ones_adjust",
             amount_future=0.0, dyn_counted=800_000.0,
             human_review="adjust_early:2026-12-20"),
        _row("递延", "递延", source="ones_adjust",
             amount_future=900_000.0, dyn_counted=0.0,
             human_review="adjust_cross_year:2027-01-15"),
    ]
    out = aggregate_fivepart(rows)
    seg4 = out[SEG_EXPECT_ADJ]
    assert seg4["by_group"]["新签"] == pytest.approx(800_000.0)
    assert seg4["by_group"]["递延"] == pytest.approx(-900_000.0)
    assert seg4["total"] == pytest.approx(-100_000.0)
