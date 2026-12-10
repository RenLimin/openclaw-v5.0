"""v1.13：OA 流程附件审计器 — 真实附件判定（wea-upload-list DOM 结构）。

背景：旧脚本「找第一个文件链接就点」把页面残留元素当附件，
4 个 OA 流程批量下载全部抓到同名 KJ190926043BC.zip。
本测试用黄金夹具（不触网）锁定判空/提取逻辑：
- 空 wea-upload-list → attachments: []（无附件 ≠ 抓取失败）
- 含文件项的 list → 提取文件名 + href
- 相关资源链接独立归类
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.oa.enhance.workflow_audit import extract_wea_upload_items


def test_v113_empty_upload_list_no_attachments():
    """空 wea-upload-list（实测 282101/282109/320032 形态）→ 无附件。"""
    assert extract_wea_upload_items("") == []
    assert extract_wea_upload_items('<div class="wea-upload-list" style="padding: 0px;"></div>') == []
    assert extract_wea_upload_items('<div class="wea-upload-list"></div>') == []


def test_v113_upload_list_with_item_extracts_name_and_href():
    """含文件项的 upload-list → 提取文件名与下载链接。"""
    html = (
        '<div class="wea-upload-list"><div class="wea-upload-item">'
        '<span>验收意见.pdf</span><a href="/dl?id=1">下载</a>'
        '</div></div>'
    )
    items = extract_wea_upload_items(html)
    assert len(items) == 1
    assert items[0]["name"] == "验收意见.pdf"
    assert items[0]["href"] == "/dl?id=1"


def test_v113_upload_list_multiple_items():
    """多附件项全部提取。"""
    html = (
        '<div class="wea-upload-list">'
        '<div class="wea-upload-item"><span>名称变更证明(1).pdf</span></div>'
        '<div class="wea-upload-item"><span>KJ190926043BC.zip</span></div>'
        '</div>'
    )
    items = extract_wea_upload_items(html)
    assert [i["name"] for i in items] == ["名称变更证明(1).pdf", "KJ190926043BC.zip"]


def test_v113_whitespace_only_list_is_empty():
    """只含空白/注释的 list 仍视为空（防 innerHTML 带格式串误判）。"""
    assert extract_wea_upload_items('<div class="wea-upload-list">\n  \n</div>') == []


def test_v113_non_upload_html_ignored():
    """无关 HTML（页面残留元素）不被当作附件。"""
    html = '<div class="wea-upload-container" style="display:none"><span>上传附件</span></div>'
    assert extract_wea_upload_items(html) == []
