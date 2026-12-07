"""B 类（K6/K7/K15）采集落库 + 指标计算 runner。

DESIGN-BCLASS-ONES-SLA §5/§6：采集 → 原始快照 → KPI 值。
- cookie 失败 → OnesSourceError 显式抛（数据源不可用=缺陷），不静默产 placeholder。
- 幂等：按 batch 重导走 upsert；指标按 (batch,code,cutoff) upsert。
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Optional

import yaml

from bdms.modules.cockpit import ones_sla as sla
from bdms.modules.cockpit.kpi_registry import upsert_kpi_value
from bdms.modules.cockpit.snapshot import create_batch, ensure_schema
from bdms.modules.integration.adapters.ones_graphql import OnesGraphqlClient, OnesSourceError


def _load_yaml(rel: str) -> dict:
    root = Path(__file__).resolve().parents[4]  # components/bdms
    p = root / "config" / "cockpit" / rel
    if not p.exists():
        p = Path.cwd() / "config" / "cockpit" / rel
    with open(p) as f:
        return yaml.safe_load(f)


def _get_or_create_batch(conn, *, source_kind, cutoff, file_sha256,
                          imported_by, row_count, check_note):
    """幂等批次：同 (sha, cutoff) 已存在则复用（live 直采固定 sha，重采不冲突）。"""
    row = conn.execute(
        "SELECT id FROM cockpit_import_batch WHERE file_sha256=? AND cutoff_date=?",
        (file_sha256, cutoff)).fetchone()
    if row:
        bid = int(row[0])
        conn.execute(
            "UPDATE cockpit_import_batch SET row_count=?, imported_by=?, "
            "imported_at=datetime('now','localtime'), status='success', check_note=? "
            "WHERE id=?", (row_count, imported_by, check_note, bid))
        return bid
    return create_batch(conn, source_kind=source_kind, cutoff_date=cutoff,
                        file_sha256=file_sha256, imported_by=imported_by,
                        row_count=row_count, check_note=check_note)


def collect_and_store(conn: sqlite3.Connection, *, cutoff: str = "2026-12-06",
                      as_of: Optional[date] = None, limit_impl: int = 30000,
                      limit_ticket: int = 30000, imported_by: str = "bclass-runner") -> dict:
    """采集 ONES 全量 → 落原始快照 → 返回统计。"""
    ensure_schema(conn)
    cfg = _load_yaml("ones_sla.yaml")
    ones_cfg = cfg["ones"]
    client = OnesGraphqlClient()

    # 1) 实施任务
    impl = client.fetch_impl_tasks(limit=limit_impl)
    batch = _get_or_create_batch(
        conn, source_kind="ones_bclass_impl", cutoff=cutoff,
        file_sha256="bclass-impl-live", imported_by=imported_by,
        row_count=len(impl), check_note="ONES GraphQL 直采实施任务")
    for t in impl:
        conn.execute(
            """INSERT INTO ones_impl_task_snapshot
               (batch_id,task_number,task_name,status_category,status_name,
                plan_start,plan_end,actual_start,actual_finish,create_time,extra_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(batch_id,task_number) DO UPDATE SET
                 task_name=excluded.task_name,status_category=excluded.status_category,
                 status_name=excluded.status_name,plan_start=excluded.plan_start,
                 plan_end=excluded.plan_end,actual_start=excluded.actual_start,
                 actual_finish=excluded.actual_finish,create_time=excluded.create_time,
                 extra_json=excluded.extra_json""",
            (batch, t.number, t.name[:300], t.status_category, t.status_name,
             t.plan_start, t.plan_end, t.actual_start, t.actual_finish,
             t.create_time, json.dumps(t.extra, ensure_ascii=False)))
    conn.commit()

    # 2) 工单
    tk = client.fetch_ticket_tasks(limit=limit_ticket)
    batch_tk = _get_or_create_batch(
        conn, source_kind="ones_bclass_ticket", cutoff=cutoff,
        file_sha256="bclass-ticket-live", imported_by=imported_by,
        row_count=len(tk), check_note="ONES GraphQL 直采工单")
    for t in tk:
        conn.execute(
            """INSERT INTO ones_ticket_snapshot
               (batch_id,task_number,task_name,status_category,status_name,
                priority,product,actual_start,actual_finish,create_time,extra_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(batch_id,task_number) DO UPDATE SET
                 task_name=excluded.task_name,status_category=excluded.status_category,
                 status_name=excluded.status_name,priority=excluded.priority,
                 product=excluded.product,actual_start=excluded.actual_start,
                 actual_finish=excluded.actual_finish,create_time=excluded.create_time,
                 extra_json=excluded.extra_json""",
            (batch_tk, t.number, t.name[:300], t.status_category, t.status_name,
             t.priority, t.product, t.actual_start, t.actual_finish,
             t.create_time, json.dumps(t.extra, ensure_ascii=False)))
    conn.commit()
    return {"impl": len(impl), "ticket": len(tk), "batch_impl": batch, "batch_ticket": batch_tk}


def compute_kpis(conn: sqlite3.Connection, *, batch_impl: int, batch_ticket: int,
                 cutoff: str = "2026-12-06", as_of: date = None) -> dict:
    """读原始快照 → 纯函数 → KPI 值。as_of 默认 cutoff 当天。"""
    ensure_schema(conn)
    cfg = _load_yaml("ones_sla.yaml")
    ones_cfg = cfg["ones"]
    sla_cfg = cfg["sla_hours_by_priority"]
    k15_cfg = cfg["k15"]
    as_of = as_of or date.fromisoformat(cutoff)

    # K6：实施任务
    rows = conn.execute(
        """SELECT status_category, plan_start, plan_end, actual_start, actual_finish
           FROM ones_impl_task_snapshot WHERE batch_id=?""", (batch_impl,)).fetchall()
    impl_recs = [{"actual_finish": r[4], "plan_end": r[2], "status_category": r[0]}
                 for r in rows if r[4] is not None]
    k6 = sla.implementation_rate(
        impl_recs, as_of=as_of,
        window_months=ones_cfg.get("window_months", 3),
        min_sample=ones_cfg.get("min_sample", 30),
        min_coverage=ones_cfg.get("min_coverage", 0.20))

    # K7：工单（列：status_category, priority, actual_start, actual_finish, product, task_name）
    # K15 注意：ONES「所属产品」字段实测为分类枚举（其他/产品质量/…），真实产品信息在
    # 工单名称前缀标记（【威胁感知】/【黑盒6.0】…）→ K15 用 task_name 做成熟产品匹配。
    rows = conn.execute(
        """SELECT status_category, priority, actual_start, actual_finish, product, task_name
           FROM ones_ticket_snapshot WHERE batch_id=?""", (batch_ticket,)).fetchall()
    # 归一：最低 → 较低
    pri_map = {"最低": "较低"}
    tk_recs = [{"start": r[2], "finish": r[3], "priority": pri_map.get(r[1], r[1]),
                "status_category": r[0]}
               for r in rows]
    k7 = sla.ticket_rate(
        tk_recs, sla_cfg, as_of=as_of,
        window_months=ones_cfg.get("window_months", 3),
        min_sample=ones_cfg.get("min_sample", 30),
        min_coverage=ones_cfg.get("min_coverage", 0.20))

    # K15：成熟产品售后工单。清单由 Web UI 维护落库（cockpit_mature_product）。
    from bdms.modules.cockpit.mature_products import active_names
    mature_year = int(cutoff[:4])
    mp, match = active_names(conn, mature_year)
    cur_recs = [{"start": r[2], "finish": r[3], "product": r[4],
                  "name": r[5] or ""}
                 for r in rows if r[3] is not None]
    # 2025 基准 = 同表历史；用全量工单（含2025），K15 函数内部按年份过滤
    k15 = sla.ticket_duration_change(
        cur_recs, cur_recs, mature_products=mp, match=match,
        baseline_year=k15_cfg.get("baseline_year", 2025),
        current_year=k15_cfg.get("current_year", 2026),
        min_sample=ones_cfg.get("min_sample", 30))

    # 写 KPI 值
    def _extra(detail: dict) -> str:
        return json.dumps(detail, ensure_ascii=False)
    upsert_kpi_value(conn, batch_id=batch_impl, kpi_code="K6", cutoff_date=cutoff,
                     value=k6.rate, numerator=k6.timely, denominator=k6.eligible,
                     target=1.00, data_status=k6.data_status,
                     calc_version="bclass-ones-sla-1.0",
                     extra_json=_extra({"total": k6.total, "unknown": k6.unknown,
                                        "coverage": k6.coverage, "detail": k6.detail}))
    upsert_kpi_value(conn, batch_id=batch_ticket, kpi_code="K7", cutoff_date=cutoff,
                     value=k7.rate, numerator=k7.timely, denominator=k7.eligible,
                     target=0.95, data_status=k7.data_status,
                     calc_version="bclass-ones-sla-1.0",
                     extra_json=_extra({"total": k7.total, "unknown": k7.unknown,
                                        "coverage": k7.coverage,
                                        "excluded_low": k7.detail.get("excluded_low"),
                                        "open_overdue": k7.detail.get("open_overdue"),
                                        "by_priority": k7.detail.get("by_priority")}))
    k15_detail = dict(k15.detail)
    k15_detail["mature_names"] = mp
    k15_detail["match_mode"] = match
    upsert_kpi_value(conn, batch_id=batch_ticket, kpi_code="K15", cutoff_date=cutoff,
                     value=k15.change, numerator=k15.median_current,
                     denominator=k15.median_baseline,
                     target=-0.05, target_op="le", data_status=k15.data_status,
                     calc_version="bclass-ones-sla-1.0",
                     extra_json=_extra({"n_current": k15.n_current,
                                        "n_baseline": k15.n_baseline,
                                        "mature_designated": k15.mature_designated,
                                        "detail": k15_detail}))
    return {"K6": k6, "K7": k7, "K15": k15}


def latest_batches(conn: sqlite3.Connection) -> dict:
    """取最近一期 ones bclass 快照 batch（按 source_kind）。"""
    out = {}
    for kind, key in (("ones_bclass_impl", "impl"),
                      ("ones_bclass_ticket", "ticket")):
        r = conn.execute(
            """SELECT id, cutoff_date FROM cockpit_import_batch
               WHERE source_kind=? ORDER BY id DESC LIMIT 1""", (kind,)).fetchone()
        if r:
            out[key] = {"batch_id": r[0], "cutoff": r[1]}
    return out


def recompute_latest(conn: sqlite3.Connection) -> dict:
    """对最新一期 ones 快照重算 K6/K7/K15（不重新采集）。"""
    batches = latest_batches(conn)
    if "impl" not in batches or "ticket" not in batches:
        raise ValueError("尚无 ONES 快照，请先采集（collect_and_store）")
    cutoff = batches["impl"]["cutoff"]
    k = compute_kpis(
        conn, batch_impl=batches["impl"]["batch_id"],
        batch_ticket=batches["ticket"]["batch_id"], cutoff=cutoff)
    return {
        "ok": True, "cutoff": cutoff,
        "K6": {"value": k["K6"].rate, "data_status": k["K6"].data_status,
               "eligible": k["K6"].eligible, "timely": k["K6"].timely},
        "K7": {"value": k["K7"].rate, "data_status": k["K7"].data_status,
               "eligible": k["K7"].eligible, "timely": k["K7"].timely},
        "K15": {"value": k["K15"].change, "data_status": k["K15"].data_status,
                "n_current": k["K15"].n_current, "n_baseline": k["K15"].n_baseline},
    }
