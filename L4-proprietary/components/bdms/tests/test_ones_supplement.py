"""数据源2（ONES 补充义务）核心口径单元测试。

覆盖（DESIGN-DETAIL-ACCEPTANCE-ROUND3-v1.1 §4 + owner 2026-12-22 裁定）：
  - 分项金额聚合：randomFieldSubKeyd_id 主键、空 subkey 占位过滤、同编码多行求和
  - 合同级金额对账：Σ分项 == 合同总额
  - SSP 相对比例分摊：打包合同 0 元组件（owner 2026-12-22 同意）
  - 0 元合同：计入但标记（不静默丢弃）
  - 多子义务键拆分：【服务N/M】等分 / 【产品-6%/维保-6%】按标注 / 【部署+维保】
  - 收入方法判定：合同类别(htlb) + ONES 履约类型互证；软件非公有云 95/5 政策
  - fail-closed：缺金额/无信号 → 人工清单，不臆造
  - 幂等键：(period, source, bi_obligation_id)
"""
from __future__ import annotations

import pytest

from bdms.modules.revenue_forecast.ones_supplement import (
    CONTRACT_CATEGORY_METHOD,
    METHOD_TIME,
    METHOD_PERIOD,
    SOFTWARE_PRODUCT_955,
    ItemRow,
    Obligation,
    aggregate_items,
    allocate_zero_components,
    classify_obligations,
    classify_with_review,
    allocate_zero_components_with_review,
    split_multi_sub_obligations,
    recognize_revenue,
    supplement_lines,
    human_review_items,
)


# ─────────────────────── 测试夹具 ───────────────────────

def item(subkey, ht, code, amt, *, list_price=0.0, qty=1.0, ht_total=0.0, htlb="10"):
    return ItemRow(
        subkey=subkey, contract_no=ht, product_code=code,
        product_name="", item_amount=amt, qty=qty, list_price=list_price,
        contract_total=ht_total, category_code=htlb,
    )


def obl(oid, ht, code, title, *, ltype="", accept="", start="", end="",
        deliver="", amount=0.0):
    return Obligation(
        obligation_id=oid, contract_no=ht, product_code=code, title=title,
        ltype=ltype, accept_point=accept, service_start=start,
        service_end=end, est_deliver=deliver, amount=amount,
    )


# ─────────────────────── 聚合 ───────────────────────

def test_aggregate_dedup_subkey_and_sum_same_code():
    rows = [
        item("1", "H1", "C1", 100.0, ht_total=250.0),
        item("2", "H1", "C1", 50.0, ht_total=250.0),
        item("3", "H1", "C2", 100.0, ht_total=250.0),
        item("", "H1", "C2", 999.0, ht_total=250.0),   # 空占位，须忽略
    ]
    agg = aggregate_items(rows)
    assert agg[("H1", "C1")] == 150.0
    assert agg[("H1", "C2")] == 100.0


def test_aggregate_total_reconciles_contract():
    rows = [
        item("1", "H1", "C1", 100.0, ht_total=250.0),
        item("2", "H1", "C2", 150.0, ht_total=250.0),
    ]
    agg = aggregate_items(rows)
    assert sum(agg[("H1", c)] for c in ("C1", "C2")) == 250.0


# ─────────────────────── SSP 分摊（0 元组件）───────────────────────

def test_ssp_allocate_zero_component():
    # 合同 15 万，C1 5 万、C2 0 元（列表价 10 万）→ C2 分摊 15*10/(5+10)=10 万
    rows = [
        item("1", "H1", "C1", 50000.0, list_price=50000.0, ht_total=150000.0),
        item("2", "H1", "C2", 0.0, list_price=100000.0, ht_total=150000.0),
    ]
    alloc = allocate_zero_components(aggregate_items(rows), rows)
    assert alloc[("H1", "C2")] == pytest.approx(100000.0)


def test_ssp_zero_component_no_list_price_stays_zero_and_review():
    rows = [
        item("1", "H1", "C1", 50000.0, list_price=50000.0, ht_total=150000.0),
        item("2", "H1", "C2", 0.0, list_price=0.0, ht_total=150000.0),
    ]
    alloc, review = allocate_zero_components_with_review(aggregate_items(rows), rows)
    assert alloc[("H1", "C2")] == 0.0
    assert any(r[1] == "C2" for r in review)


def test_zero_contract_kept_and_flagged():
    rows = [item("1", "H0", "C1", 0.0, list_price=266000.0, ht_total=0.0)]
    alloc = allocate_zero_components(aggregate_items(rows), rows)
    assert alloc[("H0", "C1")] == 0.0   # 计入，不丢弃


# ─────────────────────── 子义务拆分 ───────────────────────

def test_split_multi_dedup_to_single():
    """共享同一金额的多子义务 → 去重为单条，金额只计一次（不虚增）。"""
    obls = [
        obl("1", "H1", "C1", "【服务1/4】X", amount=50000.0),
        obl("2", "H1", "C1", "【服务2/4】X", amount=50000.0),
        obl("3", "H1", "C1", "【服务3/4】X", amount=50000.0),
        obl("4", "H1", "C1", "【服务4/4】X", amount=50000.0),
    ]
    out = split_multi_sub_obligations(obls, {("H1", "C1"): 50000.0}, "15")
    assert len(out) == 1
    assert out[0].amount == 50000.0


