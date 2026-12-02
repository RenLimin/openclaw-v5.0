"""R1 — 客户/最终用户履约义务核查（只读）。

数据源（Rex 2026-12-02 口径修正）：
  **ONES 实时**（GraphQL，经浏览器自动化 CDP 通道）—— 按**最终用户/客户名称**
  检索履约义务任务（issueType=项目履约义务），SSXM 编码直查为补充。
  BDMS 未完成建设，退出 R1 数据源（Rex 2026-12-02 第 2 点）。

判定（基于 ONES 实时任务状态）：
  正常 = 已完成 / 交付邮件已归档 / 客户确认版验收单 / 验收文件已归档
  提示 = 实施未开始 / 义务已拆分（项目整体未完成）
  异常 = 应交未交 / 交付异常 / 应验未验 / 验收异常 / 应结未结

检索口径（Rex 2026-12-02 第 1 点）：
  - 项目编号 SSXM 查无 ≠ 无项目（项目名可能不含客户名）；以名称检索为准。
  - 名称检索失败/无命中 → 显式 missing（fail-closed），不得当「无风险」。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence

from . import ones_client

OBLIGATION_ISSUE_TYPE = "项目履约义务"

_NORMAL = ("已完成", "交付邮件已归档", "客户确认版验收单", "验收文件已归档")
_HINT = ("实施未开始", "义务已拆分")
_ABNORMAL = ("应交未交", "交付异常", "应验未验", "验收异常", "应结未结")

# 名称检索单客户最多聚合项目数（防海量命中（如框架客户）拖垮查询）
MAX_PROJECTS = 15


class ObligationError(RuntimeError):
    """R1 核查失败（显式报错，不静默伪造）。"""


@dataclass
class ObligationRecord:
    project_code: str
    project_name: str
    project_status: str
    task_number: str
    task_name: str
    status: str
    owner: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "project_code": self.project_code,
            "project_name": self.project_name,
            "project_status": self.project_status,
            "task_number": self.task_number,
            "task_name": self.task_name,
            "status": self.status,
            "owner": self.owner,
        }


@dataclass
class ProjectObligations:
    project_code: str
    project_name: str
    project_status: str
    records: List[ObligationRecord] = field(default_factory=list)

    @property
    def statuses(self) -> List[str]:
        seen: List[str] = []
        for r in self.records:
            if r.status and r.status not in seen:
                seen.append(r.status)
        return seen

    @property
    def verdict(self) -> str:
        sts = {r.status for r in self.records}
        if sts & set(_ABNORMAL):
            return "异常"
        if sts & set(_HINT):
            return "提示"
        if sts & set(_NORMAL):
            return "正常"
        return "未知"


@dataclass
class R1Result:
    projects: List[ProjectObligations] = field(default_factory=list)
    verdict: str = "未知"
    queried_at: str = ""
    missing: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    data_source: str = "ONES 实时（GraphQL，浏览器自动化 CDP：按客户/最终用户名称检索）"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "projects": [
                {
                    "project_code": p.project_code,
                    "project_name": p.project_name,
                    "project_status": p.project_status,
                    "statuses": p.statuses,
                    "verdict": p.verdict,
                    "records": [r.to_dict() for r in p.records],
                }
                for p in self.projects
            ],
            "verdict": self.verdict,
            "queried_at": self.queried_at,
            "missing": list(self.missing),
            "notes": list(self.notes),
            "data_source": self.data_source,
        }


def _keyword_variants(end_user: str, customer: str = "") -> List[str]:
    """生成名称检索关键词候选（由长到短，先全称后变体）。

    变体规则：去掉括号备注 → 按前缀逐步截短（10/8/6/4/2 字符）。
    目的：ONES 任务/项目名常不含公司全称（如「凯翼汽车加固项目…」不含
    「销售有限公司」），且 name_match 为子串匹配，必须用短前缀才能命中
    （Rex 2026-12-02 实测：凯翼全称 0 命中、前缀「凯翼」命中 4）。
    短词（≤4 字符）检索结果属客户级召回，调用方已标注「需人工确认」。
    """
    out: List[str] = []
    for raw in (end_user, customer):
        raw = (raw or "").strip()
        if not raw or raw in out:
            continue
        out.append(raw)
        bare = re.sub(r"[（(].*?[）)]", "", raw).strip()
        if bare and bare != raw and bare not in out:
            out.append(bare)
        n = len(raw)
        for cut in (10, 8, 6, 4, 2):
            if n <= cut:
                continue
            seg = raw[:cut]
            if seg and seg not in out:
                out.append(seg)
    return out


def locate_projects_by_name(end_user: str, customer: str = "") -> List[Dict[str, Any]]:
    """按最终用户/客户名称检索 ONES 履约义务任务（浏览器自动化 CDP 通道）。

    两轮检索（防短词误召回，Rex 2026-12-02 实测）：
      轮 1（长关键词 ≥6 字符，精确优先）：全称/去括号/8/6 字符前缀；
        命中即返回，不再用短词。
      轮 2（短关键词 <6 字符，兜底）：仅当轮 1 零命中时执行；
        结果必须通过**客户名锚点校验**——**项目名**须含客户名去括号后的
        前 4 字符（如「凯翼」→【SSXM-…】凯翼汽车加固项目…）。客户归属
        体现在项目名；任务名含词但项目名无关（研发项目如「五指山 - 端云
        智能…」含「不存在」）一律过滤。
    全部关键词检索失败 → 抛 ObligationError（显式降级，不伪造）。
    """
    keywords = _keyword_variants(end_user, customer)
    if not keywords:
        raise ObligationError("检索关键词为空（end_user/customer 均空）")
    long_kws = [k for k in keywords if len(k) >= 6]
    short_kws = [k for k in keywords if len(k) < 6]

    anchors: List[str] = []
    for raw in (end_user, customer):
        bare = re.sub(r"[（(].*?[）)]", "", raw or "").strip()
        if len(bare) >= 4 and bare[:4] not in anchors:
            anchors.append(bare[:4])

    merged: Dict[str, Dict[str, Any]] = {}
    last_exc: Optional[Exception] = None

    def _merge(hits: List[Dict[str, Any]]) -> None:
        for t in hits or []:
            num = t.get("number")
            if num:
                merged.setdefault(str(num), t)

    for kw in long_kws:
        try:
            _merge(ones_client.search_obligations(kw))
        except Exception as exc:  # noqa: BLE001 - 单关键词失败继续，全败才报错
            last_exc = exc

    if not merged:
        # 轮 2：短词兜底 + 锚点校验
        for kw in short_kws:
            try:
                hits = ones_client.search_obligations(kw)
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                continue
            for t in hits or []:
                if not t.get("number"):
                    continue
                pname = str((t.get("project") or {}).get("name") or "")
                if anchors and not any(a in pname for a in anchors):
                    continue  # 短词误召回过滤：仅项目名锚点
                merged.setdefault(str(t["number"]), t)

    if not merged and last_exc is not None:
        raise ObligationError("ONES 名称检索失败（%s）: %s"
                              % ("/".join(keywords[:3]), last_exc))
    return list(merged.values())


def _projects_from_tasks(tasks: List[Dict[str, Any]],
                         *, limit: int = MAX_PROJECTS) -> List[ProjectObligations]:
    """名称检索命中任务 → 定位项目 → 拉取该项目**全部**履约义务任务。

    关键（Rex 2026-12-02 实测）：客户名 name_match 命中的常是「合同信息/
    项目信息」任务（任务名含客户名），而**履约义务任务名多为【产品】…不含
    客户名**（凯翼：任务 392288/401686 等）。故必须先用命中任务定位项目编码，
    再对该项目 ``project_tasks`` 全量拉取，过滤 issueType=项目履约义务——
    与 SSXM 直查（_query_project）同通道，避免漏检。
    """
    by_code: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for t in tasks:
        proj = t.get("project") or {}
        pname = str(proj.get("name") or "")
        code = ones_client.code_of(pname) or pname
        if not code:
            continue
        if code not in by_code:
            by_code[code] = {"name": pname, "uuid": str(proj.get("uuid") or ""),
                             "tasks": []}
            order.append(code)
        by_code[code]["tasks"].append(t)

    projects: List[ProjectObligations] = []
    for code in order[:limit]:
        info = by_code[code]
        if info["uuid"]:
            proj = _query_project_by_uuid(code, info["name"], info["uuid"])
        else:
            proj = _query_project(code)
        if proj is not None:
            projects.append(proj)
    return projects


def _query_project_by_uuid(code: str, name: str, uuid: str) -> Optional[ProjectObligations]:
    """按已知 uuid 拉取项目全部履约义务任务（名称检索定位后的主通道）。"""
    status = ""
    try:
        status = ones_client.project_status(uuid)
    except Exception:  # noqa: BLE001 - 单项目状态失败降级为空串
        status = ""
    tasks = ones_client.project_tasks(uuid)
    records: List[ObligationRecord] = []
    for t in tasks:
        if (t.get("issueType") or {}).get("name") != OBLIGATION_ISSUE_TYPE:
            continue
        records.append(
            ObligationRecord(
                project_code=code,
                project_name=name,
                project_status=status,
                task_number=str(t.get("number") or ""),
                task_name=str(t.get("name") or ""),
                status=str((t.get("status") or {}).get("name") or ""),
                owner=str((t.get("owner") or {}).get("name") or ""),
            )
        )
    if not records:
        # 项目无履约义务任务：保留项目骨架（statuses 空 → verdict 未知），
        # 供备注展示「该项目无履约义务任务」而非凭空消失
        return ProjectObligations(
            project_code=code, project_name=name,
            project_status=status, records=records,
        )
    return ProjectObligations(
        project_code=code, project_name=name,
        project_status=status, records=records,
    )


def _query_project(code: str) -> Optional[ProjectObligations]:
    """按 SSXM 编码直查项目（补充通道；名称检索无果时兜底）。"""
    proj = ones_client.project_by_code(code)
    if not proj:
        return None
    uuid = proj.get("uuid") or ""
    name = proj.get("name") or ""
    try:
        status = ones_client.project_status(uuid)
    except Exception:
        status = ""
    tasks = ones_client.project_tasks(uuid)
    records: List[ObligationRecord] = []
    for t in tasks:
        if (t.get("issueType") or {}).get("name") != OBLIGATION_ISSUE_TYPE:
            continue
        records.append(
            ObligationRecord(
                project_code=code,
                project_name=name,
                project_status=status,
                task_number=str(t.get("number") or ""),
                task_name=str(t.get("name") or ""),
                status=str((t.get("status") or {}).get("name") or ""),
                owner=str((t.get("owner") or {}).get("name") or ""),
            )
        )
    return ProjectObligations(
        project_code=code, project_name=name,
        project_status=status, records=records,
    )


def check_obligations(
    *,
    end_user: str,
    customer: str = "",
    product_codes: Sequence[str] = (),
    project_codes: Sequence[str] = (),
) -> R1Result:
    """R1 主入口：按客户/最终用户名称核查履约义务（ONES 实时，浏览器自动化）。

    Args:
        end_user: 最终用户名称（主检索键）。
        customer: 客户名称（辅检索键，可空）。
        product_codes: 本单产品编码（仅记录，用于报告标注命中）。
        project_codes: 已知 SSXM 编码（补充通道；OA 表单无此字段时为空）。

    检索优先级：显式 SSXM 编码直查 + 名称检索（并集去重）。
    """
    result = R1Result(queried_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    # 1) 显式 SSXM 编码直查（补充通道）
    explicit = [c for c in project_codes if str(c).startswith("SSXM-")]
    covered: set = set()
    for code in explicit:
        try:
            proj = _query_project(code)
        except Exception as exc:  # noqa: BLE001 - 单项目失败降级
            result.missing.append("ones_query: %s (%s)" % (code, exc))
            continue
        if proj is None:
            result.missing.append("ones_project_not_found: %s" % code)
            continue
        result.projects.append(proj)
        covered.add(proj.project_code)

    # 2) 名称检索（主通道；Rex 2026-12-02：SSXM 查无 ≠ 无项目）
    searched = bool(end_user.strip() or customer.strip())
    if searched:
        try:
            tasks = locate_projects_by_name(end_user, customer)
        except ObligationError as exc:
            result.missing.append("ones_name_search: %s" % exc)
            tasks = []
        if tasks:
            from_tasks = _projects_from_tasks(tasks)
            new_projects = [p for p in from_tasks if p.project_code not in covered]
            if new_projects:
                result.projects.extend(new_projects)
                result.notes.append(
                    "按名称检索命中 %d 个相关项目 / 履约义务任务 %d 条"
                    "（客户级检索，需人工确认与本单相关项目）" % (
                        len(new_projects),
                        sum(len(p.records) for p in new_projects)))
            if len({p.project_code for p in from_tasks}) > MAX_PROJECTS:
                result.notes.append(
                    "命中项目数超上限，仅聚合前 %d 个（客户级检索）" % MAX_PROJECTS)

    # 3) 无命中 → fail-closed 显式降级
    if not result.projects:
        if not searched and not explicit:
            result.missing.append("no_key（end_user/customer/SSXM 编码均空）")
        elif searched:
            result.missing.append("project_not_found（end_user=%s）" % end_user)
        result.verdict = "未知"
        return result

    order = {"异常": 3, "提示": 2, "正常": 1, "未知": 0}
    result.verdict = max(
        (p.verdict for p in result.projects), key=lambda v: order.get(v, 0)
    )
    if product_codes:
        result.notes.append(
            "本单产品编码 %s 已纳入核对范围（ONES 实时状态见上）"
            % ", ".join(product_codes)
        )
    return result
