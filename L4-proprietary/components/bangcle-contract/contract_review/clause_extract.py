"""条款拆解（clause extraction）— 复用 L3 `contract_parser`。

需求来源：Rex 2026-11-24「增加合同管理资产中拆解合同条款的能力」。

设计要点：
- **不重写**：L3 已有 24+ 提取器 / 28 类条款（含法条·原文·摘要·问题·建议），
  本模块只做编排与结构化输出（避免重复建设，遵守 AGENTS.md 铁律）。
- **缺失检测**：`CLAUSE_CATEGORIES` 中 `required=True` 且提取器存在、但未抽出条款
  的类别 → `missing_required`。这是 L3 `risk_engine` 22 条规则**没有**的维度
  （风险引擎只判「文本中存在性」，整条缺失不会报）。
- **诚实标注**：L3 的 `_extract_all_clauses` 并非覆盖全部 28 类；无提取器的类别
  进入 `unsupported_categories`，**不参与缺失判定**（漏抽 ≠ 真缺失）。
- 纯本地：只把文本传给 L3 纯函数，不发网络（数据安全红线）。
"""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional
from .parser import parse_shallow


def _default_l3_component_root() -> str:
    component_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(component_root)))
    return os.path.join(repo_root, "L3-business", "components", "contract-management")


class ClauseExtractError(RuntimeError):
    """L3 组件不可用（显式报错，不静默伪造）。"""


def load_l3(l3_component_root: Optional[str] = None):
    """注入 L3 组件根并返回 (parse_contract, CLAUSE_CATEGORIES, 模块对象)。"""
    root = l3_component_root or _default_l3_component_root()
    if not os.path.isdir(root):
        raise ClauseExtractError("L3 contract-management 组件不存在: %s" % root)

    import sys

    if root not in sys.path:
        sys.path.insert(0, root)

    try:
        from contract_management.contract_parser import parse_contract, CLAUSE_CATEGORIES
        import contract_management.contract_parser as cp_mod
    except Exception as exc:  # noqa: BLE001
        raise ClauseExtractError("L3 条款解析器加载失败: %s" % exc) from exc

    return parse_contract, CLAUSE_CATEGORIES, cp_mod


def _has_extractor(cp_mod: Any, category: str) -> bool:
    """该类别是否有对应提取器（无提取器 → 永不判缺失）。"""
    return hasattr(cp_mod, "_extract_clause_%s" % category)


# ============================================================
# 缺失判定二次确认闸（DESIGN-DETAIL-contract-parse-reliability-v1.0 §3.1）
# ------------------------------------------------------------
# 提取器没抽出 ≠ 合同真缺：L3 多个提取器把「条号」写死（知产找第七条、
# 保密找第四条、授权签署找第十三条），不同合同条号一变即漏抽。
# 因此 required 类别未抽出时，对**全文**做确定性语义确认：
#   - 命中章节标题或强语义词 → confirmation="extractor_missed"（疑似漏抽，转人工，
#     不当「条款缺失」、不抬风险），并附原文证据片段；
#   - 全文确无该语义        → confirmation="confirmed_absent"（真缺，维持 low 缺失提示）。
# 纯本地确定性规则，不调公网 LLM（合同原文不外发红线）。
# 覆盖不足时保守落 extractor_missed（宁可转人工，不可误报真缺失）。
# ============================================================

