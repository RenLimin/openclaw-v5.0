"""v1.7 校准单测：OA 销售合同审批（757）备注信息对齐 Rex 2026-12-04 实批。

覆盖：
- G1 公有云交付形态提示（890790）
- G2 提前实施追认（890717 安徽深呈 / 890747 轻阅）
- G3 补充协议关联签约项目链（890780 → 2503）
- G4 流程分项 vs 合同标的一致（890793 提示 / 890790 不误报）
- G5 空档异常不抬升 verdict（890747 同意）
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from services.oa.enhance.checks import run_fixed_checks
from services.oa.enhance.oa_form import OrderForm


def _form(rid, name, end_user, party_a, items):
    return OrderForm(request_id=rid, contract_name=name,
                     end_user=end_user, contract_party_a=party_a,
                     items=[type("I", (), {"product_name": p, "amount": None})()
                            for p in items])


# ---------------- G1 公有云交付形态（890790） ----------------
def test_g1_public_cloud_delivery_hint():
    f = _form("890790", "大润发应用加固合同-2026", "上海飞牛集达电子商务有限公司",
              "上海飞牛集达电子商务有限公司", ["Android应用加固软件V7.0", "iOS应用加固软件V4.0"])
    body = "软件授权许可使用合同（公有云软件）\nAndroid应用加固软件V7.0 公有云增强版\n"
    text = "产品：Android应用加固软件V7.0 公有云版 具体产品描述详见附件一"
    checks = run_fixed_checks(f, body, text)
    msgs = [c.message for c in checks]
    assert any("公有云软件交付，不涉及安装部署" in m for m in msgs), msgs


def test_g1_no_hint_for_private_deploy():
    f = _form("X1", "私有化部署合同", "某客户", "某客户", ["Android应用加固软件V7.0"])
    body = "私有化部署，驻场实施"
    text = "本地部署环境"
    checks = run_fixed_checks(f, body, text)
    assert not any("公有云软件交付" in c.message for c in checks)


# ---------------- G4 流程分项 vs 合同标的一致（890793 提示 / 890790 不误报） ----------------
def test_g4_item_contract_mismatch_hint():
    f = _form("890793", "FIN-BY27小程序合规检测项目", "爱茉莉太平洋贸易有限公司",
              "爱茉莉太平洋贸易有限公司", ["合规评估服务（监管通报标准版）"])
    body = "销售合同分项\n合规评估服务（监管通报标准版）"
    text = "第一条 服务内容 为甲方进行【小程序隐私合规检测】服务支持"
    checks = run_fixed_checks(f, body, text)
    msgs = [c.message for c in checks]
    assert any("如下服务未在概算/流程中" in m for m in msgs), msgs


def test_g4_item_contract_match_no_hint():
    f = _form("890790", "大润发应用加固合同-2026", "上海飞牛集达",
              "上海飞牛集达", ["Android应用加固软件V7.0", "iOS应用加固软件V4.0"])
    body = "分项 Android应用加固软件V7.0"
    text = "产品：Android应用加固软件V7.0 公有云版；iOS应用加固软件V4.0 公有云版"
    checks = run_fixed_checks(f, body, text)
    assert not any("如下服务未在概算/流程中" in c.message for c in checks)


# ---------------- G5 空档异常不抬升 verdict（890747） ----------------
def test_g5_renewal_gap_does_not_escalate():
    from services.oa.enhance.remark import render_remark
    from services.oa.enhance.checks import CheckResult
    f = _form("890747", "轻阅网络安卓加固合同", "广州轻阅网络科技有限公司",
              "广州轻阅网络科技有限公司", ["Android应用加固软件V7.0"])
    checks = [CheckResult("contract_no_missing", "warn", "合同编号暂缺（归档时生成，非阻断项）",
                          evidence="", source="none")]
    lineage = {
        "nature": "renewal", "nature_label": "续约/续签",
        "findings": [
            {"level": "异常", "kind": "renewal_gap",
             "message": "原授权/维保至 2026-09-24，新合同 2026-11-19 起，中间空档 55 天",
             "evidence": ""},
            {"level": "关注", "kind": "adv_retroactive",
             "message": "是否追认提前实施SSXM-2026-1120-3161交付内容",
             "evidence": ""},
        ],
        "original_contract_no": "XSZS2509250726",
    }
    txt = render_remark(f, checks, {}, {}, lineage=lineage, contract_text=False)
    assert "【审批建议】同意" in txt, txt[:200]


# ---------------- G2 提前实施追认（890717 安徽深呈） ----------------
def test_g2_adv_retroactive_contract_entity(monkeypatch):
    """代理/转售：end_user=大汉软件，但合同标的=安徽深呈 → 追认 2397。"""
    from services.oa.enhance import lineage as mod
    r = mod.LineageResult()
    calls = {"projects": {}, "status": {}, "tasks": {}, "period": ""}
    def fake_search(kw):
        if "安徽深呈" in kw or "深呈" in kw:
            return [{"name": "【SSXM-2026-0909-2397】安徽深呈信息科技有限公司提前实施2026-09-09",
                     "uuid": "u1"}]
        return []
    def fake_status(uuid):
        return "进行中"
    def fake_tasks(uuid):
        return [{"name": "【提前实施】xxx", "status": {"name": "进行中"},
                 "issueType": {"name": "项目履约义务"}}]
    monkeypatch.setattr(mod.ones_client, "search_projects", fake_search)
    monkeypatch.setattr(mod.ones_client, "project_status", fake_status)
    monkeypatch.setattr(mod.ones_client, "project_tasks", fake_tasks)
    monkeypatch.setattr(mod.ones_client, "license_period", lambda t: ("2026-09-10 ~ 2026-12-10", "ev"))
    ok = mod._adv_retroactive_check(r, end_user="大汉软件股份有限公司",
                                    customer="大汉软件股份有限公司",
                                    contract_name="【   安徽深呈移动应用加固 项目】 公有云软件授权许可使用合同")
    assert ok
    assert any("SSXM-2026-0909-2397" in f.message and "2026-09-10" in f.message
               for f in r.findings)


# ---------------- G3 补充协议关联签约项目链（890780 → 2503） ----------------
def test_g3_amend_signed_chain_picks_product_match(monkeypatch):
    """补充协议：产品全命中+最新编号 → 2503（而非 2428）。"""
    from services.oa.enhance import lineage as mod
    r = mod.LineageResult()
    proj_names = {
        "SSXM-2026-0911-2428": "【SSXM-2026-0911-2428】岚图汽车安全加固",
        "SSXM-2026-0917-2503": "【SSXM-2026-0917-2503】岚图汽车安全加固2026",
    }
    def fake_locate(end_user, customer):
        return [{"project": {"name": proj_names["SSXM-2026-0911-2428"],
                             "uuid": "u2428"}}]
    def fake_search(kw):
        # B 路短词命中 2503
        if "岚图汽车" in kw:
            return [{"name": proj_names["SSXM-2026-0917-2503"], "uuid": "u2503"}]
        return []
    def fake_tasks(uuid):
        if uuid == "u2503":
            return [
                {"name": "鸿蒙NEXT应用加固-公有云软件-鸿蒙NEXT应用加固软件V2.0",
                 "issueType": {"name": "项目履约义务"}, "status": {"name": "已完成"}},
                {"name": "Android应用加固-公有云软件-Android应用加固软件V7.0",
                 "issueType": {"name": "项目履约义务"}, "status": {"name": "已完成"}},
                {"name": "iOS应用加固-公有云软件-iOS应用加固软件V4.0",
                 "issueType": {"name": "项目履约义务"}, "status": {"name": "已完成"}},
                {"name": "验收文件已归档", "issueType": {"name": "项目履约义务"}, "status": {"name": "已完成"}},
            ]
        return [
            {"name": "鸿蒙NEXT应用加固软件V2.0-公有云版",
             "issueType": {"name": "项目履约义务"}, "status": {"name": "已完成"}},
        ]
    def fake_status(uuid):
        return "已完成"
    monkeypatch.setattr(mod.ones_client, "search_projects", fake_search)
    monkeypatch.setattr(mod.ones_client, "project_tasks", fake_tasks)
    monkeypatch.setattr(mod.ones_client, "project_status", fake_status)
    monkeypatch.setattr(mod.ones_client, "license_period", lambda t: ("", ""))
    monkeypatch.setattr(mod.ones_client, "code_of", lambda n: n.split("】")[0].split("【")[1])
    # 替换 locate_projects_by_name（模块内 import）
    monkeypatch.setattr("services.oa.enhance.ones_obigation.locate_projects_by_name",
                        fake_locate)
    body = "鸿蒙NEXT应用加固软件V2.0 iOS应用加固软件V4.0 Android应用加固软件V7.0"
    ok = mod._amend_signed_project_chain(
        r, end_user="岚图汽车科技有限公司", customer="岚图汽车科技有限公司",
        contract_name="岚图-安全加固-2026补充协议 (2026)", body_text=body)
    assert ok
    assert any("SSXM-2026-0917-2503" in f.message for f in r.findings), \
        [f.message for f in r.findings]


# ============ 补充协议审查口径（890780：豁免完整合同条款 + 专属强校验）============
def _amend_text():
    return (
        "关于【软件产品销售合同】的补充协议\n"
        "甲方：\n乙方：北京梆梆安全科技有限公司\n"
        "鉴于甲乙双方于202年月日签署了《》（合同编号为，简称“原合同”）。\n"
        "3.1 本协议未约定而原合同有约定的,以原合同约定为准。\n"
        "3.2 争议按照原合同约定的争议解决方式和程序解决。\n"
    )


def test_amend_fixed_checks_exempt_manual_and_flag_blanks():
    """补充协议：授权邮箱/最终用户信息表不转人工；甲方空白+原合同三要素空白→warn。"""
    from decimal import Decimal
    f = _form("890780", "岚图-安全加固-2026补充协议 (2026)",
              "岚图汽车科技有限公司", "湖北网安通安全科技有限公司",
              ["鸿蒙NEXT应用加固软件V2.0"])
    f.items[0].amount = Decimal("-27120.00")
    body = ("原销售合同编号\nXSZS2511140905\n因代理商沟通表述不清，故造成重复下单，"
            "改单已付全款及开票；")
    checks = run_fixed_checks(f, body, _amend_text())
    by_id = {c.check_id: c for c in checks}
    # 两个原本转人工的项 → 补充协议豁免 pass
    assert by_id["party_a_email"].level == "pass", by_id["party_a_email"].message
    assert by_id["end_user_table"].level == "pass", by_id["end_user_table"].message
    # 甲方名称空白 → warn
    assert by_id["amend_party_a"].level == "warn"
    assert "甲方名称空白" in by_id["amend_party_a"].message
    # 原合同三要素空白 → warn，且带出 OA 原合同编号
    assert by_id["amend_original_ref"].level == "warn"
    assert "XSZS2511140905" in by_id["amend_original_ref"].message
    # 负向冲减有「重复下单/已付全款」理由 → pass（闭环）
    assert by_id["amend_negative_price"].level == "pass"


def test_amend_negative_price_without_reason_warns():
    """负向冲减但无任何事由/覆盖说明 → warn。"""
    from decimal import Decimal
    f = _form("X2", "某客户补充协议", "某最终用户有限公司", "某代理商有限公司",
              ["Android应用加固软件V7.0"])
    f.items[0].amount = Decimal("-5000.00")
    body = "原销售合同编号\nXSZS2511140905\n"
    checks = run_fixed_checks(f, body, _amend_text())
    by_id = {c.check_id: c for c in checks}
    assert by_id["amend_negative_price"].level == "warn"
    assert "冲减事由" in by_id["amend_negative_price"].message


def test_non_amendment_not_affected():
    """非补充协议：不豁免，仍按完整合同口径转人工。"""
    f = _form("X3", "普通新签合同", "某最终用户有限公司", "某有限公司",
              ["Android应用加固软件V7.0"])
    body = ""
    checks = run_fixed_checks(f, body, "甲方：某有限公司\n本合同约定服务内容。")
    by_id = {c.check_id: c for c in checks}
    # 无授权邮箱窗口 → 仍 manual（不被 amend 豁免）
    assert by_id["party_a_email"].level == "manual"
    assert "amend_party_a" not in by_id


def test_amend_risk_points_exempt_general_clauses():
    """build_risk_points(amendment_mode=True)：违约/争议/知产等 → exempt，不出 high。"""
    from contract_review.digitize import DigitizedText
    from contract_review.risk_points import build_risk_points
    dig = DigitizedText(full_text=_amend_text(), method="txt")
    rp = build_risk_points(dig, amendment_mode=True)
    exempt_ids = {p["rule_id"]: p for p in rp["points"] if p["level"] == "exempt"}
    # 6.1 违约 / 7.1 争议 / 3.1 金额大小写 必须被豁免（继承原合同）
    for rid_ in ("6.1", "7.1", "3.1"):
        assert rid_ in exempt_ids, (rid_, list(exempt_ids))
    # 被豁免项不得再计 high
    assert all(p["level"] != "high"
               for p in rp["points"] if p["rule_id"] in ("6.1", "7.1", "3.1"))
    # CLAUSE_MISSING 通用条款 → CLAUSE_AMEND_EXEMPT
    assert any(p["source"] == "CLAUSE_AMEND_EXEMPT" for p in rp["points"])


def test_normal_risk_points_still_flags_high():
    """非补充协议模式：同样缺违约/争议条款仍出 high（豁免不泄漏到正常合同）。"""
    from contract_review.digitize import DigitizedText
    from contract_review.risk_points import build_risk_points
    dig = DigitizedText(full_text=_amend_text(), method="txt")
    rp = build_risk_points(dig, amendment_mode=False)
    levels = {(p["rule_id"]): p["level"] for p in rp["points"]}
    assert levels.get("6.1") == "high"
    assert levels.get("7.1") == "high"
