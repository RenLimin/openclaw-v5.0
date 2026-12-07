"""B 类 KPI 纯函数（K6 实施部署及时率 / K7 工单解决及时率 / K15 工单时长下降）。

DESIGN-BCLASS-ONES-SLA-v1.0.md（owner 2026-12-06 审核通过）。
口径锚点：
- K6：实施任务实际完成日期 ≤ 计划结束日期（提前/按时=及时），3 月滚动；缺日期留空不进分母。
- K7：已解决工单耗时（完成-开始，小时）≤ 优先级对应「对外客户承诺」SLA；3 月滚动；
      较低(同迭代周期)不纳入；未知优先级记 unknown 不归并。
- K15：成熟产品·售后工单解决时长中位数，2026 vs 2025 年度同比，目标 -5%；
      成熟产品清单未核定 → 不算率，返回 live-partial。

纯函数、无 IO（配置由调用方传入 dict）、比率 round(...,6)，UI/API/采集复算共用唯一实现。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, date
from typing import Any, Optional

RATE_NDIGITS = 6
SECONDS_PER_HOUR = 3600.0
LOW_PRIORITY = "较低"


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _to_dt(ts: Any) -> Optional[datetime]:
    """ONES 秒级 epoch（planStart/自定义日期）→ naive datetime；None/空→None。"""
    if ts is None or ts == "":
        return None
    try:
        return datetime.fromtimestamp(int(ts))
    except (TypeError, ValueError, OSError):
        return None


def shift_months(d: date, months: int) -> date:
    """按月平移（用于 3 月滚动窗口），处理月末。months 可为负。"""
    total = d.year * 12 + (d.month - 1) + months
    y, m = divmod(total, 12)
    m += 1
    # 目标月天数兜底
    import calendar
    last = calendar.monthrange(y, m)[1]
    return date(y, m, min(d.day, last))


def median(values: list[float]) -> Optional[float]:
    if not values:
        return None
    s = sorted(values)
    n = len(s)
    mid = n // 2
    if n % 2:
        return float(s[mid])
    return (s[mid - 1] + s[mid]) / 2.0


def _date_of(ts: Any) -> Optional[date]:
    dt = _to_dt(ts)
    return dt.date() if dt else None


# ---------------------------------------------------------------------------
# K6 实施部署及时率
# ---------------------------------------------------------------------------
@dataclass
class RateResult:
    rate: Optional[float] = None
    total: int = 0          # 窗口内全集
    eligible: int = 0       # 可判定（进分母）
    timely: int = 0
    unknown: int = 0        # 缺计划/实际日期，不进分母
    coverage: Optional[float] = None
    data_status: str = "placeholder"
    detail: dict = field(default_factory=dict)


def implementation_rate(records: list[dict], *, as_of: date,
                        window_months: int = 3,
                        min_sample: int = 30, min_coverage: float = 0.20) -> RateResult:
    """K6。records 字段：plan_end(秒)、actual_finish(秒)、status_category。

    窗口按 actual_finish 落窗；可判定=plan_end 与 actual_finish 均非空；
    及时=actual_finish 的日期 <= plan_end 日期（按日历日，提前/按时）。
    """
    win_start = shift_months(as_of, -window_months)
    total = eligible = timely = unknown = 0
    for r in records:
        af = _date_of(r.get("actual_finish"))
        if af is None or not (win_start <= af <= as_of):
            continue
        total += 1
        pe = _date_of(r.get("plan_end"))
        if pe is None:
            unknown += 1
            continue
        eligible += 1
        if af <= pe:
            timely += 1
    return _build_rate(total, eligible, timely, unknown, min_sample, min_coverage)


# ---------------------------------------------------------------------------
# K7 工单解决及时率（对外客户承诺 SLA）
# ---------------------------------------------------------------------------
def ticket_rate(records: list[dict], sla_hours_by_priority: dict, *, as_of: date,
                window_months: int = 3,
                min_sample: int = 30, min_coverage: float = 0.20,
                unknown_policy: str = "unknown") -> RateResult:
    """K7。records 字段：start、finish(秒)、priority、status_category。

    已解决（finish 落窗）工单：耗时=(finish-start)/3600；阈值按优先级查 SLA 表。
    阈值为 None（较低=同迭代周期）→ excluded，不进分母。
    未知优先级 → 按 unknown_policy：'unknown' 记 unknown 不进分母（不静默归并）。
    """
    win_start = shift_months(as_of, -window_months)
    total = eligible = timely = unknown = 0
    excluded_low = 0
    open_overdue = 0
    by_priority: dict[str, dict] = {}

    def _bucket(pri: str) -> dict:
        return by_priority.setdefault(
            pri, {"eligible": 0, "timely": 0, "overdue": 0,
                  "median_hours": None, "_hours": []})

    for r in records:
        ff = _date_of(r.get("finish"))
        st = _to_dt(r.get("start"))
        fin = _to_dt(r.get("finish"))
        pri = (r.get("priority") or "").strip()

        # 在途超 SLA 预警（不进及时率分母）
        if ff is None and st is not None:
            thr = sla_hours_by_priority.get(pri, "__unknown__")
            if isinstance(thr, (int, float)):
                elapsed_h = (datetime.combine(as_of, datetime.min.time()) - st).total_seconds() / SECONDS_PER_HOUR
                if elapsed_h > thr:
                    open_overdue += 1
            continue

        if ff is None or not (win_start <= ff <= as_of) or st is None or fin is None:
            continue
        total += 1
        if pri not in sla_hours_by_priority:
            unknown += 1
            _bucket("未知")
            continue
        thr = sla_hours_by_priority[pri]
        if thr is None:  # 较低 / 同迭代周期
            excluded_low += 1
            continue
        hours = (fin - st).total_seconds() / SECONDS_PER_HOUR
        if hours < 0:
            unknown += 1
            continue
        eligible += 1
        b = _bucket(pri)
        b["eligible"] += 1
        b["_hours"].append(hours)
        if hours <= thr:
            timely += 1
            b["timely"] += 1
        else:
            b["overdue"] += 1

    for pri, b in by_priority.items():
        h = b.pop("_hours")
        b["median_hours"] = round(median(h), 2) if h else None

    res = _build_rate(total, eligible, timely, unknown, min_sample, min_coverage)
    res.detail.update({"excluded_low": excluded_low, "open_overdue": open_overdue,
                       "by_priority": by_priority})
    return res


def _build_rate(total: int, eligible: int, timely: int, unknown: int,
                min_sample: int, min_coverage: float) -> RateResult:
    res = RateResult(total=total, eligible=eligible, timely=timely, unknown=unknown)
    if total:
        res.coverage = round(eligible / total, RATE_NDIGITS)
    if eligible == 0:
        res.rate = None
        res.data_status = "placeholder" if total == 0 else "live-partial"
        return res
    res.rate = round(timely / eligible, RATE_NDIGITS)
    if eligible < min_sample or (res.coverage or 0) < min_coverage:
        res.data_status = "live-partial"
    else:
        res.data_status = "live"
    return res


# ---------------------------------------------------------------------------
# K15 成熟产品售后工单时长下降（年度同比，中位数）
# ---------------------------------------------------------------------------
@dataclass
class DurationChangeResult:
    change: Optional[float] = None
    median_current: Optional[float] = None
    median_baseline: Optional[float] = None
    n_current: int = 0
    n_baseline: int = 0
    mature_designated: bool = False
    data_status: str = "placeholder"
    detail: dict = field(default_factory=dict)


def _is_mature(product: Optional[str], products: list[str], how: str,
                 name: Optional[str] = None) -> bool:
    """成熟产品匹配。ONES 实测：工单「所属产品」字段是分类枚举（其他/产品质量/…），
    真实产品标记在名称前缀（【威胁感知】/【黑盒6.0】…）→ 优先用 name 匹配，
    product 字段兜底（分类值通常不命中，但保留口径）。
    双向包含：清单词出现在名称中（威胁感知 ⊂ 【威胁感知】…）。"""
    if not products:
        return False
    candidates = [str(n) for n in (name, product) if n]
    if not candidates:
        return False
    if how == "exact":
        return any(c in products for c in candidates)
    return any(p in c or c in p for c in candidates for p in products)


def ticket_durations(records: list[dict], year: int,
                     mature_products: list[str], match: str) -> list[float]:
    out = []
    for r in records:
        if not _is_mature(r.get("product"), mature_products, match,
                          name=r.get("name")):
            continue
        st, fin = _to_dt(r.get("start")), _to_dt(r.get("finish"))
        if st is None or fin is None:
            continue
        if fin.year != year:
            continue
        h = (fin - st).total_seconds() / SECONDS_PER_HOUR
        if h >= 0:
            out.append(h)
    return out


def ticket_duration_change(current_records: list[dict], baseline_records: list[dict], *,
                           mature_products: list[str], match: str = "contains",
                           baseline_year: int = 2025, current_year: int = 2026,
                           min_sample: int = 30) -> DurationChangeResult:
    """K15。成熟产品清单为空（未核定）→ 不算率，live-partial，禁止用全量冒充。"""
    res = DurationChangeResult()
    if not mature_products:
        res.mature_designated = False
        res.data_status = "live-partial"
        res.detail = {"reason": "mature_products_not_designated"}
        return res
    res.mature_designated = True
    cur = ticket_durations(current_records, current_year, mature_products, match)
    base = ticket_durations(baseline_records, baseline_year, mature_products, match)
    mc, mb = median(cur), median(base)
    res.median_current, res.median_baseline = (round(mc, 2) if mc is not None else None,
                                               round(mb, 2) if mb is not None else None)
    res.n_current, res.n_baseline = len(cur), len(base)
    if mc is None or mb is None or mb == 0:
        res.change = None
        res.data_status = "live-partial" if (cur or base) else "placeholder"
        return res
    res.change = round((mc - mb) / mb, RATE_NDIGITS)
    res.data_status = "live" if len(cur) >= min_sample and len(base) >= min_sample else "live-partial"
    return res
