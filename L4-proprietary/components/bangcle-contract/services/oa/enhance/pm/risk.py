"""风险判定（纯函数，无网络无时钟）。

风险码与文本模板见 DESIGN-DETAIL §7。触发口径全部来自实测批注反推：
- 886404「不允许同最终用户同产品/服务存在多个未关联签约合同的提前实施项目」
- 886362「立项前，请与营销侧明确合同预计归档日期，以及是否追认提前实施交付内容」
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from .order import ProjectOrder
from .ones_refs import RefProject


@dataclass
class Risk:
    code: str
    level: str          # 必注 / 提示
    text: str

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.__dict__)


_RISK_ORDER = (
    "pm_unassigned",
    "multi_project_same_product",
    "account_license_isolate",
    "approval_risk",
    "approval_no_permission",
    "approval_notes_916",
    "returned_context",
    "archive_date",
    "retroactive",
)


def _dedup(items: Sequence[str]) -> List[str]:
    out: List[str] = []
    for i in items:
        if i and i not in out:
            out.append(i)
    return out


def assess(
    order: ProjectOrder,
    refs: Sequence[RefProject],
    notes: Optional[Any] = None,
) -> List[Risk]:
    """评估风险注。notes 为 ApprovalNotes（P4 接入；可为 None）。"""
    risks: List[Risk] = []

    # 1) 待分配 PM（v1.1 C1：区域负责人=冯刚 或 PM 非空 时首段已指派，不重复提示；
    #    仅当 PM 空 **且** 区域负责人也空（无法落到统一分配口径）才提示人工指派）
    # v1.3：916 指派由 ONES 组织架构（C11）决定，OA 两字段为空**不构成**未分配提示。
    if order.workflow_id != "wf_916" \
            and not (order.pm or "").strip() and not (order.region_owner or "").strip():
        risks.append(Risk(
            "pm_unassigned", "必注",
            "待分配项目经理（OA 项目经理与区域负责人字段均为空，需项目管理部指派）",
        ))

    # 2) 多项目隔离（同最终用户 + 同产品/服务 ≥2 项目）
    #    v1.3：**仅 815 适用**（该校准源自 815 批注）；916 不校（未验证，避免噪音）。
    #    v1.6（Rex 2026-12-03 实批反推）：820 也不出此注——890485/889561/890482/
    #      890567/890511 均有 ≥2 参考项目，Rex 批注**无一条**含「不允许同最终用户同
    #      产品/服务存在多个未关联签约合同的项目」；815 的 890491/890562/890585 保留。
    # v1.6 收紧（Rex 2026-12-03 4 单 wf_815 实批 0/4 写此注）：仅当**已存在一个
    #   未关联签约合同的提前实施项目**（提前实施类型 + 活跃未关联态）时才提示——
    #   本单（815 本身即提前实施）与之构成「多个未关联签约合同的提前实施项目」。
    #   旧校准 886404（引 1641 已交付未关联签约合同）满足；本批 890491/890585/
    #   890562/890586 引用项均非此类（无未关联的提前实施项目）→ 不写。
    if order.workflow_id == "wf_815":
        from .ones_refs import project_type
        unlinked_adv = [r for r in refs
                        if project_type(r.name) == "提前实施项目"
                        and r.status_label in ("已交付未关联签约合同", "部分交付")]
        if unlinked_adv:
            codes = _dedup([r.code for r in unlinked_adv])
            shared = _shared_products(unlinked_adv) or _shared_products(refs)
            detail = "（同产品/服务：%s）" % "、".join(shared) if shared else ""
            risks.append(Risk(
                "multi_project_same_product", "必注",
                "不允许同最终用户同产品/服务存在多个未关联签约合同的提前实施项目%s；"
                "请责任销售明确本提前实施申请与已有项目（%s）的区别（如增购等）"
                % (detail, "、".join(codes)),
            ))

    # 2.5) 账号/授权隔离（v1.6，Rex 2026-12-03 实批反推）
    #   890567「交付时请注意账号/授权隔离」、889550「交付时，请注意账号/授权期限隔离」
    #   —— 多个参考项目均含授权/维保记录（license_period 非空）时提示。
    # v1.6 收紧（4/4 实证）：仅当存在**签约项目且其授权/维保在申请日之后仍有效**
    #   时才提示账号/授权隔离——
    #   890567 2839（签约，至27.10.31 未过期）→ 写；889550 3185（签约，至27.11.30）→ 写；
    #   890511 3839（签约，至26.11.30，申请日 12-02 已过期）→ 不写；
    #   890485 仅 POC 试用账号（至26.12.09）→ 不写。
    if order.workflow_id in ("wf_815", "wf_820"):
        from .ones_refs import project_type
        active_signed = [
            r for r in refs
            if project_type(r.name) == "签约项目"
            and _license_unexpired(getattr(r, "license_period", ""), order.apply_time)]
        if active_signed:
            risks.append(Risk(
                "account_license_isolate", "提示",
                "交付时请注意账号/授权隔离（参考签约项目 %s 授权仍在有效期）"
                % "、".join(_dedup([r.code for r in active_signed])),
            ))

    # 3) 757 异常备注 / 无权限（P4）
    if notes is not None:
        degraded = getattr(notes, "degraded", None)
        if degraded:
            # 无权限用固定口径文案（DESIGN-DETAIL §7），不拼接底层异常原文；
            # 其余读取失败（会话/签名拦截等）保留原因便于人工定位。
            if "无权限" in degraded:
                risks.append(Risk(
                    "approval_no_permission", "提示",
                    "合同审批流程（%s）无权限读取，需人工查看（链接见单据）"
                    % (order.approval_flow or order.approval_flow_rid),
                ))
            else:
                risks.append(Risk(
                    "approval_no_permission", "提示",
                    "合同审批流程（%s）无法读取：%s，需人工查看" % (
                        order.approval_flow or order.approval_flow_rid, degraded),
                ))
        else:
            levels = getattr(notes, "risk_levels", None) or []
            hint = getattr(notes, "verdict_hint", "") or ""
            if any(lv in ("重点复核", "需补充", "退回") for lv in levels):
                risks.append(Risk(
                    "approval_risk", "必注",
                    "合同审批流程存在异常备注（%s%s），请立项前复核"
                    % ("/".join(_dedup(levels)), ("；总体建议：" + hint) if hint else ""),
                ))

    # 4) 合同归档日期未明确（815/916）
    if order.workflow_id in ("wf_815", "wf_916") and not (order.archive_time or "").strip():
        risks.append(Risk(
            "archive_date", "提示",
            "立项前，请与营销侧明确合同预计归档日期",
        ))

    # 4.5) 916 合同审批备注专项（v1.6，Rex 2026-12-03 实批反推）
    #   890558（微众银行 916）：「立项交付前，请务必参考合同审批流程备注信息，
    #   与甲方明确合同标的（测试次数）、验收方式等」——916 单必须先核 757 审批备注。
    if order.workflow_id == "wf_916":
        risks.append(Risk(
            "approval_notes_916", "提示",
            "立项交付前，请务必参考合同审批流程备注信息，与甲方明确合同标的、验收方式等",
        ))

    # 5) 是否追认提前实施（815）
    if order.workflow_id == "wf_815":
        risks.append(Risk(
            "retroactive", "提示",
            "是否追认提前实施交付内容",
        ))

    # 4.6) 退回上下文（v1.6，Rex 2026-12-03 实批反推）
    #   890410：Rex 先「退回：合同为何不包含空档期？」后批准 —— 有退回历史的单
    #   需提示查看退回原因，避免二次踩坑。
    if notes is not None:
        abnormal = getattr(notes, "abnormal_opinions", None) or []
        if any("退回" in str(x) for x in abnormal):
            risks.append(Risk(
                "returned_context", "提示",
                "本单曾被退回（退回原因见合同审批流程备注），请确认已补充后再推进",
            ))

    # 稳定排序（按 _RISK_ORDER）
    rank = {c: i for i, c in enumerate(_RISK_ORDER)}
    risks.sort(key=lambda r: rank.get(r.code, 99))
    return risks


def _license_unexpired(period: str, apply_date: str) -> bool:
    """授权/维保区间结束日是否晚于申请日（未过期）。无法解析时保守返回 False。"""
    if not period or "~" not in period or not apply_date:
        return False
    end = str(period).split("~")[-1].strip()
    return len(end) >= 10 and end[:10] >= apply_date[:10]


def _shared_products(refs: Sequence[RefProject]) -> List[str]:
    """多个项目共同出现的产品编码/名称（用于隔离提示）。"""
    if len(refs) < 2:
        return []
    sets = []
    for r in refs:
        s = set(r.matched_products or [])
        # 无命中时退化为项目状态特征，避免误报同产品
        if not s:
            s = {r.status_label}
        sets.append(s)
    common = set.intersection(*sets) if sets else set()
    return sorted(x for x in common if x)


def render_risks(risks: Sequence[Risk]) -> str:
    """风险注文本（多条换行；无则空串）。"""
    return "\n".join("%s：%s" % (r.level, r.text) for r in risks)
