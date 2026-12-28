"""summary_expect — 财报预计确收（②，净）与财报终止消失（③）明细同源聚合。

口径（owner 2026-12-24 16:40 三点拍板后定稿，v3.3）：
  全部金额以「元」为基准。财报 sheet「预算执行表」原始单位=元；「汇总」=万元（本模块不直接读，
  仅作交叉验证）。

  ② 财报预计确收 = 账期月之后到年末「未来月」的**净**预计确收（剩余义务法）：
      future_gross = Σ 未来月预算列（202611 账期 → AA=202612）
      remaining    = max(0, I单项履约义务金额 − J截止上年已确收 − AD 2026年1-账期月已确收)
      net          = min(future_gross, remaining)
    含义：未来月预算里、截至账期该义务仍未确认的部分；已提前确收（含 AE 提前完成）自然被
    remaining 封顶扣除，避免与①YTD 重复。
    202611 黄金值：毛 26,498,471.01 → 净 20,711,403.60（新签 12,192,400.62/递延 8,519,002.98）。

  ③ 已确收调整（财报侧）= 预算执行表 AR「2026消失金额」按 A 列分组，符号为负（冲减）。
      202611 黄金值：新签 −13,693.15 / 递延 −534,252.96，合计 −547,946.11 元。
    与「汇总」行18-19「终止消失」文字同源，全自动，不需 ONES 备注、不需逐条人审。

同源可查：直接从已落盘 rr_sheet_row.sheet='预算执行表' 明细聚合（确收分析模块落盘，
收入预估模块只读引用，不复制财报）。
预算执行表列：I=9(义务额) J=10(截止上年已确) P=16..AA=27(202601..12预算)
  AD=30(202601-账期月已确收) AR=44(2026消失金额)；月列字母 = get_column_letter(15+month)。
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, List, Optional

from openpyxl.utils import get_column_letter

SHEET_DETAIL = "预算执行表"
GROUPS = ("新签", "递延")

# 预算执行表列字母（1-based 列号 → openpyxl 字母，data_only 行按 0-based 取，JSON 用字母键）
COL_OBLIGATION = "I"    # 单项履约义务金额
COL_PRIOR_RECOG = "J"   # 截止上年（20251231）已确收金额
COL_YTD_RECOG = "AD"    # 2026 年 1-账期月已确收（202601-11确收）
COL_DISAPPEARED = "AR"  # 2026 消失金额（终止/取消，冲减③）


def future_month_cols(period: str) -> List[str]:
    """账期月之后到年末的未来月对应预算执行表列字母。

    period='202611' → ['AA']（仅12月）；'202609' → ['Y','Z','AA']（10/11/12月）；'202612' → []。
    """
    pm = int(period[4:6])
    return [get_column_letter(15 + m) for m in range(pm + 1, 13)]


def _to_float(v: Any) -> float:
    try:
        return float(v) if v is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


def _as_dict(r: Any) -> dict:
    return r if isinstance(r, dict) else (json.loads(r) if isinstance(r, str) else {})


def _row_net_expect(d: dict, cols: List[str]) -> Dict[str, float]:
    """单行未来月预计确收：毛额 / 剩余可确 / 净额（剩余义务法）。单位元。"""
    gross = sum(_to_float(d.get(c)) for c in cols)
    if gross <= 0:
        return {"gross": 0.0, "remaining": 0.0, "net": 0.0, "already": 0.0}
    obligation = _to_float(d.get(COL_OBLIGATION))
    prior = _to_float(d.get(COL_PRIOR_RECOG))
    ytd = _to_float(d.get(COL_YTD_RECOG))
    remaining = max(0.0, obligation - prior - ytd)
    net = min(gross, remaining)
    return {"gross": gross, "remaining": remaining, "net": net, "already": gross - net}


def extract_expect_from_detail_rows(rows: List[Any], period: str) -> dict:
    """从预算执行表明细行聚合未来月**净**预计确收（按 A 列分类，剩余义务法）。

    rows：rr_sheet_row.data（dict/JSON）列表。返回毛/净额、行数（元）。
    排除 A 列非「新签/递延」的合计/小计行；仅累计净额非零的明细行计数。
    """
    cols = future_month_cols(period)
    net = {g: 0.0 for g in GROUPS}
    gross = {g: 0.0 for g in GROUPS}
    already = {g: 0.0 for g in GROUPS}
    row_count = 0
    for r in rows:
        d = _as_dict(r)
        cat = d.get("A")
        if cat not in GROUPS:
            continue
        v = _row_net_expect(d, cols)
        if v["gross"] <= 0:
            continue
        # 毛额对所有未来月预算行累加（含已全确、净=0 的行），保证 毛−已抵扣=净 自洽
        gross[cat] += v["gross"]
        net[cat] += v["net"]
        already[cat] += v["already"]
        if v["net"]:
            row_count += 1
    return {
        "新签": net["新签"],
        "递延": net["递延"],
        "合计": net["新签"] + net["递延"],
        "gross_新签": gross["新签"],
        "gross_递延": gross["递延"],
        "gross_合计": gross["新签"] + gross["递延"],
        "already_新签": already["新签"],
        "already_递延": already["递延"],
        "already_合计": already["新签"] + already["递延"],
        "row_count": row_count,
    }


def build_expect_detail(rows: List[Any], period: str) -> List[dict]:
    """穿透明细：每个合同履约行的未来月净预计确收（净额非零），可回到财报原始明细。"""
    cols = future_month_cols(period)
    out: List[dict] = []
    for r in rows:
        d = _as_dict(r)
        cat = d.get("A")
        if cat not in GROUPS:
            continue
        v = _row_net_expect(d, cols)
        if not v["net"]:
            continue
        out.append({
            "category": cat,
            "contract_no": d.get("B"),
            "sign_entity": d.get("C"),
            "archive_month": d.get("D"),
            "perf_id_budget": d.get("E"),
            "perf_name": d.get("F"),
            "perf_id": d.get("G"),
            "method": d.get("H"),
            "obligation_amount": _to_float(d.get(COL_OBLIGATION)),
            "future_gross": v["gross"],
            "already_recognized": v["already"],
            "remaining": v["remaining"],
            "amount": v["net"],
            "net_amount": v["net"],
            "future_months": ",".join(c for c in cols if _to_float(d.get(c))),
            "source_system": "财报·预算执行表",
            "source_field": "AD(202601-账期月已确收)/I(义务额)/J(上年已确收)/未来月预算列("
                            + ",".join(cols) + ")",
            "include_rule": "剩余义务法：net = min(未来月毛额, max(0, I−J−AD))；仅 net≠0 行",
        })
    out.sort(key=lambda x: (x["category"] != "新签", -x["net_amount"]))
    return out


def aggregate_disappeared_ar(rows: List[Any]) -> dict:
    """③ 财报侧已确收调整：预算执行表 AR「2026消失金额」按 A 列分组（返回正值，聚合时取负）。

    返回 {新签,递延,合计,row_count}（元，均为正的消失金额）。
    """
    pos = {g: 0.0 for g in GROUPS}
    row_count = 0
    for r in rows:
        d = _as_dict(r)
        cat = d.get("A")
        if cat not in GROUPS:
            continue
        v = _to_float(d.get(COL_DISAPPEARED))
        if v:
            pos[cat] += v
            row_count += 1
    return {
        "新签": pos["新签"],
        "递延": pos["递延"],
        "合计": pos["新签"] + pos["递延"],
        "row_count": row_count,
    }


def aggregate_actual_ytd(rows: List[Any]) -> dict:
    """① 已确收权威分组：预算执行表 AD「202601-账期月已确收」按 A 列分组。

    财报「汇总」实际确收合同额分组与此逐格一致（owner 2026-12-28 要求 BDMS 与财报完全一致）。
    返回 {新签,递延,合计}（元）。
    """
    grp = {g: 0.0 for g in GROUPS}
    for r in rows:
        d = _as_dict(r)
        cat = d.get("A")
        if cat not in GROUPS:
            continue
        grp[cat] += _to_float(d.get(COL_YTD_RECOG))
    return {"新签": grp["新签"], "递延": grp["递延"], "合计": grp["新签"] + grp["递延"]}


# ─── 直接读库（主路径：实时同源聚合）───

def _detail_rows(conn: sqlite3.Connection, period: str) -> List[str]:
    try:
        return [r[0] for r in conn.execute(
            "SELECT data FROM rr_sheet_row WHERE period=? AND sheet=?",
            (period, SHEET_DETAIL),
        ).fetchall()]
    except sqlite3.OperationalError:
        # forecast 独立内存库可能无 rr_sheet_row 表（仅 forecast 表）→ 视为无明细
        return []


def get_summary_expect(conn: sqlite3.Connection, period: str) -> Optional[dict]:
    """主入口：从预算执行表明细实时聚合②净（同源、可查）。无明细返回 None。"""
    rows = _detail_rows(conn, period)
    if not rows:
        return None
    agg = extract_expect_from_detail_rows(rows, period)
    return {
        "period": period,
        "expect_new": agg["新签"],
        "expect_defer": agg["递延"],
        "expect_total": agg["合计"],
        "gross_total": agg["gross_合计"],
        "already_total": agg["already_合计"],
        "gross_new": agg["gross_新签"],
        "gross_defer": agg["gross_递延"],
        "already_new": agg["already_新签"],
        "already_defer": agg["already_递延"],
        "source_row_count": agg["row_count"],
        "source_sheet": SHEET_DETAIL,
        "caliber": "remaining_obligation_net",
        "_origin": "live_detail",
    }


def get_actual_groups(conn: sqlite3.Connection, period: str) -> Optional[dict]:
    """① 已确收按新签/递延的权威分组（预算执行表 AD 列实时聚合）。无明细返回 None。"""
    rows = _detail_rows(conn, period)
    if not rows:
        return None
    return aggregate_actual_ytd(rows)


def get_disappeared(conn: sqlite3.Connection, period: str) -> Optional[dict]:
    """③ 财报终止消失（AR 列）：返回 {new,defer,total(负值),row_count}（元）。"""
    rows = _detail_rows(conn, period)
    if not rows:
        return None
    agg = aggregate_disappeared_ar(rows)
    return {
        "period": period,
        "disappear_new": -agg["新签"],
        "disappear_defer": -agg["递延"],
        "disappear_total": -agg["合计"],
        "row_count": agg["row_count"],
        "source_sheet": SHEET_DETAIL,
        "source_col": COL_DISAPPEARED,
    }


def get_expect_detail(conn: sqlite3.Connection, period: str) -> List[dict]:
    """穿透：返回②的财报原始合同级明细（净口径）。"""
    return build_expect_detail(_detail_rows(conn, period), period)


# ─── 快照缓存表（可选：保存最近一次聚合，供页面展示来源/时间）───

_SCHEMA = """
CREATE TABLE IF NOT EXISTS forecast_summary_expect (
    period TEXT PRIMARY KEY,
    expect_new REAL NOT NULL DEFAULT 0,
    expect_defer REAL NOT NULL DEFAULT 0,
    expect_total REAL NOT NULL DEFAULT 0,
    gross_total REAL NOT NULL DEFAULT 0,
    already_total REAL NOT NULL DEFAULT 0,
    source_row_count INTEGER NOT NULL DEFAULT 0,
    source_sheet TEXT NOT NULL DEFAULT '预算执行表',
    created_at TEXT NOT NULL
);
"""


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA)


def refresh_summary_expect(conn: sqlite3.Connection, period: str) -> Optional[dict]:
    """从明细实时聚合并幂等落库快照。"""
    live = get_summary_expect(conn, period)
    if live is None:
        return None
    ensure_schema(conn)
    conn.execute(
        """INSERT OR REPLACE INTO forecast_summary_expect
           (period, expect_new, expect_defer, expect_total, gross_total, already_total,
            source_row_count, source_sheet, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now','localtime'))""",
        (period, live["expect_new"], live["expect_defer"], live["expect_total"],
         live["gross_total"], live["already_total"],
         live["source_row_count"], SHEET_DETAIL),
    )
    conn.commit()
    return live


