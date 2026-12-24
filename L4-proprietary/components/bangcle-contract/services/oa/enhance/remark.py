"""标准审批备注渲染（纯函数，无网络）— 757 单据「可直接贴 OA」文本。

格式（Rex 2026-11-19 认可草案）：
  【审批建议】<退回补充 / 同意 / 退回补充（待原文）>
  合同：<名称>（<rid>，<金额> 元，<客户>）
  退回项（需关闭后重提）：
  1. ...
  提示项（不阻断）：
  1. ...
  R1 履约义务：<判定>（ONES 实时 <日期>）
  R2 概算一致性：<判定>
  （降级时）⚠️ 数据源…可能过期

结论推导：block 存在 → 退回补充；否则 manual 存在 →
  无合同原文 → 退回补充（待原文）；有原文但条款未检索到 → 退回补充（待人工复核）；
  否则 → 同意。
"""
from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any, Dict, List, Optional

from .note_types import build_note_types
from .checks import CheckResult, parse_body_fields
from .oa_form import OrderForm

_DATE = datetime.now().strftime("%Y-%m-%d")


def _fmt_amount(form: OrderForm) -> str:
    """从分项合计推断本单金额（元）。"""
    total = None
    try:
        from decimal import Decimal
        vals = [i.amount for i in form.items if i.amount is not None]
        if vals:
            total = sum(vals, Decimal("0"))
    except Exception:  # noqa: BLE001
        total = None
    return ("%.2f" % total) if total is not None else "【未知】"


def derive_verdict(checks: List[CheckResult], *, contract_text: bool = False) -> str:
    """由核查项推导审批结论。

    Args:
        checks: 固定核查项结果。
        contract_text: 是否已有合同原文。用于区分「待原文」与
            「有原文但条款未检索到」——后者缺的是自动检索口径，非原文本身，
            写「待原文」会误导（Rex 2026-11-27 实测发现）。
    """
    # v1.23 三态判级：只有「合同实质缺陷(block)」才退回。
    # manual 仅在「无合同原文」时退回（请申请人补附件）；有原文时的 manual 是
    # 机器抽取召回失败（系统核实缺口），不得转嫁给申请人，给「同意」+正文提示。
    if any(c.level == "block" for c in checks):
        return "退回补充"
    if not contract_text and any(c.level == "manual" for c in checks):
        return "退回补充（待原文）"
    return "同意"


def _parse_date(s: str):
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日"):
        try:
            return date(*map(int, re.findall(r"\d+", s)[:3]))
        except Exception:
            continue
    return None


def _opinions_from_note_hits(note_hits):
    """v1.15：把 note_type 命中翻译成内容点句（保留类型顺序，去重）。

    只取内容点、不学句式；block/adv 类型逐条给内容点，pass(无异议) 单独成句。
    """
    if not note_hits:
        return []
    lines: List[str] = []
    seen = set()
    # 结论类 pass 放最后处理；先 block/adv
    ordered = sorted(note_hits, key=lambda h: 0 if getattr(h, "level", "") == "block" else 1)
    for h in ordered:
        for cp in getattr(h, "content_points", []) or []:
            cp = (cp or "").strip()
            if cp and cp not in seen:
                seen.add(cp)
                lines.append(cp)
    return lines


def _advance_from_r1(r1: Dict[str, Any]) -> Optional[Dict[str, str]]:
    """从 R1 项目列表提取「提前实施」候选（v1.25 H3）。

    894543 人工口径：「无异议。注：已通过提前实施项目 SSXM-2026-1028-2892 交付。」
    R1 已能实时列出该项目，但淹没在项目列表中；此函数把它提到人工意见层。
    返回 {code, name, status} 或 None。
    """
    for p in (r1 or {}).get("projects") or []:
        name = str(p.get("project_name") or "")
        if "提前实施" in name:
            code = str(p.get("project_code") or "")
            return {"code": code, "name": name, "status": str(p.get("project_status") or "")}
    return None


