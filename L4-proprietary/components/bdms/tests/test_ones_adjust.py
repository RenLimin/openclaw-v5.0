"""ones_adjust — 数据源1调整层测试（财报为基 + ONES 微调）。

覆盖 owner 2026-12-24 需求：
  - 按 BI 履约 ID 查找 ONES 记录；
  - 按「预估交付完成日期」「履约项异常/变更备注」调整预计可确收金额；
  - 不对财报数据做任何改动（纯函数产出调整行）。
"""
from __future__ import annotations

import pytest

from bdms.modules.revenue_forecast.ones_adjust import (
    AdjustLine, OnesRow, ReportLine, adjust_report, apply_adjustment,
    match_report_ones,
)


def _rep(obligation_id="XSZS2601010001_01_01_001", contract_no="XSZS2601010001",
         dyn_category="DUE_2026", dyn_month=11, dyn_counted=100000.0,
         due_date="2026-11-30", raw_due="2026-11-30", product_code="SP-X",
         contract_name="测试合同", category_group="新签",
         revenue_method="时点法", amount_future=100000.0, dyn_in_plan=True) -> ReportLine:
    return ReportLine(
        obligation_id=obligation_id, contract_no=contract_no,
        contract_name=contract_name, product_code=product_code,
        category_group=category_group, revenue_method=revenue_method,
        dyn_category=dyn_category, dyn_month=dyn_month,
        dyn_counted=dyn_counted, raw_due=raw_due, due_date=due_date,
        amount_future=amount_future, dyn_in_plan=dyn_in_plan,
    )


def _ones(id_="#T1", bi="XSZS2601010001_01_01_001", contract_no="XSZS2601010001",
          title="【服务1/1】安全评估报告", product_code="SP-X",
          est_deliver="2026-11-30", exception_note="", status="实施中",
          est_accept="", note="", pmo_note="") -> OnesRow:
    return OnesRow(
        id=id_, bi_obligation_id=bi, contract_no=contract_no, title=title,
        product_code=product_code, est_deliver=est_deliver,
        est_deliver_budget="", est_accept=est_accept, exception_note=exception_note,
        status=status, ltype="", note=note, pmo_note=pmo_note,
    )


class TestMatch:
    def test_match_by_bi_id(self):
        pairs = match_report_ones([_rep()], [_ones()])
        assert len(pairs) == 1
        assert pairs[0][0].obligation_id == pairs[0][1].bi_obligation_id

    def test_bi_id_mismatch_no_match(self):
        pairs = match_report_ones([_rep()], [_ones(bi="OTHER_01_01_001")])
        assert pairs == []

    def test_fallback_contract_title(self):
        # ONES 未填 BI-履约ID，靠 合同号+标题 兜底
        ones = _ones(bi="", title="【产品】Android应用加固软件V7.0-公有云版")
        rep = _rep(contract_no="XSZS2601010001",
                   contract_name="Android应用加固软件V7.0-公有云版")
        pairs = match_report_ones([rep], [ones])
        assert len(pairs) == 1

    def test_one_report_matches_once(self):
        rows = [_ones(id_="#A"), _ones(id_="#B", est_deliver="2026-12-01")]
        pairs = match_report_ones([_rep()], rows)
        assert len(pairs) == 1


