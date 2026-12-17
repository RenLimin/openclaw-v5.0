"""P2 project-answer-spec Markdown renderer (slice 8, L4; PDL has no render).

Envelope F1-F5 compliant; output is deterministic and verified locally by
L2 check_answer_contract.py after landing on disk. audience="external"
redacts internal evidence notes / vendor extensions / source URIs.
"""
from __future__ import annotations

from typing import Any

from pdl import EvidenceGrade, Ledger, LinkConfidence, ProjectType

PTYPE_CN = {ProjectType.FORMAL: "签约项目", ProjectType.POC: "POC",
            ProjectType.PRE_SALES: "提前实施", ProjectType.SUPPLEMENT: "补充协议",
            ProjectType.UNKNOWN: "未知"}


def _g(v) -> str:
    return getattr(v, "value", v)


def _date(iso: str | None) -> str:
    return (iso or "")[:10] or "—"


def _money(v: float) -> str:
    return f"{v:,.2f}"


def _ev_line(ev, *, audience: str) -> str:
    """Evidence line; note is internal-only (may carry internal remarks)."""
    grade = {"verified": "已验证", "inferred": "推断", "missing": "缺失"}.get(
        _g(ev.grade), _g(ev.grade)) if ev else "—"
    base = f"{grade}｜来源 {ev.source if ev else '—'}｜观测 {_date(ev.observed_at if ev else None)}"
    if audience == "internal" and ev and ev.note:
        base += f"｜内部备注 {ev.note}"
    return base


def _quote(ledger: Ledger, customer: str, generated_at: str,
           spec_version: str) -> str:
    stamps = "；".join(
        f"{sid} 快照【已验证 {_date(p.fetched_at)}|{sid}】"
        for sid, p in sorted(ledger.proofs.items()))
    return (f"> 生成 {generated_at}｜契约版本 {spec_version}｜归属 Bangcle L4 CPR"
            f"｜客户 {customer}｜数据基准 {stamps or '无'}")


def _trace(ledger: Ledger, audience: str) -> list[str]:
    out = ["## 0. 溯源链", "",
           "数据源 → 两侧采集（OA 合同台账 / ONES 项目侧）→ gate0 实体确认 → "
           "口径 A 有效合同归集 → 合同↔项目链接 → S4 validate → 本报告", ""]
    for sid in sorted(ledger.referenced_sources or ledger.proofs.keys()):
        p = ledger.proofs.get(sid)
        if p is None:
            out.append(f"- **{sid}**：⚠️ 数据源 缺失 FetchProof（降级/阻断）")
            continue
        capped = "是（page_capped=true，完整性未证实）" if p.page_capped else "否"
        line = (f"- **{sid}** → source_id `{p.source_id}`｜抓取 "
                f"【已验证 {_date(p.fetched_at)}|{sid}】｜页大小 {p.page_size}"
                f"｜末页 {p.last_page_size}｜触顶 {capped}")
        if audience == "internal":
            line += f"｜URI `{p.uri}`"
        out.append(line)
    out.append("")
    return out


def _overview(ledger: Ledger) -> list[str]:
    m = ledger.metrics
    amounts = m.get("amounts_by_currency", {})
    money = "；".join(f"{_money(v)} {c}" for c, v in sorted(amounts.items())) or "—"
    q = ledger.quality
    out = ["## 1. 总览", "",
           f"- 客户：{ledger.customer.canonical_name}",
           f"- 台账合同数：{len(ledger.contracts)}（口径 A，未归档不入账）",
           f"- 项目数：{m.get('projects_count', len(ledger.projects))}",
           f"- 工作项数：{m.get('work_items_count', len(ledger.work_items))}",
           f"- 履约义务数：{m.get('obligations_count', len(ledger.obligations))}",
           f"- 有效金额：{money}",
           f"- ERROR：{len(q.get('error_codes', []))}｜WARN："
           f"{len(q.get('warn_codes', []))}｜待归档合同："
           f"{q.get('filing_buckets', {}).get('pending', 0)}", ""]
    return out


def _entity(ledger: Ledger, audience: str) -> list[str]:
    c = ledger.customer
    out = ["## 2. 实体", "",
           f"- 规范名：{c.canonical_name}",
           f"- 别名：{', '.join(c.aliases) or '—'}",
           f"- resolve_state：{_g(c.resolve_state)}",
           f"- 证据：{_ev_line(c.evidence, audience=audience)}", ""]
    return out


def _projects(ledger: Ledger, audience: str) -> list[str]:
    pair: dict[str, list[str]] = {}
    for l in ledger.links:
        if _g(l.confidence) != LinkConfidence.NONE.value and l.project_no:
            pair.setdefault(l.project_no, []).append(
                l.contract_no or f"({_g(l.confidence)})")
    head = ["## 3. 项目清单", "",
            "| 项目号 | 名称 | 类型 | 合同号 link | 状态 | 年份 |"
            + (" 内部标识 |" if audience == "internal" else ""),
            "|---|---|---|---|---|---|" + ("---|" if audience == "internal" else "")]
    for p in sorted(ledger.projects, key=lambda x: x.project_no):
        link = ", ".join(sorted(pair.get(p.project_no, []))) or "none（未配对）"
        row = (f"| {p.project_no} | {p.name} | {PTYPE_CN.get(p.ptype, _g(p.ptype))} "
               f"| {link} | {p.status_raw} | {p.year or '—'} |")
        if audience == "internal":
            uuid = p.vendor_ext.get("ones_uuid", "—")
            row += f" {uuid} |"
        head.append(row)
    head.append("")
    return head


