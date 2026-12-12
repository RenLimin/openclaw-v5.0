"""年度参数化确收语义投影器（宽表 rr_sheet_row → revenue.db 年度语义表）。

设计：DESIGN-DETAIL-HISTORICAL-REVENUE-IMPORT-v1.0 §B.2（2026-12-10）
背景：现役 projector.py 硬编码 2026（budget_exec m2026xx/a2026xx），2025/2024
      需要独立语义表，避免破坏 2026 消费端（dashboard / /api/revenue/* / summary_engine）。

本投影器产出年度分表：
  budget_exec_2025（m202501..m202512、a202501..a202512，comparison_source=2025xx 快照）
  budget_exec_2024（m202401..m202412、a202401..a202412）
2024 无「计划确收底稿」sheet → 不投影 plan_draft_2024；
2025 有底稿 → plan_draft_2025（DRAFT 字母键与 2026 相同位，仅 rev_before_2025/
rev_2026_future 年度语义由 importer 已按 2025 版式落键）。

幂等：按 comparison_source=period 覆盖写；与现役 projector 语义一致。
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Optional

from openpyxl.utils import get_column_letter

from bdms.core import db as _db
from bdms.core.paths import DATA_DIR
from bdms.modules.revenue_analysis.config import SHEET_BUDGET, SHEET_DRAFT

# ─── 年度语义表目标字段（budget：与 2026 同位；月份列按年参数化）───
def _year_month_cols(year: int) -> list[str]:
    return [f"m{year}{m:02d}" for m in range(1, 13)] + \
           [f"a{year}{m:02d}" for m in range(1, 13)]


BUDGET_YEAR_BASE_FIELDS = [
    "category", "contract_no", "contract_no_cal", "customer", "end_user",
    "sign_subject", "archive_month", "perf_id_budget", "perf_detail_budget",
    "perf_id", "rev_method", "perf_amount", "rev_prior", "rev_future",
    "no_plan", "unrev_prior", "unrev_adj", "plan_start", "plan_end", "plan_done",
    "year_est", "h1_plan", "h1_actual", "h1_ahead", "h1_behind",
    "disappear_2026", "disappear_future", "disappear_note", "rebuild_perf",
    "forecast_category", "comparison_source",
]

BUDGET_YEAR_TEXT_FIELDS = {
    "category", "contract_no", "contract_no_cal", "customer", "end_user",
    "sign_subject", "archive_month", "perf_id_budget", "perf_detail_budget",
    "perf_id", "rev_method", "plan_start", "plan_end", "plan_done",
    "disappear_note", "rebuild_perf", "forecast_category", "comparison_source",
}

# 字段→字母（与 2026 BUDGET_SEMANTIC_TO_LETTER 同位，仅月份列由 year 参数化）
BUDGET_YEAR_LETTER_MAP: dict[str, str] = {
    "category": "A", "contract_no": "B", "sign_subject": "C",
    "archive_month": "D", "perf_id_budget": "E", "perf_detail_budget": "F",
    "perf_id": "G", "rev_method": "H", "perf_amount": "I", "rev_prior": "J",
    "rev_future": "K", "no_plan": "L", "plan_start": "M", "plan_end": "N",
    "plan_done": "O",
    "year_est": "AB", "h1_plan": "AC", "h1_actual": "AD", "h1_ahead": "AE",
    "h1_behind": "AF",
}


def _to_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _to_str(v: Any) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    return s if s else None


class YearSemanticProjector:
    """年度（2025/2024）宽表 → 年度语义表投影器。"""

    def __init__(self, wide_db: Optional[Path] = None,
                 semantic_db: Optional[Path] = None):
        self.wide_db = Path(wide_db) if wide_db else _db.DB_PATH
        self.semantic_db = Path(semantic_db) if semantic_db else (DATA_DIR / "revenue.db")

    def _wide_rows(self, period: str, sheet: str) -> list[dict]:
        conn = sqlite3.connect(f"file:{self.wide_db}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT row_index, contract_no, data FROM rr_sheet_row "
                "WHERE period = ? AND sheet = ? ORDER BY row_index",
                (period, sheet),
            ).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def _data_of(r: dict) -> dict:
        d = r.get("data")
        return json.loads(d) if isinstance(d, str) else (d or {})

    # ─── budget 投影 ───

    def project_budget(self, period: str, year: int) -> dict:
        """投影预算执行到年度语义表。period=快照截止月（YYYYMM），year 由其前 4 位推导。"""
        rows = self._wide_rows(period, SHEET_BUDGET)
        table = f"budget_exec_{year}"
        fields = self._budget_fields(year)
        out_rows = []
        skipped = 0
        for r in rows:
            data = self._data_of(r)
            b = data.get("B")
            if b is None or str(b).strip() in ("", "合同编号", "合计", "总计"):
                skipped += 1
                continue
            rec = self._map_budget_row(data, period, year)
            if rec is None:
                continue
            out_rows.append(rec)
        self._write_rows(table, fields, out_rows, period)
        return {"table": table, "period": period, "year": year,
                "rows": len(out_rows), "skipped": skipped}

    def _budget_fields(self, year: int) -> list[str]:
        return BUDGET_YEAR_BASE_FIELDS + _year_month_cols(year)

    def _map_budget_row(self, data: dict, period: str, year: int) -> Optional[dict]:
        target: dict[str, Any] = {}
        for fld in self._budget_fields(year):
            if fld == "comparison_source":
                target[fld] = period
                continue
            if fld == "forecast_category":
                b = _to_str(data.get("B"))
                bq = _to_str(data.get("BQ"))
                target[fld] = f"{b}-{bq}" if (b and bq) else None
                continue
            if fld.startswith(f"m{year}"):
                mo = int(fld[5:7])
                letter = get_column_letter(16 + (mo - 1))   # P..AA 计划月
                target[fld] = _to_float(data.get(letter))
                continue
            if fld.startswith(f"a{year}"):
                mo = int(fld[5:7])
                cutoff_mo = int(period[4:6]) if len(period) >= 6 else 12
                if mo > cutoff_mo:
                    target[fld] = None
                    continue
                letter = get_column_letter(33 + (mo - 1))   # AG.. 实际月
                target[fld] = _to_float(data.get(letter))
                continue
            letter = BUDGET_YEAR_LETTER_MAP.get(fld)
            if letter is None:
                # unrev_prior 等 2026 专属扩展字段：源无对应 → None（非关键，白名单）
                target[fld] = None
                continue
            val = data.get(letter)
            target[fld] = _to_str(val) if fld in BUDGET_YEAR_TEXT_FIELDS else _to_float(val)
        return target

    # ─── draft 投影（仅 2025；2024 无底稿）───

    def project_draft(self, period: str, year: int) -> dict:
        rows = self._wide_rows(period, SHEET_DRAFT)
        table = f"plan_draft_{year}"
        fields = DRAFT_YEAR_FIELDS
        out_rows = []
        skipped = 0
        for r in rows:
            data = self._data_of(r)
            if not data:
                skipped += 1
                continue
            rec = self._map_draft_row(data, period)
            if rec is None:
                skipped += 1
                continue
            out_rows.append(rec)
        self._write_rows(table, fields, out_rows, period)
        return {"table": table, "period": period, "year": year,
                "rows": len(out_rows), "skipped": skipped}

    def _map_draft_row(self, data: dict, period: str) -> Optional[dict]:
        target: dict[str, Any] = {}
        for fld in DRAFT_YEAR_FIELDS:
            if fld == "comparison_source":
                target[fld] = period
                continue
            letter = DRAFT_YEAR_LETTER_MAP.get(fld)
            if letter is None:
                target[fld] = None
                continue
            val = data.get(letter)
            target[fld] = _to_str(val) if fld in DRAFT_YEAR_TEXT_FIELDS else _to_float(val)
        return target

    # ─── 写语义表（幂等覆盖）───

    def _write_rows(self, table: str, fields: list[str], rows: list[dict],
                    period: str) -> None:
        conn = sqlite3.connect(self.semantic_db)
        try:
            self._ensure_table(conn, table, fields)
            conn.execute(f"DELETE FROM {table} WHERE comparison_source = ?", (period,))
            cols = [c for c in fields if c != "id"]
            placeholders = ",".join("?" for _ in cols)
            sql = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})"
            conn.executemany(sql, [[r.get(c) for c in cols] for r in rows])
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _ensure_table(conn: sqlite3.Connection, table: str, fields: list[str]) -> None:
        exist = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))}
        if not exist:
            cols = ", ".join(f"{f} TEXT" if f in BUDGET_YEAR_TEXT_FIELDS
                             else f"{f} REAL" for f in fields if f != "id")
            conn.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                         f"{cols}, imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
        else:
            have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
            for fld in fields:
                if fld in have or fld == "id":
                    continue
                typ = "TEXT" if fld in BUDGET_YEAR_TEXT_FIELDS else "REAL"
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {fld} {typ}")
        conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_contract ON {table}(contract_no)")

    def project_all(self, period: str, year: int) -> dict:
        budget = self.project_budget(period, year)
        draft = None
        if year == 2025:
            draft = self.project_draft(period, year)
        return {"budget": budget, "draft": draft}


# ─── 底稿（2025）字段/映射：与 2026 DRAFT_LETTER_MAP 同位 ───
DRAFT_YEAR_FIELDS = [
    "note", "init_est_date", "est_date", "contract_no", "archive_month",
    "contract_no2", "prod_seq", "perf_id", "budget_perf_id", "dept",
    "contract_name", "customer", "end_user", "contract_note", "ops_note",
    "tax_rate", "sign_date", "contract_start", "contract_end", "service_months",
    "contract_type", "version_type", "gift", "prod_category", "prod_name",
    "perf_detail", "std_prod_name", "rev_subject", "tax_subject", "price_basis",
    "accept_type", "accept_term", "payment_term", "rev_method", "no_exec_reason",
    "qty_unit", "qty", "contract_amount", "confirm_amount", "perf_amount",
    "plan_perf_amount", "rev_before_2025", "rev_2026_future", "plan_disappear",
    "disappear_reason", "comparison_source",
]

DRAFT_YEAR_LETTER_MAP: dict[str, str] = {
    "note": "A", "init_est_date": "B", "est_date": "C", "contract_no": "D",
    "archive_month": "E", "contract_no2": "F", "prod_seq": "G", "perf_id": "H",
    "budget_perf_id": "I", "dept": "J", "contract_name": "K", "customer": "L",
    "end_user": "M", "contract_note": "N", "ops_note": "O", "tax_rate": "P",
    "sign_date": "Q", "contract_start": "R", "contract_end": "S",
    "service_months": "T", "contract_type": "U", "version_type": "V",
    "gift": "W", "prod_category": "X", "prod_name": "Y", "perf_detail": "Z",
    "std_prod_name": "AA", "rev_subject": "AB", "tax_subject": "AC",
    "price_basis": "AD", "accept_type": "AE", "accept_term": "AF",
    "payment_term": "AG", "rev_method": "AH", "no_exec_reason": "AI",
    "qty_unit": "AJ", "qty": "AK", "contract_amount": "AL",
    "confirm_amount": "AM", "perf_amount": "AN", "plan_perf_amount": "AO",
    "rev_before_2025": "AP", "rev_2026_future": "AQ", "plan_disappear": "AR",
    "disappear_reason": "AS",
}

DRAFT_YEAR_TEXT_FIELDS = {
    "note", "init_est_date", "est_date", "contract_no", "archive_month",
    "contract_no2", "prod_seq", "perf_id", "budget_perf_id", "dept",
    "contract_name", "customer", "end_user", "contract_note", "ops_note",
    "sign_date", "contract_start", "contract_end", "contract_type",
    "version_type", "gift", "prod_category", "prod_name", "perf_detail",
    "std_prod_name", "rev_subject", "tax_subject", "price_basis",
    "accept_type", "accept_term", "payment_term", "rev_method",
    "no_exec_reason", "qty_unit", "service_months", "disappear_reason",
    "comparison_source",
}