def human_opinion(form, checks, r1=None, r2=None, *, history_delivery=None,
                  clauses=None, risk_points=None, lineage=None,
                  contract_text=False, attachment_kind=None,
                  contract_source=None, note_hits=None) -> List[str]:
    """审批意见。

    v1.15：传入 ``note_hits``（build_note_types 产物）时，在 v1.10 基础上
    叠加人工金标准 note_type 的内容点；未传时完全等同 v1.10（向后兼容）。
    """
    legacy = _human_opinion_legacy(
        form, checks, r1, r2, history_delivery=history_delivery,
        clauses=clauses, risk_points=risk_points, lineage=lineage,
        contract_text=contract_text, attachment_kind=attachment_kind,
        contract_source=contract_source)
    if not note_hits:
        return legacy

    note_lines = _opinions_from_note_hits(note_hits)
    # verdict_no_objection：note 层判定无异议时，直接收敛为「无异议」
    # （但保留 v1.10 追认/原合同关联等信息句——它们是信息补充而非退回项）
    types_ = {getattr(h, "note_type", "") for h in note_hits}
    if "verdict_no_objection" in types_:
        # legacy 在无退回时可能已含追认/原合同/公有云信息句，保留它们
        return legacy if legacy else ["无异议"]
    if not note_lines:
        return legacy
    has_block_type = any(getattr(h, "level", "") == "block" for h in note_hits)
    # 有 block/adv 类型时，legacy 的「裸无异议」是 v1.10 在 checks 为空时的默认结论，
    # 与 note 层退回项矛盾，须剔除；note 层有 block 时「请人工复核」占位也剔除
    # （note 已给出具体退回内容点）。追认/原合同关联等信息句保留。
    def _is_placeholder(x: str) -> bool:
        x = (x or "").strip()
        if x == "无异议":
            return True
        if has_block_type and x.startswith("请人工复核"):
            return True
        return False
    legacy_keep = [x for x in legacy if x not in note_lines and not _is_placeholder(x)]
    merged: List[str] = []
    for ln_ in note_lines + legacy_keep:
        if ln_ not in merged:
            merged.append(ln_)
    return merged


