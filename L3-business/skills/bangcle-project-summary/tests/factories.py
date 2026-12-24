"""合成 ONES 任务数据工厂（零真实客户数据）。

owner Q5：禁止把真实客户快照入 fixtures/。所有端到端回归用本工厂在
tmp_path 内动态生成结构化任务集，测完即弃。
"""
from __future__ import annotations

import itertools

_counter = itertools.count(1)

STATUS_POOL = {
    "done": ["已完成", "实施已完成", "验收文件已归档", "交付邮件已归档", "END"],
    "in_progress": ["进行中", "实施进行中", "研发处理中"],
    "to_do": ["未开始", "实施未开始", "义务已拆分"],
}


def make_task(
    *,
    number=None,
    name="合成任务",
    status="未开始",
    owner=None,
    products=(),
    project_code="SSXM-TEST-0001",
    plan_end=None,
    done_date=None,
    timesheet_approvers=(),
    comment_authors=(),
    tag=None,
    version=None,
    impl_type=None,
    deliverables=None,
    attachments=None,
):
    n = number if number is not None else f"#{next(_counter):06d}"
    return {
        "number": n,
        "name": name,
        "status": {"name": status},
        "owner": {"name": owner} if owner is not None else None,
        "products": [{"name": p} for p in products],
        "project_code": project_code,
        "planEndDate": plan_end,
        "done_date": done_date,
        "timesheet_approvers": list(timesheet_approvers),
        "comment_authors": list(comment_authors),
        "tag": tag,
        "version": version,
        "impl_type": impl_type,
        "deliverables": deliverables,
        "attachments": attachments,
    }


def make_dataset(n_done=10, n_prog=5, n_todo=5, *, project_code="SSXM-TEST-0001"):
    """生成状态分布可控的任务集，默认 20 项。返回 (tasks, expected_counts)。"""
    tasks = []
    seq = itertools.count(1)

    def add(cat, k):
        for i in range(k):
            st = STATUS_POOL[cat][i % len(STATUS_POOL[cat])]
            done = f"2026-01-{(i % 28) + 1:02d}" if cat == "done" else None
            tasks.append(make_task(
                number=f"#{next(seq):06d}", name=f"{cat}-任务{i+1}", status=st,
                owner="张三" if i % 2 == 0 else "管理员",
                products=("产研-Android应用加固",), project_code=project_code,
                done_date=done,
            ))

    add("done", n_done)
    add("in_progress", n_prog)
    add("to_do", n_todo)
    expected = {"done": n_done, "in_progress": n_prog, "to_do": n_todo,
                "total": n_done + n_prog + n_todo}
    return tasks, expected
