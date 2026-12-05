"""KPI4/KPI5 履约项交付偏差计算（纯函数）。

逐行 1:1 复刻 2026交付月报「签约」BQ:BX 公式（黄金基准 AC2）：
  BQ 计划差异 = IF(AE=0,-9999, IF(ISNA(AF),0, IF(AF=0,0, AE-AF)))
  BR         = 按差异 → 当期未填写/延后/提前/一致
  BS 是否跨月 = IF(OR(BQ∈{0,-9999}, AC=交付异常),"不统计", 同年同月→否 否则→是)
  BT 计划扣分 = IF(OR(BR∈{一致,当期未填写}, BS=不统计),0, IF(AND(BS=否,|BQ|<15),0.5,1))
  BU 按时差异 = IF(VLOOKUP(AB→图例)="未实施",0, IF(OR(AE=0,AG=0),-9999, AG-AE))
  BV/BW/BX 与 BR/BS/BT 同构。

-9999 哨兵＝"当期未填写"，**不计偏差、不进扣分分母**（D7）。
日期空 ↔ Excel 序列号 0；进入考核＝"已填写且非异常且非一致"。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional

from bdms.modules.cockpit.state_engine import to_date, _s

NOT_FILLED = -9999
DELIVERY_EXCEPTION = "履约项交付异常"

# 图例 M:N：这三类 AB 状态 VLOOKUP 到"未实施"
NOT_IMPLEMENTED_STATES = frozenset({"实施未开始", "义务已拆分", "实施进行中"})


@dataclass
class DeviationRow:
    diff: int
    early_late: str        # 一致 / 提前 / 延后 / 当期未填写
    cross_month: str       # 是 / 否 / 不统计
    score: float           # 0 / 0.5 / 1

    def as_dict(self) -> dict:
        return {"diff": self.diff, "early_late": self.early_late,
                "cross_month": self.cross_month, "score": self.score}


def _label(diff: int) -> str:
    if diff == NOT_FILLED:
        return "当期未填写"
    if diff > 0:
        return "延后"
    if diff < 0:
        return "提前"
    return "一致"


def _cross(diff: int, same_month: Optional[bool], is_exception: bool) -> str:
    if diff == 0 or diff == NOT_FILLED or is_exception:
        return "不统计"
    return "否" if same_month else "是"


def _score(label: str, cross: str, diff: int) -> float:
    if label in ("一致", "当期未填写") or cross == "不统计":
        return 0.0
    if cross == "否" and abs(diff) < 15:
        return 0.5
    return 1.0


def plan_deviation(row: Mapping[str, Any]) -> DeviationRow:
    """KPI4 交付计划准确率：AE(预估交付) − AF(预算预估交付)。"""
    ae = to_date(row.get("ae_est_delivery"))
    af = to_date(row.get("af_plan_delivery"))
    is_exc = _s(row.get("exception_ac")) == DELIVERY_EXCEPTION
    if ae is None:                      # AE=0
        diff = NOT_FILLED
    elif af is None:                    # ISNA(AF) 或 AF=0
        diff = 0
    else:
        diff = (ae - af).days
    label = _label(diff)
    same = (ae.year == af.year and ae.month == af.month) if (ae and af) else None
    cross = _cross(diff, same, is_exc)
    score = _score(label, cross, diff)
    return DeviationRow(diff, label, cross, score)


def actual_deviation(row: Mapping[str, Any]) -> DeviationRow:
    """KPI5 按时交付率：AG(交付邮件发送) − AE(预估交付)；未实施→0。"""
    ab = _s(row.get("lifecycle_ab"))
    ae = to_date(row.get("ae_est_delivery"))
    ag = to_date(row.get("ag_mail_sent"))
    is_exc = _s(row.get("exception_ac")) == DELIVERY_EXCEPTION
    if ab in NOT_IMPLEMENTED_STATES:    # VLOOKUP→"未实施"
        diff = 0
    elif ae is None or ag is None:     # AE=0 或 AG=0
        diff = NOT_FILLED
    else:
        diff = (ag - ae).days
    label = _label(diff)
    same = (ae.year == ag.year and ae.month == ag.month) if (ae and ag) else None
    cross = _cross(diff, same, is_exc)
    score = _score(label, cross, diff)
    return DeviationRow(diff, label, cross, score)



def calendar_month_diff(d1, d0) -> Optional[int]:
    """日历月差（与 Excel (YEAR*12+MONTH) 比较同款，D15）。d1 晚于 d0 为正。"""
    if d1 is None or d0 is None:
        return None
    return (d1.year - d0.year) * 12 + (d1.month - d0.month)


def plan_month_deviation(row: Mapping[str, Any]) -> Optional[int]:
    """KPI4 经营口径：AE(预估交付) 相对 AF(预算) 的日历月差（带符号）。

    -9999 未填写（AE 缺）或 AF 缺 → None（汇总中计 0、仍在分母，D15 与 Excel 同源）。
    """
    ae = to_date(row.get("ae_est_delivery"))
    af = to_date(row.get("af_plan_delivery"))
    return calendar_month_diff(ae, af)


def aggregate(rows, kind: str = "plan") -> dict:
    """KPI4/5 双口径汇总（D14）。

    返回：
      - caliber_month_report（默认 A，复刻月报）：分母=全部有效履约项；
      - caliber_strict（B，严格考核）：分母=进入考核且已填写（跨月∈是/否）。
    另对 KPI4(plan) 给出经营口径月数偏差 mean_abs_month（D15，全量分母）。
    """
    fn = plan_deviation if kind == "plan" else actual_deviation
    scored = 0.0
    total = 0
    assessed = 0
    half = full = 0
    not_filled = 0
    abs_month_sum = 0
    for r in rows:
        d = fn(r)
        total += 1
        if d.diff == NOT_FILLED:
            not_filled += 1
        if d.cross_month in ("是", "否"):
            assessed += 1
            scored += d.score
            half += int(d.score == 0.5)
            full += int(d.score == 1.0)
        if kind == "plan":
            md = plan_month_deviation(r)
            if md is not None:
                abs_month_sum += abs(md)

    def rate(denom: int):
        return round(scored / denom, 6) if denom else None

    out = {
        "kind": kind,
        "total_penalty": round(scored, 4),
        "total_rows": total,
        "assessed_count": assessed,
        "not_filled_count": not_filled,
        "score_05": half,
        "score_1": full,
        # A 默认（复刻月报实质口径，真实行数，无表头 +1）
        "deviation_rate": rate(total),
        "denominator_default": total,
        # B 严格考核口径
        "deviation_rate_strict": rate(assessed),
        "denominator_strict": assessed,
    }
    if kind == "plan":
        out["mean_abs_month"] = round(abs_month_sum / total, 6) if total else None
        out["mean_abs_month_denominator"] = total
    return out
