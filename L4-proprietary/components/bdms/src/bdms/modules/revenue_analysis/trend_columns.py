"""trend_columns — 预算执行表趋势计算列派生（AT/AU/AV/AW/AX）。

背景（DESIGN-DETAIL-REVENUE-FORECAST-v1.0 §11.3/§11.4，Rex 2026-11-09 规则）：
  202609 及以后的源表只有 45 原始列（A–AS），不含 202606 的
  AV/AW/BQ/BU/BV 五列。预算趋势分析（R18 共计 2463 等）依赖
  AU=统计位、AV=预算填报、AX=趋势类别，故必须由系统派生，不能依赖
  源表人工填列，也不能依赖一次性预处理件（tmp/*.xlsx 未入库，曾致
  test_trend_rows_19 长期红）。

派生规则（202609 实测逐桶复现 §11.4）：
  ① AV 预算填报：按「履约ID」匹配**上一账期**的 BQ 带入；未匹配且
     M（计划开始）或 O（计划完成）任一 == 本年度 → 本年度正常可确收；
     其余留空待人工（不推断、不伪造）。
  ② AW 预算趋势：按「履约ID」匹配上一账期 BU；未匹配且 O == 本年度 →
     本年度正常可确收；O 晚于本年度 → 未来可确收；其余留空。
  ③ AX 趋势类别：AW → 类别，经 TREND_CATEGORY_MAP 单一映射（§15.6）。
  ④ AT 合同数量统计唯一值：B（合同编号） & "-" & AV。
  ⑤ AU 统计位：按 AT 去重，首现行标「统计」，其余留空（对齐 COUNTIF 语义）。

匹配键：上一账期 G（履约ID） ↔ 本期 E（履约ID，剥离末尾 "YS"）。
  202609 实测匹配 8855 / 10472（84.6%），与 §11.4 一致。

纯函数，无 I/O、无副作用。🔒 NO_TOKEN。
"""

from __future__ import annotations

import datetime
import re
from typing import Any, Optional

from .config import TREND_CATEGORY_MAP

# 本期列位（202609+ 布局，A–AS 原始 + AT–AX 计算）
COL_CATEGORY = "A"       # 分类（递延/新签）
COL_CONTRACT = "B"       # 合同编号
COL_PERF_BUDGET = "E"    # 履约ID（预算，带 YS 后缀）→ 匹配键（剥 YS）
COL_PLAN_START = "M"     # 计划开始时间
COL_PLAN_DONE = "O"      # 计划完成时间（202609 替代「预估交付完成日期（周报）」）

COL_STAT_UNIQUE = "AT"   # 合同数量统计唯一值
COL_STAT_FLAG = "AU"     # 统计位
COL_FILL = "AV"          # 预算填报
COL_TREND = "AW"         # 预算趋势
COL_TREND_CAT = "AX"     # 预算趋势类别

# 上一账期列位（202606 布局：G=履约ID、BQ=预算填报、BU=预算趋势）
PREV_PERF_ID = "G"
PREV_FILL = "BQ"
PREV_TREND = "BU"

NORMAL_FILL = "本年度正常可确收"
FUTURE_FILL = "未来可确收"

_YS_SUFFIX = "YS"
_YYYYMM = re.compile(r"^(\d{4})\d{2}$")
_YYYY = re.compile(r"^(\d{4})")


def _year(v: Any) -> Optional[int]:
    """从 datetime / 'YYYYMM' / 'YYYY-MM-DD' / 'YYYY' 提取年份；不可解析 → None。"""
    if isinstance(v, datetime.datetime):
        return v.year
    if isinstance(v, datetime.date):
        return v.year
    s = str(v or "").strip()
    if not s:
        return None
    m = _YYYYMM.match(s) or _YYYY.match(s)
    return int(m.group(1)) if m else None


def match_key(r: dict) -> str:
    """本期行的匹配键：E 列剥离末尾 YS。"""
    e = str(r.get(COL_PERF_BUDGET) or "").strip()
    return e[:-2] if e.endswith(_YS_SUFFIX) else e


def derive_fill(r: dict, year: int, prev_fill: Optional[str]) -> str:
    """AV 预算填报：① 上账期 BQ ② M/O 任一==本年度 → 正常 ③ 留空。"""
    if prev_fill:
        return prev_fill
    if _year(r.get(COL_PLAN_START)) == year or _year(r.get(COL_PLAN_DONE)) == year:
        return NORMAL_FILL
    return ""


def derive_trend(r: dict, year: int, prev_trend: Optional[str]) -> str:
    """AW 预算趋势：① 上账期 BU ② O==本年度 → 正常；O>本年度 → 未来 ③ 留空。"""
    if prev_trend:
        return prev_trend
    o = _year(r.get(COL_PLAN_DONE))
    if o is None:
        return ""
    if o == year:
        return NORMAL_FILL
    if o > year:
        return FUTURE_FILL
    return ""


def extract_prev_mapping(
    prev_rows: list[dict],
) -> dict[str, tuple[Optional[str], Optional[str]]]:
    """从上一账期宽表行提取 履约ID(G) → (BQ, BU)。每 ID 取首个非空值。"""
    out: dict[str, tuple[Optional[str], Optional[str]]] = {}
    for r in prev_rows:
        pid = str(r.get(PREV_PERF_ID) or "").strip()
        if not pid:
            continue
        fill = str(r.get(PREV_FILL) or "").strip() or None
        trend = str(r.get(PREV_TREND) or "").strip() or None
        if pid not in out:
            out[pid] = (fill, trend)
        else:
            f0, t0 = out[pid]
            out[pid] = (f0 or fill, t0 or trend)
    return out


def build_rows(
    rows: list[dict],
    prev_mapping: dict[str, tuple[Optional[str], Optional[str]]],
    year: int,
) -> list[dict]:
    """为宽表行派生 AT/AU/AV/AW/AX（原地写回 dict，返回同列表）。"""
    seen: set[str] = set()
    for r in rows:
        key = match_key(r)
        pf, pt = prev_mapping.get(key, (None, None)) if key else (None, None)
        av = derive_fill(r, year, pf)
        aw = derive_trend(r, year, pt)
        at = f"{r.get(COL_CONTRACT)}-{av}"
        r[COL_FILL] = av or None
        r[COL_TREND] = aw or None
        r[COL_TREND_CAT] = TREND_CATEGORY_MAP.get(aw) if aw else None
        r[COL_STAT_UNIQUE] = at
        r[COL_STAT_FLAG] = "统计" if at not in seen else None
        seen.add(at)
    return rows
