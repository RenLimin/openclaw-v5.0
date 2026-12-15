"""P3 纯逻辑单测：状态推断 / 风险判定 / 三段式渲染。

不触网、不需要 Chrome；构造数据遵循真实字段结构（2026-11-19 实测口径）。
"""
from __future__ import annotations

import sys
from pathlib import Path

COMPONENT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(COMPONENT_ROOT / "services" / "oa" / "enhance"))

from pm.order import ProjectOrder, OrderItem  # noqa: E402
from pm.ones_refs import RefProject, _status_label, _matched  # noqa: E402
from pm.risk import assess, render_risks  # noqa: E402
from pm.render import render_remark, _short_end, _period_text  # noqa: E402


# ---------------- 状态推断规则表 ----------------
def test_status_delivered_accepted():
    assert _status_label("某项目", "验收完成", ["验收文件已归档"])[0] == "已交付已验收"


def test_status_poc_can_close():
    # 2727 实测：项目状态=未开始；义务=实施未开始 + 已完成（授权/配置类）→ 可结项
    assert _status_label("亳州药都农村商业银行股份有限公司POC2026", "未开始",
                         ["实施未开始", "已完成"])[0] == "可结项"


def test_status_advance_no_contract():
    assert _status_label("浙江农信提前实施2026", "进行中", ["交付邮件已归档"])[0] == "已交付未关联签约合同"


def test_status_delivered_not_accepted():
    assert _status_label("招商银行2026年大前端框架项目", "进行中", ["验收文件交接中"])[0] == "已交付未验收"


def test_status_in_progress():
    assert _status_label("某项目", "进行中", ["实施未开始"])[0] == "待实施"
    assert _status_label("某项目", "进行中", [])[0] == "进行中"


def test_status_basis_present():
    label, basis = _status_label("某项目", "验收完成", ["验收文件已归档"])
    assert "验收文件已归档" in basis and label == "已交付已验收"


def test_q4_obligation_priority_over_project_status():
    """Rex 2026-11-20 第4点：反馈项目信息优先取履约义务，无则回退项目状态。

    项目状态=验收完成 但义务无验收特征 → 不得判「已交付已验收」，
    应回退项目状态口径（basis 明示回退，可审计）。
    """
    label, basis = _status_label("某项目", "验收完成", ["实施中"])
    assert label == "已交付已验收"
    assert "回退项目状态" in basis


def test_q4_obligation_no_conclusion_falls_back():
    label, basis = _status_label("某项目", "进行中", [])
    assert label == "进行中" and "回退项目状态" in basis


def test_admin_prefix_short_token_excluded():
    """887401 实证：「广州市宏视」前三字「广州市」是纯行政区划 → 不得作匹配词。"""
    from pm.ones_refs import _is_admin_prefix, _search_tokens
    assert _is_admin_prefix("广州市") and _is_admin_prefix("深圳市")
    assert not _is_admin_prefix("浙江农")      # 保留：覆盖「浙江农信」简称
    toks = _search_tokens("广州市宏视信息技术有限公司", "广州市宏视信息技术有限公司")
    assert "广州市" not in toks
    assert any("宏视" in t for t in toks)


def test_admin_prefix_never_blocks_core_name():
    """全名/去后缀词不受行政区划短词影响（仍须能命中项目名）。"""
    from pm.ones_refs import _search_tokens
    toks = _search_tokens("广州市宏视信息技术有限公司", "")
    assert "广州市宏视信息技术有限公司" in toks
    assert "宏视信息技术有限公司" in toks


# ---------------- 匹配 ----------------
def test_matched_products():
    assert _matched(["Android应用加固软件V7.0", "iOS加固"], ["SP-AAP-7.0-SAPLV-PLUS"]) == []
    assert _matched(["SP-AAP-7.0-SAPLV-PLUS-交付"], ["SP-AAP-7.0-SAPLV-PLUS"]) == ["SP-AAP-7.0-SAPLV-PLUS"]


# ---------------- 短日期 ----------------
def test_short_end_one_year():
    assert _short_end("2026-08-11 ~ 2027-08-14") == "27.08"


def test_short_end_short_span():
    assert _short_end("2026-11-18 ~ 2026-11-30") == "26.11.30"
    assert _short_end("2026-10-14 ~ 2026-11-14") == "26.11.14"


