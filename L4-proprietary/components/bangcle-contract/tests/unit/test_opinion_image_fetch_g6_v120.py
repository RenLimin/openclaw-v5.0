"""v1.20 G6 端到端：审批意见截图下载 + OCR 编排（注入假 reader，绝不触网）。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.oa.approval_log import ApprovalChain, ApprovalEntry
from services.oa.enhance import attachment
from services.oa.enhance.attachment import (
    _is_image_magic, fetch_opinion_images_with_ocr,
    collect_live_opinion_evidence)


# ---------- magic 判定 ----------
def test_is_image_magic_png_jpeg_other():
    assert _is_image_magic(b"\x89PNG\r\n\x1a\n rest")
    assert _is_image_magic(b"\xff\xd8\xff binary")
    assert _is_image_magic(b"GIF89a x")
    # 登录跳转 HTML / OLE2 文档 不是图片
    assert not _is_image_magic(b"<html><script>login")
    assert not _is_image_magic(b"\xd0\xcf\x11\xe0")  # doc OLE2
    assert not _is_image_magic(b"")


# ---------- fetch：空 refs / 会话不可用降级 ----------
def test_fetch_empty_refs(tmp_path):
    assert fetch_opinion_images_with_ocr([], tmp_path) == []


def test_fetch_session_unavailable_degrades(tmp_path, monkeypatch):
    """CubeClient 构造抛错 → 每项降级标注 error，不伪造。"""
    def _boom(*a, **k):
        raise RuntimeError("no state")
    monkeypatch.setattr(attachment, "_ensure_http", _boom, raising=False)

    # 直接让 services.oa.cube.CubeClient 抛错
    import services.oa.cube as cube
    monkeypatch.setattr(cube, "CubeClient", _boom)
    refs = [{"node": "n", "operator": "op", "url": "/weaver/x?fileid=1"}]
    out = fetch_opinion_images_with_ocr(refs, tmp_path)
    assert len(out) == 1
    assert out[0]["path"] is None
    assert "会话不可用" in out[0]["error"]


# ---------- collect：假 reader，下载打桩 ----------
class _FakeReader:
    def __init__(self, chain):
        self._chain = chain
    def read_approval_chain(self, rid):
        return self._chain


class _BoomReader:
    def read_approval_chain(self, rid):
        raise attachment.__dict__.get("ApprovalLogUnavailable", RuntimeError)("会话失效")


def _chain_with_images():
    e = ApprovalEntry(node="合同评审小组", operator="任立民", operator_id="1",
                      dept="安全部", action="退回", opinion="请明确验收签字人",
                      date="2026-12-14", time="13:00", receivers="", log_id="L1",
                      opinion_images=["/weaver/weaver.file.FileDownload?fileid=abc"])
    return ApprovalChain(requestid="892522", workflowid="wf", tx_status="1",
                         creator_node_id="1", viewer_user_id="u", entries=[e])


def test_collect_live_happy_path(tmp_path, monkeypatch):
    """假 reader 出 1 图，下载打桩 → sidecar 落盘 count=1。"""
    def _fake_fetch(refs, out_dir, **k):
        return [{"node": r["node"], "operator": r["operator"], "url": r["url"],
                 "path": str(Path(out_dir) / "x.png"), "ocr": "19,000.00",
                 "error": None} for r in refs]
    monkeypatch.setattr(attachment, "fetch_opinion_images_with_ocr", _fake_fetch)
    res = collect_live_opinion_evidence(
        "892522", tmp_path, reader=_FakeReader(_chain_with_images()))
    assert res["error"] is None
    assert res["count"] == 1
    assert res["images"][0]["ocr"] == "19,000.00"
    # sidecar 落盘
    j = json.loads((tmp_path / "opinion-images-892522.json").read_text(encoding="utf-8"))
    assert j["count"] == 1
    assert j["images"][0]["operator"] == "任立民"


def test_collect_live_reader_failure_degrades(tmp_path, monkeypatch):
    """reader 抛错（会话失效）→ error 降级 + sidecar 仍落盘，不伪造。"""
    class Boom:
        def read_approval_chain(self, rid):
            raise RuntimeError("被重定向到登录页")
    res = collect_live_opinion_evidence("892522", tmp_path, reader=Boom())
    assert res["count"] == 0
    assert "登录页" in res["error"]
    j = json.loads((tmp_path / "opinion-images-892522.json").read_text(encoding="utf-8"))
    assert j["error"] == res["error"]
