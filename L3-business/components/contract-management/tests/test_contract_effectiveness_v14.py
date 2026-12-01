"""L3 v1.4 合同生效条款句级同义短语提取（DESIGN-INCREMENT-contract-effectiveness-v1.4）。

合成文本，无真实客户原文。
"""
from __future__ import annotations

from contract_management.contract_parser import (
    PARSER_VERSION,
    parse_contract,
    _pick_effect_sentence,
)


def _eff(text):
    c = next((c for c in parse_contract(text).clauses if c.category == "合同生效"), None)
    return c


def test_version_v14():
    assert PARSER_VERSION == "L3-contract-parser-v1.4"


def test_real_style_legal_rep_signature_seal():
    """真实合同 11.1 句式：法定代表人或授权代表签字并加盖公章/合同专用章后生效。"""
    t = ("甲方：甲有限公司\n乙方：北京梆梆安全科技有限公司\n"
         "第十一条 其他\n"
         "11.1本合同经双方法定代表人或授权代表签字并加盖公章或合同专用章后生效，一式两份。\n")
    c = _eff(t)
    assert c is not None
    assert "签字" in c.original_text and "公章" in c.original_text
    assert c.key_terms["需签字"] is True and c.key_terms["需盖章"] is True


def test_effective_from_date_of_signature():
    """888385 陷阱句式：自双方授权代表签字并加盖公章之日起生效。"""
    t = ("第十一条 其他\n11.1本合同自双方授权代表签字并加盖公章之日起生效。\n")
    c = _eff(t)
    assert c is not None and "签字" in c.original_text


def test_legacy_exact_phrase_backward_compat():
    """旧精确串仍兼容。"""
    c = _eff("甲方：甲\n乙方：乙\n本合同经双方签字盖章后生效。\n")
    assert c is not None


def test_free_text_no_articles():
    """无第X条结构的自由文本仍抽出。"""
    c = _eff("甲方：甲\n乙方：乙\n本协议自双方签署盖章之日起生效。\n")
    assert c is not None


def test_notice_effective_is_noise_not_main():
    """「通知自送达之日起生效」无本合同签署动作，不得误判为合同生效。"""
    t = ("第八条 违约责任\n甲方逾期的，乙方通知自送达甲方之日起生效。\n")
    assert _pick_effect_sentence(t) is None
    assert _eff(t) is None


def test_supplement_agreement_is_noise():
    """补充/修改协议生效句不得抢匹配；主合同生效句优先（886377 结构）。"""
    t = (
        "第十一条 其他\n"
        "11.1针对本合同的任何修改及补充均应以书面形式作出，经双方盖章后生效。\n"
        "11.3本合同由甲乙双方盖章并后生效。\n"
    )
    c = _eff(t)
    assert c is not None
    assert "11.3" in c.original_text, "应锚定主合同 11.3，而非补充协议 11.1"
    assert "修改" not in c.original_text


def test_commitment_letter_effective_is_noise():
    """承诺书自我生效句不得误判为本合同生效。"""
    t = "本承诺书自我公司加盖公司公章之日起立即生效。\n"
    assert _eff(t) is None
