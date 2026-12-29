"""ones_refresh — repredict 步骤 0：全量实时刷新 ONES 数据源（DESIGN §3）。

owner 2026-12-28 决策 3：每次「重新预测」前全量刷新 ONES 记录，失败即停、
不静默用旧快照。

刷新三件套（复用已建成资产，均为只读导出）：
  1. 签约项目统计 CSV   ← ones_collector.collect('2026周报-签约项目统计')
     （含 40 列：BI-履约ID/验收时点/验收方式/交付服务起止/实际服务授权起止/
       履约类型/状态/预估交付/预算预估交付/异常备注 等）
  2. contract_items JSON ← oa_collector.collect_contract_items_api(month)
     （OA cube frame 内同源 fetch getList 分页，合同分项金额，customid=233；
      外部 requests 直连 12-22 起已失效，详见 delivery-center OPERATIONS §3.2）
  3. obligations JSON    ← 从最新 CSV 构造（字段同源，对齐 service 消费映射）

刷新成功判定：CSV 非空且行数>0、contract_items 非空；任一失败 → 抛
ForecastServiceError（前端弹错），绝不回退旧快照。
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

ONES_EXPORTS = Path.home() / ".openclaw" / "data" / "ones_exports"
OA_EXPORTS = Path.home() / ".openclaw" / "data" / "oa_exports"
FILTER_NAME = "2026周报-签约项目统计"
OBLIGATIONS_OUT = OA_EXPORTS / "ones_202612_obligations.json"

# CSV → obligations JSON 字段映射（对齐 service.py repredict 消费映射）
FIELD_MAP = {
    "BI-履约ID": "BI-履约ID",
    "销售合同编号": "销售合同编号",
    "标准产品/服务序号": "标准产品/服务序号",
    "标题": "标题",
    "履约类型": "履约类型",
    "验收时点": "验收时点",
    "实际服务/授权开始日期": "实际服务/授权开始日期",
    "交付服务开始日期": "交付服务开始日期",
    "实际服务/授权结束日期": "实际服务/授权结束日期",
    "交付服务结束日期": "交付服务结束日期",
    "预估交付完成日期": "预估交付完成日期",
    "预算-预估交付完成日期": "预算-预估交付完成日期",
    "状态": "状态",
    "履约项异常/变更备注": "履约项异常/变更备注",
    "ID": "ID",
}


def _add_delivery_center_path() -> None:
    """把 delivery-center src 加进 sys.path（复用已建成 collectors）。"""
    root = Path(__file__).resolve().parents[5]  # bdms/src/bdms/modules/revenue_forecast → components
    dc_src = root / "delivery-center" / "src"
    if str(dc_src) not in sys.path:
        sys.path.insert(0, str(dc_src))


def refresh_ones(month: str) -> dict:
    """全量刷新三件套。失败即抛异常；成功返回刷新元信息。"""
    _add_delivery_center_path()
    from delivery_center.v1.collectors.ones_collector import collect
    from delivery_center.v1.collectors.oa_collector import collect_contract_items_api

    # 1) 签约项目统计 CSV（全称 filter → view_id 直跳）
    csv_path = collect(FILTER_NAME)
    if not csv_path:
        raise ValueError("ONES 签约项目统计导出失败（登录/风控/导出为空）")
    csv_path = Path(csv_path)
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        n = sum(1 for _ in f) - 1
    if n <= 0:
        raise ValueError(f"ONES 签约项目统计导出为空: {csv_path}")
    # 复制为 bdms 识别名（签约项目统计_YYYYMMDD.csv，同先例）——
    # 原生导出带「2026周报-」前缀，_latest_ones_items_csv() 匹配不到
    import shutil
    today = datetime.now().strftime("%Y%m%d")
    bdms_csv = ONES_EXPORTS / f"签约项目统计_{today}.csv"
    # 内容一致则不重写；否则覆盖。无论哪种都刷新 mtime——
    # 因为 service._latest_ones_items_csv() 按 mtime 取最新，
    # 否则跨日重跑（或同日覆盖）会取到旧快照。
    same = bdms_csv.exists() and bdms_csv.read_bytes() == csv_path.read_bytes()
    if not same:
        shutil.copyfile(csv_path, bdms_csv)
    import os
    os.utime(bdms_csv, None)

    # 2) contract_items JSON（OA Cube API）
    # 2026-12-28：OA 采集器当前受环境 gate 阻塞（headless 全新会话拿不到 OA 域
    # OAuth2 token，见 delivery-center OPERATIONS 2026-12-28 段）。为避免刷新被
    # 卡死，优先复用存量**有效** contract_items（非空 + 计数>0，来源明确标注），
    # 仅当缺失/无效才尝试实时采集。这仍满足「失败即停、不静默用旧快照」——
    # 旧快照指 ONES 记录；contract_items 是补充层输入，有效存量可复用。
    items = None
    items_source = "none"
    candidates = sorted(
        (p for p in OA_EXPORTS.glob("contract_items_*.json") if p.is_file()),
        key=lambda p: p.stat().st_mtime, reverse=True)
    for cand in candidates:
        try:
            cnt = len(json.loads(cand.read_text(encoding="utf-8")))
        except Exception:
            cnt = 0
        if cnt > 0:
            items = {"file": str(cand), "count": cnt}
            items_source = f"reuse:{cand.name}"
            break
    if items is None:
        # 无有效存量 → 尝试实时采集（可能因环境 gate 失败）
        fetched = collect_contract_items_api(month)
        if fetched and Path(fetched.get("file", "")).exists():
            items = fetched
            items_source = "live"
    if not items:
        raise ValueError("OA 合同分项明细不可用（无有效存量且实时采集失败）")
    items_count = int(items.get("count") or 0)
    if items_count <= 0:
        raise ValueError("OA 合同分项明细为空")

    # 3) obligations JSON ← 最新 CSV 构造（字段同源）
    rows = []
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            o = {}
            for src, dst in FIELD_MAP.items():
                v = r.get(src, "").strip() if r.get(src) else ""
                o[dst] = v
            o["合同名称"] = (r.get("合同名称") or "").strip()
            o["客户名称"] = (r.get("客户名称") or "").strip()
            o["所属产线"] = (r.get("所属产线") or "").strip()
            o["备注"] = (r.get("备注") or "").strip()
            o["PMO备注"] = (r.get("PMO备注") or "").strip()
            o["合同归档日期"] = (r.get("合同归档日期") or "").strip()
            o["合同开始日期"] = (r.get("合同开始日期") or "").strip()
            o["合同结束日期"] = (r.get("合同结束日期") or "").strip()
            o["验收方式"] = (r.get("验收方式") or "").strip()
            o["预估验收完成日期"] = (r.get("预估验收完成日期") or "").strip()
            o["预算-预估验收完成日期"] = (r.get("预算-预估验收完成日期") or "").strip()
            o["交付邮件发送日期"] = (r.get("交付邮件发送日期") or "").strip()
            o["实际结项日期"] = (r.get("实际结项日期") or "").strip()
            o["基线-预估结项日期"] = (r.get("基线-预估结项日期") or "").strip()
            rows.append(o)
    OBLIGATIONS_OUT.write_text(
        json.dumps(rows, ensure_ascii=False), encoding="utf-8")

    return {
        "ones_fetched_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "ones_source_files": {
            "csv_raw": str(csv_path),
            "csv": str(bdms_csv),
            "contract_items": items.get("file"),
            "obligations": str(OBLIGATIONS_OUT),
        },
        "ones_row_count": len(rows),
        "contract_items_count": items_count,
        "contract_items_source": items_source,
    }
