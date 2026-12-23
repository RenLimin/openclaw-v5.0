"""合同分项数据接入层（CDI 侧薄分组）。

原则（DESIGN-DETAIL-contract-lineitems-v1.0 §4.2）：
- 规整规则全部复用 bdms `normalize_items`（不复制解析逻辑）。
- 本模块只做：定位 raw 文件 → 调 bdms 规整 → 按合同号分组 → 映射 LineItem。
- 纯函数可离线单测；不读网络、不碰凭据。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

# 复用 bdms 规整器（跨组件 import，模式同 existing_collectors）
_HERE = Path(__file__).resolve()
COMPONENTS = _HERE.parents[2]                 # .../L4-proprietary/components
BDMS_SRC = COMPONENTS / "bdms" / "src"
if str(BDMS_SRC) not in sys.path:
    sys.path.insert(0, str(BDMS_SRC))

from bdms.modules.revenue_forecast.ones_supplement import (  # noqa: E402
    ItemRow,
    normalize_items,
)


def load_items_raw(path: str | Path) -> list[dict]:
    """读取 OA 分项 raw（contract_items_{month}_api_raw.json）。"""
    p = Path(path)
    if not p.exists() or p.stat().st_size == 0:
        raise FileNotFoundError(f"分项 raw 不存在或为空: {p}")
    with p.open(encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"分项 raw 应为 list，实际 {type(data).__name__}")
    return data


# 单位字段（d_uf_xsht_fwxm_fwfw 可能为空）——映射到 LineItem.unit
_UNIT_KEY = "d_uf_xsht_fwxm_fwfw"
_DISCOUNT_KEY = "d_zkl"


def _as_float(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def to_line_item(row: ItemRow, raw_uri: str, subkey: str) -> "LineItem":
    """把规整后的 ItemRow 映射为 LineItem（含 sourceUri 回溯）。"""
    from runner.models import LineItem
    return LineItem(
        productCode=row.product_code,
        productName=row.product_name,
        qty=row.qty,
        unit="",                       # ItemRow 无单位字段；raw 映射见 _UNIT_KEY 注释
        listPrice=row.list_price,
        discountRate=None,             # ItemRow 无折扣字段；折扣属明细扩展，后续版本补充
        amount=row.item_amount,
        sourceUri=f"{raw_uri}#subkey={subkey}",
    )


def group_items_by_contract(
    raw: list[dict], raw_uri: str
) -> dict[str, list["LineItem"]]:
    """规整 + 按合同号分组（fail-closed：无合同号行丢弃并计数）。"""
    from runner.models import LineItem

    rows = normalize_items(raw)
    out: dict[str, list[LineItem]] = {}
    dropped = 0
    for r in rows:
        if not r.contract_no:
            dropped += 1
            continue
        out.setdefault(r.contract_no, []).append(to_line_item(r, raw_uri, r.subkey))
    return out, dropped


def reconcile_items(
    contract_no: str,
    items: list["LineItem"],
    contract_total: float,
    *,
    tol: float = 0.01,
) -> tuple[float, bool]:
    """分项合计与合同总额对账。

    Returns:
        (sum, ok) —— ok=True 表示 |Σ分项 - 合同总额| <= tol。
        纯函数，fail-closed 判定由调用方（N5）执行。
    """
    s = sum(i.amount for i in items)
    return s, abs(s - contract_total) <= tol


def items_for_contract(
    grouped: dict[str, list["LineItem"]],
    contract_no: str,
) -> list["LineItem"]:
    """按合同号取分项（无则空 list）。"""
    return grouped.get(contract_no, [])


def line_items_to_item_rows(
    items: list["LineItem"], contract_no: str
) -> list[ItemRow]:
    """CDI LineItem → bdms ItemRow 适配（供 obligations_from_items 复用）。

    LineItem 不携带合同号（分组 key 持有），由调用方传入。
    """
    return [
        ItemRow(
            subkey=f"{contract_no}-{i.productCode}",  # 稳定占位键（aggregate_items 要求非空）
            contract_no=contract_no,
            product_code=i.productCode,
            product_name=i.productName or i.productCode,
            item_amount=i.amount,
            qty=i.qty,
            list_price=i.listPrice,
            contract_total=i.amount,
            category_code="11",
        )
        for i in items
    ]
