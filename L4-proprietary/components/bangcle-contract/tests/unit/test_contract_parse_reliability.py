"""合同全文解析可靠性回归（DESIGN-DETAIL-contract-parse-reliability-v1.0）。

覆盖 888385 实测 4 类缺陷（合成合同复刻结构陷阱，不含真实客户原文）：
- P1 必备条款误报缺失 → confirmation 二次确认闸（extractor_missed / confirmed_absent）
- P2 违约金硬错误   → 日费率/累计上限分槽，消除「日5%年化1825%」荒谬结论
- P3 期限未检出     → 点分日期（2027.01.01-2027.12.31）识别 + 附件归并语义
- P4 合成回归基线   → 误报率=0、真缺仍报
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from contract_review.digitize import DigitizedText
from contract_review.clause_extract import extract_clauses, confirm_clause_present
from contract_review.risk_points import build_risk_points

# 888385 结构陷阱复刻（条号错位 + 万分之一/日 + 5%上限 + 点分日期 + 无条号签署页）
TRAP_CONTRACT = """软件授权许可使用合同
甲方：永旺数字科技（示例）有限公司
乙方：北京梆梆安全科技有限公司

第一条 授权产品名称、价格及授权期限
产品名称：应用安全测评软件V5.0，数量1，单价76000元，总价76000元。
服务内容：应用安全测评软件V5.0授权使用及配套技术支持服务。
具体产品描述详见附件一。

第二条 付款方式
本合同总价为76000元人民币（含税），税率6%，开具增值税专用发票。
（大写：柒万陆仟元整）验收合格后30个工作日内支付合同总费用的30%。

第三条 产品交付与验收
3.1甲方指定授权邮箱向乙方邮箱发送验收确认信息，若验收不合格的，乙方须自收到甲方通知之日起5个工作日内免费更换。

第四条 售后服务
产品授权使用期限内，乙方为甲方提供电话技术支持服务。

第五条 知识产权
5.1乙方享有本合同产品和服务的知识产权及其他相关权利。
5.2乙方保证对授权产品拥有合法的知识产权。
5.3乙方保证甲方在使用本合同产品和服务时不侵犯第三方知识产权。

第六条 争议解决
因本合同发生的争议，提交北京仲裁委员会仲裁。

第七条 保密义务
7.1甲乙双方应对在本合同谈判和履行过程中知悉或获取的对方保密信息承担以下义务。
7.2保密期限为合同终止后3年。

第八条 违约责任
8.1甲方未按约定支付款项的，每逾期一日按逾期未支付款项的万分之一支付违约金。且甲方承担违约金最高不超过未付款项的5%。
8.2乙方未按合同约定的时间提供产品或服务的，每逾期一日按未按时提供产品或服务价值的千分之一支付违约金，但乙方承担的违约金最高不超过本合同总金额的百分之五。
8.3甲方在产品进行安装前提出退货的，按照退货货款的百分之十向乙方支付违约金。
8.4乙方未履行本合同约定义务，且经甲方催告后仍未能履行的，甲方有权随时单方解除本合同，并要求乙方于三日内退还已收取的全部合同款项。

第九条 不可抗力
因不可抗力导致不能履行的，双方协商解决。

第十条 合同份数
本合同一式肆份，甲乙双方各执贰份。

第十一条 其他
11.1本合同自双方授权代表签字并加盖公章之日起生效。
11.2本合同中知识产权、保密义务、违约责任、争议解决条款不受合同终止、被撤销、解除或无效的影响。

乙方：北京梆梆安全科技有限公司（盖章）  法定代表人（或授权代表）：  日期：

