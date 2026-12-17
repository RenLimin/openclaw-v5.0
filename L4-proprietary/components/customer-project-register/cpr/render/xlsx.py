"""XLSX delivery workbook renderer (slice 8, L4).

Three sheets: 合同 / 项目 / 履约义务. Amount columns carry a real number
format (values stay numeric). openpyxl is imported lazily so a missing
dependency yields an explicit error rather than a confusing ImportError.
"""
from __future__ import annotations

import os
from typing import Any

from pdl import Ledger, ObligationState, ProjectType

PTYPE_CN = {ProjectType.FORMAL: "签约项目", ProjectType.POC: "POC",
            ProjectType.PRE_SALES: "提前实施", ProjectType.SUPPLEMENT: "补充协议",
            ProjectType.UNKNOWN: "未知"}


def _wb():
    try:
        from openpyxl import Workbook
    except ImportError as exc:
        raise RuntimeError(
            "缺少 openpyxl 依赖，无法渲染 CPR xlsx；请 `pip install openpyxl`"
        ) from exc
    return Workbook()


def _g(v) -> str:
    return getattr(v, "value", v)


def render_ledger_xlsx(ledger: Ledger, customer: str, out_path: os.PathLike) -> str:
    wb = _wb()
    # ── 合同 ──
    ws = wb.active
    ws.title = "合同"
    ws.append(["合同号", "合同名称", "客户", "签约主体", "最终用户", "金额",
               "币种", "状态", "服务开始", "服务结束", "归档分类"])
    for c in ledger.contracts:
        ws.append([c.contract_no, c.name, c.buyer, c.seller, c.end_user,
                   c.amount, c.currency, c.status, c.service_start, c.service_end,
                   c.vendor_ext.get("archive_status", "")])
    for row in ws.iter_rows(min_row=2, min_col=6, max_col=6):
        if isinstance(row[0].value, (int, float)):
            row[0].number_format = "#,##0.00"

    # ── 项目 ──
    ws2 = wb.create_sheet("项目")
    ws2.append(["项目号", "项目名称", "类型", "状态原文", "年份"])
    for p in ledger.projects:
        ws2.append([p.project_no, p.name, PTYPE_CN.get(p.ptype, _g(p.ptype)),
                    p.status_raw, p.year])

    # ── 履约义务 ──
    ws3 = wb.create_sheet("履约义务")
    ws3.append(["义务号", "项目号", "名称", "产品线", "状态", "状态原文"])
    for o in ledger.obligations:
        ws3.append([o.obligation_no, o.project_no, o.name, o.product_line or "—",
                    _g(o.state), o.status_raw])

    out_path = os.fspath(out_path)
    wb.save(out_path)
    return out_path