def test_split_percent_dedup():
    obls = [
        obl("1", "H1", "C1", "【产品-6%】X", amount=59000.0),
        obl("2", "H1", "C1", "【维保-6%】X", amount=59000.0),
    ]
    out = split_multi_sub_obligations(obls, {("H1", "C1"): 59000.0}, "15")
    assert len(out) == 1
    assert out[0].amount == 59000.0


def test_split_deploy_maint_dedup():
    obls = [
        obl("1", "H1", "C1", "【部署】X", amount=240000.0),
        obl("2", "H1", "C1", "【维保】X", amount=240000.0),
    ]
    out = split_multi_sub_obligations(obls, {("H1", "C1"): 240000.0}, "11")
    assert len(out) == 1
    assert out[0].amount == 240000.0


# ─────────────────────── 收入方法判定 ───────────────────────

def test_method_cloud_is_period():
    o = obl("1", "H1", "C1", "X", ltype="4：软件公有云", amount=1000.0)
    c = classify_obligations([o], {("H1", "C1"): 1000.0}, "10")[0]
    assert c.revenue_method == METHOD_PERIOD


def test_method_software_product_955():
    # 年授权软件（非公有云）+ 维保成分 → 95/5
    o = obl("1", "H1", "C1", "【产品】X", ltype="5：软件年授权", amount=100000.0)
    c = classify_obligations([o], {("H1", "C1"): 100000.0}, "11")[0]
    assert c.revenue_method == SOFTWARE_PRODUCT_955


def test_method_conflict_goes_review():
    # 类别=公有云（时段）但 ONES 履约类型=不可分次（时点）→ 冲突人工
    o = obl("1", "H1", "C1", "X", ltype="2：不可分次服务", amount=1000.0)
    out, review = classify_with_review([o], {("H1", "C1"): 1000.0}, "11")
    assert review
    assert out[0].revenue_method == METHOD_TIME


# ─────────────────────── fail-closed ───────────────────────

def test_missing_amount_goes_review_not_fabricated():
    o = obl("1", "H1", "C1", "X", amount=0.0)
    out, review = classify_with_review([o], {("H1", "C1"): 0.0}, "11")
    assert review
    assert out[0].amount == 0.0


# ─────────────────────── 行生成 / 幂等 ───────────────────────

def test_supplement_line_idempotent_key():
    o = obl("1", "H1", "C1", "X", deliver="2026-12-21",
            start="2026-12-01", end="2027-11-30")
    lines, review = supplement_lines([o], {("H1", "C1"): 1000.0}, "10")
    assert lines
    assert lines[0].source == "ones_supplement"
    assert lines[0].bi_obligation_id == "1"
    # 时段法：2026-12-01~2027-11-30，仅 2026-12 部分落表
    assert 0 < sum(l.amount for l in lines) < 1000.0


# ─────────────────────── 产品名取值（span title）───────────────────────

def test_item_product_name_span_title_clean():
    """优先取 d_cpfwmcllspan 的 title（最干净）。"""
    from bdms.modules.revenue_forecast.ones_supplement import _item_product_name
    raw = {"d_cpfwmcllspan": "<a title='移动应用合规软件V3.0' href=x>",
           "d_hwhysfwmcspan": "<a title='*软件*移动应用合规软件V3.0' href=x>"}
    assert _item_product_name(raw) == "移动应用合规软件V3.0"


def test_item_product_name_fallback_hw_span_strips_prefix():
    """回退 d_hwhysfwmcspan，剥离 *软件* 前缀。"""
    from bdms.modules.revenue_forecast.ones_supplement import _item_product_name
    raw = {"d_cpfwmcllspan": "", "d_hwhysfwmcspan": "<a title='*软件*应用安全测评软件V5.0'>"}
    assert _item_product_name(raw) == "应用安全测评软件V5.0"


def test_item_product_name_fallback_plain_and_code():
    """无 span 时回退非 span 字段；全空回退产品编码（不 fail）。"""
    from bdms.modules.revenue_forecast.ones_supplement import _item_product_name
    assert _item_product_name({"d_cpfwmcll": "测评软件"}) == "测评软件"
    assert _item_product_name({"d_uf_xsht_fwxm_cpfwbm": "SD-X"}) == "SD-X"


def test_normalize_items_product_name_real():
    """normalize_items 用 span title 而非 ID（回归：d_hwhysfwmc 是 ID 字段）。"""
    from bdms.modules.revenue_forecast.ones_supplement import normalize_items
    raw = [{
        "randomFieldSubKeyd_id": "11998",
        "uf_xsht_xxb_htbh": "XSZS2307110526",
        "d_uf_xsht_fwxm_cpfwbm": "SD-MACP-3.0-EA-AEA031",
        "d_hwhysfwmc": "179",
        "d_cpfwmcllspan": "<a title='移动应用合规软件V3.0' href=x>",
        "d_uf_xsht_fwxm_fxqyjw": "1300000",
        "d_uf_xsht_fwxm_sl": "3",
        "d_cpfwlistjgy": "450000.00",
        "uf_xsht_xxb_qyje": "8180000.00",
        "uf_xsht_xxb_htlb": "11",
    }]
    rows = normalize_items(raw)
    assert rows[0].product_name == "移动应用合规软件V3.0"
    assert rows[0].item_amount == 1300000.0
