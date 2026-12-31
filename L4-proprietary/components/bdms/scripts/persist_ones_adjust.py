#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""persist_ones_adjust — 数据源1调整层生产落库。

流程（owner 2026-12-24）：
  1. 从 bdms.db 读 source='report' 的 forecast_line 行（只读视图）；
  2. 读 ONES 履约导出 JSON（ones_202612_obligations.json）；
  3. match_report_ones 按 BI-履约ID（兜底合同号+标题）匹配；
  4. apply_adjustment 按「预估交付完成日期」「履约项异常/变更备注」产出调整行；
  5. save_adjust_result 落 source='ones_adjust'（幂等、source 隔离、不碰 report）。

参数：--period --year --db --ones --dry-run
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bdms.modules.revenue_forecast.ones_adjust import (
    OnesRow, ReportLine, adjust_report,
)
from bdms.modules.revenue_forecast.repository import ForecastRepository

# 全量口径（owner 2026-12-24 11:36 纠正：按 BI-履约ID 应对财报全部记录，
# 不能只取 12 月归档子集）：签约项目统计全量导出含 BI-履约ID + 预估交付完成日期 + 异常备注。
# 109,153 行；BI-履约ID 非空 15,600；与 202611 财报命中 14,866（+合同号兜底 4,597）。
from bdms.core.paths import ones_dir  # noqa: E402
DEFAULT_ONES = str(ones_dir() / "签约项目统计_1791429914.csv")


def _load_report_lines(db_path: str, period: str) -> list[ReportLine]:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = con.execute(
            """
            SELECT obligation_id, contract_no, contract_name, product_code,
                   category_group, revenue_method, dyn_category, dyn_month,
                   dyn_counted, raw_due, due_date, amount_future, dyn_in_plan
            FROM forecast_line
            WHERE source='report' AND period=?
            """,
            (period,),
        ).fetchall()
    finally:
        con.close()
    return [
        ReportLine(
            obligation_id=r[0], contract_no=r[1] or "", contract_name=r[2] or "",
            product_code=r[3] or "", category_group=r[4] or "",
            revenue_method=r[5] or "", dyn_category=r[6] or "",
            dyn_month=r[7], dyn_counted=float(r[8] or 0.0),
            raw_due=r[9] or "", due_date=r[10], amount_future=float(r[11] or 0.0),
            dyn_in_plan=bool(r[12]),
        )
        for r in rows
    ]


def _load_ones_rows(path: str) -> list[OnesRow]:
    """加载 ONES 数据：.csv（全量 utf-8-sig）或 .json（12 月归档子集）。"""
    if str(path).lower().endswith(".csv"):
        import csv as _csv
        with open(path, newline="", encoding="utf-8-sig") as f:
            data = list(_csv.DictReader(f))
    else:
        data = json.load(open(path, encoding="utf-8"))
    out = []
    for r in data:
        out.append(OnesRow(
            id=r.get("ID") or "",
            bi_obligation_id=r.get("BI-履约ID") or "",
            contract_no=r.get("销售合同编号") or "",
            title=r.get("标题") or "",
            product_code=r.get("标准产品/服务序号") or "",
            est_deliver=r.get("预估交付完成日期") or "",
            est_deliver_budget=r.get("预算-预估交付完成日期") or "",
            est_accept=r.get("预估验收完成日期") or "",
            exception_note=r.get("履约项异常/变更备注") or "",
            status=r.get("状态") or "",
            ltype=r.get("履约类型") or "",
            amount=0.0,
        ))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", default="202611")
    ap.add_argument("--year", type=int, default=2026)
    ap.add_argument("--db", default=None,
                    help="缺省取 bdms.core.paths.DB_PATH")
    ap.add_argument("--ones", default=DEFAULT_ONES)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.db:
        db_path = args.db
    else:
        from bdms.core.paths import DB_PATH
        db_path = DB_PATH

    report_lines = _load_report_lines(db_path, args.period)
    ones_rows = _load_ones_rows(args.ones)
    print(f"report 行 {len(report_lines)}，ONES 行 {len(ones_rows)}")

    adjust_lines = adjust_report(report_lines, ones_rows, args.period, args.year)
    print(f"调整行 {len(adjust_lines)} 条")
    for a in adjust_lines[:10]:
        print(f"  {a.obligation_id} | {a.dyn_category} | {a.dyn_month} | "
              f"{a.amount:,.0f} | {a.adjust_reason[:50]}")

    if args.dry_run:
        print("dry-run：不落库")
        return 0

    repo = ForecastRepository(db_path)
    try:
        repo.ensure_schema()
        result = repo.save_adjust_result(args.period, adjust_lines)
        print(f"落库：删除 {result['deleted']} 行，写入 {result['inserted']} 行，"
              f"DUE {result['supplement_due_total']:,.2f}，"
              f"占位 {result['supplement_placeholder_total']:,.2f}")
    finally:
        repo.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
