"""v1.9 代理商两级核查：OA 结构化甲方类型(field27999) + 门控解耦。

回归保护：
- v1.8 黄金单 890821（无 party_type，文件名回退）仍触发两级核查；
- 890834/890777（party_type=0 直签）不触发；
- 新增召回：890839（新签 + party_type=2）、890910（续约但原项目查无 + party_type=2）。
"""
from services.oa.enhance.oa_form import OrderForm
from services.oa.enhance import lineage


def _kinds(res):
    return [f.kind for f in res.findings]


def _form(*, rid, name, eu, party, party_type=""):
    return OrderForm(request_id=rid, contract_name=name, end_user=eu,
                     contract_party_a=party, party_type=party_type, items=[])


# 1) 新签 + OA 甲方类型=代理商，文件名却含最终用户品牌 → 仍必须触发两级核查（890839）
def test_new_sign_party_type_agent_triggers_two_level():
    f = _form(rid="890839", name="元鼎智能-安全服务销售合同",
              eu="深圳市元鼎智能创新有限公司", party="深圳市可信云科技有限公司",
              party_type="2")
    body = "销售类别：老客户增购\n合同类型：正式合同\n"  # 无续约/续签词 → 新签
    res = lineage.check_lineage(body_text=body, form=f)
    assert res.nature == lineage.NATURE_NEW
    assert "agent_two_level_contract" in _kinds(res)
    assert "agent_two_level_acceptance" in _kinds(res)
    msg = " ".join(x.message for x in res.findings if x.kind == "agent_two_level_contract")
    assert "元鼎" in msg and "可信云" in msg


# 2) 续约但 ONES 原项目反查为空（提前 return 路径）→ 两级核查仍不被吞（890910）
def test_renewal_original_not_found_still_two_level(monkeypatch):
    monkeypatch.setattr(lineage, "_projects_by_contract_no", lambda no: [])
    f = _form(rid="890910", name="华闻合同 1204",
              eu="华闻期货有限公司", party="上海鋆樊智辰网络安全技术有限公司",
              party_type="2")
    body = ("销售类别：老客户续约\n原销售合同编号：XSZS2411120906\n"
            "服务开始日期：2025-12-04\n服务结束日期：2026-12-03\n")
    res = lineage.check_lineage(body_text=body, form=f)
    assert res.nature == lineage.NATURE_RENEWAL
    assert "agent_two_level_contract" in _kinds(res)
    assert "agent_two_level_acceptance" in _kinds(res)


# 3) OA 甲方类型=直签（value=0）→ 不触发（890834/890777）
def test_party_type_direct_no_two_level():
    f = _form(rid="890834", name="东莞证券鸿蒙续约确认",
              eu="东莞证券股份有限公司", party="", party_type="0")
    body = "新签\n"
    res = lineage.check_lineage(body_text=body, form=f)
    assert not [k for k in _kinds(res) if k.startswith("agent_two_level")]


# 4) 旧单无 party_type：回退文件名启发，890821 形态（文件名不含最终用户品牌）仍触发
def test_legacy_fallback_filename_heuristic_still_works(monkeypatch):
    # 续约反查命中 1971（最小 mock）
    monkeypatch.setattr(lineage, "_projects_by_contract_no",
                        lambda no: [{"code": "SSXM-2025-0714-1971",
                                     "name": "宁波通商银行提前实施",
                                     "license_period": "2025-07-14~2026-07-13"}])
    f = _form(rid="890821", name="华讯app加固合同",
              eu="宁波通商银行股份有限公司", party="", party_type="")
    body = ("产品续签 续保服务\n服务开始日期：2026-07-14\n服务结束日期：2027-07-13\n")
    res = lineage.check_lineage(body_text=body, form=f)
    assert "agent_two_level_acceptance" in _kinds(res)


# 5) OrderForm 解析 field27999 原始 value（不依赖真实文件，直接构造）
def test_orderform_party_type_field():
    f = OrderForm(request_id="x", party_type="2")
    d = f.to_dict()
    assert d["party_type"] == "2"
    assert OrderForm(request_id="y").party_type == ""


# 6) 幂等：同一 result 多次调用不重复产出
def test_agent_check_idempotent():
    res = lineage.LineageResult(queried_at="t")
    kw = dict(end_user="最终用户有限公司", customer="代理商有限公司",
              contract_name="代理采购合同", party_type="2")
    assert lineage._agent_resale_checks(res, **kw) is not False
    n1 = len([f for f in res.findings if f.kind == "agent_two_level_contract"])
    lineage._agent_resale_checks(res, **kw)
    n2 = len([f for f in res.findings if f.kind == "agent_two_level_contract"])
    assert n1 == n2 == 1


# 7) 流程标题进入 remark 抬头（人读锚点，不再只剩单号）
def test_request_title_rendered_in_remark_header():
    from services.oa.enhance.remark import render_remark
    f = OrderForm(request_id="890839", request_title="销售合同审核流程-曾铭-2026-12-04",
                  contract_name="元鼎智能-安全服务销售合同",
                  end_user="深圳市元鼎智能创新有限公司", items=[])
    out = render_remark(f, checks=[])
    head = out.splitlines()
    assert head[1] == "流程：销售合同审核流程-曾铭-2026-12-04（OA 单号 890839）"


# 8) OrderForm.to_dict 带出 request_title
def test_orderform_request_title_dict():
    assert OrderForm(request_id="x", request_title="T").to_dict()["request_title"] == "T"
