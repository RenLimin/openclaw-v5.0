"""fivepart — 确认收入预算·五段式口径聚合（纯函数，Phase 5）。

owner 2026-12-24 14:04 确认的五段（仅保留名称）：
  ① 财报已确收      —— report.actual_ytd（历史事实，不调整）
  ② 财报预计确收    —— 财报「确收汇总」预计确收列（方案甲，新签/递延拆分）
  ③ ONES调整-已确收 —— 财报 AR 终止/消失冲减（主，全自动）+ ones_adjust 取消（补充例外）
  ④ ONES调整-预计确收 —— ones_adjust 重排/跨年移出类，按 ONES 交付日期自动重排
  ⑤ 预计确收新增（ONES）—— ones_supplement 增量（2026.12 新归档合同）

设计约定：
  - 输入为 forecast_line 行 dict 列表（含 source/category_group/human_review）；
  - 已确收段只取 source='report' 的 actual_ytd，其余段按 source 隔离；
  - ③ 终止：净额 = -amount_future（冲减原已确收额）；④ 重排：净额 = dyn_counted - amount_future，
    跨年移出（adjust_cross_year）按 -amount_future；⑤ 取 ones_supplement 的 dyn_counted；
  - category_group 为空的行不进任何段（与 report 现行口径一致）；
  - 守恒：总额 = Σ五段 total（每段 total = Σ by_group）。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# ─── 五段标识（owner 确认顺序） ───

SEG_ACTUAL = "actual"          # ① 财报已确收
SEG_EXPECT = "expect"          # ② 财报预计确收
SEG_ACTUAL_ADJ = "actual_adj"  # ③ 已确收调整
SEG_EXPECT_ADJ = "expect_adj"  # ④ 预计确收调整
SEG_ONES = "ones"              # ⑤ ONES预计确收

FIVEPART_ORDER = ["财报已确收", "财报预计确收", "ONES调整-已确收", "ONES调整-预计确收", "预计确收新增（ONES）"]

# 每段溯源与单位（v3.3）：金额一律以「元」计算/存储；source_unit 为源 sheet/系统原始单位。
# ①财报「汇总」sheet 原始为万元（入库时按元归一，与预算执行表 AD 交叉一致）；
# ②③取自「预算执行表」原始为元；④⑤来自 ONES，元。
FIVEPART_META = {
    SEG_ACTUAL:     {"source_unit": "万元", "source_name": "财报·汇总sheet",
                     "logic": "YTD 实际确收，历史事实不改"},
    SEG_EXPECT:     {"source_unit": "元", "source_name": "财报·预算执行表",
                     "logic": "账期月后未来月净预计（剩余义务法，已抵扣提前确收）"},
    SEG_ACTUAL_ADJ: {"source_unit": "元", "source_name": "财报AR列 + ONES异常",
                     "logic": "财报终止/消失(AR)冲减，全自动；ONES取消为补充例外"},
    SEG_EXPECT_ADJ: {"source_unit": "元", "source_name": "ONES·预计交付日期",
                     "logic": "按ONES交付日期重排；跨年移出，自动对比"},
    SEG_ONES:       {"source_unit": "元", "source_name": "ONES·新归档履约义务",
                     "logic": "财报外新增，归档≥账期次月，按交付日期预估"},
}
UNIT_BASE = "元"
FIVEPART_KEYS = [SEG_ACTUAL, SEG_EXPECT, SEG_ACTUAL_ADJ, SEG_EXPECT_ADJ, SEG_ONES]

GROUPS = ("新签", "递延")

# human_review 标记值（与 ones_adjust 一致；跨年/月份带日期/月后缀，用前缀匹配）
REVIEW_CANCEL = "adjust_cancel"
REVIEW_CROSS_YEAR_PREFIX = "adjust_cross_year"
REVIEW_MONTH_PREFIX = "adjust_month:"
REVIEW_EARLY_PREFIX = "adjust_early:"


def _empty_seg() -> Dict[str, Any]:
    return {"total": 0.0, "by_group": {"新签": 0.0, "递延": 0.0}}


def aggregate_fivepart(
    rows: List[dict],
    excluded_keys: Optional[set] = None,
) -> Dict[str, Any]:
    """把 forecast_line 行列表聚合为五段。

    excluded_keys: 可选的 (source, obligation_id) 集合——持续规则下当前生效
                   （active）的人工剔除行；命中行整行不计入任何段。
                   stale（条件已变待重核）不在集合内，回归自动规则。
    返回 {segment_key: {total, by_group:{新签,递延}}, ...} + {"total"}。
    金额单位：元（与 forecast_line 一致）。
    """
    segs = {k: _empty_seg() for k in FIVEPART_KEYS}
    excluded_keys = excluded_keys or set()
    excluded_count = 0
    excluded_amount = 0.0

    for r in rows:
        # 持续规则：active 人工剔除行整行跳过（不改写金额，仅聚合层扣减）。
        # 同步累计其原本对④的净贡献（ones_adjust: dyn_counted-amount_future），
        # 作为「剔除导致本年确收减少」的审计额。
        if (r.get("source"), r.get("obligation_id")) in excluded_keys:
            excluded_count += 1
            if r.get("source") == "ones_adjust":
                excluded_amount += float(r.get("dyn_counted") or 0.0) - float(
                    r.get("amount_future") or 0.0)
            continue
        group = r.get("category_group") or ""
        if group not in GROUPS:
            continue
        source = r.get("source") or "report"
        human = r.get("human_review")

        if source == "report":
            # ① 已确收（历史事实）
            actual = float(r.get("actual_ytd") or 0.0)
            if actual:
                segs[SEG_ACTUAL]["by_group"][group] += actual
            # ② 预计确收（方案甲：财报汇总 sheet 预计确收列 → locked_year 落库）
            expect = float(r.get("locked_year") or 0.0)
            if expect:
                segs[SEG_EXPECT]["by_group"][group] += expect
        elif source == "ones_adjust":
            amt_future = float(r.get("amount_future") or 0.0)
            dyn = float(r.get("dyn_counted") or 0.0)
            if human and human.startswith(REVIEW_CANCEL):
                # ③ 终止：冲减已确收
                segs[SEG_ACTUAL_ADJ]["by_group"][group] += -amt_future
            elif human and human.startswith(REVIEW_MONTH_PREFIX):
                # ④ 重排：净额 = 调整后 - 原额（同月重排金额不变则 0）
                segs[SEG_EXPECT_ADJ]["by_group"][group] += (dyn - amt_future)
            elif human and human.startswith(REVIEW_CROSS_YEAR_PREFIX):
                # ④ 跨年移出：DUE → IN_PIPELINE（金额保留但移出 2026 口径）
                # 对 2026 预计确收的净效应 = -原额
                segs[SEG_EXPECT_ADJ]["by_group"][group] += -amt_future
            elif human and human.startswith(REVIEW_EARLY_PREFIX):
                # ④ 调增：FUTURE_YEAR（原排次年）→ ONES 本年可交付，移入本年
                # amount_future 列存原额=0、dyn_counted=调入额，净效应 = +调入额
                segs[SEG_EXPECT_ADJ]["by_group"][group] += (dyn - amt_future)
            else:
                # 兜底：无 human_review 的 adjust 行按重排处理
                segs[SEG_EXPECT_ADJ]["by_group"][group] += (dyn - amt_future)
        elif source == "ones_supplement":
            # ⑤ ONES 增量
            dyn = float(r.get("dyn_counted") or 0.0)
            if dyn:
                segs[SEG_ONES]["by_group"][group] += dyn

    for k in FIVEPART_KEYS:
        segs[k]["total"] = segs[k]["by_group"]["新签"] + segs[k]["by_group"]["递延"]

    segs["total"] = sum(segs[k]["total"] for k in FIVEPART_KEYS)
    segs["excluded_count"] = excluded_count
    segs["excluded_amount"] = round(excluded_amount, 2)
    return segs


def apply_financial_calibration(
    conn,
    segs: Dict[str, Any],
    period: str,
    actual_ytd: Optional[float] = None,
) -> Dict[str, Any]:
    """把财报权威校准统一注入聚合结果（v3.3，金额单位：元）。

    ① 已确收：优先按预算执行表 AD 列权威分组（与财报汇总逐格一致），明细缺失时按 actual_ytd 比例缩放；
    ② 预计确收：用「预算执行表」明细净口径（剩余义务法）覆盖；
    ③ 已确收调整：在 ONES 异常取消之上，叠加财报 AR「2026消失金额」（负值）。
    幂等：同一 segs 只调用一次。
    """
    from .summary_expect import (
        load_summary_expect, get_disappeared, get_actual_groups,
    )

    warnings = segs.setdefault("_warnings", [])

    # ① 已确收分组：优先用预算执行表 AD 列权威分组（与财报「汇总」实际确收逐格一致，
    # owner 2026-12-28）。AD 合计即 actual_ytd；明细缺失时回退到旧的总额比例缩放，
    # 但必须显式告警（owner 2026-12-28：禁止静默回退）。
    if actual_ytd:
        ag = get_actual_groups(conn, period)
        if ag and (ag.get("新签") or ag.get("递延")):
            segs[SEG_ACTUAL]["by_group"]["新签"] = float(ag["新签"])
            segs[SEG_ACTUAL]["by_group"]["递延"] = float(ag["递延"])
            segs[SEG_ACTUAL]["group_source"] = "ad_authoritative"
        else:
            ta = sum(segs[SEG_ACTUAL]["by_group"].values())
            scale = actual_ytd / ta if ta else 0.0
            for g in segs[SEG_ACTUAL]["by_group"]:
                segs[SEG_ACTUAL]["by_group"][g] *= scale
            segs[SEG_ACTUAL]["group_source"] = "scaled_fallback"
            warnings.append({
                "seg": SEG_ACTUAL,
                "code": "actual_group_fallback",
                "msg": "预算执行表明细缺失：①已确收新签/递延分组按总额比例估算，可能与财报「汇总」不一致",
            })
        segs[SEG_ACTUAL]["total"] = float(actual_ytd)

    # ② 净预计确收（剩余义务法：未来月毛额 − 已提前确收抵扣）
    expect = load_summary_expect(conn, period)
    origin = (expect or {}).get("_origin")
    if expect and (expect.get("expect_new") or expect.get("expect_defer")) \
            and origin == "live_detail":
        # 实时明细：剩余义务法净额，带毛额/抵扣拆分（owner 2026-12-28 权威路径）
        segs[SEG_EXPECT]["by_group"]["新签"] = float(expect["expect_new"])
        segs[SEG_EXPECT]["by_group"]["递延"] = float(expect["expect_defer"])
        segs[SEG_EXPECT]["total"] = float(expect["expect_new"]) + float(expect["expect_defer"])
        segs[SEG_EXPECT]["gross_by_group"] = {
            "新签": float(expect.get("gross_new", 0.0)),
            "递延": float(expect.get("gross_defer", 0.0)),
        }
        segs[SEG_EXPECT]["already_by_group"] = {
            "新签": float(expect.get("already_new", 0.0)),
            "递延": float(expect.get("already_defer", 0.0)),
        }
        segs[SEG_EXPECT]["gross_total"] = float(expect.get("gross_total", 0.0))
        segs[SEG_EXPECT]["already_total"] = float(expect.get("already_total", 0.0))
        segs[SEG_EXPECT]["net_source"] = "detail_remaining_obligation"
    elif expect and (expect.get("expect_new") or expect.get("expect_defer")) \
            and origin == "snapshot_gross":
        # 实时明细缺失、回退快照表：快照是旧「毛额」口径（无抵扣拆分）。
        # 金额仍可用但口径从净额退化为毛额，必须显式告警（禁止静默换口径）。
        segs[SEG_EXPECT]["by_group"]["新签"] = float(expect["expect_new"])
        segs[SEG_EXPECT]["by_group"]["递延"] = float(expect["expect_defer"])
        segs[SEG_EXPECT]["total"] = float(expect["expect_new"]) + float(expect["expect_defer"])
        segs[SEG_EXPECT]["net_source"] = "snapshot_gross_fallback"
        warnings.append({
            "seg": SEG_EXPECT,
            "code": "expect_snapshot_gross_fallback",
            "msg": "预算执行表实时明细缺失：②预计确收回退为快照「毛额」口径（非剩余义务法净额），"
                   "抵扣提前确收无法展示，请重新导入/重算该账期",
        })
    else:
        # 明细与快照均无：②保留聚合原值，显式告警（禁止静默）
        segs[SEG_EXPECT]["net_source"] = "missing_detail"
        warnings.append({
            "seg": SEG_EXPECT,
            "code": "expect_detail_missing",
            "msg": "预算执行表明细与快照均缺失：②预计确收未用剩余义务法净口径，毛额/抵扣提前确收无法展示",
        })

    # ③ 财报终止消失（AR）叠加到 ONES 取消冲减之上
    disp = get_disappeared(conn, period)
    if disp:
        segs[SEG_ACTUAL_ADJ]["by_group"]["新签"] += float(disp["disappear_new"])
        segs[SEG_ACTUAL_ADJ]["by_group"]["递延"] += float(disp["disappear_defer"])
        segs[SEG_ACTUAL_ADJ]["total"] = (
            segs[SEG_ACTUAL_ADJ]["by_group"]["新签"]
            + segs[SEG_ACTUAL_ADJ]["by_group"]["递延"]
        )
    else:
        # 预算执行表明细缺失：财报 AR 终止消失未叠加，③仅含 ONES 取消冲减（显式告警）
        warnings.append({
            "seg": SEG_ACTUAL_ADJ,
            "code": "disappeared_detail_missing",
            "msg": "预算执行表明细缺失：③未叠加财报 AR 终止消失，仅含 ONES 取消冲减",
        })

    for k in FIVEPART_KEYS:
        segs[k]["total"] = segs[k]["by_group"]["新签"] + segs[k]["by_group"]["递延"]
    segs["total"] = sum(segs[k]["total"] for k in FIVEPART_KEYS)
    return segs
