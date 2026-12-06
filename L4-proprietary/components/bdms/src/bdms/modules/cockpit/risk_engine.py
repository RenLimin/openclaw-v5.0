"""自动风险引擎（DESIGN §6 + PROCESS-RISK-MAPPING v1.0）。

一期自动风险仅来自九级状态码（B 类 SLA/POC/提前实施规则数据缺位，只登记不产出）：
  2 应交未交 → 中    3 交付异常 → 高
  5 应验未验 → 中    6 验收异常 → 高
  8 应结未结 → 中
重点客户命中任一风险自动升级一级（中→高），置 auto_escalated（§2.3）。

risk_key 幂等 = cutoff|bi_pob_id|rule_code；重复命中 hit_count++ 且刷新
last_recalc_at，仅更新不抹历史（§3.5）。状态转安全码(1/4/7/9) → closed。
suppress_until 未到期前复算不重新打扰（D9）。
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Optional

# 状态码 → (rule_code, 基础级别, 标题)
STATE_RISK_RULES: dict[int, tuple[str, str, str]] = {
    2: ("R_DELIVERY_OVERDUE", "中", "应交未交：预算交付日已过仍未交付"),
    3: ("R_DELIVERY_EXCEPTION", "高", "交付异常：履约项交付异常/变更"),
    5: ("R_ACCEPT_OVERDUE", "中", "应验未验：预算验收日已过仍未验收"),
    6: ("R_ACCEPT_EXCEPTION", "高", "验收异常：履约项验收异常/变更"),
    8: ("R_CLOSE_OVERDUE", "中", "应结未结：基线结项日已过未归档"),
}
RISK_STATE_CODES = set(STATE_RISK_RULES.keys())
SAFE_STATE_CODES = {1, 4, 7, 9}


@dataclass
class RiskRecord:
    risk_key: str
    bi_pob_id: str
    pob_title: str
    state_code: int
    rule_code: str
    level: str                 # 升级后的最终级别
    base_level: str
    title: str
    dept: str
    owner: str
    customer_name: str
    end_user_name: str
    evidence: str              # json 串
    is_key_account: bool
    auto_escalated: bool


def risk_key(cutoff: str, bi: str, rule_code: str) -> str:
    return f"{cutoff}|{bi}|{rule_code}"


def evaluate_snapshot(row: dict, key_accounts: set[str], cutoff: str) -> Optional[RiskRecord]:
    """对一条快照行评估是否构成风险。row 至少含 state_code/bi_pob_id 等。"""
    code = row.get("state_code")
    try:
        code = int(code)
    except (TypeError, ValueError):
        return None
    rule = STATE_RISK_RULES.get(code)
    if rule is None:
        return None
    rule_code, base_level, title = rule
    bi = row.get("bi_pob_id") or ""
    end_user = row.get("end_user_name") or ""
    is_ka = end_user in key_accounts if end_user else False
    level, escalated = base_level, False
    if is_ka and base_level == "中":
        level, escalated = "高", True       # 重点客户中→高；高维持高（一期不另设战略级存储）
    import json
    evidence = json.dumps({
        "state_code": code,
        "plan_delivery_af": row.get("plan_delivery_af"),
        "plan_accept_ak": row.get("plan_accept_ak"),
        "baseline_close_k": row.get("baseline_close_k"),
        "exception_ac": row.get("exception_ac"),
        "cutoff": cutoff,
    }, ensure_ascii=False)
    return RiskRecord(
        risk_key=risk_key(cutoff, bi, rule_code), bi_pob_id=bi,
        pob_title=row.get("pob_title") or "", state_code=code,
        rule_code=rule_code, level=level, base_level=base_level, title=title,
        dept=row.get("dept") or "", owner=row.get("owner") or "",
        customer_name=row.get("customer_name") or "", end_user_name=end_user,
        evidence=evidence, is_key_account=is_ka, auto_escalated=escalated)


def _active_key_accounts(conn: sqlite3.Connection, year: str) -> set[str]:
    rows = conn.execute(
        """SELECT end_user_name FROM cockpit_key_account
           WHERE effective_year=? AND status='active'
             AND (auto_rule_hit=1 OR manual_designated=1)""", (year,)).fetchall()
    return {r[0] for r in rows}


def regenerate_for_cutoff(conn: sqlite3.Connection, cutoff: str, year: str = "2026") -> dict:
    """按某 cutoff 快照全量重算风险（幂等）。

    risk_key 含 cutoff（§3.5）；抑制/复发按稳定身份 (bi_pob_id,rule_code)
    从上一 cutoff 结转（D9）：上期 suppressed 且 suppress_until≥本 cutoff →
    本期继续抑制；否则作为新开放风险。
    返回 {new,suppressed_kept,recurring,closed,open_total}。
    """
    key_accounts = _active_key_accounts(conn, year)
    snap_rows = [dict(r) for r in conn.execute(
        "SELECT * FROM cockpit_pob_state_snapshot WHERE cutoff_date=?", (cutoff,)).fetchall()]

    new_keys: set[str] = set()
    opened = carried_suppressed = recurring = 0
    for row in snap_rows:
        rec = evaluate_snapshot(row, key_accounts, cutoff)
        if rec is None:
            continue
        new_keys.add(rec.risk_key)
        exact = conn.execute(
            "SELECT hit_count,current_status,suppressed_until FROM cockpit_risk_item WHERE risk_key=?",
            (rec.risk_key,)).fetchone()

        if exact is not None:
            # 同 cutoff 重算：幂等命中累加，尊重在抑制窗内
            prev_status = exact["current_status"]
            if prev_status == "suppressed" and exact["suppressed_until"] \
                    and exact["suppressed_until"] >= cutoff:
                carried_suppressed += 1
                target_status = "suppressed"
            elif prev_status == "closed":
                target_status = "open"
            else:
                target_status = prev_status
            conn.execute(
                """UPDATE cockpit_risk_item SET
                     level=?, title=?, evidence_json=?, is_key_account=?, auto_escalated=?,
                     hit_count=hit_count+1, last_recalc_at=datetime('now','localtime'),
                     current_status=?, state_code=?
                   WHERE risk_key=?""",
                (rec.level, rec.title, rec.evidence, int(rec.is_key_account),
                 int(rec.auto_escalated), target_status, rec.state_code, rec.risk_key))
            recurring += 1
            continue

        # 跨期：查同 (bi,rule) 最近一期记录，结转抑制状态
        prior = conn.execute(
            """SELECT current_status,suppressed_until FROM cockpit_risk_item
               WHERE bi_pob_id=? AND rule_code=? AND cutoff_date<?
               ORDER BY cutoff_date DESC LIMIT 1""",
            (rec.bi_pob_id, rec.rule_code, cutoff)).fetchone()
        inherit_status = "open"
        inherit_until = None
        if prior is not None and prior["current_status"] == "suppressed" \
                and prior["suppressed_until"] and prior["suppressed_until"] >= cutoff:
            inherit_status = "suppressed"
            inherit_until = prior["suppressed_until"]
            carried_suppressed += 1
        else:
            opened += 1
        conn.execute(
            """INSERT INTO cockpit_risk_item
               (cutoff_date,risk_key,bi_pob_id,pob_title,state_code,rule_code,level,
                title,dept,owner,customer_name,end_user_name,evidence_json,
                is_key_account,auto_escalated,current_status,hit_count,
                last_recalc_at,first_seen_cutoff,suppressed_until)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'1',datetime('now','localtime'),?,?)""",
            (cutoff, rec.risk_key, rec.bi_pob_id, rec.pob_title, rec.state_code,
             rec.rule_code, rec.level, rec.title, rec.dept, rec.owner,
             rec.customer_name, rec.end_user_name, rec.evidence,
             int(rec.is_key_account), int(rec.auto_escalated), inherit_status,
             cutoff, inherit_until))

    closed = _close_resolved(conn, cutoff, snap_rows, new_keys)
    conn.commit()
    return {"new": opened, "suppressed_kept": carried_suppressed, "recurring": recurring,
            "closed": closed, "open_total": _count_open(conn, cutoff)}


def _close_resolved(conn, cutoff, snap_rows, hit_keys) -> int:
    """该 bi 在本 cutoff 已转安全码（1/4/7/9），关闭其在该 cutoff 的开放风险。"""
    safe_bi = {r.get("bi_pob_id") for r in snap_rows
               if _as_int(r.get("state_code")) in SAFE_STATE_CODES}
    n = 0
    rows = conn.execute(
        """SELECT risk_key,bi_pob_id FROM cockpit_risk_item
           WHERE cutoff_date=? AND current_status IN ('open','ack','escalated','suppressed')""",
        (cutoff,)).fetchall()
    for r in rows:
        if r["risk_key"] in hit_keys:
            continue                                # 本期仍命中，不关闭
        if r["bi_pob_id"] in safe_bi:
            conn.execute(
                """UPDATE cockpit_risk_item SET current_status='closed',
                       closed_at=datetime('now','localtime'),
                       last_recalc_at=datetime('now','localtime')
                   WHERE risk_key=?""", (r["risk_key"],))
            n += 1
    return n


def _as_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _count_open(conn, cutoff) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM cockpit_risk_item WHERE cutoff_date=? AND current_status!='closed'",
        (cutoff,)).fetchone()[0]


# ───────────────────────── 人工处置（D8/D9）─────────────────────────
import hashlib

VALID_ACTIONS = {"ack", "escalate", "suppress"}
ACTION_STATUS = {"ack": "ack", "escalate": "escalated", "suppress": "suppressed"}


def take_action(conn: sqlite3.Connection, risk_key: str, action: str,
                operator: str, reason: str = "", suppress_until: Optional[str] = None) -> dict:
    """三动作留痕。suppress 必填 suppress_until（=下一周期截止日），不提供永久删除。"""
    if action not in VALID_ACTIONS:
        raise ValueError(f"非法动作: {action}")
    if not operator:
        raise ValueError("operator 必填（留痕）")
    row = conn.execute(
        "SELECT current_status FROM cockpit_risk_item WHERE risk_key=?", (risk_key,)).fetchone()
    if row is None:
        raise KeyError(f"风险不存在: {risk_key}")
    if action == "suppress":
        if not suppress_until:
            raise ValueError("suppress 必须提供 suppress_until（下一周期截止日）；不支持永久忽略")

    payload = f"{risk_key}|{action}|{operator}|{reason}|{suppress_until or ''}"
    audit_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
    conn.execute(
        """INSERT INTO cockpit_risk_action
           (risk_key,action,operator,reason,suppress_until,audit_hash)
           VALUES (?,?,?,?,?,?)""",
        (risk_key, action, operator, reason, suppress_until, audit_hash))
    conn.execute(
        """UPDATE cockpit_risk_item SET current_status=?,
               suppressed_until=CASE WHEN ?='suppressed' THEN ? ELSE suppressed_until END,
               last_recalc_at=datetime('now','localtime')
           WHERE risk_key=?""",
        (ACTION_STATUS[action], ACTION_STATUS[action], suppress_until, risk_key))
    conn.commit()
    return {"risk_key": risk_key, "action": action, "status": ACTION_STATUS[action],
            "audit_hash": audit_hash}


# ───────────────────────── 重点客户（D10/D17）─────────────────────────
KEY_ACCOUNT_THRESHOLD = 500_000.0     # 含税年额 ≥ 50 万（D17）


def upsert_key_account(conn: sqlite3.Connection, *, end_user_name: str,
                       customer_name: str = "", annual_amount: float = 0.0,
                       effective_year: str = "2026",
                       manual_designated: bool = False,
                       designated_by: Optional[str] = None,
                       note: str = "") -> dict:
    """按 (customer,end_user,year) 幂等登记重点客户；auto_rule_hit 由含税年额阈值算。"""
    auto_hit = annual_amount >= KEY_ACCOUNT_THRESHOLD
    conn.execute(
        """INSERT INTO cockpit_key_account
           (customer_name,end_user_name,annual_amount,effective_year,auto_rule_hit,
            manual_designated,designated_by,designated_at,status,note)
           VALUES (?,?,?,?,?,?,?,datetime('now','localtime'),'active',?)
           ON CONFLICT(customer_name,end_user_name,effective_year) DO UPDATE SET
             annual_amount=excluded.annual_amount,
             auto_rule_hit=excluded.auto_rule_hit,
             manual_designated=CASE WHEN excluded.manual_designated=1
                                    THEN 1 ELSE cockpit_key_account.manual_designated END,
             designated_by=COALESCE(excluded.designated_by,cockpit_key_account.designated_by),
             status='active', note=excluded.note""",
        (customer_name, end_user_name, annual_amount, effective_year,
         int(auto_hit), int(manual_designated), designated_by, note))
    conn.commit()
    return {"end_user_name": end_user_name, "auto_rule_hit": auto_hit,
            "effective": bool(auto_hit or manual_designated)}


def merge_key_account_amounts(contracts: list[dict], year: str = "2026") -> list[dict]:
    """D17：同一**最终用户**名下多份合同含税金额合并计 50 万。

    contracts: [{customer_name,end_user_name,amount(含税)}]
    返回年额≥阈值的最终用户聚合列表（客户名取该组出现最多者，便于展示）。
    """
    from collections import defaultdict
    agg: dict[str, dict] = defaultdict(
        lambda: {"end_user_name": "", "customer_names": {},
                 "annual_amount": 0.0, "contract_count": 0})
    for ctr in contracts:
        eu = (ctr.get("end_user_name") or "").strip()
        if not eu:
            continue
        a = agg[eu]
        a["end_user_name"] = eu
        try:
            a["annual_amount"] += float(ctr.get("amount") or 0.0)
        except (TypeError, ValueError):
            pass
        a["contract_count"] += 1
        cn = (ctr.get("customer_name") or "").strip()
        if cn:
            a["customer_names"][cn] = a["customer_names"].get(cn, 0) + 1
    out = []
    for eu, a in agg.items():
        if a["annual_amount"] >= KEY_ACCOUNT_THRESHOLD:
            cust = max(a["customer_names"], key=a["customer_names"].get) if a["customer_names"] else ""
            out.append({"customer_name": cust, "end_user_name": eu,
                        "annual_amount": round(a["annual_amount"], 2),
                        "contract_count": a["contract_count"],
                        "effective_year": year, "auto_rule_hit": True})
    out.sort(key=lambda x: -x["annual_amount"])
    return out


# ─────────────────── 重点客户：财报合同级聚合（D17）───────────────────
def build_key_accounts_from_finance_rows(rows, year: str = "2026") -> list[dict]:
    """从财报「预算执行表」投影行（已投影为规范字母）算重点客户。

    关键去重：BM=**合同签约总额（含税）**，在同一合同的每个履约义务行重复出现，
    必须先按合同号 B 去重取一次，再按**最终用户**合并其名下多份合同，
    否则合同额会被履约义务行数成倍放大（实测 21.5 万合同 ×N 行被重复累加）。

    rows 字段（投影后）：
      B 合同号、customer 客户名(202606扩展键)、end_user 最终用户(扩展键)、
      BM 含税签约金额、D 合同归档月份(规范)。
    year：仅统计归档年份==year 的合同（"年度合同金额"口径）；传 None 则不按年过滤。
    """
    def _s(v):
        return "" if v is None else str(v).strip()

    def _num(v):
        try:
            return float(v) if v not in (None, "") else 0.0
        except (TypeError, ValueError):
            return 0.0

    # 合同级去重：b → {end_user,customer,amount,arch_year}
    contracts: dict[str, dict] = {}
    for d in rows:
        b = _s(d.get("B"))
        if not b:
            continue
        eu = _s(d.get("end_user"))
        cust = _s(d.get("customer"))
        amt = _num(d.get("BM"))
        arch = _s(d.get("D"))[:4]        # 规范 D=合同归档月份(YYYYMM…)
        prev = contracts.get(b)
        if prev is None:
            contracts[b] = {"end_user_name": eu, "customer_name": cust,
                            "amount": amt, "arch_year": arch}
        else:
            # 同合同多行：金额取最大非零（合同额各行应一致），补齐空客户字段
            prev["amount"] = max(prev["amount"], amt)
            prev["end_user_name"] = prev["end_user_name"] or eu
            prev["customer_name"] = prev["customer_name"] or cust
            prev["arch_year"] = prev["arch_year"] or arch

    pool = [c for c in contracts.values()
            if c["end_user_name"] and (year is None or c["arch_year"] == year)]
    return merge_key_account_amounts(pool, year=year or "")
