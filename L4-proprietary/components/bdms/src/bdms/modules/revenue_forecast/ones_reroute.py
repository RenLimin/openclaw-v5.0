"""ones_reroute — 用 ONES 实时日期重分类 forecast_line 动态口径。

背景（DESIGN-DETAIL-ACCEPTANCE-ROUND3 v1.0 §2.3）：
  ONES 不提供确收金额（Rex 2026-12-14 裁决，金额权威=财报 col42）；
  ONES「签约项目统计」提供合同级预估验收/交付/实际结项日期。
  本模块用 ONES 日期**替代底稿 col2 日期**重新判定 dyn_category/dyn_month，
  金额不变。优先级：
    1 实际结项日期（已结项 → 实际完成月，DUE_2026 内）
    2 预估验收完成日期（2026 → DUE_2026 该月；>=2027 → IN_PIPELINE）
    3 预估交付完成日期（同上兜底）
    4 无日期 → IN_PIPELINE（保守）
纯函数：不读文件/DB。
"""

from __future__ import annotations

import datetime
from typing import Optional

from .classifier import DUE_2026, IN_PIPELINE

FORECAST_YEAR = 2026


def _parse_ymd(s: str) -> Optional[datetime.date]:
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d"):
        try:
            return datetime.datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    # 兜底：YYYY-MM 仅取年
    try:
        y, m = s.split("-")[:2]
        return datetime.date(int(y), int(m), 1)
    except Exception:
        return None


def reroute_dyn_category(
    est_accept_date: str,
    est_deliver_date: str,
    actual_close_date: str,
    *,
    forecast_year: int = FORECAST_YEAR,
) -> tuple[str, Optional[int]]:
    """返回 (dyn_category, dyn_month)。月份 1..12 或 None（pipeline）。"""
    # 1 实际结项（已发生）
    closed = _parse_ymd(actual_close_date)
    if closed:
        if closed.year == forecast_year:
            return DUE_2026, closed.month
        if closed.year > forecast_year:
            return IN_PIPELINE, None
        # 早于 forecast_year 的结项：已确收完成，归 pipeline 之外？保守归 DUE 当年？无——
        # 财报口径里已结项且跨期通常已入账，这里按 DUE 当年月份处理会失真；归 pipeline 保守。
        return IN_PIPELINE, None

    # 2 预估验收
    acc = _parse_ymd(est_accept_date)
    if acc:
        if acc.year == forecast_year:
            return DUE_2026, acc.month
        if acc.year > forecast_year:
            return IN_PIPELINE, None
        return IN_PIPELINE, None  # 已过但未结项：异常保守归 pipeline

    # 3 预估交付
    deli = _parse_ymd(est_deliver_date)
    if deli:
        if deli.year == forecast_year:
            return DUE_2026, deli.month
        if deli.year > forecast_year:
            return IN_PIPELINE, None
        return IN_PIPELINE, None

    # 4 无日期 → 保守 pipeline
    return IN_PIPELINE, None
