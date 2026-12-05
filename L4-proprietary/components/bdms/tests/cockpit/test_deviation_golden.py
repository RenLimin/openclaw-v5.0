"""AC2：KPI4/KPI5 偏差计算与黄金 BQ:BX 逐行对齐 + 双口径汇总（D14/D15）。"""
from __future__ import annotations

import csv
from pathlib import Path

import pytest

from bdms.modules.cockpit.deviation import (
    plan_deviation, actual_deviation, aggregate, plan_month_deviation)

FIXTURE = Path(__file__).parent / "fixtures" / "golden_202606_kpi45.csv"


def _load():
    with open(FIXTURE, encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def rows():
    return _load()


def test_plan_kpi4_row_by_row(rows):
    bad = []
    for i, r in enumerate(rows):
        d = plan_deviation(r)
        if (d.diff != int(r["bq_diff"]) or d.cross_month != r["bs_crossmonth"]
                or abs(d.score - float(r["bt_score"])) > 1e-9):
            if len(bad) < 15:
                bad.append((i + 3, r["bq_diff"], d.diff, r["bs_crossmonth"],
                            d.cross_month, r["bt_score"], d.score))
    if bad:
        import pprint; pprint.pp(bad)
    assert not bad


def test_actual_kpi5_row_by_row(rows):
    bad = []
    for i, r in enumerate(rows):
        d = actual_deviation(r)
        if (d.diff != int(r["bu_diff"]) or d.cross_month != r["bw_crossmonth"]
                or abs(d.score - float(r["bx_score"])) > 1e-9):
            if len(bad) < 15:
                bad.append((i + 3, r["bu_diff"], d.diff, r["bw_crossmonth"],
                            d.cross_month, r["bx_score"], d.score))
    if bad:
        import pprint; pprint.pp(bad)
    assert not bad


def test_plan_kpi4_aggregate_dual_caliber(rows):
    a = aggregate(rows, "plan")
    assert a["total_rows"] == 15680
    assert a["total_penalty"] == 1194.5
    assert a["score_05"] == 355 and a["score_1"] == 1017
    assert a["assessed_count"] == 1372
    # A 复刻月报（真实行数，无表头 +1）
    assert abs(a["deviation_rate"] - 1194.5 / 15680) < 1e-6
    assert abs(a["deviation_rate"] - 0.07617499) < 1e-5
    # B 严格考核
    assert a["deviation_rate_strict"] == round(1194.5 / 1372, 6)
    # 经营口径月数（全量分母）
    assert a["mean_abs_month"] is not None and a["mean_abs_month"] >= 0
    assert a["mean_abs_month_denominator"] == 15680


def test_actual_kpi5_aggregate_dual_caliber(rows):
    a = aggregate(rows, "actual")
    assert a["total_rows"] == 15680
    assert a["total_penalty"] == 1040.5
    assert a["score_05"] == 445 and a["score_1"] == 818
    assert abs(a["deviation_rate"] - 1040.5 / 15680) < 1e-6
    assert abs(a["deviation_rate"] - 0.06635419) < 1e-5
    assert a["deviation_rate_strict"] == round(1040.5 / a["assessed_count"], 6)
    assert "mean_abs_month" not in a     # 月数口径仅 KPI4


def test_calendar_month_diff_examples():
    # 6/25 → 7/2 = 1 个日历月；同年同月=0；跨年 2025-12→2026-02=2
    assert plan_month_deviation(
        {"ae_est_delivery": "2026-07-02", "af_plan_delivery": "2026-06-25"}) == 1
    assert plan_month_deviation(
        {"ae_est_delivery": "2026-06-28", "af_plan_delivery": "2026-06-02"}) == 0
    assert plan_month_deviation(
        {"ae_est_delivery": "2026-02-01", "af_plan_delivery": "2025-12-01"}) == 2
    assert plan_month_deviation(
        {"ae_est_delivery": "", "af_plan_delivery": "2026-06-01"}) is None
