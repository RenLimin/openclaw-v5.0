#!/usr/bin/env python3
"""bangcle-project-summary 纯逻辑库（无 IO、可单测）。

承载 SKILL.md Hard Rules 中可确定性化的两条：
- owner 占位还原（Hard Rule 3）：管理员/空 -> 工时审批/评论反推；推不出标【缺失】。
- 台账映射（Step 3）：每个工作项恰出现一次、状态守恒、13 列对齐。

时间字段换算（ONES：任务主字段微秒、评论秒）不在本文件，由取数层负责传入。
"""
from __future__ import annotations

from collections import Counter
from typing import Iterable, Sequence

# 占位/系统 owner，不代表真实执行人
PLACEHOLDER_OWNERS = {"", "管理员", "admin", "系统", "流程自动化", None}

# ONES 中文状态 -> 完成口径（P2 §3：完成率 = done / 总数；状态原文保留展示）
DONE_STATUSES = {
    "已完成", "实施已完成", "验收文件已归档", "交付邮件已归档", "END",
    "交付完成", "已完成验收并归档", "已发布", "交付邮件已发送", "测试通过",
}
IN_PROGRESS_STATUSES = {
    "进行中", "实施进行中", "研发处理中", "交付邮件交接中", "交付处置中",
    "营销处置中", "冒烟测试中",
}


def is_placeholder_owner(name: str | None) -> bool:
    return (name is None) or (str(name).strip() in PLACEHOLDER_OWNERS)


def resolve_owner(
    owner_field: str | None,
    timesheet_approvers: Sequence[str] = (),
    comment_authors: Sequence[str] = (),
) -> tuple[str, str]:
    """还原真实执行人。

    返回 (姓名, 证据级)，证据级 ∈ {已验证, 推断, 缺失}。
    - owner 字段是真实人 -> 【已验证】（直接来自系统字段）
    - 占位 + 工时审批唯一人 -> 【已验证】（工时审批为强证据）
    - 占位 + 评论可唯一定位 -> 【推断】（评论作者非确证执行人）
    - 都无法确定 -> （【缺失】, 缺失）
    """
    if not is_placeholder_owner(owner_field):
        return str(owner_field).strip(), "已验证"

    approvers = [a for a in dict.fromkeys(timesheet_approvers) if not is_placeholder_owner(a)]
    if len(approvers) == 1:
        return approvers[0], "已验证"

    real_commenters = [c for c in comment_authors if not is_placeholder_owner(c)]
    if real_commenters:
        top, cnt = Counter(real_commenters).most_common(1)[0]
        # 唯一最高频且占多数才据以推断，否则证据不足
        if cnt * 2 > len(real_commenters):
            return top, "推断"

    return "【缺失】", "缺失"


def status_category(status: str | None) -> str:
    """ONES 中文状态 -> done / in_progress / to_do（P2 §3）。"""
    s = (status or "").strip()
    if s in DONE_STATUSES:
        return "done"
    if s in IN_PROGRESS_STATUSES:
        return "in_progress"
    return "to_do"


LEDGER_COLUMNS = [
    "序号", "项目编号", "交付日期", "工作项编号", "工作项名称", "状态",
    "产品名称", "产品版本", "开发工程Tag", "实施类型", "责任人",
    "交付内容明细", "文档附件",
]


def build_ledger_rows(tasks: Iterable[dict], project_code: str = "") -> list[dict]:
    """把取数层的任务 dict 列表映射为 13 列台账行（纯函数）。

    约束（Step 3 完成判据）：
    - 每个工作项恰出现一次（按 number 去重，重复输入不产生重复行）；
    - 输出行数 = 去重后任务数（调用方可做状态守恒断言）；
    - owner 占位时不臆造，责任人留待 resolve_owner 注入，未决写【缺失】。

    输入任务字段为 ONES GraphQL 形态的简化 dict：
    number/name/status(name)/owner(name)/products(name)/planEndDate/done_date/
    tag/deliverables/attachments/version/impl_type
    """
    seen: set = set()
    rows: list[dict] = []
    for t in tasks:
        number = t.get("number")
        if number in seen:
            continue
        seen.add(number)

        owner_name = ((t.get("owner") or {}).get("name")) if isinstance(t.get("owner"), dict) else t.get("owner")
        resolved, _evidence = resolve_owner(
            owner_name,
            t.get("timesheet_approvers") or (),
            t.get("comment_authors") or (),
        )
        products = t.get("products") or []
        product_names = "、".join(
            (p.get("name") if isinstance(p, dict) else str(p)) for p in products if p
        ) or "【缺失】"
        status_name = (t.get("status") or {}).get("name") if isinstance(t.get("status"), dict) else t.get("status")
        done_date = t.get("done_date")
        if status_category(status_name) == "done" and not done_date:
            done_date = "【缺失】"  # 无实际完成时间不得臆造；取数层可改传 ~YYYY-MM 推断值

        rows.append({
            "序号": len(rows) + 1,
            "项目编号": project_code or t.get("project_code") or "【缺失】",
            "交付日期": done_date or (t.get("planEndDate") or "【缺失】"),
            "工作项编号": number or "【缺失】",
            "工作项名称": t.get("name") or "【缺失】",
            "状态": status_name or "【缺失】",
            "产品名称": product_names,
            "产品版本": t.get("version") or "【缺失】",
            "开发工程Tag": t.get("tag") or "【缺失】",
            "实施类型": t.get("impl_type") or "【缺失】",
            "责任人": resolved,
            "交付内容明细": t.get("deliverables") or "【缺失】",
            "文档附件": t.get("attachments") or "【缺失】",
        })
    return rows


def aggregate_progress(tasks: Iterable[dict]) -> dict:
    """任务量统计（P2 §1.1 + §2.5-④⑤）：总数 = done+in_progress+to_do，完成率=done/总数。"""
    cats = Counter(status_category(
        (t.get("status") or {}).get("name") if isinstance(t.get("status"), dict) else t.get("status")
    ) for t in tasks)
    total = sum(cats.values())
    return {
        "total": total,
        "done": cats.get("done", 0),
        "in_progress": cats.get("in_progress", 0),
        "to_do": cats.get("to_do", 0),
        "done_rate": (cats.get("done", 0) / total) if total else 0.0,
    }
