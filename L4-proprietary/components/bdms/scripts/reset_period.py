#!/usr/bin/env python3
"""BDMS 按账期重置（回态A）运维脚本 —— 人工验收测试后清数据用。

清除指定账期的：交付月报内容行/元数据/评审/校验 + 确收分析结果 + 两表登记(report_month/ra_period)，
使 /revenue-analysis 回到「态A 无月报」引导态。保留 ra_annual_target（年度目标，与账期无关）。

安全设计：
  * 默认 dry-run，只打印将删除的行数，不写库；
  * --apply 才真正删除，且单事务 + 删除前自动在线备份到 data/backups/；
  * 所有表均无外键约束（已核），按 month/period 精确删除，不影响其他账期。

用法：
  python3 scripts/reset_period.py 202612            # 预演(不写)
  python3 scripts/reset_period.py 202612 --apply    # 真删(自动备份)
  python3 scripts/reset_period.py 202612 202606 --apply
"""
import os, sqlite3, sys, shutil, datetime, argparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.environ.get("BDMS_DB", os.path.join(ROOT, "data", "bdms.db"))

# (表, 月份列) 顺序：先结果表，后登记表
TABLES = [
    ("dr_sheet_row", "month"), ("dr_sheet_meta", "month"),
    ("dr_calibration", "month"), ("dr_calibration_history", "month"),
    ("dr_import_validation", "month"), ("dr_review_status", "month"),
    ("ra_caliber", "period"), ("ra_trend_row", "period"), ("ra_trend_cell", "period"),
    ("ra_attribution", "period"), ("ra_alert", "period"), ("ra_bucket", "period"),
    ("ra_snapshot", "period"),
    ("report_month", "month"), ("ra_period", "period"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("months", nargs="+", help="账期 YYYYMM，可多个")
    ap.add_argument("--apply", action="store_true", help="真正执行删除（默认仅预演）")
    a = ap.parse_args()

    for m in a.months:
        if not (len(m) == 6 and m.isdigit()):
            sys.exit(f"非法账期: {m}（应为 YYYYMM）")

    conn = sqlite3.connect(DB)
    conn.isolation_level = None
    try:
        if a.apply:
            os.makedirs(os.path.join(ROOT, "data", "backups"), exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            bak = os.path.join(ROOT, "data", "backups", f"bdms.pre-reset-{stamp}.db")
            shutil.copy2(DB, bak)
            print(f"已备份: {bak}")

        conn.execute("BEGIN")
        total = 0
        for m in a.months:
            print(f"\n== 账期 {m} ==")
            for tab, col in TABLES:
                n = conn.execute(f"SELECT count(*) FROM {tab} WHERE {col}=?", (m,)).fetchone()[0]
                print(f"  {tab:24s} {n:5d} 行")
                total += n
                if a.apply:
                    conn.execute(f"DELETE FROM {tab} WHERE {col}=?", (m,))
        if a.apply:
            conn.execute("COMMIT")
            print(f"\n✅ 已删除合计 {total} 行；report_month/ra_period 对应登记已移除 → 回到态A。")
        else:
            conn.execute("ROLLBACK")
            print(f"\n[DRY-RUN] 合计将删除 {total} 行，未写库。确认无误加 --apply。")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
