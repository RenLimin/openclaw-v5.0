"""recognition_rule — 履约义务确收公式落盘（DESIGN-FORECAST-...-v1.0 §2）。

把从财报反推、并用财报逐月计划列实证（§2.3.1，正常行 99%+ 符合）的两条确收规则，
逐合同/履约义务派生为可审计的公式实例：

  时点法 point：里程碑（验收/交付）达成当月全额确认 R；
  时段法 over_time_straight：服务期直线分摊，月额 = R/N，首月按开通日折算。

数据来源（只读引用，不复制原始财报）：
  - 金额/方法：rr_sheet_row.sheet='预算执行表'（I 义务额 / J 上年已确 / AD YTD /
    H 方法 / P..AA=202601..12 计划月列）；
  - 服务起止：优先 ONES obligations JSON（实际服务/授权开始/结束日期），用于精确 N 与首月。

对账：calc_expected（公式派生本年截至账期应确认）与 calc_actual=AD 逐行比，
variance 超阈值（默认 ±1% 且 ±5 万元）逐行列示，供人工复核。
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, List, Optional

from openpyxl.utils import get_column_letter

from .summary_expect import (
    GROUPS, SHEET_DETAIL, COL_OBLIGATION, COL_PRIOR_RECOG, COL_YTD_RECOG,
    _as_dict, _detail_rows, _to_float,
)

# 2026 计划月列 P..AA（=202601..202612，caliber_builder 锁定 15+month）
PLAN_COLS = [get_column_letter(15 + m) for m in range(1, 13)]
VAR_REL = 0.01      # 差异相对阈值 1%
VAR_ABS = 50000.0   # 差异绝对阈值 5 万元


def _method_kind(h: str) -> str:
    h = h or ""
    if "时点" in h:
        return "point"
    if "时段" in h:
        return "over_time_straight"
    return "unknown"


def _plan_months(d: dict) -> List[int]:
    """该义务 2026 计划列中非零填列的月份（1..12）。"""
    out = []
    for m in range(1, 13):
        if _to_float(d.get(PLAN_COLS[m - 1])):
            out.append(m)
    return out


def build_rule_row(d: dict, period: str,
                   svc_dates: Optional[Dict[str, tuple]] = None) -> Optional[dict]:
    """从一条预算执行表明细行派生确收公式实例。非 新签/递延 或无义务额返回 None。"""
    cat = d.get("A")
    if cat not in GROUPS:
        return None
    R = _to_float(d.get(COL_OBLIGATION))
    if not R:
        return None
    P = _to_float(d.get(COL_PRIOR_RECOG))
    AD = _to_float(d.get(COL_YTD_RECOG))
    kind = _method_kind(d.get("H"))
    cur_m = int(period[4:6])
    perf = d.get("G") or d.get("E") or ""
    months = _plan_months(d)

    s_start = s_end = None
    svc_months: Optional[int] = None
    if svc_dates and perf in svc_dates:
        s_start, s_end = svc_dates[perf]

    monthly = 0.0
    formula_expr = ""
    calc_expected = 0.0

    if kind == "point":
        # 里程碑当月全额：计划在 ≤账期月 的月份达成 → 应确认 R（扣上年已确 P）
        hit = [m for m in months if m <= cur_m]
        formula_expr = "时点法：r(m)=R·1[验收/交付时点=m]；本年应确认=Σ达成月 R−P"
        if hit:
            calc_expected = max(0.0, R - P)
    elif kind == "over_time_straight":
        # N：优先 ONES 服务起止月数；否则用计划列跨度（财报自身直线填列的月数）
        if s_start and s_end:
            try:
                y1, mm1 = int(str(s_start)[:4]), int(str(s_start)[4:6])
                y2, mm2 = int(str(s_end)[:4]), int(str(s_end)[4:6])
                svc_months = max(1, (y2 - y1) * 12 + (mm2 - mm1) + 1)
            except (TypeError, ValueError):
                svc_months = None
        if not svc_months and months:
            svc_months = max(1, months[-1] - months[0] + 1)
        n = svc_months or 1
        monthly = R / n
        served = len([m for m in months if m <= cur_m])
        # 无 ONES 起止时用计划月跨度估算已服务月；有起止则按 [S,E]∩[1,cur_m]
        if s_start and s_end:
            served = max(0, min(cur_m, _month_of(s_end)) - max(1, _month_of(s_start)) + 1)
        formula_expr = (f"时段法直线：月额=R/N={R:.2f}/{n}；"
                        f"本年应确认=月额×已服务月数({served})，剩余封顶 R−P−AD")
        raw_exp = monthly * served
        remaining = max(0.0, R - P - AD)
        # 公式额封顶到剩余未确认（与②剩余义务法一致）
        calc_expected = min(raw_exp, max(0.0, R - P)) if raw_exp else 0.0
        _ = remaining
    else:
        return None

    variance = AD - calc_expected
    rel = abs(variance) / R if R else 0.0
    over = abs(variance) > VAR_ABS and rel > VAR_REL
    note = ""
    if over:
        if AD > calc_expected + 1e-6:
            note = "实际确收高于公式（里程碑提前/红冲/归集口径差异），待人工复核"
        else:
            note = "实际确收低于公式（延迟验收/消失冲减/服务期未启），待人工复核"

    return {
        "period": period,
        "contract_no": d.get("B") or "",
        "perf_id": perf,
        "category_group": cat,
        "method": d.get("H") or "",
        "formula_type": kind,
        "amount_contract": R,
        "prior_recognized": P,
        "ytd_recognized": AD,
        "service_start": s_start or "",
        "service_end": s_end or "",
        "service_months": svc_months,
        "monthly_amount": monthly,
        "formula_expr": formula_expr,
        "calc_expected": round(calc_expected, 2),
        "calc_actual": AD,
        "variance": round(variance, 2),
        "variance_flag": 1 if over else 0,
        "variance_note": note,
    }


def _month_of(yyyymm: str) -> int:
    try:
        return (int(str(yyyymm)[:4]) - 2026) * 12 + int(str(yyyymm)[4:6])
    except (TypeError, ValueError):
        return 0


def build_rules(conn: sqlite3.Connection, period: str,
                svc_dates: Optional[Dict[str, tuple]] = None) -> List[dict]:
    """全量派生该账期确收公式实例。"""
    out: List[dict] = []
    for raw in _detail_rows(conn, period):
        d = _as_dict(raw)
        row = build_rule_row(d, period, svc_dates)
        if row:
            out.append(row)
    return out


def load_ones_service_dates(obligations_json: str) -> Dict[str, tuple]:
    """从 ONES obligations JSON 读 {perf_id: (起, 止)}（YYYYMM 或原文，尽力解析）。"""
    try:
        data = json.loads(open(obligations_json, encoding="utf-8").read())
    except Exception:
        return {}
    out: Dict[str, tuple] = {}

    def norm(v: Any) -> str:
        s = str(v or "").strip().replace("-", "").replace("/", "")
        return s[:6] if s.isdigit() and len(s) >= 6 else ""

    for o in data:
        pid = str(o.get("BI-履约ID") or o.get("ID") or "").strip()
        if not pid:
            continue
        s = norm(o.get("实际服务/授权开始日期") or o.get("交付服务开始日期"))
        e = norm(o.get("实际服务/授权结束日期") or o.get("交付服务结束日期"))
        if s or e:
            out[pid] = (s, e)
    return out