def test_short_end_boundary_365():
    """阈值 365（非 300）：886448 差 1 天满一年 → 保留日。"""
    assert _short_end("2025-12-12 ~ 2026-12-11") == "26.12.11"   # 364 天
    assert _short_end("2025-12-12 ~ 2026-12-12") == "26.12"       # 365 天


# ---------------- 渲染：三段式同构 Rex 批注 ----------------
def _order(wf="wf_815", pm="", final="招商银行股份有限公司", region_owner="",
           contract_category="", contract_no=""):
    return ProjectOrder(
        request_id="886362", workflow_id=wf, title="", applicant="曾铭",
        final_user=final, customer=final, pm=pm,
        region_owner=region_owner, contract_category=contract_category,
        contract_no=contract_no,
        items=[OrderItem(line_category="Android应用加固", product_code="SP-AAP-7.0-SAPLV-PLUS")],
    )


def test_render_single_ref_matches_rex():
    """886362 同构：请程涛负责，参考提前实施项目 SSXM-...（已交付未验收，授权/维保至27.08）。"""
    o = _order(pm="程涛")
    refs = [RefProject(code="SSXM-2026-0810-2066", name="招商银行2026年大前端框架项目",
                       project_status="进行中", status_label="已交付未验收",
                       status_basis="x", license_period="2026-08-11 ~ 2027-08-14",
                       license_task="385446", source="direct")]
    txt = render_remark(o, refs, [], pm="程涛")
    assert txt.startswith("请程涛负责，参考签约项目：")
    # 第2点（Rex 2026-11-20）：参考项目须带「项目经理」；缺失显式标注，不伪造
    assert "SSXM-2026-0810-2066（已交付未验收，授权/维保至27.08，项目经理【缺失】）。" in txt
    print("\n--- 886362 渲染 ---\n" + txt)


def test_render_list_refs_matches_rex_886404():
    """886404 同构：列表式 + 多项目隔离注。"""
    o = _order(wf="wf_815", pm="", final="浙江农村商业联合银行股份有限公司")
    refs = [
        RefProject(code="SSXM-2026-0624-1641", name="浙江农信提前实施", project_status="进行中",
                   status_label="已交付未关联签约合同", status_basis="x",
                   license_period="2026-11-18 ~ 2026-11-30", license_task="399765",
                   matched_products=["SP-AAP-7.0-SAPLV-PLUS"], source="direct"),
        RefProject(code="SSXM-2026-0924-2598", name="上半年结算-浙江农信", project_status="进行中",
                   status_label="已交付未验收", status_basis="x", source="direct",
                   matched_products=["SP-AAP-7.0-SAPLV-PLUS"]),
    ]
    risks = assess(o, refs, None)
    txt = render_remark(o, refs, risks, pm="")
    # v1.1 C1：PM 空且区域负责人空 → 「请冯刚安排项目经理」
    assert "请冯刚安排项目经理，参考：" in txt
    assert "1. 提前实施项目 SSXM-2026-0624-1641（已交付未关联签约合同，产品授权至26.11.30，项目经理【缺失】）。" in txt
    assert "2. 签约项目 SSXM-2026-0924-2598（已交付未验收，项目经理【缺失】）。" in txt
    assert "不允许同最终用户同产品/服务存在多个未关联签约合同的提前实施项目" in txt
    print("\n--- 886404 渲染 ---\n" + txt)


def test_render_no_refs():
    o = _order(wf="wf_820", pm="张铭鑫", final="亳州药都农村商业银行股份有限公司")
    txt = render_remark(o, [], [], pm="张铭鑫")
    assert "请铭鑫负责，参考POC项目：" in txt
    assert "请人工确认本期项目编号" in txt


# ---------------- 风险判定 ----------------
def test_risk_pm_unassigned():
    risks = assess(_order(pm=""), [], None)
    assert any(r.code == "pm_unassigned" and r.level == "必注" for r in risks)


def test_risk_archive_date_815():
    o = _order(pm="程涛")
    risks = assess(o, [], None)
    codes = [r.code for r in risks]
    assert "archive_date" in codes and "retroactive" in codes


def test_risk_916_has_approval_risk():
    o = _order(wf="wf_916", pm="")
    o.approval_flow = "销售合同审核流程-曾铭-2026-11-11"
    o.approval_flow_rid = "885637"

    class N:
        degraded = None
        risk_levels = ["重点复核", "需补充"]
        verdict_hint = "建议谨慎签署"

    risks = assess(o, [], N())
    assert any(r.code == "approval_risk" for r in risks)


