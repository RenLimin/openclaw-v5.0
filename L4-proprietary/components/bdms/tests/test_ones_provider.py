"""ONES Provider 测试：读「签约项目统计」CSV → 合同号 → 日期/状态映射。"""
import csv
import os
from pathlib import Path
import pytest

from bdms.modules.revenue_forecast.providers.ones_provider import OnesProvider


@pytest.fixture
def ones_csv(tmp_path):
    """构造最小签约项目统计 CSV（对齐真实列头）。"""
    p = tmp_path / "签约项目统计.csv"
    cols = ["BI履约ID", "客户名称", "销售合同编号", "合同名称", "状态",
            "预估交付完成日期", "预算-预估交付完成日期", "预估验收完成日期", "实际结项日期"]
    rows = [
        ["F1", "客户A", "XSZS2503030090", "光大合同", "实施未开始", "", "", "2026-12-31", ""],
        ["F2", "客户B", "XSZS2509250733", "固件合同", "已结项", "2026-10-15", "2026-10-01", "2026-10-20", "2026-10-18"],
        ["F3", "客户C", "XSZS2604220262-3", "川行合同", "进行中", "", "", "2027-01-15", ""],
        ["", "客户D", "XSZS2699999999", "无BI履约ID", "实施未开始", "", "", "", ""],
    ]
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    return p


def test_fetch_maps_contract_to_dates(ones_csv):
    p = OnesProvider(csv_path=ones_csv)
    data = p.fetch(obligation_ids=[], year=2026)
    # 合同号精确匹配
    assert data["XSZS2503030090"]["est_accept_date"] == "2026-12-31"
    assert data["XSZS2503030090"]["status"] == "实施未开始"
    # 已结项：有实际结项日期
    d = data["XSZS2509250733"]
    assert d["actual_close_date"] == "2026-10-18"
    assert d["est_accept_date"] == "2026-10-20"
    # 变体后缀归一化：XSZS2604220262-3 → XSZS2604220262
    assert "XSZS2604220262" in data
    # 无 BI履约ID 的也按合同号收录
    assert "XSZS2699999999" in data


def test_status_ready_with_cache(ones_csv):
    p = OnesProvider(csv_path=ones_csv)
    st = p.get_status()
    assert st.status == "ready"


def test_status_not_configured_without_csv(tmp_path):
    p = OnesProvider(csv_path=tmp_path / "不存在.csv")
    st = p.get_status()
    assert st.status == "not_configured"
