"""canvas_staging 单测：不触网、不写真实 home（tmp_path 注入根）。"""
from __future__ import annotations

import json
from pathlib import Path

from services.oa.enhance.canvas_staging import (
    doc_id_for, remark_to_html, stage_remark_canvas,
)

REMARK = """【审批建议】退回补充（待人工复核）
合同：智马达加固合同（890495，82496.00 元，智马达汽车有限公司）
提示项（不阻断）：
1. 合同编号暂缺（归档时生成，非阻断项）
R4 关联履约追溯（续约/续签）：关注（ONES 实时 2026-12-02 15:55:38，原合同 未解析到）
1. [关注] 单据未填原合同号；按客户名反查到最可能的前序项目 **SSXM-2025-1203-3712**，**请人工确认**
   （完整条款表+风险点见 contract-review-890495.md）
---
> 溯源链：OA workflowid=757 单据 890495 → 本备注
> 【已验证 2026-12-02｜OA 单据 890495】合同名称/金额
"""


def test_doc_id_stable():
    assert doc_id_for("890495") == "cv_oa_757_890495"


def test_render_html_subset():
    h = remark_to_html(REMARK, title="T", banner="B")
    assert '<div class="verdict warn">' in h
    assert "退回补充" in h
    assert "<ol>" in h and "<li>" in h
    assert "<blockquote>" in h and "溯源链" in h
    assert "<strong>SSXM-2025-1203-3712</strong>" in h
    assert "请人工确认" in h
    assert "<p class=\"banner\">B</p>" in h
    # 缩进续行并入同一条 li
    assert "contract-review-890495.md" in h
    # 分隔线不产生内容
    assert "<hr" not in h


def test_stage_writes_bundle_and_idempotent(tmp_path: Path):
    r1 = stage_remark_canvas(request_id="890495", remark_md=REMARK,
                             title="890495", banner="b", root=tmp_path)
    assert r1["staged"] is True
    assert r1["id"] == "cv_oa_757_890495"
    d = tmp_path / "cv_oa_757_890495"
    assert (d / "index.html").exists()
    man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    assert man["kind"] == "html_bundle"
    assert man["surface"] == "assistant_message"
    assert man["retentionScope"] == "session"
    assert man["entryUrl"].endswith("/cv_oa_757_890495/index.html")
    first_html = (d / "index.html").read_text(encoding="utf-8")
    # 幂等：再 stage 同 rid，目录复用、id 不变
    r2 = stage_remark_canvas(request_id="890495", remark_md=REMARK,
                             title="890495", banner="b", root=tmp_path)
    assert r2["id"] == r1["id"]
    assert (d / "index.html").read_text(encoding="utf-8") == first_html


def test_root_missing_returns_not_staged(tmp_path: Path):
    r = stage_remark_canvas(request_id="x", remark_md=REMARK, title="t",
                            root=tmp_path / "nope")
    assert r["staged"] is False
    assert "canvas_root_missing" in r["reason"]


def test_html_escaped_against_injection(tmp_path: Path):
    evil = "【审批建议】同意\n1. <script>alert(1)</script> & <img src=x onerror=1>\n> q"
    h = remark_to_html(evil)
    assert "<script>" not in h
    assert "&lt;script&gt;" in h
    assert "onerror=1" not in h.replace("onerror=1", "")  # 尖括号已转义
    assert "&lt;img src=x onerror=1&gt;" in h