def test_risk_no_permission_degraded():
    o = _order(wf="wf_916", pm="")
    o.approval_flow_rid = "885637"

    class N:
        degraded = "无权限，需人工查看"
        risk_levels = []
        verdict_hint = ""

    risks = assess(o, [], N())
    assert any(r.code == "approval_no_permission" for r in risks)
    assert not any(r.code == "approval_risk" for r in risks)


def test_render_risks_text():
    o = _order(pm="")
    txt = render_risks(assess(o, [], None))
    assert txt.startswith("必注：")
    print("\n--- 风险文本 ---\n" + txt)


# ---------------- 选取口径：OA 直给编号也不得绕过终态过滤 ----------------
from pm.ones_refs import _select  # noqa: E402


def _ref(code, name, label, matched=None):
    return RefProject(code=code, name=name, project_status="进行中",
                      status_label=label, status_basis="测试",
                      matched_products=matched or [])


def test_select_keeps_only_terminal():
    """885755 实测：OA 直给编号指向「待实施」项目 → 必须剔除，不回退硬引。"""
    refs = [_ref("SSXM-2026-1116-3099", "4700007283", "待实施")]
    notes = []
    out = _select(refs, "", notes)
    assert out == []
    assert any("终态" in n for n in notes)


def test_select_drops_same_period_new_project():
    """排除编号日期 ≥ 本单申请日的同期新建项目。"""
    refs = [
        _ref("SSXM-2026-1119-3139", "某签约项目A", "已交付未验收"),
        _ref("SSXM-2025-0403-0858", "某签约项目B", "已交付未验收"),
    ]
    notes = []
    out = _select(refs, "2026-11-18", notes)
    assert [r.code for r in out] == ["SSXM-2025-0403-0858"]
    assert any("同期" in n for n in notes)


def test_select_one_per_type():
    """v1.5：同类型最多取 2 个（默认）；**类型内部新鲜度优先于状态/命中数**。

    校准自 Rex 实批：887610 引 3425/3426（2025-11）而非更早的可结项旧项；
    887588 引 3519（2025-11）；887719 只引 3611（2025）不引 2854（2021）。
    """
    refs = [
        _ref("SSXM-2026-0924-2598", "上半年结算-浙江农信", "已交付未验收", ["SP-A"]),
        _ref("SSXM-2026-0810-2066", "浙江农信签约项目", "已交付未验收", ["SP-A", "SP-B"]),
    ]
    out = _select(refs, "", [])
    assert [r.code for r in out] == ["SSXM-2026-0924-2598", "SSXM-2026-0810-2066"]


def test_select_max_per_type_param():
    """v1.5：max_per_type=1 时每类型仅取 1 个（仍为最新者）。"""
    refs = [
        _ref("SSXM-2026-0924-2598", "上半年结算-浙江农信", "已交付未验收", ["SP-A"]),
        _ref("SSXM-2026-0810-2066", "浙江农信签约项目", "已交付未验收", ["SP-A", "SP-B"]),
    ]
    out = _select(refs, "", [], max_per_type=1)
    assert len(out) == 1 and out[0].code == "SSXM-2026-0924-2598"


def test_select_keeps_both_when_types_differ():
    refs = [
        _ref("SSXM-2026-0624-1641", "浙江农信提前实施", "已交付未关联签约合同"),
        _ref("SSXM-2026-0924-2598", "上半年结算-浙江农信", "已交付未验收"),
    ]
    out = _select(refs, "", [])
    assert {r.code for r in out} == {"SSXM-2026-0624-1641", "SSXM-2026-0924-2598"}


def test_code_date_parses_mmdd_merged():
    """实测编号格式 SSXM-YYYY-MMDD-NNNN（MMDD 合并），旧正则按 YYYY-MM-DD- 永不匹配。"""
    from pm.ones_refs import _code_date
    assert _code_date("SSXM-2026-1119-3139") == "2026-11-19"
    assert _code_date("SSXM-2026-0810-2066") == "2026-08-10"
    assert _code_date("SSXM-2025-0403-0858") == "2025-04-03"
    assert _code_date("bad") == ""


