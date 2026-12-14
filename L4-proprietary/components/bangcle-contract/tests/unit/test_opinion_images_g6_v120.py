"""v1.20 G6：审批意见图片附件提取（892522/892523 人工截图证据不再静默丢弃）。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.oa.approval_log import (
    normalize_opinion, extract_opinion_images, build_approval_chain)
from services.oa.enhance.note_types import read_chain_entries_from_raw


def test_normalize_opinion_still_pure_text():
    """既有行为不变：去标签纯文本（图片引用不混入文本）。"""
    html = ("请确认验收邮箱<a>op@picopi.cn</a>&nbsp;可回复"
            '<img src="/weaver/weaver.file.FileDownload?fileid=abc123">验收邮件')
    assert normalize_opinion(html) == "请确认验收邮箱op@picopi.cn 可回复验收邮件"


def test_extract_opinion_images_filedownload():
    """提取 FileDownload 图片引用（892523 形态）。"""
    html = '<img src="/weaver/weaver.file.FileDownload?fileid=a40fd102f3c4f9123deb">'
    imgs = extract_opinion_images(html)
    assert len(imgs) == 1
    assert "fileid=a40fd102f3c4f9123deb" in imgs[0]


def test_extract_opinion_images_multiple_dedup():
    """多图 + 去重 + 无图返回空。"""
    html = ('<img src="/weaver/weaver.file.FileDownload?fileid=1">'
            '<img src="/weaver/weaver.file.FileDownload?fileid=2">'
            '<img src="/weaver/weaver.file.FileDownload?fileid=1">')
    imgs = extract_opinion_images(html)
    assert len(imgs) == 2
    assert extract_opinion_images("纯文本无图") == []


def test_build_approval_chain_carries_images():
    """build_approval_chain 将图片引用并入 ApprovalEntry.opinion_images。"""
    chain = build_approval_chain(
        "892523",
        {"workflowid": "wf_916", "txStatus": "1", "creatorNodeId": "1",
         "userId": "u1"},
        [{
            "log_nodename": "部门经理", "displayname": "焦姣",
            "displayid": "2", "displaydepname": "安全部",
            "operationname": "退回", "logid": "L1",
            "log_operatedate": "2026-12-14", "log_operatetime": "13:28:00",
            "receiveUser": "", "log_remarkHtml": (
                '<img src="/weaver/weaver.file.FileDownload?fileid=x1">退回补充'),
        }],
    )
    e = chain.entries[0]
    assert e.opinion == "退回补充"
    assert len(e.opinion_images) == 1
    assert "fileid=x1" in e.opinion_images[0]


def test_read_chain_entries_from_raw_extracts_images(tmp_path):
    """read_chain_entries_from_raw：xhrs 含图片的审批条目提取 opinion_images。"""
    raw = tmp_path / "892523" / "xhrs.json"
    raw.parent.mkdir(parents=True)
    xhrs = [{
        "url": "https://oa.bangcle.com/api/getRequestLogList?requestid=892523",
        "body": json.dumps({"loglist": [{
            "log_nodename": "部门经理", "displayname": "焦姣",
            "operationname": "退回", "log_operatedate": "2026-12-14",
            "log_operatetime": "13:28:00", "logid": "L1", "receiveUser": "",
            "log_remarkHtml": (
                '<img src="/weaver/weaver.file.FileDownload?fileid=png1">'
                '请明确质保期<img src="/weaver/weaver.file.FileDownload?fileid=png2">'),
        }]}),
    }]
    raw.write_text(json.dumps(xhrs), encoding="utf-8")
    entries = read_chain_entries_from_raw(tmp_path, "892523")
    assert len(entries) == 1
    e = entries[0]
    assert e["opinion"] == "请明确质保期"
    assert len(e["opinion_images"]) == 2