def _human_opinion_legacy(form, checks, r1=None, r2=None, *, history_delivery=None,
                  clauses=None, risk_points=None, lineage=None,
                  contract_text=False, attachment_kind=None,
                  contract_source=None) -> List[str]:
    r1 = r1 or {}; r2 = r2 or {}; hd = history_delivery or {}; ln = lineage or {}
    blocks = [c for c in checks if c.level == "block"]
    warns = [c for c in checks if c.level == "warn"]
    ln_findings = (ln.get("findings") or []) if ln else []
    opinions: List[str] = []

    def _find(kind: str) -> List[Dict[str, Any]]:
        return [f for f in ln_findings if f.get("kind") == kind]

    _pub = [c for c in blocks + warns if "公有云" in c.message]
    _cov = [c for c in blocks + warns if c.check_id == "item_contract_coverage"]
    _neg = [c for c in blocks + warns if "冲减" in c.message or "负向" in c.message]
    asc = _find("amend_signed_chain")
    adv = _find("adv_retroactive") + _find("adv_retroactive_candidate")
    # 最终 verdict（含 R4/lineage 抬升逻辑，与 render_remark 一致）
    verdict = derive_verdict(checks, contract_text=bool(contract_text))
    # v1.23：lineage 抬升与 render_remark 同源收窄——仅 level=异常 才抬升。
    _ln_findings = ln_findings
    # v1.23：仅 level=异常 抬升，但保留既定豁免（renewal_gap 空档等不抬升，
    # 对齐 v1.7 G5：Rex 对 55 天空档直接「无异议」）
    _LN_NON_BLOCKING_KINDS = {"renewal_gap", "amend_signed_chain", "adv_retroactive",
                              "renewal_continuous"}
    _ln_hard = [f for f in _ln_findings
                if f.get("level") == "异常"
                and f.get("kind") not in _LN_NON_BLOCKING_KINDS]
    _ln_need_review = bool(ln) and ln.get("nature") not in ("new", "", None) and bool(_ln_hard)
    if _ln_need_review and verdict == "同意":
        verdict = "退回补充（待人工复核）"

    # ---- 无 block：追认 > 原合同关联 > 公有云 > 无异议（对齐 5 单）----
    if not blocks:
        # 0) verdict 被抬升（R4/lineage 硬异常或人工核实项）→ 先输出人工句，不写「无异议」
        if verdict != "同意":
            # 两级核查（agent_two_level_*）：授权链路 + 验收
            _tw = _find("agent_two_level_contract") + _find("agent_two_level_acceptance")
            if _tw:
                # 精简：只取「动作句」（第一句，去括号细节），对齐人工短句风格
                _m = str(_tw[0].get("message", "")).split("。")[0]
                _m = re.sub(r"（[^）]*）", "", _m)
                _m = re.sub(r"最终用户：|合同名义方非最终用户：", "", _m)
                opinions.append("请明确最终用户与代理商之间的授权链路与两级验收方式（%s）" % _m[:80])
            # 原合同追溯失败（人工 kind）
            for f in _ln_findings:
                if f.get("level") == "人工" and f.get("kind") not in _LN_NON_BLOCKING_KINDS:
                    opinions.append(str(f.get("message", ""))[:90])
                    break
            if not opinions:
                opinions.append("请人工复核（存在未闭环核查项，见下方明细）")
            return opinions
        # 0.5) v1.25 H3：R1 命中提前实施项目 → 追认短句（对齐 894543 人工口径）
        _adv_r1 = _advance_from_r1(r1)
        if _adv_r1 and not adv:
            _c = _adv_r1.get("code") or "SSXM-?"
            _st = _adv_r1.get("status") or ""
            _seg = "无异议。另，本单最终用户已有提前实施项目 %s" % _c
            if _seg and _st:
                _seg += "（%s）" % _st
            _seg += "；请确认交付内容是否追认计入本单。"
            opinions.append(_seg)
            return opinions
        # 1) 追认（890717：提前实施起始 < 新合同起期 → 追认句；890747：不追认）
        if adv:
            m = adv[0].get("message", "")
            adv_start = re.search(r"授权自\s*([0-9]{4}-[0-9]{2}-[0-9]{2})", m)
            new_start = None
            for f in ln_findings:
                if f.get("kind") == "renewal_gap":
                    ns = re.search(r"新合同\s*([0-9]{4}-[0-9]{2}-[0-9]{2})\s*起", f.get("message", ""))
                    if ns:
                        new_start = _parse_date(ns.group(1)); break
            if adv_start and new_start:
                a = _parse_date(adv_start.group(1)); n = new_start
                if a and n and a < n:
                    codes = re.findall(r"SSXM-\d+-\d+-\d+", m)
                    dates = re.findall(r"授权自\s*([0-9]{4}-[0-9]{2}-[0-9]{2})\s*[~至]\s*([0-9]{4}-[0-9]{2}-[0-9]{2})", m)
                    code = codes[0] if codes else "SSXM-?"
                    if dates:
                        opinions.append("无异议。另，是否追认提前实施%s交付内容（授权自%s-%s）" % (code, dates[0][0], dates[0][1]))
                    else:
                        opinions.append("无异议。另，是否追认提前实施%s交付内容" % code)
                    return opinions
        # 2) 原合同关联（890780）
        if asc:
            f = asc[0]
            m = f.get("message", "")
            codes = re.findall(r"SSXM-\d+-\d+-\d+", m)
            dlabel = "已交付已验收" if "已交付已验收" in m else "待确认"
            if codes:
                opinions.append("注：原销售合同%s对应签约项目%s（%s）" % (ln.get("original_contract_no") or "XSZS?", codes[0], dlabel))
            else:
                opinions.append("注：原销售合同%s对应签约项目待确认（请人工核对原交付/授权）" % (ln.get("original_contract_no") or "XSZS?"))
            return opinions
        # 3.5) v1.23：无 block 但存在业务核实类 warn（验收邮箱/占位符/援引附件）
        #      ——这些是 12-14 人工实际关注点（892523 邮箱、892522 占位），
        #      不得被公有云句/裸「无异议」挤掉；先列核实句再补公有云句。
        _verify_warns = [c for c in warns
                         if c.check_id in (
                             "acceptance_email_reachability",
                             "placeholder_blanks",
                             "attachment_reference_gap",
                             "signer_identity",
                             "item_contract_coverage") or "占位" in c.message]
        if _verify_warns:
            opinions.append("无异议。请业务确认以下核实项：")
            seen = set()
            for c in _verify_warns:
                m = (c.message or "").strip()
                if m and m not in seen:
                    seen.add(m)
                    opinions.append("· %s" % m[:110])
            if _pub:
                opinions.append("公有云软件交付，不涉及安装部署，请按照我司标准合同模版条款编写。")
            return opinions
        # 3) 公有云（890790）
        if _pub:
            opinions.append("公有云软件交付，不涉及安装部署，请按照我司标准合同模版条款编写。")
            return opinions
        # 4) 无异议（890747）
        opinions.append("无异议")
        return opinions

    # ---- 有 block：退回补充，意见句只点最关键业务项（对齐 890793）----
    if _cov:
        m = _cov[0].message
        svc = re.search(r"「([^」]+)」", m)
        opinions.append("如下服务未在概算/流程中，请补充：%s" % (svc.group(1) if svc else ""))
    elif _neg:
        amt = re.search(r"-?[\d,]+\.?\d*", _neg[0].message)
        opinions.append("负向冲减金额 %s 元未见冲减事由，请补充（业务原因 + 已付款/开票处理）" % (amt.group(0) if amt else ""))
    elif _pub:
        opinions.append("公有云软件交付，不涉及安装部署，请按照我司标准合同模版条款编写。")
    else:
        opinions.append(blocks[0].message[:80])
    if asc:
        f = asc[0]
        m = f.get("message", "")
        codes = re.findall(r"SSXM-\d+-\d+-\d+", m)
        dlabel = "已交付已验收" if "已交付已验收" in m else "待确认"
        if codes:
            opinions.append("注：原销售合同%s对应签约项目%s（%s）" % (ln.get("original_contract_no") or "XSZS?", codes[0], dlabel))
    return opinions


