"""L3 v1.3 条款按标题语义定位回归（DESIGN-INCREMENT-clause-article-position-v1.3）。

去条号硬编码：知产/保密/不可抗力/解除/变更/联系人/授权签署 改按「第X条 标题」匹配。
全部合成文本，无真实客户原文。
"""
from __future__ import annotations

import pytest

from contract_management.contract_parser import (
    PARSER_VERSION,
    parse_contract,
    _find_article_by_title,
)


def _cats(text: str):
    return {c.category for c in parse_contract(text).clauses}


# 错位条号样本（复刻 889422/889421：知产=第六条、保密=第七条）
SHIFTED = """软件授权许可使用合同
甲方：示例甲方科技有限公司
乙方：北京梆梆安全科技有限公司
第一条 产品及服务名称及价格
产品名称 Android应用加固软件V7.0 总价10000元。
第二条 付款方式
验收合格后30日内付款。
第三条 履行及终止
账号开通即交付。
第四条 发票
乙方开具增值税专用发票。
第五条 维保服务
授权期内提供技术支持。
第六条 知识产权
本合同产品的知识产权归乙方所有。
第七条 保密义务
双方对商业秘密承担保密义务，合同终止后3年内有效。
第八条 违约责任
违约方承担违约责任。
第九条 不可抗力
因不可抗力不能履行的协商解决。
第十条 争议解决
提交甲方所在地法院。
第十一条 其他
双方授权代表签字并加盖公章之日起生效。
"""


def test_parser_version_v14():
    assert PARSER_VERSION == "L3-contract-parser-v1.4"


def test_shifted_article_numbers_extracted():
    """AC1：条号错位（知产=第六条、保密=第七条）仍须抽出（旧版写死第七/第四条必漏）。"""
    cats = _cats(SHIFTED)
    assert "知识产权" in cats
    assert "保密条款" in cats
    assert "不可抗力" in cats


def test_intellectual_property_ownership_correct_segment():
    """抽出的知产条款必须来自第六条段，不得串到旧硬编码第七条（保密段）。"""
    p = parse_contract(SHIFTED)
    ip = next(c for c in p.clauses if c.category == "知识产权")
    assert "知识产权归乙方" in ip.original_text
    assert "保密义务" not in ip.original_text, "不得串到保密段"


def test_reordered_articles_still_found():
    """AC3：故意把知产放到第三条、保密放到第一条，仍按标题定位（与条号解耦）。"""
    t = SHIFTED.replace("第一条 产品及服务名称及价格", "第一条 保密义务\n双方承担保密义务。\n第X条 占位")
    # 直接构造重排：知产在第三条
    reordered = (
        "甲方：甲有限公司\n乙方：北京梆梆安全科技有限公司\n"
        "第一条 付款方式\n验收后付款。\n"
        "第二条 保密义务\n双方对商业秘密保密，终止后3年有效。\n"
        "第三条 知识产权\n著作权、专利权归乙方所有。\n"
        "第四条 违约责任\n违约方担责。\n"
    )
    cats = _cats(reordered)
    assert "知识产权" in cats and "保密条款" in cats
    ip = next(c for c in parse_contract(reordered).clauses if c.category == "知识产权")
    assert "第三条 知识产权" in ip.original_text


def test_title_only_not_body_keyword():
    """AC4：关键词只在正文出现、标题不匹配时，不得误命中相邻条段。"""
    # 第一条标题是「一般条款」，正文提到「知识产权归乙方」但无独立知产标题
    t = (
        "甲方：甲有限公司\n乙方：北京梆梆安全科技有限公司\n"
        "第一条 一般条款\n本条特别说明：知识产权相关事宜另行约定，但本条并非知识产权条款标题。\n"
        "第二条 违约责任\n违约方担责。\n"
    )
    seg = _find_article_by_title(t, "知识产权")
    # 标题行「一般条款」不含知产关键词 → 标题定位器不应返回第一条
    if seg is not None:
        title = seg.split("\n", 1)[0]
        assert "一般条款" not in title or "知识产权" in title, \
            "不得因正文含关键词就误命中: %r" % seg


def test_free_text_without_articles_fallback():
    """AC2：无「第X条」结构的自由文本仍走全文关键词 fallback（向后兼容）。"""
    t = (
        "甲方：甲有限公司\n乙方：北京梆梆安全科技有限公司\n"
        "知识产权与成果归甲方所有。\n"
        "保密条款：保密期限为合同终止后3年。\n"
        "本合同经双方盖章签字生效。\n"
    )
    cats = _cats(t)
    assert "知识产权" in cats
    assert "保密条款" in cats


def test_confidentiality_keyterms_preserved():
    """保密条款关键要素解析不退化。"""
    p = parse_contract(SHIFTED)
    cf = next(c for c in p.clauses if c.category == "保密条款")
    assert cf.key_terms.get("保密义务") == "已约定"
