"""v1.23 三态判级单测：机器核实缺口不得转嫁给申请人（12-14 六单 4 误退根因）。"""
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.oa.enhance.remark import derive_verdict, render_remark  # noqa: E402
from services.oa.enhance.checks import CheckResult  # noqa: E402
from services.oa.enhance.oa_form import OrderForm  # noqa: E402


def _form(rid="892523"):
    return OrderForm(
        request_id=rid, request_title="销售合同审核流程", end_user="北京青牛出关科技有限公司",
        contract_party_a="", party_type="2", contract_name="测试合同",
        estimate_billid="10118", items=[],
        field_semantics={},
    )


# ---- 态①：block → 退回补充（不回退） ----
class TestState1Block:
    def test_block_returns_reject(self):
        checks = [CheckResult("party_a_email", "block", "合同交付/验收条款未见甲方官方邮箱")]
        assert derive_verdict(checks, contract_text=True) == "退回补充"
        assert derive_verdict(checks, contract_text=False) == "退回补充"

    def test_block_wins_over_manual(self):
        checks = [
            CheckResult("party_a_email", "block", "合同交付/验收条款未见甲方官方邮箱"),
            CheckResult("end_user_table", "manual", "未检索到最终用户信息表条款，转人工"),
        ]
        assert derive_verdict(checks, contract_text=True) == "退回补充"


# ---- 态②：无合同原文 + manual → 待原文（请申请人补附件，保持原契约） ----
class TestState2NoText:
    def test_no_text_manual_returns_wait_for_text(self):
        checks = [CheckResult("party_a_email", "manual", "甲方官方邮箱——合同原文未提供，转人工")]
        assert derive_verdict(checks, contract_text=False) == "退回补充（待原文）"


# ---- 态③：有原文 + 抽取漏检 manual → 同意（机器缺口，非退回）----
class TestState3MachineGap:
    def test_with_text_manual_returns_agree(self):
        """v1.23 核心：有原文时的 manual 是抽取召回缺口，不得顶成退回。
        （12-14 892521/892526/892554 误退的直接推手）"""
        checks = [CheckResult("end_user_table", "manual", "未检索到最终用户信息表条款，转人工")]
        assert derive_verdict(checks, contract_text=True) == "同意"

    def test_email_manual_with_text_returns_agree(self):
        checks = [CheckResult("party_a_email", "manual", "未检索到甲方授权邮箱条款，转人工")]
        assert derive_verdict(checks, contract_text=True) == "同意"

    def test_all_pass_returns_agree(self):
        checks = [CheckResult("x", "pass", "ok")]
        assert derive_verdict(checks, contract_text=True) == "同意"
        assert derive_verdict(checks, contract_text=False) == "同意"


# ---- lineage 抬升收窄：仅 level=异常 且非豁免 kind 抬升 ----
class TestLineageUplift:
    def _render(self, findings, nature="renewal"):
        checks = [CheckResult("contract_no_missing", "warn", "合同编号暂缺（归档时生成，非阻断项）")]
        lineage = {"nature": nature, "nature_label": "续约/续签",
                   "original_contract_no": "XSZS1", "findings": findings}
        return render_remark(_form("890747"), checks, {}, {}, lineage=lineage)

    def test_license_date_missing_not_escalate(self):
        """G4：ONES 授权结束日取不到（人工 kind）→ 不抬升（申请人无法补 ONES 数据）。"""
        txt = self._render([{"level": "人工", "kind": "original_license_date_missing",
                             "message": "原合同 XSZS1 的 ONES 授权/维保任务未取到结束日"}])
        assert "【审批建议】同意" in txt, txt[:120]

    def test_original_contract_missing_not_escalate(self):
        """原合同号未填（人工 kind）→ 不抬升；正文提示核对（申请人可补但非退回）。"""
        txt = self._render([{"level": "人工", "kind": "original_contract_missing",
                             "message": "识别为续约，但未从单据解析到原合同编号"}])
        assert "【审批建议】同意" in txt, txt[:120]

    def test_renewal_gap_exception_not_escalate(self):
        """renewal_gap（level=异常但属豁免 kind）→ 不抬升（对齐 v1.7：55 天空档无异议）。"""
        txt = self._render([{"level": "异常", "kind": "renewal_gap",
                             "message": "原授权/维保至 2026-09-24，新合同 2026-11-19 起，空档 55 天"}])
        assert "【审批建议】同意" in txt, txt[:120]

    def test_abnormal_report_escalates(self):
        """终止场景 abnormal_report（level=异常，非豁免）→ 仍抬升（真实异常任务）。"""
        txt = self._render([{"level": "异常", "kind": "abnormal_report",
                             "message": "原合同 XSZS1→SSXM-1 存在「异常报备」任务"}],
                           nature="termination")
        assert "退回补充" in txt, txt[:120]

    def test_renewal_origin_name_fallback_not_escalate(self):
        """名称反查不确定（关注 kind）→ 不抬升（系统不确定，正文提示即可）。"""
        txt = self._render([{"level": "关注", "kind": "renewal_origin_name_fallback",
                             "message": "该项目由名称匹配得到，请人工确认"}])
        assert "【审批建议】同意" in txt, txt[:120]


