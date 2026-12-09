"""驾驶舱只读查询服务层（M4）。所有方法只 SELECT，不写库。

数字挂 cutoff_date；缺值不显示假红假绿（status=None 透传给前端）。
"""
from __future__ import annotations

import json
import sqlite3
from typing import Optional

from bdms.core.paths import DB_PATH

STATE_NAMES = {
    1: "正常交付", 2: "应交未交", 3: "交付异常", 4: "正常验收",
    5: "应验未验", 6: "验收异常", 7: "正常服务", 8: "应结未结", 9: "已结项",
}
RISK_CODES = (2, 3, 5, 6, 8)


def _connect(db_path: Optional[str] = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path or DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def latest_cutoff(conn: sqlite3.Connection) -> Optional[str]:
    r = conn.execute(
        "SELECT MAX(cutoff_date) m FROM cockpit_pob_state_snapshot").fetchone()
    return r["m"] if r and r["m"] else None


def overview(conn: sqlite3.Connection, cutoff: Optional[str] = None) -> dict:
    cutoff = cutoff or latest_cutoff(conn)
    if not cutoff:
        return {"cutoff": None, "empty": True}

    dist_rows = conn.execute(
        "SELECT state_code, COUNT(*) n FROM cockpit_pob_state_snapshot "
        "WHERE cutoff_date=? GROUP BY state_code", (cutoff,)).fetchall()
    dist = {int(r["state_code"]): int(r["n"]) for r in dist_rows}
    total = sum(dist.values())
    risk_total = sum(dist.get(c, 0) for c in RISK_CODES)

    risk_level = {r["level"]: int(r["n"]) for r in conn.execute(
        "SELECT level, COUNT(*) n FROM cockpit_risk_item "
        "WHERE cutoff_date=? AND current_status!='closed' GROUP BY level",
        (cutoff,)).fetchall()}
    risk_rule = [dict(rule_code=r["rule_code"], level=r["level"], n=int(r["n"]))
                 for r in conn.execute(
        "SELECT rule_code,level,COUNT(*) n FROM cockpit_risk_item "
        "WHERE cutoff_date=? AND current_status!='closed' "
        "GROUP BY rule_code,level ORDER BY n DESC", (cutoff,)).fetchall()]
    risk_status = {r["current_status"]: int(r["n"]) for r in conn.execute(
        "SELECT current_status, COUNT(*) n FROM cockpit_risk_item "
        "WHERE cutoff_date=? GROUP BY current_status", (cutoff,)).fetchall()}

    return {
        "cutoff": cutoff, "empty": False, "total_obligations": total,
        "risk_total": risk_total,
        "risk_ratio": round(risk_total / total, 6) if total else None,
        "distribution": [
            {"state_code": c, "state_name": STATE_NAMES.get(c, str(c)),
             "count": dist.get(c, 0),
             "is_risk": c in RISK_CODES}
            for c in range(1, 10)],
        "risk_by_level": {"高": risk_level.get("高", 0),
                          "中": risk_level.get("中", 0)},
        "risk_by_rule": risk_rule,
        "risk_by_status": risk_status,
    }


def kpi_board(conn: sqlite3.Connection, cutoff: Optional[str] = None,
              batch_id: Optional[int] = None) -> list[dict]:
    """注册表 LEFT JOIN 最近一期 KPI 值。占位/缺值 status=None、data_status 透传。"""
    # B 类（ONES 直采）与 A 类（pob 快照）cutoff 可能不同：按指标各自取最新期值。
    if batch_id is not None:
        sql = """SELECT r.kpi_code, r.kpi_name, r.weight, r.target, r.target_op,
                        r.tolerance, r.owner_dept, r.kpi_type, r.data_class,
                        r.algorithm_ref, r.unit, r.enabled,
                        v.value, v.numerator, v.denominator, v.status,
                        v.data_status, v.period_grain, v.cutoff_date AS value_cutoff
                 FROM cockpit_kpi_registry r
                 LEFT JOIN cockpit_kpi_value v
                   ON v.kpi_code=r.kpi_code AND v.batch_id=?
                 ORDER BY r.kpi_code"""
        params: list = [batch_id]
    else:
        sql = """SELECT r.kpi_code, r.kpi_name, r.weight, r.target, r.target_op,
                        r.tolerance, r.owner_dept, r.kpi_type, r.data_class,
                        r.algorithm_ref, r.unit, r.enabled,
                        v.value, v.numerator, v.denominator, v.status,
                        v.data_status, v.period_grain, v.cutoff_date AS value_cutoff
                 FROM cockpit_kpi_registry r
                 LEFT JOIN cockpit_kpi_value v
                   ON v.id = (SELECT id FROM cockpit_kpi_value
                              WHERE kpi_code=r.kpi_code
                              ORDER BY cutoff_date DESC, id DESC LIMIT 1)
                 ORDER BY r.kpi_code"""
        params = []
    out = []
    for r in conn.execute(sql, params).fetchall():
        d = dict(r)
        out.append(d)
    return out


def risk_list(conn: sqlite3.Connection, cutoff: Optional[str] = None,
              level: Optional[str] = None, status_filter: Optional[str] = None,
              rule_code: Optional[str] = None, key_only: bool = False,
              end_user: Optional[str] = None,
              state_code: Optional[int] = None,
              limit: int = 100, offset: int = 0) -> dict:
    cutoff = cutoff or latest_cutoff(conn)
    where = ["cutoff_date=?"]
    params: list = [cutoff]
    if level:
        where.append("level=?"); params.append(level)
    if status_filter:
        where.append("current_status=?"); params.append(status_filter)
    else:
        where.append("current_status!='closed'")
    if rule_code:
        where.append("rule_code=?"); params.append(rule_code)
    if key_only:
        where.append("is_key_account=1")
    if end_user:
        where.append("end_user_name=?"); params.append(end_user)
    if state_code is not None:
        where.append("state_code=?"); params.append(state_code)
    wsql = " AND ".join(where)
    total = conn.execute(
        f"SELECT COUNT(*) n FROM cockpit_risk_item WHERE {wsql}", params).fetchone()["n"]
    rows = conn.execute(
        f"""SELECT risk_key,bi_pob_id,pob_title,state_code,rule_code,level,title,
                   dept,owner,customer_name,end_user_name,is_key_account,
                   auto_escalated,current_status,hit_count,suppressed_until
            FROM cockpit_risk_item WHERE {wsql}
            ORDER BY (level='高') DESC, hit_count DESC, rowid
            LIMIT ? OFFSET ?""", params + [limit, offset]).fetchall()
    return {"cutoff": cutoff, "total": int(total), "limit": limit,
            "offset": offset, "items": [dict(r) for r in rows]}


def _finance_rows(conn, period: str) -> list[dict]:
    import json
    # 独立 cockpit 库可能无财报摄取表：表缺失时返回空，候选即 0（不 500）
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='rr_sheet_row'").fetchone()
    if not exists:
        return []
    out = []
    for r in conn.execute(
            "SELECT data FROM rr_sheet_row WHERE period=? AND sheet='预算执行表' AND data IS NOT NULL",
            (period,)).fetchall():
        try:
            out.append(json.loads(r["data"]))
        except (ValueError, TypeError):
            continue
    return out


def key_account_candidates(conn, *, year: str = "2026",
                           cutoff: Optional[str] = None,
                           period: str = "202606",
                           include_designated: bool = False) -> dict:
    """D17 重点客户候选（只读，不落库）。

    按 build_key_accounts_from_finance_rows（合同号去重→最终用户合并）算候选，
    LEFT JOIN cockpit_key_account 标注是否已核定，并从当前风险清单预览
    open_risks / medium_risks（中风险将自动升高的数量）。
    名单默认不含已撤销/已核定项（include_designated 可展开）。
    """
    from bdms.modules.cockpit.risk_engine import build_key_accounts_from_finance_rows
    cutoff = cutoff or latest_cutoff(conn)
    rows = _finance_rows(conn, period)
    cands = build_key_accounts_from_finance_rows(rows, year=year)

    designated = {r["end_user_name"]: dict(r) for r in conn.execute(
        "SELECT * FROM cockpit_key_account WHERE effective_year=?", (year,)).fetchall()}

    # 当前风险按最终用户聚合
    risk_agg: dict[str, dict] = {"open": {}, "mid": {}}
    if cutoff:
        for r in conn.execute(
                """SELECT end_user_name, level, COUNT(*) n FROM cockpit_risk_item
                   WHERE cutoff_date=? AND current_status!='closed' AND end_user_name!=''
                   GROUP BY end_user_name, level""", (cutoff,)).fetchall():
            eu = r["end_user_name"]
            risk_agg["open"][eu] = risk_agg["open"].get(eu, 0) + int(r["n"])
            if r["level"] == "中":
                risk_agg["mid"][eu] = int(r["n"])

    items = []
    for c in cands:
        eu = c["end_user_name"]
        d = designated.get(eu)
        status = d["status"] if d else "candidate"
        if not include_designated and d is not None:
            continue
        items.append({
            "end_user_name": eu, "customer_name": c["customer_name"],
            "annual_amount": c["annual_amount"], "contract_count": c.get("contract_count", 0),
            "designation_status": status,
            "manual_designated": bool(d and d["manual_designated"]) if d else False,
            "open_risks": risk_agg["open"].get(eu, 0),
            "medium_risks_would_escalate": risk_agg["mid"].get(eu, 0),
        })
    will = sum(1 for i in items if i["medium_risks_would_escalate"] > 0 and i["designation_status"] != "active")
    return {
        "year": year, "finance_period": period, "cutoff": cutoff,
        "threshold": 500000.0, "candidate_count": len(items),
        "candidates_with_risks": sum(1 for i in items if i["open_risks"] > 0),
        "medium_risks_would_escalate_total": sum(i["medium_risks_would_escalate"] for i in items),
        "candidates_would_escalate": will,
        "items": items,
    }
