"""ONES 导出列校验门禁（2026-12-06 事故回归）。

事故：connector 用会漂移的 tab_index 点筛选器，POC 被导成「全部工作项」
11 列任务表，且旧逻辑先 unlink 好缓存 → 正确 POC CSV 被删成 0 字节。
现改为 view_id 导航 + 导出落临时文件 + 列校验通过才原子替换。
纯逻辑单测，不依赖浏览器。
"""
from bdms.modules.integration.connectors.ones_connector import (
    FILTERS, validate_export_header)

# 真实事故中误导出的 11 列默认任务模板
WRONG_TASK_HEADER = ["ID", "标题", "优先级", "状态", "负责人", "截止日期",
                     "预估工时（小时）", "已登记工时（小时）", "剩余工时（小时）",
                     "创建者", "创建时间"]

POC_HEADER = ["BI履约ID", "最终用户名称", "客户名称", "责任销售（履约项）",
              "责任销售所属团队", "负责人", "所属项目", "项目类型(概览)", "项目状态",
              "立项日期"] + [f"c{i}" for i in range(30)]

SIGN_HEADER = ["BI-履约ID", "标题", "所属项目", "项目状态"] + [f"c{i}" for i in range(36)]


def test_filters_have_stable_view_id_and_guard():
    for key, cfg in FILTERS.items():
        assert cfg.get("view_id"), f"{key} 缺稳定 view_id（tab 漂移会再下错）"
        assert cfg.get("require_header"), f"{key} 缺必需列表头"
        assert cfg.get("min_cols", 0) >= 30


def test_reject_wrong_11col_task_export():
    err = validate_export_header(WRONG_TASK_HEADER, FILTERS["poc"])
    assert err is not None and "列数异常" in err


def test_reject_wrong_view_missing_required_column():
    # 列数够但缺 BI 标识 → 拒绝
    hdr = [f"x{i}" for i in range(40)]
    err = validate_export_header(hdr, FILTERS["sign"])
    assert err is not None and "BI-履约ID" in err


def test_accept_correct_poc_and_sign_headers():
    assert validate_export_header(POC_HEADER, FILTERS["poc"]) is None
    assert validate_export_header(SIGN_HEADER, FILTERS["sign"]) is None
