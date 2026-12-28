"""确收公式落盘（§2）：时点法 / 时段法直线派生 + repository 落盘/对账。"""
import json
import sqlite3

from bdms.modules.revenue_forecast import recognition_rule as rr
from bdms.modules.revenue_forecast.repository import ForecastRepository


def _row(**kw):
    base = {"A": "新签", "B": "C1", "G": "P1", "H": "时点法",
            "I": 1200.0, "J": 0.0, "AD": 0.0}
    base.update(kw)
    return base


def test_point_recognized_in_milestone_month():
    # 计划在 11 月（账期月）一次性填 1200 → 已达成，应确认 R−P=1200
    d = _row(**{"W": 1200.0})  # W = 第8月? 用正确月列：11月=列(15+11)=Z? 直接用 PLAN_COLS
    col11 = rr.PLAN_COLS[10]
    d = _row(**{col11: 1200.0, "AD": 1200.0})
    row = rr.build_rule_row(d, "202611")
    assert row["formula_type"] == "point"
    assert row["calc_expected"] == 1200.0
    assert row["variance"] == 0.0 and row["variance_flag"] == 0


def test_point_future_milestone_not_recognized():
    # 计划在 12 月（账期月之后）→ 本期未达成，应确认 0
    d = _row(**{rr.PLAN_COLS[11]: 1200.0, "AD": 0.0})
    row = rr.build_rule_row(d, "202611")
    assert row["calc_expected"] == 0.0


def test_over_time_straight_monthly_and_served():
    # 时段法 R=1200，全年 12 月每月 100 → 计划跨度 N=12，已服务 11 月 → 1100
    d = _row(H="时段法", I=1200.0, J=0.0, AD=1100.0,
             **{rr.PLAN_COLS[m - 1]: 100.0 for m in range(1, 13)})
    row = rr.build_rule_row(d, "202611")
    assert row["formula_type"] == "over_time_straight"
    assert row["service_months"] == 12
    assert abs(row["monthly_amount"] - 100.0) < 1e-6
    assert abs(row["calc_expected"] - 1100.0) < 1e-6
    assert row["variance_flag"] == 0


def test_over_time_service_dates_override_span():
    d = _row(H="时段法", I=1200.0, J=0.0, AD=600.0,
             **{rr.PLAN_COLS[m - 1]: 100.0 for m in range(1, 13)})
    # ONES 服务起止 202601..202606 → N=6, 月额200, 已服务6月=1200 封顶 R−P
    row = rr.build_rule_row(d, "202611", {"P1": ("202601", "202606")})
    assert row["service_months"] == 6
    assert abs(row["monthly_amount"] - 200.0) < 1e-6


def test_non_group_and_zero_amount_skipped():
    assert rr.build_rule_row(_row(A="合计"), "202611") is None
    assert rr.build_rule_row(_row(I=0), "202611") is None
    assert rr.build_rule_row(_row(H=""), "202611") is None


def _mem_db():
    conn = sqlite3.connect(":memory:"); conn.row_factory = sqlite3.Row
    repo = ForecastRepository(conn); repo.ensure_schema()
    return conn, repo


def test_repository_save_and_reconcile_idempotent():
    conn, repo = _mem_db()
    rows = [rr.build_rule_row(
        _row(**{rr.PLAN_COLS[10]: 1200.0}, AD=1200.0), "202611")]
    with conn:
        st = repo.save_recognition_rules("202611", rows)
    assert st["inserted"] == 1
    rec = repo.recognition_rule_reconcile("202611")
    assert rec["row_count"] == 1 and rec["n_point"] == 1
    assert abs(rec["sum_calc_expected"] - 1200.0) < 1e-6
    # 幂等重建
    with conn:
        st2 = repo.save_recognition_rules("202611", rows)
    assert st2["deleted"] == 1 and st2["inserted"] == 1
    assert repo.recognition_rule_reconcile("202611")["row_count"] == 1
    conn.close()


def test_query_only_flagged():
    conn, repo = _mem_db()
    good = rr.build_rule_row(_row(**{rr.PLAN_COLS[10]: 100.0}, AD=100.0), "202611")
    # 制造超大差异：R=1,000,000 计划当月，但 AD=0 → flag
    bad = rr.build_rule_row(
        _row(G="P2", **{rr.PLAN_COLS[10]: 1_000_000.0}, I=1_000_000.0, AD=0.0),
        "202611")
    with conn:
        repo.save_recognition_rules("202611", [good, bad])
    allq = repo.query_recognition_rules("202611")
    flq = repo.query_recognition_rules("202611", only_flagged=True)
    assert allq["total"] == 2 and flq["total"] == 1
    conn.close()