class TestApply:
    def test_no_difference_returns_none(self):
        adj = apply_adjustment(_rep(), _ones(est_deliver="2026-11-30"),
                               "202611", 2026)
        assert adj is None

    def test_cancel_note_zeroes_amount(self):
        adj = apply_adjustment(
            _rep(), _ones(exception_note="客户取消，合同终止"),
            "202611", 2026)
        assert adj is not None
        assert adj.amount == 0.0
        assert adj.original_amount == 100000.0
        assert adj.dyn_category == "PENDING_REVERSE"
        assert "取消" in adj.adjust_reason
        assert adj.source == "ones_adjust"

    def test_cross_year_moves_to_pipeline(self):
        adj = apply_adjustment(
            _rep(dyn_category="DUE_2026"),
            _ones(est_deliver="2027-03-15"),
            "202611", 2026)
        assert adj is not None
        assert adj.dyn_category == "IN_PIPELINE"
        assert adj.dyn_month is None
        assert adj.amount == 100000.0  # 金额守恒

    def test_in_year_remonth(self):
        adj = apply_adjustment(
            _rep(dyn_month=11, due_date="2026-11-30"),
            _ones(est_deliver="2026-12-20"),
            "202611", 2026)
        assert adj is not None
        assert adj.dyn_month == 12
        assert adj.amount == 100000.0

    def test_delay_note_remonth_with_reason(self):
        adj = apply_adjustment(
            _rep(dyn_month=10, due_date="2026-10-31"),
            _ones(est_deliver="2026-12-15", exception_note="延期至12月交付"),
            "202611", 2026)
        assert adj is not None
        assert adj.dyn_month == 12
        assert "延期" in adj.adjust_reason
        assert "delay" in (adj.human_review or "")

    def test_past_delivery_not_remonth(self):
        """历史交付（< 账期月）不回填重排——聚焦「预计可确收」未来计划。"""
        adj = apply_adjustment(
            _rep(dyn_month=11, due_date="2026-11-30"),
            _ones(est_deliver="2026-04-20"),   # 4 月 < 账期 202611
            "202611", 2026, 202611)
        assert adj is None

    def test_future_delivery_remonth(self):
        """未来交付（>= 账期月）才重排月份。"""
        adj = apply_adjustment(
            _rep(dyn_month=11, due_date="2026-11-30"),
            _ones(est_deliver="2026-12-20"),   # 12 月 >= 账期 202611
            "202611", 2026, 202611)
        assert adj is not None
        assert adj.dyn_month == 12

    def test_pipeline_line_untouched(self):
        # 已在 IN_PIPELINE 的财报行，ONES 跨年不重复调整
        adj = apply_adjustment(
            _rep(dyn_category="IN_PIPELINE", dyn_month=None),
            _ones(est_deliver="2027-06-01"),
            "202611", 2026)
        assert adj is None


class TestAdjustReport:
    def test_batch_amount_conserved_unless_cancel(self):
        lines = [
            _rep(obligation_id="A_01_01_001", dyn_month=11, due_date="2026-11-30"),
            _rep(obligation_id="B_01_01_001", dyn_month=8, due_date="2026-08-31"),
        ]
        ones = [
            _ones(id_="#1", bi="A_01_01_001", est_deliver="2026-12-01"),   # 重排 12
            _ones(id_="#2", bi="B_01_01_001", exception_note="客户终止"),   # 归 0
        ]
        adj = adjust_report(lines, ones, "202611", 2026)
        assert len(adj) == 2
        total = sum(a.amount for a in adj)
        assert total == 100000.0  # 100000 重排保留 + 100000 取消归 0

    def test_report_not_modified(self):
        """纯函数：输入 ReportLine 不可变（frozen），不可能改 report。"""
        rep = _rep()
        _ = adjust_report([rep], [_ones(est_deliver="2027-01-01")], "202611", 2026)
        assert rep.dyn_category == "DUE_2026"
        assert rep.dyn_counted == 100000.0


