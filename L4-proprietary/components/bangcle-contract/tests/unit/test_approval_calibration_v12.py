"""2026-12-01 校准回归（DESIGN-INCREMENT-contract-approval-calibration-v1.2）。

黄金样本：889422/889421 人工批注（任立民）：
- 「请修改错别字」→ 专名一致性 block（欧数/欧树）
- 「请明确技术服务验收方式」→ 默示验收 block（10 日未反馈视为交付完成）

覆盖 F1-F4（误报消除）+ N1/N2（新增 block），全部用合成合同文本，无真实客户原文。
"""
from __future__ import annotations

import pytest

from services.oa.enhance.checks import CheckResult, run_fixed_checks
from services.oa.enhance.oa_form import OrderForm, OrderItem

BODY = "合同名称\n示例合同\n签约金额（元）\n10000\n"


def _form(end_user="示例客户"):
    return OrderForm(
        request_id="TEST",
        end_user=end_user,
        contract_party_a="北京梆梆安全科技有限公司",
        contract_name="示例合同",
        items=[OrderItem(product_name="Android应用加固软件V7.0", amount="8000", qty="1")],
    )


def _lv(checks, cid):
    return next(c.level for c in checks if c.check_id == cid)


# ---------- F1/F2：L3 2.1/2.4 不再误报（软件授权合同标的存在） ----------
def test_l3_2_1_subject_software_license_no_fail():
    from contract_management import risk_engine as cm
    t = ("第一条 产品及服务名称及价格\n"
         "产品名称\t产品型号\t单价\nAndroid应用加固软件V7.0\t软件年付费许可增强版\t8000\n"
         "合同总价（元）\n8000\n")
    rep = cm.scan_text(t)
    f21 = next(x for x in rep.findings if x.id == "2.1")
    assert f21.status == "pass", "软件授权合同标的存在（产品名称表），2.1 应 pass: %s" % f21.status


def test_l3_2_4_relative_period_no_warning():
    from contract_management import risk_engine as cm
    t = ("产品名称\t授权期限\nAndroid应用加固软件V7.0\t1年\tiOS应用加固软件V4.0\t1年期\n"
         "授权期限届满，本项目终止。如授权期内甲方未激活使用，视为乙方已提供使用授权。\n")
    rep = cm.scan_text(t)
    f24 = next(x for x in rep.findings if x.id == "2.4")
    assert f24.status == "pass", "相对期限 1年 应满足 2.4: %s" % f24.status


def test_l3_2_4_relative_period_absolute_mix():
    from contract_management import risk_engine as cm
    t = "服务期 2026年1月1日 至 2027年1月1日。"
    f24 = next(x for x in cm.scan_text(t).findings if x.id == "2.4")
    assert f24.status == "pass"


def test_l3_2_4_no_period_still_warns():
    from contract_management import risk_engine as cm
    t = "第一条 产品名称 Android应用加固软件V7.0 本合同一式两份。"
    f24 = next(x for x in cm.scan_text(t).findings if x.id == "2.4")
    assert f24.status == "warning", "无期限仍应 warning"


# ---------- F3：version_desc 不再自碰撞 ----------
def test_version_desc_compound_no_conflict():
    """正文「年付费许可增强版」同时含 许可版+增强版 → 不得冲突。"""
    text = "提供Android应用加固软件年付费许可增强版一套，1年期使用授权。"
    checks = run_fixed_checks(_form(), BODY + "增强版\n", text)
    assert _lv(checks, "version_desc") == "pass", "复合词不应触发版本冲突"


def test_version_desc_real_conflict_still_warns():
    """正文仅低档（许可版），流程分项高档（增强版）→ 真冲突 warn。"""
    text = "提供Android应用加固软件软件年付费许可版一套。"
    checks = run_fixed_checks(_form(), BODY + "增强版\n", text)
    assert _lv(checks, "version_desc") == "warn", "真档位冲突应 warn"


# ---------- F4：end_user_table 三态 ----------
def test_end_user_table_declared_not_attached_block():
    text = "11.6 本合同附件：最终用户信息表"
    checks = run_fixed_checks(_form(), BODY, text)
    assert _lv(checks, "end_user_table") == "block", "声明附件未随附应 block"


