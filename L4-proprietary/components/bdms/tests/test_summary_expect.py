"""财报预计确收②（净·剩余义务法）+ 财报终止消失③（AR列）同源聚合测试（v3.3）。

口径（owner 2026-12-24 16:40）：全部金额元。
  ②净 = min(未来月预算毛额, max(0, I义务额 − J截止上年已确 − AD 年内已确))
202611 黄金值（元）：毛 26,498,471.01 → 净 20,711,403.60
  （新签 12,192,400.62 / 递延 8,519,002.98）。
  ③ AR 消失：新签 13,693.15 / 递延 534,252.96，合计 547,946.11（聚合取负）。
"""

from __future__ import annotations

import pytest

from bdms.modules.revenue_forecast.summary_expect import (
    future_month_cols,
    extract_expect_from_detail_rows,
    build_expect_detail,
    aggregate_disappeared_ar,
)


def _detail(cat, contract, perf, method, by_month,
            obligation=None, prior=0.0, ytd=0.0, ar=0.0):
    """预算执行表行：by_month={12: 金额}；I=义务额 J=上年已确 AD=年内已确 AR=消失。"""
    from openpyxl.utils import get_column_letter
    gross_future = sum(by_month.values())
    d = {
        "A": cat, "B": contract, "G": perf, "H": method,
        "I": obligation if obligation is not None else prior + ytd + gross_future,
        "J": prior, "AD": ytd, "AR": ar,
    }
    for m, v in by_month.items():
        d[get_column_letter(15 + m)] = v
    return d


def test_future_month_cols_202611():
    assert future_month_cols("202611") == ["AA"]


def test_future_month_cols_202609():
    assert future_month_cols("202609") == ["Y", "Z", "AA"]


def test_future_month_cols_year_end_empty():
    assert future_month_cols("202612") == []


def test_net_deducts_already_recognized():
    """义务额 1,000,000，年内已确 600,000，未来预算 800,000 → 净只剩 400,000。"""
    rows = [_detail("新签", "C1", "C1_01", "时点法", {12: 800_000},
                    obligation=1_000_000, prior=0, ytd=600_000)]
    out = extract_expect_from_detail_rows(rows, "202611")
    assert out["新签"] == pytest.approx(400_000)
    assert out["gross_新签"] == pytest.approx(800_000)
    assert out["already_新签"] == pytest.approx(400_000)


def test_net_never_negative_and_caps_at_gross():
    """已全确（remaining=0）→ 净 0，不计行；剩余充足 → 净=毛。"""
    rows = [
        _detail("新签", "C1", "C1_01", "时点法", {12: 500_000},
                obligation=500_000, prior=0, ytd=500_000),   # 已全确 → 净0
        _detail("递延", "C2", "C2_01", "时段法", {12: 2_000_000}),               # 充足 → 净=毛
    ]
    out = extract_expect_from_detail_rows(rows, "202611")
    assert out["新签"] == pytest.approx(0)
    assert out["递延"] == pytest.approx(2_000_000)
    assert out["合计"] == pytest.approx(2_000_000)
    assert out["row_count"] == 1


def test_extract_aggregates_by_group_excludes_total_rows():
    rows = [
        _detail("新签", "C1", "C1_01", "时段法", {12: 1_000_000}),
        _detail("新签", "C2", "C2_01", "时点法", {12: 3_685_567.85}),
        _detail("递延", "C3", "C3_01", "时段法", {12: 12_812_903.16}),
        {"B": None, "A": None, "AA": 26498471.01, "I": 9e9},  # 合计行排除
    ]
    out = extract_expect_from_detail_rows(rows, "202611")
    assert out["新签"] == pytest.approx(4_685_567.85)
    assert out["递延"] == pytest.approx(12_812_903.16)
    assert out["合计"] == pytest.approx(17_498_471.01)
    assert out["row_count"] == 3


def test_build_expect_detail_keeps_contract_rows_and_balances():
    """穿透：保留合同/履约/方法 + 毛/已确/净三字段，净额守恒。"""
    rows = [
        _detail("新签", "C1", "C1_01", "时段法", {12: 1_000_000},
                obligation=1_000_000, prior=0, ytd=300_000),   # 净 700,000
        _detail("递延", "C2", "C2_01", "时点法", {12: 2_000_000}),              # 净 2,000,000
        {"A": None, "AA": 3_000_000, "I": 9e9},                # 合计行排除
    ]
    detail = build_expect_detail(rows, "202611")
    assert len(detail) == 2
    first = detail[0]
    assert first["contract_no"] == "C1"
    assert first["method"] == "时段法"
    assert first["future_gross"] == pytest.approx(1_000_000)
    assert first["already_recognized"] == pytest.approx(300_000)
    assert first["net_amount"] == pytest.approx(700_000)
    assert sum(d["net_amount"] for d in detail) == pytest.approx(2_700_000)


def test_aggregate_disappeared_ar_groups_and_sums():
    """③ AR 消失金额按 A 列分组（正值返回，服务层取负）。"""
    rows = [
        _detail("新签", "C1", "C1_01", "时点法", {12: 0}, ar=13_693.15),
        _detail("递延", "C2", "C2_01", "时段法", {12: 0}, ar=500_000),
        _detail("递延", "C3", "C3_01", "时点法", {12: 0}, ar=34_252.96),
        {"A": None, "AR": 999_999},  # 合计行排除
    ]
    out = aggregate_disappeared_ar(rows)
    assert out["新签"] == pytest.approx(13_693.15)
    assert out["递延"] == pytest.approx(534_252.96)
    assert out["合计"] == pytest.approx(547_946.11)
    assert out["row_count"] == 3


def test_fully_recognized_rows_do_not_double_count():
    """点1：已确收完（AD>=I−J）但未来月仍列预算的行，净额必为 0，不重复计入。

    覆盖 202611 实测的 249 行形态（如 XSZS2207180462X25：I=42000/AD=42000/AA=42000）。
    """
    rows = [
        _detail("新签", "C1", "C1_01", "时点法", {12: 42_000},
                obligation=42_000, prior=0, ytd=42_000),   # 已全确，AA 仍挂 42000
        _detail("新签", "C2", "C2_01", "时点法", {12: 100_000},
                obligation=200_000, prior=0, ytd=100_000), # 部分确收，净=100000
    ]
    out = extract_expect_from_detail_rows(rows, "202611")
    assert out["新签"] == pytest.approx(100_000)          # 42000 未计入
    assert out["gross_新签"] == pytest.approx(142_000)
    assert out["already_新签"] == pytest.approx(42_000)   # 已确收部分被扣除
