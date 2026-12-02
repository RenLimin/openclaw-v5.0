"""R1b — 历史签约项目/合同交付问题盘点（只读）。

数据源（Rex 2026-12-02 口径修正）：
  **ONES 实时**（GraphQL，浏览器自动化 CDP 通道）——按最终用户/客户名称检索
  履约义务任务（issueType=项目履约义务），以其实时状态判定交付/验收健康度。
  BDMS 尚未完成建设，退出 R1b 数据源（Rex 2026-12-02 第 2 点），
  不再使用 BDMS dr_sheet_row 月度快照。

判定（fail-closed，不伪造；基于 ONES 实时任务状态）：
  异常 = 存在 应交未交 / 交付异常 / 应验未验 / 验收异常 / 应结未结
  关注 = 存在 实施未开始 / 义务已拆分
  正常 = 命中但以上皆无
  未收录 = 名称检索无命中（≠ 无异常，需人工核对）
  数据源不可达 → 显式报错（不静默当「无异常」）
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from . import ones_client
from .ones_obigation import (OBLIGATION_ISSUE_TYPE, ObligationError,
                             locate_projects_by_name, _projects_from_tasks)

_ABNORMAL_STATES = ("应交未交", "交付异常", "应验未验", "验收异常", "应结未结")
_ATTENTION_STATES = ("实施未开始", "义务已拆分")


class HistoryDeliveryError(RuntimeError):
    """历史交付盘点失败（显式报错，不静默伪造）。"""


@dataclass
class DeliveryIssue:
    sheet: str
    contract_no: str
    project_code: str
    end_user: str
    issue_type: str
    level: str            # 异常 | 关注
    status: str
    detail: str
    source_field: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sheet": self.sheet,
            "contract_no": self.contract_no,
            "project_code": self.project_code,
            "end_user": self.end_user,
            "issue_type": self.issue_type,
            "level": self.level,
            "status": self.status,
            "detail": self.detail,
            "source_field": self.source_field,
        }


VERDICT_NORMAL = "正常"
VERDICT_UNMATCHED = "未收录"


@dataclass
class DeliveryResult:
    issues: List[DeliveryIssue] = field(default_factory=list)
    verdict: str = VERDICT_NORMAL
    queried_at: str = ""
    missing: List[str] = field(default_factory=list)
    data_source: str = "ONES 实时（GraphQL，浏览器自动化 CDP：按客户/最终用户名称检索履约义务）"
    match_basis: str = ""      # end_user | customer
    matched_rows: int = 0      # 命中的履约义务任务数（0 = 未收录）

    def to_dict(self) -> Dict[str, Any]:
        return {
            "issues": [i.to_dict() for i in self.issues],
            "verdict": self.verdict,
            "queried_at": self.queried_at,
            "missing": list(self.missing),
            "data_source": self.data_source,
            "match_basis": self.match_basis,
            "matched_rows": self.matched_rows,
        }


def check_history_delivery(
    *,
    contract_no: str = "",
    end_user: str = "",
    customer: str = "",
) -> DeliveryResult:
    """盘点历史交付问题（只读，ONES 实时）。

    Args:
        contract_no: 合同编号（保留签名兼容；ONES 侧无合同编号键，归档后才有）。
        end_user: 最终用户名称（主检索键）。
        customer: 客户名称（辅检索键）。
    """
    result = DeliveryResult(
        queried_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    eu = (end_user or "").strip()
    cu = (customer or "").strip()
    if not (eu or cu):
        result.missing.append("no_key（end_user/customer 均空）")
        result.verdict = "未知"
        return result
    result.match_basis = "end_user" if eu else "customer"

    try:
        tasks = locate_projects_by_name(eu, cu)
    except ObligationError as exc:
        result.missing.append("ones_name_search: %s" % exc)
        result.verdict = "未知"
        return result

    if not tasks:
        # fail-closed：查无记录不得当作「无异常」
        result.verdict = VERDICT_UNMATCHED
        result.missing.append(
            "ones_unmatched（end_user=%s）：ONES 无该客户履约义务记录" % (eu or cu))
        return result

    # 项目级全量拉取（与 R1 同通道）：名称检索命中的任务多为「合同信息/项目
    # 信息」类（任务名含客户名），而履约义务任务名多为【产品】…不含客户名
    # （凯翼 392288/401686 等）。必须定位项目后 project_tasks 全量拉取，
    # 过滤 issueType=项目履约义务，避免漏检（Rex 2026-12-02 实测）。
    projects = _projects_from_tasks(tasks)
    result.matched_rows = sum(len(pr.records) for pr in projects)

    seen_keys: set = set()
    for pr in projects:
        code = pr.project_code
        for rec in pr.records:
            st = rec.status
            level = ""
            issue_type = ""
            if st in _ABNORMAL_STATES:
                level, issue_type = "异常", st
            elif st in _ATTENTION_STATES:
                level, issue_type = "关注", st
            else:
                continue
            issue = DeliveryIssue(
                sheet="ones",
                contract_no="",
                project_code=code,
                end_user=eu or cu,
                issue_type=issue_type,
                level=level,
                status=st,
                detail=rec.task_name[:120],
                source_field="履约义务任务状态（ONES 实时）",
            )
            key = (issue.level, issue.issue_type, issue.project_code, issue.status)
            if key not in seen_keys:
                seen_keys.add(key)
                result.issues.append(issue)

    levels = {i.level for i in result.issues}
    if "异常" in levels:
        result.verdict = "异常"
    elif "关注" in levels:
        result.verdict = "关注"
    else:
        result.verdict = VERDICT_NORMAL
    return result
