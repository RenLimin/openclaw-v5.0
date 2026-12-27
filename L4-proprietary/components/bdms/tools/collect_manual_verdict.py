#!/usr/bin/env python3
"""读取 #1 人工审核反馈表，输出结构化结论（含反馈日期）。

用法：
  python tools/collect_manual_verdict.py [反馈表路径] [--write-db]

默认路径：data/manual_verify/#1_ONES提前调入_202611_175行_人工反馈.xlsx
反馈表由「提前调入人工反馈」sheet 承载，绿色列为待填：
  人工审核结论 / 反馈日期 / 反馈人 / 备注原因

输出：JSON（stdout）。绝不修改反馈表本身。
--write-db：把有结论的行回写 BDMS 系统（forecast_verdict，幂等 upsert，
           按 period+source+obligation_id 去重，重复执行安全）；无结论行跳过。
"""
from __future__ import annotations
import datetime as dt
import json
import sys
from pathlib import Path

_DIR = Path(__file__).resolve().parent.parent / "data/manual_verify"


def _latest_feedback() -> Path:
    """默认取 #1 下最新（mtime）的「人工反馈」表；重算另存新版不覆盖旧版。"""
    cands = sorted(_DIR.glob("#1_*_人工反馈.xlsx"), key=lambda q: q.stat().st_mtime,
                   reverse=True)
    return cands[0] if cands else _DIR / "#1_ONES提前调入_202611_175行_人工反馈.xlsx"


# 兼容旧引用
DEFAULT = _latest_feedback()
ALLOWED = {"确认计入本年", "剔除本年", "转人工再核", "待议"}


def main(argv: list[str]) -> int:
    write_db = "--write-db" in argv
    # argv[0] 是脚本自身路径，须从 argv[1:] 过滤
    path_args = [a for a in argv[1:] if not a.startswith("--")]
    path = Path(path_args[0]) if path_args else _latest_feedback()
    if not path.exists():
        print(f"反馈表不存在: {path}", file=sys.stderr)
        return 2
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["提前调入人工反馈"]
    rows = list(ws.iter_rows(values_only=True))
    hdr = list(rows[0])
    idx = {h: i for i, h in enumerate(hdr)}
    need = ["履约义务ID", "合同号", "调增金额(元)", "ONES履约状态",
            "异常/变更备注", "审核风险标记", "人工审核建议",
            "人工审核结论", "反馈日期", "反馈人", "备注/原因"]
    missing = [c for c in need if c not in idx]
    if missing:
        print(f"反馈表缺列: {missing}", file=sys.stderr)
        return 3

    verdicts, bad_date, no_date = [], [], []
    for r in rows[1:]:
        if str(r[idx["合同号"]] or "").startswith("合计"):
            continue
        v = (str(r[idx["人工审核结论"]]).strip()
             if r[idx["人工审核结论"]] is not None else "")
        if v and v not in ALLOWED:
            print(f"非法结论值「{v}」(履约ID={r[idx['履约义务ID']]})", file=sys.stderr)
            return 4
        d = r[idx["反馈日期"]]
        ds = ""
        if d is None or (isinstance(d, str) and not d.strip()):
            if v:
                no_date.append(str(r[idx["履约义务ID"]]))
        elif isinstance(d, (dt.datetime, dt.date)):
            ds = d.strftime("%Y-%m-%d")
        else:
            ds = str(d).strip()[:10]
            if not (len(ds) == 10 and ds[4] == "-" and ds[7] == "-"):
                bad_date.append((str(r[idx["履约义务ID"]]), ds))
        verdicts.append({
            "obligation_id": str(r[idx["履约义务ID"]] or ""),
            "contract_no": str(r[idx["合同号"]] or ""),
            "amount": float(r[idx["调增金额(元)"]] or 0),
            "ones_status": r[idx["ONES履约状态"]],
            "note": r[idx["异常/变更备注"]],
            "risk_flag": r[idx["审核风险标记"]],
            "suggest": r[idx["人工审核建议"]],
            "verdict": v,
            "feedback_date": ds,
            "reviewer": str(r[idx["反馈人"]] or ""),
            "reason": str(r[idx["备注/原因"]] or ""),
        })

    def amt(pred):
        return round(sum(x["amount"] for x in verdicts if pred(x)), 2)

    out = {
        "source": str(path),
        "source_mtime": dt.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
        "total_rows": len(verdicts),
        "total_amount": round(sum(x["amount"] for x in verdicts), 2),
        "feedback_dates": sorted({x["feedback_date"] for x in verdicts if x["feedback_date"]}),
        "unfilled_rows": [x for x in verdicts if not x["verdict"]],
        "summary": {
            "确认计入本年": {"rows": sum(1 for x in verdicts if x["verdict"] == "确认计入本年"),
                      "amount": amt(lambda x: x["verdict"] == "确认计入本年")},
            "剔除本年": {"rows": sum(1 for x in verdicts if x["verdict"] == "剔除本年"),
                    "amount": amt(lambda x: x["verdict"] == "剔除本年")},
            "转人工再核": {"rows": sum(1 for x in verdicts if x["verdict"] == "转人工再核"),
                     "amount": amt(lambda x: x["verdict"] == "转人工再核")},
            "待议": {"rows": sum(1 for x in verdicts if x["verdict"] == "待议"),
                  "amount": amt(lambda x: x["verdict"] == "待议")},
            "未填写": {"rows": sum(1 for x in verdicts if not x["verdict"]),
                    "amount": amt(lambda x: not x["verdict"])},
        },
        "warnings": {
            "有结论但缺反馈日期": no_date,
            "反馈日期格式异常": bad_date,
        },
        "verdicts": verdicts,
    }
    if write_db:
        # 走 Service（而非直接 Repository）：保存「剔除本年」时自动捕获当前
        # 条件指纹 basis_snapshot，保证幂等重跑不会用空快照抹掉已建立的基准；
        # Service 默认库固定为组件 data/bdms.db（与 cwd 无关）。
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
        from bdms.modules.revenue_forecast.service import ForecastService
        from bdms.core.change_log import log_change
        svc = ForecastService()
        log_change("verdict", "202611/ones_adjust", "update",
                   reason="反馈表 --write-db 回写 BDMS 系统（Excel 有结论行）",
                   actor="script:collect_manual_verdict",
                   detail={"written": None, "source_file": str(path)})
        written = 0
        for x in verdicts:
            if not x["verdict"]:
                continue  # 无结论不写（保持系统现状）
            svc.upsert_verdict(
                "202611", "ones_adjust", x["obligation_id"], x["verdict"],
                review_date=x["feedback_date"], reviewer=x["reviewer"] or "local",
                note=x["reason"])
            written += 1
        out["write_db"] = {
            "written": written,
            "skipped_no_verdict": len(verdicts) - written,
            "db": "data/bdms.db",
        }
        log_change("verdict", "202611/ones_adjust", "update",
                   reason="反馈表回写完成（回填影响行数）",
                   actor="script:collect_manual_verdict",
                   rows_after=written,
                   detail={"written": written})
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
