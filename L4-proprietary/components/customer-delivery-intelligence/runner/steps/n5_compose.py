"""N5 汇总与成文：从 OA 台账（权威原始文件）构建六类产物 + 自校验。

v1.1（DESIGN-DETAIL-contract-lineitems-v1.0）：
- 接入合同分项（customid=233 raw → bdms 规整 → 分组），写入 P1/P2.lineItems；
- N5 强制对账：Σ分项 == 合同总额，不平 → audit.checks + needs_human（不摊造）。
"""
from __future__ import annotations
from pathlib import Path
from ..ledger_source import load_customer_rows
from ..build_artifacts import build
from ..items_source import (
    load_items_raw,
    group_items_by_contract,
    reconcile_items,
    items_for_contract,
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
    return state
