"""L3 违约金分槽 / 点分日期 回归（DESIGN-DETAIL-contract-parse-reliability-v1.0 P2/P3）。

888385 实测缺陷复刻（合成文本，不含真实客户原文）：
- 违约条款「每逾期一日万分之一 + 最高不超过5%」不得产生「日5%年化1825%」硬错误
- 点分日期 2027.01.01-2027.12.31 可识别（2.4 规则 pass）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from contract_management.contract_parser import (
    PARSER_VERSION,
    _cn_rate_to_percent,
    _split_daily_cap_rates,
    _extract_clause_违约责任,
    _extract_clause_履行期限,
)
from contract_management.risk_engine import scan_text, _count_dates


def test_cn_rate_conversion():
    assert _cn_rate_to_percent("万分之一") == 0.01
    assert _cn_rate_to_percent("千分之一") == 0.1
    assert _cn_rate_to_percent("千分之五") == 0.5
    assert _cn_rate_to_percent("百分之五") == 5.0
    assert _cn_rate_to_percent("百分之十") == 10.0
    assert _cn_rate_to_percent("百分之二十") == 20.0


def test_penalty_split_daily_cap():
    seg = ("8.1甲方未按约定支付款项的，每逾期一日按逾期未支付款项的万分之一支付违约金。"
           "且甲方承担违约金最高不超过未付款项的5%。"
           "8.3甲方退货的，按照退货货款的百分之十向乙方支付违约金。")
    slots = _split_daily_cap_rates(seg)
    assert [d["raw"] for d in slots["daily"]] == ["万分之一"]
    assert slots["daily"][0]["percent"] == 0.01
    assert [c["raw"] for c in slots["cap"]] == ["5%"]
    assert slots["cap"][0]["percent"] == 5.0
    # 固定费率（退货10%）独立成槽，不污染日费率/上限
    assert [f["raw"] for f in slots["fixed"]] == ["百分之十"]


def test_penalty_clause_no_bogus_5pct_daily():
    """提取器输出：日费率不得混入累计上限 5%，且无「年化1825%」荒谬 issue。"""
    text = ("第八条 违约责任\n"
            "8.1甲方未按约定支付款项的，每逾期一日按逾期未支付款项的万分之一支付违约金。"
            "且甲方承担违约金最高不超过未付款项的5%。\n")
    c = _extract_clause_违约责任(text)
    kt = c.key_terms
    daily = kt.get("日违约金比例") or []
    cap = kt.get("违约金上限") or []
    assert "万分之一" in daily, daily
    assert any("5%" == x for x in cap), cap
    assert not any("5%" == x for x in daily), "5% 是上限，不得混入日费率"
    assert not any("年化" in i for i in c.issues), "万分之一/日不应告警: %s" % c.issues


def test_period_dotted_dates():
    """点分日期 2027.01.01-2027.12.31 应入 key_terms，且非日期片段不抢匹配。"""
    text = ("第一条 授权产品名称、价格及授权期限\n"
            "附件一：产品描述\n产品名称\t授权期限\t\n应用安全测评软件V5.0\t2027.01.01-2027.12.31\n"
            "3.4维保服务期限届满(维保服务期和授权期限一致)，本项目服务终止。\n")
    c = _extract_clause_履行期限(text)
    blob = str(c.key_terms) + c.summary
    assert "2027年1月1日" in blob and "2027年12月31日" in blob, blob
    assert "届满" not in blob, "非日期片段不得抢匹配"


def test_count_dates_dotted():
    """_count_dates 兼容点分/斜杠日期（2.4 规则不再误报）。"""
    assert _count_dates("2026年1月1日至2026年12月31日") == 2
    assert _count_dates("授权期限 2027.01.01-2027.12.31") == 2
    assert _count_dates("2027-01-01 至 2027-12-31") == 2
    assert _count_dates("无日期") == 0


def test_rule_2_4_pass_on_dotted():
    text = "服务期限：2027.01.01-2027.12.31\n"
    rep = scan_text(text)
    f = next(x for x in rep.findings if x.id == "2.4")
    assert f.status == "pass", f.status


def test_parser_version_present():
    assert PARSER_VERSION, "受控解析器必须带版本常量"
