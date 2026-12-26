# -*- coding: utf-8 -*-
"""合并确认收入预算 Excel 导出测试（DESIGN §11.6 v1.5）。

用 :memory: 造 report + supplement 数据，导出后用 openpyxl 读回校验：
  - 4 个 sheet 齐全；
  - 汇总含 report/supplement/合并 三口径且数值与 repository 一致；
  - 动态逐月 12 月 + pipeline + 合计；
  - supplement 明细行落库（含方法/置信/人工标记）。
"""
from __future__ import annotations

from openpyxl import load_workbook

from bdms.modules.revenue_forecast.combined_exporter import CombinedBudgetExporter
from bdms.modules.revenue_forecast.ones_supplement import SupplementLine
from bdms.modules.revenue_forecast.report_parser import ObligationRow
from bdms.modules.revenue_forecast.engine import forecast, DUE_2026
from bdms.modules.revenue_forecast.repository import ForecastRepository


def _rr(ob, contract, counted, month):
    return ObligationRow(
        obligation_id=ob, budget_id="B", contract_no=contract,
        contract_name="财报合同", customer="c", end_user="u",
        revenue_method="时点法", category_group="新签",
        locked_year=counted, locked_monthly=tuple([0.0]*12), actual_ytd=0.0,
        raw_due=f"2026年{month}月", due_date=f"2026-{month:02d}-01",
        dyn_category=DUE_2026, amount_future=counted, dyn_month=month,
        dyn_in_plan=True, dyn_counted=counted)


def _sl(ob, month, amount, cat="DUE_2026", hr=None, method="时段法",
        contract="SUP1", product="P1"):
    return SupplementLine(
        period="202611", obligation_id=ob, bi_obligation_id=ob,
        contract_no=contract, contract_name="补充合同", product_code=product,
        category_group="新签", revenue_method=method, dyn_category=cat,
        dyn_month=month, amount=amount, confidence="high", basis="test",
        human_review=hr)


def test_export_combined_budget(tmp_path):
    repo = ForecastRepository(":memory:")
    repo.ensure_schema()
    rows = [_rr("R1", "RC1", 5000.0, 6), _rr("R2", "RC2", 7000.0, 12)]
    repo.save_result("202611", rows, forecast(rows, period="202611", year=2026)
                     if False else forecast(rows, period="202611", forecast_year=2026),
                     source_file="r.xlsx")
    sup = [_sl("#1", 6, 1000.0), _sl("#2", 12, 4000.0, product="P2"),
           _sl("#3", None, 800.0, cat="IN_PIPELINE", hr="future_period"),
           _sl("#4", None, -200.0, cat="PENDING_REVERSE",
               hr="zz_negative_outside_forecast_year")]
    repo.save_supplement_result("202611", sup)

    out = tmp_path / "budget.xlsx"
    CombinedBudgetExporter(repo).export("202611", out)
    assert out.exists()

    wb = load_workbook(out)
    assert wb.sheetnames == ["汇总", "五段式汇总", "动态逐月合并", "ONES补充明细", "人工与红冲清单"]
    # 五段式汇总（owner 2026-12-24）：5 段 + 数据来源/逻辑 + 守恒
    w5 = wb["五段式汇总"]
    names = [w5.cell(row=i, column=1).value for i in range(4, 9)]
    assert names == ["财报已确收", "财报预计确收", "ONES调整-已确收", "ONES调整-预计确收", "预计确收新增（ONES）"]
    assert w5.cell(row=9, column=1).value == "确认收入预算合计"

    # 汇总：含 ONES调整 / 调整后合并 列（v1.7）
    wsum = wb["汇总"]
    sh = [c.value for c in wsum[3]]
    assert "ONES调整" in sh and "调整后合并" in sh

    # ONES补充明细：4 行 + 表头
    ws = wb["ONES补充明细"]
    assert ws.max_row == 5
    headers = [c.value for c in ws[1]]
    assert "收入确认方法" in headers and "置信度" in headers and "人工标记" in headers

    # 人工与红冲：2 行占位（IN_PIPELINE + PENDING_REVERSE）
    wr = wb["人工与红冲清单"]
    cats = [wr.cell(row=i, column=1).value for i in range(2, wr.max_row + 1)]
    assert "IN_PIPELINE" in cats and "PENDING_REVERSE" in cats

    # 动态逐月：6月合并 6000、12月 11000，pipeline 600
    wm = wb["动态逐月合并"]
    vals = {wm.cell(row=i, column=1).value: wm.cell(row=i, column=2).value
            for i in range(2, wm.max_row + 1)}
    assert vals["6月"] == 6000.0
    assert vals["12月"] == 11000.0
    assert vals["pipeline"] == 600.0
    assert vals["合计"] == 17600.0  # due 17000 + pipeline 600
    repo.close()
