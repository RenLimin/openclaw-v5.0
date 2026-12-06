"""v1.7（2026-12-05，6 单 ground-truth 校准）：参考项目召回/排序/状态对齐 Rex 实批。

GT 来自 OA 审批链实读（ApprovalLogReader.read_approval_chain）：
- 890768（815）：只引 POC 3257
- 890815（820）：只引 POC 2558
- 890736（820）：2793(POC) + 2002(签约未交付) + 2888(签约已交付未验收) + 2837(签约已交付未验收)
- 890697（820）：只引签约 2901（已交付未验收）
- 890754（820）：只引签约 1323（部分交付部分验收）
- 890798（820）：2850(签约) + 2904(POC) + 3266(POC)
"""
import pytest

from services.oa.enhance.pm.ones_refs import (
    _status_label, project_type, _province_of,
)

GT = {
    "890768": ["SSXM-2026-1201-3257"],
    "890815": ["SSXM-2026-0921-2558"],
    "890736": ["SSXM-2026-1020-2793", "SSXM-2026-0803-2002",
               "SSXM-2025-0925-2888", "SSXM-2025-0922-2837"],
    "890697": ["SSXM-2025-0926-2901"],
    "890754": ["SSXM-2026-0527-1323"],
    "890798": ["SSXM-2024-0923-2850", "SSXM-2026-1029-2904",
               "SSXM-2026-1201-3266"],
}


def test_province_of():
    assert _province_of("福建省农村信用社联合社") == "福建"
    assert _province_of("湖南省农村信用社联合社") == "湖南"
    assert _province_of("北京新浪支付科技有限公司") == "北京"
    # 成都开头不是省级前缀（市名），跨省锚定不适用 → 空
    assert _province_of("成都易海威晟科技有限公司") == ""
    assert _province_of("中国软件评测中心") == ""


def test_project_type():
    assert project_type("【SSXM-1】XX POC2026") == "POC项目"
    assert project_type("【SSXM-2】XX提前实施2025") == "提前实施项目"
    assert project_type("【SSXM-3】XX服务合同") == "签约项目"


def test_acceptance_label_contract_only():
    """验收状态仅签约项目（问题③）：POC/提前实施不贴验收标签。"""
    # 签约项目：验收文件已归档 + 项目已完成 → 已交付已验收
    assert _status_label("【A】签约合同", "已完成", ["验收文件已归档"])[0] == "已交付已验收"
    # POC：验收文件已归档 + 交付邮件已归档 → 已交付（非验收标签）
    assert _status_label("【A】POC2026", "", ["验收文件已归档", "交付邮件已归档"])[0] == "已交付"
    # POC：验收文件已归档但无交付归档 → 可结项（非验收标签）
    assert _status_label("【A】POC2026", "", ["验收文件已归档"])[0] == "可结项"
    # POC：无归档 + 已完成 → 可结项
    assert _status_label("【A】POC2026", "", ["已完成"])[0] == "可结项"
    # 提前实施：验收文件已归档 → 已交付未关联签约合同（非验收标签）
    assert _status_label("【A】提前实施2026", "", ["验收文件已归档"])[0] == "已交付未关联签约合同"
    # 签约项目：交付邮件已归档 → 已交付未验收
    assert _status_label("【A】签约合同", "", ["交付邮件已归档"])[0] == "已交付未验收"
    # POC：交付邮件已归档 → 已交付
    assert _status_label("【A】POC2026", "", ["交付邮件已归档"])[0] == "已交付"


def test_partial_delivery_partial_acceptance():
    """890754 1323：签约项目验收归档 + 义务已拆分 → 部分交付部分验收。"""
    r = _status_label("【SSXM-2026-0527-1323】太平洋证券移动应用", "进行中",
                      ["验收文件已归档", "义务已拆分", "进行中", "未开始", "已完成"])
    assert r[0] == "部分交付部分验收"


