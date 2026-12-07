"""services.oa.ledger 纯函数单测（无网络）。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from services.oa.ledger import extract_billids, parse_search_results

def test_extract_billids_href():
    assert extract_billids('<a href="https://oa.bangcle.com/spa/cube/index.html#/main/cube/card?type=0&modeId=112&billid=15134">X</a>') == ['15134']

def test_extract_billids_onclick():
    assert extract_billids("onclick='openCard(15134)'") == ['15134']

def test_extract_billids_dedup():
    assert extract_billids("billid=1 billid=1 billid=2") == ['1', '2']

def test_extract_billids_empty():
    assert extract_billids("no billid here") == []

def test_parse_search_results():
    html = ('<a href="/card?billid=15134" onclick="openCard(15134)">XSZS2609020659</a>'
            '<a href="/card?billid=15135">XSZS2609020660</a>')
    rows = parse_search_results(html)
    assert len(rows) == 2
    assert rows[0]["contract_no"] == "XSZS2609020659"
    assert rows[0]["billid"] == "15134"
    assert rows[1]["billid"] == "15135"

def test_parse_search_results_no_hits():
    assert parse_search_results("<html>nothing</html>") == []

# ---- fail-closed 修复（2026-12-06）：禁止模糊首条兜底 / 张冠李戴 ----
import pytest
from services.oa.ledger import select_exact_billid, LedgerError, _norm_no

def test_norm_no_strips_separators_and_cases():
    assert _norm_no(" kj-190926043 脱敏 ") == "KJ190926043"

def test_select_exact_when_only_default_ledger_list():
    # 销售台账筛选未生效时返回默认首页（与 KJ 查询号无关），必须报错而非取首条 15318
    default_rows = [
        {"contract_no": "XSZS2612040977", "billid": "15318", "title": "XSZS2612040977尹良"},
        {"contract_no": "通号-加固系列-2026", "billid": "676", "title": "通号"},
    ]
    with pytest.raises(LedgerError):
        select_exact_billid("KJ190926043", default_rows)

def test_select_exact_unique_hit_in_title():
    rows = [
        {"contract_no": "XSZS000", "billid": "1", "title": "无关"},
        {"contract_no": "", "billid": "24879", "title": "KJ190926043脱敏"},
    ]
    assert select_exact_billid("KJ190926043", rows) == "24879"

def test_select_exact_same_billid_multirow_ok():
    # 同一 billid 出现两行（卡片+流程标题）不算歧义
    rows = [
        {"contract_no": "XSZS2609020659", "billid": "15134", "title": "XSZS2609020659"},
        {"contract_no": "销售合同概算流程", "billid": "15134", "title": "XSZS2609020659"},
    ]
    assert select_exact_billid("XSZS2609020659", rows) == "15134"

def test_select_exact_multi_billid_ambiguous_raises():
    rows = [
        {"contract_no": "KJ190926043", "billid": "100", "title": ""},
        {"contract_no": "KJ190926043", "billid": "200", "title": ""},
    ]
    with pytest.raises(LedgerError):
        select_exact_billid("KJ190926043", rows)

def test_select_exact_empty_matches_raises():
    with pytest.raises(LedgerError):
        select_exact_billid("KJ190926043", [])
