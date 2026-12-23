"""合同原文条款接线层（CDI 侧薄映射，复用 L3 contract-management，不重写解析）。

原则（GAP-ASSESSMENT F6；owner 2026-12-23 批准）：
- 条款抽取规则全部复用 L3 `parse_contract`（29 维，L3-contract-parser-v1.4）。
- 本模块只做：合同全文文本 → parse_contract → CDI 九维条款字段的确定性薄映射。
- 不臆造：L3 未抽到 / key_terms 无数值的字段一律 None，由 N5 标 needs_human。
- 纯函数，不读网络、不碰凭据；输入是合同全文文本（N4 注入或 fixture），不落地大数据。
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Optional

# 跨组件 import L3 contract-management（模式同 items_source 引 bdms）
_HERE = Path(__file__).resolve()
_REPO = _HERE.parents[4]                          # .../workspace
_L3_CM = _REPO / "L3-business" / "components" / "contract-management"
if str(_L3_CM) not in sys.path:
    sys.path.insert(0, str(_L3_CM))

from contract_management import parse_contract  # noqa: E402

try:
    from contract_management.contract_parser import PARSER_VERSION
except Exception:  # pragma: no cover - 老版本无版本常量
    PARSER_VERSION = "L3-contract-parser-unknown"


def _clause_map(pc) -> dict[str, Any]:
    """ParsedContract.clauses → {类别: ContractClause}。"""
    return {getattr(c, "category", ""): c for c in getattr(pc, "clauses", [])}


def _txt(c) -> str:
    return (getattr(c, "original_text", "") or "").strip()


def _summary(c) -> str:
    return (getattr(c, "summary", "") or "").strip()


def parse_contract_text(text: str) -> Optional[dict]:
    """合同全文 → CDI 九维条款映射 dict；空文本返回 None。

    返回结构（全部字段可选；未抽到即 None/[]，绝不臆造）：
      scope / milestones / acceptance / payment / warranty / ipAndData / breach /
      clauseExtracts / parserVersion
    sourceUri 由调用方（N4/N5）按合同原文 URI 注入。
    """
    if not text or not str(text).strip():
        return None
    pc = parse_contract(str(text))
    cm = _clause_map(pc)

    def g(cat):
        return cm.get(cat)

    out: dict[str, Any] = {"parserVersion": PARSER_VERSION}

    # ---- 范围条款（合同标的 / 数量与质量）----
    biaodi = g("合同标的")
    quality = g("数量与质量")
    out["scope"] = {
        "deliverables": ([_txt(biaodi)[:500]] if biaodi and _txt(biaodi) else []),
        "exclusions": [],
        "techSpecRef": (_summary(quality) or None) if quality else None,
    }

    # ---- 里程碑（履行期限；不臆造具体交付物/日期，仅记录期限原文）----
    qx = g("履行期限")
    out["milestones"] = []
    if qx and (_txt(qx) or _summary(qx)):
        out["milestones"].append({
            "id": "M1", "name": _summary(qx) or "履行期限",
            "deliverables": [], "dueDate": None,
            "deliveryForm": (_txt(qx)[:300] or None),
        })

    # ---- 验收条款（验收标准 + 争议解决）----
    ys = g("验收标准")
    zy = g("争议解决")
    out["acceptance"] = {
        "criteria": (_txt(ys)[:500] if ys and _txt(ys) else None),
        "process": (_summary(ys) or None) if ys else None,
        "disputeResolution": ((_txt(zy)[:300] or _summary(zy)) if zy else None),
    }

    # ---- 付款/发票/逾期（付款条件 + 发票条款 + 违约责任）----
    fk = g("付款条件")
    fp = g("发票条款")
    wy = g("违约责任")
    terms = getattr(fk, "key_terms", {}) if fk else {}
    out["payment"] = {
        "method": (terms.get("付款方式") if fk else None),
        "termDays": (terms.get("付款期限") if fk else None),
        "invoiceRequirements": None,
        "overdueClause": None,
    }
    if fp:
        kt = getattr(fp, "key_terms", {})
        out["payment"]["invoiceRequirements"] = (
            (kt.get("发票类型", "") + (f" 税率{kt['税率']}" if kt.get("税率") else "")).strip()
            or _summary(fp) or None)
    if wy:
        out["payment"]["overdueClause"] = _summary(wy) or _txt(wy)[:200] or None

    # ---- 质保 ----
    zb = g("质保条款")
    out["warranty"] = None
    if zb:
        kt = getattr(zb, "key_terms", {})
        dur = kt.get("质保月数") or kt.get("durationMonths")
        try:
            dur_i = int(str(dur).replace("个月", "").strip()) if dur else None
        except (TypeError, ValueError):
            dur_i = None
        out["warranty"] = {
            "durationMonths": dur_i,
            "scope": _summary(zb) or _txt(zb)[:200] or None,
            "startFrom": kt.get("起算") if isinstance(kt, dict) else None,
        }

    # ---- 知识产权与数据 ----
    ip = g("知识产权")
    mm = g("保密条款")
    out["ipAndData"] = None
    if ip or mm:
        kt = getattr(ip, "key_terms", {}) if ip else {}
        out["ipAndData"] = {
            "ownership": (kt.get("成果归属") if ip else None) or (_summary(ip) if ip else None),
            "license": None,
            "dataIsolation": (_summary(mm) or _txt(mm)[:200] or None) if mm else None,
        }

    # ---- 违约 ----
    out["breach"] = None
    if wy:
        kt = getattr(wy, "key_terms", {})
        out["breach"] = {
            "delayPenalty": (kt.get("daily") or _summary(wy) or None),
            "terminationForCause": (kt.get("cap") or None),
        }

    # ---- 条款原文摘录（含条款类别=条款号外键，血缘）----
    extracts = []
    for c in getattr(pc, "clauses", []):
        t = _txt(c)
        if t:
            extracts.append({"clauseNo": c.category, "text": t[:600]})
    out["clauseExtracts"] = extracts
    out["_hit_categories"] = [c.category for c in pc.clauses]
    return out
