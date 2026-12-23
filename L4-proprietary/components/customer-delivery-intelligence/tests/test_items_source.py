"""合同分项接入层单测（纯函数；不碰网络/浏览器/凭据）。

覆盖（DESIGN-DETAIL-contract-lineitems-v1.0 §6）：
  - load_items_raw：缺文件/空文件/非 list 均显式失败
  - group_items_by_contract：复用 bdms 规整、按合同号分组、丢弃无合同号行
  - reconcile_items：Σ分项 vs 合同总额；容差 0.01
  - 负分项（终止/冲销）允许且参与对账
  - fail-closed：不平 → ok=False（由 N5 置 needs_human）
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest

from runner.items_source import (
    load_items_raw,
    group_items_by_contract,
    reconcile_items,
    items_for_contract,
)


def _raw_row(subkey, ht, code, name, amt, qty=1.0, list_price=100.0, total=None):
    return {
        "randomFieldSubKeyd_id": subkey,
        "uf_xsht_xxb_htbh": ht,
        "d_uf_xsht_fwxm_cpfwbm": code,
        "d_cpfwmcllspan": f"<a title='{name}' href=x>",
        "d_hwhysfwmc": "179",
        "d_uf_xsht_fwxm_fxqyjw": str(amt),
        "d_uf_xsht_fwxm_sl": str(qty),
        "d_cpfwlistjgy": str(list_price),
        "uf_xsht_xxb_qyje": str(total if total is not None else amt),
        "uf_xsht_xxb_htlb": "11",
    }


def test_load_items_raw_ok_and_fail_closed(tmp_path):
    p = tmp_path / "items.json"
    p.write_text(json.dumps([{"a": 1}]), encoding="utf-8")
    assert load_items_raw(p) == [{"a": 1}]
    with pytest.raises(FileNotFoundError):
        load_items_raw(tmp_path / "missing.json")
    empty = tmp_path / "empty.json"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        load_items_raw(empty)
    bad = tmp_path / "bad.json"
    bad.write_text('{"not": "list"}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_items_raw(bad)


def test_group_items_by_contract_and_product_name():
    raw = [
        _raw_row("1", "HT-A", "SD-1", "合规软件V3.0", 100),
        _raw_row("2", "HT-A", "SD-2", "测评软件V5.0", 200),
        _raw_row("3", "HT-B", "SD-3", "加固软件V7.2", 300),
        _raw_row("4", "", "SD-4", "无合同号", 400),  # 应丢弃
    ]
    grouped, dropped = group_items_by_contract(raw, "file:///raw/items.json")
    assert dropped == 1
    assert set(grouped.keys()) == {"HT-A", "HT-B"}
    a = grouped["HT-A"]
    assert len(a) == 2
    # 产品名来自 span title（非 ID 179）
    assert a[0].productName == "合规软件V3.0"
    assert a[0].productCode == "SD-1"
    assert a[0].amount == 100.0
    assert a[0].sourceUri == "file:///raw/items.json#subkey=1"


def test_reconcile_items_ok_and_mismatch():
    raw = [_raw_row("1", "HT", "SD-1", "A", 50), _raw_row("2", "HT", "SD-2", "B", 50)]
    grouped, _ = group_items_by_contract(raw, "file:///raw/items.json")
    items = items_for_contract(grouped, "HT")
    s, ok = reconcile_items("HT", items, 100.0)
    assert s == 100.0 and ok is True
    s2, ok2 = reconcile_items("HT", items, 99.5)
    assert ok2 is False  # 不平 → 由 N5 置 needs_human


def test_negative_items_allowed():
    """终止/冲销协议允许负分项，且参与对账（不 ge=0 拦截）。"""
    raw = [
        _raw_row("1", "HT-X", "SD-1", "A", 100),
        _raw_row("2", "HT-X", "SD-2", "B", -40),
    ]
    grouped, _ = group_items_by_contract(raw, "file:///raw/items.json")
    items = items_for_contract(grouped, "HT-X")
    s, ok = reconcile_items("HT-X", items, 60.0)
    assert s == 60.0 and ok is True