def test_archive_without_split_project_active_unaccepted():
    """890798 2850：验收归档但项目状态=进行中（验收未完结）→ 已交付未验收（Rex 实批）。"""
    r = _status_label("【SSXM-2024-0923-2850】福建省农村信用社", "进行中",
                      ["验收文件已归档", "进行中", "未开始", "已完成", "交付邮件已归档"])
    assert r[0] == "已交付未验收"


def test_archive_project_done_accepted():
    """项目状态=已完成 + 验收归档 → 已交付已验收。"""
    r = _status_label("【A】签约合同", "已完成", ["验收文件已归档"])
    assert r[0] == "已交付已验收"


def test_archive_split_project_active_partial():
    """1323：验收归档 + 义务已拆分 + 项目进行中 → 部分交付部分验收。"""
    r = _status_label("【SSXM-2026-0527-1323】太平洋证券移动应用", "进行中",
                      ["验收文件已归档", "义务已拆分", "已完成"])
    assert r[0] == "部分交付部分验收"


def test_acceptance_not_on_poc_even_with_archive():
    """POC 即使有验收归档也不得贴验收标签（890798 3266 口径）。"""
    r = _status_label("【SSXM-2026-1201-3266】福建省农村信用社联合社POC2026-11-26",
                      "进行中", ["验收文件已归档", "交付邮件已归档"])
    assert r[0] == "已交付"


# ---------------- _select 排序/截断（离线纯函数） ----------------

def _mk(code, status, name, products=()):
    """构造最小 RefProject（仅 _select 用到的字段）。"""
    from services.oa.enhance.pm.ones_refs import RefProject
    r = RefProject(code=code, name=name, project_status="已完成",
                   status_label=status, status_basis="测试",
                   license_period="", license_task="", obligation_states=[],
                   obligation_project_states=[], customer_info="",
                   matched_products=list(products), ci_consistent=True,
                   source="candidate")
    return r


def test_select_820_poc_first():
    """820 POC 单：POC 类型优先（890736 首引 POC 2793 实证）。"""
    from services.oa.enhance.pm.ones_refs import _select
    refs = [
        _mk("SSXM-2025-0925-2888", "已交付未验收", "【X】个人手机银行鸿蒙NEXT版加固服务项目合同书"),
        # 2793 已结项但产品命中（真实 890736：keep 保留，POC 首引）
        _mk("SSXM-2026-1020-2793", "已结项", "【X】湖南省农村信用社联合社POC2026-10-20", products=("P1",)),
        _mk("SSXM-2026-0803-2002", "未交付", "【X】湖南农信社企业手机银行鸿蒙版APP加"),
    ]
    out = _select(refs, "2026-12-04", [], type_pref=("POC项目",))
    assert out[0].code == "SSXM-2026-1020-2793"   # POC 首引
    assert "SSXM-2025-0925-2888" in [r.code for r in out]
    assert "SSXM-2026-0803-2002" in [r.code for r in out]


def test_select_contract_active_up_to_3():
    """签约交付活跃态放宽到 3 个（890736 引 2002/2888/2837 三个签约实证）。"""
    from services.oa.enhance.pm.ones_refs import _select
    refs = [
        _mk("A-2002", "未交付", "【X】签约1"),
        _mk("A-2888", "已交付未验收", "【X】签约2"),
        _mk("A-2837", "已交付未验收", "【X】签约3"),
        _mk("A-0683", "可结项", "【X】POC2026"),
        _mk("A-1359", "已结项", "【X】旧项目"),
    ]
    out = _select(refs, "2026-12-04", [], type_pref=("POC项目",))
    codes = [r.code for r in out]
    # 三个签约交付态全保留（放宽）
    assert "A-2002" in codes and "A-2888" in codes and "A-2837" in codes
    # 已结项不引（非产品命中）
    assert "A-1359" not in codes