# ---------------- v1.1 口径变更（Rex 2026-11-19 拍板） ----------------
def test_c1_region_owner_feng_gang():
    """C1：区域负责人=冯刚 → 「请冯刚安排项目经理」（即使 PM 非空也优先区域负责人）。"""
    o = _order(pm="林慧娟", region_owner="冯刚")
    txt = render_remark(o, [], [], pm="林慧娟")
    assert txt.startswith("请冯刚安排项目经理")


def test_c1_pm_nonempty_non_feng_gang():
    """C1：区域负责人≠冯刚且 PM 非空 → 「请<PM>负责」（886314/886362/886368/886448）。"""
    o = _order(pm="程涛", region_owner="任立民")
    txt = render_remark(o, [], [], pm="程涛")
    assert txt.startswith("请程涛负责")


def test_c1_both_empty_fallback_feng_gang():
    """C1：PM 空且区域负责人空 → 首段「请冯刚安排项目经理」（规则③）；
    同时两字段皆空属数据缺失，pm_unassigned 必注（DESIGN-DETAIL §7）。"""
    o = _order(pm="", region_owner="")
    txt = render_remark(o, [], [], pm="")
    assert txt.startswith("请冯刚安排项目经理")
    risks = assess(o, [], None)
    assert any(r.code == "pm_unassigned" for r in risks)


def test_c1_pm_empty_region_owner_set_no_unassigned_note():
    """C1：PM 空但区域负责人=任立民（886404）→ 首段冯刚，且不再出 pm_unassigned。"""
    o = _order(pm="", region_owner="任立民")
    txt = render_remark(o, [], [], pm="")
    assert txt.startswith("请冯刚安排项目经理")
    assert not any(r.code == "pm_unassigned" for r in assess(o, [], None))


def test_c2_status_closed_by_project_state():
    """C2：「已结项」来自履约义务「项目状态」=已归档（2476/4149）。"""
    label, basis = _status_label("绿城POC2025", "已完成", ["已完成", "实施未开始"], ["已归档"])
    assert label == "已结项" and "_Gvi8gt9w" in basis


def test_c2_status_closed_priority_over_accepted():
    """C2：同时有已归档与验收文件已归档 → 已结项优先。"""
    label, _ = _status_label("某项目", "已完成", ["验收文件已归档"], ["已归档"])
    assert label == "已结项"


def test_c2_status_without_project_state_not_closed():
    """C2：无项目状态=已归档时不得判已结项（3925 → 已交付已验收）。"""
    label, _ = _status_label("某项目", "已完成", ["验收文件已归档"], [])
    assert label == "已交付已验收"


def test_c3_framework_contract_no_orders_listed():
    """C3：框架合同订单/结算单 → 首段按框架合同编号描述，不列 SSXM 订单项目。"""
    o = _order(wf="wf_916", pm="", region_owner="冯刚",
               contract_category="框架合同订单/结算单", contract_no="XSZS2512020984-6")
    txt = render_remark(o, [], [], pm="")
    assert "请冯刚安排项目经理，参考框架合同XSZS2512020984订单对应签约项目。" in txt
    assert "SSXM" not in txt


def test_c3_formal_contract_keeps_normal_render():
    """C3：正式合同（分类=0）不受框架口径影响。"""
    o = _order(wf="wf_916", pm="张梨", region_owner="任立民",
               contract_category="正式合同", contract_no="XSZS2611120890")
    # v1.4：916 首段需 PM 团队校验；此处仅验证 C3（正式合同不受框架口径影响），
    #       故显式给 pm_in_team=True 隔离 PM 口径变量。
    txt = render_remark(o, [], [], pm="张梨", pm_in_team=True)
    assert txt.startswith("请张梨负责，参考")
    assert "框架合同" not in txt


# ---------------- v1.2 C5：按 PM 部门分流指派 ----------------
def test_c5_assigner_override():
    """C5：assigner 注入 → 首段用「请<指派人>安排项目经理」，优先于 C1。"""
    o = _order(pm="程涛", region_owner="冯刚")
    txt = render_remark(o, [], [], pm="程涛", assigner="任立民")
    assert txt.startswith("请任立民安排项目经理")


def test_c5_empty_assigner_falls_back_to_c1():
    """C5：assigner 空（企微不可用）→ 回退 C1（区域负责人=冯刚）。"""
    o = _order(pm="程涛", region_owner="冯刚")
    txt = render_remark(o, [], [], pm="程涛")
    assert txt.startswith("请冯刚安排项目经理")


