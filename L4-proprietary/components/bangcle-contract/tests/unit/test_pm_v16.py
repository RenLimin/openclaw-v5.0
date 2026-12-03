"""v1.6 口径单测（Rex 2026-12-03 实批 14 单反推）：
R1 保留态扩充（未交付/交付异常不再剔除）
R2 客户归属不符 → 候选剔除（OA 直查编号例外）
R3 产品过滤降级为排序键（同客户候选保留）
R6 多项目隔离注仅 815（820 删除）
R7 账号/授权隔离提示（多参考含 license）
R8 916 合同审批备注专项
R9 退回上下文提示
R10 状态推断：交付异常 / 未交付
"""
from __future__ import annotations

import sys
from pathlib import Path

COMPONENT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(COMPONENT_ROOT / "services" / "oa" / "enhance"))

from pm.order import ProjectOrder  # noqa: E402
from pm import ones_refs  # noqa: E402
from pm.ones_refs import (  # noqa: E402
    RefProject, _select, _status_label, _TERMINAL, _ACTIVE,
    find_reference_projects,
)
from pm.risk import assess, Risk  # noqa: E402


def _ref(code, label, matched=(), name=""):
    return RefProject(code=code, name=name or "【%s】某项目" % code,
                      project_status="进行中", status_label=label,
                      status_basis="x", matched_products=list(matched),
                      obligation_names=list(matched), source="candidate")


def _order(**kw):
    o = ProjectOrder(request_id="T1", workflow_id=kw.pop("workflow_id", "wf_820"))
    for k, v in kw.items():
        setattr(o, k, v)
    return o


# ---------------- R1：保留态扩充 ----------------
def test_r1_unshipped_kept():
    """890586：未交付（进行中·义务已完成无归档）候选不再被终态过滤剔除。"""
    refs = [_ref("SSXM-2026-0709-1798", "未交付", matched=["合规评估服务（监管通报标准版）"])]
    out = _select(list(refs), "", [])
    assert [r.code for r in out] == ["SSXM-2026-0709-1798"]


def test_r1_abnormal_kept():
    """890511：交付异常（营销处置中/暂停）候选保留且活跃态优先。"""
    refs = [_ref("SSXM-2025-0819-2387", "交付异常", matched=["Android应用加固"]),
            _ref("SSXM-2025-1201-3679", "可结项", matched=["Android应用加固"])]
    out = _select(list(refs), "", [])
    assert [r.code for r in out] == ["SSXM-2025-0819-2387", "SSXM-2025-1201-3679"]


def test_r1_pending_still_dropped():
    """885755 实证：纯待实施（无交付证据）仍剔除。"""
    refs = [_ref("SSXM-2026-1116-3099", "待实施")]
    out = _select(list(refs), "", [])
    assert out == []


# ---------------- R10：状态推断 ----------------
def test_r10_abnormal_status():
    label, basis = _status_label("某项目", "进行中", ["营销处置中", "暂停"])
    assert label == "交付异常" and "营销处置中" in basis


def test_r10_unshipped_status():
    label, _ = _status_label("某项目", "进行中", ["已完成", "已完成"])
    assert label == "未交付"


def test_r10_handover_not_pending():
    """889550：3185 义务含交接中+实施未开始 → 未交付而非待实施。"""
    label, _ = _status_label("某项目", "进行中",
                             ["实施未开始", "已完成", "交付邮件交接中", "交付材料交接中"])
    assert label == "未交付"


