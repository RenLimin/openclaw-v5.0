"""K6/K7/K15 纯函数黄金样例：手算对拍（DESIGN-BCLASS-ONES-SLA §7 AC1）。"""
from datetime import date, datetime
from bdms.modules.cockpit import ones_sla as m

def ts(y, mo, d):
    return int(datetime(y, mo, d).timestamp())

SLA = {"最高": 8, "较高": 48, "普通": 168, "较低": None}
ASOF = date(2026, 12, 6)

# ---------------- K6 ----------------
def test_k6_timely_and_late():
    recs = [
        {"actual_finish": ts(2026, 11, 1), "plan_end": ts(2026, 11, 10)},  # 提前 timely
        {"actual_finish": ts(2026, 11, 11), "plan_end": ts(2026, 11, 10)},  # 超期
    ]
    r = m.implementation_rate(recs, as_of=ASOF, min_sample=1, min_coverage=0)
    assert r.eligible == 2 and r.timely == 1
    assert r.rate == 0.5 and r.unknown == 0

def test_k6_missing_plan_excluded_unknown():
    recs = [
        {"actual_finish": ts(2026, 11, 1), "plan_end": None},  # 缺计划→unknown 不进分母
        {"actual_finish": ts(2026, 11, 2), "plan_end": ts(2026, 12, 1)},
    ]
    r = m.implementation_rate(recs, as_of=ASOF, min_sample=1, min_coverage=0)
    assert r.total == 2 and r.eligible == 1 and r.unknown == 1 and r.rate == 1.0

def test_k6_out_of_window_ignored():
    recs = [{"actual_finish": ts(2025, 1, 1), "plan_end": ts(2025, 1, 2)}]
    r = m.implementation_rate(recs, as_of=ASOF, min_sample=1)
    assert r.total == 0 and r.rate is None and r.data_status == "placeholder"

def test_k6_low_coverage_partial():
    recs = [{"actual_finish": ts(2026, 11, 1), "plan_end": ts(2026, 11, 1)}]
    r = m.implementation_rate(recs, as_of=ASOF, min_sample=30, min_coverage=0.5)
    assert r.data_status == "live-partial"

# ---------------- K7 ----------------
def test_k7_sla_bands():
    def tk(start, finish, pri):
        return {"start": start, "finish": finish, "priority": pri}
    recs = [
        tk(ts(2026,11,1), ts(2026,11,1)+8*3600, "最高"),    # 8h 边界 timely
        tk(ts(2026,11,1), ts(2026,11,1)+9*3600, "最高"),    # 超
        tk(ts(2026,11,1), ts(2026,11,3), "较高"),           # 48h timely
        tk(ts(2026,11,1), ts(2026,11,8), "普通"),           # 7天 timely(168h边界)
    ]
    r = m.ticket_rate(recs, SLA, as_of=ASOF, min_sample=1, min_coverage=0)
    assert r.eligible == 4 and r.timely == 3 and r.rate == 0.75

def test_k7_low_priority_excluded():
    recs = [
        {"start": ts(2026,11,1), "finish": ts(2026,12,1), "priority": "较低"},
        {"start": ts(2026,11,1), "finish": ts(2026,11,1)+10*3600, "priority": "最高"},
    ]
    r = m.ticket_rate(recs, SLA, as_of=ASOF, min_sample=1, min_coverage=0)
    assert r.eligible == 1 and r.detail["excluded_low"] == 1

def test_k7_unknown_priority_not_merged():
    recs = [{"start": ts(2026,11,1), "finish": ts(2026,11,2), "priority": "紧急XXX"}]
    r = m.ticket_rate(recs, SLA, as_of=ASOF, min_sample=1, min_coverage=0)
    assert r.eligible == 0 and r.unknown == 1

def test_k7_open_overdue_counted_not_denominator():
    recs = [{"start": ts(2026,11,1), "finish": None, "priority": "最高"}]  # 已超8h在途
    r = m.ticket_rate(recs, SLA, as_of=ASOF, min_sample=1)
    assert r.eligible == 0 and r.detail["open_overdue"] == 1

# ---------------- K15 ----------------
def test_k15_no_mature_list_is_partial():
    r = m.ticket_duration_change([], [], mature_products=[], baseline_year=2025)
    assert r.change is None and r.data_status == "live-partial"

def test_k15_median_year_over_year():
    # 2025 中位 100h；2026 中位 90h → -10%
    def mk(year, hours, prod="加固平台"):
        st = ts(year, 6, 1); return {"start": st, "finish": st + hours*3600, "product": prod}
    base = [mk(2025, h) for h in (50, 100, 150)]
    cur  = [mk(2026, h) for h in (45, 90, 135)]
    r = m.ticket_duration_change(cur, base, mature_products=["加固平台"],
                                 baseline_year=2025, current_year=2026, min_sample=1)
    assert r.median_baseline == 100 and r.median_current == 90
    assert r.change == -0.1 and r.data_status == "live"

def test_k15_filters_non_mature():
    st = ts(2026,6,1)
    cur = [{"start": st, "finish": st+10*3600, "product": "其他新产品"}]
    r = m.ticket_duration_change(cur, [], mature_products=["加固平台"],
                                 baseline_year=2025, current_year=2026, min_sample=1)
    assert r.n_current == 0 and r.change is None
