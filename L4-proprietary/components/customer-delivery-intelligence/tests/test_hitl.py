"""HITL 两道闸审核包 + 决策留痕（v1 无 golden，质量靠人工审核闭环迭代）。

- gate1 齐套闸：ones/oa 必需源齐套判定；缺必需源 ready=False
- gate2 签发闸：BLOCK / needs_human 合同 / 义务数 / 对账
- engine.decide 记录 reviewer/comment/at；非法决策拒绝
"""
from __future__ import annotations

import os

from runner.hitl import build_gate1_packet, build_gate2_packet, render_packet_text
from runner.state import CheckpointStore
from runner.engine import Engine
from runner.steps import n1_guard


def _state_gate1(completeness, manifest=None):
    return {"completeness": completeness, "file_manifest": manifest or []}


def test_gate1_ready_when_required_sources_present():
    st = _state_gate1(
        {"ones": {"file": "/a.csv"}, "oa": {"file": "/b.xlsx"},
         "items": {"file": "/c.json"}},
        [{"source": "ones", "type": "csv", "size": 10, "uri": "file:///a.csv"},
         {"source": "oa", "type": "xlsx", "size": 20, "uri": "file:///b.xlsx"}],
    )
    p = build_gate1_packet(st)
    assert p["ready"] is True
    assert p["missingRequired"] == []
    assert p["fileCount"] == 2
    assert p["optionalSources"]["items"] is True
    assert "approve" in dict(p["decisions"])


def test_gate1_blocks_when_required_missing():
    st = _state_gate1({"ones": {"file": "/a.csv"}})  # 缺 oa
    p = build_gate1_packet(st)
    assert p["ready"] is False
    assert p["missingRequired"] == ["oa"]
    txt = render_packet_text(p)
    assert "齐套闸" in txt and "oa" in txt


def test_gate2_summarizes_quality_and_blocks():
    st = {
        "input_norm": {"audience": "external"},
        "audit": {"status": "BLOCK", "checks": ["XSZS1: 14.8w != 106w"], "warnings": ["w1"]},
        "contracts": [
            {"contractNo": "XSZS1", "lineItemsReconciled": False,
             "reviewStatus": "needs_human", "lineItems": [{"productCode": "p"}]},
            {"contractNo": "XSZS2", "lineItemsReconciled": True,
             "reviewStatus": "auto", "lineItems": [{"productCode": "q"}]},
        ],
        "artifacts": {"performanceObligation": [{"contractNo": "XSZS2"}]},
    }
    p = build_gate2_packet(st)
    assert p["ready"] is False
    assert p["needsHumanContracts"] == ["XSZS1"]
    assert p["lineItemsReconciled"] == 1
    assert p["obligationCount"] == 1
    assert p["audience"] == "external"
    assert any("XSZS1" in c for c in p["blockingChecks"])


def test_gate2_ready_when_pass():
    st = {
        "input_norm": {"audience": "internal"},
        "audit": {"status": "PASS", "checks": [], "warnings": []},
        "contracts": [{"contractNo": "H1", "lineItemsReconciled": True,
                       "reviewStatus": "auto", "lineItems": [{"productCode": "p"}]}],
        "artifacts": {"performanceObligation": [{"contractNo": "H1"}]},
    }
    p = build_gate2_packet(st)
    assert p["ready"] is True
    assert p["blockingChecks"] == []


def test_engine_decision_records_reviewer_comment(tmp_path):
    """两道闸决策留痕：reviewer/comment/at 写入 hitl_decisions。"""
    store = CheckpointStore(os.path.join(str(tmp_path), "cdi.db"))

    # 用可控 step 构造：N1 直接 pass，N2 产 gate1 后停（N3 是等待态无需 step）
    def n1(s):
        s["_event"] = "pass"; return s

    def n2(s):
        s["completeness"] = {"ones": {"file": "a"}, "oa": {"file": "b"}}
        s["file_manifest"] = []
        from runner.hitl import build_gate1_packet
        s["review"] = {"gate1": build_gate1_packet(s)}
        s["_event"] = "pass"; return s

    def n4(s):
        s["_event"] = "pass"; return s

    def n5(s):
        s["contracts"] = []
        s["artifacts"] = {"performanceObligation": []}
        s["audit"] = {"status": "PASS", "checks": [], "warnings": []}
        from runner.hitl import build_gate2_packet
        s["review"] = {"gate2": build_gate2_packet(s)}
        s["_event"] = "pass"; return s

    def n7(s):
        s["_event"] = "pass"; return s

    eng = Engine(store, {
        "N1_guard": n1, "N2_collect": n2, "N4_parse": n4,
        "N5_compose": n5, "N7_render": n7,
    })
    st = eng.start("hitl-1", n1_guard.validate({
        "customer": "交通银行股份有限公司",
        "period": {"start": "2026-12-01", "end": "2026-12-31"},
        "audience": "internal"}))
    assert st["current_state"] == "N3_manifest_gate"
    assert st["review"]["gate1"]["ready"] is True

    st = eng.decide("hitl-1", "gate1", "approve",
                    reviewer="Rex", comment="来源齐套，放行")
    assert st["current_state"] == "N6_sign_gate"
    st = eng.decide("hitl-1", "gate2", "approve", reviewer="Rex")
    assert st["current_state"] == "done"

    final = eng.get("hitl-1")
    d1 = final["hitl_decisions"]["gate1"]
    assert d1["decision"] == "approve"
    assert d1["reviewer"] == "Rex"
    assert d1["comment"] == "来源齐套，放行"
    assert d1["at"]
    assert final["hitl_decisions"]["gate2"]["reviewer"] == "Rex"


def test_engine_rejects_invalid_decision(tmp_path):
    store = CheckpointStore(os.path.join(str(tmp_path), "cdi.db"))
    def _pass(s, ev="pass"):
        s["_event"] = ev; return s
    eng = Engine(store, {
        "N1_guard": lambda s: _pass(s),
        "N2_collect": lambda s: _pass(s),
    })
    eng.start("x", n1_guard.validate({
        "customer": "交通银行股份有限公司",
        "period": {"start": "2026-12-01", "end": "2026-12-31"},
        "audience": "internal"}))
    import pytest
    with pytest.raises(ValueError):
        eng.decide("x", "gate1", "ship_it")
