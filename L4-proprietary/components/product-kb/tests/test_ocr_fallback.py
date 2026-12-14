"""回归测试：扫描图片型 PDF 的 OCR 兜底 + 中文 FTS trigram 命中。

背景（2026-12-14）：36 篇软著/专利/检测报告为扫描图片型 PDF（pypdf 提取为空），
TextExtractor 新增 OCR fallback（pymupdf 渲染 + tesseract chi_sim）。
FTS 用 trigram 分词，OCR 文本含字间空格也能命中中文关键词。
"""
import os
import sys
import sqlite3
import tempfile
from pathlib import Path

import pytest
import re

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from product_kb.io import TextExtractor  # noqa: E402


def _has_tesseract():
    return TextExtractor._tesseract_bin() is not None


@pytest.mark.skipif(not _has_tesseract(), reason="tesseract 不可用")
def test_ocr_fallback_extracts_certificate_text():
    """扫描 PDF 应通过 OCR 提取出中文证书内容（非空且含登记号）。"""
    pdf = Path(__file__).parent / "fixtures" / "scan_cert_sample.pdf"
    if not pdf.exists():
        pytest.skip("缺少扫描件夹具")
    text = TextExtractor.extract_text(str(pdf))
    assert text and len(text.strip()) >= 20


@pytest.mark.skipif(not _has_tesseract(), reason="tesseract 不可用")
def test_ocr_fallback_has_chinese_keyword():
    pdf = Path(__file__).parent / "fixtures" / "scan_cert_sample.pdf"
    if not pdf.exists():
        pytest.skip("缺少扫描件夹具")
    text = TextExtractor.extract_text(str(pdf))
    # 证书典型关键词（OCR 输出含字间空格如"著 作 权"，用容忍空格的正则断言）
    for kw in ("著作权", "登记证", "10952424"):
        pat = "".join(c + r"\s?" for c in kw)
        assert re.search(pat, text), f"关键词 {kw} 未在 OCR 文本中找到"


def test_fts_trigram_chinese_hit():
    """trigram 分词下，连续中文与长串（登记号）可 FTS 命中。

    注：OCR 文本含字间空格（如"证 书 号"）时 trigram 无法跨空格组 3-gram，
    但连续中文段落/数字串均可命中——对比 unicode61 对中文空格文本完全不可查，
    trigram 是显著改进（2026-12-14 实测：ai-kb 重建后著作权 92/达梦 12 命中）。
    """
    db = sqlite3.connect(":memory:")
    db.execute("CREATE VIRTUAL TABLE chunk_fts USING fts5(text, tokenize='trigram')")
    db.execute("INSERT INTO chunk_fts (rowid, text) VALUES (1, ?)",
               ("计算机软件著作权登记证书 证书号:软著登字第10952424号",))
    n = db.execute("SELECT COUNT(*) FROM chunk_fts WHERE chunk_fts MATCH ?",
                   ("著作权",)).fetchone()[0]
    assert n >= 1
    n2 = db.execute("SELECT COUNT(*) FROM chunk_fts WHERE chunk_fts MATCH ?",
                    ("10952424",)).fetchone()[0]
    assert n2 >= 1
    db.close()
