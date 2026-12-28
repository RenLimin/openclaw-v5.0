"""ones_adjust 生产链路测试：source 隔离持久化 + overview adjust 口径 + 幂等。

铁律：调整层只写 source='ones_adjust'，不碰 report 行；幂等重跑。
"""
from __future__ import annotations

import pytest

from bdms.modules.revenue_forecast.ones_adjust import (
    AdjustLine, OnesRow, ReportLine, adjust_report,
)
from bdms.modules.revenue_forecast.repository import ForecastRepository


def _adj(obligation_id="A_01_01_001", dyn_category="DUE_2026", dyn_month=12,
         amount=100000.0, original=100000.0, reason="ONES 重排 12 月") -> AdjustLine:
    return AdjustLine(
        period="202611", obligation_id=obligation_id,
        contract_no="XSZS2601010001", contract_name="测试",
        product_code="SP-X", category_group="新签",
        revenue_method="时点法", dyn_category=dyn_category,
        dyn_month=dyn_month, amount=amount, original_amount=original,
        adjust_reason=reason, source="ones_adjust",
        confidence="med", human_review="adjust_month:12",
    )


@pytest.fixture()
def repo(tmp_path):
    db_path = tmp_path / "adjust.db"
    r = ForecastRepository(db_path)
    r.ensure_schema()
    yield r, db_path
    r.close()


