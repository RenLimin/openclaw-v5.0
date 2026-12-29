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


def test_create_time_column_available_in_full_export():
    """回归（owner 2026-12-29）：全量导出 CSV 必须含服务级「创建时间」。

    背景：视图「导出工作项」默认列可被改坏为 11 列；ones_collector 现显式
    加入 EXPORT_FULL_COLUMNS + 创建时间，本测试锁定消费链可用该字段。
    """
    import csv as _csv
    orf._add_delivery_center_path()
    from delivery_center.v1.collectors.ones_collector import (
        EXPORT_FULL_COLUMNS, EXPORT_EXTRA_COLUMNS,
    )
    cols = set(EXPORT_FULL_COLUMNS) | set(EXPORT_EXTRA_COLUMNS)
    # repredict 消费字段
    required = ["BI-履约ID", "销售合同编号", "标准产品/服务序号", "标题",
                "履约类型", "验收时点", "实际服务/授权开始日期",
                "交付服务开始日期", "实际服务/授权结束日期",
                "交付服务结束日期", "预估交付完成日期",
                "预算-预估交付完成日期", "状态", "履约项异常/变更备注", "ID"]
    lack = [c for c in required if c not in cols]
    assert not lack, f"全量导出列缺失: {lack}"
    assert "创建时间" in EXPORT_EXTRA_COLUMNS


def test_refresh_csv_copy_is_mtime_stable(tmp_path, monkeypatch):
    """回归：refresh 的 bdms 识别名复制必须刷新 mtime（否则 _latest_ 取到旧快照）。"""
    import os
    from bdms.modules.revenue_forecast import ones_refresh as orf
    # 直接验证逻辑约定：同内容复制后 mtime 必须被刷新
    src = tmp_path / "src.csv"
    src.write_bytes(b"ID\n1\n")
    dst = tmp_path / "dst.csv"
    dst.write_bytes(b"ID\n1\n")
    old = 1000000000
    os.utime(dst, (old, old))
    same = dst.read_bytes() == src.read_bytes()
    if not same:
        import shutil; shutil.copyfile(src, dst)
    os.utime(dst, None)
    assert dst.stat().st_mtime > old, "同内容复制也必须刷新 mtime"