class TestAdjustEarly:
    """点2b：FUTURE_YEAR 但 ONES 显示本年账期月后可交付 → 调增（adjust_early）。"""

    def test_future_year_early_to_current_year_adds(self):
        rep = _rep(dyn_category="FUTURE_YEAR", dyn_month=None,
                   dyn_counted=0.0, amount_future=150000.0, due_date="2027-05-31")
        ones = _ones(est_deliver="2026-12-04")
        adj = apply_adjustment(rep, ones, "202611", 2026)
        assert adj is not None
        assert adj.human_review == "adjust_early:2026-12-04"
        assert adj.dyn_category == "DUE_2026"
        assert adj.dyn_month == 12
        assert adj.amount == 150000.0
        assert adj.original_amount == 0.0

    def test_future_year_hist_date_not_early(self):
        """ONES 交付日在账期月之前（历史）→ 不算调增。"""
        rep = _rep(dyn_category="FUTURE_YEAR", dyn_month=None,
                   dyn_counted=0.0, amount_future=100000.0, due_date="2027-01-01")
        ones = _ones(est_deliver="2025-06-13")
        assert apply_adjustment(rep, ones, "202611", 2026) is None

    def test_future_year_cross_year_not_early(self):
        """ONES 交付仍在次年 → 不产生调增（维持原状）。"""
        rep = _rep(dyn_category="FUTURE_YEAR", dyn_month=None,
                   dyn_counted=0.0, amount_future=100000.0, due_date="2027-05-31")
        ones = _ones(est_deliver="2027-06-01")
        assert apply_adjustment(rep, ones, "202611", 2026) is None

    def test_future_year_cancel_note_wins(self):
        """即使交付在本年，取消备注优先归零（不误调增）。"""
        rep = _rep(dyn_category="FUTURE_YEAR", dyn_month=None,
                   dyn_counted=0.0, amount_future=100000.0, due_date="2027-05-31")
        ones = _ones(est_deliver="2026-12-04", exception_note="项目终止")
        adj = apply_adjustment(rep, ones, "202611", 2026)
        assert adj is not None
        assert adj.human_review.startswith("adjust_cancel")
        assert adj.amount == 0.0

    def test_early_no_fallback_to_accept_when_deliver_empty(self):
        """Q1 唯一数据源=预估交付完成日期；交付日为空时不得用验收日回退提前调入。

        2026-12-27 Rex 裁决：12 个无交付日、靠验收日 2026-12-30 误入的行应剔除。
        """
        rep = _rep(dyn_category="FUTURE_YEAR", dyn_month=None,
                   dyn_counted=0.0, amount_future=80000.0, due_date="2027-05-31")
        ones = _ones(est_deliver="", est_accept="2026-12-20")
        adj = apply_adjustment(rep, ones, "202611", 2026)
        assert adj is None

    def test_early_amount_conserved(self):
        rep = _rep(dyn_category="FUTURE_YEAR", dyn_month=None,
                   dyn_counted=0.0, amount_future=123456.0, due_date="2027-05-31")
        ones = _ones(est_deliver="2026-12-31")
        adj = apply_adjustment(rep, ones, "202611", 2026)
        assert adj.amount == rep.amount_future


class TestConfidence:
    """置信度 v2（owner 2026-12-27 拍板）：S3/S2 已交付=high，异常只降未交付档。"""

    def test_s3_archive_high(self):
        assert _conf("验收文件已归档", "") == "high"
        assert _conf("交付邮件已归档", "") == "high"

    def test_s2_delivered_high(self):
        # S2：交接中/实施已完成 = 交付已完成仅差入账（Rex 2026-12-27：交接中全确认）
        assert _conf("交付邮件交接中", "") == "high"
        assert _conf("验收文件交接中", "") == "high"
        assert _conf("实施已完成", "") == "high"

    def test_s1_not_delivered_low(self):
        assert _conf("义务已拆分", "") == "low"
        assert _conf("实施进行中", "") == "low"
        assert _conf("实施未开始", "") == "low"

    def test_unknown_status_med(self):
        assert _conf("", "") == "med"
        assert _conf("未知状态", "") == "med"

    def test_exception_note_only_downgrades_undelivered(self):
        # 已交付档：异常不降级（交付事实优先）
        assert _conf("验收文件已归档", "履约项验收异常") == "high"
        assert _conf("交付邮件交接中", "履约项交付异常") == "high"
        # 未交付档：异常维持 low
        assert _conf("义务已拆分", "履约项交付异常") == "low"
        assert _conf("实施进行中", "履约项交付异常") == "low"

    def test_delay_agreement_caps_low_only_undelivered(self):
        # 未交付档：延期补充协议 → 封顶 low（须人工复核）
        assert _conf("义务已拆分", "", pmo_note="已签署补充协议延期") == "low"
        assert _conf("义务已拆分", "", pmo_note="服务期限延长至2027年10月11日") == "low"
        # 已交付档：交付事实优先，延期协议不降级
        assert _conf("交付邮件交接中", "", pmo_note="已签署补充协议延期") == "high"
        # 裸「延期」噪声不误伤
        assert _conf("交付邮件交接中", "维保期限自验收合格起1年") == "high"

    def test_adjust_early_uses_computed_confidence(self):
        rep = _rep(dyn_category="FUTURE_YEAR", dyn_month=None,
                   dyn_counted=0.0, amount_future=100000.0, due_date="2027-05-31")
        ones = _ones(est_deliver="2026-12-04", status="义务已拆分")
        adj = apply_adjustment(rep, ones, "202611", 2026)
        assert adj is not None
        assert adj.confidence == "low"


def _conf(status: str, note: str, **kw) -> str:
    from bdms.modules.revenue_forecast.ones_adjust import _confidence
    return _confidence(status, note, **kw)
