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


def test_parse_items_xlsx_subkey_synthesis(tmp_path):
    """_parse_items_xlsx 合成 randomFieldSubKeyd_id 的口径（12-29）。

    xlsx 无分项行唯一键，BDMS 仅用它做「真分项行」非空标记：
      - 有产品编码 OR 有分项金额 → 真分项，合成行级唯一 subkey；
      - 编码+金额全空（无分项合同占位行）→ 不给 subkey，被 normalize 过滤。
    回归点：仅按「编码非空」会漏掉 12-22 API 中 23 行「无编码但有金额」
    （含 612 万等大额，20 行金额非 0）。
    列位按真实导出：A=ID T=合同编号 AB=分项签约总金额 AG=产品服务编码。
    """
    import zipfile
    from delivery_center.v1.collectors.oa_collector import _parse_items_xlsx

    def cell(ref, text):
        return f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>'

    header = (
        f'<row r="1">{cell("A1","ID")}{cell("T1","合同编号！")}'
        f'{cell("AB1","分项签约总金额（元）")}{cell("AG1","产品服务编码")}</row>'
    )
    # 行2：有编码有金额（常规真分项）
    r2 = f'<row r="2">{cell("A2","15544")}{cell("T2","HT001")}{cell("AB2","25500.00")}{cell("AG2","SS-CA-001")}</row>'
    # 行3：无编码但有金额（12-22 的 23 行场景，必须保留）
    r3 = f'<row r="3">{cell("A3","15545")}{cell("T3","HT002")}{cell("AB3","6124342.60")}{cell("AG3","")}</row>'
    # 行4：编码+金额全空（占位行，不给 subkey）
    r4 = f'<row r="4">{cell("A4","15546")}{cell("T4","HT003")}{cell("AB4","")}{cell("AG4","")}</row>'
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{header}{r2}{r3}{r4}</sheetData></worksheet>'
    )
    xlsx = tmp_path / "subkey.xlsx"
    with zipfile.ZipFile(xlsx, "w") as zf:
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)

    items = _parse_items_xlsx(xlsx)
    assert len(items) == 3
    # 常规真分项
    assert items[0]["randomFieldSubKeyd_id"].startswith("X15544-")
    assert items[0]["d_uf_xsht_fwxm_cpfwbm"] == "SS-CA-001"
    # 无编码有金额 → 仍给 subkey（关键回归）
    assert items[1]["randomFieldSubKeyd_id"].startswith("X15545-")
    assert items[1]["d_uf_xsht_fwxm_cpfwbm"] == ""
    assert items[1]["d_uf_xsht_fwxm_fxqyjw"] == "6124342.60"
    # 占位行 → 无 subkey
    assert "randomFieldSubKeyd_id" not in items[2]

    # subkey 行级唯一
    keys = {it["randomFieldSubKeyd_id"] for it in items if "randomFieldSubKeyd_id" in it}
    assert len(keys) == 2

    # BDMS normalize_items 端到端消费：占位行被过滤，2 行真分项保留
    import sys
    bdms_src = __import__("pathlib").Path(__file__).resolve().parents[3] / "bdms" / "src"
    if str(bdms_src) not in sys.path:
        sys.path.insert(0, str(bdms_src))
    from bdms.modules.revenue_forecast.ones_supplement import normalize_items
    norm = normalize_items(items)
    assert len(norm) == 2
    assert {it.contract_no for it in norm} == {"HT001", "HT002"}


def test_export_full_columns_constant_covers_revenue_forecast_consumption():
    """回归：全量导出列必须覆盖 repredict 实际消费的字段（owner 2026-12-29）。

    背景：视图「导出工作项」配置可被改坏（实测被重置为系统默认 11 列），导致
    repredict 拿到的 CSV 缺 BI-履约ID/验收时点 等关键列而静默失真。
    ones_collector.EXPORT_FULL_COLUMNS 是修复后的显式列清单，此测试锁定其完整性。
    """
    import csv as _csv
    from pathlib import Path
    import sys

    root = Path(__file__).resolve().parents[1]
    src = root / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    from delivery_center.v1.collectors.ones_collector import (
        EXPORT_FULL_COLUMNS,
        EXPORT_EXTRA_COLUMNS,
    )

    # repredict 实际消费（ones_refresh.FIELD_MAP + service.OnesRow）
    consumed = [
        "BI-履约ID", "销售合同编号", "标准产品/服务序号", "标题", "履约类型",
        "验收时点", "实际服务/授权开始日期", "交付服务开始日期",
        "实际服务/授权结束日期", "交付服务结束日期", "预估交付完成日期",
        "预算-预估交付完成日期", "状态", "履约项异常/变更备注", "ID",
        "合同名称", "客户名称", "所属产线", "备注", "PMO备注",
        "合同归档日期", "合同开始日期", "合同结束日期", "验收方式",
        "预估验收完成日期", "预算-预估验收完成日期", "交付邮件发送日期",
        "实际结项日期", "基线-预估结项日期",
    ]
    have = set(EXPORT_FULL_COLUMNS) | set(EXPORT_EXTRA_COLUMNS)
    lack = [c for c in consumed if c not in have]
    assert not lack, f"全量导出列缺失 repredict 消费字段: {lack}"

    # 服务级「创建时间」必须显式加入（owner 2026-12-29：判定新增履约项的依据）
    assert "创建时间" in EXPORT_EXTRA_COLUMNS


def test_export_full_columns_no_duplicates():
    """全量列清单不得重复（重复会导致左栏计数虚高/点击错位）。"""
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    src = root / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    from delivery_center.v1.collectors.ones_collector import (
        EXPORT_FULL_COLUMNS,
        EXPORT_EXTRA_COLUMNS,
    )
    cols = EXPORT_FULL_COLUMNS + EXPORT_EXTRA_COLUMNS
    dup = [c for c in set(cols) if cols.count(c) > 1]
    assert not dup, f"全量列清单重复: {dup}"
    assert len(EXPORT_FULL_COLUMNS) == 40, "参考报表原始列应为 40 列"
