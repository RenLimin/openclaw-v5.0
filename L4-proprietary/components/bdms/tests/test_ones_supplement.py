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
    _description_method,
    ItemRow,
    Obligation,
    aggregate_items,
    allocate_zero_components,
    classify_obligations,
    classify_with_review,
    allocate_zero_components_with_review,
    reallocate_by_ssp,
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
        deliver="", deliver_reported="", amount=0.0):
    return Obligation(
        obligation_id=oid, contract_no=ht, product_code=code, title=title,
        ltype=ltype, accept_point=accept, service_start=start,
        service_end=end, est_deliver=deliver, est_deliver_reported=deliver_reported,
        amount=amount,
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
    # 合同 15 万，C1 5 万、C2 0 元（列表价 5 万/10 万）
    # 旧口径只给 C2 分 10 万；新规则（owner 2026-12-23）全合同按 SSP 重排：
    #   C1 = 15万*5/(5+10) = 5 万，C2 = 15万*10/(5+10) = 10 万，合计 15 万。
    rows = [
        item("1", "H1", "C1", 50000.0, list_price=50000.0, ht_total=150000.0),
        item("2", "H1", "C2", 0.0, list_price=100000.0, ht_total=150000.0),
    ]
    alloc = allocate_zero_components(aggregate_items(rows), rows)
    assert alloc[("H1", "C2")] == pytest.approx(100000.0)
    assert alloc[("H1", "C1")] == pytest.approx(50000.0)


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

def test_split_multi_installments():
    """owner C 组规则：拆分为分次交付子义务（【服务N/M】）→ 金额 M 次分摊。"""
    obls = [
        obl("1", "H1", "C1", "【服务1/4】X", amount=50000.0),
        obl("2", "H1", "C1", "【服务2/4】X", amount=50000.0),
        obl("3", "H1", "C1", "【服务3/4】X", amount=50000.0),
        obl("4", "H1", "C1", "【服务4/4】X", amount=50000.0),
    ]
    out = split_multi_sub_obligations(obls, {("H1", "C1"): 50000.0}, "15")
    assert len(out) == 4
    assert sum(o.amount for o in out) == pytest.approx(50000.0)
    assert all(o.amount == pytest.approx(12500.0) for o in out)
    assert out[0].human_review == "multi_sub_split:4"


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


def test_method_conflict_uses_ones_ltype():
    # owner B 组规则：ONES 履约类型明确即采用（不可分次=时段法），
    # 不与合同类别冲突降级进人工（非软件合同）
    o = obl("1", "H1", "C1", "X", ltype="2：不可分次服务", amount=1000.0)
    out, review = classify_with_review([o], {("H1", "C1"): 1000.0}, "15")
    assert not review
    assert out[0].revenue_method == METHOD_PERIOD
    assert out[0].confidence == "high"


def test_software_product_955_beats_ltype_conflict():
    # 软件产品（年授权非SAAS）含维保 → 95/5 政策优先（即使 ltype 冲突）
    o = obl("1", "H1", "C1", "【产品】X", ltype="2：不可分次服务", amount=1000.0)
    out, review = classify_with_review([o], {("H1", "C1"): 1000.0}, "11")
    assert not review
    assert out[0].revenue_method == SOFTWARE_PRODUCT_955


def test_ones_ltype_split_time():
    # ONES 履约类型=分次服务 → 时点法（每次交付确认）
    o = obl("1", "H1", "C1", "X", ltype="1：分次服务", amount=1000.0)
    out, _ = classify_with_review([o], {("H1", "C1"): 1000.0}, "10")
    assert out[0].revenue_method == METHOD_TIME


def test_history_method_takes_priority():
    # B 组规则1：财报已存在 → 用财报方法（最高优先级）
    o = obl("1", "H1", "C1", "X", ltype="2：不可分次服务", amount=1000.0)
    out, review = classify_with_review([o], {("H1", "C1"): 1000.0}, "10",
                                       history_methods={"H1": "时点法"})
    assert not review
    assert out[0].revenue_method == METHOD_TIME
    assert out[0].confidence == "high"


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

# ─────────────────── 合同级 SSP 重分（owner 2026-12-23 确认）───────────────────

def test_reallocate_reallocates_all_components_and_reconciles():
    """含 0 元分项 → 全合同按 SSP 重排，合计对齐签约金额（非只补 0 元项）。"""
    rows = [
        item("1", "H1", "C1", 50000.0, list_price=50000.0, ht_total=150000.0),
        item("2", "H1", "C2", 0.0, list_price=100000.0, ht_total=150000.0),
    ]
    alloc = reallocate_by_ssp(aggregate_items(rows), rows)
    assert alloc[("H1", "C1")] == pytest.approx(50000.0)
    assert alloc[("H1", "C2")] == pytest.approx(100000.0)
    assert sum(v for k, v in alloc.items() if k[0] == "H1") == pytest.approx(150000.0)


def test_reallocate_skips_contract_without_zero_component():
    """无 0 元分项 → 按分项金额为准，不重排。"""
    rows = [
        item("1", "H1", "C1", 60000.0, list_price=60000.0, ht_total=100000.0),
        item("2", "H1", "C2", 40000.0, list_price=999000.0, ht_total=100000.0),
    ]
    alloc = reallocate_by_ssp(aggregate_items(rows), rows)
    assert alloc[("H1", "C1")] == pytest.approx(60000.0)
    assert alloc[("H1", "C2")] == pytest.approx(40000.0)


def test_reallocate_keeps_zero_ssp_item_fixed():
    """SSP=0 项（其他非梆梆服务）保留合同价，不参与 SSP 池。"""
    rows = [
        item("1", "H1", "C1", 55000.0, list_price=0.0, ht_total=150000.0),
        item("2", "H1", "C2", 95000.0, list_price=95000.0, ht_total=150000.0),
        item("3", "H1", "C3", 0.0, list_price=95000.0, ht_total=150000.0),
    ]
    alloc = reallocate_by_ssp(aggregate_items(rows), rows)
    assert alloc[("H1", "C1")] == pytest.approx(55000.0)          # SSP=0 保留
    assert alloc[("H1", "C2")] == pytest.approx(47500.0)          # (150k-55k)/2
    assert alloc[("H1", "C3")] == pytest.approx(47500.0)          # (150k-55k)/2
    assert sum(v for k, v in alloc.items() if k[0] == "H1") == pytest.approx(150000.0)


def test_reallocate_zero_amount_contract_stays_zero():
    """签约金额=0 的补充协议（BC）→ 重分后仍为 0（严格按规则）。"""
    rows = [
        item("1", "HBC", "C1", 0.0, list_price=63000.0, ht_total=0.0),
        item("2", "HBC", "C2", 0.0, list_price=70000.0, ht_total=0.0),
    ]
    alloc = reallocate_by_ssp(aggregate_items(rows), rows)
    assert alloc[("HBC", "C1")] == 0.0
    assert alloc[("HBC", "C2")] == 0.0


def test_reallocate_zz_negative_contract_not_reallocated():
    """ZZ 终止协议（负金额、无 0 分项）→ 不重排，保留负额红冲。"""
    rows = [
        item("1", "HZZ", "C1", -35000.0, list_price=25000.0, ht_total=-35000.0),
    ]
    alloc = reallocate_by_ssp(aggregate_items(rows), rows)
    assert alloc[("HZZ", "C1")] == pytest.approx(-35000.0)


def test_negative_amount_reaches_recognize():
    """负金额（ZZ）有方法时应出负行，不再被 fail-closed 拦截。

    真实 ZZ 义务 ONES 履约类型为空，方法由合同类别判定；安全服务(15)=时段。
    """
    o = obl("1", "HZZ", "C1", "X", ltype="", start="2026-01-01", end="2026-12-31")
    c = classify_obligations([o], {("HZZ", "C1"): -35000.0}, "15")[0]
    assert c.revenue_method == METHOD_PERIOD
    assert c.amount == pytest.approx(-35000.0)
    m = recognize_revenue(c, forecast_year=2026)
    assert sum(m.values()) == pytest.approx(-35000.0)


def test_negative_amount_supplement_line_emitted():
    o = obl("1", "HZZ", "C1", "X", ltype="", start="2026-01-01", end="2026-12-31")
    lines, review = supplement_lines([o], {("HZZ", "C1"): -35000.0}, "15")
    assert lines and not review
    assert sum(l.amount for l in lines) == pytest.approx(-35000.0)


# ───── B 组第三层：产品/服务描述推断（财报与 ONES 均无信号时，low 进人工）─────

def test_description_fallback_period_for_service():
    # 类别空 + ltype 空（财报/ONES 均无信号），标题含维保服务 → 时段法 low
    agg = {("HT", "SVC"): 1000.0}
    o = obl("#1", "HT", "SVC", "年度安全维保服务（12个月）")
    out, review = classify_with_review([o], agg, category_code="")
    assert out[0].revenue_method == METHOD_PERIOD
    assert out[0].confidence == "low"
    assert "产品描述" in out[0].basis
    assert ("HT", "SVC") in review

def test_description_fallback_point_for_license():
    agg = {("HT", "LIC"): 1000.0}
    o = obl("#2", "HT", "LIC", "私有化软件使用许可（永久授权）")
    out, review = classify_with_review([o], agg, category_code="")
    assert out[0].revenue_method == METHOD_TIME
    assert out[0].confidence == "low"
    assert ("HT", "LIC") in review

def test_no_signal_still_unknown_review():
    agg = {("HT", "X"): 1000.0}
    o = obl("#3", "HT", "X", "某某事项")
    out, review = classify_with_review([o], agg, category_code="")
    assert out[0].revenue_method == ""
    assert out[0].confidence == "unknown"
    assert ("HT", "X") in review


# ───── owner 2027-01-02 语义：泛词不臆造方法，次数决定时点/时段 ─────

def test_description_fallback_generic_words_no_method():
    """咨询/检测/评估/实施/服务 等泛词不再单凭关键词定方法（梆梆实际可能时点交付）。"""
    for title in ("咨询服务", "技术咨询", "安全测评", "渗透检测", "实施服务", "服务费"):
        assert _description_method(title) == "", f"{title} 应无信号进人工"


def test_description_fallback_explicit_count_is_point():
    """明确交付次数 → 时点法（咨询5次/检测10次/按次/一次性/单次）。"""
    for title in ("咨询服务5次", "检测服务10次", "一次性评估", "按次计费", "检测1份报告"):
        assert _description_method(title) == METHOD_TIME, f"{title} 应时点法"


def test_description_fallback_upper_limit_is_period():
    """仅明确上限次数 → 时段法（持续服务未精确次数）；上限优先于明确次数。"""
    for title in ("服务上限3次", "服务不超过5次", "最多2次上门服务"):
        assert _description_method(title) == METHOD_PERIOD, f"{title} 应时段法"


def test_description_fallback_period_kw_still_period():
    """明确持续义关键词（维保/驻场/订阅/续费/培训/运维/支持）→ 时段法。"""
    for title in ("年度安全维保服务（12个月）", "驻场开发", "订阅服务",
                  "续费", "安全培训", "运维支持"):
        assert _description_method(title) == METHOD_PERIOD, f"{title} 应时段法"


def test_description_fallback_license_point():
    """软件/许可/硬件交付 → 时点法。"""
    for title in ("软件许可", "硬件设备", "项目交付物"):
        assert _description_method(title) == METHOD_TIME, f"{title} 应时点法"


# ─────────────────────── 点3：缺失交付日期标记 ───────────────────────

def _cat(ht):
    """合同类别：10=软件产品（走分次交付时点法）。"""
    return "10"


def test_confirmed_line_without_reported_deliver_flagged():
    """有交付日期(2026-12)、可确收，但原「预估交付完成日期」字段缺失 →
    确认行带 missing_deliver_date，提示补录该字段。"""
    o = obl("MD1", "HMD", "SP-A", "安全评估", ltype="1：分次交付",
            deliver="2026-12-20", deliver_reported="", amount=5000.0)
    lines, review = supplement_lines([o], {("HMD", "SP-A"): 5000.0}, _cat("HMD"))
    assert lines and lines[0].human_review == "missing_deliver_date"
    assert not review


def test_confirmed_line_with_reported_deliver_not_flagged():
    o = obl("MD3", "HMD3", "SP-C", "安全评估", ltype="1：分次交付",
            deliver="2026-12-20", deliver_reported="2026-12-20", amount=5000.0)
    lines, review = supplement_lines([o], {("HMD3", "SP-C"): 5000.0}, _cat("HMD3"))
    assert lines and lines[0].human_review is None


def test_no_reported_deliver_but_budget_fallback_placeholder_flagged():
    """原字段空、预算列兜底使服务期落在次年 → 占位行标 missing_deliver_date。"""
    o = obl("MD2", "HMD2", "SP-B", "安全评估", ltype="1：分次交付",
            deliver="2027-03-31", deliver_reported="", start="", end="2027-03-31",
            amount=5000.0)
    lines, review = supplement_lines([o], {("HMD2", "SP-B"): 5000.0}, _cat("HMD2"))
    assert not lines
    assert any(r.human_review == "missing_deliver_date" for r in review)
