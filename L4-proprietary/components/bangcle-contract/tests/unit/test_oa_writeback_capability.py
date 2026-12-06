"""P4 能力建设（执行仍冻结）：DESIGN-DETAIL-p4-oa-writeback-capability-v1.0.

- dry-run 全链路在 ont_writeback_effect 落 confirmed + payload simulated=true；
- OaWritebackConnector 声明 requires_confirm（外部写首步 canary）；
- FrozenWriteEndpoint submit fail-closed / readback None；
- dry_run=False 但注入的真实端点也必须经白名单（插口契约存在），本测只验冻结态；
- 全程无真实 HTTP（frozen 端点在发起前即拒绝）。
"""
from __future__ import annotations

import os
import sys

import pytest

COMPONENT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
if COMPONENT_ROOT not in sys.path:
    sys.path.insert(0, COMPONENT_ROOT)

from contract_review.ontology_bridge import (  # noqa: E402
    ContractOntologyBridge,
    assemble,
)
from contract_review.ontology_bridge.oa_connector import (  # noqa: E402
    OaWritebackConnector,
)
from contract_review.ontology_bridge.write_endpoint import (  # noqa: E402
    FrozenWriteEndpoint,
    OaWriteEndpoint,
)
from ai_kb.db import AIKB  # noqa: E402
from ai_kb.ontology import SagaContext  # noqa: E402


@pytest.fixture()
def bridge(tmp_path):
    db = str(tmp_path / "contract.db")
    aikb = str(tmp_path / "ai_kb.db")
    assemble(db, aikb, register="HT-2026-009:180000")
    b = ContractOntologyBridge(db, aikb)
    yield b
    b.registry._ai_kb().close()


def test_frozen_endpoint_protocol_and_fail_closed():
    ep = FrozenWriteEndpoint()
    assert isinstance(ep, OaWriteEndpoint)
    assert ep.readback({"requestid": "x"}) is None
    with pytest.raises(RuntimeError, match="冻结"):
        ep.submit({"requestid": "x"})


def test_connector_declares_requires_confirm():
    c = OaWritebackConnector(target={"requestid": "x"})
    assert c.requires_confirm is True


def test_dry_run_readback_is_explicitly_simulated():
    c = OaWritebackConnector(target={"requestid": "x", "action": "提交"})
    ctx = SagaContext()
    rb = c.readback(ctx)
    assert rb["matched"] is True
    assert rb["simulated"] is True
    assert "simulated" in rb["payload"]


def test_real_write_with_only_frozen_endpoint_rejected():
    c = OaWritebackConnector(dry_run=False,
                             target={"requestid": "x", "action": "提交"})
    assert isinstance(c.endpoint, FrozenWriteEndpoint)
    with pytest.raises(RuntimeError, match="冻结"):
        c.apply(SagaContext())
    # readback cannot self-certify -> indeterminate upstream
    assert c.readback(SagaContext()) is None


def test_full_dry_run_chain_records_simulated_confirmed_effect(bridge):
    r = bridge.submit_to_oa(
        1, "sales", requestid="882663", action="提交", comment="送审",
        rationale="P4 capability dry-run evidence", idempotency_key="k-cap-1",
    )
    assert r["ok"] is True
    assert r["proposal_status"] == "committed"
    pid = r["proposal_id"]

    ai = AIKB(bridge.ai_kb_path)
    row = ai.execute(
        "SELECT outcome, readback_matched, readback_payload, canary "
        "FROM ont_writeback_effect WHERE proposal_id=? ORDER BY step_seq",
        (pid,)).fetchall()
    assert len(row) == 1
    assert row[0]["outcome"] == "confirmed"
    assert row[0]["readback_matched"] == 1
    assert row[0]["canary"] == 1            # external write first step = canary
    assert '"simulated": true' in (row[0]["readback_payload"] or "")
    # 审计链记录 allowed
    chain = ai.execute(
        "SELECT decision, result FROM ont_audit_chain ORDER BY seq").fetchall()
    assert any(d["result"] == "allowed" and d["decision"] == "commit"
               for d in chain)
    ai.close()
