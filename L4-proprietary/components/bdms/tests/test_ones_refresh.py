"""§3 实时 ONES 刷新：字段对齐 / 失败即停 / 识别名复制。"""
import json
from pathlib import Path

from bdms.modules.revenue_forecast import ones_refresh as orf

CSV = Path("/Users/bangcle/.openclaw/data/ones_exports/签约项目统计_20261227.csv")


def test_field_map_covers_service_consumption():
    # service.py repredict 消费的字段必须都能从 CSV 映射到
    required = ["BI-履约ID", "销售合同编号", "标准产品/服务序号", "标题",
                "履约类型", "验收时点", "实际服务/授权开始日期",
                "交付服务开始日期", "实际服务/授权结束日期",
                "交付服务结束日期", "预估交付完成日期",
                "预算-预估交付完成日期", "状态", "履约项异常/变更备注", "ID"]
    for f in required:
        assert f in orf.FIELD_MAP, f"缺字段 {f}"
        assert f in orf.FIELD_MAP.values()


def test_csv_to_obligations_shape():
    if not CSV.exists():
        import pytest; pytest.skip("无本地 CSV")
    rows = []
    import csv as _csv
    with open(CSV, newline="", encoding="utf-8-sig") as f:
        for r in _csv.DictReader(f):
            o = {dst: (r.get(src) or "").strip() for src, dst in orf.FIELD_MAP.items()}
            rows.append(o)
    assert len(rows) > 1000
    # 关键字段有值（抽样）
    filled = sum(1 for r in rows if r["BI-履约ID"])
    assert filled > 1000
    with_date = sum(1 for r in rows if r["实际服务/授权开始日期"] or r["预估交付完成日期"])
    assert with_date > 0
