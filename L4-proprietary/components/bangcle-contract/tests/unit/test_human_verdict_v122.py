"""v1.22 人工意见闭环比对单测（黄金夹具=2026-12-14 六单人工意见）。"""
import sys
from pathlib import Path

import pytest

COMPONENT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(COMPONENT_ROOT / "services" / "oa" / "enhance"))
sys.path.insert(0, str(COMPONENT_ROOT / "services"))

from human_verdict import (  # noqa: E402
    classify_human_opinion,
    compare_verdict,
    extract_human_focuses,
    is_review_node,
    render_gap_report,
    HumanFocus,
    VerdictGap,
)

# ---------------------------------------------------------------------------
# 黄金夹具：2026-12-14 六单人工意见（human-review-gap-20261214.md 原文）
# ---------------------------------------------------------------------------

GOLDEN_892523_EMAIL = (
    "请确认如下甲方官方邮箱是否可回复验收邮件？"
    "合同第三条 op@picopi.cn / jiuqian@picopi.cn / delivery@bangcle.com"
)
GOLDEN_892522_RETURN = (
    "1.请明确产品使用期限开始日期的确定方式；2.请明确产品免费质保期；"
    "3.验收签字人身份识别信息不足（4.4 甲方签收《验收确认单》经甲方签字后生效，"
    "未明确签字人职务/授权）"
)
GOLDEN_892521_CLARIFY = (
    "原销售合同对应项目已交付 Android 加固（授权/维保至 27.04.30），"
    "请确认本销售合同中包含的同产品是否也为增购？安卓加固为续约，H5 加固为增购"
)
GOLDEN_892526_NOTE = "无异议。注：提前实施项目 SSXM-2026-1130-3238（已交付）。"
GOLDEN_892520_NO_OBJECTION = "无异议"
GOLDEN_892554_APPROVE = "同意"


# ---------------------------------------------------------------------------
# 1. 人工意见 → 关注类型
# ---------------------------------------------------------------------------

class TestClassifyHumanOpinion:
    def test_email_reachability(self):
        hits = classify_human_opinion(GOLDEN_892523_EMAIL)
        assert "acceptance_email_deemed" in hits
        assert "email" in hits

    def test_placeholder_and_signer(self):
        hits = classify_human_opinion(GOLDEN_892522_RETURN)
        assert "placeholder_blanks" in hits          # 产品使用期限/免费质保期
        assert "signer_identity" in hits             # 签字人身份
        assert "date_range_gap" in hits              # 使用期限/质保期

    def test_lineage_clarify(self):
        hits = classify_human_opinion(GOLDEN_892521_CLARIFY)
        # 增购/续约属 lineage 域，关键词表未单列（避免过拟合）→ 至少不误报验收
        assert "acceptance_email_deemed" not in hits

    def test_no_objection(self):
        hits = classify_human_opinion(GOLDEN_892520_NO_OBJECTION)
        assert hits == []  # 无关注类型（不伪造）

    def test_empty(self):
        assert classify_human_opinion("") == []
        assert classify_human_opinion(None) == []


# ---------------------------------------------------------------------------
# 2. 评审节点识别
# ---------------------------------------------------------------------------

class TestReviewNode:
    def test_review_node_hits(self):
        assert is_review_node("合同评审小组-任立民")
        assert is_review_node("部门经理-焦姣")
        assert is_review_node("评审")
        assert is_review_node("经理")

    def test_non_review_node(self):
        assert not is_review_node("申请人-胡鑫")
        assert not is_review_node("发起人")
        assert not is_review_node("")


# ---------------------------------------------------------------------------
# 3. 提取人工关注（含图片侧car 并入）
# ---------------------------------------------------------------------------

class TestExtractHumanFocuses:
    def test_only_review_nodes(self):
        entries = [
            {"node": "申请人-胡鑫", "operator": "胡鑫", "action": "提交",
             "opinion": "请审批", "opinion_images": []},
            {"node": "合同评审小组-任立民", "operator": "任立民", "action": "同意",
             "opinion": GOLDEN_892523_EMAIL, "opinion_images": []},
        ]
        focuses = extract_human_focuses(entries)
        assert len(focuses) == 1
        assert focuses[0].operator == "任立民"
        assert "acceptance_email_deemed" in focuses[0].note_types

    def test_opinion_images_merged(self):
        entries = [
            {"node": "合同评审小组-任立民", "operator": "任立民", "action": "退回",
             "opinion": "请明确产品使用期限", "opinion_images": [
                 {"ocr_text": "验收签字人身份不足"}, ]},
        ]
        focuses = extract_human_focuses(entries)
        assert "date_range_gap" in focuses[0].note_types
        assert "signer_identity" in focuses[0].note_types  # 图片侧car 命中

    def test_empty_entries(self):
        assert extract_human_focuses([]) == []


# ---------------------------------------------------------------------------
# 4. 比对
# ---------------------------------------------------------------------------

