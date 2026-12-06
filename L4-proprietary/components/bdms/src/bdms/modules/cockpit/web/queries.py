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
    cutoff = cutoff or latest_cutoff(conn)
    sql = """SELECT r.kpi_code, r.kpi_name, r.weight, r.target, r.target_op,
                    r.tolerance, r.owner_dept, r.kpi_type, r.data_class,
                    r.algorithm_ref, r.unit, r.enabled,
                    v.value, v.numerator, v.denominator, v.status,
                    v.data_status, v.period_grain
             FROM cockpit_kpi_registry r
             LEFT JOIN cockpit_kpi_value v
               ON v.kpi_code=r.kpi_code AND v.cutoff_date=?
             {batch}
             ORDER BY r.kpi_code"""
    params: list = [cutoff]
    if batch_id is not None:
        sql = sql.format(batch="AND v.batch_id=?")
        params.append(batch_id)
    else:
        sql = sql.format(batch="")
    out = []
    for r in conn.execute(sql, params).fetchall():
        d = dict(r)
        out.append(d)
    return out


def risk_list(conn: sqlite3.Connection, cutoff: Optional[str] = None,
              level: Optional[str] = None, status_filter: Optional[str] = None,
              rule_code: Optional[str] = None, key_only: bool = False,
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