def _seed_report(r, dyn_category="DUE_2026", dyn_month=11, amount=100000.0,
                 obligation_id="A_01_01_001", dyn_in_plan=1):
    """直接插一条 report 行（等价于 save_result 效果，用于调整层测试）。"""
    with r._conn:
        r._conn.execute(
            """
            INSERT INTO forecast_line
              (period, obligation_id, contract_no, contract_name, customer,
               end_user, category_group, revenue_method, locked_year, actual_ytd,
               raw_due, due_date, dyn_category, amount_future, dyn_in_plan,
               dyn_counted, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            ("202611", obligation_id, "XSZS2601010001", "测试", "客户",
             "最终用户", "新签", "时点法", amount, 0.0,
             "2026-11-30", "2026-11-30", dyn_category, amount, dyn_in_plan,
             amount, "report"),
        )
        # 补 forecast_monthly（dynamic_due + pipeline），供合并视图
        dyn_month_key = str(dyn_month).zfill(2) if dyn_month else "12"
        r._conn.execute(
            """
            INSERT OR REPLACE INTO forecast_monthly (period, basis, month, category_group, amount)
            VALUES (?,?,?,?,?)
            """,
            ("202611", "dynamic_due", dyn_month_key, "all",
             amount if dyn_category == "DUE_2026" else 0.0),
        )
        r._conn.execute(
            """
            INSERT OR REPLACE INTO forecast_monthly (period, basis, month, category_group, amount)
            VALUES (?,?,?,?,?)
            """,
            ("202611", "pipeline", "pipeline", "all",
             amount if dyn_category == "IN_PIPELINE" else 0.0),
        )
        # 补 totals 供 get_combined_overview（等价 save_result 的汇总）
        dynamic_total = amount if dyn_category == "IN_PIPELINE" else amount
        pipeline = amount if dyn_category == "IN_PIPELINE" else 0.0
        r._conn.execute(
            """
            INSERT OR REPLACE INTO forecast_totals
              (period, forecast_year, locked_total, locked_by_group_json,
               dynamic_total, dynamic_by_group_json, dynamic_pipeline, actual_ytd, gap)
            VALUES (?,?,?,?,?,?,?,?,?)
            """,
            ("202611", 2026, amount, '{"新签":%.2f}' % amount,
             dynamic_total, '{"新签":%.2f}' % amount,
             pipeline, 0.0, 0.0),
        )


def test_save_adjust_source_isolated(repo):
    r, _ = repo
    # 先落一条 report 行（模拟财报）
    _seed_report(r)
    res = r.save_adjust_result("202611", [_adj()])
    assert res["inserted"] == 1
    assert res["supplement_due_total"] == pytest.approx(100000.0)
    # report 行仍在且金额不变
    rep = r.query_lines("202611", source="report")
    assert rep["total"] == 1
    assert rep["items"][0]["dyn_counted"] == 100000.0
    # adjust 行独立存在
    adj = r.query_lines("202611", source="ones_adjust")
    assert adj["total"] == 1


def test_save_adjust_idempotent(repo):
    r, _ = repo
    r.save_adjust_result("202611", [_adj()])
    r.save_adjust_result("202611", [_adj()])
    lines = r.query_lines("202611", source="ones_adjust")
    assert lines["total"] == 1
    assert lines["items"][0]["dyn_counted"] == 100000.0


def test_overview_adjust_cancel(repo):
    """取消归0 → combined_adjusted DUE 应减少对应金额。"""
    r, _ = repo
    _seed_report(r)
    # 取消：PENDING_REVERSE 0 元（原 100000 被红冲）
    r.save_adjust_result("202611", [_adj(dyn_category="PENDING_REVERSE",
                                         dyn_month=None, amount=0.0)])
    ov = r.get_combined_overview("202611")
    assert ov["adjust"]["line_count"] == 1
    assert ov["adjust"]["canceled"] == 0.0
    # 取消：原 100000 被覆盖移出 DUE → 调整后 DUE = 财报 DUE − 100000
    assert ov["combined_adjusted"]["dynamic_due"] == pytest.approx(
        ov["report"]["dynamic_due"] - 100000.0 + ov["supplement"]["due"])
    assert ov["combined_adjusted"]["pipeline"] == pytest.approx(
        ov["combined"]["pipeline"])


def test_overview_adjust_cross_year(repo):
    """跨年移出 → 调整后 DUE 减少、pipeline 增加。"""
    r, _ = repo
    _seed_report(r)
    r.save_adjust_result("202611", [
        _adj(dyn_category="IN_PIPELINE", dyn_month=None,
             amount=100000.0, reason="ONES 预估交付 2027-03 跨年"),
    ])
    ov = r.get_combined_overview("202611")
    assert ov["adjust"]["moved_pipeline"] == pytest.approx(100000.0)
    # 跨年移出：调整后 DUE = 财报 DUE − 移出 100000（金额移到 pipeline）
    base_due = ov["report"]["dynamic_due"]
    assert ov["combined_adjusted"]["dynamic_due"] == pytest.approx(
        base_due - 100000.0 + ov["supplement"]["due"])
    assert ov["combined_adjusted"]["pipeline"] == pytest.approx(
        ov["report"]["pipeline"] + 100000.0 + ov["supplement"]["placeholder"])


def test_adjusted_monthly_remonth(repo):
    """财报 11 月 100k，ONES 重排到 12 月 → 调整后 11 月清零、12 月 +100k，守恒。"""
    r, _ = repo
    _seed_report(r, dyn_month=11, amount=100000.0)
    # 调整行：仍 DUE_2026，新月=12，原额 100000
    r.save_adjust_result("202611", [
        _adj(dyn_category="DUE_2026", dyn_month=12,
             amount=100000.0, original=100000.0),
    ])
    m = r.get_combined_dynamic_monthly("202611")
    # 合并口径（未调整）：11 月 100000
    assert m["months"]["11"] == pytest.approx(100000.0)
    # 调整后：11 月 0，12 月 100000
    assert m["adjusted_months"]["11"] == pytest.approx(0.0)
    assert m["adjusted_months"]["12"] == pytest.approx(100000.0)
    assert m["adjusted_due_total"] == pytest.approx(m["combined_due_total"])


def test_adjusted_monthly_cross_year(repo):
    """跨年移出 100k：DUE 总额 -100k，pipeline +100k，逐月不再含该额。"""
    r, _ = repo
    _seed_report(r, dyn_month=11, amount=100000.0)
    r.save_adjust_result("202611", [
        _adj(dyn_category="IN_PIPELINE", dyn_month=None,
             amount=100000.0, original=100000.0),
    ])
    m = r.get_combined_dynamic_monthly("202611")
    assert m["adjusted_due_total"] == pytest.approx(0.0)
    assert m["adjusted_pipeline"] == pytest.approx(100000.0)
    assert m["adjusted_moved_pipeline"] == pytest.approx(100000.0)
    # 守恒：调整后 DUE + pipeline = 合并 DUE + pipeline
    assert (m["adjusted_due_total"] + m["adjusted_pipeline"]
            == pytest.approx(m["combined_due_total"] + m["pipeline"]))
