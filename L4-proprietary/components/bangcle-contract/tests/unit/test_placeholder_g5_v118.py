"""v1.18 G5：空白占位符 / 附件援引链 / 验收签字人身份（892522 京东人工退回 3 点）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.oa.enhance.checks import (
    run_fixed_checks, _check_placeholder_blanks, _check_attachment_reference_gap,
    _check_acceptance_signer_identity)
from services.oa.enhance.oa_form import OrderForm


def _body():
    return ("老客户续约\n合同编号\nXSZS2512221095\n服务开始日期\n2026-01-01\n"
            "服务结束日期\n2026-12-31")


# ---------- G5-a 空白占位符 ----------
def test_placeholder_key_field_warn():
    """采购单模板形态：关键字段 `【】` 空白 → warn（权利义务依据）。"""
    text = ("5.6 质保期的具体时间以附件《采购单》为准。\n"
            "《采购单》：\n产品使用期限：【】\n产品免费质保期：【】\n"
            "产品数量：【】\n含税总价：【】\n验收标准：【】\n验收方式：【】")
    r = _check_placeholder_blanks(text)
    assert r is not None
    assert r.check_id == "placeholder_blanks"
    assert r.level == "warn"
    assert "质保期" in r.message or "使用期限" in r.message


def test_placeholder_underscore_warn():
    """下划线空白形态 ＿＿＿ → warn。"""
    r = _check_placeholder_blanks("产品免费质保期：＿＿＿")
    assert r is not None and r.level == "warn"


def test_placeholder_clean_pass():
    """无空白 → 不报。"""
    assert _check_placeholder_blanks("质保期：12 个月。验收标准：符合国家规范。") is None


# ---------- G5-b 附件援引链 ----------
def test_attachment_ref_gap_warn_892522():
    """892522 形态：正文援引采购单、未内嵌字段值 → warn（请补充）。"""
    text = ("5.6 质保期的具体时间以附件《采购单》为准。\n"
            "第四条 本合同经双方签字盖章后生效。")
    r = _check_attachment_reference_gap(text)
    assert r is not None
    assert r.check_id == "attachment_reference_gap"
    assert r.level == "warn"
    assert "采购单" in r.message


def test_attachment_ref_blank_fields_warn():
    """援引采购单且窗口内字段空白 → warn（条款不可执行）。"""
    text = ("5.6 质保期的具体时间以附件《采购单》为准，采购单含产品数量、含税总价。\n"
            "采购单：产品数量：【】 含税总价：【】")
    r = _check_attachment_reference_gap(text)
    assert r is not None
    assert "不可执行" in r.message


def test_attachment_ref_filled_pass():
    """援引附件且窗口内字段已落值、无空白 → pass（援引链完整）。"""
    text = ("5.6 质保期的具体时间以附件《采购单》为准。\n"
            "《采购单》：产品数量：1 套；含税总价：22500 元。")
    r = _check_attachment_reference_gap(text)
    assert r is not None and r.level == "pass"


# ---------- G5-c 验收签字人身份 ----------
def test_signer_identity_missing_warn():
    """892522 4.4：仅「甲方签字后生效」无职务/授权 → warn。"""
    text = ("4.4 甲方签收《验收确认单》，经甲方签字后生效。")
    r = _check_acceptance_signer_identity(text)
    assert r is not None
    assert r.check_id == "acceptance_signer_identity"
    assert r.level == "warn"
    assert "职务" in r.message


def test_signer_identity_explicit_pass():
    """已明确签字人职务 → pass。"""
    text = ("验收确认单由甲方项目负责人签字确认后生效。")
    r = _check_acceptance_signer_identity(text)
    assert r is not None and r.level == "pass"


def test_signer_no_acceptance_clause_none():
    """无验收签字条款 → 不报。"""
    assert _check_acceptance_signer_identity("本合同经双方签字盖章后生效。") is None


# ---------- 端到端：run_fixed_checks 尾部接入 ----------
def test_run_fixed_checks_892522_shape():
    """892522 形态正文：三项 G5 检查均输出，且不影响既有 L2 项。"""
    form = OrderForm(request_id="892522", contract_name="京东2026采购合同", end_user="京东", items=[])
    text = ("4.4 甲方签收《验收确认单》，经甲方签字后生效。\n"
            "5.6 质保期的具体时间以附件《采购单》为准。\n"
            "《采购单》：产品使用期限：【】 产品免费质保期：【】 验收标准：【】 验收方式：【】")
    checks = run_fixed_checks(form, _body(), text)
    cids = {c.check_id: c.level for c in checks}
    assert cids["placeholder_blanks"] == "warn"
    assert cids["attachment_reference_gap"] == "warn"
    assert cids["acceptance_signer_identity"] == "warn"
    # 既有 L2 三项仍存在（未破坏）
    for cid in ("party_a_email", "end_user_table", "version_desc"):
        assert cid in cids
