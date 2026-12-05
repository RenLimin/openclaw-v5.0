"""九级履约项统计状态机引擎（纯函数）。

严格实现 DELIVERY-STATE-MACHINE-v1.0 §1 的 IFS 短路顺序（自上而下），
与黄金基准 2026交付月报「签约」sheet BD(56) 数组公式逐行对齐（AC1）。

输入字段（对应 ONES 周报签约 CSV / 月报签约 sheet 列）：
- project_status   I(9)   项目状态（"已归档"=项目结项）
- lifecycle_ab     AB(28) 履约项生命周期状态
- exception_ac     AC(29) 履约项异常/变更类型
- plan_delivery    AF(32) 预算-预估交付完成日期
- plan_accept      AK(37) 预算-预估验收完成日期
- baseline_close   K(11)  基线-预估结项日期

语义铁律（canonical §2）：
- 交付段(1-3)/验收段(4-6)按 AB 生命周期硬分界；
- 异常 AC 优先于到期判断；
- 日期缺失视为"未到期"，落正常侧，不误报；
- 状态 7/8/9 仅在 AB=验收文件已归档后进入，9 由项目级"已归档"决定。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Mapping, Optional

# ── 生命周期取值（AB 列，8 值）─────────────────────────────
PRE_DELIVERY_STATES = frozenset({
    "实施未开始", "义务已拆分", "实施进行中", "实施已完成", "交付邮件交接中",
})
ACCEPT_PHASE_STATES = frozenset({"交付邮件已归档", "验收文件交接中"})
ACCEPT_ARCHIVED = "验收文件已归档"

DELIVERY_EXCEPTION = "履约项交付异常"
ACCEPT_EXCEPTION = "履约项验收异常"
PROJECT_ARCHIVED = "已归档"

# 九级码 → 名称（与黄金基准 BD 列文案一致）
STATE_NAMES = {
    1: "正常交付", 2: "应交未交", 3: "交付异常",
    4: "正常验收", 5: "应验未验", 6: "验收异常",
    7: "正常服务", 8: "应结未结", 9: "已结项",
}

# 风险级别（DELIVERY-STATE-MACHINE §3）
RISK_LEVEL = {2: "中", 3: "高", 5: "中", 6: "高", 8: "中"}
NORMAL_STATES = frozenset({1, 4, 7})
CLOSED_STATE = 9


def _s(v: Any) -> str:
    return (v or "").strip() if v is not None else ""


def to_date(v: Any) -> Optional[date]:
    """把 Excel/CSV 各种日期表示统一为 date；空/无法解析 → None（视为未到期）。"""
    if v is None:
        return None
    if isinstance(v, date):
        return v
    import datetime as _dt
    if isinstance(v, _dt.datetime):
        return v.date()
    s = str(v).strip()
    if not s or s in {"0", "NaT", "nan", "None"}:
        return None
    # 兼容序列号（极少数情况）
    try:
        n = float(s)
        if n <= 0:
            return None
        from openpyxl.utils.datetime import from_excel  # 仅在需要时
        d = from_excel(n)
        return d.date() if isinstance(d, _dt.datetime) else d
    except (ValueError, TypeError):
        pass
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y-%m-%d %H:%M:%S"):
        try:
            from datetime import datetime as _dtm
            return _dtm.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


@dataclass
class Classification:
    state_code: int
    state_name: str
    risk_level: Optional[str]
    evidence: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "state_code": self.state_code,
            "state_name": self.state_name,
            "risk_level": self.risk_level,
            "evidence": self.evidence,
        }


def classify(row: Mapping[str, Any], cutoff: date) -> Classification:
    """对单行履约项在给定截止日做九级判定（纯函数）。

    截止日语义（DESIGN D6）：驾驶舱实时判定传当天；月报复算传当期最后一天。
    """
    ab = _s(row.get("lifecycle_ab"))
    ac = _s(row.get("exception_ac"))
    i_archived = _s(row.get("project_status")) == PROJECT_ARCHIVED
    af = to_date(row.get("plan_delivery"))
    ak = to_date(row.get("plan_accept"))
    kd = to_date(row.get("baseline_close"))

    def ev(**kw):
        kw.update({"ab": ab, "cutoff": cutoff.isoformat()})
        return kw

    # ── 交付段 1/2/3（AB ∈ 交付前段）── IFS 短路，异常优先于到期 ──
    if ab in PRE_DELIVERY_STATES:
        if ac == DELIVERY_EXCEPTION:
            return Classification(3, STATE_NAMES[3], RISK_LEVEL[3],
                                  ev(branch="delivery_exception"))
        if af is not None and af < cutoff:
            return Classification(2, STATE_NAMES[2], RISK_LEVEL[2],
                                  ev(branch="delivery_overdue", af=af.isoformat()))
        return Classification(1, STATE_NAMES[1], None,
                              ev(branch="delivery_normal",
                                 af=af.isoformat() if af else ""))

    # ── 验收段 4/5/6（AB ∈ {交付邮件已归档, 验收文件交接中}）──
    if ab in ACCEPT_PHASE_STATES:
        if ac == ACCEPT_EXCEPTION:
            return Classification(6, STATE_NAMES[6], RISK_LEVEL[6],
                                  ev(branch="accept_exception"))
        if ak is not None and ak < cutoff:
            return Classification(5, STATE_NAMES[5], RISK_LEVEL[5],
                                  ev(branch="accept_overdue", ak=ak.isoformat()))
        return Classification(4, STATE_NAMES[4], None,
                              ev(branch="accept_normal",
                                 ak=ak.isoformat() if ak else ""))

    # ── 服务/结项段 7/8/9（AB = 验收文件已归档）──
    if ab == ACCEPT_ARCHIVED:
        if i_archived:
            return Classification(9, STATE_NAMES[9], None, ev(branch="closed"))
        if kd is not None and kd < cutoff:
            return Classification(8, STATE_NAMES[8], RISK_LEVEL[8],
                                  ev(branch="close_overdue", k=kd.isoformat()))
        return Classification(7, STATE_NAMES[7], None,
                              ev(branch="service_normal",
                                 k=kd.isoformat() if kd else ""))

    # AB 为空或未知：无法判定，按黄金基准行为应落不到这里（数据卫生问题）
    return Classification(1, STATE_NAMES[1], None,
                          ev(branch="unknown_ab_treated_normal"))


def classify_many(rows, cutoff: date):
    return [classify(r, cutoff) for r in rows]
