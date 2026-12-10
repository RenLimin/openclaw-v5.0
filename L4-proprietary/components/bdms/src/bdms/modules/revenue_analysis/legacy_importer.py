"""2024 历史财报 legacy 导入器。

设计：DESIGN-DETAIL-HISTORICAL-REVENUE-IMPORT-v1.0 §4（2026-12-10 Rex 拍板口径）
- 主表：`预计&实际确收2019-2024xxxx` / `确收&实施记录2019-2024xxxx`（表头 R2，列数逐月 87→101）
- 列位随版本漂移，按**表头名**匹配（HeaderMapper），不靠固定列号
- 映射到 rr_sheet_row 宽表（sheet='预算执行表'，与 2026/2025 同语义字母）：
  A=分类(新签/递延)、B=合同编号、C=签约主体、D=合同期间、E=履约ID、
  I=单项履约金额、P..AA=计划月(2024xx)、AG..=实际月(2024xx确收)、
  AB=2024年预计、AC=202401-NN预计、AD=202401-NN确收、AE=提前、AF=滞后
- 分类判定（Rex 拍板）：AQ 合同类型 含"递延"→递延，否则按 AO 履约类型/合同期间兜底
- 幂等：period 覆盖写
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Optional

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from bdms.core import db as _db
from bdms.core.header_mapper import HeaderMapper, read_header, normalize_header
from bdms.modules.base import ImportError_

SHEET_LEGACY = "预算执行表"  # 落宽表 sheet 名（与 2026/2025 同表，便于投影复用）
HEADER_ROW = 2              # 2024 主表表头在 R2

# 2024 主表识别：sheet 名含 2019-2024 或 确收&实施记录
def detect_main_sheet(wb) -> Optional[str]:
    for sn in wb.sheetnames:
        if "2019-2024" in sn or "确收&实施记录" in sn or "确收&实际确收2019" in sn or "预计&实际确收2019" in sn:
            return sn
    return None


def _to_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    if s == "":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _to_str(v: Any) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


class Legacy2024Importer:
    """2024 财报确收数据导入器（xlsx → rr_sheet_row 宽表）。"""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path) if db_path else _db.DB_PATH
        _db.init_db(self.db_path)

    def import_all(self, excel_path: Path, period: str) -> dict:
        """导入 2024 主表到宽表。period = 快照截止月（如 202412）。"""
        path = Path(excel_path)
        # 非 read_only：read_only 模式的迭代器在 read_header 消费后不可重放，
        # 再 iter_rows 会返回 None（2026-12-10 实测 skipped=11478 假象）。
        wb = load_workbook(path, data_only=True)
        try:
            main = detect_main_sheet(wb)
            if not main:
                raise ImportError_("缺少 2024 主表（预计&实际确收/确收&实施记录 2019-2024）")
            ws = wb[main]
            headers = read_header(ws, HEADER_ROW)
            mapper = HeaderMapper(headers)

            # ── 关键列定位（按表头名，不靠列号）──
            def idx(name: str, nth: int = 1) -> Optional[int]:
                return mapper.index(name, nth=nth)

            col = {
                "合同期间": idx("合同期间"),
                "合同编号": idx("合同编号", 1),
                "合同编号1": idx("合同编号1"),
                "履约类型": idx("履约类型"),
                "合同类型": idx("合同类型"),
                "所属主体": idx("所属主体"),
            }
            # 计划月：表头 2024-01-01..2024-12-01（日期型）
            plan_idx: dict[int, str] = {}   # 列号(1-based) → "2024xx"
            actual_idx: dict[int, str] = {} # 列号(1-based) → "2024xx"
            for i, h in enumerate(headers, 1):
                hs = str(h or "")
                m = re.fullmatch(r"2024-(\d{2})-01.*", hs)
                if m:
                    plan_idx[i] = f"2024{m.group(1)}"
                m2 = re.fullmatch(r"2024(\d{2})确收", hs)
                if m2:
                    actual_idx[i] = f"2024{m2.group(1)}"
            # 累计列
            cum_plan = None; cum_actual = None; year_est = None
            for i, h in enumerate(headers, 1):
                hs = str(h or "")
                m = re.fullmatch(r"202401-(\d{2})预计", hs)
                if m:
                    cum_plan = i
                m2 = re.fullmatch(r"202401-(\d{2})确收", hs)
                if m2:
                    cum_actual = i
                if hs == "2024年预计":
                    year_est = i

            if not plan_idx:
                raise ImportError_("2024 主表无计划月列（2024-xx-01）")
            if not actual_idx:
                raise ImportError_("2024 主表无实际月列（2024xx确收）")

            # 分类判定（Rex 拍板口径）：AQ 合同类型含"递延"→递延；否则 AO 履约类型/合同期间兜底
            def classify(row: tuple) -> str:
                ct = _to_str(row[col["合同类型"] - 1]) if col.get("合同类型") else None
                if ct and "递延" in ct:
                    return "递延"
                ot = _to_str(row[col["履约类型"] - 1]) if col.get("履约类型") else None
                if ot and "递延" in ot:
                    return "递延"
                return "新签"

            # ── 逐行映射为规范字母 data ──
            rows: list[dict] = []
            skipped = 0
            for ri, row in enumerate(ws.iter_rows(min_row=3, values_only=True), start=3):
                if all(v in (None, "") for v in row):
                    continue
                b = _to_str(row[col["合同编号"] - 1]) if col.get("合同编号") else None
                b1 = _to_str(row[col["合同编号1"] - 1]) if col.get("合同编号1") else None
                contract_no = b or b1  # 2024 版合同编号主要在 H 列（合同编号1）
                if not contract_no or contract_no in ("合同编号", "合计", "总计"):
                    skipped += 1
                    continue
                data: dict[str, Any] = {}
                data["A"] = classify(row)
                data["B"] = contract_no
                data["C"] = _to_str(row[col["所属主体"] - 1]) if col.get("所属主体") else None
                data["D"] = _to_str(row[col["合同期间"] - 1]) if col.get("合同期间") else None
                # 计划月 P..AA（12 列）
                for i in range(1, 13):
                    letter = get_column_letter(16 + (i - 1))
                    src_i = None
                    for ci, mo in plan_idx.items():
                        if mo == f"2024{i:02d}":
                            src_i = ci; break
                    data[letter] = _to_float(row[src_i - 1]) if src_i and src_i <= len(row) else None
                # 实际月 AG 起（按实际列数，截止月 period 之前）
                cutoff = int(period[4:6]) if len(period) >= 6 else 12
                n_actual = cutoff
                for i in range(1, n_actual + 1):
                    letter = get_column_letter(33 + (i - 1))
                    src_i = None
                    for ci, mo in actual_idx.items():
                        if mo == f"2024{i:02d}":
                            src_i = ci; break
                    data[letter] = _to_float(row[src_i - 1]) if src_i and src_i <= len(row) else None
                # 累计/年预计
                data["AB"] = _to_float(row[year_est - 1]) if year_est and year_est <= len(row) else None
                data["AC"] = _to_float(row[cum_plan - 1]) if cum_plan and cum_plan <= len(row) else None
                data["AD"] = _to_float(row[cum_actual - 1]) if cum_actual and cum_actual <= len(row) else None
                rows.append({"row_index": ri, "contract_no": contract_no, "data": data})

            conn = _db.get_connection(self.db_path)
            try:
                fields = [get_column_letter(i) for i in range(1, 34 + n_actual + 4)]
                # 宽表契约：save_sheet_rows 的 rr 索引列（contract_no/category/archive_month/perf_id）
                # 从 data 的**中文键**读取；projector 从**字母键**读取。故 data 双键并存。
                payload = []
                for r in rows:
                    d = dict(r["data"])
                    d["分类"] = d.get("A")
                    d["合同编号"] = d.get("B")
                    d["合同归档月份"] = d.get("D")
                    d["履约ID"] = d.get("E")
                    payload.append(d)
                n = _db.save_sheet_rows(conn, period, SHEET_LEGACY, fields, payload,
                                        prefix="rr", overwrite=True)
                conn.commit()
            finally:
                conn.close()
            return {
                "sheet": SHEET_LEGACY, "period": period, "rows": n,
                "skipped": skipped, "main_sheet": main,
                "plan_months": len(plan_idx), "actual_months": len(actual_idx),
                "cum_plan_col": cum_plan, "cum_actual_col": cum_actual,
            }
        finally:
            wb.close()
