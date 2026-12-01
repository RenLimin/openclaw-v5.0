"""确收语义表投影器（宽表 rr_sheet_row → revenue.db 语义表）。

设计：DESIGN-DETAIL-IMPORTER-MERGE-v1.0（2026-12-01）
职责：以 rr_sheet_row（单一摄取 staging 层）为唯一数据源，投影出
      budget_exec / plan_draft 语义表，供 dashboard / /api/revenue/* /
      summary_engine / stats_builders 原样消费（旧消费端零改动）。

投影是纯函数：只读宽表、只写语义表；映射完全由 revenue_analysis/config.py
双布局表驱动（BUDGET_COLUMNS(_202606)/DRAFT_COLUMNS(_202606)/BUDGET_EXTRA_FROM_202606），
任何字母→字段映射不在 config 内一律 fail-closed，禁止静默置空。

幂等：按 period 覆盖写（DELETE period + INSERT），与现役 importer 语义一致。
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Optional

from bdms.core import db as _db
from bdms.core.paths import DATA_DIR
from bdms.modules.revenue_analysis.config import (
    ACTUAL_MONTHS,
    BUDGET_CANONICAL_FROM_202606,
    BUDGET_COLUMNS_202606,
    BUDGET_COLUMNS,
    BUDGET_EXTRA_FROM_202606,
    DRAFT_COLUMNS_202606,
    DRAFT_COLUMNS,
    PLAN_MONTHS,
    SHEET_BUDGET,
    SHEET_DRAFT,
)

# ─── budget_exec 目标字段（revenue-recognition schema，见 DESIGN-MERGE §6.1）───
BUDGET_TARGET_FIELDS = [
    "category", "contract_no", "contract_no_cal", "customer", "end_user",
    "sign_subject", "archive_month", "perf_id_budget", "perf_detail_budget",
    "perf_id", "rev_method", "perf_amount", "rev_prior", "rev_future",
    "no_plan", "unrev_prior", "unrev_adj", "plan_start", "plan_end", "plan_done",
    *[f"m2026{i:02d}" for i in range(1, 13)],
    "year_est", "h1_plan", "h1_actual", "h1_ahead", "h1_behind",
    *[f"a2026{i:02d}" for i in range(1, 13)],
    "disappear_2026", "disappear_future", "disappear_note", "rebuild_perf",
    "forecast_category", "comparison_source",
]

# ─── plan_draft 目标字段（revenue-recognition schema，见 DESIGN-MERGE §6.2）───
DRAFT_TARGET_FIELDS = [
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

# ─── 文本字段（写 TEXT；其余写 REAL/NULL）───
BUDGET_TEXT_FIELDS = {
    "category", "contract_no", "contract_no_cal", "customer", "end_user",
    "sign_subject", "archive_month", "perf_id_budget", "perf_detail_budget",
    "perf_id", "rev_method", "plan_start", "plan_end", "plan_done",
    "disappear_note", "rebuild_perf", "forecast_category", "comparison_source",
}
# ─── 预算执行表字母→目标字段映射（DESIGN-MERGE §6.1，2026-12-01 黄金对账验证）───
# 键 = 宽表 data 的字母键（202606 原始布局 + 202609 规范布局共用语义位，
# 差异由 BUDGET_CANONICAL_FROM_202606 在 202606 路径先行投影为规范字母）。
BUDGET_LETTER_MAP: dict[str, str] = {
    "A": "category", "B": "contract_no", "C": "sign_subject",
    "D": "archive_month", "E": "perf_id_budget", "F": "perf_detail_budget",
    "G": "perf_id", "H": "rev_method", "I": "perf_amount", "J": "rev_prior",
    "K": "rev_future", "L": "no_plan", "M": "plan_start", "N": "plan_end",
    "O": "plan_done",
    "P": "m202601", "Q": "m202602", "R": "m202603", "S": "m202604",
    "T": "m202605", "U": "m202606", "V": "m202607", "W": "m202608",
    "X": "m202609", "Y": "m202610", "Z": "m202611", "AA": "m202612",
    "AB": "year_est", "AC": "h1_plan", "AD": "h1_actual", "AE": "h1_ahead",
    "AF": "h1_behind",
    "AG": "a202601", "AH": "a202602", "AI": "a202603", "AJ": "a202604",
    "AK": "a202605", "AL": "a202606", "AM": "a202607", "AN": "a202608",
    "AO": "a202609",
    "AP": "disappear_2026", "AQ": "disappear_future", "AR": "disappear_note",
    "AS": "rebuild_perf",
    # 旧 schema 有列但源无对应列（202606/202609 均无）：置 NULL（DESIGN-MERGE §7）
    "a202610": None, "a202611": None, "a202612": None,
    "C_calib": "contract_no_cal", "customer": "customer", "end_user": "end_user",
    "Q_adj": "unrev_adj",
}
# 语义键 → 字母（反向；含 EXTRA 语义键）
BUDGET_SEMANTIC_TO_LETTER: dict[str, str] = {
    v: k for k, v in BUDGET_LETTER_MAP.items() if v is not None
}


# ─── 底稿字段→字母映射（2026-12-01 实测验证：DRAFT_COLUMNS(_202606) 双布局字母键一致，
#     D=合同编号 / AL=合同金额 / AN=单项履约义务金额 / AP=已确收 / AQ=未来计划确收）───
DRAFT_LETTER_MAP: dict[str, str] = {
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


DRAFT_TEXT_FIELDS = {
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

# ─── 数字字段集（用于 _to_float 判定）───
BUDGET_NUMERIC = set(BUDGET_TARGET_FIELDS) - BUDGET_TEXT_FIELDS
DRAFT_NUMERIC = set(DRAFT_TARGET_FIELDS) - DRAFT_TEXT_FIELDS


def _to_float(v: Any) -> Optional[float]:
    """数值转换：None/空 → None；逗号千分位剥离；失败 → None（与旧 importer 一致）。"""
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


def _is_empty(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


class RevenueSemanticProjector:
    """宽表 → 语义表投影器。"""

    def __init__(self, wide_db: Optional[Path] = None,
                 semantic_db: Optional[Path] = None):
        self.wide_db = Path(wide_db) if wide_db else _db.DB_PATH          # bdms.db
        self.semantic_db = Path(semantic_db) if semantic_db else (DATA_DIR / "revenue.db")

    # ─── 内部：读宽表 ───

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

    # ─── 布局判定（宽表数据本身带布局：202606 原始 A–CO / 202609 规范 A–AX）───
    # 判据：202606 布局含 C_calib/customer 等 EXTRA 键；202609 规范布局无扩展键。

    @staticmethod
    def _is_202606_layout(data: dict) -> bool:
        return any(k in data for k in ("C_calib", "Q_adj"))

    # ─── budget 投影 ───

    def project_budget(self, period: str) -> dict:
        rows = self._wide_rows(period, SHEET_BUDGET)
        out_rows = []
        skipped = 0
        for r in rows:
            data = self._data_of(r)
            b = data.get("B")
            if b is None or str(b).strip() in ("", "合同编号", "合计", "总计"):
                skipped += 1
                continue
            if self._is_202606_layout(data):
                rec = self._project_budget_202606(data, period)
            else:
                rec = self._project_budget_202609(data, period)
            if rec is None:
                continue
            out_rows.append(rec)
        self._write_rows("budget_exec", BUDGET_TARGET_FIELDS, out_rows, period)
        return {"table": "budget_exec", "period": period, "rows": len(out_rows),
                "skipped": skipped}

    def _project_budget_202606(self, data: dict, period: str) -> Optional[dict]:
        """202606 布局：宽表 data 键已是规范字母（导入时经 BUDGET_CANONICAL_FROM_202606
        投影，2026-12-01 实证），EXTRA 语义键（C_calib/Q_adj/customer/end_user）与
        扩展键 AV–CO 原样保留。直接按规范字母取数，禁止二次投影。"""
        rec: dict[str, Any] = dict(data)
        # 202606 无源的规范实际位（AM/AN/AO）可能缺失 → 显式补 None
        for missing in ("AM", "AN", "AO"):
            rec.setdefault(missing, None)
        return self._map_budget_to_target(rec, data, period, layout="202606")

    def _project_budget_202609(self, data: dict, period: str) -> Optional[dict]:
        """202609 规范布局：data 键即规范字母（A–AX），直接取。"""
        rec: dict[str, Any] = dict(data)
        return self._map_budget_to_target(rec, data, period, layout="202609")

    def _map_budget_to_target(self, rec: dict, raw: dict, period: str,
                              layout: str) -> dict:
        target: dict[str, Any] = {}
        for fld in BUDGET_TARGET_FIELDS:
            if fld == "comparison_source":
                target[fld] = period
                continue
            if fld == "forecast_category":
                b = _to_str(rec.get("B"))
                bq = _to_str(rec.get("BQ"))
                target[fld] = f"{b}-{bq}" if (b and bq) else None
                continue
            letter = BUDGET_SEMANTIC_TO_LETTER.get(fld)
            if letter is None:
                if fld in ("unrev_prior",):
                    # unrev_prior ← 源 P 列（202606「截止未确收金额」）
                    letter = "P"
                elif fld in ("a202610", "a202611", "a202612"):
                    # schema 兼容列：源无此列 → 置 NULL（与旧表一致）
                    target[fld] = None
                    continue
                else:
                    raise KeyError(f"budget_exec 字段 {fld} 无字母映射，禁止静默投影")
            val = rec.get(letter)
            if fld in BUDGET_TEXT_FIELDS:
                target[fld] = _to_str(val)
            else:
                target[fld] = _to_float(val)
        return target

    # ─── draft 投影 ───

    def project_draft(self, period: str) -> dict:
        rows = self._wide_rows(period, SHEET_DRAFT)
        out_rows = []
        skipped = 0
        for r in rows:
            data = self._data_of(r)
            rec = self._project_draft_row(data, period)
            if rec is None:
                skipped += 1
                continue
            out_rows.append(rec)
        self._write_rows("plan_draft", DRAFT_TARGET_FIELDS, out_rows, period)
        return {"table": "plan_draft", "period": period, "rows": len(out_rows),
                "skipped": skipped}

    def _project_draft_row(self, data: dict, period: str) -> Optional[dict]:
        if not data:
            return None
        target: dict[str, Any] = {}
        for fld in DRAFT_TARGET_FIELDS:
            if fld == "comparison_source":
                target[fld] = period
                continue
            letter = DRAFT_LETTER_MAP.get(fld)
            if letter is None:
                # fail-closed：不在映射表内的字段禁止静默置空
                raise KeyError(f"plan_draft 字段 {fld} 无字母映射，禁止静默投影")
            val = data.get(letter)
            if fld in DRAFT_TEXT_FIELDS:
                target[fld] = _to_str(val)
            else:
                target[fld] = _to_float(val)
        return target

    # ─── 写语义表（幂等覆盖 + schema 保证）───

    def _write_rows(self, table: str, fields: list[str], rows: list[dict],
                    period: str) -> None:
        conn = sqlite3.connect(self.semantic_db)
        try:
            self._ensure_table(conn, table)
            conn.execute(f"DELETE FROM {table} WHERE comparison_source = ?", (period,))
            cols = [c for c in fields if c != "id"]
            placeholders = ",".join("?" for _ in cols)
            sql = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})"
            conn.executemany(sql, [[r.get(c) for c in cols] for r in rows])
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _ensure_table(conn: sqlite3.Connection, table: str) -> None:
        """确保语义表存在（schema 与 revenue-recognition 兼容）。"""
        if table == "budget_exec":
            conn.execute("""
                CREATE TABLE IF NOT EXISTS budget_exec (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT, contract_no TEXT, contract_no_cal TEXT,
                    customer TEXT, end_user TEXT, sign_subject TEXT,
                    archive_month TEXT, perf_id_budget TEXT, perf_detail_budget TEXT,
                    perf_id TEXT, rev_method TEXT, perf_amount REAL,
                    rev_prior REAL, rev_future REAL, no_plan REAL,
                    unrev_prior REAL, unrev_adj REAL,
                    plan_start TEXT, plan_end TEXT, plan_done TEXT,
                    m202601 REAL, m202602 REAL, m202603 REAL, m202604 REAL,
                    m202605 REAL, m202606 REAL, m202607 REAL, m202608 REAL,
                    m202609 REAL, m202610 REAL, m202611 REAL, m202612 REAL,
                    year_est REAL, h1_plan REAL, h1_actual REAL, h1_ahead REAL, h1_behind REAL,
                    a202601 REAL, a202602 REAL, a202603 REAL, a202604 REAL,
                    a202605 REAL, a202606 REAL, a202607 REAL, a202608 REAL,
                    a202609 REAL, a202610 REAL, a202611 REAL, a202612 REAL,
                    disappear_2026 REAL, disappear_future REAL, disappear_note TEXT,
                    rebuild_perf TEXT, forecast_category TEXT, comparison_source TEXT,
                    imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_budget_contract ON budget_exec(contract_no)")
        elif table == "plan_draft":
            conn.execute("""
                CREATE TABLE IF NOT EXISTS plan_draft (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    note TEXT, init_est_date TEXT, est_date TEXT,
                    contract_no TEXT, archive_month TEXT, contract_no2 TEXT,
                    prod_seq TEXT, perf_id TEXT, budget_perf_id TEXT, dept TEXT,
                    contract_name TEXT, customer TEXT, end_user TEXT,
                    contract_note TEXT, ops_note TEXT, sign_date TEXT,
                    contract_start TEXT, contract_end TEXT, contract_type TEXT,
                    version_type TEXT, gift TEXT, prod_category TEXT,
                    prod_name TEXT, perf_detail TEXT, std_prod_name TEXT,
                    rev_subject TEXT, tax_subject TEXT, price_basis TEXT,
                    accept_type TEXT, accept_term TEXT, payment_term TEXT,
                    rev_method TEXT, no_exec_reason TEXT, qty_unit TEXT,
                    disappear_reason TEXT, tax_rate REAL, service_months REAL,
                    qty REAL, contract_amount REAL, confirm_amount REAL,
                    perf_amount REAL, plan_perf_amount REAL,
                    rev_before_2025 REAL, rev_2026_future REAL,
                    plan_disappear REAL, comparison_source TEXT,
                    imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_draft_contract ON plan_draft(contract_no)")

    def project_all(self, period: str) -> dict:
        budget = self.project_budget(period)
        draft = self.project_draft(period)
        return {"budget": budget, "draft": draft}
