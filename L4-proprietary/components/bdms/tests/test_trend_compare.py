"""对比分析：环比（MoM）/同比（YoY）纯计算测试。

契约：trend_compare.compare(month, *, summary_fn) 
  summary_fn(m) → SummaryEngine.compute_summary(m) 结果
  输出 {period, mom: {...}, yoy: {...}}：
    mom: {递延/新签/合计: {plan_delta, actual_delta, plan_pct, actual_pct}}（本期 vs 上期）
    yoy: 同上（本期 vs 去年同期）
"""
import pytest

from bdms.modules.revenue.trend_compare import compare


def _fake_summary(rows):
    return {"months": [r["period"] for r in rows], "rows": rows,
            "subtotals": {"h1": {}, "full": {}}}


@pytest.fixture
def rows_202611():
    """构造 202611 与 202610/202511 两组 fake summary。"""
    def mk(period, deferred_plan, deferred_actual, new_plan, new_actual):
        return {"period": period, "new_sign_amount": new_actual,
                "categories": {
                    "递延": {"plan": deferred_plan, "actual": deferred_actual, "rate": 1.0},
                    "新签": {"plan": new_plan, "actual": new_actual, "rate": 1.0},
                    "合计": {"plan": deferred_plan + new_plan,
                            "actual": deferred_actual + new_actual, "rate": 1.0}}}

    cur = mk("202611", 100.0, 90.0, 50.0, 60.0)
    prev = mk("202610", 80.0, 70.0, 40.0, 45.0)     # 环比基准
    yoy = mk("202511", 120.0, 100.0, 30.0, 35.0)     # 同比基准
    return _fake_summary([cur]), _fake_summary([prev]), _fake_summary([yoy])


def test_mom_delta_and_pct(rows_202611):
    cur, prev, _ = rows_202611
    out = compare("202611", summary_fn=lambda m: cur if m == "202611" else prev)
    mom = out["mom"]
    # 递延：plan 100 vs 80 → +20（+25%）；actual 90 vs 70 → +20（+28.57%）
    d = mom["递延"]
    assert d["plan_delta"] == pytest.approx(20.0)
    assert d["actual_delta"] == pytest.approx(20.0)
    assert d["plan_pct"] == pytest.approx(0.25)
    assert d["actual_pct"] == pytest.approx(20 / 70, rel=1e-6)
    # 新签：plan 50 vs 40 → +10（+25%）
    n = mom["新签"]
    assert n["plan_delta"] == pytest.approx(10.0)
    assert n["plan_pct"] == pytest.approx(0.25)


def test_yoy_uses_prev_year(rows_202611):
    cur, _, yoy = rows_202611
    out = compare("202611", summary_fn=lambda m: cur if m == "202611" else yoy)
    y = out["yoy"]
    # 递延：plan 100 vs 120 → -20（-16.67%）；actual 90 vs 100 → -10（-10%）
    d = y["递延"]
    assert d["plan_delta"] == pytest.approx(-20.0)
    assert d["plan_pct"] == pytest.approx(-20 / 120, rel=1e-6)
    assert d["actual_delta"] == pytest.approx(-10.0)
    assert d["actual_pct"] == pytest.approx(-0.10)


def test_period_detection(rows_202611):
    """202611 的环比基准 = 202610，同比基准 = 202511。"""
    cur, prev, yoy = rows_202611
    seen = []
    def fn(m):
        seen.append(m)
        return {"rows": [{"period": m, "categories": {
            "递延": {"plan": 1, "actual": 1, "rate": 1},
            "新签": {"plan": 1, "actual": 1, "rate": 1},
            "合计": {"plan": 2, "actual": 2, "rate": 1}}}], "months": [m],
            "subtotals": {}}
    compare("202611", summary_fn=fn)
    assert seen == ["202611", "202610", "202511"], f"应依次请求本期/上期/去年同期: {seen}"
