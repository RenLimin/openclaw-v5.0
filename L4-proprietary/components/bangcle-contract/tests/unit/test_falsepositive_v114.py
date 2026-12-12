"""v1.14：非标准版式「疑似漏抽保护」+ R4 弱信号抑制（DESIGN-INCREMENT v1.14）。

不触网：892403 用合成的叙述式合同文本（复刻真实版式特征），避免依赖附件二进制。
"""
from __future__ import annotations

import sys
from pathlib import Path

COMPONENT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(COMPONENT_ROOT))

from contract_review.parser import parse_shallow, _find_total_amount
from contract_review.digitize import DigitizedText
from contract_review.risk_points import build_risk_points, _strong_contract_evidence
from services.oa.enhance.lineage import (
    _agent_resale_checks, LineageResult, NATURE_NEW)

# 复刻 892403：叙述式「本服务合同由 A（客户）与 B（服务提供方）签订」+ 价目表合计
NARRATIVE_CONTRACT = """服务合同
本服务合同由蔚来汽车科技（安徽）有限公司（以下简称“客户”）与北京梆梆安全科技有
限公司（以下简称“服务提供方”）于2026年11月24日签订生效。
1. 基本信息
a. 项目名称：自评估报告
开始日期：2026年11月24日
完成日期：2027年2月28日
2. 服务和价格
乐道app自评估报告 自评估报告一份 15000
萤火虫app自评估报告 自评估报告一份 15000
合计（含6%增值税及其附加）：45000
3. 支付条款
服务提供方完成服务，且服务质量及交付物通过客户的验收，客户收悉发票后九十天内支付。
4. 验收及保修
服务和交付物应当通过客户验收，保修期为1年。
本合同适用中国法律，争议协商不成时向客户住所地有管辖权的人民法院提起诉讼。
签字页
蔚来汽车科技（安徽）有限公司 北京梆梆安全科技有限公司
公章 签名 授权代表
"""

# 极简/空白式合同：仅两句主体，无金额/标的/签署 → 强证据不足，不得放行
MINIMAL_CONTRACT = """甲方：北京梆梆安全科技有限公司
乙方：上海示例信息技术有限公司
"""


# ---------- 2.1 parser：叙述式主体 + 价目表合计 ----------

def test_narrative_parties_extracted():
    r = parse_shallow(NARRATIVE_CONTRACT)
    assert r.party_a == "蔚来汽车科技（安徽）有限公司"
    assert r.party_b == "北京梆梆安全科技有限公司"


def test_label_style_still_preferred():
    t = "甲方：北京梆梆安全科技有限公司\n乙方：上海示例科技有限公司"
    r = parse_shallow(t)
    assert r.party_a == "北京梆梆安全科技有限公司"
    assert r.party_b == "上海示例科技有限公司"


def test_total_amount_includes_tax_not_tax_rate():
    # 不得取到税率的「6」，应取行尾 45000
    assert _find_total_amount("合计（含6%增值税及其附加）：45000") == 45000.0


# ---------- 2.2 risk_points：强证据保护 ----------

def test_strong_evidence_narrative_contract():
    g = _strong_contract_evidence(NARRATIVE_CONTRACT)
    assert g["strong"] is True and g["hit"] >= 3


def test_narrative_high_fails_downgraded_not_high():
    d = DigitizedText(full_text=NARRATIVE_CONTRACT, method="native_pdf")
    r = build_risk_points(d)
    # 不再有 high / fail（假 high 全转疑似漏抽）
    assert r["summary"]["high"] == 0
    assert r["summary"]["fail"] == 0
    assert r["overall_risk"] != "high"
    assert "EXTRACTOR_FORMAT_MISMATCH" in r["degraded"]
    # 主体/标的/金额三条假 high 应标 L3_FORMAT_MISSED
    fmt = {p["rule_id"] for p in r["points"] if p["source"] == "L3_FORMAT_MISSED"}
    assert {"1.1", "2.1", "3.1"} & fmt