def test_c5_assigner_module_degrades(monkeypatch):
    """C5 降级：企微不可用时 assigner_for 返回 None（不伪造）。

    用 monkeypatch 注入通讯录不可用，避免依赖真实企微网络/权限（环境耦合）。
    """
    import pm.assigner as assigner_mod
    from pm.assigner import assigner_for, AssignerUnavailable

    def _boom(_name):
        raise AssignerUnavailable("测试注入：850002 未授权")

    monkeypatch.setattr(assigner_mod, "departments_of", _boom)
    assert assigner_for("任立民") is None  # 不可用→降级 None，不伪造
    assert assigner_for("") is None        # 空名短路 None


def test_q2_ref_pm_in_remark():
    """Rex 2026-11-20 第2点：批注须含参考项目对应项目经理（履约义务/项目记录负责人）。"""
    o = _order(pm="程涛")
    refs = [RefProject(code="SSXM-2026-0810-2066", name="招商银行2026年大前端框架项目",
                       project_status="进行中", status_label="已交付未验收",
                       status_basis="x", license_period="2026-08-11 ~ 2027-08-14",
                       license_task="385446", source="direct",
                       pm="程涛", pm_basis="履约义务任务负责人")]
    txt = render_remark(o, refs, [], pm="程涛")
    assert "项目经理：程涛" in txt


# ---------------- v1.1 C2 选取口径：已结项仅兜底 ----------------
from pm.ones_refs import _select  # noqa: E402


def _ref_closed(code, label, matched=()):
    """v1.1 C2 用例专用构造（与既有 _ref(code, name, label) 签名不同）。"""
    return RefProject(code=code, name="【%s】某项目" % code, project_status="已完成",
                      status_label=label, status_basis="x",
                      obligation_project_states=["已归档"] if label == "已结项" else [],
                      matched_products=list(matched), source="candidate")


def test_c2_closed_is_fallback_only_when_no_terminal():
    """无常规终态候选 → 兜底引已结项（885576/885673）。"""
    refs = [_ref_closed("SSXM-2025-0825-2476", "已结项", matched=["iOS应用加固"])]
    out = _select(list(refs), "", [])
    assert [r.code for r in out] == ["SSXM-2025-0825-2476"]


def test_c2_closed_not_used_when_terminal_exists():
    """v1.6（Rex 2026-12-03 实批反推）：**产品命中的已结项**保留，排终态后。

    890491：引擎原只引 3712（已交付已验收）+3042（可结项），Rex 实批却引
    已结项 **1825**（智马达加固变更协议，义务命中本单 Android 加固）→
    已结项在**同产品命中**时入选（886362/886448 的产品未命中已结项仍不引，
    见 test_c2_closed_not_used_when_terminal_exists_different_product）。
    """
    refs = [_ref_closed("SSXM-2024-0301-0449", "已结项", matched=["Android应用加固"]),
            _ref_closed("SSXM-2026-0810-2066", "已交付未验收", matched=["Android应用加固"])]
    out = _select(list(refs), "", [])
    # 终态在前、同产品已结项附后（不剔除，供取舍）
    assert [r.code for r in out] == ["SSXM-2026-0810-2066", "SSXM-2024-0301-0449"]


def test_c2_closed_not_used_when_terminal_exists_different_product():
    """v1.6 校验：**产品未命中**的已结项仍剔除（886362/886448 旧口径不破坏）。"""
    refs = [_ref_closed("SSXM-2024-0301-0449", "已结项", matched=[]),
            _ref_closed("SSXM-2026-0810-2066", "已交付未验收", matched=["Android应用加固"])]
    out = _select(list(refs), "", [])
    assert [r.code for r in out] == ["SSXM-2026-0810-2066"]


def test_c2_closed_fallback_respects_type_dedup():
    """兜底后仍按类型限量（v1.5：默认 2；max_per_type=1 时取 1）。"""
    refs = [_ref_closed("SSXM-2025-0825-2476", "已结项", matched=["A"]),
            _ref_closed("SSXM-2025-0827-2503", "已结项", matched=["A"])]
    assert len(_select(list(refs), "", [])) == 2
    out = _select(list(refs), "", [], max_per_type=1)
    assert len(out) == 1
