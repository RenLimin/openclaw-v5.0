"""五段式确认收入预算 — service/API 集成测试（真实库 202611）。

验证：
  - service.get_fivepart_overview 返回五段 + 拆分
  - API /api/forecast/fivepart 可用
  - 段顺序、名称、total 守恒
"""

from __future__ import annotations

import pytest

from bdms.modules.revenue_forecast.service import ForecastService

P = "202611"


@pytest.fixture(scope="module")
def ov():
    return ForecastService().get_fivepart_overview(P)


def test_fivepart_segment_names(ov):
    names = [s["name"] for s in ov["segments"]]
    assert names == ["财报已确收", "财报预计确收", "ONES调整-已确收", "ONES调整-预计确收", "预计确收新增（ONES）"]


def test_fivepart_actual_matches_ytd(ov):
    """① 财报已确收 = forecast_period.actual_ytd 权威值 ≈ 1.30 亿（图1 口径）。"""
    seg = ov["segments"][0]
    assert seg["total"] == pytest.approx(129_872_458, abs=1e4)
    # 拆分按 line 聚合 actual 比例缩放后应与 1.30 亿一致
    assert seg["by_group"]["新签"] + seg["by_group"]["递延"] == pytest.approx(129_872_458, abs=1e4)


def test_fivepart_total_constant(ov):
    total = sum(s["total"] for s in ov["segments"])
    assert total == pytest.approx(ov["total"], abs=1e3)


def test_fivepart_generated_at(ov):
    assert ov["generated_at"]


def test_fivepart_expect_is_remaining_obligation_net(ov):
    """② 财报预计确收 = 剩余义务法净额 20,711,403.60（毛 26,498,471.01 抵扣提前确收后）。"""
    seg = ov["segments"][1]
    assert seg["key"] == "expect"
    assert seg["total"] == pytest.approx(20_711_403.60, abs=1.0)
    assert seg["by_group"]["新签"] == pytest.approx(12_192_400.62, abs=1.0)
    assert seg["by_group"]["递延"] == pytest.approx(8_519_002.98, abs=1.0)
    assert seg["unit"] == "元"
    assert seg["source_unit"] == "元"  # 取自预算执行表（元）


def test_fivepart_actual_adj_includes_report_ar_disappeared(ov):
    """③ ONES调整-已确收 含财报 AR 终止消失 −547,946.11（当前 ONES cancel=0，即等于 AR）。"""
    seg = ov["segments"][2]
    assert seg["key"] == "actual_adj"
    assert seg["total"] == pytest.approx(-547_946.11, abs=1.0)
    assert seg["by_group"]["新签"] == pytest.approx(-13_693.15, abs=1.0)
    assert seg["by_group"]["递延"] == pytest.approx(-534_252.96, abs=1.0)


def test_fivepart_ones_segment_renamed_and_matches_lines(ov):
    """⑤ 改名「预计确收新增（ONES）」，金额=库内 ones_supplement dyn_counted 之和。"""
    import sqlite3
    seg = ov["segments"][4]
    assert seg["key"] == "ones"
    assert seg["name"] == "预计确收新增（ONES）"
    c = sqlite3.connect("data/bdms.db")
    want = c.execute(
        "SELECT COALESCE(SUM(dyn_counted),0) FROM forecast_line "
        "WHERE period=? AND source='ones_supplement'", (P,)).fetchone()[0]
    assert seg["total"] == pytest.approx(want, abs=1.0)


def test_fivepart_segment_source_metadata_present(ov):
    """每段带来源系统与原始单位，便于溯源，金额基准一律元。"""
    for seg in ov["segments"]:
        assert seg["unit"] == "元"
        assert seg.get("source_name")
        assert seg.get("logic")


def test_fivepart_ones_supplement_count(ov):
    """⑤ 覆盖：落盘预测行数 + 去重义务数，均与库一致。"""
    import sqlite3
    c = sqlite3.connect("data/bdms.db")
    want_n = c.execute(
        "SELECT COUNT(*) FROM forecast_line "
        "WHERE period=? AND source='ones_supplement'", (P,)).fetchone()[0]
    assert ov["ones_supplement_count"] == want_n
    assert ov["ones_obligation_count"] >= 520  # 2026-12-25 全量重导（owner 基准 522）
    assert ov["unit"] == "元"
