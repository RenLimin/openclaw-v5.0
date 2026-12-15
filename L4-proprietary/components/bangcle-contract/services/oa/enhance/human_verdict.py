"""人工意见闭环比对 v1.22：AI 建议 vs 人工裁决 gap 报告。

背景（Rex 2026-12-14 六单实批）：人工审核后 AI 与人工的差异分析是手工一次性
的（human-review-gap-20261214.md），无代码/无测试/无法复跑。本模块把它固化为
可重复资产：读审批链（人工侧）→ 对比 AI 产物（note_types + checks）→ 出 gap 报告。

设计：DESIGN-INCREMENT-human-verdict-compare-v1.22.md
纯函数、零写回、黄金夹具可重放（不触网、不启浏览器）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# 人工意见 → 关注类型映射（与 note_types.py 类型名同源，靠测试断言防漂移）
# 注意：既有类型（A/B/C/D 域）来自 note_types.py；G5 占位/签字人来自 checks.py
# ---------------------------------------------------------------------------

# note_types.py 既有 9 类型（同源断言：见 test_human_verdict_v122.py::test_type_names_same_source）
KIND_ACCEPT_EMAIL = "acceptance_email_deemed"        # B 域 验收邮箱/验收方式
KIND_ACCEPT_CLARIFY = "acceptance_clarify"           # B 域 验收需澄清
KIND_CONSIST_DATE = "consist_date_range"             # D 域 日期/期间一致性
KIND_TAX_PRODUCT = "tax_product_service_split"       # C 域 产品/服务拆分
KIND_TAX_SERVICE = "tax_service_split"               # C 域 服务拆分
KIND_TAX_COPYRIGHT = "tax_software_copyright_split"  # C 域 软著拆分
KIND_VERDICT_REJECT = "verdict_reject"               # A 域 退回
KIND_VERDICT_DEFER = "verdict_defer_other_dept"      # A 域 转其他部门
KIND_VERDICT_OK = "verdict_no_objection"             # A 域 无异议
# checks.py G5 类（CheckResult 名，非 NoteTypeHit——比对时读 checks）
KIND_PLACEHOLDER = "placeholder_blanks"              # G5-a 空白占位符
KIND_ATTACH_REF = "attachment_reference_gap"         # G5-b 附件援引链
KIND_SIGNER = "signer_identity"                      # G5-c 验收签字人身份
# 通用追加（人工常提、AI 未单列）
KIND_DATE_RANGE = "date_range_gap"                   # 授权/服务期空档
KIND_EMAIL = "email"                                 # 邮箱/联系方式
KIND_AMOUNT = "amount"                               # 金额/概算

# 人工意见关键词 → 类型（中文关键词命中即归该类型；同一意见可命中多类型）
HUMAN_KEYWORDS: Tuple[Tuple[str, str], ...] = (
    # 验收 / 邮箱
    ("验收邮箱", KIND_ACCEPT_EMAIL), ("邮箱可", KIND_ACCEPT_EMAIL),
    ("可回复验收", KIND_ACCEPT_EMAIL), ("回验收邮件", KIND_ACCEPT_EMAIL),
    ("验收方式", KIND_ACCEPT_CLARIFY), ("验收标准", KIND_ACCEPT_CLARIFY),
    ("技术服务验收", KIND_ACCEPT_CLARIFY),
    # 日期/期间
    ("授权截止", KIND_DATE_RANGE), ("授权期间", KIND_DATE_RANGE),
    ("使用期限", KIND_DATE_RANGE), ("质保期", KIND_DATE_RANGE),
    ("空档", KIND_DATE_RANGE), ("断档", KIND_DATE_RANGE),
    ("起算日", KIND_DATE_RANGE), ("结束日", KIND_DATE_RANGE),
    # 占位符 / 附件援引 / 签字人（G5，892522 人工退回 3 点）
    ("产品使用期限", KIND_PLACEHOLDER), ("免费质保期", KIND_PLACEHOLDER),
    ("产品数量", KIND_PLACEHOLDER), ("含税总价", KIND_PLACEHOLDER),
    ("采购单", KIND_ATTACH_REF), ("以附件", KIND_ATTACH_REF),
    ("以.*为准", KIND_ATTACH_REF),
    ("签字人", KIND_SIGNER), ("签字", KIND_SIGNER),
    ("职务", KIND_SIGNER), ("授权", KIND_SIGNER),
    # 金额
    ("金额", KIND_AMOUNT), ("概算", KIND_AMOUNT), ("报价", KIND_AMOUNT),
    # 邮箱通用
    ("邮箱", KIND_EMAIL), ("邮件", KIND_EMAIL),
)

# 评审/经理节点（人工裁决侧只看这些节点；复用 note_types._REVIEW_NODES 语义）
_REVIEW_NODE_HINTS = ("合同评审小组", "部门经理", "评审", "经理")


@dataclass
class HumanFocus:
    """单个评审节点人工意见的关注类型。"""

    node: str
    operator: str
    action: str
    opinion: str
    note_types: List[str] = field(default_factory=list)
    evidence: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node": self.node,
            "operator": self.operator,
            "action": self.action,
            "opinion": self.opinion,
            "note_types": list(self.note_types),
            "evidence": self.evidence,
        }


@dataclass
class VerdictGap:
    """单个人工关注点的比对结果。"""

    oa_id: str
    human_type: str
    human_opinion: str
    operator: str
    status: str            # matched | ai_missed | ai_false | ai_over | no_human
    ai_types: List[str] = field(default_factory=list)
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "oa_id": self.oa_id,
            "human_type": self.human_type,
            "human_opinion": self.human_opinion,
            "operator": self.operator,
            "status": self.status,
            "ai_types": list(self.ai_types),
            "detail": self.detail,
        }


# ---------------------------------------------------------------------------
# 1. 人工意见 → 关注类型（纯函数）
# ---------------------------------------------------------------------------

def classify_human_opinion(opinion: str) -> List[str]:
    """从人工意见文本命中关注类型（确定性关键词表）。

    纯函数；无命中返回空列表（不伪造关注）。
    """
    if not opinion:
        return []
    hits: List[str] = []
    for kw, ntype in HUMAN_KEYWORDS:
        try:
            if re.search(kw, opinion):
                if ntype not in hits:
                    hits.append(ntype)
        except re.error:
            continue
    return hits


def is_review_node(node: str) -> bool:
    """是否评审/经理节点（人工裁决侧）。"""
    if not node:
        return False
    return any(h in node for h in _REVIEW_NODE_HINTS)


def extract_human_focuses(chain_entries: List[Dict[str, Any]]) -> List[HumanFocus]:
    """从归一化审批链 entries 提取评审节点的人工关注。

    chain_entries: [{node, operator, action, opinion, date, time, opinion_images, ...}]
    只取评审/经理节点；申请人/发起人节点跳过（复用 note_types 语义）。
    """
    focuses: List[HumanFocus] = []
    for e in chain_entries or []:
        node = str(e.get("node") or "")
        if not is_review_node(node):
            continue
        opinion = str(e.get("opinion") or "")
        # 图片侧car（G6 已落盘的 OCR 文本）并入意见
        images = e.get("opinion_images") or []
        if isinstance(images, list):
            for im in images:
                if isinstance(im, dict):
                    ocr = str(im.get("ocr_text") or "")
                    if ocr:
                        opinion += " " + ocr
                elif isinstance(im, str):
                    opinion += " " + im
        focuses.append(HumanFocus(
            node=node,
            operator=str(e.get("operator") or ""),
            action=str(e.get("action") or ""),
            opinion=opinion,
            note_types=classify_human_opinion(opinion),
            evidence=opinion[:200],
        ))
    return focuses


# ---------------------------------------------------------------------------
# 2. 比对（纯函数）：人工关注 vs AI 产物
# ---------------------------------------------------------------------------

def _ai_type_names(ai_notes: List[Any], ai_checks: List[Any]) -> List[str]:
    """聚合 AI 侧类型名：note_types 命中 + checks 的 warn/block/manual 项。"""
    names: List[str] = []
    for h in ai_notes or []:
        t = getattr(h, "note_type", None) or (h.get("note_type") if isinstance(h, dict) else "")
        if t and t not in names:
            names.append(t)
    for c in ai_checks or []:
        t = getattr(c, "note_type", None) or (c.get("note_type") if isinstance(c, dict) else "")
        if t and t not in names:
            names.append(t)
    return names


def compare_verdict(
    oa_id: str,
    human_focuses: List[HumanFocus],
    ai_notes: List[Any],
    ai_checks: List[Any],
) -> List[VerdictGap]:
    """逐个人工关注点比对 AI 产物，产出 gap 列表。

    status 语义：
      - matched   AI 报了同类 → 对齐
      - ai_missed AI 没报但人工关注 → 漏报（核心价值）
      - ai_false  AI 报了但人工没关注 → 噪音（G7 类偏保守）
      - no_human  无评审节点意见 → 跳过标注
    """
    gaps: List[VerdictGap] = []
    ai_names = _ai_type_names(ai_notes, ai_checks)
    if not human_focuses:
        gaps.append(VerdictGap(
            oa_id=oa_id, human_type="", human_opinion="",
            operator="", status="no_human", ai_types=ai_names,
            detail="无评审/经理节点人工意见（跳过比对）",
        ))
        return gaps
    for f in human_focuses:
        for ht in f.note_types:
            if ht in ai_names:
                gaps.append(VerdictGap(
                    oa_id=oa_id, human_type=ht, human_opinion=f.opinion,
                    operator=f.operator, status="matched",
                    ai_types=ai_names,
                    detail="AI 已报同类类型",
                ))
            else:
                gaps.append(VerdictGap(
                    oa_id=oa_id, human_type=ht, human_opinion=f.opinion,
                    operator=f.operator, status="ai_missed",
                    ai_types=ai_names,
                    detail="AI 未报该类型（漏报，下一轮规则校准输入）",
                ))
    # 噪音侧：AI 报了但人工意见里完全没有对应关键词 → ai_false
    if ai_names:
        human_all = set()
        for f in human_focuses:
            human_all.update(f.note_types)
        for an in ai_names:
            if an not in human_all:
                gaps.append(VerdictGap(
                    oa_id=oa_id, human_type="", human_opinion="",
                    operator="", status="ai_false", ai_types=[an],
                    detail="AI 报 %s 但人工未关注（噪音/偏保守候选）" % an,
                ))
    return gaps


# ---------------------------------------------------------------------------
# 3. 报告渲染（对齐 12-14 human-review-gap 结构）
# ---------------------------------------------------------------------------

def render_gap_report(
    batch: str,
    date: str,
    by_oa: Dict[str, List[VerdictGap]],
    *,
    summary_note: str = "",
) -> str:
    """渲染 markdown gap 报告。"""
    lines: List[str] = []
    lines.append("# 人工意见闭环比对 · %s（%s）" % (batch, date))
    lines.append("")
    lines.append("> 数据源：审批链评审节点意见（归一化）+ AI 产物（note_types + checks）。")
    lines.append("> status：✅ matched 对齐 / ❌ ai_missed 漏报 / ⚠️ ai_false 噪音 / ➖ no_human 无人工意见")
    if summary_note:
        lines.append("> %s" % summary_note)
    lines.append("")

    all_gaps = [g for gl in by_oa.values() for g in gl]
    n_missed = sum(1 for g in all_gaps if g.status == "ai_missed")
    n_matched = sum(1 for g in all_gaps if g.status == "matched")
    n_false = sum(1 for g in all_gaps if g.status == "ai_false")
    lines.append("## 汇总")
    lines.append("")
    lines.append("| 指标 | 计数 |")
    lines.append("|---|---|")
    lines.append("| 比对单数 | %d |" % len(by_oa))
    lines.append("| 人工关注点 | %d |" % sum(1 for g in all_gaps if g.status in ("matched", "ai_missed")))
    lines.append("| 对齐 ✅ | %d |" % n_matched)
    lines.append("| 漏报 ❌ | %d |" % n_missed)
    lines.append("| 噪音 ⚠️ | %d |" % n_false)
    lines.append("")

    for oa_id, gaps in sorted(by_oa.items()):
        lines.append("## %s" % oa_id)
        lines.append("")
        if not gaps:
            lines.append("（无）")
            lines.append("")
            continue
        for g in gaps:
            if g.status == "matched":
                mark = "✅"
            elif g.status == "ai_missed":
                mark = "❌"
            elif g.status == "ai_false":
                mark = "⚠️"
            else:
                mark = "➖"
            line = "- %s [%s] %s" % (mark, g.status, g.human_type or "—")
            if g.operator:
                line += "（%s）" % g.operator
            lines.append(line)
            if g.human_opinion:
                lines.append("    - 人工意见：%s" % g.human_opinion[:120])
            lines.append("    - %s" % g.detail)
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 4. 批次入口（纯函数包装）：raw 审批链 + AI 产物 → 报告
# ---------------------------------------------------------------------------

def run_batch_compare(
    raw_dir: Any,
    ai_dir: Any,
    *,
    request_ids: Optional[List[str]] = None,
    normalize_chain=None,
    load_ai_products=None,
    batch: str = "",
    date: str = "",
) -> Dict[str, Any]:
    """批次比对入口。

    normalize_chain(rid) -> ApprovalChain（默认走 approval_log.normalize_approval_chain，
    失败返回 None 不伪造）
    load_ai_products(rid) -> (ai_notes, ai_checks)（默认从 approval-summary.json /
    remark 产物读；缺失返回空）
    返回 {"report": str, "by_oa": {rid: [gap...]}, "counts": {...}}
    """
    from pathlib import Path

    def _default_normalize(rid: str):
        try:
            from ..approval_log import normalize_approval_chain
        except Exception:  # noqa: BLE001
            return None
        # 找 raw/<rid>/captured.json 或 raw/<rid>/approval_chain.json
        rdir = Path(raw_dir) / rid
        for name in ("captured.json", "approval_chain.json", "chain.json"):
            p = rdir / name
            if p.exists():
                try:
                    import json as _json
                    return normalize_approval_chain(_json.loads(p.read_text(encoding="utf-8")))
                except Exception:  # noqa: BLE001
                    continue
        # 机会型：raw/<rid>/xhrs.json 里的 getRequestLogList
        try:
            import json as _json
            xhr = _json.loads((Path(raw_dir) / rid / "xhrs.json").read_text(encoding="utf-8"))
            loglist = None
            def _find_loglist(node):
                nonlocal loglist
                if isinstance(node, dict):
                    if isinstance(node.get("loglist"), list) and not loglist:
                        loglist = node["loglist"]
                    for v in node.values():
                        _find_loglist(v)
                elif isinstance(node, list):
                    for v in node:
                        _find_loglist(v)
            _find_loglist(xhr)
            if loglist:
                return normalize_approval_chain({
                    "requestid": rid, "workflowid": "",
                    "base_info": {}, "loglist_raw": loglist,
                })
        except Exception:  # noqa: BLE001
            return None
        return None

    def _default_load_ai(rid: str):
        notes: List[Any] = []
        checks: List[Any] = []
        p = Path(ai_dir) / "approval-summary.json"
        if p.exists():
            try:
                import json as _json
                data = _json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    for k, v in data.items():
                        if isinstance(v, dict) and v.get("requestid") == rid:
                            notes = v.get("note_types") or []
                            checks = v.get("checks") or []
                            break
            except Exception:  # noqa: BLE001
                pass
        return notes, checks

    normalize_chain = normalize_chain or _default_normalize
    load_ai_products = load_ai_products or _default_load_ai

    from pathlib import Path
    rids = request_ids or [
        p.name for p in sorted(Path(raw_dir).iterdir())
        if p.is_dir() and (p / "xhrs.json").exists() or (p / "captured.json").exists()
    ]
    rids = [r for r in rids if r and not r.startswith(".")]

    by_oa: Dict[str, List[VerdictGap]] = {}
    for rid in rids:
        chain = normalize_chain(rid)
        ai_notes, ai_checks = load_ai_products(rid)
        if chain is None:
            by_oa[rid] = [VerdictGap(
                oa_id=rid, human_type="", human_opinion="", operator="",
                status="no_human", ai_types=_ai_type_names(ai_notes, ai_checks),
                detail="审批链 raw 缺失（跳过比对，不伪造）",
            )]
            continue
        _entries = []
        for e in chain.entries if hasattr(chain, "entries") else []:
            if hasattr(e, "to_dict"):
                _entries.append(e.to_dict())
            else:
                try:
                    from dataclasses import fields
                    _entries.append({f.name: getattr(e, f.name) for f in fields(e)})
                except Exception:  # noqa: BLE001
                    continue
        focuses = extract_human_focuses(_entries)
        by_oa[rid] = compare_verdict(rid, focuses, ai_notes, ai_checks)

    all_gaps = [g for gl in by_oa.values() for g in gl]
    counts = {
        "orders": len(by_oa),
        "matched": sum(1 for g in all_gaps if g.status == "matched"),
        "ai_missed": sum(1 for g in all_gaps if g.status == "ai_missed"),
        "ai_false": sum(1 for g in all_gaps if g.status == "ai_false"),
        "no_human": sum(1 for g in all_gaps if g.status == "no_human"),
    }
    report = render_gap_report(batch or "batch", date or "", by_oa)
    return {"report": report, "by_oa": by_oa, "counts": counts}