# ---------------- R2：客户归属不符剔除 ----------------
def test_r2_customer_mismatch_excluded(monkeypatch):
    """890485：客户信息≠最终用户的候选剔除（OA 直查例外保留）。"""
    monkeypatch.setattr(ones_refs.ones_client, "search_obligations", lambda k: [])
    monkeypatch.setattr(ones_refs.ones_client, "search_projects", lambda k: [])
    monkeypatch.setattr(ones_refs.ones_client, "search_tasks", lambda k: [])
    monkeypatch.setattr(ones_refs, "_collect_candidates",
                        lambda **kw: {"SSXM-2026-0821-2199": {"uuid": "u1", "name": "【SSXM-2026-0821-2199】某项目"},
                                      "SSXM-2026-1028-2886": {"uuid": "u2", "name": "【SSXM-2026-1028-2886】某POC"}})

    def fake_build(code, uuid, name, fu, codes, source, names=(), cats=(), pm_source="project"):
        ci = "北京恒兴仁业科技有限公司" if code.endswith("2199") else "公安部第一研究所"
        return RefProject(code=code, name=name, project_status="已完成",
                          status_label="可结项", status_basis="x",
                          customer_info=ci, matched_products=["Android应用加固"],
                          source=source)
    monkeypatch.setattr(ones_refs, "_build", fake_build)
    refs, notes = find_reference_projects(final_user="公安部第一研究所",
                                          customer="公安部第一研究所",
                                          product_codes=["Android应用加固"])
    assert [r.code for r in refs] == ["SSXM-2026-1028-2886"]
    assert any("客户归属不符" in n and "剔除" in n for n in notes)


# ---------------- R6：多项目隔离注仅 815 ----------------
def test_r6_820_no_multi_project_note():
    o = _order(workflow_id="wf_820")
    refs = [_ref("A", "可结项", ["x"]), _ref("B", "可结项", ["x"])]
    risks = assess(o, refs, None)
    assert not [r for r in risks if r.code == "multi_project_same_product"]


def test_r6_815_keeps_multi_project_note():
    # 新口径（886404 实证）：存在「未关联签约合同的提前实施项目」才提示
    o = _order(workflow_id="wf_815")
    refs = [_ref("SSXM-2026-0624-1641", "已交付未关联签约合同", ["x"],
                 name="浙江农信提前实施2026"),
            _ref("SSXM-2026-0924-2598", "已交付未验收", ["x"], name="某结算项目")]
    risks = assess(o, refs, None)
    assert [r for r in risks if r.code == "multi_project_same_product"]


def test_r6_815_no_multi_when_signed_only():
    # 本批 890491/890585/890562：引用项均非「未关联提前实施」→ 不写
    o = _order(workflow_id="wf_815")
    refs = [_ref("A", "可结项", ["x"], name="某签约项目"),
            _ref("B", "已结项", ["x"], name="另一签约项目")]
    risks = assess(o, refs, None)
    assert not [r for r in risks if r.code == "multi_project_same_product"]


# ---------------- R7：账号/授权隔离 ----------------
def test_r7_license_isolate_note():
    # 890567/889550：签约项目授权申请日后仍有效 → 写
    o = _order(workflow_id="wf_820")
    o.apply_time = "2026-12-02"
    refs = [_ref("A", "已交付未验收", ["x"], name="甲签约"), _ref("B", "已交付未验收", ["x"], name="乙签约")]
    refs[0].license_period = "2026-10-26 ~ 2027-10-31"
    refs[1].license_period = "2026-10-30 ~ 2027-10-31"
    risks = assess(o, refs, None)
    assert [r for r in risks if r.code == "account_license_isolate"]


def test_r7_no_isolate_when_expired():
    # 890511：签约授权已过期（end 26.11.30 < 申请日 12-02）→ 不写
    o = _order(workflow_id="wf_820")
    o.apply_time = "2026-12-02"
    refs = [_ref("A", "已交付未验收", ["x"], name="甲签约")]
    refs[0].license_period = "2025-12-11 ~ 2026-11-30"
    risks = assess(o, refs, None)
    assert not [r for r in risks if r.code == "account_license_isolate"]


def test_r7_no_isolate_poc_only():
    # 890485：仅 POC 试用账号（即使未过期）→ 不写
    o = _order(workflow_id="wf_820")
    o.apply_time = "2026-12-02"
    refs = [_ref("A", "可结项", ["x"], name="某POC2026")]
    refs[0].license_period = "2026-10-28 ~ 2026-12-09"
    risks = assess(o, refs, None)
    assert not [r for r in risks if r.code == "account_license_isolate"]