def test_minimal_contract_still_fails_high():
    # 反例：强证据 <3 → 主体等维持 high fail，保护不放水
    g = _strong_contract_evidence(MINIMAL_CONTRACT)
    assert g["strong"] is False
    d = DigitizedText(full_text=MINIMAL_CONTRACT, method="native_pdf")
    r = build_risk_points(d)
    assert r["summary"]["fail"] >= 1 or r["overall_risk"] == "high"


# ---------- 2.3 lineage：甲方缺失不判 / 关联方 / 权威转售 ----------

def _run_agent(nature=NATURE_NEW, **kw):
    res = LineageResult(queried_at="t")
    res.nature = nature
    hit = _agent_resale_checks(res, **kw)
    return hit, [(f.kind, f.level) for f in res.findings]


def test_r4_missing_party_does_not_use_contract_name():
    hit, kinds = _run_agent(
        end_user="蔚来汽车科技有限公司", customer="",
        contract_name="乐道汽车APP自评估报告", party_type="")
    assert hit is False and kinds == []


def test_r4_intragroup_authorization():
    hit, kinds = _run_agent(
        end_user="安徽肥东农村商业银行股份有限公司",
        customer="合肥梆梆信息科技有限公司",
        contract_name="加固合同(肥东农商行)", party_type="")
    assert hit is True
    assert kinds[0][0] == "intragroup_authorization"
    assert all(k != "agent_two_level_contract" for k, _ in kinds)


def test_r4_structural_party_type_still_agent():
    # party_type=="2" 权威信号不受影响（890839/890910 不能回退）
    hit, kinds = _run_agent(
        end_user="终端客户有限公司", customer="某渠道商有限公司",
        contract_name="渠道合同", party_type="2")
    assert hit is True
    assert any(k == "agent_two_level_contract" for k, _ in kinds)


def test_r4_renewal_empty_party_keeps_filename_heuristic():
    # 890821：续约 + 空甲方 + 合同名不含终端品牌 → 保留合同名启发，仍判转售
    from services.oa.enhance.lineage import NATURE_RENEWAL
    hit, kinds = _run_agent(
        nature=NATURE_RENEWAL,
        end_user="宁波通商银行股份有限公司", customer="",
        contract_name="华讯app加固合同", party_type="")
    assert hit is True
    assert "agent_two_level_contract" in [k for k, _ in kinds]


def test_r4_direct_sign_party_equals_enduser():
    hit, kinds = _run_agent(
        end_user="东莞证券股份有限公司", customer="东莞证券股份有限公司",
        contract_name="东莞证券鸿蒙续约合同", party_type="")
    assert hit is False and kinds == []


# ---------- 2.4 orchestrator：R4 合同原文甲方补充核查（892442） ----------

def test_r4_contract_text_party_a_backfill():
    """892442：表单甲方空（直销口径）+ 合同原文甲方=信雅达≠最终用户国能互通
    → 新签也须补判渠道结构（v1.14 边界修复）。"""
    from services.oa.enhance.lineage import _agent_resale_checks, LineageResult, NATURE_NEW
    r = LineageResult(queried_at="t"); r.nature = NATURE_NEW
    hit = _agent_resale_checks(
        r,
        end_user="国能互通内蒙古网络科技有限公司",
        customer="",                          # OA 表单甲方空
        contract_name="20261211软件授权许可使用合同（内蒙古信雅达）",
        party_type="1",                       # 直销口径
        contract_text_party_a="内蒙古信雅达科技有限公司")  # 原文甲方
    assert hit is True
    kinds = [f.kind for f in r.findings]
    assert "agent_two_level_contract" in kinds
    assert "agent_two_level_acceptance" in kinds


def test_r4_contract_text_party_a_no_false_positive():
    """892403 形态：表单甲方空 + 原文甲方=最终用户（蔚来直签）→ 不判转售。"""
    from services.oa.enhance.lineage import _agent_resale_checks, LineageResult, NATURE_NEW
    r = LineageResult(queried_at="t"); r.nature = NATURE_NEW
    hit = _agent_resale_checks(
        r,
        end_user="蔚来汽车科技有限公司",
        customer="",
        contract_name="乐道汽车APP自评估报告",
        party_type="",
        contract_text_party_a="蔚来汽车科技（安徽）有限公司")
    assert hit is False and r.findings == []
