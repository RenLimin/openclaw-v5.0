# -*- coding: utf-8 -*-
"""supplement 生产化持久化 + 合并预算视图测试（2026-12-23 v1.5）。

验收：
  - save_supplement_result 只删/写 source='ones_supplement'，report 行零影响；
  - 重跑幂等（行数/金额不翻倍）；
  - 一条义务拆多月（UNIQUE 含 dyn_month）不撞约束；
  - 合并动态逐月 = report dynamic_due + supplement DUE_2026；
  - 合并 pipeline = report pipeline + supplement 占位（IN_PIPELINE/PENDING_REVERSE）。
"""
from __future__ import annotations

import pytest

from bdms.modules.revenue_forecast.ones_supplement import SupplementLine
from bdms.modules.revenue_forecast.repository import (
    ForecastRepository, BASIS_LOCKED, BASIS_DYNAMIC_DUE, BASIS_PIPELINE,
)
from bdms.modules.revenue_forecast.report_parser import ObligationRow
from bdms.modules.revenue_forecast.engine import forecast, DUE_2026, IN_PIPELINE


def _sline(ob, month, amount, cat="DUE_2026", contract="SUP1", product="P1",
           method="时段法", hr=None):
    return SupplementLine(
        period="202611", obligation_id=ob, bi_obligation_id=ob,
        contract_no=contract, contract_name="补充合同", product_code=product,
        category_group="新签", revenue_method=method, dyn_category=cat,
        dyn_month=month, amount=amount, confidence="high", basis="test",
        human_review=hr)


def _report_row(ob, contract, counted, month):
    return ObligationRow(
        obligation_id=ob, budget_id="B", contract_no=contract,
        contract_name="财报合同", customer="c", end_user="u",
        revenue_method="时点法", category_group="新签",
        locked_year=counted, locked_monthly=tuple([0.0]*12), actual_ytd=0.0,
        raw_due=f"2026年{month}月", due_date=f"2026-{month:02d}-01",
        dyn_category=DUE_2026, amount_future=counted, dyn_month=month,
        dyn_in_plan=True, dyn_counted=counted)


@pytest.fixture()
def repo():
    r = ForecastRepository(":memory:")
    r.ensure_schema()
    yield r
    r.close()


def test_schema_has_extended_cols(repo):
    cols = {r[1] for r in repo.conn.execute("PRAGMA table_info(forecast_line)")}
    for c in ("source", "product_code", "dyn_month", "confidence",
              "human_review", "bi_obligation_id"):
        assert c in cols


def test_save_supplement_is_source_scoped_and_idempotent(repo):
    # 先存一条 report 行
    rows = [_report_row("ROB1", "RC1", 5000.0, 6)]
    result = forecast(rows, period="202611", forecast_year=2026)
    repo.save_result("202611", rows, result, source_file="r.xlsx")

    lines = [_sline("#100", 6, 1000.0), _sline("#100", 7, 2000.0),
             _sline("#101", 12, 3000.0)]
    repo.save_supplement_result("202611", lines)
    repo.save_supplement_result("202611", lines)  # 重跑幂等

    # report 行仍在，未被误删
    n_report = repo.conn.execute(
        "SELECT COUNT(*) FROM forecast_line WHERE source='report'").fetchone()[0]
    assert n_report == 1
    n_sup = repo.conn.execute(
        "SELECT COUNT(*) FROM forecast_line WHERE source='ones_supplement'").fetchone()[0]
    assert n_sup == 3
    total = repo.conn.execute(
        "SELECT COALESCE(SUM(dyn_counted),0) FROM forecast_line "
        "WHERE source='ones_supplement'").fetchone()[0]
    assert total == pytest.approx(6000.0)


def test_combined_monthly_adds_report_and_supplement(repo):
    rows = [_report_row("ROB1", "RC1", 5000.0, 6),
            _report_row("ROB2", "RC2", 7000.0, 12)]
    result = forecast(rows, period="202611", forecast_year=2026)
    repo.save_result("202611", rows, result, source_file="r.xlsx")
    # supplement: 6月 1000、12月 4000；占位 pipeline 800 + 红冲 -200
    sup = [_sline("#1", 6, 1000.0), _sline("#2", 12, 4000.0),
           _sline("#3", None, 800.0, cat="IN_PIPELINE", hr="future_period"),
           _sline("#4", None, -200.0, cat="PENDING_REVERSE",
                  hr="zz_negative_outside_forecast_year")]
    repo.save_supplement_result("202611", sup)

    comb = repo.get_combined_dynamic_monthly("202611")
    # 6月 = 5000(report) + 1000(sup)
    assert comb["months"]["06"] == pytest.approx(6000.0)
    # 12月 = 7000 + 4000
    assert comb["months"]["12"] == pytest.approx(11000.0)
    # pipeline = report 0 + (800-200)=600
    assert comb["pipeline"] == pytest.approx(600.0)
    assert comb["supplement_due_total"] == pytest.approx(5000.0)


def test_combined_overview_split_sources(repo):
    rows = [_report_row("ROB1", "RC1", 5000.0, 6)]
    result = forecast(rows, period="202611", forecast_year=2026)
    repo.save_result("202611", rows, result, source_file="r.xlsx")
    repo.save_supplement_result("202611", [_sline("#1", 6, 1000.0)])
    ov = repo.get_combined_overview("202611")
    assert ov["supplement"]["due"] == pytest.approx(1000.0)
    assert ov["combined"]["dynamic_due"] == pytest.approx(6000.0)
    assert ov["report"]["dynamic_due"] == pytest.approx(5000.0)


# ───────── 财报合同级方法聚合（B 组优先级1）─────────

def test_contract_revenue_methods_uniform_and_mixed(repo):
    # 手工插 report 行（绕过 parser，直接验证聚合逻辑）
    def ins(ob, contract, method):
        repo.conn.execute(
            """INSERT INTO forecast_line
               (period,obligation_id,contract_no,category_group,revenue_method,
                locked_year,actual_ytd,dyn_category,amount_future,dyn_in_plan,
                dyn_counted,source,dyn_month)
               VALUES ('202611',?,?, '新签',?, 0,0,'X',0,0,0,'report',?)""",
            (ob, contract, method, 6))
    # 合同 A：两行全时段（含「时段法、时段法」）→ 时段法
    ins("a1", "HT-A", "时段法")
    ins("a2", "HT-A", "时段法、时段法")
    # 合同 B：两行全时点 → 时点法
    ins("b1", "HT-B", "时点法")
    ins("b2", "HT-B", "时点法、时点法")
    # 合同 C：混合 → None（不覆盖，交 ONES 判）
    ins("c1", "HT-C", "时段法")
    ins("c2", "HT-C", "时点法")
    repo.conn.commit()
    m = repo.contract_revenue_methods("202611")
    assert m["HT-A"] == "时段法"
    assert m["HT-B"] == "时点法"
    assert "HT-C" not in m
