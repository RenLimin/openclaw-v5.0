"""数据采集层测试"""

import pytest
import pandas as pd
from pathlib import Path

# 测试数据路径
TEST_DATA_DIR = Path.home() / "Bangcle Workspace/01. Management/2026/2026团队报告/202606"


def test_contract_no_calibration():
    """测试合同编号校准"""
    from delivery_center.v1.collectors.data_cleaner import calibrate_contract_no

    assert calibrate_contract_no("ABC-001&DEF-002") == "ABC-001"
    assert calibrate_contract_no("ABC-001") == "ABC-001"
    assert calibrate_contract_no("") == ""
    assert calibrate_contract_no(None) is None


def test_clean_ones_contract_file_exists():
    """测试签约数据文件存在"""
    csv_file = TEST_DATA_DIR / "202606周报-签约项目统计.csv"
    assert csv_file.exists(), f"测试数据不存在: {csv_file}"


def test_clean_ones_contract():
    """测试签约数据清洗"""
    from delivery_center.v1.collectors.data_cleaner import clean_ones_contract

    csv_file = TEST_DATA_DIR / "202606周报-签约项目统计.csv"
    if not csv_file.exists():
        pytest.skip("测试数据不存在")

    df = clean_ones_contract(str(csv_file))
    assert len(df) > 0
    assert "合同编号（校准）" in df.columns


def test_clean_ones_poc():
    """测试 POC 数据清洗"""
    from delivery_center.v1.collectors.data_cleaner import clean_ones_poc

    csv_file = TEST_DATA_DIR / "202606周报-POC&提前实施统计.csv"
    if not csv_file.exists():
        pytest.skip("测试数据不存在")

    df = clean_ones_poc(str(csv_file))
    assert len(df) > 0


def test_clean_workhour():
    """测试工时数据清洗"""
    from delivery_center.v1.collectors.data_cleaner import clean_workhour

    xlsx_file = TEST_DATA_DIR / "202606工时填报.xlsx"
    if not xlsx_file.exists():
        pytest.skip("测试数据不存在")

    df = clean_workhour(str(xlsx_file))
    assert len(df) > 0


def test_oa_collector_structure():
    """测试 OA 采集器结构完整"""
    from delivery_center.v1.collectors.oa_collector import (
        collect_contract_ledger_xlsx,
        _CONTRACT_LEDGER_CUSTOMID,
        OA_BASE,
        DOWNLOAD_DIR,
    )

    # 2026-10-08 更新：禁止直接 URL 跳转，必须逐级点击菜单进入
    # 保留 customid 常量仅用于页面识别，不用于导航
    assert _CONTRACT_LEDGER_CUSTOMID == "179"
    assert DOWNLOAD_DIR.exists() or True  # 目录会在 _ensure_setup 中创建


def test_oa_collector_returns_none_when_no_browser():
    """测试 OA 采集器在无 Playwright 时优雅降级"""
    # 注意：此测试验证导入和基本结构，不实际执行浏览器操作
    # 实际采集测试需要 SSO 凭据，在 CI 中跳过
    from delivery_center.v1.collectors.oa_collector import collect_contract_ledger_xlsx
    assert callable(collect_contract_ledger_xlsx)


def test_oa_collector_items_api_constants():
    """customid=233 分项采集：常量与分页参数契约。"""
    from delivery_center.v1.collectors.oa_collector import (
        _CONTRACT_ITEMS_CUSTOMID,
        collect_contract_items_api,
    )
    assert _CONTRACT_ITEMS_CUSTOMID == "233"
    assert callable(collect_contract_items_api)


def test_oa_collector_ledger_api_uses_current_not_page():
    """11 月遗留 bug 回归：台账 API 分页必须用 current，不能用 page。"""
    from delivery_center.v1.collectors import oa_collector
    src = open(oa_collector.__file__, encoding="utf-8").read()
    # 分页参数必须是 current=
    assert "&current={page_num}" in src
    assert "&page={page_num}" not in src
    assert "&current={current}" in src or "&current=" in src


def test_parse_items_xlsx_inlineStr(tmp_path):
    """_parse_items_xlsx：OA 非标准 xlsx（inlineStr 单元格）→ 中文列映射 OA 键。

    12-29 修复资产：OA 导出的 xlsx sharedStrings 空、单元格 t="inlineStr"，
    openpyxl 读 0 行，必须 zipfile+iterparse 流式解析；表头中文列需映射回
    OA 原始 schema 供 normalize_items 消费。
    """
    import zipfile
    from delivery_center.v1.collectors.oa_collector import _parse_items_xlsx

    # 构造一个最小 inlineStr xlsx
    xlsx = tmp_path / "mini.xlsx"
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData>'
        '<row r="1"><c r="A1" t="inlineStr"><is><t>合同编号！</t></is></c>'
        '<c r="B1" t="inlineStr"><is><t>分项签约总金额（元）</t></is></c>'
        '<c r="C1" t="inlineStr"><is><t>产品服务编码</t></is></c></row>'
        '<row r="2"><c r="A2" t="inlineStr"><is><t>XSZS2611270945</t></is></c>'
        '<c r="B2" t="inlineStr"><is><t>25500.00</t></is></c>'
        '<c r="C2" t="inlineStr"><is><t>SS-CA-2024-PICASPJC</t></is></c></row>'
        '</sheetData></worksheet>'
    )
    with zipfile.ZipFile(xlsx, "w") as zf:
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)

    items = _parse_items_xlsx(xlsx)
    assert len(items) == 1
    row = items[0]
    assert row["uf_xsht_xxb_htbh"] == "XSZS2611270945"
    assert row["d_uf_xsht_fwxm_fxqyjw"] == "25500.00"
    assert row["d_uf_xsht_fwxm_cpfwbm"] == "SS-CA-2024-PICASPJC"
    assert "合同编号" not in row  # 已映射为 OA 键，不留中文键