def test_r7_no_isolate_single_license():
    o = _order(workflow_id="wf_820")
    o.apply_time = "2026-12-02"
    refs = [_ref("A", "可结项", ["x"], name="某POC")]
    refs[0].license_period = "2026-10-26 ~ 2027-10-31"
    risks = assess(o, refs, None)
    assert not [r for r in risks if r.code == "account_license_isolate"]


# ---------------- R8：916 合同审批备注专项 ----------------
def test_r8_916_approval_notes():
    o = _order(workflow_id="wf_916")
    risks = assess(o, [], None)
    assert [r for r in risks if r.code == "approval_notes_916"]


def test_r8_820_no_approval_notes():
    o = _order(workflow_id="wf_820")
    risks = assess(o, [], None)
    assert not [r for r in risks if r.code == "approval_notes_916"]


# ---------------- R9：退回上下文 ----------------
def test_r9_returned_context():
    o = _order(workflow_id="wf_820")

    class N:
        degraded = None
        risk_levels = []
        verdict_hint = ""
        abnormal_opinions = ["任立民（退回）：合同为何不包含空档期？"]

    risks = assess(o, [], N())
    assert [r for r in risks if r.code == "returned_context"]


# ---------------- R4：916 只引提前实施活跃态（890558） ----------------
def test_r4_916_adv_active_only(monkeypatch):
    """890558：916 存在提前实施活跃态候选 → 只引该类。"""
    from pm import ones_refs as mod
    calls = {}
    def fake_collect(**kw):
        return {
            "SSXM-2026-1111-3068": {"uuid": "u1", "name": "【SSXM-2026-1111-3068】微众银行-人脸专项-提前实施2"},
            "SSXM-2026-0921-2552": {"uuid": "u2", "name": "【SSXM-2026-0921-2552】微众银行-安全服务POC"},
            "SSXM-2025-1114-3474": {"uuid": "u3", "name": "【SSXM-2025-1114-3474】前海微众-2025年APP人脸识别"},
        }
    monkeypatch.setattr(mod, "_collect_candidates", fake_collect)
    monkeypatch.setattr(mod.ones_client, "project_tasks", lambda u: [])
    monkeypatch.setattr(mod.ones_client, "project_status", lambda u: "进行中")

    def fake_build(code, uuid, name, fu, codes, source, names=(), cats=(), pm_source="project"):
        states = []
        if code == "SSXM-2026-1111-3068":
            label, basis = mod._status_label(name, "进行中", ["已完成", "进行中", "实施未开始"])
        else:
            label, basis = mod._status_label(name, "进行中", ["已完成"])
        return mod.RefProject(code=code, name=name, project_status="进行中",
                              status_label=label, status_basis=basis,
                              matched_products=["人脸识别绕过"], obligation_names=["人脸识别绕过"],
                              source="candidate")
    monkeypatch.setattr(mod, "_build", fake_build)
    monkeypatch.setattr(mod, "_mark_customer_mismatch", lambda *a, **k: None)
    monkeypatch.setattr(mod, "check_pm_team", lambda *a, **k: None)
    refs, notes = mod.find_reference_projects_v13(
        final_user="深圳前海微众银行股份有限公司",
        customer="深圳前海微众银行股份有限公司",
        product_codes=["SS-RA-2022-ES-RART2"],
        workflow_id="wf_916", apply_date="2026-11-27")
    assert [r.code for r in refs] == ["SSXM-2026-1111-3068"]
    assert any("R4" in n for n in notes)


# ---------------- 部分交付状态（3068） ----------------
def test_r10_partial_delivery_status():
    label, basis = _status_label("微众银行-人脸专项-提前实施2", "进行中",
                                 ["已完成", "进行中", "实施未开始"])
    assert label == "部分交付"
    assert "提前实施" in basis


def test_r10_adv_all_done_still_unlinked():
    # 旧校准 1641：提前实施 + 全部义务已完成（无进行中）→ 仍「已交付未关联签约合同」
    label, basis = _status_label("浙江农信提前实施2026", "进行中",
                                 ["已完成", "已完成"])
    assert label == "已交付未关联签约合同"
