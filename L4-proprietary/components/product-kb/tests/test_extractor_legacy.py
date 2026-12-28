"""回归测试：旧版 OLE2 .doc/.xls 与 Confluence RFC822 邮件的标准提取路由。

背景（2026-12-28）：45 个历史 .doc + 3 个 .xls 曾只能靠一次性 soffice 脚本入库，
标准提取器对 OLE2/RFC822 返回空，全量 rebuild 会变哑资产。本测试固定权威转换
与邮件解析路径，确保未来 rebuild 可复现。纯逻辑用例不依赖 soffice；真实 OLE2
转换仅在 soffice 存在时跑。
"""
import os
import sys
import email
from email.message import EmailMessage
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from product_kb.io import TextExtractor  # noqa: E402


# ---------- RFC822 邮件解析（纯逻辑，构造内存邮件落临时文件） ----------

def _write_qp_html_mail(tmp_path: Path) -> str:
    """构造一封 Confluence 风格 quoted-printable HTML 邮件。"""
    msg = EmailMessage()
    msg["Message-ID"] = "<abc@confluence>"
    msg["MIME-Version"] = "1.0"
    # set_content 会负责 quoted-printable/base64 与 multipart 头
    msg.set_content("纯文本备用正文", subtype="plain", charset="utf-8")
    msg.add_alternative(
        "<html><body><h1>威胁感知SDK集成文档</h1><p>中国银行 5.1.2 SP4 维护手册</p></body></html>",
        subtype="html", charset="utf-8",
    )
    p = tmp_path / "conv.doc"
    p.write_bytes(bytes(msg))
    return str(p)


def test_looks_rfc822_detects_mail_headers():
    head = b"Message-ID: <x@y>\r\nMIME-Version: 1.0\r\nContent-Type: multipart/"
    assert TextExtractor._looks_rfc822(head) is True


def test_looks_rfc822_rejects_ole2_and_html():
    assert TextExtractor._looks_rfc822(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1rest") is False
    assert TextExtractor._looks_rfc822(b"<html><body>") is False


def test_extract_rfc822_prefers_html_and_strips_tags(tmp_path):
    path = _write_qp_html_mail(tmp_path)
    text = TextExtractor.extract_text(path)
    assert text is not None
    assert "威胁感知SDK集成文档" in text
    assert "<" not in text  # HTML 标签已剥离
    assert "中国银行" in text


# ---------- 文件头路由（不依赖 soffice，验证不抛异常 / fail-closed） ----------

def test_ole2_without_soffice_returns_empty_not_raise(tmp_path, monkeypatch):
    """OLE2 .doc 在 soffice 不可用时必须 fail-closed 返回空串，绝不造假文本/抛异常。"""
    monkeypatch.setattr(TextExtractor, "_soffice_bin", staticmethod(lambda: None))
    p = tmp_path / "old.doc"
    p.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 200)
    assert TextExtractor.extract_text(str(p)) == ""


def test_ole2_xls_routes_to_soffice(tmp_path, monkeypatch):
    """OLE2 .xls 必须路由到 soffice csv 转换（捕获调用参数）。"""
    calls = {}

    def fake_convert(path, to_filter):
        calls["filter"] = to_filter
        return "编写者 | 测试场景 | 结果"

    monkeypatch.setattr(TextExtractor, "_convert_via_soffice", staticmethod(fake_convert))
    p = tmp_path / "legacy.xls"
    p.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100)
    text = TextExtractor.extract_text(str(p))
    assert "测试场景" in text
    assert calls["filter"].startswith("csv")


# ---------- 密文守卫不回退（回归 2026-12-28 密钥入库风险） ----------

def test_ciphertext_body_not_extracted(tmp_path):
    """超长 base64 密文（无中文）必须被密文守卫拦截，不进 RAG。"""
    import base64
    blob = base64.b64encode(b"\x01\x02secret-key-material" * 8)  # >=48 连写 token
    p = tmp_path / "body.json"
    p.write_bytes(blob)
    assert TextExtractor.extract_text(str(p)) == ""


# ---------- 真实 OLE2 转换（仅 soffice 可用时） ----------

@pytest.mark.skipif(TextExtractor._soffice_bin() is None,
                    reason="soffice/libreoffice 不可用")
def test_real_soffice_roundtrip(tmp_path):
    """端到端：用 soffice 造一个最小 OLE2 .doc 再由提取器读回（验证 filter 名正确）。"""
    import subprocess, shutil
    soffice = TextExtractor._soffice_bin()
    # 先写一个 html，soffice 转成 .doc（OLE2），再让提取器转回文本
    src = tmp_path / "seed.html"
    src.write_text("<html><body><p>梆梆安全 维护手册 验收测试</p></body></html>",
                   encoding="utf-8")
    subprocess.run([soffice, "--headless", "--convert-to", "doc",
                    "--outdir", str(tmp_path), str(src)],
                   capture_output=True, timeout=120)
    doc = tmp_path / "seed.doc"
    if not doc.exists():
        pytest.skip("soffice 未能生成 OLE2 .doc")
    head = doc.read_bytes()[:8]
    assert head == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    text = TextExtractor.extract_text(str(doc))
    assert text and "维护手册" in text