# 每类：heading=条标题同义写法；body=正文强信号（命中其一即视为「全文确有」）
_CN_NUM = r'[一二三四五六七八九十百\d]+'
CONFIRM_RULES: Dict[str, Dict[str, List[str]]] = {
    "主体信息": {
        "heading": [r'甲方', r'乙方', r'发包人', r'承包人', r'买受人', r'出卖人'],
        "body": [r'法定代表人', r'统一社会信用代码', r'住所地'],
    },
    "合同标的": {
        "heading": [r'合同标的', r'授权产品', r'产品名称', r'服务内容', r'采购内容', r'项目内容'],
        "body": [r'标的物', r'服务范围'],
    },
    "价款与报酬": {
        "heading": [r'合同金额', r'合同总价', r'合同价款', r'价款', r'报酬', r'费用'],
        "body": [r'人民币', r'大写', r'元整'],
    },
    "履行期限": {
        "heading": [r'履行期限', r'服务期限', r'授权(?:使用)?期限', r'有效期限', r'合同期限', r'交付时间'],
        "body": [r'\d{4}\s*[年.\-/]\s*\d{1,2}\s*[月.\-/]\s*\d{1,2}'],
    },
    "验收标准": {
        "heading": [r'验收标准', r'验收方法', r'交付与验收', r'产品验收'],
        "body": [r'验收合格', r'验收确认'],
    },
    "付款条件": {
        "heading": [r'付款条件', r'付款方式', r'支付方式', r'结算方式'],
        "body": [r'工作日内?(?:支付|付款)', r'分期'],
    },
    "发票条款": {
        "heading": [r'发票'],
        "body": [r'增值税专用发票', r'增值税普通发票'],
    },
    "违约责任": {
        "heading": [r'违约责任', r'违约条款'],
        "body": [r'违约金', r'每逾期一日', r'赔偿损失'],
    },
    "争议解决": {
        "heading": [r'争议解决', r'争议处理'],
        "body": [r'人民法院', r'仲裁委员会', r'管辖'],
    },
    "知识产权": {
        "heading": [r'第' + _CN_NUM + r'条[^\n]{0,12}知识产权'],
        "body": [r'知识产权', r'著作权(?:（版权）)?', r'不侵犯第三方知识产权'],
    },
    "保密条款": {
        "heading": [r'第' + _CN_NUM + r'条[^\n]{0,12}保密'],
        "body": [r'保密信息', r'保密义务', r'承担保密', r'保密责任',
                 r'秘密资料', r'机密', r'不得[^。；\n]{0,12}泄露', r'保密'],
    },
    "合同生效": {
        "heading": [r'第' + _CN_NUM + r'条[^\n]{0,12}(?:生效|其他)'],
        "body": [r'(?:签字|盖章|签署)[^。；\n]{0,20}生效', r'生效[^。；\n]{0,20}(?:签字|盖章|签署)'],
    },
    "授权签署": {
        "heading": [r'授权(?:代表|签署)', r'法定代表人'],
        "body": [r'授权代表[^。；\n]{0,8}(?:签字|签章)', r'法定代表人[^。；\n]{0,8}(?:签字|签章)',
                 r'(?:签字|盖章)[^。；\n]{0,12}(?:日期|年\s*月\s*日)'],
    },
}


# 各类别「标题核心词」：不依赖具体编号风格。
# 兼容三种标题：第八条 X / 八、X / 8.1 X（886377「八、保密条款」实测）。
TITLE_KEYWORDS: Dict[str, List[str]] = {
    "主体信息": ["合同当事人", "双方基本情况", "当事人信息"],
    "合同标的": ["合同标的", "采购内容", "项目内容", "服务内容", "产品名称"],
    "价款与报酬": ["合同金额", "合同价款", "合同总价", "价款", "报酬", "费用及支付"],
    "履行期限": ["履行期限", "服务期限", "授权期限", "有效期限", "合同期限", "交付时间"],
    "验收标准": ["验收标准", "验收方法", "交付与验收", "产品验收", "验收"],
    "付款条件": ["付款条件", "付款方式", "支付方式", "结算方式", "费用支付"],
    "发票条款": ["发票"],
    "违约责任": ["违约责任", "违约条款"],
    "争议解决": ["争议解决", "争议处理"],
    "知识产权": ["知识产权"],
    "保密条款": ["保密"],
    "合同生效": ["合同生效", "生效条件", "其他"],
    "授权签署": ["授权签署", "签署"],
}

# 三种编号标题前缀：第X条 / X、或X.（中文数）/ 8 或 8.1（阿拉伯）
_TITLE_PREFIX = (r'(?:^|\n)\s*'
                 r'(?:第' + _CN_NUM + r'条|'
                 r'[一二三四五六七八九十百]+[、.．]|'
                 r'\d+(?:\.\d+)*)'
                 r'[\s、.．:：]*[^\n]{0,10}')


def _match_titled_keyword(category: str, full_text: str):
    """在「编号标题位」匹配类别核心词，命中返回 match 对象，否则 None。"""
    for kw in TITLE_KEYWORDS.get(category, []):
        m = re.search(_TITLE_PREFIX + kw, full_text)
        if m:
            return m
    return None


