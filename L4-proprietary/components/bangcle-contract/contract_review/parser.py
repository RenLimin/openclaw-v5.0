"""最小正则浅解析（parser 兜底）— DETAIL §6。

L3 contract_parser 本期未随 L3 落地，故以最小正则兜底，
输出统一标注 ``parse_mode='浅解析'``，不作权威结构承诺。

抽取：甲方 / 乙方 / 金额 / 服务期 / 标的清单。
纯标准库，纯函数。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

PARSE_MODE = "浅解析"

# 甲乙方：标签后取中文/字母数字公司名（取到换行或空白尾）
_PARTY_PATTERN = re.compile(
    r'(甲方|委托方|买方|出让方)\s*[（(]?(?:盖章)?[）)]?\s*[：:]\s*'
    r'([\u4e00-\u9fa5A-Za-z0-9（）()·\-]+(?:公司|集团|研究院|事务所|银行|厂|店|学校|中心))'
)
_PARTY_B_PATTERN = re.compile(
    r'(乙方|受托方|卖方|受让方)\s*[（(]?(?:盖章)?[）)]?\s*[：:]\s*'
    r'([\u4e00-\u9fa5A-Za-z0-9（）()·\-]+(?:公司|集团|研究院|事务所|银行|厂|店|学校|中心))'
)

# 金额：￥/人民币/元，支持千分位
_AMOUNT_PATTERN = re.compile(
    r'(?:人民币|RMB|￥|¥)?\s*([0-9][0-9,]*(?:\.\d+)?)\s*(?:万元|元)'
)

# 日期：2026年1月1日 / 2026-01-01
_DATE_PATTERN = re.compile(r'\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日|\d{4}-\d{1,2}-\d{1,2}')

# 标的清单条目：编号 + 名称（+ 可选 数量/单价）
_ITEM_PATTERN = re.compile(
    r'(?:^|\n)\s*(?:\d+[.、）)]|[（(]\d+[）)])\s*'
    r'(?:(?:服务内容|服务目标|标的|产品名称|采购内容)[：:]\s*)?'
    r'([\u4e00-\u9fa5A-Za-z0-9][\u4e00-\u9fa5A-Za-z0-9\-/（）()]{1,40})'
    r'(?=[\s，,。；;]|$)'
)

# v1.14：叙述式主体——「本(服务)合同由 A（客户/甲方）与 B（服务提供方/乙方）签订」
# 非标签式标准版式（892403 实证）。公司后缀覆盖公司/银行/研究院/中心等。
_ORG_SUFFIX_ALT = r'公司|集团|研究院|研究所|事务所|银行|股份合作社|厂|店|学校|中心'
_ORG_SUFFIX = r'(?:' + _ORG_SUFFIX_ALT + r')'
_PARTY_NARRATIVE_PATTERN = re.compile(
    r'本(?:服务|采购|销售|许可|授权|技术服务)?合同?'
    r'[^。；\n]{0,40}?由\s*'
    r'([\u4e00-\u9fa5A-Za-z0-9（）()·\-]{2,40}?' + _ORG_SUFFIX + r')'
    r'\s*(?:（[^）]*）|\([^)]*\))?\s*与\s*'
    r'([\u4e00-\u9fa5A-Za-z0-9（）()·\-]{2,40}?' + _ORG_SUFFIX + r')'
)

# v1.14：价目表合计金额——按行匹配「合计/总计/总价…45000」，锚到行尾，
# 避免非贪婪先吃到行内税率数字（如「合计（含6%增值税…）：45000」误取 6）。
_TOTAL_LINE_PATTERN = re.compile(
    r'(?:合计|总计|总金额|合同(?:总)?价(?:款)?|总价)[^\n]*?'
    r'([0-9][0-9,]*(?:\.\d+)?)\s*(?:万元|元)?\s*$',
    re.MULTILINE,
)

# v1.14：合同存在性强信号（risk_points 版式保护复用）
_ORG_NAME_PATTERN = re.compile(
    r'[\u4e00-\u9fa5A-Za-z0-9（）()·\-]{2,40}?' + _ORG_SUFFIX
)
_SIGNAL_AMOUNT_PATTERN = re.compile(r'[0-9][0-9,]{3,}(?:\.\d+)?\s*(?:万元|元)?')
_SIGN_HINT = re.compile(r'盖章|签字|签章|授权代表|生效')
_CONTRACT_TITLE_HINT = re.compile(r'合同|协议|契约')


@dataclass
class ShallowParseResult:
    """浅解析结果。"""

    party_a: Optional[str] = None
    party_b: Optional[str] = None
    amount: Optional[float] = None
    service_start: Optional[str] = None
    service_end: Optional[str] = None
    items: List[str] = field(default_factory=list)
    parse_mode: str = PARSE_MODE

    def to_dict(self) -> dict:
        return {
            "party_a": self.party_a,
            "party_b": self.party_b,
            "amount": self.amount,
            "service_start": self.service_start,
            "service_end": self.service_end,
            "items": self.items,
            "parse_mode": self.parse_mode,
        }


def _find_party(text: str, pattern: re.Pattern) -> Optional[str]:
    m = pattern.search(text)
    return m.group(2).strip() if m else None


def _find_narrative_parties(text: str):
    """v1.14：叙述式「本合同由 A 与 B 签订」→ (party_a, party_b)。

    抽取失败返回 (None, None)；仅作标签式的兜底，不覆盖标签结果。
    """
    # 公司名跨行位置不定（892403：「…有限\n公司」；亦见「…有\n限公司」），
    # 叙述式匹配用「去除全部空白」的副本（中文合同主体名内无有效空白，安全）。
    norm = re.sub(r'\s+', '', text or "")
    m = _PARTY_NARRATIVE_PATTERN.search(norm)
    if not m:
        return None, None
    return m.group(1).strip(), m.group(2).strip()


def _find_total_amount(text: str) -> Optional[float]:
    """v1.14：从价目表「合计/总计」行取金额（取行尾数字，取各行最大），普通正则兜底。"""
    candidates = []
    for m in _TOTAL_LINE_PATTERN.finditer(text or ""):
        raw = m.group(1).replace(",", "")
        try:
            value = float(raw)
        except ValueError:
            continue
        line = text[m.start():m.end()]
        if "万元" in line:
            value *= 10000
        # 过滤税率/数量级噪声：合同合计金额通常 ≥ 100；带小数的视为有效金额。
        if value >= 100 or "." in m.group(1):
            candidates.append(value)
    return max(candidates) if candidates else None


def _find_amount(text: str) -> Optional[float]:
    for m in _AMOUNT_PATTERN.finditer(text):
        raw = m.group(1).replace(",", "")
        try:
            value = float(raw)
        except ValueError:
            continue
        # "万元" 单位换算为元
        if "万元" in text[m.start():m.end()]:
            value *= 10000
        return value
    return None


def parse_shallow(text: str) -> ShallowParseResult:
    """对合同全文做最小正则浅解析。"""
    dates = _DATE_PATTERN.findall(text or "")
    service_start = dates[0] if dates else None
    service_end = dates[1] if len(dates) >= 2 else None

    items = []
    for m in _ITEM_PATTERN.finditer(text or ""):
        name = m.group(1).strip()
        # 过滤掉明显是条款编号/纯数字的噪声
        if name and not name.isdigit() and name not in items:
            items.append(name)

    full = text or ""
    party_a = _find_party(full, _PARTY_PATTERN)
    party_b = _find_party(full, _PARTY_B_PATTERN)
    # v1.14：标签式抽不到主体时，用叙述式兜底（不改标签式口径）。
    if not party_a or not party_b:
        nar_a, nar_b = _find_narrative_parties(full)
        party_a = party_a or nar_a
        party_b = party_b or nar_b
    amount = _find_amount(full) or _find_total_amount(full)

    return ShallowParseResult(
        party_a=party_a,
        party_b=party_b,
        amount=amount,
        service_start=service_start,
        service_end=service_end,
        items=items,
    )