def test_select_delivery_abnormal_excluded():
    """交付异常不引（890697 只引 2901 不引 4161 实证）。"""
    from services.oa.enhance.pm.ones_refs import _select
    refs = [
        _mk("A-2901", "已交付未验收", "【X】签约正常"),
        _mk("A-4161", "交付异常", "【X】签约异常"),
    ]
    out = _select(refs, "2026-12-04", [], type_pref=("POC项目",))
    codes = [r.code for r in out]
    assert "A-2901" in codes
    assert "A-4161" not in codes


def test_select_delivery_abnormal_only_candidate():
    """交付异常是唯一候选时仍引（不伪造空）。"""
    from services.oa.enhance.pm.ones_refs import _select
    refs = [_mk("A-4161", "交付异常", "【X】签约异常")]
    out = _select(refs, "2026-12-04", [], type_pref=("POC项目",))
    assert [r.code for r in out] == ["A-4161"]


# ---------------- 场景化风险注（问题① 备注信息不全） ----------------

class _O:
    """最小 ProjectOrder 替身。"""
    workflow_id = "wf_820"
    title = ""
    items = []
    pm = ""
    region_owner = ""
    approval_flow = ""
    approval_flow_rid = ""
    apply_time = "2026-12-05"
    archive_time = ""
    contract_category = ""
    contract_no = ""
    customer = ""
    final_user = "测试客户"
    project_code = ""
    apply_reason = ""
    poc_note = ""


def test_risk_subject_research():
    """890768：课题类项目 → 课题预算/目标/成果标准注。"""
    from services.oa.enhance.pm.risk import assess
    from services.oa.enhance.pm.ones_refs import RefProject
    o = _O(); o.workflow_id = "wf_815"; o.title = "揭榜挂帅课题项目"
    r = RefProject(code="A", name="【A】赛迪", project_status="已完成",
                   status_label="可结项", status_basis="t")
    risks = assess(o, [r], None)
    assert any(x.code == "subject_research" for x in risks)


def _signed(code, status, license_period="", products=()):
    from services.oa.enhance.pm.ones_refs import RefProject
    return RefProject(code=code, name="【%s】签约合同" % code, project_status="进行中",
                      status_label=status, status_basis="t",
                      license_period=license_period, matched_products=list(products))


def test_risk_poc_reason_requires_product_and_unexpired():
    """890754：签约项同产品命中 + 授权未到期 → poc_reason。"""
    from services.oa.enhance.pm.risk import assess
    o = _O()
    r = _signed("1323", "部分交付部分验收", "2026-05-27 ~ 2027-06-02", products=("iOS加固",))
    codes = [x.code for x in assess(o, [r], None)]
    assert "poc_reason" in codes
    # 授权未到期 → 不催验收、不排期
    assert "signed_acceptance" not in codes
    assert "resource_plan" not in codes


def test_risk_poc_reason_not_when_license_expired():
    """890697 2901：同产品但授权已到期 → 不出 poc_reason，改催验收结项。"""
    from services.oa.enhance.pm.risk import assess
    o = _O()
    r = _signed("2901", "已交付未验收", "2025-11-03 ~ 2026-11-03", products=("Android加固",))
    codes = [x.code for x in assess(o, [r], None)]
    assert "poc_reason" not in codes
    assert "signed_acceptance" in codes


def test_risk_resource_plan_poc_note():
    """890798：PoC 注意事项含明确时限+指定人力（开标/一周内/工程师）→ 资源排期注。
    触发源是流程备注 field13071，与参考项目状态无关。"""
    from services.oa.enhance.pm.risk import assess
    o = _O()
    o.poc_note = "12月17日开标，有一个新的APP三端需要做合规检测，一周内需要完成，请分配给远程支持工程师吴庆宇"
    r = _signed("2850", "已交付未验收", "2024-09-24 ~ 2026-11-04")
    codes = [x.code for x in assess(o, [r], None)]
    assert "resource_plan" in codes
    assert "signed_acceptance" in codes


