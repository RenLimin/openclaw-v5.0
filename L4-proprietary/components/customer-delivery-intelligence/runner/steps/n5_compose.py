"""N5 汇总与成文：从 OA 台账（权威原始文件）构建六类产物 + 自校验。

v1.1（DESIGN-DETAIL-contract-lineitems-v1.0）：
- 接入合同分项（customid=233 raw → bdms 规整 → 分组），写入 P1/P2.lineItems；
- N5 强制对账：Σ分项 == 合同总额，不平 → audit.checks + needs_human（不摊造）。
"""
from __future__ import annotations
from pathlib import Path
from ..ledger_source import load_customer_rows
from ..build_artifacts import build
from ..models import (Milestone, WarrantyClause, IpAndDataClause, BreachClause,
                      ClauseExtract, PerformanceObligation)
from ..items_source import (
    load_items_raw,
    group_items_by_contract,
    reconcile_items,
    items_for_contract,
    line_items_to_item_rows,
)
from ..clause_source import parse_contract_text
from ..items_source import COMPONENTS as _COMPONENTS, BDMS_SRC as _BDMS_SRC
import sys as _sys
if str(_BDMS_SRC) not in _sys.path:
    _sys.path.insert(0, str(_BDMS_SRC))
from bdms.modules.revenue_forecast.ones_supplement import (  # noqa: E402
    obligations_from_items,
    classify_cdi_obligations,
)


