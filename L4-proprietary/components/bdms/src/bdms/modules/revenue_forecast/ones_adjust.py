"""ones_adjust — 数据源1调整层（财报为基，ONES 微调）。

owner 需求（2026-12-24 11:20）：
  针对数据源1（财报数据）：按 BI 履约 ID 对应关系查找 ONES 相应记录，
  按对应记录的「预估交付完成日期」「履约项异常/变更备注」
  调整对应的预计可确收金额；基于财报数据做预估，不对财报数据做任何改动。

设计（source 隔离覆盖层，v1.7）：
  - 本模块只产出 source='ones_adjust' 的调整行，绝不 UPDATE/覆盖 report 行；
  - 关联键：report.obligation_id == ONES.BI-履约ID；兜底 合同号+标题归一化；
  - 调整语义：
      1) 异常/变更备注含 取消/终止/不执行 → 金额归 0（PENDING_REVERSE，备注留档）；
      2) 预估交付完成日期跨年（≥ 次年）→ 从 DUE 移 IN_PIPELINE/future（金额保留）；
      3) 预估交付日期在年内但与财报 due_date 不同 → 重排 dyn_month；
      4) 财报原排次年后(FUTURE_YEAR) 但 ONES 显示本年账期月后可交付 → 调增（adjust_early）；
      5) 无差异 → 不产调整行（空操作）。
  - 金额守恒：默认只重排/移桶，不改变金额总量；只有明确取消才归 0。
  - 输出 AdjustLine（source='ones_adjust'），adjust_reason 写入 human_review。

纯函数：不读文件/DB、不取系统时间；金额单位元。
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass
from typing import Iterable, Optional

# ─── 语义常量 ───
CANCEL_MARK = re.compile(r"取消|终止|不执行|作废|暂缓", re.IGNORECASE)
DELAY_MARK = re.compile(r"延期|推迟|顺延|延迟", re.IGNORECASE)
# 延期补充协议：必须「协议」与「延期/延长/顺延」共现，或明确「延长/顺延 至 次年」。
# 禁止裸「延期」——实测噪声大（维保期限/授权期限/合同续期均命中）。
DELAY_AGREEMENT = re.compile(
    r"(补充协议|补充合同)[^。\n]{0,40}(延期|延长|顺延)"
    r"|(延期|延长|顺延)[^。\n]{0,40}(补充协议|补充合同)"
    r"|延长[^。\n]{0,20}(2027|2028|2029|27年|28年|29年)"
    r"|顺延[^。\n]{0,20}(2027|2028|2029|27年|28年|29年)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ReportLine:
    """财报行的只读视图（用于调整计算，绝不写回）。"""
    obligation_id: str
    contract_no: str
    contract_name: str
    product_code: str
    category_group: str
    revenue_method: str
    dyn_category: str
    dyn_month: Optional[int]
    dyn_counted: float
    raw_due: str
    due_date: Optional[str]
    amount_future: float
    report_plan_month: str = ""
    dyn_in_plan: bool = True


@dataclass(frozen=True)
class OnesRow:
    """ONES 履约记录视图（字段名与导出 JSON 对应）。"""
    id: str
    bi_obligation_id: str
    contract_no: str
    title: str
    product_code: str
    est_deliver: str          # 预估交付完成日期
    est_deliver_budget: str   # 预算-预估交付完成日期
    est_accept: str           # 预估验收完成日期
    exception_note: str       # 履约项异常/变更备注
    status: str
    ltype: str                # 履约类型
    note: str = ""            # 备注（col37）
    pmo_note: str = ""        # PMO备注（col38）
    amount: float = 0.0


@dataclass(frozen=True)
class AdjustLine:
    """调整行（source='ones_adjust'），amount 为调整后金额。"""
    period: str
    obligation_id: str
    contract_no: str
    contract_name: str
    product_code: str
    category_group: str
    revenue_method: str
    dyn_category: str
    dyn_month: Optional[int]
    amount: float
    original_amount: float        # 财报原金额（留档）
    adjust_reason: str
    source: str = "ones_adjust"
    confidence: str = "med"
    basis: str = ""
    human_review: Optional[str] = None


# ─── 归一化工具 ───

def _norm_title(t: str) -> str:
    """标题归一化：去【服务N/M】【产品】前缀、去空格、去标点。"""
    t = re.sub(r"【[^】]*】", "", t or "")
    t = re.sub(r"[\s\-_（）()*]+", "", t)
    return t.lower()


def _parse_ym(s: Optional[str]) -> Optional[int]:
    """账期 YYYYMM → 202611 形式的 int，用于「未来」比较。"""
    if not s or len(str(s).strip()) < 6:
        return None
    try:
        return int(str(s).strip()[:6])
    except ValueError:
        return None


def _parse_date(s: Optional[str]) -> Optional[_dt.date]:
    if not s or not str(s).strip():
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return _dt.datetime.strptime(str(s).strip(), fmt).date()
        except ValueError:
            continue
    m = re.search(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})", str(s))
    if m:
        try:
            return _dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


# ─── 匹配 ───

def match_report_ones(
    report_lines: Iterable[ReportLine],
    ones_rows: Iterable[OnesRow],
) -> list[tuple[ReportLine, OnesRow]]:
    """按 BI-履约ID 精确匹配；兜底 合同号+标题归一化。

    返回 [(report_line, ones_row), ...]，同一 report 行最多匹配一个 ONES 行。
    """
    ones_list = list(ones_rows)
    by_bi: dict[str, list[OnesRow]] = {}
    by_ct: dict[tuple[str, str], list[OnesRow]] = {}
    for o in ones_list:
        bi = (o.bi_obligation_id or "").strip()
        if bi:
            by_bi.setdefault(bi, []).append(o)
        key = (o.contract_no or "").strip(), _norm_title(o.title)
        if key[0]:
            by_ct.setdefault(key, []).append(o)

    matched: list[tuple[ReportLine, OnesRow]] = []
    used_ones: set[str] = set()
    for r in report_lines:
        hit: Optional[OnesRow] = None
        # 1) BI-履约ID 精确
        cand = by_bi.get((r.obligation_id or "").strip(), [])
        for o in cand:
            if o.id not in used_ones:
                hit = o
                break
        # 2) 合同号 + 标题兜底
        if hit is None:
            key = (r.contract_no or "").strip(), _norm_title(r.contract_name or r.product_code or "")
            for o in by_ct.get(key, []):
                if o.id not in used_ones:
                    hit = o
                    break
        if hit is not None:
            matched.append((r, hit))
            used_ones.add(hit.id)
    return matched


# ─── 调整规则 ───

# ─── 置信度 v2 状态分档（owner 2026-12-27 拍板，依据 194 行人工裁决反推）───
# S3 已完成收入确认：归档 = 交付事实成立
_CONF_S3 = {"验收文件已归档", "交付邮件已归档"}
# S2 已交付·待财务入账：交接中 / 实施已完成 = 交付已完成，仅差财务入账（Rex：120 行交接中全确认）
_CONF_S2 = {"交付邮件交接中", "验收文件交接中", "实施已完成"}
# S1 仅计划交付日：尚未交付，只有一个预估交付日支持本年
_CONF_S1 = {"实施进行中", "义务已拆分", "实施未开始"}
_CONF_RANK = {"high": 3, "med": 2, "low": 1}


def _confidence(status: str, note: str, asof: Optional[_dt.date] = None,
                ones_date: Optional[_dt.date] = None,
                pmo_note: str = "") -> str:
    """调整行置信度（纯函数）。

    综合判定（owner 2026-12-27：status + 预估交付完成日期 + 异常备注 + 备注 + PMO备注）：
      - 状态分档 S3/S2/S1/S0 → high/med/low/med；
      - 异常备注（真实枚举）与「计划交付日已过期未归档」**只对未交付档（S1/S0）生效**，
        已交付/已归档（S2/S3）交付事实优先、不降级（Rex：交接中=已交付仅差入账）；
      - 延期补充协议（协议+延期共现 / 明确延至次年）→ 封顶 low，须人工复核。
    """
    st = (status or "").strip()
    if st in _CONF_S3:
        base = "high"
    elif st in _CONF_S2:
        base = "high"          # S2：交付已完成（owner 2026-12-27 拍板）
    elif st in _CONF_S1:
        base = "low"
    else:
        base = "med"
    n = (note or "").strip()
    pmo = (pmo_note or "").strip()
    delivered = st in _CONF_S2 or st in _CONF_S3
    if base == "low":
        return "low"                       # S1：仅计划日，未交付
    # 未交付档：异常 / 过期 / 延期补充协议 → 封顶 low
    if not delivered:
        if n:
            return "low"
        if DELAY_AGREEMENT.search(n) or DELAY_AGREEMENT.search(pmo):
            return "low"
        if (asof is not None and ones_date is not None
                and ones_date < asof and st not in _CONF_S3):
            return "low"
    return base


def _cancel_or_delay(note: str) -> Optional[str]:
    """备注语义判定：cancel / delay / None（正常）。"""
    if not note or not str(note).strip():
        return None
    if CANCEL_MARK.search(note):
        return "cancel"
    if DELAY_MARK.search(note):
        return "delay"
    return None


def apply_adjustment(
    report: ReportLine,
    ones: OnesRow,
    period: str,
    forecast_year: int,
    period_yyyymm: Optional[int] = None,
) -> Optional[AdjustLine]:
    """对单条财报行应用 ONES 调整，返回调整行；无差异返回 None。

    规则（owner 2026-12-24）：
      - 异常/变更备注 → 取消类：金额归 0，PENDING_REVERSE，human_review 留原因；
      - 预估交付完成日期 → 跨 forecast_year：DUE → IN_PIPELINE（金额保留、月份置 None）；
      - 预估交付日期年内且 != 财报 due_date：重排 dyn_month（取 ONES 日期月份）；
      - 备注含延期：金额不变、月份按 ONES 交付日期重排、human_review 记「延期」；
      - FUTURE_YEAR + ONES 交付日在本年账期月之后：调增（adjust_early，+amount_future）；
      - 其余：返回 None（无调整）。
    """
    note = (ones.exception_note or "").strip()
    semantic = _cancel_or_delay(note)

    # 取消/终止 → 金额归 0
    if semantic == "cancel":
        return AdjustLine(
            period=period, obligation_id=report.obligation_id,
            contract_no=report.contract_no, contract_name=report.contract_name,
            product_code=report.product_code or "",
            category_group=report.category_group,
            revenue_method=report.revenue_method,
            dyn_category="PENDING_REVERSE", dyn_month=None,
            amount=0.0, original_amount=report.dyn_counted,
            adjust_reason=f"ONES 异常备注取消/终止：{note}",
            confidence="low",
            human_review=f"adjust_cancel:{note}",
        )

    # Q1 唯一数据源：只认「预估交付完成日期」(执行口径)。
    # 交付日为空时禁止回退验收日/预算日（2026-12-27：验收日回退致 12 个无交付日行误入提前调入）。
    ones_date = _parse_date(ones.est_deliver)
    report_date = _parse_date(report.due_date) or _parse_date(report.raw_due)

    # 跨年：DUE → IN_PIPELINE（金额保留）
    if ones_date and ones_date.year > forecast_year:
        if report.dyn_category.startswith("DUE"):
            return AdjustLine(
                period=period, obligation_id=report.obligation_id,
                contract_no=report.contract_no, contract_name=report.contract_name,
                product_code=report.product_code or "",
                category_group=report.category_group,
                revenue_method=report.revenue_method,
                dyn_category="IN_PIPELINE", dyn_month=None,
                amount=report.dyn_counted, original_amount=report.dyn_counted,
                adjust_reason=f"ONES 预估交付 {ones_date} 跨年 → 移出 2026 确收",
                confidence="med",
                human_review=f"adjust_cross_year:{ones_date}",
            )
        # 已在 pipeline → 无需调整
        return None

    # 年内重排月份（仅未来计划：交付月 >= 账期月才重排；历史交付不回填重排）
    if ones_date and ones_date.year == forecast_year:
        new_month = ones_date.month
        period_ym = period_yyyymm or _parse_ym(period)
        is_future = period_ym is None or (ones_date.year * 100 + new_month) >= period_ym
        if (report.dyn_category.startswith("DUE") and report.dyn_month != new_month
                and is_future):
            reason = f"ONES 预估交付 {ones_date} → 重排 {new_month} 月"
            if semantic == "delay":
                reason += f"（备注：{note}）"
            return AdjustLine(
                period=period, obligation_id=report.obligation_id,
                contract_no=report.contract_no, contract_name=report.contract_name,
                product_code=report.product_code or "",
                category_group=report.category_group,
                revenue_method=report.revenue_method,
                dyn_category=report.dyn_category, dyn_month=new_month,
                amount=report.dyn_counted, original_amount=report.dyn_counted,
                adjust_reason=reason,
                confidence="med",
                human_review=f"adjust_month:{new_month}" + (f":delay:{note}" if semantic == "delay" else ""),
            )

    # 调增（2b）：财报原排 forecast_year 之后（FUTURE_YEAR），但 ONES 显示
    # 可在本年内、账期月之后交付 → 移入本年确收（+amount_future）。
    # 仅对 FUTURE_YEAR 生效；历史交付日（≤账期月末）不算调增，防误判。
    if ones_date and ones_date.year == forecast_year and report.dyn_category == "FUTURE_YEAR":
        period_ym = period_yyyymm or _parse_ym(period)
        if period_ym is not None:
            pm = period_ym % 100
            period_end = _dt.date(forecast_year, pm, 1)
            # 账期月最后一天 = 次月1日 - 1天
            if pm == 12:
                period_end = _dt.date(forecast_year, 12, 31)
            else:
                period_end = _dt.date(forecast_year, pm + 1, 1) - _dt.timedelta(days=1)
        else:
            period_end = None
        is_future_within_year = period_end is None or ones_date > period_end
        if is_future_within_year and report.amount_future > 0:
            return AdjustLine(
                period=period, obligation_id=report.obligation_id,
                contract_no=report.contract_no, contract_name=report.contract_name,
                product_code=report.product_code or "",
                category_group=report.category_group,
                revenue_method=report.revenue_method,
                dyn_category="DUE_2026", dyn_month=ones_date.month,
                amount=report.amount_future, original_amount=0.0,
                adjust_reason=(
                    f"ONES 预估交付 {ones_date} 在本年内（财报原排次年后）→ 调增 {forecast_year} 确收"
                ),
                confidence=_confidence(ones.status, note,
                                        asof=_dt.date.today(),
                                        ones_date=ones_date,
                                        pmo_note=ones.pmo_note),
                human_review=f"adjust_early:{ones_date}",
            )

    # 无差异
    return None


def adjust_report(
    report_lines: Iterable[ReportLine],
    ones_rows: Iterable[OnesRow],
    period: str,
    forecast_year: int,
    period_yyyymm: Optional[int] = None,
) -> list[AdjustLine]:
    """批量：匹配 → 逐行调整 → 返回调整行（不写 report）。

    period_yyyymm：账期 int（如 202611）；缺省由 period 解析。
    月份重排仅对 ONES 交付日期 >= 账期月的「未来计划」生效。
    """
    out: list[AdjustLine] = []
    for report, ones in match_report_ones(report_lines, ones_rows):
        adj = apply_adjustment(report, ones, period, forecast_year, period_yyyymm)
        if adj is not None:
            out.append(adj)
    return out