def test_risk_resource_plan_not_on_plain_note():
    """890697「Android应用加固」/890815「延期一个月」/「无」→ 不触发资源排期。"""
    from services.oa.enhance.pm.risk import assess
    for note in ("Android应用加固", "原账号延期一个月", "无", ""):
        o = _O(); o.poc_note = note
        codes = [x.code for x in assess(o, [_signed("2901", "已交付未验收")], None)]
        assert "resource_plan" not in codes, note


def test_risk_delivered_no_license_no_chase():
    """890815 3347：已交付未验收但无授权区间 → 不催验收（保守不臆断到期）。"""
    from services.oa.enhance.pm.risk import assess
    o = _O()
    r = _signed("3347", "已交付未验收", "")
    codes = [x.code for x in assess(o, [r], None)]
    assert "signed_acceptance" not in codes
    assert "poc_reason" not in codes


def test_risk_deliver_date():
    """890736：签约项目未交付 → 明确可交付日期注。"""
    from services.oa.enhance.pm.risk import assess
    from services.oa.enhance.pm.ones_refs import RefProject
    o = _O()
    r = RefProject(code="A", name="【A】签约合同", project_status="进行中",
                   status_label="未交付", status_basis="t")
    risks = assess(o, [r], None)
    assert any(x.code == "deliver_date" for x in risks)


def test_risk_no_poc_reason_without_signed_delivered():
    """无已交付签约项目 → 不出 POC 原因注（避免噪音）。"""
    from services.oa.enhance.pm.risk import assess
    from services.oa.enhance.pm.ones_refs import RefProject
    o = _O()
    r = RefProject(code="A", name="【A】POC2026", project_status="已完成",
                   status_label="可结项", status_basis="t")
    risks = assess(o, [r], None)
    assert not any(x.code == "poc_reason" for x in risks)


def test_select_820_drops_old_poc_keeps_signed():
    """890798：820 剔超 12 个月产品未中的老 POC（1059/3341），保留新 POC 与老签约 2850。"""
    from services.oa.enhance.pm.ones_refs import _select
    refs = [
        _mk("SSXM-2026-1201-3266", "可结项", "【X】福建省农信POC2026"),
        _mk("SSXM-2026-1029-2904", "可结项", "【X】福建省农信POC2026"),
        _mk("SSXM-2024-0923-2850", "已交付未验收", "【X】福建省农信签约合同"),
        _mk("SSXM-2023-0601-1059", "可结项", "【X】福建省农信POC2023"),
        _mk("SSXM-2021-1123-3341", "已结项", "【X】福建省农信POC2021"),
    ]
    out = _select(refs, "2026-12-04", [], type_pref=("POC项目",))
    codes = [r.code for r in out]
    assert "SSXM-2026-1201-3266" in codes
    assert "SSXM-2024-0923-2850" in codes     # 老签约保留
    assert "SSXM-2023-0601-1059" not in codes  # 老 POC 剔
    assert "SSXM-2021-1123-3341" not in codes  # 更老 POC 剔


def test_select_old_item_dropped_even_with_product_hit():
    """890697 2292 实证：820 超 12 月非活跃老项即使产品命中也不引（产品命中不豁免）。"""
    from services.oa.enhance.pm.ones_refs import _select
    refs = [
        _mk("SSXM-2025-0926-2901", "已交付未验收", "【X】成都签约", products=("P1", "P2")),
        _mk("SSXM-2025-0808-2292", "已结项", "【X】成都签约", products=("P1", "P2")),
    ]
    out = _select(refs, "2026-12-04", [], type_pref=("POC项目",))
    codes = [r.code for r in out]
    assert codes == ["SSXM-2025-0926-2901"]


def test_select_old_active_signed_kept_despite_age():
    """890798 2850 实证：2024 老签约但属在施活跃态（部分交付部分验收），不受老项收敛影响。"""
    from services.oa.enhance.pm.ones_refs import _select
    refs = [
        _mk("SSXM-2026-1201-3266", "可结项", "【X】福建POC2026"),
        _mk("SSXM-2024-0923-2850", "已交付未验收", "【X】福建签约合同"),
        _mk("SSXM-2023-0601-1059", "可结项", "【X】福建提前实施2023"),
    ]
    out = _select(refs, "2026-12-04", [], type_pref=("POC项目",))
    codes = [r.code for r in out]
    assert "SSXM-2024-0923-2850" in codes
    assert "SSXM-2023-0601-1059" not in codes


