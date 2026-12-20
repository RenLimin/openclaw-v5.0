"""trend_compare — 对比分析：财报数据环比（MoM）/同比（YoY）纯计算。

输入：summary_fn(m) → SummaryEngine.compute_summary(m) 结果（28 期落盘财报）。
输出：{period, mom: {...}, yoy: {...}}，每类（递延/新签/合计）：
  plan_delta / actual_delta：本期 − 基准期
  plan_pct  / actual_pct  ：(本期 − 基准) / 基准（基准=0 时 None）

环比基准 = 上期（202611 → 202610，跨年 202601 → 202512）
同比基准 = 去年同期（202611 → 202511）
纯函数：不读文件/DB；同输入连跑结果相等。
"""

from __future__ import annotations

from typing import Callable, Optional

CATEGORIES = ("递延", "新签", "合计")


def _prev_month(month: str) -> str:
    y, m = int(month[:4]), int(month[4:])
    if m == 1:
        return f"{y-1}12"
    return f"{y}{m-1:02d}"


def _yoy_month(month: str) -> str:
    y = int(month[:4])
    return f"{y-1}{month[4:]}"


def _lookup(rows, period: str) -> Optional[dict]:
    for r in rows:
        if r.get("period") == period:
            return r
    return None


def _pct(cur: float, base: float) -> Optional[float]:
    if base == 0:
        return None
    return (cur - base) / base


def _trend(cur_row, base_row) -> dict:
    out = {}
    for cat in CATEGORIES:
        c = (cur_row or {}).get("categories", {}).get(cat) or {}
        b = (base_row or {}).get("categories", {}).get(cat) or {}
        cp, ca = c.get("plan", 0.0), c.get("actual", 0.0)
        bp, ba = b.get("plan", 0.0), b.get("actual", 0.0)
        out[cat] = {
            "plan_delta": cp - bp,
            "actual_delta": ca - ba,
            "plan_pct": _pct(cp, bp),
            "actual_pct": _pct(ca, ba),
        }
    return out


def compare(month: str, *, summary_fn: Callable[[str], dict]) -> dict:
    cur = summary_fn(month)
    prev = summary_fn(_prev_month(month))
    yoy = summary_fn(_yoy_month(month))

    cur_row = _lookup(cur.get("rows", []), month)
    prev_row = _lookup(prev.get("rows", []), _prev_month(month))
    yoy_row = _lookup(yoy.get("rows", []), _yoy_month(month))

    return {
        "period": month,
        "mom": _trend(cur_row, prev_row),
        "yoy": _trend(cur_row, yoy_row),
        "prev_period": _prev_month(month),
        "yoy_period": _yoy_month(month),
    }
