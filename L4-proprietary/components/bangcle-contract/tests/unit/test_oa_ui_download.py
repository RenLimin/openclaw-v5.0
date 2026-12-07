"""services.oa.ui_download 纯函数单测（不联网/不起浏览器）。"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from services.oa.ui_download import _norm_no, _magic_ok, OaUiDownloadError  # noqa: E402


def test_norm_no_strips_separators_and_uppercases():
    assert _norm_no("kj190926043") == "KJ190926043"
    assert _norm_no(" KJ-190926 043 ") == "KJ190926043"
    assert _norm_no("KJ200624019BC2 (1).pdf") == "KJ200624019BC21PDF"
    assert _norm_no("") == ""
    assert _norm_no(None) == ""


def test_norm_no_substring_gate():
    # 期望合同号必须作为连续子串出现在归一化文件名中
    assert _norm_no("KJ190926043BC.pdf").find(_norm_no("KJ190926043")) >= 0
    assert _norm_no("KJ190927046.pdf").find(_norm_no("KJ190926043")) < 0


def test_magic_ok_known_formats():
    assert _magic_ok(b"PK\x03\x04rest", "x.docx")
    assert _magic_ok(b"PK\x03\x04rest", "x.zip")
    assert _magic_ok(b"\xd0\xcf\x11\xe0rest", "x.doc")
    assert _magic_ok(b"%PDF-1.4rest", "x.pdf")
    assert _magic_ok(b"\x89PNG\r\n\x1a\nrest", "x.png")
    assert _magic_ok(b"\xff\xd8\xff\xe0rest", "x.jpg")


def test_magic_rejects_login_html_and_empty():
    assert not _magic_ok(b"", "x.pdf")
    # 泛微会话失效时返回的是登录跳转 HTML，不得采信为文档
    assert not _magic_ok(b"<!DOCTYPE html><html>login", "x.pdf")
    assert not _magic_ok(b"<html><script>window.location='/login'</script>", "x.docx")


def test_error_is_runtime_error():
    assert issubclass(OaUiDownloadError, RuntimeError)
