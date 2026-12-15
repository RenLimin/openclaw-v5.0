"""v1.24：审批链意见图片 OCR 证据接线（run_approval → collect_live_opinion_evidence）。

12-14 892522/892523 人工备注带采购单/验收截图（OCR 文本是退回核心依据），
此前采集器只被独立脚本/测试调用，未接进主流程 → approval-summary.json 无证据。
本测试验证：run_approval 调用采集器、OCR 文本并入 ApprovalResult.opinion_evidence。
"""
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.oa.enhance import orchestrator  # noqa: E402


def test_approval_result_has_opinion_evidence_field():
    """ApprovalResult.to_dict 必须含 opinion_evidence（编排层并入 approval-summary.json）。"""
    r = orchestrator.ApprovalResult(request_id="892522")
    d = r.to_dict()
    assert "opinion_evidence" in d
    assert d["opinion_evidence"] == {}


def test_run_approval_calls_collector(tmp_path, monkeypatch):
    """run_approval 单张直跑（--requestid 模式）必须调用 collect_live_opinion_evidence。"""
    rid = "892522"
    raw = tmp_path / "raw"; raw.mkdir(parents=True)
    (raw / rid).mkdir()
    (raw / rid / "xhrs.json").write_text("[]", encoding="utf-8")

    captured = {}

    def fake_collect(request_id, out_dir, storage_state=None, do_ocr=True):
        captured["called"] = True
        return {"request_id": request_id, "count": 2,
                "images": [{"node": "合同评审小组", "operator": "任立民",
                            "path": "x.png", "ocr": "交付及验收…"}]}

    monkeypatch.setattr(orchestrator, "run_enhance",
                        lambda **kw: {"r1": {}, "r2": {}, "history_delivery": {},
                                      "lineage": {}, "degraded": []})
    # 避免真实捕获/下载/OCR（无会话时降级），直接打桩采集器
    with mock.patch("services.oa.enhance.orchestrator.parse_order_form") as mf:
        mf.return_value = orchestrator.OrderForm(request_id=rid, request_title="销售合同审核流程")
        with mock.patch("services.oa.enhance.orchestrator._read_body", return_value="合同名称\n测试\n"):
            with mock.patch("services.oa.enhance.orchestrator._read_contract_text", return_value=None):
                with mock.patch("services.oa.enhance.orchestrator.fetch_contract_text",
                                return_value={"found": False, "error": None}):
                    with mock.patch("services.oa.enhance.orchestrator.run_fixed_checks", return_value=[]):
                        with mock.patch("services.oa.enhance.orchestrator._build_contract_review",
                                        return_value={}):
                            with mock.patch("services.oa.enhance.orchestrator.render_remark",
                                            return_value="【审批建议】同意\n"):
                                with mock.patch(
                                        "services.oa.enhance.orchestrator.collect_live_opinion_evidence",
                                        side_effect=fake_collect) as mcol:
                                    out = orchestrator.run_approval(
                                        raw_dir=raw, out_dir=tmp_path / "out",
                                        request_ids=[rid], discover=False)
    assert captured.get("called") is True, "采集器未被调用"
    res = out["results"][0]
    assert res.get("opinion_evidence", {}).get("count") == 2
    assert res["opinion_evidence"]["images"][0]["ocr"].startswith("交付及验收")
    # approval-summary.json 落盘含 opinion_evidence（审计闭环）
    summary = Path(out["out_dir"]) / "approval-summary.json"
    data = __import__("json").loads(summary.read_text(encoding="utf-8"))
    assert data["results"][0]["opinion_evidence"]["count"] == 2


def test_collector_failure_degrades_not_blocks(tmp_path, monkeypatch):
    """采集失败（无 OA 会话/权限）→ 错误标注进 opinion_evidence，不阻断审批主流程。"""
    rid = "999001"
    raw = tmp_path / "raw"; raw.mkdir(parents=True)
    (raw / rid).mkdir()
    (raw / rid / "xhrs.json").write_text("[]", encoding="utf-8")

    def boom(*a, **kw):
        raise RuntimeError("OA 会话失效")

    monkeypatch.setattr(orchestrator, "run_enhance",
                        lambda **kw: {"r1": {}, "r2": {}, "history_delivery": {},
                                      "lineage": {}, "degraded": []})
    with mock.patch("services.oa.enhance.orchestrator.parse_order_form") as mf:
        mf.return_value = orchestrator.OrderForm(request_id=rid)
        with mock.patch("services.oa.enhance.orchestrator._read_body", return_value="x"):
            with mock.patch("services.oa.enhance.orchestrator._read_contract_text", return_value=None):
                with mock.patch("services.oa.enhance.orchestrator.fetch_contract_text",
                                return_value={"found": False}):
                    with mock.patch("services.oa.enhance.orchestrator.run_fixed_checks", return_value=[]):
                        with mock.patch("services.oa.enhance.orchestrator._build_contract_review",
                                        return_value={}):
                            with mock.patch("services.oa.enhance.orchestrator.render_remark",
                                            return_value="【审批建议】同意\n"):
                                with mock.patch(
                                        "services.oa.enhance.orchestrator.collect_live_opinion_evidence",
                                        side_effect=boom):
                                    out = orchestrator.run_approval(
                                        raw_dir=raw, out_dir=tmp_path / "out",
                                        request_ids=[rid], discover=False)
    res = out["results"][0]
    assert "error" in res.get("opinion_evidence", {}), "采集失败必须标注错误"
    assert res["error"] is None, "采集失败不得阻断主流程"
