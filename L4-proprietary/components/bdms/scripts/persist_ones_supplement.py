# -*- coding: utf-8 -*-
"""ONES 补充确收生产化落库（DESIGN §11.6 v1.5）。

走 ForecastRepository.save_supplement_result：
  - source 隔离（只删/写 source='ones_supplement'），绝不碰 report；
  - 单事务幂等；自动接入财报合同级方法（B 组优先级1）。

用法：
    python3 scripts/persist_ones_supplement.py --dry-run
    python3 scripts/persist_ones_supplement.py
    python3 scripts/persist_ones_supplement.py --period 202611 --year 2026
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bdms.core.paths import DB_PATH  # noqa: E402
from bdms.modules.revenue_forecast.ones_supplement import (  # noqa: E402
    Obligation, generate_supplement,
)
from bdms.modules.revenue_forecast.repository import ForecastRepository  # noqa: E402

DEFAULT_ONES = Path(
    "/Users/bangcle/.openclaw/data/oa_exports/ones_202612_obligations.json")
DEFAULT_RAW = Path(
    "/Users/bangcle/.openclaw/data/oa_exports/contract_items_202612_api_raw.json")


def load_obligations(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for o in data:
        out.append(Obligation(
            obligation_id=str(o.get("BI-履约ID") or o.get("ID") or "").strip(),
            contract_no=(o.get("销售合同编号") or "").strip(),
            product_code=(o.get("标准产品/服务序号") or "").strip(),
            title=(o.get("标题") or "").strip(),
            ltype=(o.get("履约类型") or "").strip(),
            accept_point=(o.get("验收时点") or "").strip(),
            service_start=(o.get("实际服务/授权开始日期")
                           or o.get("交付服务开始日期") or "").strip(),
            service_end=(o.get("实际服务/授权结束日期")
                         or o.get("交付服务结束日期") or "").strip(),
            est_deliver=(o.get("预估交付完成日期")
                         or o.get("预算-预估交付完成日期") or "").strip(),
        ))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", default="202611")
    ap.add_argument("--year", type=int, default=2026)
    ap.add_argument("--ones", default=str(DEFAULT_ONES))
    ap.add_argument("--raw", default=str(DEFAULT_RAW))
    ap.add_argument("--db", default=str(DB_PATH))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    obs = load_obligations(Path(args.ones))
    raw = json.loads(Path(args.raw).read_text(encoding="utf-8"))

    repo = ForecastRepository(args.db)
    try:
        repo.ensure_schema()
        # B 组优先级1：财报合同级方法（report 无产品编码 → 合同级）
        history_methods = repo.contract_revenue_methods(args.period)
        confirmed, review, _agg = generate_supplement(
            obs, raw, period=args.period, forecast_year=args.year,
            history_methods=history_methods)
        due_total = sum(l.amount for l in confirmed)
        lines = confirmed + review
        print(f"义务={len(obs)} 财报方法合同数={len(history_methods)} "
              f"确认行={len(confirmed)}（合计 {due_total:,.2f}） "
              f"人工行={len(review)} 总写入={len(lines)}")
        if args.dry_run:
            print("[dry-run] 未写库")
            return 0
        stats = repo.save_supplement_result(args.period, lines)
        print(f"已删除旧 supplement {stats['deleted']} 行，"
              f"写入 {stats['inserted']} 行；"
              f"DUE 合计 {stats['supplement_due_total']:,.2f}；"
              f"占位 {stats['supplement_placeholder_total']:,.2f}")
    finally:
        repo.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