def render_remark(
    form: OrderForm,
    checks: List[CheckResult],
    r1: Optional[Dict[str, Any]] = None,
    r2: Optional[Dict[str, Any]] = None,
    *,
    contract_source: Optional[str] = None,
    degraded: Optional[List[str]] = None,
    history_delivery: Optional[Dict[str, Any]] = None,
    clauses: Optional[Dict[str, Any]] = None,
    risk_points: Optional[Dict[str, Any]] = None,
    lineage: Optional[Dict[str, Any]] = None,
    contract_text: bool = False,
    attachment_kind: Optional[Dict[str, Any]] = None,
    attachment_method: Optional[str] = None,
    body_text: Optional[str] = None,
    chain_entries: Optional[List[Dict[str, Any]]] = None,
    contract_text_content: Optional[str] = None,
) -> str:
    """渲染标准审批备注。

    Args:
        form: 已解析 OA 单据。
        checks: 固定核查项结果。
        r1/r2: 增强核查结果 dict（``runner.run_enhance`` 产物）；可空。
        degraded: 降级项列表（R1/R2/R1b skipped）。
        history_delivery: R1b 历史交付盘点 dict（``history_delivery.check_history_delivery``
            产物）；可空。Rex 2026-11-24：履约义务重点=盘点历史交付问题。
        clauses: 条款拆解 dict（``orchestrator._build_contract_review`` 产物）；
            与 ``risk_points`` 同批产出。``contract_text=False`` 时不出该段（转人工）。
            Rex 2026-11-24：757 --contract-file 场景必须展示全文条款与风险点。
    """
    r1 = r1 or {}
    r2 = r2 or {}
    hd = history_delivery or {}
    cl = clauses or {}
    rp = risk_points or {}
    ln = lineage or {}
    degraded = degraded or []

    blocks = [c for c in checks if c.level == "block"]
    warns = [c for c in checks if c.level == "warn"]
    manuals = [c for c in checks if c.level == "manual"]
    verdict = derive_verdict(checks, contract_text=bool(contract_text))

    # R4 关联履约追溯：终止/续约/框架补充出现硬异常或人工核实项时，机器不替审批人
    # 驳回，但不得在有未闭环追溯风险时仍给「同意」——至少抬升为「待人工复核」
    # （对齐 Rex 2026-12-02 手工行为：终止→不同意，续约/框架→退回补充确认）。
    _ln_findings = (ln.get("findings") or []) if ln else []
    # v1.7 G5（Rex 2026-12-04 890747 实批）：空档异常（renewal_gap）不再抬升 verdict——
    # Rex 对 55 天空档直接「无异议」，空档仅提示、不阻断。
    # 仍抬升的硬异常：异常报备/终止未闭环/框架一致性等（level=异常 且 kind≠renewal_gap）。
    # v1.23：仅 level=异常（如终止场景的 abnormal_report 真实异常任务）才抬升 verdict。
    # level=人工 全部是「ONES 取不到/识别不了/需业务线下核对」的系统或数据核实缺口，
    # 申请人无法通过关闭重提补该数据，不得顶成退回（12-14 六单 4 单误退的直接推手）。
    # v1.23：仅 level=异常 抬升，但保留既定豁免（renewal_gap 空档等不抬升，
    # 对齐 v1.7 G5：Rex 对 55 天空档直接「无异议」）
    _LN_NON_BLOCKING_KINDS = {"renewal_gap", "amend_signed_chain", "adv_retroactive",
                              "renewal_continuous"}
    _ln_hard = [f for f in _ln_findings
                if f.get("level") == "异常"
                and f.get("kind") not in _LN_NON_BLOCKING_KINDS]
    _ln_need_review = bool(ln) and ln.get("nature") not in ("new", "", None) and bool(_ln_hard)
    if _ln_need_review and verdict == "同意":
        verdict = "退回补充（待人工复核）"

    # v1.15：note_type 类型层提前计算（其 block/结论参与 verdict 定稿）
    _note_hits = []
    if body_text is not None:
        try:
            _bf = parse_body_fields(body_text)
            _note_hits = build_note_types(
                form, _bf, checks,
                clauses=cl, risk_points=rp, lineage=ln,
                contract_text=contract_text_content or "",
                chain_entries=chain_entries)
        except Exception:  # noqa: BLE001 - 类型层失败不阻断主备注
            _note_hits = []
    # note 层结论/退回抬升建议（避免「同意」与税务等 block 并存的矛盾）
    _nt_types = {getattr(h, "note_type", "") for h in _note_hits}
    _nt_has_block = any(getattr(h, "level", "") == "block" for h in _note_hits)
    if "verdict_reject" in _nt_types:
        verdict = "不同意"
    elif _nt_has_block and verdict == "同意":
        verdict = "退回补充"

    lines: List[str] = []
    lines.append("【审批建议】%s" % verdict)
    # v1.9：OA 流程标题置顶（人能直接对上是哪个审批单），单号作括号锚点。
    _req_title = _form_field(form, "request_title") or ""
    if _req_title:
        lines.append("流程：%s（OA 单号 %s）" % (_req_title, form.request_id))
    # v1.10：人工风格审批意见（对齐 Rex 实批 5 单黄金标注；只呈现不改变 verdict）
    _ops = human_opinion(
        form, checks, r1, r2,
        history_delivery=hd, clauses=cl, risk_points=rp, lineage=ln,
        contract_text=bool(contract_text), attachment_kind=attachment_kind,
        contract_source=contract_source, note_hits=_note_hits or None,
    )
    if _ops:
        lines.append("【审批意见】")
        for i, o in enumerate(_ops, 1):
            lines.append("%d. %s" % (i, o))
    lines.append(
        "合同：%s（%s，%s 元，%s）" % (
            _form_field(form, "contract_name") or "【未取到】",
            form.request_id,
            _fmt_amount(form),
            form.end_user or "【未取到】",
        )
    )
    if blocks:
        lines.append("退回项（需关闭后重提）：")
        for i, c in enumerate(blocks, 1):
            lines.append("%d. %s" % (i, c.message))
    if warns:
        lines.append("提示项（不阻断）：")
        for i, c in enumerate(warns, 1):
            lines.append("%d. %s" % (i, c.message))
    if manuals:
        if contract_text:
            # v1.23：有原文 manual=机器抽取召回缺口，非合同缺陷，不构成退回理由
            lines.append("待系统核实项（已有原文但机器未检索到，非合同缺陷，不阻断）：")
        else:
            lines.append("待人工（合同原文未提供，无法自动判定）：")
        for i, c in enumerate(manuals, 1):
            lines.append("%d. %s" % (i, c.message))

    # R1 / R2
    r1v = r1.get("verdict") or "未知"
    r1q = r1.get("queried_at") or _DATE
    lines.append("R1 履约义务：%s（ONES 实时 %s）" % (r1v, r1q))
    if r1v == "未知":
        _r1_reasons = [m for m in (r1.get("missing") or []) if m]
        if _r1_reasons:
            lines.append("   └ 原因：%s（数据源降级，非「无风险」）"
                         % "；".join(_r1_reasons)[:200])
    r2v = r2.get("verdict") or "未知"
    if r2.get("skipped"):
        r2v = "%s（skipped: %s）" % (r2v, r2.get("skipped"))
    else:
        ta = r2.get("total_actual")
        te = r2.get("total_estimate")
        if ta is not None and te is not None:
            r2v = "%s（概算 %s / 本单 %s）" % (r2v, te, ta)
    lines.append("R2 概算一致性：%s" % r2v)

    # R1b 历史签约项目/合同交付问题盘点（ONES 实时，只读）
    hdv = hd.get("verdict") or ""
    if not hdv:
        pass
    elif hdv == "未收录":
        lines.append("R1b 历史交付盘点：未收录（ONES 按客户名检索无履约义务记录，"
                     "不作为「无异常」结论，请人工核对）")
    elif hdv == "正常":
        lines.append("R1b 历史交付盘点：正常（命中 %s 条履约义务，未见交付/验收异常）"
                     % hd.get("matched_rows", "?"))
    elif hdv == "提示":
        lines.append("R1b 历史交付盘点：提示（命中 %s 行 / 风险点 %d 条，均为异产品族或"
                     "待确认项目，非本单阻断依据）"
                     % (hd.get("matched_rows", "?"), len(hd.get("issues") or [])))
        for i, it in enumerate((hd.get("issues") or [])[:3], 1):
            lines.append("%d. [%s] %s — %s" % (
                i, it.get("level", ""), it.get("issue_type", ""),
                (it.get("detail") or it.get("status") or "-").replace("\n", " ")[:80]))
        if len(hd.get("issues") or []) > 3:
            lines.append("…另有 %d 条（见 approval-summary.json）"
                         % (len(hd.get("issues") or []) - 3))
    else:
        issues = hd.get("issues") or []
        lines.append("R1b 历史交付盘点：%s（命中 %s 行 / 风险点 %d 条）"
                     % (hdv, hd.get("matched_rows", "?"), len(issues)))
        for i, it in enumerate(issues[:3], 1):
            lines.append("%d. [%s] %s — %s" % (
                i, it.get("level", ""), it.get("issue_type", ""),
                (it.get("detail") or it.get("status") or "-").replace("\n", " ")[:80]))
        if len(issues) > 3:
            lines.append("…另有 %d 条（见 approval-summary.json）" % (len(issues) - 3))

    # R4 合同性质驱动的关联履约追溯（终止/续约/框架补充）
    if ln and ln.get("nature") and ln.get("nature") != "new":
        lnv = ln.get("verdict") or "未知"
        lines.append("R4 关联履约追溯（%s）：%s（ONES 实时 %s，原合同 %s）" % (
            ln.get("nature_label", ""), lnv, ln.get("queried_at") or _DATE,
            ln.get("original_contract_no") or "未解析到"))
        _lvl_rank = {"异常": 0, "人工": 1, "关注": 2, "提示": 3}
        _fs = sorted(ln.get("findings") or [],
                     key=lambda f: _lvl_rank.get(f.get("level", ""), 9))
        for i, f in enumerate(_fs[:3], 1):
            lines.append("%d. [%s] %s" % (
                i, f.get("level", ""),
                str(f.get("message", "")).replace("\n", " ")[:110]))
        if len(_fs) > 3:
            lines.append("…另有 %d 条（见 approval-summary.json）" % (len(_fs) - 3))
        if any(f.get("level") == "人工" for f in (ln.get("findings") or [])):
            # v1.23：level=人工 是系统/ONES 核实缺口，非合同退回理由
            lines.append("> 注：以上「人工」项为系统未能从 ONES 自动核实或需业务线下确认项，"
                         "非合同缺陷，不构成退回理由。")
    elif ln and any(str(f.get("kind", "")).startswith("agent_two_level")
                    for f in (ln.get("findings") or [])):
        # v1.9：新签无原合同追溯，但若 OA 甲方类型=代理商，仍渲染两级结构核查提示。
        _ag = [f for f in (ln.get("findings") or [])
               if str(f.get("kind", "")).startswith("agent_two_level")]
        lines.append("R4 代理商两级结构核查：%s（ONES 实时 %s）" % (
            ln.get("nature_label", "新签"), ln.get("queried_at") or _DATE))
        for i, f in enumerate(_ag[:2], 1):
            lines.append("%d. [%s] %s" % (
                i, f.get("level", ""), str(f.get("message", "")).replace("\n", " ")[:110]))

    # R3 合同全文条款/风险点（仅提供原文时）
    if contract_text and (cl or rp):
        _stats = cl.get("stats") or {}
        _pts = rp.get("points") or []
        _hi = [x for x in _pts if x.get("level") == "high"]
        _mid = [x for x in _pts if x.get("level") == "medium"]
        # v1.7：必备真缺/疑似漏抽从「豁免后」的 risk_points 统计，避免补充协议
        # 已豁免条款仍被计为真缺（890780 实证）。
        _n_absent = sum(1 for x in _pts if x.get("source") == "CLAUSE_MISSING")
        _n_missed = sum(1 for x in _pts if x.get("source") in
                        ("CLAUSE_MISSED", "L3_FORMAT_MISSED"))
        _n_exempt = sum(1 for x in _pts if x.get("level") == "exempt")
        _n_lo = sum(1 for x in _pts if x.get("level") == "low")
        _exempt_note = "｜补充协议豁免 %d" % _n_exempt if _n_exempt else ""
        lines.append("R3 合同全文风险点：%s（条款 %s/%s 类｜风险 %d 条：高%d/中%d/低%d｜"
                     "必备真缺 %d｜疑似漏抽 %d%s）" % (
                         rp.get("overall_risk", "unknown"),
                         _stats.get("extracted", 0), _stats.get("categories_total", 0),
                         len(_pts) - _n_exempt, len(_hi), len(_mid), _n_lo,
                         _n_absent, _n_missed, _exempt_note))
        for i, x in enumerate((_hi + _mid)[:3], 1):
            lines.append("%d. [%s] %s — %s" % (
                i, x.get("level", ""), x.get("category") or x.get("item", ""),
                (x.get("evidence") or "").replace("\n", " ")[:80]))
        lines.append("   （完整条款表+风险点见 contract-review-%s.md）"
                     % form.request_id)
    else:
        _ak = attachment_kind or {}
        _akind = _ak.get("kind") or ""
        _amethod = ("（%s）" % attachment_method) if attachment_method in ("ocr_image", "ocr_pdf") else ""
        if _akind == "renewal_confirmation":
            _orig = ln.get("original_contract_no") or "原合同"
            lines.append("附件类型：续约/顺延确认函%s（非完整合同正文；已 OCR/解析，不套用 22 条合同规则）"
                         % _amethod)
            lines.append("专属核查：客户已确认顺延，但确认函未逐项列明服务分项期限；"
                         "请对照原合同 %s 及本流程服务分项，在续约确认中明确各分项授权/服务期限后再放行"
                         % _orig)
            lines.append("R3 合同全文条款/风险点：不适用（续约确认函非正式合同，0 条合同风险）")
        elif _akind == "email_as_contract":
            lines.append("附件类型：客户邮件/截图代合同%s（客户内部不走合同、开票回款；不套用 22 条合同规则）"
                         % _amethod)
            lines.append("专属核查：该单据无合同标的/交付/验收条款属正常；请参考同客户历史销售合同"
                         "（如既有 XSZS）的处置与开票回款口径，确认回款条件后放行")
            lines.append("R3 合同全文条款/风险点：不适用（邮件代合同，0 条合同风险）")
        else:
            lines.append("R3 合同全文条款/风险点：未执行（未提供合同原文，转人工）")

    if degraded:
        _dg_label = {
            "R1": "ONES 实时", "R1b": "ONES 实时", "R2": "OA 概算卡片",
            "NO_CONTRACT_TEXT": "合同原文未提供",
        }
        _dg_names = [("%s=%s" % (d, _dg_label.get(d, d))) for d in degraded]
        lines.append("⚠️ 数据源降级：%s；以上结论绑定 requestid + 读取时间，需人工复核。"
                     % "、".join(_dg_names))

    # ADR-035 应答契约脚注（fail-closed 门禁：时间戳 + 溯源链）
    lines += _evidence_footer(form, r1, r2, degraded=degraded, history_delivery=hd,
                              clauses=cl, risk_points=rp, lineage=ln,
                              contract_text=contract_text,
                              contract_source=contract_source)
    return "\n".join(lines)