def _obligations(ledger: Ledger) -> list[str]:
    state_cn = {"done": "已完成", "open": "进行中"}
    out = ["## 4. 履约结构", "",
           "| 义务号 | 项目号 | 名称 | 产品线 | 状态 |",
           "|---|---|---|---|---|"]
    for o in sorted(ledger.obligations, key=lambda x: x.obligation_no):
        out.append(f"| {o.obligation_no} | {o.project_no} | {o.name} "
                   f"| {o.product_line or '—'}（{state_cn.get(_g(o.state), _g(o.state))}）"
                   f" | {o.status_raw} |")
    out.append("")
    return out


def _quality(ledger: Ledger) -> list[str]:
    q = ledger.quality
    out = ["## 5. 风险与质量信号", ""]
    violations = q.get("violations", [])
    errs = [v for v in violations if v.get("severity") == "error"]
    warns = [v for v in violations if v.get("severity") == "warn"]
    out.append(f"### ERROR（{len(errs)}）/ WARN（{len(warns)}）")
    if not violations:
        out.append("- 无：S4 validate 零 ERROR / 零 WARN。")
    for v in errs + warns:
        mark = "🔴" if v.get("severity") == "error" else "🟡"
        out.append(f"- {mark} `{v['code']}` {v['message']}")
    out.append("")
    pending = q.get("pending_contracts", [])
    out.append(f"### 待归档合同（{len(pending)}，未入口径 A）")
    if not pending:
        out.append("- 无")
    for p in pending:
        amt = f"{_money(p['amount'])} {p['currency']}" if p.get("amount") is not None else "—"
        out.append(f"- {p['contract_no']}｜{amt}｜状态 {p.get('status', '—')}｜待归档")
    out.append("")
    nones = [l for l in ledger.links
             if _g(l.confidence) == LinkConfidence.NONE.value]
    out.append(f"### 未匹配 none link 清单（{len(nones)}，显式占位）")
    if not nones:
        out.append("- 无")
    grade_cn = {"verified": "已验证", "inferred": "推断", "missing": "缺失"}
    for l in nones:
        sides = []
        if l.contract_no:
            sides.append(f"合同 {l.contract_no}")
        if l.project_no:
            sides.append(f"项目 {l.project_no}")
        side = " × ".join(sides) if sides else "（空 link）"
        grade = _g(l.evidence.grade) if l.evidence else "missing"
        tag = ("【推断】由对账规则推导" if grade == EvidenceGrade.INFERRED.value
               else grade_cn.get(grade, grade))
        out.append(f"- {side}｜{tag}：未建立可对账配对")
    out.append("")
    return out


def _degradation(ledger: Ledger) -> list[str]:
    capped = [sid for sid, p in sorted(ledger.proofs.items()) if p.page_capped]
    missing = [sid for sid in (ledger.referenced_sources or [])
               if sid not in ledger.proofs]
    out = ["## 6. 降级声明", ""]
    if capped or missing:
        for sid in capped:
            out.append(f"- ⚠️ 数据源 {sid} 分页触顶（page_capped=true），"
                       "可能过期/降级：快照完整性未证实，对外签发已阻断。")
        for sid in missing:
            out.append(f"- ⚠️ 数据源 {sid} 缺失 FetchProof，可能过期/降级："
                       "按 fail-closed 处理，禁止以空集冒充成功。")
    else:
        out.append("- ⚠️ 数据源 oa / ones 本次快照完整（page_capped=false），"
                   "无过期/降级情形；若两侧抓取时间差超阈值将另列 W-STALE-SOURCE。")
    stale = [v for v in ledger.quality.get("violations", [])
             if v.get("code") == "W-STALE-SOURCE"]
    for v in stale:
        out.append(f"- ⚠️ 数据源 两侧抓取时间差超阈值，可能过期/降级：{v['message']}")
    out.append("")
    return out


def render_ledger_md(ledger: Ledger, customer: str, audience: str = "internal",
                     generated_at: str | None = None,
                     spec_version: str | None = None) -> str:
    if audience not in ("internal", "external"):
        raise ValueError(f"unknown audience: {audience!r}")
    lines: list[str] = [
        f"# 客户项目汇总（P2）— {customer}", "",
        _quote(ledger, customer, generated_at or ledger.generated_at,
               spec_version or ledger.spec_version), "",
    ]
    lines += _trace(ledger, audience)
    lines += _overview(ledger)
    lines += _entity(ledger, audience)
    lines += _projects(ledger, audience)
    lines += _obligations(ledger)
    lines += _quality(ledger)
    lines += _degradation(ledger)
    return "\n".join(lines) + "\n"