def load_summary_expect(conn: sqlite3.Connection, period: str) -> Optional[dict]:
    """读②：优先实时明细聚合（同源）；明细缺失时回退快照表。"""
    live = get_summary_expect(conn, period)
    if live is not None and live["expect_total"]:
        return live
    try:
        row = conn.execute(
            "SELECT * FROM forecast_summary_expect WHERE period = ?", (period,)
        ).fetchone()
    except sqlite3.OperationalError:
        # 独立 forecast 库可能无快照表（仅 forecast_line）→ 视为无快照
        return None
    if row is None:
        return None
    out = dict(row)
    # 快照表存的是旧「毛额」口径（无 gross/already 拆分），非剩余义务法净额
    out["_origin"] = "snapshot_gross"
    return out


def build_disappeared_detail(rows: List[Any]) -> List[dict]:
    """③ 穿透明细：预算执行表 AR「2026消失金额」非零行（终止/消失，金额为正，展示用）。"""
    out: List[dict] = []
    for r in rows:
        d = _as_dict(r)
        cat = d.get("A")
        if cat not in GROUPS:
            continue
        v = _to_float(d.get(COL_DISAPPEARED))
        if not v:
            continue
        out.append({
            "category": cat,
            "contract_no": d.get("B"),
            "sign_entity": d.get("C"),
            "archive_month": d.get("D"),
            "perf_id": d.get("G"),
            "method": d.get("H"),
            "obligation_amount": _to_float(d.get(COL_OBLIGATION)),
            "amount": -v,           # 冲减符号
            "disappeared": v,
            "note": d.get("AT"),
            "source_system": "财报·预算执行表",
            "source_field": "AR(2026消失金额)",
            "include_rule": "AR≠0 的终止/取消行，按 A 分组冲减（负号）",
        })
    out.sort(key=lambda x: (x["category"] != "新签", -x["disappeared"]))
    return out


def get_disappeared_detail(conn: sqlite3.Connection, period: str) -> List[dict]:
    """③ 穿透：财报 AR 终止/消失合同级明细。"""
    return build_disappeared_detail(_detail_rows(conn, period))
