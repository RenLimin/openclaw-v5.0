"""KPI8-14 人工填报台账装载（D18，C 类指标）。

台账为人工维护的 CSV（模板 config/cockpit/manual_kpi_template.csv），
按 (kpi_code,cutoff,grain) 幂等写入 cockpit_kpi_value，data_status='manual'。
- 仅允许 data_class='C' 的人工指标（K8-14）；A/B 自动指标走算法，拒绝手工覆盖。
- value 可空（缺值 → status=None，前端显"待填报"，绝不造假色）。
- target/tolerance 取自注册表（人工不在这里改目标，目标校准走 registry）。
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Optional

from bdms.modules.cockpit import snapshot as snap
from bdms.modules.cockpit.kpi_registry import upsert_kpi_value

MANUAL_HEADER = ["cutoff_date", "period_grain", "kpi_code", "value",
                 "numerator", "denominator", "reported_by", "note"]


def _num(v: str) -> Optional[float]:
    v = (v or "").strip()
    if v == "":
        return None
    return float(v)


def load_manual_csv(conn, csv_path: str | Path, *,
                    imported_by: str = "manual") -> dict:
    """读人工台账 CSV 并幂等写库。返回 {loaded, skipped, errors}。"""
    # 仅 C 类可人工填报
    allowed = {r["kpi_code"] for r in conn.execute(
        "SELECT kpi_code FROM cockpit_kpi_registry WHERE data_class='C' AND enabled=1")}
    reg = {r["kpi_code"]: dict(r) for r in conn.execute(
        "SELECT * FROM cockpit_kpi_registry").fetchall()}

    loaded = skipped = 0
    errors: list[str] = []
    batches: dict[tuple[str, str], int] = {}

    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            code = (row.get("kpi_code") or "").strip()
            cutoff = (row.get("cutoff_date") or "").strip()
            grain = (row.get("period_grain") or "month").strip() or "month"
            note = (row.get("note") or "").strip()
            if not code and not cutoff:
                continue                       # 空行
            if not code or not cutoff:
                errors.append(f"第{i}行: 缺 kpi_code/cutoff_date")
                continue
            if code not in allowed:
                errors.append(
                    f"第{i}行: {code} 非 C 类人工指标（允许 {sorted(allowed)}），拒绝手工填报")
                skipped += 1
                continue
            value = _num(row.get("value", ""))
            num = _num(row.get("numerator", ""))
            den = _num(row.get("denominator", ""))
            if value is None and num is None:
                # 留空=尚未填报，跳过但不报错（不显假色）
                skipped += 1
                continue

            key = (cutoff, grain)
            if key not in batches:
                # 手动台账无文件 sha：同 cutoff 的 manual_kpi 批次复用，避免
                # 撞批次表 UNIQUE(file_sha256,cutoff)（空 sha 同 cutoff 唯一）
                ex = conn.execute(
                    "SELECT id FROM cockpit_import_batch "
                    "WHERE source_kind='manual_kpi' AND cutoff_date=? LIMIT 1",
                    (cutoff,)).fetchone()
                batches[key] = int(ex["id"]) if ex else snap.create_batch(
                    conn, source_kind="manual_kpi", cutoff_date=cutoff,
                    source_file=str(csv_path), period_label=cutoff[:6],
                    imported_by=imported_by or (row.get("reported_by") or "manual"),
                    row_count=0, check_note="D18 人工填报台账")
            r = reg[code]
            extra = {"reported_by": (row.get("reported_by") or "").strip(),
                     "note": note}
            import json
            upsert_kpi_value(
                conn, batch_id=batches[key], kpi_code=code, cutoff_date=cutoff,
                period_grain=grain, value=value, numerator=num, denominator=den,
                target=r["target"], data_status="manual",
                calc_version="manual-1.0",
                extra_json=json.dumps(extra, ensure_ascii=False),
                tolerance=r["tolerance"] or 0.0, target_op=r["target_op"] or "ge")
            loaded += 1
    conn.commit()
    return {"loaded": loaded, "skipped": skipped, "errors": errors}
