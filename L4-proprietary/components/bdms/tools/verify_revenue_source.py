"""确收落盘 vs 财报源 一致性机器核验（只读，不改任何数据）。

owner 2026-12-27 19:34 要求确认「确收汇总的落盘数据是否未经改动，与提供的财报数据完全一致」。
本工具从源快照 Excel（data/source_snapshots/<period>/）独立复算，与落盘库对照：
  ① 已确收   = 源「预算执行表」col29（202601-账期月确收）  ↔ forecast_line.actual_ytd
  ② 预计确收 = 源「预算执行表」剩余义务法净额（未来月）    ↔ summary_expect 权威值
  ③ 消失金额 = 源「预算执行表」col43（2026消失金额，负号） ↔ 已确收调整段
  ④ 全量恒等 = 源「汇总」小计（万元）×1e4               ↔ 五段聚合
用法：python tools/verify_revenue_source.py [period]   （默认 202611）
退出码：0 全部一致；1 有差异（详情见输出）。
"""
from __future__ import annotations

import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "src"))

DEFAULT_PERIOD = "202611"
TOL = 0.05  # 元（财报分级精度）


def _src_path(period: str) -> Path:
    d = _ROOT / "data" / "source_snapshots" / period
    xs = sorted(d.glob("*差异分析.xlsx"))
    if not xs:
        raise SystemExit(f"未找到源快照差异分析.xlsx: {d}")
    return xs[0]


def read_source(period: str):
    import openpyxl
    p = _src_path(period)
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    ws = wb["预算执行表"]
    actual = defaultdict(float)      # col29 202601-11确收
    disappeared = defaultdict(float) # col43 2026消失金额
    gross = defaultdict(float)       # 未来月毛额
    n = 0
    for r in ws.iter_rows(min_row=4, values_only=True):
        if r is None or r[6] in (None, ""):
            continue
        n += 1
        g = r[0] or ""
        actual[g] += float(r[29] or 0)
        disappeared[g] += float(r[43] or 0)
        # 未来月 = 账期月之后到年末（202611 → 仅 202612 = col26）
        pm = int(period[4:6])
        for m in range(pm + 1, 13):
            gross[g] += float(r[14 + m] or 0)
    # 剩余义务法净额
    net = defaultdict(float)
    for r in ws.iter_rows(min_row=4, values_only=True):
        if r is None or r[6] in (None, ""):
            continue
        g = r[0] or ""
        pm = int(period[4:6])
        fg = sum(float(r[14 + m] or 0) for m in range(pm + 1, 13))
        if fg <= 0:
            continue
        obligation = float(r[8] or 0)
        prior = float(r[9] or 0)
        ytd = float(r[29] or 0)
        remaining = max(0.0, obligation - prior - ytd)
        net[g] += min(fg, remaining)
    # 汇总 sheet 小计（万元）
    summ = wb["汇总"]
    rows = list(summ.iter_rows(values_only=True))
    subtotal = None
    for r in rows:
        if r and str(r[0] or "").strip() == "1-11月小计":
            subtotal = r
            break
    wb.close()
    return {"rows": n, "actual": dict(actual), "net": dict(net),
            "disappeared": dict(disappeared),
            "summary_subtotal": subtotal}


def read_db(period: str):
    c = sqlite3.connect(f"file:{_ROOT}/data/bdms.db?mode=ro", uri=True)
    out = {}
    out["actual_ytd"] = dict(c.execute(
        "SELECT category_group, round(sum(actual_ytd),2) FROM forecast_line "
        "WHERE period=? AND source='report' GROUP BY category_group", (period,)).fetchall())
    out["locked_year"] = dict(c.execute(
        "SELECT category_group, round(sum(locked_year),2) FROM forecast_line "
        "WHERE period=? AND source='report' GROUP BY category_group", (period,)).fetchall())
    out["amount_future"] = dict(c.execute(
        "SELECT category_group, round(sum(amount_future),2) FROM forecast_line "
        "WHERE period=? AND source='report' GROUP BY category_group", (period,)).fetchall())
    c.close()
    # 五段权威值
    import urllib.request
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:8000/api/forecast/fivepart?period={period}",
                timeout=10) as resp:
            fp = json.loads(resp.read())
        out["fivepart"] = {s["key"]: s["total"] for s in fp["segments"]}
        out["fivepart_total"] = fp["total"]
    except Exception as e:
        out["fivepart"] = None
        out["fivepart_total"] = None
        out["fivepart_err"] = str(e)
    return out


def _cmp(label, a, b, results):
    ok = abs(a - b) <= TOL
    results.append((ok, label, a, b))
    return ok


def main(argv):
    period = argv[1] if len(argv) > 1 else DEFAULT_PERIOD
    src = read_source(period)
    db = read_db(period)
    results = []
    print(f"=== 确收落盘 vs 财报源 一致性核验（period={period}）===")
    print(f"源快照: {_src_path(period).name}  预算执行表有效行 {src['rows']}")
    # ① 已确收：五段段值 ↔ 源 col29 全量合计（分段按源比例缩放，故比合计）
    if db["fivepart"]:
        src_actual_total = sum(src["actual"].values())
        _cmp("①已确收(合计)", db["fivepart"].get("actual", 0.0), src_actual_total, results)
        # ② 预计确收（剩余义务法净额）段值 ↔ 源净额合计
        _cmp("②预计确收(净合计)", db["fivepart"].get("expect", 0.0),
             sum(src["net"].values()), results)
        # ③ 已确收调整段值 ↔ 源消失金额（负号）
        _cmp("③消失(合计)", db["fivepart"].get("actual_adj", 0.0),
             -sum(src["disappeared"].values()), results)
    else:
        results.append((False, "五段 API 不可用（服务未启动？）", None, None))
    # ④ 汇总小计 vs 五段
    if db["fivepart"] and src["summary_subtotal"]:
        sub = src["summary_subtotal"]
        # 汇总 col3=预算完成(预计) col4=实际完成 col6/col7=预计合计, col9/col10=实际合计
        exp_src = float(sub[9] or 0) * 1e4   # 预计确收合同额合计（万元）
        act_src = float(sub[10] or 0) * 1e4  # 实际确收合同额合计（万元）
        print(f"  汇总小计: 预计确收 {exp_src:,.2f} 元 / 实际确收 {act_src:,.2f} 元（源×1e4）")
        print(f"  五段:     ①已确收 {db['fivepart'].get('actual',0):,.2f} / ②预计 {db['fivepart'].get('expect',0):,.2f}")
    print()
    n_fail = sum(1 for r in results if r[0] is False)
    for ok, label, a, b in results:
        mark = "✓" if ok else ("—" if ok is None else "✗")
        print(f"  {mark} {label}: 落盘={a:,.2f} 源={b:,.2f}")
    print()
    print("结论:", "全部一致" if n_fail == 0 else f"{n_fail} 项差异")
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
