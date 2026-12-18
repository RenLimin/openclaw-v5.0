"""逐履约项×周期状态快照仓储：批次登记、幂等写入、流转/停留分析。

DESIGN §3.1/§3.2、§13.1（Kimball 周期快照 + Design Tip #145 窗口法）。
幂等键：(batch_id, bi_pob_id, cutoff_date)，同截止日重导走 upsert（AC4）。
"""
from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Optional

from bdms.core.db import get_connection
from bdms.modules.cockpit.schema import COCKPIT_SCHEMA
from bdms.modules.cockpit.state_engine import classify


def ensure_schema(conn) -> None:
    conn.executescript(COCKPIT_SCHEMA)


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def create_batch(conn, *, source_kind: str, cutoff_date: str,
                 source_file: str = "", file_sha256: str = "",
                 period_label: str = "", imported_by: str = "manual",
                 row_count: int = 0, status: str = "success",
                 check_note: str = "") -> int:
    """登记导入批次并返回 id。"""
    cur = conn.execute(
        """INSERT INTO cockpit_import_batch
           (source_kind, source_file, file_sha256, period_label, cutoff_date,
            imported_by, row_count, status, check_note)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (source_kind, source_file, file_sha256, period_label, cutoff_date,
         imported_by, row_count, status, check_note),
    )
    return int(cur.lastrowid)


# 快照行字段（源行 → 列）。行内允许带这些原始列。
_PASSTHROUGH = (
    "bi_pob_id", "pob_title", "project_id", "project_status", "dept",
    "owner", "customer_name", "end_user_name", "lifecycle_ab",
    "exception_ac",
)


def write_snapshot(conn, *, batch_id: int, cutoff: date,
                   rows: Iterable[dict[str, Any]],
                   is_key_account: bool = False) -> int:
    """对源行逐行判定并幂等写入快照。返回写入/更新行数。"""
    cutoff_s = cutoff.isoformat()
    payload = []
    for r in rows:
        c = classify(r, cutoff)
        bi = (r.get("bi_pob_id") or "").strip()
        payload.append((
            batch_id, cutoff_s, bi, r.get("pob_title", ""), r.get("project_id", ""),
            r.get("project_status", ""), r.get("dept", ""), r.get("owner", ""),
            r.get("customer_name", ""), r.get("end_user_name", ""),
            1 if is_key_account else int(bool(r.get("is_key_account"))),
            r.get("lifecycle_ab", ""), r.get("exception_ac", ""),
            _date_str(r.get("plan_delivery")), _date_str(r.get("plan_accept")),
            _date_str(r.get("baseline_close")),
            c.state_code, c.state_name, c.risk_level,
            json.dumps(c.evidence, ensure_ascii=False),
        ))
    conn.executemany(
        """INSERT INTO cockpit_pob_state_snapshot
           (batch_id,cutoff_date,bi_pob_id,pob_title,project_id,project_status,
            dept,owner,customer_name,end_user_name,is_key_account,lifecycle_ab,
            exception_ac,plan_delivery_af,plan_accept_ak,baseline_close_k,
            state_code,state_name,risk_level,evidence_json)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(batch_id,bi_pob_id,cutoff_date) DO UPDATE SET
             state_code=excluded.state_code, state_name=excluded.state_name,
             risk_level=excluded.risk_level, evidence_json=excluded.evidence_json,
             lifecycle_ab=excluded.lifecycle_ab, exception_ac=excluded.exception_ac,
             plan_delivery_af=excluded.plan_delivery_af,
             plan_accept_ak=excluded.plan_accept_ak,
             baseline_close_k=excluded.baseline_close_k,
             project_status=excluded.project_status,
             is_key_account=excluded.is_key_account""",
        payload,
    )
    return len(payload)


def _date_str(v: Any) -> str:
    from bdms.modules.cockpit.state_engine import to_date
    d = to_date(v)
    return d.isoformat() if d else ""


def state_distribution(conn, cutoff_date: str) -> dict[int, int]:
    rows = conn.execute(
        "SELECT state_code, COUNT(*) n FROM cockpit_pob_state_snapshot "
        "WHERE cutoff_date=? GROUP BY state_code", (cutoff_date,)).fetchall()
    return {int(r["state_code"]): int(r["n"]) for r in rows}


def transitions(conn, bi_pob_id: str) -> list[dict]:
    """单履约项跨 cutoff 的状态流转时间线（窗口比较）。"""
    rows = conn.execute(
        """SELECT cutoff_date, state_code, state_name, risk_level
           FROM cockpit_pob_state_snapshot
           WHERE bi_pob_id=? ORDER BY cutoff_date""", (bi_pob_id,)).fetchall()
    out, prev = [], None
    for r in rows:
        code = int(r["state_code"])
        out.append({
            "cutoff_date": r["cutoff_date"], "state_code": code,
            "state_name": r["state_name"], "risk_level": r["risk_level"],
            "changed": None if prev is None else code != prev,
            "direction": _direction(prev, code) if prev is not None else None,
        })
        prev = code
    return out


_RISK_CODES = frozenset({2, 3, 5, 6, 8})


def _direction(prev: Optional[int], cur: int) -> str:
    if prev == cur:
        return "stable"
    cur_risk = cur in _RISK_CODES
    prev_risk = prev in _RISK_CODES
    if cur_risk and not prev_risk:
        return "worsen"
    if prev_risk and not cur_risk:
        return "recover"
    return "shift"


def risk_dwell(conn, cutoff_date: Optional[str] = None) -> list[dict]:
    """当前仍卡在风险态的履约项及其连续停留的 cutoff 区间数。

    用窗口思路：取每履约项按 cutoff 排序的状态序列，自末尾回溯连续相同风险码长度。
    cutoff_date 给定时只统计该日处于风险态者。
    """
    sql = """SELECT bi_pob_id, cutoff_date, state_code, state_name,
                    LAG(state_code) OVER (PARTITION BY bi_pob_id ORDER BY cutoff_date) prev_code
             FROM cockpit_pob_state_snapshot {where}""".format(
                 where="WHERE cutoff_date <= ?" if cutoff_date else "")
    rows = conn.execute(sql, (cutoff_date,) if cutoff_date else ()).fetchall()
    # 按 pob 聚合
    series: dict[str, list] = {}
    for r in rows:
        series.setdefault(r["bi_pob_id"], []).append(r)
    result = []
    for bi, seq in series.items():
        seq.sort(key=lambda x: x["cutoff_date"])
        last = seq[-1]
        code = int(last["state_code"])
        if code not in _RISK_CODES:
            continue
        dwell = 1
        for r in reversed(seq[:-1]):
            if int(r["state_code"]) == code:
                dwell += 1
            else:
                break
        result.append({
            "bi_pob_id": bi, "state_code": code,
            "state_name": last["state_name"],
            "first_seen_cutoff": seq[-dwell]["cutoff_date"],
            "latest_cutoff": last["cutoff_date"], "dwell_periods": dwell,
        })
    result.sort(key=lambda x: (-x["dwell_periods"], x["bi_pob_id"] or ""))
    return result


def init_on(db_path=None) -> None:
    """在指定库上幂等建表（供接线/测试）。"""
    conn = get_connection(db_path)
    try:
        ensure_schema(conn)
        conn.commit()
    finally:
        conn.close()


# ── POB 九级态按新 cutoff 重算（D6：驾驶舱实时判定传当天）──────────────
# 背景：POB 明细（AB/AC/AF/AK/K）只随「签约项目统计周报」CSV 更新；同一份明细
# 在不同截止日下的逾期态是纯函数 classify(row, cutoff)。当新周报未到、但日期已
# 推进时，用最新明细分区以「今天」重算，得到当前真实九级分布，而不是冻在导入日。
# 该操作只新增一个 cutoff 分区，不新增/篡改任何履约明细，可追溯、可重跑（幂等）。
RECUT_KIND = "ones_weekly_recut"


def recompute_pob_snapshot(conn, *, target_cutoff: Optional[str] = None,
                           source_cutoff: Optional[str] = None,
                           imported_by: str = "cockpit-recut") -> dict:
    """用最新 POB 明细分区，以 target_cutoff（默认今天）重算九级态并写新分区。

    - source_cutoff 缺省取 MAX(cutoff_date)（最近一次周报明细）。
    - 同一 target_cutoff 重跑复用既有 recut 批次，走 upsert（幂等）。
    - 拒绝把 cutoff 往回算（target 不得早于 source）。
    """
    target = target_cutoff or date.today().isoformat()
    tgt = date.fromisoformat(target)

    src = source_cutoff
    if not src:
        row = conn.execute(
            "SELECT MAX(cutoff_date) FROM cockpit_pob_state_snapshot").fetchone()
        src = row[0] if row else None
    if not src:
        raise ValueError("尚无 POB 快照可重算（cockpit_pob_state_snapshot 为空）")
    src_d = date.fromisoformat(src)
    if tgt < src_d:
        raise ValueError(f"target cutoff {target} 早于源分区 {src}，拒绝回退重算")

    rows = conn.execute(
        """SELECT bi_pob_id, pob_title, project_id, project_status, dept, owner,
                  customer_name, end_user_name, is_key_account, lifecycle_ab,
                  exception_ac, plan_delivery_af, plan_accept_ak, baseline_close_k
           FROM cockpit_pob_state_snapshot WHERE cutoff_date=?""", (src,)).fetchall()
    if not rows:
        raise ValueError(f"源分区 {src} 无明细行")

    existing = conn.execute(
        "SELECT id FROM cockpit_import_batch WHERE source_kind=? AND cutoff_date=?",
        (RECUT_KIND, target)).fetchone()
    if existing:
        batch_id = int(existing[0])
        batch_created = False
    else:
        meta = conn.execute(
            """SELECT source_file, file_sha256, period_label FROM cockpit_import_batch
               WHERE cutoff_date=? AND source_kind='ones_weekly'
               ORDER BY id LIMIT 1""", (src,)).fetchone()
        source_file = meta[0] if meta else ""
        file_sha = meta[1] if meta else ""
        period_label = meta[2] if meta else ""
        batch_id = create_batch(
            conn, source_kind=RECUT_KIND, cutoff_date=target,
            source_file=source_file, file_sha256=file_sha,
            period_label=period_label, imported_by=imported_by,
            row_count=len(rows),
            check_note=(f"POB 九级态按当天 cutoff 重算（源明细分区 {src}；"
                        f"D6 驾驶舱实时口径，仅重判逾期态，不新增/篡改明细）"))
        batch_created = True

    # 快照列名 → classify/write_snapshot 期望的源行字段名（write_snapshot 内部会
    # 重新跑 classify(row, target) 并做日期归一，因此这里只做字段映射）。
    norm = [{
        "bi_pob_id": r["bi_pob_id"], "pob_title": r["pob_title"],
        "project_id": r["project_id"], "project_status": r["project_status"],
        "dept": r["dept"], "owner": r["owner"],
        "customer_name": r["customer_name"], "end_user_name": r["end_user_name"],
        "is_key_account": r["is_key_account"], "lifecycle_ab": r["lifecycle_ab"],
        "exception_ac": r["exception_ac"],
        "plan_delivery": r["plan_delivery_af"],
        "plan_accept": r["plan_accept_ak"],
        "baseline_close": r["baseline_close_k"],
    } for r in rows]

    n = write_snapshot(conn, batch_id=batch_id, cutoff=tgt, rows=norm)
    conn.commit()
    dist = state_distribution(conn, target)
    return {
        "ok": True, "source_cutoff": src, "cutoff": target,
        "batch_id": batch_id, "batch_created": batch_created, "rows": n,
        "distribution": {str(k): dist.get(k, 0) for k in sorted(dist)},
    }
