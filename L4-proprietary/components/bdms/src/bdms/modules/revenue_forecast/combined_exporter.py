# -*- coding: utf-8 -*-
"""合并确认收入预算 Excel 导出（DESIGN §11.6 v1.5，2026-12-23）。

把 2026.11 财报（source='report'）+ 当前 ONES 数据（source='ones_supplement'）
合并为第一版确认收入预算，4 个 sheet：
  1. 汇总            report / ones_supplement / 合并 三口径
  2. 动态逐月合并    12 月 DUE + pipeline + 合计
  3. ONES补充明细    524 行（含月份/方法/置信/依据/人工标记）
  4. 人工与红冲清单  IN_PIPELINE / PENDING_REVERSE / 低置信占位

全部数字实时从 repository 聚合，不重算规则、不读财报。金额单位元，附万元。
字体用微软雅黑/宋体（PPT/Excel 通用，已安装）。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

from bdms.core.paths import DB_PATH

from .repository import (
    ForecastRepository,
    MONTH_KEYS,
    BASIS_LOCKED,
)
from bdms.modules.base import BaseExporter, ExportError

WAN = 10000.0

SUP_COLUMNS = [
    ("contract_no", "合同编号", 18),
    ("product_code", "产品/服务编码", 22),
    ("revenue_method", "收入确认方法", 14),
    ("dyn_category", "动态分类", 14),
    ("dyn_month", "确认月份", 10),
    ("dyn_counted", "金额(元)", 16),
    ("confidence", "置信度", 9),
    ("basis", "判定依据", 40),
    ("human_review", "人工标记", 24),
]
REVIEW_COLUMNS = [
    ("dyn_category", "占位/红冲分类", 16),
    ("contract_no", "合同编号", 18),
    ("product_code", "产品/服务编码", 22),
    ("revenue_method", "收入确认方法", 14),
    ("dyn_counted", "金额(元)", 16),
    ("confidence", "置信度", 9),
    ("human_review", "人工标记", 30),
]


class CombinedBudgetExporter:
    """合并确认收入预算导出器（report + ones_supplement）。"""

    module_name = "revenue_forecast"

    def __init__(self, db_path_or_repo: Union[ForecastRepository, str, Path, None] = None):
        if isinstance(db_path_or_repo, ForecastRepository):
            self._repo = db_path_or_repo
            self._owns_repo = False
        else:
            self._repo = ForecastRepository(
                db_path_or_repo if db_path_or_repo is not None else DB_PATH)
            self._owns_repo = True

    def export(self, period: str, out_path: Optional[Union[str, Path]] = None) -> Path:
        try:
            from openpyxl import Workbook

            repo = self._repo
            ov = repo.get_combined_overview(period)
            if ov is None:
                raise ValueError(f"账期 {period} 不存在，请先上传财报")
            monthly = repo.get_combined_dynamic_monthly(period)
            locked_m = repo.get_monthly(period, BASIS_LOCKED)
            sup_lines = self._fetch_supplement_lines(repo, period)
            review_lines = [l for l in sup_lines
                            if l.get("dyn_category") != "DUE_2026"]

            wb = Workbook()
            if wb.active:
                wb.remove(wb.active)
            self._write_summary(wb, ov, monthly, locked_m)
            self._write_fivepart(wb, period)
            self._write_monthly(wb, monthly)
            self._write_supplement(wb, sup_lines)
            self._write_review(wb, review_lines)

            if out_path:
                target = Path(out_path)
            else:
                from bdms.core.paths import output_path
                target = output_path(f"确认收入预算_{period}_财报+ONES_v1.xlsx")
            target.parent.mkdir(parents=True, exist_ok=True)
            wb.save(target)
            return target
        except ExportError:
            raise
        except Exception as e:
            raise ExportError(
                f"合并预算导出失败: {e}", details={"period": period}) from e
        finally:
            if self._owns_repo:
                self._repo.close()

    # ─── Sheet 0：五段式汇总（owner 2026-12-24 确认口径）───
    def _write_fivepart(self, wb, period: str):
        from openpyxl.styles import Font
        from bdms.modules.revenue_forecast.fivepart import (
            FIVEPART_ORDER, FIVEPART_KEYS, FIVEPART_META, aggregate_fivepart,
            apply_financial_calibration,
        )
        ws = wb.create_sheet("五段式汇总")
        rows_all = self._repo.all_lines_for_fivepart(period)
        segs = aggregate_fivepart(rows_all)
        p_row = self._repo.get_period(period)
        # ①②③ 统一财报校准（金额元）：①AD列权威分组 / ②净额(剩余义务法) / ③叠加财报AR终止消失
        apply_financial_calibration(
            self._repo.conn, segs, period,
            actual_ytd=p_row.get("actual_ytd") if p_row else None,
        )

        def src_logic(key):
            m = FIVEPART_META.get(key, {})
            return (f"{m.get('source_name','-')}（原始单位:{m.get('source_unit','-')}）",
                    m.get("logic", "-"))
        from bdms.modules.revenue_forecast.fivepart import FIVEPART_META
        ws.cell(1, 1, f"确认收入预算 · 五段式汇总（账期 {period}｜金额基准：元；展示：万元）")
        ws.cell(1, 1).font = Font(name="微软雅黑", size=13, bold=True)
        for c, h in enumerate(["段", "新签(万元)", "递延(万元)", "合计(万元)",
                               "原始单位", "数据来源", "数据逻辑"], 1):
            self._hdr(ws, 3, c, h)
        r = 4
        for key in FIVEPART_KEYS:
            name = FIVEPART_ORDER[FIVEPART_KEYS.index(key)]
            seg = segs[key]
            src, logic = src_logic(key)
            unit = FIVEPART_META.get(key, {}).get("source_unit", "元")
            ws.cell(r, 1, name)
            ws.cell(r, 2, round(seg["by_group"]["新签"] / WAN, 2))
            ws.cell(r, 3, round(seg["by_group"]["递延"] / WAN, 2))
            ws.cell(r, 4, round(seg["total"] / WAN, 2))
            ws.cell(r, 5, unit)
            ws.cell(r, 6, src)
            ws.cell(r, 7, logic)
            for c in range(1, 8):
                self._body(ws, r, c, num=c in (2, 3, 4))
            r += 1
        total = sum(segs[k]["total"] for k in FIVEPART_KEYS)
        ws.cell(r, 1, "确认收入预算合计")
        ws.cell(r, 4, round(total / WAN, 2))
        ws.cell(r, 7, "①+②+③+④+⑤（元基准相加后折万元），守恒")
        for c in range(1, 8):
            self._body(ws, r, c, num=c in (2, 3, 4))
        for col, w in zip("ABCDEFG", (24, 13, 13, 13, 10, 30, 40)):
            ws.column_dimensions[col].width = w

    # ─── Sheet 1：汇总 ───
    def _write_summary(self, wb, ov, monthly, locked_m):
        from openpyxl.styles import Font
        ws = wb.create_sheet("汇总")
        year = ov.get("forecast_year")
        ws.cell(1, 1, f"{year}年确认收入预算（账期 {ov['period']}｜财报2026.11 + 当前ONES）")
        ws.cell(1, 1).font = Font(name="微软雅黑", size=13, bold=True)

        adj = ov.get("adjust") or {}
        cadj = ov.get("combined_adjusted") or {}
        headers = ["项目", "财报(report)", "ONES补充", "ONES调整", "合并", "调整后合并", "单位"]
        for c, h in enumerate(headers, 1):
            self._hdr(ws, 3, c, h)
        rep, sup, comb = ov["report"], ov["supplement"], ov["combined"]
        rows = [
            ("动态确收 DUE_2026", rep["dynamic_due"], sup["due"],
             adj.get("due", 0.0), comb["dynamic_due"], cadj.get("dynamic_due", 0.0), "元"),
            ("pipeline/占位（含红冲）", rep["pipeline"], sup["placeholder"],
             adj.get("moved_pipeline", 0.0) + adj.get("canceled", 0.0),
             comb["pipeline"], cadj.get("pipeline", 0.0), "元"),
            ("动态口径合计", rep["dynamic_total"],
             sup["due"] + sup["placeholder"],
             (adj.get("due", 0.0) + adj.get("moved_pipeline", 0.0)
              + adj.get("canceled", 0.0)),
             comb["dynamic_total"], cadj.get("dynamic_total", 0.0), "元"),
            ("锁定口径（仅财报）", rep["locked"], None, None, rep["locked"], None, "元"),
            ("实际累计 YTD（仅财报）", rep["actual"], None, None, rep["actual"], None, "元"),
        ]
        r = 4
        for name, a, b, adjv, cc, cv, unit in rows:
            ws.cell(r, 1, name)
            ws.cell(r, 2, round(float(a or 0), 2))
            ws.cell(r, 3, "" if b is None else round(float(b or 0), 2))
            ws.cell(r, 4, "" if adjv is None else round(float(adjv or 0), 2))
            ws.cell(r, 5, round(float(cc or 0), 2))
            ws.cell(r, 6, "" if cv is None else round(float(cv or 0), 2))
            ws.cell(r, 7, unit)
            for c in range(1, 8):
                self._body(ws, r, c, num=c in (2, 3, 4, 5, 6))
            r += 1
        # 万元对照
        r += 1
        ws.cell(r, 1, "（万元口径）").font = Font(name="微软雅黑", size=10, bold=True)
        r += 1
        for c, h in enumerate(["项目", "财报", "ONES补充", "ONES调整", "合并", "调整后合并"], 1):
            self._hdr(ws, r, c, h)
        r += 1
        for name, a, b, adjv, cc, cv, _u in rows[:3]:
            ws.cell(r, 1, name)
            ws.cell(r, 2, round(float(a or 0) / WAN, 2))
            ws.cell(r, 3, "" if b is None else round(float(b or 0) / WAN, 2))
            ws.cell(r, 4, "" if adjv is None else round(float(adjv or 0) / WAN, 2))
            ws.cell(r, 5, round(float(cc or 0) / WAN, 2))
            ws.cell(r, 6, "" if cv is None else round(float(cv or 0) / WAN, 2))
            for c in range(1, 7):
                self._body(ws, r, c, num=c in (2, 3, 4, 5, 6))
            r += 1
        # 说明
        r += 1
        notes = [
            f"ONES补充明细 {sup['line_count']} 行（确认 DUE + 占位/红冲），与财报合同零重叠，纯增量。",
            "ONES补充：财报未覆盖的合同/义务（新签 ONES 盲区）；财报已覆盖合同以财报为准。",
            "pipeline/占位：无明确2026确认日期（2027起服务）或跨年终止协议待红冲，金额已单列。",
            "ZZ 跨年红冲 5 键：2026 无冲减月份，实际红冲需财务在对应历史期间处理。",
            (f"ONES调整（v1.7）：按 BI-履约ID/合同号匹配 ONES 全量 {adj.get('line_count', 0)} 行；"
             f"按「预估交付完成日期」「异常/变更备注」调整预计可确收金额，财报原行不动。"
             f"调整后合并 DUE {cadj.get('dynamic_due', 0):,.0f} 元。"),
        ]
        for n in notes:
            ws.cell(r, 1, "· " + n).font = Font(name="微软雅黑", size=9)
            r += 1
        for col, w in zip("ABCDE", (28, 18, 16, 18, 8)):
            ws.column_dimensions[col].width = w

    # ─── Sheet 2：动态逐月合并（合并 / 调整后 双口径）───
    def _write_monthly(self, wb, monthly):
        ws = wb.create_sheet("动态逐月合并")
        adj_months = monthly.get("adjusted_months") or monthly.get("months", {})
        has_adjust = "adjusted_months" in monthly
        headers = ["月份/桶", "合并动态金额(元)", "金额(万元)"]
        if has_adjust:
            headers += ["调整后金额(元)", "调整后(万元)"]
        headers += ["说明"]
        for c, h in enumerate(headers, 1):
            self._hdr(ws, 1, c, h)
        r = 2
        due_sum = 0.0
        adj_due_sum = 0.0
        for mk in MONTH_KEYS:
            amt = float(monthly["months"].get(mk, 0.0))
            aamt = float(adj_months.get(mk, 0.0))
            due_sum += amt
            adj_due_sum += aamt
            ws.cell(r, 1, f"{int(mk)}月")
            ws.cell(r, 2, round(amt, 2))
            ws.cell(r, 3, round(amt / WAN, 4))
            if has_adjust:
                ws.cell(r, 4, round(aamt, 2))
                ws.cell(r, 5, round(aamt / WAN, 4))
            ws.cell(r, 6 if has_adjust else 4,
                    "财报DUE+ONES补充DUE" + ("；调整后含 ONES 日期/备注覆盖" if has_adjust else ""))
            ncol = 6 if has_adjust else 4
            for c in range(1, ncol + 1):
                self._body(ws, r, c, num=c in (2, 3, 4, 5))
            r += 1
        pipe = float(monthly["pipeline"])
        apipe = float(monthly.get("adjusted_pipeline", pipe)) if has_adjust else pipe
        for label, val, aval, note, anote in (
            ("pipeline", pipe, apipe,
             "财报pipeline + ONES占位/红冲",
             "再加 ONES 跨年移出/取消"),
            ("合计", due_sum + pipe, adj_due_sum + apipe,
             "动态口径总额（守恒）", "调整后动态总额（守恒）"),
        ):
            ws.cell(r, 1, label)
            ws.cell(r, 2, round(val, 2))
            ws.cell(r, 3, round(val / WAN, 4))
            if has_adjust:
                ws.cell(r, 4, round(aval, 2))
                ws.cell(r, 5, round(aval / WAN, 4))
            ws.cell(r, 6 if has_adjust else 4, note if not has_adjust else f"{note}；{anote}")
            ncol = 6 if has_adjust else 4
            for c in range(1, ncol + 1):
                self._body(ws, r, c, num=c in (2, 3, 4, 5), bold=True)
            r += 1
        widths = (12, 20, 14, 20, 14, 40) if has_adjust else (12, 20, 14, 34)
        for col, w in zip("ABCDEF", widths):
            ws.column_dimensions[col].width = w
        ws.freeze_panes = "A2"

    # ─── Sheet 3：ONES补充明细 ───
    def _write_supplement(self, wb, lines):
        ws = wb.create_sheet("ONES补充明细")
        for c, (_, h, _w) in enumerate(SUP_COLUMNS, 1):
            self._hdr(ws, 1, c, h)
        for ri, line in enumerate(lines, 2):
            for c, (key, _h, _w) in enumerate(SUP_COLUMNS, 1):
                v = line.get(key, "")
                if key == "dyn_month" and v is not None:
                    v = f"{int(v)}月"
                cell = ws.cell(ri, c, v)
                self._cell_body(cell, num=(key == "dyn_counted"))
        ws.freeze_panes = "A2"
        last_col = SUP_COLUMNS[-1]
        ws.auto_filter.ref = f"A1:{chr(64+len(SUP_COLUMNS))}1"
        for c, (_k, _h, w) in enumerate(SUP_COLUMNS, 1):
            ws.column_dimensions[chr(64+c)].width = w

    # ─── Sheet 4：人工与红冲 ───
    def _write_review(self, wb, lines):
        ws = wb.create_sheet("人工与红冲清单")
        ws.cell(1, 1, "ONES补充：需人工跟踪 / 跨年红冲 / 低置信占位（不计入2026 DUE）")
        from openpyxl.styles import Font
        ws.cell(1, 1).font = Font(name="微软雅黑", size=11, bold=True)
        hr = 3
        for c, (_, h, _w) in enumerate(REVIEW_COLUMNS, 1):
            self._hdr(ws, hr, c, h)
        ri = hr + 1
        for line in lines:
            for c, (key, _h, _w) in enumerate(REVIEW_COLUMNS, 1):
                v = line.get(key, "")
                cell = ws.cell(ri, c, v)
                self._cell_body(cell, num=(key == "dyn_counted"))
            ri += 1
        ws.freeze_panes = f"A{hr+1}"
        for c, (_k, _h, w) in enumerate(REVIEW_COLUMNS, 1):
            ws.column_dimensions[chr(64+c)].width = w

    # ─── 数据 ───
    @staticmethod
    def _fetch_supplement_lines(repo: ForecastRepository, period: str,
                                page_size: int = 5000) -> list[dict]:
        """拉取 supplement 全部行（source 过滤；query_lines 默认含两源，故直接查）。"""
        conn = repo.conn
        rows = conn.execute(
            """
            SELECT contract_no, product_code, revenue_method, dyn_category,
                   dyn_month, dyn_counted, confidence, basis, human_review
            FROM forecast_line
            WHERE period=? AND source='ones_supplement'
            ORDER BY (dyn_category='DUE_2026') DESC, contract_no, dyn_month
            """,
            (period,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ─── 样式 ───
    def _hdr(self, ws, r, c, val):
        cell = ws.cell(r, c, val)
        BaseExporter.apply_header_style(cell)

    def _body(self, ws, r, c, num=False, bold=False):
        self._cell_body(ws.cell(r, c), num=num, bold=bold)

    @staticmethod
    def _cell_body(cell, num=False, bold=False):
        from openpyxl.styles import Font
        BaseExporter.apply_body_style(
            cell, BaseExporter.NUMBER_FORMAT_FLOAT if num else None)
        if bold:
            f = cell.font
            cell.font = Font(name=f.name or "微软雅黑", size=f.size or 10, bold=True)
