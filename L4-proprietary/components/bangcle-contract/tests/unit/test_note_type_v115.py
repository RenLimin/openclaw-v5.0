"""v1.15 note_type 类型映射层（对齐人工金标准 21 单 22 类型，一期 C/A/B/D）。

验收对应 docs/DESIGN-INCREMENT-note-type-coverage-v1.15.md §7。
纯本地夹具，不触网、不依赖 OA/ONES。
"""
from services.oa.enhance.oa_form import OrderForm, OrderItem
from services.oa.enhance.checks import CheckResult
from services.oa.enhance.note_types import build_note_types, tax_checks
from services.oa.enhance.remark import render_remark


def _item(name, qty=1, amt=10000):
    return OrderItem(product_name=name, qty=qty, amount=amt)


def _form(items=None, rid="800000", name="测试合同", eu="最终用户"):
    return OrderForm(request_id=rid, contract_name=name, end_user=eu,
                     contract_party_a="甲方公司", items=items or [])


def _types(hits):
    return {h.note_type for h in hits}


# ---- C1 软著产品按 6% 计税 → 必须提示 13% 分项（891787）----
def test_c1_software_product_at_service_rate():
    form = _form([_item("梆梆安全小程序加固软件V3.3")])
    bf = {"合同开票税率": "增值税专用发票6%", "合同模板类别": "安全服务销售合同"}
    hits = tax_checks(form, bf, "甲方开通产品授权账号。")
    t = _types(hits)
    assert "tax_software_copyright_split" in t
    assert "tax_service_split" in t  # 正文产品/授权/账号 + 服务口径
    cp = " ".join(c for h in hits for c in h.content_points)
    assert "小程序加固软件V3.3" in cp and "13%" in cp


# ---- C3 产品+服务混合 → 拆分 13%/6%（889410），与当前税率无关 ----
def test_c3_mixed_product_and_service_split():
    form = _form([_item("Android应用加固软件V7.0"),
                  _item("可信安全键盘UI布局调整定制服务")])
    bf = {"合同开票税率": "增值税专用发票13%"}  # 已是13%仍须拆分服务6%
    hits = tax_checks(form, bf, "")
    assert _types(hits) == {"tax_product_service_split"}
    assert "6%" in hits[0].content_points[0]


# ---- 精确率反例：纯软著产品且已按13% → 不报 ----
def test_c_precision_already_correct_13():
    form = _form([_item("Android应用加固软件V7.0")])
    bf = {"合同开票税率": "增值税专用发票13%", "合同模板类别": "软件授权许可使用合同"}
    assert tax_checks(form, bf, "") == []


# ---- 疑似软著名（白名单外）→ 仅提示待人工，不硬判 ----
def test_c_unknown_copyright_requires_human():
    form = _form([_item("某神秘新软件V2.10")])
    bf = {"合同开票税率": "增值税专用发票6%"}
    hits = tax_checks(form, bf, "")
    assert len(hits) == 1
    assert hits[0].note_type == "tax_software_copyright_split"
    assert hits[0].requires_human is True


# ---- 服务名不含「软件Vx」不误判为软著 ----
def test_c_service_item_not_copyright():
    form = _form([_item("可信安全键盘UI布局调整定制服务")])
    bf = {"合同开票税率": "增值税专用发票6%"}
    assert tax_checks(form, bf, "") == []


# ---- A1 干净单 → 无异议；无原文 manual 抑制无异议（v1.23 与 derive_verdict 待原文态对齐）；
#      有原文的抽取漏检 manual（机器缺口）不抑制无异议 ----
def test_a1_no_objection_with_display_only_manual():
    form = _form()
    # 有原文的抽取漏检 manual（机器核实缺口）→ 不否决无异议（新契约）
    checks = [CheckResult("x", "manual", "未检索到甲方授权邮箱条款，转人工")]
    hits = build_note_types(form, {}, checks, lineage={"nature": "new"})
    assert "verdict_no_objection" in _types(hits)


def test_a1_no_objection_suppressed_without_contract_text_manual():
    form = _form()
    # 无原文 manual（合同原文未提供）→ 抑制无异议（结论应为待原文，与 derive_verdict 对齐）
    checks = [CheckResult("x", "manual", "验收条款——合同原文未提供，转人工")]
    hits = build_note_types(form, {}, checks, lineage={"nature": "new"})
    assert "verdict_no_objection" not in _types(hits)