def test_end_user_table_declared_attached_pass():
    text = ("11.6 本合同附件：最终用户信息表\n"
            "最终用户信息表\n序号 产品名称 数量 1 Android应用加固软件 1")
    checks = run_fixed_checks(_form(), BODY, text)
    assert _lv(checks, "end_user_table") == "pass"


def test_end_user_table_undeclared_but_carried_pass():
    """未声明该附件，但正文载明最终客户 → pass（不再转人工）。"""
    text = "本次订单的最终客户为上海欧数科技有限公司；\n第一条 产品名称 Android应用加固软件V7.0"
    checks = run_fixed_checks(_form(end_user="上海欧数科技有限公司"), BODY, text)
    assert _lv(checks, "end_user_table") == "pass"


def test_end_user_table_self_use_pass():
    """未声明、最终用户=合同甲方（自用）→ pass。"""
    text = "第一条 产品名称 Android应用加固软件V7.0\n甲方：北京梆梆安全科技有限公司"
    checks = run_fixed_checks(_form(end_user="北京梆梆安全科技有限公司"), BODY, text)
    assert _lv(checks, "end_user_table") == "pass"


# ---------- N1：专名错别字 → block ----------
def test_name_typo_block():
    """欧数/欧树 一字之差、多数派≥3 → block。"""
    text = ("【欧数科技加固项目】\n就甲方客户【上海欧数科技有限公司】关于【欧树科技加固】项目\n"
            "本次订单的最终客户为上海欧数科技有限公司；\n"
            "（本页以下无正文，为《欧数科技加固项目公有云软件授权许可使用合同》签署页）")
    checks = run_fixed_checks(_form(end_user="上海欧数科技有限公司"), BODY, text)
    assert _lv(checks, "name_consistency") == "block", "欧数/欧树 应 block"
    c = next(x for x in checks if x.check_id == "name_consistency")
    assert "欧数" in c.message and "欧树" in c.message


def test_name_typo_minor_not_flagged():
    """少数派仅 1 次且多数派不足 3 → 不误报。"""
    text = ("【欧数科技加固项目】\n就甲方客户【上海欧数科技有限公司】\n"
            "本次订单的最终客户为上海欧数科技有限公司；\n"
            "第二条 付款方式 甲方应付款。")
    checks = run_fixed_checks(_form(end_user="上海欧数科技有限公司"), BODY, text)
    assert all(c.check_id != "name_consistency" for c in checks), "无变体对不应生成检查项"


def test_name_consistency_absent_no_key():
    """无专名变体时不出该检查项。"""
    text = "第一条 产品名称 Android应用加固软件V7.0\n第二条 付款方式"
    checks = run_fixed_checks(_form(), BODY, text)
    assert all(c.check_id != "name_consistency" for c in checks)


# ---------- N2：默示验收 → block ----------
def test_service_implicit_acceptance_block():
    """技术服务 + 「10日未反馈视为交付完成」→ block。"""
    text = ("服务名称\t版本类型\t描述\n应用安全测评服务\t单次服务\n"
            "乙方发送服务交付物，甲方邮件反馈确认收到。如果在乙方发送服务交付物后"
            "10日后，甲方既未反馈确认收到，也未向乙方提出书面异议，即视为乙方交付完成。")
    checks = run_fixed_checks(_form(), BODY, text)
    assert _lv(checks, "service_acceptance") == "block", "默示验收应 block"


def test_service_explicit_acceptance_pass():
    """显式确认（邮件反馈收到即为验收）且无默示 → pass（889422 不误伤）。"""
    text = ("第一条 产品名称 Android应用加固软件V7.0\n"
            "第三条 履行及终止\n乙方通过邮箱向甲方邮箱发送公有云软件账号，"
            "甲方邮件反馈确认收到即为验收。")
    checks = run_fixed_checks(_form(), BODY, text)
    assert all(c.check_id != "service_acceptance" for c in checks) or \
        _lv(checks, "service_acceptance") == "pass"


def test_service_implicit_acceptance_no_service_keyword_pass():
    """默示验收表述但无服务类关键词（纯软件授权）→ 不报。"""
    text = "授权账号发送后 10 日未反馈即视为交付完成。"
    checks = run_fixed_checks(_form(), BODY, text)
    assert all(c.check_id != "service_acceptance" for c in checks)
