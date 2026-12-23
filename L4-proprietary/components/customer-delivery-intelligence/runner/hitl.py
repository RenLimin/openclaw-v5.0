"""人在环（HITL）两道闸的审核包构造（纯函数，不做外部通知）。

设计（IMPLEMENTATION-PLAN Phase 3，owner 2026-12-23 明确：
v1 不冻结 golden，质量靠人工审核闭环逐渐优化）：
- gate1 齐套闸（N2 之后）：取数来源是否齐（ones/oa/items）、文件清单、缺失项。
- gate2 签发闸（N5 之后）：成文数字自洽、对账 BLOCK、needs_human 合同、义务分摊、
  对外脱敏就绪度——供签发人决定 approve / revise。
审核包只读取 state，不修改；决策（approve/reject/revise + 审核人/意见/时间）由
engine.decide 写入 state["hitl_decisions"]，全程留痕可审计。
"""
from __future__ import annotations

from typing import Any, Optional

REQUIRED_SOURCES = ("ones", "oa")          # items 缺失仅 warning（老合同可无分项）
ALL_SOURCES = ("ones", "oa", "items")


def _present(completeness: dict, key: str) -> bool:
    v = completeness.get(key)
    return bool(v) and bool(v.get("file"))


def build_gate1_packet(state: dict) -> dict[str, Any]:
    """齐套闸审核包：来源齐套性 + 文件清单。"""
    comp = state.get("completeness", {}) or {}
    manifest = state.get("file_manifest", []) or []
    missing_required = [s for s in REQUIRED_SOURCES if not _present(comp, s)]
    optional = {s: _present(comp, s) for s in ALL_SOURCES if s not in REQUIRED_SOURCES}
    files = [
        {"source": m.get("source"), "type": m.get("type"),
         "size": m.get("size"), "uri": m.get("uri")}
        for m in manifest
    ]
    ready = not missing_required
    return {
        "gate": "gate1",
        "name": "齐套闸",
        "ready": ready,
        "missingRequired": missing_required,
        "optionalSources": optional,
        "fileCount": len(files),
        "files": files,
        "decisions": sorted(
            {"approve": "齐套，进入解析", "reject": "缺源，退回重新取数",
             "skip": "跳过（带缺失继续，自担风险）"}.items()),
    }


def build_gate2_packet(state: dict) -> dict[str, Any]:
    """签发闸审核包：成文质量 + 对账 + 人工复核项 + 脱敏就绪。"""
    audit = state.get("audit", {}) or {}
    contracts = state.get("contracts", []) or []
    art = state.get("artifacts", {}) or {}
    audience = (state.get("input_norm", {}) or {}).get("audience", "internal")

    total = len(contracts)
    reconciled = sum(1 for c in contracts if c.get("lineItemsReconciled"))
    needs_human = [c.get("contractNo") for c in contracts
                   if c.get("reviewStatus") == "needs_human"]
    no_items = [c.get("contractNo") for c in contracts
                if not c.get("lineItems")]
    obligations = art.get("performanceObligation", []) or []

    # 分摊合计对账（义务分摊价之和应=有分项合同额；仅统计非负合同）
    checks = list(audit.get("checks", []) or [])
    blocked = audit.get("status") == "BLOCK" or bool(checks)

    packet = {
        "gate": "gate2",
        "name": "签发闸",
        "audience": audience,
        "ready": not blocked,
        "auditStatus": audit.get("status"),
        "blockingChecks": checks,
        "warnings": list(audit.get("warnings", []) or []),
        "contractTotal": total,
        "lineItemsReconciled": reconciled,
        "needsHumanContracts": needs_human,
        "noItemsContracts": no_items,
        "obligationCount": len(obligations),
        "decisions": sorted(
            {"approve": "签发，进入渲染", "revise": "退回成文修订"}.items()),
    }
    return packet


def render_packet_text(packet: dict) -> str:
    """把审核包渲染成人读纯文本（企微通知/CLI 展示用）。"""
    L = [f"【{packet['name']} / {packet['gate']}】",
         f"就绪：{'是' if packet['ready'] else '否（存在阻断项）'}"]
    if packet["gate"] == "gate1":
        L += [f"必需来源缺失：{packet['missingRequired'] or '无'}",
              f"可选来源：{packet['optionalSources']}",
              f"文件数：{packet['fileCount']}"]
        for f in packet["files"]:
            L.append(f"  - {f['source']}/{f['type']} {f['size']}B {f['uri']}")
    else:
        L += [f"受众：{packet['audience']} | audit：{packet['auditStatus']}",
              f"合同数：{packet['contractTotal']} | 分项对账平：{packet['lineItemsReconciled']}"
              f" | 履约义务：{packet['obligationCount']}",
              f"需人工复核合同：{packet['needsHumanContracts'] or '无'}",
              f"无分项合同：{len(packet['noItemsContracts'])} 份"]
        for c in packet["blockingChecks"]:
            L.append(f"  ⛔ {c}")
    L.append("可选决策：" + " / ".join(f"{k}={v}" for k, v in packet["decisions"]))
    return "\n".join(L)