# ---- A1 反例：存在 block → 不给无异议 ----
def test_a1_block_suppresses_no_objection():
    form = _form([_item("Android应用加固软件V7.0")])
    bf = {"合同开票税率": "增值税专用发票6%"}
    hits = build_note_types(form, bf, [])
    assert "verdict_no_objection" not in _types(hits)
    assert any(h.level == "block" for h in hits)


# ---- A2 不同意：原项目已交付已验收 + 续约（886502）----
def test_a2_reject_delivered_accepted_renewal():
    form = _form()
    ln = {"nature": "renewal", "original_contract_no": "XSZS1",
          "findings": [{"kind": "k", "level": "异常",
                        "message": "原合同对应签约项目已全部交付全部验收"}]}
    hits = build_note_types(form, {}, [], lineage=ln)
    assert "verdict_reject" in _types(hits)


# ---- A2 反例：已交付「未」验收 → 不算不同意（888166）----
def test_a2_delivered_not_accepted_no_reject():
    form = _form()
    ln = {"nature": "renewal", "findings": [
        {"kind": "k", "level": "关注", "message": "对应签约项目已交付未验收"}]}
    hits = build_note_types(form, {}, [], lineage=ln)
    assert "verdict_reject" not in _types(hits)


# ---- A3 审批链含跨部门实质意见 → defer；iPhone/同意/抄送 不算 ----
def test_a3_defer_other_department():
    form = _form()
    chain = [
        {"node": "财务", "operator": "甲", "action": "提交", "opinion": "请补充税率说明"},
        {"node": "分管总监", "operator": "乙", "action": "批准", "opinion": "同意。来自iPhone客户端"},
        {"node": "商务", "operator": "丙", "action": "抄送", "opinion": ""},
        {"node": "合同评审小组", "operator": "任立民", "action": "提交", "opinion": "无异议"},
    ]
    hits = build_note_types(form, {}, [], lineage={"nature": "new"}, chain_entries=chain)
    defer = [h for h in hits if h.note_type == "verdict_defer_other_dept"]
    assert len(defer) == 1 and "财务" in defer[0].content_points[0]


# ---- B 邮件确认缺「即为验收」→ 提示；已含则不报 ----
def test_b_email_deemed():
    form = _form()
    hits = build_note_types(form, {}, [], contract_text="甲方邮件反馈确认收到授权账号。")
    assert "acceptance_email_deemed" in _types(hits)
    hits2 = build_note_types(form, {}, [], contract_text="甲方邮件反馈确认收到即为验收。")
    assert "acceptance_email_deemed" not in _types(hits2)


# ---- D 合同起止≠服务起止 → 日期一致（891787 实测 12-14 vs 12-20）----
def test_d_date_range_mismatch():
    form = _form()
    bf = {"合同起始日期": "2026-12-14", "合同终止日期": "2027-12-13",
          "服务开始日期": "2026-12-20", "服务结束日期": "2027-12-19"}
    hits = build_note_types(form, bf, [])
    assert "consist_date_range" in _types(hits)
    # 一致则不报
    bf2 = dict(bf); bf2["服务开始日期"] = "2026-12-14"; bf2["服务结束日期"] = "2027-12-13"
    assert "consist_date_range" not in _types(build_note_types(form, bf2, []))


# ---- 端到端：render_remark 有税务 block → 建议「退回补充」，无矛盾「无异议」----
def test_render_verdict_lifted_by_note_block():
    form = _form([_item("Android应用加固软件V7.0")])
    bf = {"合同开票税率": "增值税专用发票6%", "合同模板类别": "安全服务销售合同"}
    # render_remark 接收 body_text，内部 parse
    body = "\n".join("%s\n%s" % (k, v) for k, v in bf.items())
    out = render_remark(form, [], {}, {}, body_text=body,
                        contract_text_content="", contract_text=False, chain_entries=[])
    assert out.startswith("【审批建议】退回补充")
    assert "无异议" not in out.split("【审批意见】")[1].split("合同：")[0]


# ---- 向后兼容：不传 body_text → 完全 v1.10 行为，不构建 note ----
def test_backward_compat_no_body():
    form = _form()
    out = render_remark(form, [CheckResult("x", "pass", "ok")], {}, {})
    assert "【审批意见】" in out and "无异议" in out
