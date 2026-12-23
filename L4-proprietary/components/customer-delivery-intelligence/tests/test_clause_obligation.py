"""F6 条款接线 + F7 履约义务接线单测（纯函数，不碰网络/大数据）。

覆盖（GAP-ASSESSMENT 2026-12-23，owner 批准）：
- parse_contract_text：合同全文 → CDI 九维映射；空文本 None；不臆造（无原文不填）
- obligations_from_items / classify_cdi_obligations：分项 → 义务 → 收入方法判定
- 复用 L3 contract-management 与 bdms ones_supplement（不复制解析规则）
"""
from __future__ import annotations

import pytest

from runner.clause_source import parse_contract_text
from runner.items_source import line_items_to_item_rows
from bdms.modules.revenue_forecast.ones_supplement import (
    obligations_from_items,
    classify_cdi_obligations,
)
from runner.models import LineItem


def _li(code, name, amt):
    return LineItem(productCode=code, productName=name, qty=1.0, amount=amt,
                    listPrice=amt, sourceUri="file:///f.json#k")


SAMPLE = """甲方：交通银行股份有限公司
乙方：北京梆梆安全科技有限公司
第一条 合同标的：移动应用合规软件V3.0 三套。
第三条 合同总金额：人民币壹佰叁拾万元整。
第五条 付款方式：合同签订后15个工作日内一次性支付全额款项。
第七条 验收标准：乙方在软件产品运达3个工作日内开箱验货，甲方签署产品收据。
第十条 违约责任：逾期交付按日支付违约金，累计不超过5%。
第十二条 知识产权：交付物知识产权归甲方所有。
质保期：自验收合格之日起12个月。
"""


def test_parse_contract_text_nine_dimensions():
    r = parse_contract_text(SAMPLE)
    assert r is not None
    assert r["parserVersion"].startswith("L3-contract-parser")
    # 九维映射关键字段
    assert len(r["scope"]["deliverables"]) >= 1       # 合同标的
    assert r["acceptance"]["criteria"]                # 验收标准原文
    assert r["payment"]["method"] == "一次性付款"     # 付款条件
    assert r["ipAndData"]["ownership"]                # 知识产权
    assert len(r["clauseExtracts"]) >= 5              # 条款原文摘录血缘
    assert any("验收标准" == x["clauseNo"] for x in r["clauseExtracts"])


def test_parse_contract_text_empty_returns_none():
    assert parse_contract_text("") is None
    assert parse_contract_text("   ") is None
    assert parse_contract_text(None) is None


def test_obligations_from_items_groups_by_sku():
    items = [
        _li("SD-1", "合规软件", 100),
        _li("SD-1", "合规软件", 50),    # 同编码两行 → 汇总
        _li("SD-2", "测评软件", 200),
    ]
    rows = line_items_to_item_rows(items, "HT-1")
    obs = obligations_from_items(rows, category_code="11")
    by_sku = {o.product_code: o.amount for o in obs}
    assert by_sku == {"SD-1": 150.0, "SD-2": 200.0}


def test_classify_cdi_obligations_software_955():
    items = [_li("SD-MACP-3.0-EA", "移动应用合规软件", 1000000)]
    rows = line_items_to_item_rows(items, "HT-1")
    obs = obligations_from_items(rows, category_code="11")
    cl = classify_cdi_obligations(obs, category_code="11")
    assert len(cl) == 1
    o = cl[0]
    assert o.revenue_method == "软件产品95/5"          # 软件产品含维保政策
    assert o.amount == 1000000.0
    assert o.confidence in ("high", "med")             # 有信号，非 unknown


def test_classify_no_signal_fail_closed():
    """无合同类别信号 + 非软件 → unknown/人工（fail-closed 不臆造方法）。"""
    items = [_li("SVC-X", "咨询服务", 50000)]
    rows = line_items_to_item_rows(items, "HT-9")
    obs = obligations_from_items(rows, category_code="99")  # 未知类别
    cl = classify_cdi_obligations(obs, category_code="99")
    o = cl[0]
    assert o.confidence == "unknown" or o.revenue_method == ""
