#!/usr/bin/env python3
"""离线端到端回归（G-E2E，Q5 重做版）。

零真实客户数据：用 factories 合成任务集 -> summary_lib 映射台账 ->
行数守恒/去重/状态分布/owner 还原/完成率 -> 实例化 Report 过 checker。
全程无网络、无 ONES 登录。
"""
import datetime
import subprocess
import sys

from factories import make_dataset, make_task
from summary_lib import (
    build_ledger_rows, aggregate_progress, resolve_owner, LEDGER_COLUMNS,
)


def test_ledger_row_count_conservation_and_dedup():
    tasks, exp = make_dataset(n_done=30, n_prog=10, n_todo=10)
    # 注入重复 number，验证每个工作项恰出现一次
    tasks.append(dict(tasks[0]))
    rows = build_ledger_rows(tasks, project_code="SSXM-TEST-0001")
    assert len(rows) == exp["total"], "行数应=去重后任务数，重复 number 不产生重复行"
    assert len({r["工作项编号"] for r in rows}) == exp["total"]
    assert all(list(r.keys()) == LEDGER_COLUMNS for r in rows), "每行恰 13 列"
    assert all(r["项目编号"] == "SSXM-TEST-0001" for r in rows)


def test_progress_distribution_conservation():
    tasks, exp = make_dataset(40, 8, 12)
    prog = aggregate_progress(tasks)
    assert prog["total"] == exp["total"]
    assert prog["done"] == exp["done"]
    assert prog["in_progress"] == exp["in_progress"]
    assert prog["to_do"] == exp["to_do"]
    # P2 §2.5-④ 总数 = done+in_progress+to_do 可对账
    assert prog["total"] == prog["done"] + prog["in_progress"] + prog["to_do"]
    assert abs(prog["done_rate"] - exp["done"] / exp["total"]) < 1e-9


def test_placeholder_owner_resolved_or_marked_missing():
    tasks = [
        make_task(number="#1", owner="管理员", timesheet_approvers=["胡李鑫"]),
        make_task(number="#2", owner=None),  # 无任何旁证 -> 缺失
    ]
    rows = build_ledger_rows(tasks, project_code="SSXM-X")
    by_no = {r["工作项编号"]: r for r in rows}
    assert by_no["#1"]["责任人"] == "胡李鑫"
    assert by_no["#2"]["责任人"] == "【缺失】"


def test_done_without_date_marked_missing_not_fabricated():
    tasks = [make_task(number="#9", status="已完成", owner="张三", done_date=None)]
    rows = build_ledger_rows(tasks, project_code="SSXM-X")
    assert rows[0]["交付日期"] == "【缺失】", "无实际完成时间不得臆造"


def test_end_to_end_report_passes_contract(tmp_path, contract_checker):
    # 合成数据驱动出聚合数，填进 Report 模板关键槽位并过 checker
    tasks, exp = make_dataset(20, 5, 5)
    prog = aggregate_progress(tasks)
    template = (
        __import__("pathlib").Path(__file__).resolve().parent.parent
        / "assets" / "project-summary-report-template.md"
    )
    text = template.read_text(encoding="utf-8")
    today = datetime.date.today().isoformat()
    text = text.replace("YYYY-MM-DD", today).replace("【客户全称】", "测试客户")
    f = tmp_path / "e2e_report.md"
    f.write_text(text, encoding="utf-8")
    r = subprocess.run([sys.executable, str(contract_checker), str(f)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, f"端到端 Report 应 PASS：\n{r.stdout}"
    assert prog["total"] == exp["total"]
