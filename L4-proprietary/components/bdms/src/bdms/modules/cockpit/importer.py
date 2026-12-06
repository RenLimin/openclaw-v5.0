"""ONES 签约项目统计 CSV → cockpit 履约项快照导入器（D19 数据源）。

- 唯一权威源含 BI-履约ID；驾驶舱按手动导出的 CSV 装载（非 ONES 实时 API，D3/D19）。
- 同一 BI-履约ID 多行时保留**首次**（与 weekly_importer VLOOKUP 语义一致），
  因为快照幂等键是 bi_pob_id；重复行数计入回执 duplicates。
- CSV 无独立「项目经理所属部门」列，dept 以「责任销售所属团队」兜底；
  project_id 从「所属项目」文本中的 SSXM/项目编号抽取。
cutoff 由调用方显式传入（驾驶舱=当天；月报复算=期末，D6），不臆测。
"""
from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path
from typing import Any, Optional

from bdms.modules.cockpit import snapshot as snap
from bdms.modules.cockpit.state_engine import classify

_PROJECT_ID_RE = re.compile(r"(SSXM[-\s]?\d{4}[-\s]?\d{2,4}[-\s]?\d+)")


def _clean(v: Any) -> str:
    return "" if v is None else str(v).strip()


def _extract_project_id(raw: str) -> str:
    m = _PROJECT_ID_RE.search(raw or "")
    return re.sub(r"\s+", "", m.group(1)).replace("－", "-") if m else ""


def normalize_ones_row(r: dict) -> dict:
    """ONES CSV 原始行 → state_engine/snapshot 标准字段。"""
    proj_text = _clean(r.get("所属项目"))
    return {
        "bi_pob_id": _clean(r.get("BI-履约ID")),
        "pob_title": _clean(r.get("标题")),
        "project_id": _extract_project_id(proj_text) or _clean(r.get("ID")),
        "project_status": _clean(r.get("项目状态")),
        "dept": _clean(r.get("责任销售所属团队")),
        "owner": _clean(r.get("负责人")),
        "customer_name": _clean(r.get("客户名称")),
        "end_user_name": _clean(r.get("最终用户名称")),
        "lifecycle_ab": _clean(r.get("状态")),
        "exception_ac": _clean(r.get("履约项异常/变更备注")),
        "plan_delivery": r.get("预算-预估交付完成日期"),
        "plan_accept": r.get("预算-预估验收完成日期"),
        "baseline_close": r.get("基线-预估结项日期"),
    }


def load_ones_rows(csv_path: str | Path) -> tuple[list[dict], int]:
    """读取并标准化、按 BI 去重（首次保留）。返回 (rows, duplicates)。"""
    rows: list[dict] = []
    seen: set[str] = set()
    duplicates = 0
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        for raw in csv.DictReader(f):
            std = normalize_ones_row(raw)
            bi = std["bi_pob_id"]
            if not bi:
                continue
            if bi in seen:
                duplicates += 1
                continue
            seen.add(bi)
            rows.append(std)
    return rows, duplicates


def dry_run(csv_path: str | Path, cutoff: date) -> dict:
    """不写库：返回去重后行数、九级分布、风险态计数（供导入前核对）。"""
    rows, dup = load_ones_rows(csv_path)
    dist: dict[int, int] = {}
    for r in rows:
        code = classify(r, cutoff).state_code
        dist[code] = dist.get(code, 0) + 1
    risk_codes = {2, 3, 5, 6, 8}
    return {
        "cutoff": cutoff.isoformat(),
        "rows": len(rows), "duplicates_skipped": dup,
        "distribution": {str(k): dist.get(k, 0) for k in sorted(dist)},
        "risk_rows": sum(v for k, v in dist.items() if k in risk_codes),
    }


def import_ones_snapshot(conn, csv_path: str | Path, cutoff: date,
                         *, imported_by: str = "manual",
                         source_kind: str = "ones_weekly",
                         period_label: str = "") -> dict:
    """登记批次 + 幂等写快照。返回批次与分布回执。"""
    rows, dup = load_ones_rows(csv_path)
    sha = snap.sha256_file(csv_path)
    cutoff_s = cutoff.isoformat()
    # 同文件(sha)同截止日重复导入 → 复用既有批次（批次幂等，快照按唯一键 upsert）
    existing = conn.execute(
        "SELECT id FROM cockpit_import_batch WHERE file_sha256=? AND cutoff_date=?",
        (sha, cutoff_s)).fetchone()
    if existing is not None:
        batch_id = int(existing[0])
        reused = True
    else:
        batch_id = snap.create_batch(
            conn, source_kind=source_kind, cutoff_date=cutoff_s,
            source_file=str(csv_path), file_sha256=sha,
            period_label=period_label or cutoff.strftime("%Y%m"),
            imported_by=imported_by, row_count=len(rows),
            check_note=f"duplicates_skipped={dup}")
        reused = False
    written = snap.write_snapshot(conn, batch_id=batch_id, cutoff=cutoff, rows=rows)
    conn.commit()
    return {
        "batch_id": batch_id, "cutoff": cutoff_s, "batch_reused": reused,
        "rows_written": written, "duplicates_skipped": dup,
        "distribution": {str(k): v for k, v in
                         sorted(snap.state_distribution(conn, cutoff_s).items())},
    }