def test_select_old_item_only_candidate_kept():
    """唯一候选豁免：820 仅剩一个超龄非活跃项时仍引（不伪造空）。"""
    from services.oa.enhance.pm.ones_refs import _select
    refs = [_mk("SSXM-2023-0601-1059", "可结项", "【X】福建提前实施2023")]
    out = _select(refs, "2026-12-04", [], type_pref=("POC项目",))
    assert [r.code for r in out] == ["SSXM-2023-0601-1059"]


def test_select_820_drops_terminal_signed_keeps_active():
    """890697：820 剔终态签约（已交付已验收 0096），保留活跃签约（已交付未验收 2901）。"""
    from services.oa.enhance.pm.ones_refs import _select
    refs = [
        _mk("SSXM-2025-0926-2901", "已交付未验收", "【X】成都易海威晟签约"),
        _mk("SSXM-2025-0108-0096", "已交付已验收", "【X】成都易海威晟签约"),
        _mk("SSXM-2025-0808-2292", "已结项", "【X】成都易海威晟签约"),
        _mk("SSXM-2025-1231-4161", "交付异常", "【X】成都易海威晟签约"),
    ]
    out = _select(refs, "2026-12-04", [], type_pref=("POC项目",))
    codes = [r.code for r in out]
    assert codes == ["SSXM-2025-0926-2901"]


def test_select_820_keeps_active_signed():
    """890736/890798：820 活跃签约（未交付/已交付未验收）仍保留。"""
    from services.oa.enhance.pm.ones_refs import _select
    refs = [
        _mk("SSXM-2026-0803-2002", "未交付", "【X】湖南农信签约"),
        _mk("SSXM-2025-0925-2888", "已交付未验收", "【X】湖南农信签约"),
        _mk("SSXM-2024-0923-2850", "已交付未验收", "【X】福建农信签约"),
    ]
    out = _select(refs, "2026-12-04", [], type_pref=("POC项目",))
    codes = [r.code for r in out]
    assert len(codes) == 3


def test_fail_closed_when_ones_unavailable(monkeypatch):
    """v1.7 fail-closed：ONES 通道不可用（OnesUnavailable）必须抛 RefsError，
    绝不伪装成「0 候选/查无参考项目」。"""
    import pytest
    from services.oa.enhance import ones_client
    from services.oa.enhance.pm import ones_refs
    from services.oa.enhance.pm.ones_refs import find_reference_projects, RefsError

    def _boom(key):
        raise ones_client.OnesUnavailable("CDP 断连")

    monkeypatch.setattr(ones_refs.ones_client, "search_obligations", _boom)
    with pytest.raises(RefsError):
        find_reference_projects(final_user="某很长的最终客户名称有限公司",
                                customer="", workflow_id="wf_820", apply_date="2026-12-04")


def test_word_level_error_still_degrades(monkeypatch):
    """单个检索词数据级异常（非通道级）仍就地降级为空，不上抛。"""
    from services.oa.enhance.pm import ones_refs
    from services.oa.enhance.pm.ones_refs import find_reference_projects

    monkeypatch.setattr(ones_refs.ones_client, "search_obligations",
                        lambda k: (_ for _ in ()).throw(RuntimeError("单词解析失败")))
    monkeypatch.setattr(ones_refs.ones_client, "search_projects", lambda k: [])
    monkeypatch.setattr(ones_refs.ones_client, "search_tasks", lambda k: [])
    refs, notes = find_reference_projects(final_user="某很长的最终客户名称有限公司",
                                          customer="", workflow_id="wf_820",
                                          apply_date="2026-12-04")
    assert refs == []  # 单词异常降级为空，而非抛错
