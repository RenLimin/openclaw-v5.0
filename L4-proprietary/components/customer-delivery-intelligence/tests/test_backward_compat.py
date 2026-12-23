"""向后兼容回归（不依赖任何冻结 golden；owner 2026-12-23 明确暂无 golden 基准）。

用最小内存 fixture 模拟「旧形态 IR」（无 lineItems/lineItemsSum/lineItemsReconciled），
验证新模型扩展（新增可选字段 + 默认空）后仍能无痛加载、round-trip、渲染。
"""
from __future__ import annotations

import copy

from runner.models import (
    ArtifactSet, ContractRegister, ScopeClause, AcceptanceClause, AcceptanceStage,
    PaymentClause, PaymentNode, PerformanceObligation,
)
from runner import render_md


def _minimal_contract() -> dict:
    c = ContractRegister(
        contractNo="HT-OLD-001",
        contractType="fixed_price",
        amount=100000.0,
        partyA="某客户股份有限公司",
        partyB="北京梆梆安全科技有限公司",
        scope=ScopeClause(sourceUri="file:///ledger.xlsx#r1"),
        acceptance=AcceptanceClause(
            method="one_time",
            initialAcceptance=AcceptanceStage(sourceUri="file:///ledger.xlsx#r1"),
        ),
        payment=PaymentClause(
            schedule=[PaymentNode(node="1", ratio=1.0, amount=100000.0,
                                  sourceUri="file:///ledger.xlsx#r1")],
            sourceUri="file:///ledger.xlsx#r1",
        ),
        sourceFileUri="file:///ledger.xlsx",
        extractedAt="2026-09-01T00:00:00+08:00",
    ).model_dump()
    return c


def test_old_shape_without_lineitems_loads():
    art = ArtifactSet(contractRegister=[ContractRegister(**_minimal_contract())])
    # dump 后模拟旧产物：删掉分项相关新字段
    d = art.model_dump()
    for c in d["contractRegister"]:
        c.pop("lineItems", None)
        c.pop("lineItemsSum", None)
        c.pop("lineItemsReconciled", None)
    for p in d["projectRegister"]:
        p.pop("lineItems", None)
        p.pop("lineItemsSum", None)
        p.pop("lineItemsReconciled", None)
    reloaded = ArtifactSet.model_validate(d)
    c = reloaded.contractRegister[0]
    assert c.lineItems == []
    assert c.lineItemsSum == 0.0
    assert c.lineItemsReconciled is False


def test_old_shape_round_trip_keeps_register():
    d = ArtifactSet(contractRegister=[ContractRegister(**_minimal_contract())]).model_dump()
    d_old = copy.deepcopy(d)
    for c in d_old["contractRegister"]:
        for k in ("lineItems", "lineItemsSum", "lineItemsReconciled"):
            c.pop(k, None)
    out = ArtifactSet.model_validate(d_old).model_dump()
    assert len(out["contractRegister"]) == len(d_old["contractRegister"])
    assert out["contractRegister"][0]["contractNo"] == "HT-OLD-001"


def test_old_shape_renders_without_lineitems_table(tmp_path):
    art = ArtifactSet(contractRegister=[ContractRegister(**_minimal_contract())])
    render_md.render(art, str(tmp_path), "某客户股份有限公司", "internal")
    md = (tmp_path / "02-签约项目汇总-含合同条款.md").read_text(encoding="utf-8")
    # 无分项：不应渲染分项表头
    assert "产品编码" not in md