# ---- note 层同源收窄 ----
class TestNoteLayer:
    def test_with_text_machine_gap_allows_no_objection(self):
        from services.oa.enhance.note_types import build_note_types
        checks = [CheckResult("end_user_table", "manual", "未检索到最终用户信息表条款，转人工")]
        hits = build_note_types(_form(), {}, checks, lineage={"nature": "new"})
        assert any(h.note_type == "verdict_no_objection" for h in hits)

    def test_no_text_manual_suppresses_no_objection(self):
        from services.oa.enhance.note_types import build_note_types
        checks = [CheckResult("end_user_table", "manual", "最终用户信息表——合同原文未提供，转人工")]
        hits = build_note_types(_form(), {}, checks, lineage={"nature": "new"})
        assert not any(h.note_type == "verdict_no_objection" for h in hits)

    def test_lineage_human_finding_allows_no_objection(self):
        """lineage level=人工 finding → 不抑制无异议（v1.23 与 remark 层同源）。"""
        from services.oa.enhance.note_types import build_note_types
        checks = []
        ln = {"nature": "renewal",
              "findings": [{"level": "人工", "kind": "original_license_date_missing",
                            "message": "原合同 ONES 授权任务未取到结束日"}]}
        hits = build_note_types(_form(), {}, checks, lineage=ln)
        assert any(h.note_type == "verdict_no_objection" for h in hits)

    def test_lineage_abnormal_suppresses_no_objection(self):
        from services.oa.enhance.note_types import build_note_types
        checks = []
        ln = {"nature": "termination",
              "findings": [{"level": "异常", "kind": "abnormal_report",
                            "message": "原合同→SSXM-1 存在异常报备任务"}]}
        hits = build_note_types(_form(), {}, checks, lineage=ln)
        assert not any(h.note_type == "verdict_no_objection" for h in hits)


# ---- 意见句：无 block 但有核实 warn → 不裸「无异议」 ----
class TestOpinionVerifyWarns:
    def test_verify_warns_surfaced_not_bare_no_objection(self):
        checks = [
            CheckResult("acceptance_email_reachability", "warn",
                        "验收回执邮箱 op@picopi.cn 域归属与可达性请业务确认"),
            CheckResult("x", "pass", "ok"),
        ]
        txt = render_remark(_form("892523"), checks, {}, {})
        assert "【审批建议】同意" in txt
        assert "请业务确认以下核实项" in txt, txt[:200]
        assert "验收回执邮箱" in txt
        assert not txt.split("【审批意见】")[1].startswith("1. 无异议\n"), txt[:200]

    def test_placeholder_warn_surfaced(self):
        checks = [CheckResult("placeholder_blanks", "warn",
                              "合同正文存在空白占位符（6 处）：签字：____；请确认是否遗漏待填项")]
        txt = render_remark(_form("892522"), checks, {}, {})
        assert "请业务确认以下核实项" in txt
        assert "空白占位符" in txt