class TestCompareVerdict:
    def _notes(self, names):
        return [type("N", (), {"note_type": n})() for n in names]

    def _checks(self, names):
        return [type("C", (), {"note_type": n})() for n in names]

    def test_email_missed(self):
        """892523：人工关注验收邮箱，AI 未报 → ai_missed（G1 语义）。"""
        f = HumanFocus(node="合同评审小组", operator="任立民", action="同意",
                       opinion=GOLDEN_892523_EMAIL,
                       note_types=["acceptance_email_deemed", "email"])
        gaps = compare_verdict("892523", [f], self._notes(["verdict_no_objection"]),
                               self._checks([]))
        missed = [g for g in gaps if g.status == "ai_missed"]
        assert any(g.human_type == "acceptance_email_deemed" for g in missed)

    def test_placeholder_matched(self):
        """892522：人工关注占位/签字人，AI 已报（G5 修复后）→ matched。"""
        f = HumanFocus(node="部门经理", operator="焦姣", action="退回",
                       opinion=GOLDEN_892522_RETURN,
                       note_types=["placeholder_blanks", "signer_identity", "date_range_gap"])
        ai_checks = self._checks(["placeholder_blanks", "signer_identity"])
        gaps = compare_verdict("892522", [f], self._notes([]), ai_checks)
        matched = [g for g in gaps if g.status == "matched"]
        assert any(g.human_type == "placeholder_blanks" for g in matched)
        assert any(g.human_type == "signer_identity" for g in matched)
        # date_range_gap AI 未报 → 漏报
        assert any(g.human_type == "date_range_gap" and g.status == "ai_missed" for g in gaps)

    def test_no_objection_vs_ai_noise(self):
        """892520：人工无异议，AI 报 R1b 关注 → ai_false（G7 噪音语义）。"""
        f = HumanFocus(node="合同评审小组", operator="苑小旭", action="同意",
                       opinion=GOLDEN_892520_NO_OBJECTION, note_types=[])
        ai_notes = self._notes(["verdict_no_objection"])
        ai_checks = self._checks(["r1b_history_focus"])
        gaps = compare_verdict("892520", [f], ai_notes, ai_checks)
        false = [g for g in gaps if g.status == "ai_false"]
        assert any(g.ai_types == ["r1b_history_focus"] for g in false)

    def test_no_human(self):
        gaps = compare_verdict("892554", [], self._notes([]), self._checks([]))
        assert gaps[0].status == "no_human"

    def test_empty_human_focus_no_types(self):
        """人工意见无关键词 → 不产生 matched/ai_missed（不伪造关注）。"""
        f = HumanFocus(node="部门经理", operator="张效藩", action="同意",
                       opinion=GOLDEN_892554_APPROVE, note_types=[])
        gaps = compare_verdict("892554", [f], self._notes(["verdict_no_objection"]),
                               self._checks([]))
        assert not any(g.status in ("matched", "ai_missed") for g in gaps)


# ---------------------------------------------------------------------------
# 5. 报告渲染
# ---------------------------------------------------------------------------

class TestRenderGapReport:
    def test_report_has_summary_and_order_sections(self):
        by_oa = {
            "892523": [VerdictGap("892523", "acceptance_email_deemed",
                                  GOLDEN_892523_EMAIL, "任立民", "ai_missed")],
            "892520": [VerdictGap("892520", "", "", "", "no_human")],
        }
        report = render_gap_report("2026-12-14批次", "2026-12-15", by_oa)
        assert "# 人工意见闭环比对" in report
        assert "## 汇总" in report
        assert "漏报 ❌" in report
        assert "## 892523" in report
        assert "## 892520" in report
        assert "❌" in report


# ---------------------------------------------------------------------------
# 6. 同源断言：human_verdict 类型名与 note_types.py 既有类型一致
# ---------------------------------------------------------------------------

class TestSameSourceTypes:
    def test_type_names_same_source(self):
        """human_verdict 的类型名必须与 note_types.py 既有类型同源（防漂移）。"""
        import inspect
        import note_types as nt
        src = inspect.getsource(nt)
        # human_verdict 引用的既有类型必须出现在 note_types.py
        from human_verdict import (
            KIND_ACCEPT_EMAIL, KIND_ACCEPT_CLARIFY, KIND_CONSIST_DATE,
            KIND_TAX_PRODUCT, KIND_TAX_SERVICE, KIND_TAX_COPYRIGHT,
            KIND_VERDICT_REJECT, KIND_VERDICT_DEFER, KIND_VERDICT_OK,
        )
        for k in (KIND_ACCEPT_EMAIL, KIND_ACCEPT_CLARIFY, KIND_CONSIST_DATE,
                  KIND_TAX_PRODUCT, KIND_TAX_SERVICE, KIND_TAX_COPYRIGHT,
                  KIND_VERDICT_REJECT, KIND_VERDICT_DEFER, KIND_VERDICT_OK):
            assert k in src, "类型 %s 不在 note_types.py（同源漂移）" % k

    def test_keyword_table_deterministic(self):
        from human_verdict import HUMAN_KEYWORDS
        # 无空关键词、无重复类型映射漂移（每类型至少一条关键词）
        assert all(kw for kw, _ in HUMAN_KEYWORDS)
        types = {t for _, t in HUMAN_KEYWORDS}
        assert "acceptance_email_deemed" in types
        assert "placeholder_blanks" in types
        assert "signer_identity" in types
