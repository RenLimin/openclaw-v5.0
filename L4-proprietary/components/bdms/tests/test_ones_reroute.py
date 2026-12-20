"""ONES 日期重算：用 ONES 实时日期重分类 forecast_line 动态口径（增量/全量）。"""
import pytest

from bdms.modules.revenue_forecast.ones_reroute import reroute_dyn_category


def test_due_2026_from_est_accept():
    """ONES 预估验收 2026-12-31 → DUE_2026 12 月。"""
    cat, month = reroute_dyn_category("2026-12-31", "", "")
    assert cat == "DUE_2026"
    assert month == 12


def test_due_2026_from_est_deliver():
    """无验收日期时用预估交付 2026-10-15 → DUE_2026 10 月。"""
    cat, month = reroute_dyn_category("", "2026-10-15", "")
    assert cat == "DUE_2026"
    assert month == 10


def test_pipeline_when_future():
    """验收日期跨 2027 → IN_PIPELINE（不计入 DUE_2026 月份）。"""
    cat, month = reroute_dyn_category("2027-01-15", "", "")
    assert cat == "IN_PIPELINE"
    assert month is None


def test_closed_keeps_due():
    """已结项（有实际结项日期）且验收 2026 内 → DUE_2026（实际已完成月）。"""
    cat, month = reroute_dyn_category("2026-10-20", "", "2026-10-18")
    assert cat == "DUE_2026"
    assert month == 10


def test_missing_dates_pipeline():
    """无任何日期 → IN_PIPELINE（有 ONES 状态但日期缺失，保守归 pipeline）。"""
    cat, month = reroute_dyn_category("", "", "")
    assert cat == "IN_PIPELINE"
    assert month is None