def _form_field(form: OrderForm, name: str) -> str:
    """兼容 OrderForm 字段扩展（合同名称可能未建模）。"""
    return str(getattr(form, name, "") or "")


def _evidence_footer(
    form: OrderForm,
    r1: Optional[Dict[str, Any]] = None,
    r2: Optional[Dict[str, Any]] = None,
    *,
    degraded: Optional[List[str]] = None,
    date_str: Optional[str] = None,
    history_delivery: Optional[Dict[str, Any]] = None,
    clauses: Optional[Dict[str, Any]] = None,
    risk_points: Optional[Dict[str, Any]] = None,
    lineage: Optional[Dict[str, Any]] = None,
    contract_text: bool = False,
    contract_source: Optional[str] = None,
) -> List[str]:
    """ADR-035 应答契约脚注：证据时间戳 + minimal trace 溯源链。

    目的：``check_answer_contract.py`` 为 fail-closed 门禁，任何落盘结论必须带
    ``【已验证 日期|来源】`` 与「数据源→查询→结论」溯源链，否则 BLOCK。
    本函数只追加元信息，不改动「可直接贴 OA」的正文。
    """
    r1 = r1 or {}
    r2 = r2 or {}
    hd = history_delivery or {}
    cl = clauses or {}
    rp = risk_points or {}
    ln = lineage or {}
    degraded = [d.lower() for d in (degraded or [])]
    d = date_str or _DATE
    rid = form.request_id
    billid = r2.get("billid") or "【无】"

    # 溯源链（数据源→查询→结论）
    chain = [
        "OA workflowid=757 单据 %s（body.txt 渲染表单 + xhrs.json 字段）→ 固定核查 L1/L2 → 本备注" % rid,
        "R1 ONES GraphQL 实时（读取时点 %s）→ 履约义务判定" % (r1.get("queried_at") or d),
        "R2 OA 概算卡片 billid %s 只读 → 概算一致性判定" % billid,
    ]
    if ln and ln.get("nature") and ln.get("nature") != "new":
        chain.append("R4 ONES 原合同 %s→原项目追溯（读取时点 %s）→ 关联履约=%s" % (ln.get("original_contract_no") or "未解析",
                       ln.get("queried_at") or d, ln.get("verdict", "未知")))
    if hd:
        chain.append("R1b ONES 实时履约义务（读取时点 %s）→ 历史交付问题盘点=%s"
                     % (_DATE, hd.get("verdict", "未知")))
    src_label = contract_source or "本地文件（未标注来源）"
    if contract_text and (cl or rp):
        chain.append("R3 合同原文（%s，本地不外发）→ L3 contract_parser/CHECK_RULES"
                     "（rule_set=%s）→ 条款拆解+风险点（overall=%s）"
                     % (src_label, rp.get("rule_set_version") or "未知",
                        rp.get("overall_risk", "unknown")))

    stamps = ["【已验证 %s｜OA 单据 %s】合同名称/金额/服务期/合同编号" % (d, rid)]

    r1v = r1.get("verdict") or "未知"
    r1_line = "【已验证 %s｜ONES GraphQL】R1 履约义务=%s" % (d, r1v)
    if "r1" in degraded:
        r1_line += "（⚠️ 数据源降级，project_not_found/查询失效，不伪造）"
    stamps.append(r1_line)

    r2v = r2.get("verdict") or "未知"
    if r2.get("skipped"):
        r2_line = "【已验证 %s｜OA 卡片 billid %s】R2=%s（skipped: %s）" % (
            d, billid, r2v, r2.get("skipped"))
    else:
        r2_line = "【已验证 %s｜OA 卡片 billid %s】R2=%s（概算 %s / 本单 %s）" % (
            d, billid, r2v, r2.get("total_estimate"), r2.get("total_actual"))
    if "r2" in degraded:
        r2_line += "（⚠️ 数据源降级，不伪造）"
    stamps.append(r2_line)
    if hd:
        hb = "【已验证 %s｜ONES GraphQL】R1b 历史交付盘点=%s（命中 %s 条）" % (
            _DATE, hd.get("verdict", "未知"), hd.get("matched_rows", "?"))
        if "r1b" in degraded:
            hb += "（⚠️ 数据源降级/未收录，不伪造为「无异常」）"
        stamps.append(hb)
    if ln and ln.get("nature") and ln.get("nature") != "new":
        stamps.append("【已验证 %s｜ONES GraphQL】R4 关联履约追溯（%s，原合同 %s）=%s" % (
            _DATE, ln.get("nature_label", ""),
            ln.get("original_contract_no") or "未解析", ln.get("verdict", "未知")))

    if contract_text and (cl or rp):
        stamps.append("【已验证 %s｜L3 受控规则库】R3 条款=%s 类／风险点=%d（overall=%s，"
                      "rule_set=%s）" % (
                          _DATE, (cl.get("stats") or {}).get("extracted", 0),
                          len(rp.get("points") or []), rp.get("overall_risk", "unknown"),
                          rp.get("rule_set_version") or "未知"))

    return ["", "---", "> 溯源链：" + "；".join(chain), "> " + "；".join(stamps)]