def run(state: dict) -> dict:
    customer = state["input_norm"]["customer"]
    rows = load_customer_rows(customer)
    if not rows:
        state["errors"].append(f"no ledger rows for {customer}")
        state["_event"] = "fail"
        return state
    art, warns = build(rows, customer)

    # ---- 合同分项接入（customid=233；缺失 → warning，不阻塞）----
    items_raw_path = (state.get("raw", {}).get("items") or {}).get("file")
    grouped: dict = {}
    if items_raw_path and Path(items_raw_path).exists():
        try:
            raw = load_items_raw(items_raw_path)
            grouped, dropped = group_items_by_contract(
                raw, Path(items_raw_path).resolve().as_uri())
            if dropped:
                warns.append(f"items: {dropped} 行无合同号被丢弃")
        except Exception as e:
            state["audit"]["warnings"].append(f"items 读取失败: {e!r}")
            grouped = {}
    elif items_raw_path:
        warns.append(f"items raw 缺失: {items_raw_path}（分项列留空）")

    # 按合同号把分项写入 P1/P2 并做对账
    for c in art.contractRegister:
        items = items_for_contract(grouped, c.contractNo)
        if items:
            c.lineItems = items
            s, ok = reconcile_items(c.contractNo, items, c.amount)
            c.lineItemsSum = round(s, 2)
            c.lineItemsReconciled = ok
            if not ok:
                state["audit"]["checks"].append(
                    f"{c.contractNo}: line items sum {round(s,2)} != amount {c.amount}")
                c.reviewStatus = "needs_human"   # 不平 → 需人工复核，不摊造
        else:
            c.lineItemsReconciled = False
            warns.append(f"{c.contractNo}: 台账无分项行（老合同/课题/服务类，留空）")

        # ---- F6：合同条款增强（复用 L3 parse_contract；无原文 → 回退现状+warning）----
        accept_text = c.acceptance.initialAcceptance.criteria if c.acceptance.initialAcceptance else None
        if accept_text and str(accept_text).strip():
            try:
                cl = parse_contract_text(str(accept_text))
                if cl:
                    if cl.get("scope") and cl["scope"]["deliverables"]:
                        c.scope.deliverables = cl["scope"]["deliverables"]
                    if cl.get("milestones"):
                        for m in cl["milestones"]:
                            c.milestones.append(Milestone(**m, sourceUri=c.sourceFileUri,
                                                         clauseRefs=[m["name"]]))
                    if cl.get("acceptance"):
                        acc = cl["acceptance"]
                        if acc.get("criteria") and c.acceptance.initialAcceptance:
                            c.acceptance.initialAcceptance.criteria = acc["criteria"]
                            c.acceptance.initialAcceptance.process = acc.get("process")
                            c.acceptance.initialAcceptance.disputeResolution = acc.get("disputeResolution")
                    if cl.get("payment"):
                        pm = cl["payment"]
                        if pm.get("invoiceRequirements") and c.payment.invoiceRequirements is None:
                            c.payment.invoiceRequirements = pm["invoiceRequirements"]
                        if pm.get("overdueClause") and c.payment.overdueClause is None:
                            c.payment.overdueClause = pm["overdueClause"]
                    if cl.get("warranty") and c.warranty is None:
                        c.warranty = WarrantyClause(**cl["warranty"], sourceUri=c.sourceFileUri)
                    if cl.get("ipAndData") and c.ipAndData is None:
                        c.ipAndData = IpAndDataClause(**cl["ipAndData"], sourceUri=c.sourceFileUri)
                    if cl.get("breach") and c.breach is None:
                        c.breach = BreachClause(**cl["breach"], sourceUri=c.sourceFileUri)
                    if cl.get("clauseExtracts"):
                        c.clauseExtracts = [ClauseExtract(**x, sourceFile=c.sourceFileUri)
                                            for x in cl["clauseExtracts"]]
            except Exception as e:
                warns.append(f"{c.contractNo}: 条款增强失败 {e!r}（回退台账字段）")
        else:
            warns.append(f"{c.contractNo}: 无验收条件原文，条款保持台账字段（需人工）")

        # ---- F7：履约义务增强（复用 bdms obligations_from_items + classify_cdi_obligations）----
        if items:
            try:
                obs = obligations_from_items(line_items_to_item_rows(items, c.contractNo), category_code="11")
                if obs:
                    classified = classify_cdi_obligations(obs, category_code="11")
                    # 替换 P3 占位：按 (合同,编码) 生成真实义务
                    # owner 2027-01-02：消费端 fail-closed——unknown/low 无明确方法时
                    # 不默认 over_time，不进 P3（避免把猜测当确收），转人工清单 + warning
                    new_po = []
                    for o in classified:
                        m = (o.revenue_method or "").strip()
                        if m.startswith("时点"):
                            method = "point_in_time"
                        elif m.startswith("时段"):
                            method = "over_time"
                        else:
                            # 软件95/5 或 unknown/空 → 不臆造（95/5 是组合确收，非单一确认方式）
                            if o.confidence in ("unknown", "low"):
                                warns.append(
                                    f"{c.contractNo}/{o.product_code or o.obligation_id}: "
                                    f"收入方法无信号(conf={o.confidence}，basis={o.basis or '无'})，"
                                    f"已排除出履约义务需人工复核")
                                state["audit"]["warnings"].append(
                                    f"{c.contractNo}/{o.product_code or o.obligation_id}: "
                                    f"收入方法待人工（{o.basis or '无信号'}）")
                            continue
                        new_po.append(PerformanceObligation(
                            obligationId=o.obligation_id,
                            contractNo=c.contractNo,
                            description=o.title,
                            isDistinct=True,
                            allocatedPrice=o.amount,
                            recognitionMethod=method,
                            recognizedAmount=0.0,
                            remainingAmount=o.amount,
                            sourceUri=c.sourceFileUri,
                            clauseRefs=[o.basis] if o.basis else [],
                        ))
                    if new_po:
                        art.performanceObligation = [
                            po for po in art.performanceObligation if po.contractNo != c.contractNo
                        ] + new_po
            except Exception as e:
                warns.append(f"{c.contractNo}: 履约义务增强失败 {e!r}（保留台账占位）")
    # P1 与 P2 同合同号同步分项
    for pr in art.projectRegister:
        if pr.contractNo:
            c = next((x for x in art.contractRegister if x.contractNo == pr.contractNo), None)
            if c:
                pr.lineItems = c.lineItems
                pr.lineItemsSum = c.lineItemsSum
                pr.lineItemsReconciled = c.lineItemsReconciled

    # 评估器自校验：数字一致性
    for c in art.contractRegister:
        node_sum = round(sum(n.amount for n in c.payment.schedule), 2)
        # 终止协议净额为负时，节点金额非负 → 不强等；仅对非负合同校验
        if c.amount >= 0 and abs(node_sum - round(c.amount, 2)) > 0.01:
            state["audit"]["checks"].append(
                f"{c.contractNo}: payment nodes {node_sum} != amount {c.amount}")

    state["artifacts"] = art.model_dump()
    state["contracts"] = [c.model_dump() for c in art.contractRegister]
    state["audit"]["warnings"].extend(warns)
    state["audit"]["status"] = "PASS" if not state["audit"]["checks"] else "BLOCK"
    state["_event"] = "pass" if state["audit"]["status"] == "PASS" else "fail"
    # 签发闸审核包（成文质量/对账/needs_human/脱敏就绪）
    from ..hitl import build_gate2_packet
    state["review"] = {**state.get("review", {}), "gate2": build_gate2_packet(state)}
    return state
