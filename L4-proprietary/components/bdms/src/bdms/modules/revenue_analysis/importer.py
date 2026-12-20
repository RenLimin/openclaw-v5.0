"""importer — 确收分析导入器：xlsx → rr_sheet_row 宽表。

支持两种黄金结构（按表头自动探测）：
  - 202609：预算执行表 45 列（A–AS，R3 表头）、底稿 52 列（A–AZ）
  - 202606：预算执行表 93 列（A–CO，R3 表头）、底稿 45 列（A–AS）

202606 投影（Rex 2026-11-12 口径，DESIGN-DETAIL v1.1 §7.3/§9）：
  - 预算执行表 93 列布局与 202609 45 列硬冲突（实际月区 vs 消失区互撞），
    导入时投影为 202609 规范字母（engine 取数零改动）；
    202606 独有列（AV..CO）以原字母保留为扩展键，供归因/分桶取数。
  - 台账 sheet（月度汇总记录/履约汇总记录）= 人工月报冻结快照：
    历史行直接原样导入，不从当期明细重算（§7.3）。

金额红线：202609 J/K/L 全 0 → 原样保留 + zero_semantic 标记，不推导。
幂等：同 period 重复导入覆盖（overwrite=True）。

🔒 NO_TOKEN — 纯代码，零 AI 依赖。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from bdms.core import db as _db
from bdms.core.header_mapper import HeaderMapper, normalize_header, read_header
from bdms.modules.base import ImportError_

from .config import (
    SHEET_BUDGET, SHEET_DRAFT,
    HEADER_ROW_BUDGET, HEADER_ROW_DRAFT, DATA_START_ROW,
    BUDGET_COLUMNS, BUDGET_COLUMNS_202606, DRAFT_COLUMNS, DRAFT_COLUMNS_202606,
    BUDGET_CANONICAL_FROM_202606, BUDGET_EXTRA_FROM_202606,
    LEDGER_SHEETS, LEDGER_HEADERS,
    COMPUTED_COLUMNS,
    ZERO_SEMANTIC_COLUMNS,
)

PREFIX = "rr"

# 202609 计算列（预算趋势产物）：AT–AX
COMPUTED_HEADERS = {
    "AT": "合同数量统计唯一值",
    "AU": "统计位",
    "AV": "预算填报",
    "AW": "预算趋势",
    "AX": "预算趋势类别",
}


def _build_field_index(headers: list[str], columns: dict[str, str]) -> dict[str, int]:
    """按表头名建立 field → 列索引（1-based）。同名按出现顺序消歧。"""
    mapper = HeaderMapper(headers)
    field_idx: dict[str, int] = {}
    seen_count: dict[str, int] = {}
    for field, header in columns.items():
        seen_count[header] = seen_count.get(header, 0) + 1
        idx = mapper.index(header, nth=seen_count[header])
        if idx is not None:
            field_idx[field] = idx
    return field_idx


def _row_to_dict(ws_row: tuple, field_idx: dict[str, int],
                 zero_semantic: bool = False) -> dict[str, Any]:
    """行 → 字段字典。零值列标记 zero_semantic 元数据。"""
    row: dict[str, Any] = {}
    for field, idx in field_idx.items():
        val = ws_row[idx - 1] if idx <= len(ws_row) else None
        row[field] = val
    if zero_semantic:
        for col in ZERO_SEMANTIC_COLUMNS:
            field = BUDGET_COLUMNS.get(col)
            if field:
                row[f"{field}__zero_semantic"] = True
    return row


def _build_dynamic_budget_columns(headers: list[str], year: int = 2026) -> tuple[dict[str, str], int]:
    """按表头动态构建预算执行表列映射（202609 布局，适配实际月列逐月演进）。

    静态基础列（A–O）沿用 BUDGET_COLUMNS（2026 语义），J/K/L 位随年度漂移：
      - 2026：J=截止20251231已确收 / K=2026年及以后计划确收 / L=年初未立项
      - 2025：J=截止20241231已确收金额 / K=2025年及以后计划确收 / L=年初未立项
      - 2025 早版（202504 前）：无 J/K/L（9 列后直接计划月），缺失置空不报错
    月份列动态解析（year 参数化）：
      - 计划月：表头中的 {year}01..{year}12 → P..AA（固定 12 列）
      - 累计列：表头 "{year}01-{N}预计/确收/提前完成/滞后未完成" → AC/AE/AF（N 动态）
      - 实际月：表头中的 {year}01..{year}xx → AG 起（列数 = N，随版本演进）
    返回 (columns, actual_months_count)。N 由累计列解析；找不到累计列时按
    AG 起实际月列计数兜底。
    """
    import re as _re
    yy = str(year)[2:]
    cols: dict[str, str] = {}
    # 静态基础列（A–O）；J/K/L 按年度替换
    for letter in list("ABCDEFGHIJKLMNO"):
        if letter in BUDGET_COLUMNS:
            cols[letter] = BUDGET_COLUMNS[letter]
    if year == 2025:
        cols["A"] = "合同类型"
        cols["J"] = "截止20241231已确收金额"
        cols["K"] = "2025年及以后计划确收"
        cols["L"] = "年初-未立项&项目异常未计划确收"
    # 计划月 P–AA（year 参数化）
    pat = _re.compile(rf"{year}\d{{2}}")
    plan = sorted({h for h in headers if pat.fullmatch(str(h) or "")})
    plan = [h for h in plan if str(h).startswith(str(year))]
    for i, h in enumerate(plan[:12]):
        cols[get_column_letter(16 + i)] = h
    # 累计列：{year}01-N预计/确收/提前完成/滞后未完成
    m = _re.search(rf"{year}01-(\d{{2}})预计", "".join(str(h or "") for h in headers))
    n_actual = int(m.group(1)) if m else 0
    if m:
        n = m.group(1)
        cols["AB"] = f"{year}年预计"
        cols["AC"] = f"{year}01-{n}预计"
        cols["AD"] = f"{year}01-{n}确收"
        cols["AE"] = f"{year}01-{n}提前完成"
        cols["AF"] = f"{year}01-{n}滞后未完成"
    # 实际月 AG 起（列数 = n_actual；找不到时按表头 {year}xx 在 AB 后的个数兜底）
    if n_actual == 0:
        after = [h for h in headers if pat.fullmatch(str(h) or "")]
        n_actual = len(after) - 12 if len(after) > 12 else 0
    for i in range(n_actual):
        mo = f"{year}{i+1:02d}"
        cols[get_column_letter(33 + i)] = mo
    # 消失/备注列（AQ/AR/AS，随实际列右移）
    rem = [h for h in headers if h and ("消失" in str(h) or "重拆" in str(h) or "备注" in str(h))]
    # 基础 AB 之后固定：消失金额/消失备注/重拆（实际列占 AG..，其后是消失）
    start = 33 + n_actual
    for i, h in enumerate(rem[:3]):
        cols[get_column_letter(start + i)] = h
    return cols, n_actual


def _detect_budget_layout(headers: list[str]) -> str:
    """预算执行表结构探测：'2025'（年度参数化 45 列布局） / '202606'（93 列） / '202609'（45 列）。

    2025 版式特征：计划月表头为 202501..202512、A 列=合同类型、累计列 202501-N预计。
    2026 版式：计划月 202601..202612、A 列=分类。
    """
    import re as _re
    h = {str(x).strip() for x in headers if x}
    plan25 = sum(1 for x in h if _re.fullmatch(r"2025\d{2}", x))
    plan26 = sum(1 for x in h if _re.fullmatch(r"2026\d{2}", x))
    if plan25 >= 6 and plan26 == 0:
        return "2025"
    from .config import _norm_set, _BUDGET_HITS_202606, _BUDGET_HITS_202609
    hit6 = len(h & _BUDGET_HITS_202606)
    hit9 = len(h & _BUDGET_HITS_202609)
    # 202606 专属列（偏差/周报/产线区）命中即判定 202606。
    # 注意 "预算填报" 不能作为 marker：202609 计算列产物（AV）也有该表头。
    for marker in ("偏差-状态/趋势", "偏差-原因类别", "所属产线（周报）",
                   "是否完成下单流程", "项目验收状态（周报）",
                   "预算-预估交付完成日期（周报）"):
        if marker in h:
            return "202606"
    return "202609" if hit9 >= hit6 else "202606"


def _project_202606_row(src: dict[str, Any],
                        src_idx: dict[str, int],
                        ws_row: tuple) -> dict[str, Any]:
    """202606 93 列行 → 202609 规范字母 + 扩展键。"""
    def v(field: str) -> Any:
        idx = src_idx.get(field)
        if idx is None or idx > len(ws_row):
            return None
        return ws_row[idx - 1]

    row: dict[str, Any] = {}
    # 规范投影（语义列）
    for canon, src in BUDGET_CANONICAL_FROM_202606.items():
        row[canon] = v(src)
    # 扩展键（202606 独有列）
    for key, src in BUDGET_EXTRA_FROM_202606.items():
        row[key] = v(src)
    # 202606 无源的 202607-09 实际列：显式置空（AM/AN/AO 规范位）
    for missing in ("AM", "AN", "AO"):
        row.setdefault(missing, None)
    return row


def _read_sheet_rows(path: Path, sheet: str, header_row: int,
                     columns: dict[str, str],
                     extra_columns: dict[str, str] | None = None,
                     zero_semantic: bool = False,
                     actual_start_letter: str | None = None) -> tuple[list[str], list[dict], list[str]]:
    """读 sheet 数据。返回 (字段名列表, 行字典列表, 缺失列)。"""
    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        if sheet not in wb.sheetnames:
            raise ImportError_(f"缺少 Sheet: {sheet}")
        ws = wb[sheet]
        headers = read_header(ws, header_row)
        field_idx = _build_field_index(headers, columns)
        # 实际月列按列位置兜底：AG 起连续列，表头名与计划月区重复（202501 出现两次），
        # nth 消歧会错位到计划区；直接按列号 33.. 定位（列位是布局契约，非表头名）。
        if actual_start_letter:
            from openpyxl.utils import column_index_from_string
            start = column_index_from_string(actual_start_letter)  # 1-based
            for L in list(columns):
                if len(L) == 2 and column_index_from_string(L) >= start and columns[L]:
                    field_idx[L] = column_index_from_string(L)
        # 首列分类兜底：202605 预算执行表 A 列表头为空（06 月起才写"分类"），
        # 导致 A 列（分类=新签/递延）按表头名匹配失败 → category 全空。
        # A 列是数据源首列、内容恒为新签/递延，表头缺失时按列位置 1 兜底。
        if "A" not in field_idx and columns.get("A") and headers and not normalize_header(headers[0]):
            field_idx["A"] = 1
        all_fields = list(columns.keys())
        if extra_columns:
            for field, header in extra_columns.items():
                idx = HeaderMapper(headers).index(header)
                if idx is not None:
                    field_idx[field] = idx
                    all_fields.append(field)
        missing = [c for c in columns if c not in field_idx]
        rows: list[dict] = []
        for r in ws.iter_rows(min_row=DATA_START_ROW, values_only=True):
            if all(v in (None, "") for v in r):
                continue
            rows.append(_row_to_dict(r, field_idx, zero_semantic))
        return all_fields, rows, missing
    finally:
        wb.close()


def _read_budget_rows(path: Path) -> tuple[list[str], list[dict], list[str], str]:
    """读预算执行表，自动探测结构。

    返回 (字段名列表, 行字典列表, 缺失列, 结构标签)。
    """
    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        if SHEET_BUDGET not in wb.sheetnames:
            raise ImportError_(f"缺少 Sheet: {SHEET_BUDGET}")
        ws = wb[SHEET_BUDGET]
        headers = read_header(ws, HEADER_ROW_BUDGET)
        layout = _detect_budget_layout(headers)

        if layout == "202606":
            # 投影读取：先按 202606 93 列取数，再投影为规范字母
            src_idx = _build_field_index(headers, BUDGET_COLUMNS_202606)
            # 202606 底稿/投影源：BUDGET_COLUMNS_202606 是 {字母: 中文表头}，
            # src_idx 已按表头名解析出 202606 字母 → 列索引
            rows: list[dict] = []
            for r in ws.iter_rows(min_row=DATA_START_ROW, values_only=True):
                if all(v in (None, "") for v in r):
                    continue
                rows.append(_project_202606_row({}, src_idx, r))
            fields = list(BUDGET_CANONICAL_FROM_202606.keys()) + \
                     list(BUDGET_EXTRA_FROM_202606.keys()) + \
                     ["AM", "AN", "AO"]
            # 真正缺失的 202606 源列（表头名未命中）
            missing = [f for f in BUDGET_COLUMNS_202606 if f not in src_idx]
            return fields, rows, missing, layout

        # 2025：年度参数化动态列（A=合同类型、J=截止20241231已确收、计划/实际月 2025xx）
        if layout == "2025":
            dyn_cols, n_actual = _build_dynamic_budget_columns(headers, year=2025)
            fields, rows, missing = _read_sheet_rows(
                Path(path), SHEET_BUDGET, HEADER_ROW_BUDGET,
                dyn_cols, extra_columns=COMPUTED_HEADERS,
                zero_semantic=True,
                actual_start_letter="AG",
            )
            return fields, rows, missing, layout

        # 202609：45 列 + 计算列 AT–AX（若存在）。
        # 动态列映射：实际月列随版本演进（202605 到 AG..AK，202610 到 AP），
        # 累计列 202601-N 的 N 也随版本变化，固定 BUDGET_COLUMNS 会丢列/错位。
        dyn_cols, n_actual = _build_dynamic_budget_columns(headers, year=2026)
        fields, rows, missing = _read_sheet_rows(
            Path(path), SHEET_BUDGET, HEADER_ROW_BUDGET,
            dyn_cols, extra_columns=COMPUTED_HEADERS,
            zero_semantic=True,
            actual_start_letter="AG",
        )
        # 动态列缺失判定：实际月列 AG.. 缺失才报（静态基础列缺失仅提示）
        return fields, rows, missing, layout
    finally:
        wb.close()


def _read_ledger_sheet(path: Path, sheet: str,
                       config: dict) -> tuple[list[str], list[dict]]:
    """台账冻结 sheet 原样导入（表头 + 数据行）。"""
    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        if sheet not in wb.sheetnames:
            return [], []
        ws = wb[sheet]
        header_row = config["header_row"]
        data_start = config["data_start"]
        headers: list[str] = []
        for row in ws.iter_rows(min_row=header_row, max_row=header_row,
                                values_only=True):
            headers = [str(v) if v is not None else "" for v in row]
        rows: list[dict] = []
        for r in ws.iter_rows(min_row=data_start, values_only=True):
            if all(v in (None, "") for v in r):
                continue
            rows.append({str(i): v for i, v in enumerate(r)})
        return headers, rows
    finally:
        wb.close()


class RevenueAnalysisImporter:
    """统一确收分析导入器：xlsx → rr_sheet_row 宽表。"""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path: Path = Path(db_path) if db_path else _db.DB_PATH
        # 幂等建表：独立使用（测试/临时库）也保证 rr_* schema 存在
        _db.init_db(self.db_path)

    def import_budget_exec(self, excel_path: Path, period: str) -> dict:
        """导入「预算执行表」（自动探测 202606/202609 结构）。"""
        fields, rows, missing, layout = _read_budget_rows(Path(excel_path))
        conn = _db.get_connection(self.db_path)
        try:
            n = _db.save_sheet_rows(conn, period, SHEET_BUDGET, fields, rows,
                                    prefix=PREFIX, overwrite=True)
            conn.commit()
        finally:
            conn.close()
        return {
            "sheet": SHEET_BUDGET, "period": period,
            "rows": n, "missing_columns": missing,
            "layout": layout,
            "zero_semantic_columns": list(ZERO_SEMANTIC_COLUMNS),
        }

    def import_plan_draft(self, excel_path: Path, period: str,
                         required: bool = True) -> dict:
        """导入「计划确收底稿」（自动探测 202606 45 列 / 202609 52 列 / 2025 43 列）。

        2025 版式 sheet 名逐版演进：202506「计划验收导入-递延」、202507「计划验收导入底稿」、
        202508+「计划确收底稿」；表头与 2026 同构（D=合同编号-去虚拟、AP=截止20241231已确收、
        AQ=2025年及以后计划确收），列位一致，仅年度字样漂移。
        """
        wb = load_workbook(excel_path, data_only=True, read_only=True)
        try:
            import re as _re
            # 2025 sheet 名变体
            sheet = SHEET_DRAFT
            if SHEET_DRAFT not in wb.sheetnames:
                for cand in ("计划验收导入-递延", "计划验收导入底稿"):
                    if cand in wb.sheetnames:
                        sheet = cand
                        break
                else:
                    if required:
                        raise ImportError_(f"缺少 Sheet: {SHEET_DRAFT}")
                    # 2025 早期版式（202503–202505）无底稿 sheet：容错跳过，
                    # 返回 0 行（不抛异常，避免整条 wide 链路回退 fallback_legacy
                    # 污染 2026 主表）。2026 版式必须含底稿，仍强校验。
                    return {"sheet": SHEET_DRAFT, "period": period, "rows": 0,
                            "missing_columns": [], "layout": "2025",
                            "skipped_no_sheet": True}
            ws = wb[sheet]
            headers = read_header(ws, HEADER_ROW_DRAFT)
            # 2025 版式判定（底稿无月度列，靠 sheet 名变体 + 表头年度字样）：
            #   202506「计划验收导入-递延」/ 202507「计划验收导入底稿」，
            #   表头含「截止20241231已确收」/「2025年及以后计划确收」
            is_2025 = (sheet != SHEET_DRAFT) or any(
                "2024" in str(x) or "2025年" in str(x) for x in headers if x)
            if is_2025:
                # 2025 底稿列映射：复用 2026 底稿字母位，仅年度字样列替换；
                # D=合同编号-去虚拟（2025 特有，2026 的 D=合同编号），
                # F=合同编号（2025 第二个"合同编号"）
                columns = dict(DRAFT_COLUMNS)
                columns["D"] = "合同编号-去虚拟"
                columns["F"] = "合同编号"
                columns["AP"] = "截止20241231已确收"
                columns["AQ"] = "2025年及以后计划确收"
                # 2025 底稿无 AR/AS（计划-消失金额/消失原因）→ 允许缺失
                layout = "2025"
            else:
                from .config import _DRAFT_HITS_202606, _DRAFT_HITS_202609
                h = {x.strip() for x in headers if x}
                hit6 = len(h & _DRAFT_HITS_202606)
                hit9 = len(h & _DRAFT_HITS_202609)
                columns = DRAFT_COLUMNS_202606 if hit6 >= hit9 else DRAFT_COLUMNS
                layout = "202606" if hit6 >= hit9 else "202609"
        finally:
            wb.close()
        fields, rows, missing = _read_sheet_rows(
            Path(excel_path), sheet, HEADER_ROW_DRAFT, columns,
        )
        conn = _db.get_connection(self.db_path)
        try:
            # 落库 sheet 名规范化为 SHEET_DRAFT（源 sheet 变体：计划验收导入-递延/底稿
            # 语义同为「计划确收底稿」，engine 按 SHEET_DRAFT 查询才不漏检）
            n = _db.save_sheet_rows(conn, period, SHEET_DRAFT, fields, rows,
                                    prefix=PREFIX, overwrite=True)
            conn.commit()
        finally:
            conn.close()
        return {
            "sheet": SHEET_DRAFT, "period": period,
            "rows": n, "missing_columns": missing,
            "layout": layout,
        }

    def import_ledgers(self, excel_path: Path, period: str) -> dict:
        """导入台账备查 sheet（月度汇总记录/履约汇总记录）。

        口径（owner 2026-12-12 拍板，财务报表逻辑层）：
        台账两页是「差异分析」工具的临时产物，并非财务正式月报必含的冻结
        快照（财务月报只有 汇总/预算执行表/计划确收底稿/Sheet2 四页）。故定位为
        **可选备查**：有则原样导入，无则不算缺数、不阻断、不告警为缺陷。
        关键保护：缺页时绝不写空、不覆盖该期已存在的台账（2026-12-10 reload
        曾用无台账导出件把台账静默覆盖成 0 行，本逻辑已杜绝）。
        missing_sheets 仅作「该源文件是否附带台账」的可观测信息返回。
        """
        conn = _db.get_connection(self.db_path)
        counts: dict[str, int] = {}
        missing_sheets: list[str] = []
        try:
            for sheet, cfg in LEDGER_SHEETS.items():
                headers, rows = _read_ledger_sheet(Path(excel_path), sheet, cfg)
                if rows:
                    n = _db.save_sheet_rows(conn, period, sheet, headers,
                                            rows, prefix=PREFIX, overwrite=True)
                    counts[sheet] = n
                else:
                    # 可选备查页缺失：正常情况（财务月报本不含），不写库、
                    # 不覆盖已有台账，仅记录以便上层观察本文件是否附带台账。
                    counts[sheet] = 0
                    missing_sheets.append(sheet)
            conn.commit()
        finally:
            conn.close()
        return {
            "period": period,
            "ledgers": counts,
            "ledgers_optional": True,
            "missing_sheets": missing_sheets,
            "ledgers_present": not missing_sheets,
            "source_path": str(excel_path),
        }

    def import_all(self, excel_path: Path, period: str) -> dict:
        """导入全部核心 Sheet（预算执行表 + 底稿 + 台账冻结）。"""
        budget = self.import_budget_exec(excel_path, period)
        draft = self.import_plan_draft(excel_path, period)
        ledgers = self.import_ledgers(excel_path, period)
        return {
            "period": period,
            "source_path": str(excel_path),
            "sheets": {
                SHEET_BUDGET: budget["rows"],
                SHEET_DRAFT: draft["rows"],
            },
            "total_rows": budget["rows"] + draft["rows"],
            "layout": {
                SHEET_BUDGET: budget["layout"],
                SHEET_DRAFT: draft["layout"],
            },
            "ledgers": ledgers["ledgers"],
            "missing": {
                SHEET_BUDGET: budget["missing_columns"],
                SHEET_DRAFT: draft["missing_columns"],
            },
            "zero_semantic_columns": budget["zero_semantic_columns"],
        }
