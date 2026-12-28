"""①②③ 财报校准降级告警（owner 2026-12-28：明细缺失禁止静默回退，必须显式告警）。"""

from __future__ import annotations

import sqlite3

from bdms.modules.revenue_forecast.fivepart import (
    SEG_ACTUAL, SEG_EXPECT, SEG_ACTUAL_ADJ,
    aggregate_fivepart, apply_financial_calibration,
)


def _empty_conn() -> sqlite3.Connection:
    """只有 forecast_line、无 rr_sheet_row / forecast_summary_expect 的最小库。"""
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute(
        """CREATE TABLE forecast_line(
             period TEXT, source TEXT, category_group TEXT, obligation_id TEXT,
             actual_ytd REAL, locked_year REAL, dyn_counted REAL,
             amount_future REAL, dyn_in_plan INTEGER, human_review TEXT,
             dyn_category TEXT)"""
    )
    return c


def _codes(segs) -> set:
    return {w["code"] for w in segs.get("_warnings", [])}


def test_warnings_when_all_financial_detail_missing():
    c = _empty_conn()
    # 一行非零 actual 让①进入分组逻辑；无任何财报明细表/快照
    c.execute(
        "INSERT INTO forecast_line VALUES ('202611','report','新签','o1',"
        "1000,0,0,0,1,NULL,'ALREADY_DONE')"
    )
    c.commit()
    segs = aggregate_fivepart([dict(r) for r in c.execute(
        "SELECT category_group,actual_ytd,locked_year,dyn_counted,amount_future,source,human_review "
        "FROM forecast_line")])
    apply_financial_calibration(c, segs, "202611", actual_ytd=1000.0)
    codes = _codes(segs)
    # ①比例缩放回退、②明细+快照均缺、③AR 未叠加 —— 三处都必须显式告警
    assert "actual_group_fallback" in codes
    assert "expect_detail_missing" in codes
    assert "disappeared_detail_missing" in codes
    assert segs[SEG_ACTUAL]["group_source"] == "scaled_fallback"
    assert segs[SEG_EXPECT]["net_source"] == "missing_detail"
    c.close()


def test_snapshot_gross_fallback_warns_on_caliber_change():
    """实时明细缺失但有快照：②退回旧毛额口径，必须告警（口径已从净额变毛额）。"""
    c = _empty_conn()
    c.execute(
        """CREATE TABLE forecast_summary_expect(
             period TEXT, expect_new REAL, expect_defer REAL, expect_total REAL,
             source_row_count INTEGER, source_sheet TEXT, created_at TEXT)"""
    )
    c.execute(
        "INSERT INTO forecast_summary_expect VALUES ('202611',100,200,300,9,'预算执行表','t')"
    )
    c.commit()
    segs = aggregate_fivepart([])
    apply_financial_calibration(c, segs, "202611", actual_ytd=None)
    codes = _codes(segs)
    assert "expect_snapshot_gross_fallback" in codes
    assert segs[SEG_EXPECT]["net_source"] == "snapshot_gross_fallback"
    # 快照无抵扣拆分 → 不应伪造毛额/抵扣字段
    assert "gross_total" not in segs[SEG_EXPECT]
    c.close()
