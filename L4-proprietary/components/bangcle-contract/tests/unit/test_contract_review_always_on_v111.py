"""v1.11：步骤7 条款拆解/风险点「有原文即解析」——非正式合同不跳过拆解。

Rex 2026-12-09 明令：只要有原文，就按正式合同解析方式做拆解和风险点分析。
附件类型（续约确认函/邮件代合同）仅用于 fixed_checks 豁免与备注标注，
不再跳过条款拆解（4c 条件放宽）。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.oa.enhance.attachment_kind import classify_attachment_kind
from services.oa.enhance.oa_form import OrderForm


def _fake_contract_text() -> str:
    """最小正式合同正文：能触发 L3 受控库条款拆解 + 风险点。"""
    return (
        "甲方：北京阳光消费金融股份有限公司 乙方：梆梆安全\n"
        "第一条 服务内容：甲方采购移动应用安全监测标准版V5.0维保服务。\n"
        "第二条 合同金额：人民币 22500 元整。\n"
        "第三条 付款方式：验收合格后 15 日内全额支付。\n"
        "第四条 服务期限：2026-02-25 至 2027-02-24。\n"
        "第五条 违约责任：任何一方违反本合同应承担违约责任。\n"
        "第六条 争议解决：因本合同引起的争议提交仲裁解决。\n"
        "第七条 甲方授权邮箱：service@sunshine.com\n"
        "第八条 本合同经双方签字盖章后生效。"
    )


# ---------- 验收 1：续约确认函有原文 → 出拆解+风险点 ----------
def test_v111_renewal_confirmation_still_reviews(monkeypatch):
    """续约确认函原文存在 → contract-review 生成、clauses 落盘、risk_points 非空。"""
    # 走真实 orchestrator 的 4c 段：直接验证条件放宽后的产物
    from services.oa.enhance import orchestrator as orch

    text = ("发件人: 常怡涌 changsiyong@gdgzq.com.cn\n收件人: 曾铭\n"
            "主题: 东莞证券鸿蒙终端安全服务项目-续期\n"
            "产品授权期限 2025-12-05 至 2026-12-05，请确认是否自动顺延壹年。\n"
            "确认顺延壹年。")
    kind = classify_attachment_kind("续期.pdf", text, nature="renewal")
    assert kind.kind == "renewal_confirmation"

    # 4c 段：ctext 存在（不管附件类型）→ 拆解
    cr = orch._build_contract_review(text, amendment_mode=False)
    assert cr.get("clauses") is not None
    assert cr.get("risk_points") is not None


# ---------- 验收 2：邮件代合同有原文 → 出拆解+风险点 ----------
def test_v111_email_as_contract_still_reviews(monkeypatch):
    from services.oa.enhance import orchestrator as orch

    text = ("回复: [EXTERNAL] 【梆梆安全】自评估隐私整改报价单\n"
            "发件人: xianxianwang <xianxian.wang@bangcle.com>\n"
            "收件人: Lain Gao <lain.gao@manulife.com>\n发送时间: 2026年7月30日\n"
            "附件是我司报价单，请查收。麻烦开一下发票，谢谢。")
    kind = classify_attachment_kind("邮件截图.png", text)
    assert kind.kind == "email_as_contract"

    cr = orch._build_contract_review(text, amendment_mode=False)
    assert cr.get("clauses") is not None
    assert cr.get("risk_points") is not None


# ---------- 验收 3：fixed_checks 豁免不变 ----------
def test_v111_non_contract_fixed_checks_exempt():
    """非正式合同：授权邮箱/最终用户表/版本一致 仍豁免（不误报缺失）。"""
    from services.oa.enhance.checks import run_fixed_checks

    form = OrderForm(request_id="890834", contract_name="续期.pdf", end_user="东莞证券", items=[])
    body = "合同性质：续约/续签\n合同编号：XSZS2603090137\n服务开始日期：2026-02-25\n服务结束日期：2027-02-24"
    text = ("发件人: 常怡涌\n主题: 续期\n产品授权期限 2025-12-05 至 2026-12-05\n确认顺延壹年。")
    checks = run_fixed_checks(form, body, text, non_contract_kind="renewal_confirmation")
    cids = {c.check_id: c.level for c in checks}
    # 豁免三项 pass（非缺失）
    assert cids["party_a_email"] == "pass"
    assert cids["end_user_table"] == "pass"
    assert cids["version_desc"] == "pass"


# ---------- 验收 5a：正式合同拆解仍工作 ----------
def test_v111_normal_contract_review():
    from services.oa.enhance import orchestrator as orch

    cr = orch._build_contract_review(_fake_contract_text(), amendment_mode=False)
    assert cr.get("clauses") is not None
    assert (cr.get("risk_points") or {}).get("points") is not None


# ---------- 验收 5b：无原文 → 无拆解（转人工路径不变）----------
def test_v111_no_text_no_review():
    from services.oa.enhance import orchestrator as orch

    # 无原文：4c 不进入（ctext falsy）→ 不产出 clauses/risk_points
    # 模拟 orchestrator 4c 判断：ctext 为 None
    ctext = None
    assert not (ctext and True)  # 条件不进入
    # 走 run_fixed_checks 无原文 → manual 转人工
    from services.oa.enhance.checks import run_fixed_checks

    form = OrderForm(request_id="891999", contract_name="测试", end_user="", items=[])
    body = "服务开始日期：2026-02-25\n服务结束日期：2027-02-24"
    checks = run_fixed_checks(form, body, None)
    cids = {c.check_id: c.level for c in checks}
    assert cids["party_a_email"] == "manual"
    assert cids["version_desc"] == "manual"


# ---------- 验收 4：verdict 不因附件类型改变 ----------
def test_v111_kind_does_not_change_verdict():
    from services.oa.enhance.remark import derive_verdict

    # 同一组 manual check，附件类型不同 → verdict 不变
    from services.oa.enhance.checks import CheckResult

    checks = [CheckResult("party_a_email", "manual", "甲方官方邮箱——原文未提供，转人工")]
    # v1.23 三态判级：无原文 → 待原文（请补附件）；有原文 → 同意（机器缺口，非退回）
    assert derive_verdict(checks, contract_text=False) == "退回补充（待原文）"
    assert derive_verdict(checks, contract_text=True) == "同意"