def _evidence_snippet(text: str, idx: int, width: int = 90) -> str:
    start = max(0, idx - width // 3)
    return text[start:start + width].replace("\n", " ").replace("", " ").strip()


def _line_snippet(text: str, m, width: int = 90) -> str:
    """取正则命中**所在行**的原文（标题命中用，避免回退窗口落到上一条款）。"""
    # 跳过匹配前导换行/空白，定位真正内容起点
    i = m.start()
    while i < len(text) and text[i] in "\n\r \t":
        i += 1
    ls = text.rfind("\n", 0, i) + 1
    le = text.find("\n", m.end())
    if le < 0:
        le = len(text)
    return text[ls:le].replace("\x07", " ").strip()[:width]


def confirm_clause_present(category: str, full_text: str) -> Dict[str, Any]:
    """对未抽出的 required 类别做全文二次确认。

    Returns:
        {"confirmation": "extractor_missed" | "confirmed_absent",
         "evidence": "<原文片段或空>", "matched": "<命中的正则>"}
    """
    rules = CONFIRM_RULES.get(category)
    if rules is None:
        # 未配规则：保守转人工（设计：覆盖不足时不臆断真缺）
        return {"confirmation": "extractor_missed", "evidence": "", "matched": "no_rule_default_manual"}

    # 0) 多编号风格标题确认（第八条 / 八、 / 8.1）
    tm = _match_titled_keyword(category, full_text)
    if tm:
        return {"confirmation": "extractor_missed",
                "evidence": _line_snippet(full_text, tm),
                "matched": "title_keyword"}
    # 1) 章节标题确认（条号无关：任意「第X条 + 类别标题词」）
    for pat in rules.get("heading", []):
        m = re.search(pat, full_text)
        if m:
            return {"confirmation": "extractor_missed",
                    "evidence": _evidence_snippet(full_text, m.start()),
                    "matched": "heading:%s" % pat}
    # 2) 正文强信号确认
    for pat in rules.get("body", []):
        m = re.search(pat, full_text)
        if m:
            return {"confirmation": "extractor_missed",
                    "evidence": _evidence_snippet(full_text, m.start()),
                    "matched": "body:%s" % pat}
    return {"confirmation": "confirmed_absent", "evidence": "", "matched": ""}


def _clause_to_dict(clause: Any, *, max_text: int = 600) -> Dict[str, Any]:
    text = (getattr(clause, "original_text", "") or "").replace("\n", " ").strip()
    return {
        "category": getattr(clause, "category", ""),
        "law": getattr(clause, "law_article", ""),
        "summary": (getattr(clause, "summary", "") or "").strip(),
        "original_text": text[:max_text],
        "key_terms": dict(getattr(clause, "key_terms", {}) or {}),
        "issues": list(getattr(clause, "issues", []) or []),
        "suggestions": list(getattr(clause, "suggestions", []) or []),
    }


def extract_clauses(
    text: str,
    *,
    l3_component_root: Optional[str] = None,
) -> Dict[str, Any]:
    """对合同全文做条款拆解（只读纯计算）。

    Returns:
        {
          "title": str,
          "party_a": {...}, "party_b": {...},
          "clauses": [ {...} ],              # 已抽出的条款
          "missing_required": [ {"category","law","description",
                                  "confirmation","evidence","matched"} ],
          "unsupported_categories": [ ... ], # 无提取器，不参与缺失判定
          "stats": {"categories_total","extracted","required_total","missing_required"},
        }
    """
    parse_contract, categories, cp_mod = load_l3(l3_component_root)
    parsed = parse_contract(text or "")

    clauses = [_clause_to_dict(c) for c in (parsed.clauses or [])]
    got = {c["category"] for c in clauses}

    missing: List[Dict[str, Any]] = []
    unsupported: List[str] = []
    full_text = text or ""
    for cat, meta in categories.items():
        if cat in got:
            continue
        if not _has_extractor(cp_mod, cat):
            unsupported.append(cat)
            continue
        if meta.get("required"):
            # 二次确认闸（§3.1）：提取器漏抽 ≠ 合同真缺
            verdict = confirm_clause_present(cat, full_text)
            missing.append({
                "category": cat,
                "law": meta.get("law", ""),
                "description": meta.get("description", ""),
                "confirmation": verdict["confirmation"],  # extractor_missed | confirmed_absent
                "evidence": verdict["evidence"],
                "matched": verdict["matched"],
            })

    required_total = sum(1 for m in categories.values() if m.get("required"))

    # v1.14：L3 标签式主体抽取对叙述版式抽不到（892403「本合同由 A 与 B 签订」），
    # 用 L4 浅解析叙述式正则兜底 name（只填空，不覆盖 L3 已抽到的结构化字段）。
    party_a = dict(parsed.party_a or {})
    party_b = dict(parsed.party_b or {})
    if not (party_a.get("name") or "").strip() or not (party_b.get("name") or "").strip():
        shallow = parse_shallow(full_text)
        if not (party_a.get("name") or "").strip() and shallow.party_a:
            party_a["name"] = shallow.party_a
        if not (party_b.get("name") or "").strip() and shallow.party_b:
            party_b["name"] = shallow.party_b

    return {
        "title": (parsed.title or "").strip(),
        "party_a": party_a,
        "party_b": party_b,
        "clauses": clauses,
        "missing_required": missing,
        "unsupported_categories": unsupported,
        "stats": {
            "categories_total": len(categories),
            "extracted": len(clauses),
            "required_total": required_total,
            "missing_required": len(missing),
        },
    }
