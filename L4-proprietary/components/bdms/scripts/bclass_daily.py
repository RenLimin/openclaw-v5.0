#!/usr/bin/env python3
"""B 类 SLA 每日采集 + KPI 重算（launchd 天级调度入口，无人值守）。

链路：ONES GraphQL（cookie 鉴权，纯 HTTP）→ 原始快照（cutoff=今天）→
       compute_kpis 重算 K6/K7/K15 → 落 cockpit_kpi_value。

纪律：
- cookie 缓存失效且 CDP 9333 不可用 → OnesSourceError 显式抛出，exit 2
  （数据源不可用=缺陷，不静默产 placeholder；错误可被 error-scan/日志捕获）。
- 只写独立 cockpit 表（幂等 upsert / ON CONFLICT），不碰其它库表。
- cutoff 取「今天」：与既有固定 cutoff=2026-12-06 的批次并存（A/B 类不同截止日契约）。
"""
from __future__ import annotations

import argparse
import logging
import os
import sqlite3
import sys
from datetime import date
from pathlib import Path

# 使 bdms 可导入（脚本位于 <组件>/scripts/，组件根为父目录）
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bdms.modules.cockpit.bclass_runner import collect_and_store, recompute_latest  # noqa: E402
from bdms.core.db import DB_PATH  # noqa: E402

log = logging.getLogger("bclass_daily")


def main() -> int:
    ap = argparse.ArgumentParser(description="B类SLA每日采集+重算")
    ap.add_argument("--db", default=os.environ.get("BDMS_DB", str(DB_PATH)))
    ap.add_argument("--cutoff", default=None, help="默认=今天 (YYYY-MM-DD)")
    ap.add_argument("--limit-impl", type=int, default=30000)
    ap.add_argument("--limit-ticket", type=int, default=30000)
    args = ap.parse_args()

    cutoff = args.cutoff or date.today().isoformat()
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    try:
        conn = sqlite3.connect(args.db)
        conn.row_factory = sqlite3.Row
        try:
            log.info("collect_and_store cutoff=%s db=%s", cutoff, args.db)
            stats = collect_and_store(
                conn, cutoff=cutoff,
                limit_impl=args.limit_impl, limit_ticket=args.limit_ticket,
                imported_by="bclass-daily-launchd")
            log.info("collected impl=%d ticket=%d batch_impl=%s batch_ticket=%s",
                     stats["impl"], stats["ticket"],
                     stats["batch_impl"], stats["batch_ticket"])
            res = recompute_latest(conn)
            log.info("recompute ok cutoff=%s K6=%s(%s) K7=%s(%s) K15=%s(%s)",
                     res["cutoff"],
                     res["K6"]["value"], res["K6"]["data_status"],
                     res["K7"]["value"], res["K7"]["data_status"],
                     res["K15"]["value"], res["K15"]["data_status"])
            print(json_dumps({**stats, "kpis": res}))
            return 0
        finally:
            conn.close()
    except Exception as e:  # noqa: BLE001 —— 数据源不可用/任何失败都显式退出非 0
        log.error("bclass_daily failed: %s", e)
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


def json_dumps(o: dict) -> str:
    import json
    return json.dumps(o, ensure_ascii=False, default=str)


if __name__ == "__main__":
    sys.exit(main())
