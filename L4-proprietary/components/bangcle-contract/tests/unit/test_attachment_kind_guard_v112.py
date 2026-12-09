"""v1.12：附件分类器正式合同强结构保护（891426 误判回归）。

两个根因：
1. 孤立字面 @ 命中邮件特征 → 正式合同误判邮件
2. 「节假日顺延」法务套话 + 弱续约词 → 正式采购合同误判 renewal_confirmation
   → fixed_checks 三项被错误豁免 → 漏报人工实质问题
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.oa.enhance.attachment_kind import classify_attachment_kind, KIND_CONTRACT, KIND_RENEWAL_CONFIRM, KIND_EMAIL_AS_CONTRACT

# 891426 真实长合同关键片段（48k 字正式采购合同浓缩）
TAIKANG = (
    "泰康基金2027年APP安全加固及渠道检测服务采购项目合同\n"
    "1.3 “日”指自然日，如期间最后一日为法定休息日或节假日的，则顺延至法定休息日或节假日后的第一个工作日；\n"
    "甲方：泰康基金管理有限公司  乙方：梆梆安全\n"
    "本合同总价人民币（大写）贰万贰仟伍佰元整。\n违约责任：任何一方违反本合同应承担违约责任。\n"
    "争议解决：提交仲裁。\n本合同经双方签字盖章后生效。联系邮箱 taikang@example.com\n"
)


def test_v112_taikang_formal_contract_not_renewal():
    """891426：含「顺延」法务套话 + 单邮箱的正式合同 → contract（非续约函）。"""
    k = classify_attachment_kind("泰康基金...采购项目合同  12.8修订.docx", TAIKANG, nature="renewal")
    assert k.kind == KIND_CONTRACT
    assert k.is_contract is True


def test_v112_isolated_email_in_contract_not_email_form():
    """合同正文孤立邮箱地址（无邮件头）不构成邮件。"""
    t = "甲方：A 乙方：梆梆 联系 a@b.com 本合同经双方签字盖章后生效。违约责任 争议解决 合同总价 大写 本合同"
    is_email, _ = __import__("services.oa.enhance.attachment_kind", fromlist=["_has_email_header"])._has_email_header(t)
    assert is_email is False


def test_v112_renewal_email_still_classified():
    """890834 续约确认邮件保持 renewal_confirmation。"""
    t = ("发件人: 常怡涌 changsiyong@gdgzq.com.cn\n收件人: 曾铭\n主题: 续期\n"
         "产品授权期限 2025-12-05 至 2026-12-05，请确认是否自动顺延壹年。\n确认顺延壹年。")
    k = classify_attachment_kind("续期.pdf", t, nature="renewal")
    assert k.kind == KIND_RENEWAL_CONFIRM


def test_v112_email_as_contract_still_classified():
    """890777 报价邮件无合同结构 → email_as_contract。"""
    t = ("回复: [EXTERNAL] 报价单\n发件人: x <x@bangcle.com>\n收件人: y <y@c.com>\n"
         "发送时间: 2026年7月30日\n附件是我司报价单，请查收。")
    k = classify_attachment_kind("邮件截图.png", t)
    assert k.kind == KIND_EMAIL_AS_CONTRACT


def test_v112_shunyan_alone_not_renewal_signal():
    """只有「顺延」一词、无期间表述、无强续约词 → 不判续约（需强结构合同正文）。"""
    t = "甲方：A 乙方：梆梆 节假日则顺延。本合同 签字 盖章 违约责任 争议解决 合同总价 大写"
    k = classify_attachment_kind("合同.docx", t)
    assert k.kind == KIND_CONTRACT
