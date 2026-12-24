"""编排：读单据 → R1（ONES 实时）→ R2（概算卡片）→ 增强核查章节。

只读：不改任何 OA/ONES 数据；失败降级不中断。
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict, List, Optional

from .oa_form import OrderForm, OrderFormError, parse_order_form
from .checks import extract_contract_no
from .ones_obigation import R1Result, ObligationError, check_obligations
from .estimate import R2Result, check_estimate
from .history_delivery import HistoryDeliveryError, check_history_delivery
from .lineage import LineageError, check_lineage, cross_agent_check
from .ones_channel import ensure_ones_channel
from .oa_session import ensure_oa_session
from .verdict import render_enhance


def _r1_degraded(r1: R1Result) -> bool:
    """R1 未给出有效结论（verdict=未知）即视为数据源降级（fail-closed）。

    2026-11-19 实测缺陷：ONES 查询层整体失效（Chrome 关闭「允许 Apple 事件中的
    JavaScript」）时 ``project_by_code`` 全返回 None → R1 静默变「未知」，
    但 ``degraded`` 为空 → 备注无 ⚠️ 降级警告，违反「数据源不可用不得当作
    正常结果」红线。故：verdict=未知 必须显式降级，不得当作正常结论提交。
    """
    return r1.verdict == "未知"


def run_enhance(
    *,
    request_id: str,
    raw_dir: Path,
    storage_state: Optional[Path] = None,
    project_codes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """端到端编排（只读）。

    Returns:
        {"request_id", "form", "r1", "r2", "markdown", "degraded": [...]}
    """
    degraded: List[str] = []

    form = parse_order_form(raw_dir, request_id)

    # v1.25 H4：ONES 核查前幂等拉起专用实例（9333），失败显式降级（不静默）
    channel = ensure_ones_channel()
    ones_channel = {"status": channel.get("status"), "detail": channel.get("detail", "")}
    oa_session = {"status": "reused", "detail": "R2 未触发（无 billid）", "cooldown_remaining": 0}

    # R1：ONES 实时履约义务
    try:
        r1 = check_obligations(
            end_user=form.end_user,
            customer=form.contract_party_a,
            product_codes=form.product_codes,
            project_codes=project_codes or [],
        )
    except ObligationError as exc:
        r1 = R1Result()
        r1.missing.append("r1_error: %s" % exc)
        r1.verdict = "未知"
    if _r1_degraded(r1):
        degraded.append("R1")
        if channel.get("status") == "failed":
            degraded.append("ONES_CHANNEL")

    # R2：概算一致性
    r2 = R2Result(billid=form.estimate_billid)
    if not form.estimate_billid:
        r2.skipped = "no_billid"
        r2.missing.append("本单未填概算卡片 billid")
        r2.verdict = "未知"
        degraded.append("R2")
    else:
        r2 = check_estimate(billid=form.estimate_billid, items=form.items,
                            storage_state=storage_state)
        # v1.25 收口：OA 会话过期 → 节流自愈一次（完整 IAM 登录，防风控带冷却窗口）→ 重试一次
        oa_session = {"status": "reused", "detail": "OA 会话有效", "cooldown_remaining": 0}
        if r2.skipped == "session_expired":
            heal = ensure_oa_session()
            oa_session = heal
            if heal.get("status") == "healed":
                r2 = check_estimate(billid=form.estimate_billid, items=form.items,
                                    storage_state=storage_state)
            # 自愈成功但仍过期 / 冷却未登录 / 自愈失败 → 显式降级
            if r2.skipped:
                degraded.append("R2")
                if heal.get("status") in ("cooldown", "failed"):
                    degraded.append("OA_SESSION")
        elif r2.skipped:
            degraded.append("R2")

    # body 渲染表单（R1b 合同号抽取 / R4 性质分类共用，提前读取）
    body = raw_dir / request_id / "body.txt"
    body_text = body.read_text(encoding="utf-8", errors="replace") if body.exists() else ""

    # R1b：历史签约项目/合同交付问题盘点（ONES 实时，只读）
    hd: Dict[str, Any] = {}
    try:
        cno, _src = extract_contract_no(body_text, form.contract_name or "")
        # v1.19 G7：传入本单产品编码/名称做产品族关联度分级（异族历史风险降级提示）
        _pnames = [getattr(i, "product_name", "") or "" for i in (form.items or [])]
        dres = check_history_delivery(contract_no=cno, end_user=form.end_user or "",
                                      customer=form.contract_party_a or "",
                                      product_codes=form.product_codes,
                                      product_names=_pnames)
        hd = dres.to_dict()
        if dres.verdict in ("未收录", "未知"):
            degraded.append("R1b")
    except HistoryDeliveryError as exc:
        hd = {"verdict": "未知", "issues": [], "missing": ["history_delivery: %s" % exc],
              "queried_at": "", "data_source": "ONES 实时（GraphQL，浏览器自动化 CDP）",
              "match_basis": "", "matched_rows": 0}
        degraded.append("R1b")

    # R4：合同性质驱动的关联履约追溯（终止/续约/框架补充，ONES 实时只读）
    rl: Dict[str, Any] = {}
    try:
        cur_cno, _ = extract_contract_no(body_text, form.contract_name or "")
        lineage = check_lineage(body_text=body_text, form=form,
                                current_contract_no=cur_cno or "")
        cross_agent_check(lineage, form.end_user or "")
        rl = lineage.to_dict()
        if lineage.verdict in ("未知", "未收录"):
            degraded.append("R4")
    except Exception as exc:  # noqa: BLE001 - R4 失败 fail-closed，不中断主链
        rl = {"nature": "new", "nature_label": "新签", "verdict": "未知",
              "findings": [], "missing": ["lineage: %s" % exc],
              "related_projects": [], "queried_at": "",
              "data_source": "ONES 实时（原合同 XSZS→原项目追溯）"}
        degraded.append("R4")

    md = render_enhance(form, r1, r2)
    return {
        "request_id": request_id,
        "form": form.to_dict(),
        "r1": r1.to_dict(),
        "r2": r2.to_dict(),
        "history_delivery": hd,
        "lineage": rl,
        "markdown": md,
        "ones_channel": ones_channel,
        "oa_session": oa_session,
        "degraded": degraded,
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="OA 销售合同审查增强（只读：履约义务+概算）")
    ap.add_argument("--requestid", required=True, help="OA requestid（如 886377）")
    ap.add_argument("--raw-dir", required=True, help="oa_workflow_ones.py --capture 的 raw 根")
    ap.add_argument("--storage-state", default=None, help="Playwright storage_state（可空）")
    ap.add_argument("--project-codes", nargs="*", default=None, help="SSXM 编码（可空，默认按客户名检索 ONES）")
    ap.add_argument("--out", default=None, help="Markdown 输出路径（默认 stdout）")
    args = ap.parse_args(argv)

    try:
        result = run_enhance(
            request_id=args.requestid,
            raw_dir=Path(args.raw_dir),
            storage_state=Path(args.storage_state) if args.storage_state else None,
            project_codes=args.project_codes,
        )
    except OrderFormError as exc:
        print("❌ %s" % exc)
        return 2

    md = result["markdown"]
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
        print("✅ 增强核查已写入 %s（降级项: %s）" % (args.out, result["degraded"] or "无"))
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
