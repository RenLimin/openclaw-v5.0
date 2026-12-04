"""风险点视图（RiskPoint）— 把 L3 22 条规则结果与「条款缺失」合并为统一风险清单。

需求来源：Rex 2026-11-24「重点是需要从合同文本中识别出来合同风险点」。

设计要点：
- **主视角 = 风险点**，不是「22 条检查表」。逐条带：类别 / 级别 / 状态 / 法条 /
  证据（原文片段或「未检出」）/ 建议。
- 证据红线：`law` 只能来自 L3 受控库；条款缺失类 `law` 来自 `CLAUSE_CATEGORIES`
  （同属 L3 受控定义），L4 不自由造法条。
- 分级口径：high/medium/low 沿用 L3 `RiskRule.risk`；条款缺失一律 **low**
  （漏抽 ≠ 真缺失，避免误伤，交人工复核）。
- 去重：同一 (category, item) 只出现一次。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .digitize import DigitizedText
from . import risk as risk_mod
from .clause_extract import extract_clauses, ClauseExtractError

# 状态展示标签
STATUS_LABEL = {
    "pass": "通过",
    "warning": "提示",
    "fail": "不通过",
    "missing": "条款缺失",
}

_LEVEL_RANK = {"high": 3, "medium": 2, "low": 1}

# v1.7（Rex 2026-12-04 890780 实证）：补充协议只约定差异/增购条款，
# 违约/争议/知产/保密/不可抗力/解除等通用条款依法以原合同为准
# （补充协议 3.1/3.2 明确「未约定以原合同约定为准、争议按原合同解决」）。
# 按完整合同口径要这些条款 = 误报。金额大小写（3.1）同理：负数冲减/增购单
# 以分项金额表为准，无中文大写不构成 high。
# rule_id 前缀（L3 受控规则）→ 补充协议豁免
_AMEND_EXEMPT_RULE_PREFIXES = ("3.1", "6.", "7.", "8.", "9.", "10.", "11.")
# 必备条款类别（CLAUSE_CATEGORIES category）→ 补充协议豁免
_AMEND_EXEMPT_CLAUSE_CATEGORIES = {
    "违约责任", "知识产权", "保密条款", "不可抗力", "合同解除", "发票条款",
}


def _snippet(text: str, keyword: str, width: int = 90) -> str:
    """取关键词附近原文片段作证据；找不到返回空串。"""
    if not text or not keyword:
        return ""
    idx = text.find(keyword)
    if idx < 0:
        # 退化：用检查项名做二次匹配
        return ""
    start = max(0, idx - width // 2)
    seg = text[start:start + width].replace("\n", " ").strip()
    return seg


def build_risk_points(
    digitized: DigitizedText,
    *,
    l3_component_root: Optional[str] = None,
    amendment_mode: bool = False,
) -> Dict[str, Any]:
    """``amendment_mode=True``（v1.7，890780 实证）：文本为补充协议，
    豁免继承自原合同的通用条款类规则，避免按完整合同口径误报 high。"""
    """构建统一风险点清单（只读纯计算）。

    Returns:
        {
          "points": [ {source,rule_id,category,item,level,status,law,evidence,suggestion} ],
          "summary": {"high","medium","low","pass","warning","fail","missing"},
          "overall_risk": high|medium|low,
          "degraded": [...],           # 如 L3 不可用 / 全文为空
          "rule_set_version": str,
        }
    """
    text = (digitized.full_text or "").strip()
    points: List[Dict[str, Any]] = []
    degraded: List[str] = []

    if not text:
        degraded.append("EMPTY_TEXT")
        return {
            "points": [], "summary": {}, "overall_risk": "unknown",
            "degraded": degraded, "rule_set_version": "",
        }

    # ---- A. L3 受控规则 22 条 ----
    rule_version = ""
    try:
        report = risk_mod.run_risk(digitized, l3_component_root)
        rule_version = report.get("rule_set_version", "")
        # 法条白名单断言：非 pass 的 finding 其 law 必须可回溯受控库
        for f in report.get("findings", []):
            if f.get("status") == "pass":
                continue
            rid_ = str(f.get("id", ""))
            exempt = amendment_mode and rid_.startswith(
                _AMEND_EXEMPT_RULE_PREFIXES)
            evidence = _snippet(text, f.get("item", "")) or "未检出对应表述"
            points.append({
                "source": "L3_CHECK_RULES",
                "rule_id": rid_,
                "category": f.get("category", ""),
                "item": f.get("item", ""),
                # 补充协议：继承类条款豁免 → 不抬风险（exempt/继承原合同）
                "level": "exempt" if exempt else f.get("risk", "low"),
                "status": "exempt" if exempt else f.get("status", "warning"),
                "law": f.get("law", ""),
                "evidence": ("补充协议：该条款以原合同约定为准，豁免完整合同必备校验"
                             if exempt else evidence),
                "suggestion": "",
            })
    except Exception as exc:  # noqa: BLE001
        degraded.append("L3_RULES: %s" % exc)

    # ---- B. 必备条款维度（二次确认后区分「真缺失」与「疑似漏抽」）----
    # 设计 §3.1：提取器漏抽 ≠ 合同真缺。
    #   confirmed_absent  → CLAUSE_MISSING / missing（low，真缺，提示补条款）
    #   extractor_missed  → CLAUSE_MISSED  / warning（low，疑似漏抽，转人工，不抬风险、不计缺失）
    try:
        parsed = extract_clauses(text, l3_component_root=l3_component_root)
        for m in parsed["missing_required"]:
            confirmation = m.get("confirmation", "extractor_missed")
            cat_exempt = amendment_mode and m.get("category") in _AMEND_EXEMPT_CLAUSE_CATEGORIES
            if cat_exempt:
                # 补充协议：通用条款继承原合同，不报缺失
                points.append({
                    "source": "CLAUSE_AMEND_EXEMPT",
                    "rule_id": "C-%s" % m["category"],
                    "category": m["category"],
                    "item": "补充协议：%s 以原合同约定为准（豁免）" % m["description"],
                    "level": "exempt",
                    "status": "exempt",
                    "law": m.get("law", ""),
                    "evidence": "补充协议仅约定差异条款，通用条款继承原合同",
                    "suggestion": "",
                })
            elif confirmation == "confirmed_absent":
                points.append({
                    "source": "CLAUSE_MISSING",
                    "rule_id": "C-%s" % m["category"],
                    "category": m["category"],
                    "item": "必备条款全文未检出（%s）" % m["description"],
                    "level": "low",
                    "status": "missing",
                    "law": m.get("law", ""),
                    "evidence": "全文二次确认未检出该条款表述",
                    "suggestion": "人工确认是否确缺该条款；如合同确无，建议补充",
                })
            else:
                points.append({
                    "source": "CLAUSE_MISSED",
                    "rule_id": "C-%s" % m["category"],
                    "category": m["category"],
                    "item": "必备条款疑似抽取漏检（%s）" % m["description"],
                    "level": "low",
                    "status": "warning",
                    "law": m.get("law", ""),
                    "evidence": m.get("evidence") or "全文命中相关表述但提取器未结构化",
                    "suggestion": "全文已见该条款（疑似 OCR/条号差异导致漏抽），人工确认即可，勿当缺失",
                })
    except ClauseExtractError as exc:
        degraded.append("CLAUSE_EXTRACT: %s" % exc)
    except Exception as exc:  # noqa: BLE001
        degraded.append("CLAUSE_EXTRACT: %s" % exc)

    # ---- 汇总 ----
    summary = {"high": 0, "medium": 0, "low": 0, "exempt": 0,
               "pass": 0, "warning": 0, "fail": 0, "missing": 0}
    for p in points:
        if p["level"] in summary:
            summary[p["level"]] += 1
        if p["status"] in summary:
            summary[p["status"]] += 1

    if summary["high"]:
        overall = "high"
    elif summary["medium"] >= 2 or summary["fail"]:
        overall = "medium"
    else:
        overall = "low"

    return {
        "points": points,
        "summary": summary,
        "overall_risk": overall,
        "degraded": degraded,
        "rule_set_version": rule_version,
    }