附件一：产品描述
产品名称	产品型号	授权期限
应用安全测评软件V5.0	标准版	2027.01.01-2027.12.31
"""

NO_CONFIDENTIAL = """技术服务合同
甲方：示例科技有限公司
乙方：北京梆梆安全科技有限公司
第一条 合同标的：移动应用安全加固服务。
第二条 合同金额：人民币陆万肆仟元整（¥64000.00）。
第三条 履行期限：自2026年1月1日起至2026年12月31日止。
第四条 验收标准：以双方确认的验收报告为准。
第五条 付款条件：合同生效后30日内支付50%。
第六条 违约责任：违约方按合同总额的0.1%支付违约金。
第七条 争议解决：提交北京仲裁委员会仲裁。
第八条 发票条款：乙方开具增值税专用发票。
（以下无正文）
"""


# ----------------------------- P1 二次确认闸 -----------------------------

def test_article_title_positioning_extracts_shifted_clauses():
    """L3 v1.3 根治：陷阱合同条号错位（知产=第五条、保密=第七条），仍须按标题抽出。"""
    d = extract_clauses(TRAP_CONTRACT)
    got = {c["category"] for c in d["clauses"]}
    for cat in ("知识产权", "保密条款", "授权签署"):
        assert cat in got, "%s 应已按标题语义结构化抽出，实际类别=%s" % (cat, sorted(got))


def test_confirmation_gate_no_false_missing_on_trap():
    """888385 陷阱合同：真缺 0；L3 v1.3 已抽出知产/保密/授权签署，合同生效仍由二次确认闸兜底。"""
    d = extract_clauses(TRAP_CONTRACT)
    missing = {m["category"]: m for m in d["missing_required"]}

    # 已被 L3 标题定位结构化抽出的类别，不再进入 missing_required
    for cat in ("知识产权", "保密条款", "授权签署"):
        assert cat not in missing, "%s 已结构化抽出，不应再判缺失/漏抽" % cat

    # 合同生效仍是全文精确正则（非条号硬编码），措辞「签字并加盖公章之日起生效」
    # 未结构化 → 二次确认闸判「疑似漏抽」（全文确有），不得误报真缺
    m = missing.get("合同生效")
    assert m is not None, "合同生效应出现在 missing_required（提取器未结构化）"
    assert m["confirmation"] == "extractor_missed", (
        "合同生效应判 extractor_missed，实际 %s" % m["confirmation"])
    assert m.get("evidence"), "合同生效必须携带原文证据"

    # 误报率=0：无任何 confirmed_absent
    absent = [m for m in d["missing_required"] if m["confirmation"] == "confirmed_absent"]
    assert not absent, "陷阱合同不应有任何真缺失误报: %s" % [m["category"] for m in absent]


def test_confirmation_gate_still_detects_truly_absent():
    """真缺保密条款的合同仍须报 confirmed_absent（AC4）。"""
    d = extract_clauses(NO_CONFIDENTIAL)
    m = next((m for m in d["missing_required"] if m["category"] == "保密条款"), None)
    assert m is not None
    assert m["confirmation"] == "confirmed_absent"


def test_confirm_clause_present_evidence_anchored():
    """标题命中证据必须指向该标题所在行（不得回退到上一条款）。"""
    verdict = confirm_clause_present("保密条款", TRAP_CONTRACT)
    assert verdict["confirmation"] == "extractor_missed"
    assert "保密" in verdict["evidence"], "证据应指向保密标题行: %s" % verdict["evidence"]


# ----------------------------- P2 违约金分槽 -----------------------------

def test_penalty_daily_cap_split_no_bogus_daily_5pct():
    """888385 违约形态：万分之一/日 + 上限5% 不得再产生「日5%年化1825%」。"""
    d = extract_clauses(TRAP_CONTRACT)
    cl = next(c for c in d["clauses"] if c["category"] == "违约责任")
    kt = cl["key_terms"]

    daily = kt.get("日违约金比例") or []
    cap = kt.get("违约金上限") or []
    assert "万分之一" in daily and "千分之一" in daily, daily
    assert any("5%" == c or "百分之五" == c for c in cap), cap
    # 关键：日费率不得含 5%
    assert not any("5%" == x for x in daily), "5% 是累计上限，不得混入日费率: %s" % daily
    # 无荒谬年化 issues
    issues = cl.get("issues") or []
    assert not any("年化" in i and "1825" in i for i in issues), issues
    assert not any("日违约金5%" in i for i in issues), issues


def test_penalty_high_daily_rate_still_warns():
    """日费率真超标（千分之五=0.5%/日，年化182%）仍须提示（不误杀）。"""
    from contract_management.contract_parser import _split_daily_cap_rates
    seg = "每逾期一日按未付款项的千分之五支付违约金，最高不超过合同总额的10%。"
    slots = _split_daily_cap_rates(seg)
    daily = slots["daily"][0]
    assert daily["raw"] == "千分之五"
    assert daily["percent"] == pytest.approx(0.5)
    assert slots["cap"][0]["percent"] == pytest.approx(10.0)


# ----------------------------- P3 期限/附件 -----------------------------

def test_period_dotted_dates_extracted():
    """点分日期 2027.01.01-2027.12.31 必须入履行期限 key_terms（AC3）。"""
    d = extract_clauses(TRAP_CONTRACT)
    cl = next(c for c in d["clauses"] if c["category"] == "履行期限")
    blob = str(cl["key_terms"]) + cl["summary"]
    assert "2027年1月1日" in blob and "2027年12月31日" in blob, blob
    assert "届满" not in blob, "非日期片段不得抢匹配: %s" % blob


def test_risk_point_24_dotted_dates_pass():
    """L3 规则 2.4（服务期限明确）须识别点分日期（888385 medium 误报消除）。"""
    # risk_points 只输出非 pass 项；2.4 直接走 L3 引擎断言
    from contract_management.risk_engine import scan_text
    rep = scan_text(TRAP_CONTRACT)
    f24 = next(f for f in rep.findings if f.id == "2.4")
    assert f24.status == "pass", "2.4 对点分日期应 pass: %s" % f24.status


# ----------------------------- 汇总口径 -----------------------------

def test_risk_points_summary_no_bogus_missing():
    """888385 陷阱合同：overall=low、真缺失 0；L3 v1.3 后疑似漏抽仅合同生效 1 项（转提示）。"""
    rp = build_risk_points(DigitizedText(full_text=TRAP_CONTRACT, method="txt"))
    assert rp["overall_risk"] == "low"
    assert rp["summary"]["missing"] == 0, "疑似漏抽不得计入缺失"
    missed = [p for p in rp["points"] if p.get("source") == "CLAUSE_MISSED"]
    assert missed and all(p["level"] in ("medium", "low", "warning") for p in missed),         "合同生效疑似漏抽应转提示，不应计缺失"
    for p in rp["points"]:
        assert p["source"] in ("L3_CHECK_RULES", "CLAUSE_MISSING", "CLAUSE_MISSED")
