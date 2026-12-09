"""附件类型分类器（v1.8，纯本地、确定性）。

背景（Rex 2026-12-04 三单实批）：757 单据附件不总是正式合同——
  - 890834：续约确认「邮件链」扫描 PDF（客户回复「确认顺延壹年」）；
  - 890777：客户邮件「截图」PNG（客户内部不走合同，邮件代走流程、开票回款）。
旧逻辑对一切附件跑 L3 22 条合同风险规则 → 邮件被刷出 8 个假 high。

本模块据「文件名 + OCR/抽取文本 + 单据性质」把附件分四态，调用方据此决定
**是否套用合同风险规则**及走哪类专属核查。纯函数、可解释、附 evidence，不外发。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

KIND_CONTRACT = "contract"                          # 正式合同
KIND_RENEWAL_CONFIRM = "renewal_confirmation"       # 续约/顺延确认函（常为邮件）
KIND_EMAIL_AS_CONTRACT = "email_as_contract"        # 客户邮件/截图代走合同
KIND_OTHER = "other"

KIND_LABEL = {
    KIND_CONTRACT: "正式合同",
    KIND_RENEWAL_CONFIRM: "续约/顺延确认函",
    KIND_EMAIL_AS_CONTRACT: "客户邮件/截图代合同",
    KIND_OTHER: "其他附件",
}

# 邮件头/邮件体强特征（中英文邮箱客户端）
_EMAIL_HEAD_HINTS = (
    "发件人", "收件人", "收件人；", "抄送", "发送时间", "主 题", "主题：", "主题:",
    "EXTERNAL", "回复：", "回复:", "Fw:", "FW:", "Re:", "Fwd:",
    "你好", "谢谢", "您好",
)
_EMAIL_AT = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

# 续约/顺延确认信号
_RENEW_HINTS = ("顺延", "自动续", "确认续", "续期", "续签", "续约", "续壹年", "续一年")
_RENEW_PERIOD = re.compile(r"(顺延|续)[^。\n]{0,12}(壹年|一年|1年|12个月|十二个月)")

# 正式合同条款结构强特征（用于反证「这不是邮件」）
_CONTRACT_STRUCT_HINTS = (
    "甲方", "乙方", "本合同", "签字", "盖章", "违约责任", "争议解决",
    "人民币（大写）", "大写", "合同总价", "协议双方",
)

# 邮件代合同里常见、但不构成正式合同条款体的弱词（报价单/发票/回款）
_EMAIL_BUSINESS_HINTS = ("报价单", "发票", "开票", "回款", "付款", "采购", "下单")


@dataclass
class AttachmentKind:
    kind: str = KIND_CONTRACT
    label: str = KIND_LABEL[KIND_CONTRACT]
    evidence: List[str] = field(default_factory=list)

    @property
    def is_contract(self) -> bool:
        """仅正式合同才套用 L3 22 条风险规则。"""
        return self.kind == KIND_CONTRACT

    def to_dict(self) -> dict:
        return {"kind": self.kind, "label": self.label, "evidence": list(self.evidence)}


def _has_email_header(text: str) -> tuple[bool, List[str]]:
    hits = [h for h in _EMAIL_HEAD_HINTS if h in text]
    has_at = bool(_EMAIL_AT.search(text))
    if has_at:
        hits.append("@邮箱")
    # 显式强邮件头字段直接判邮件；否则需真邮箱 + ≥1 个其他邮件头特征
    # （合同正文里孤立邮箱地址不构成邮件，v1.12）
    strong = {"发件人", "收件人", "抄送", "发送时间", "主题：", "主题:", "EXTERNAL"}
    strong_hit = [h for h in hits if h in strong]
    other = [h for h in hits if h not in strong and h != "@邮箱"]
    is_email = bool(strong_hit) or (has_at and len(other) >= 1)
    return is_email, hits[:6]


def classify_attachment_kind(name: str = "", text: str = "",
                             nature: str = "") -> AttachmentKind:
    """分类附件类型。

    参数：
      name: 附件文件名；text: 抽取/OCR 文本；nature: lineage 性质（renewal 等，弱信号）。
    返回 AttachmentKind（默认 contract，保守：判不清当合同，仍走全量核查）。
    """
    t = text or ""
    is_email, email_hits = _has_email_header(t)

    # 1) 续约/顺延确认函（邮件里明确「顺延壹年」等）
    #    v1.12：正式合同强结构（>=4）优先于弱续约信号——「节假日顺延」是法务套话，
    #    正式续签合同仍是合同，不能豁免 fixed_checks。
    struct_hits_pre = [h for h in _CONTRACT_STRUCT_HINTS if h in t]
    is_strong_contract = len(struct_hits_pre) >= 4
    renew_hits = [h for h in _RENEW_HINTS if h in t]
    strong_renew_hits = [h for h in renew_hits if h != "顺延"]
    period_m = _RENEW_PERIOD.search(t)
    renew_signal = bool(period_m) or bool(strong_renew_hits) or (renew_hits and nature == "renewal")
    if renew_signal and (is_email or renew_hits) and not is_strong_contract:
        ev = ["续约措辞:%s" % "、".join(sorted(set(renew_hits))[:4])]
        if period_m:
            ev.append("含期间表述「%s」" % period_m.group(0).replace("\n", ""))
        if is_email:
            ev.append("邮件形态:%s" % "、".join(email_hits[:3]))
        return AttachmentKind(KIND_RENEWAL_CONFIRM,
                              KIND_LABEL[KIND_RENEWAL_CONFIRM], ev)

    # 2) 客户邮件/截图代合同（邮件形态但缺正式合同条款结构）
    if is_email:
        struct_hits = [h for h in _CONTRACT_STRUCT_HINTS if h in t]
        biz_hits = [h for h in _EMAIL_BUSINESS_HINTS if h in t]
        # 邮件里同时具备成体系条款结构（甲乙方+违约+签字等 ≥4）才仍按合同
        if len(struct_hits) < 4:
            ev = ["邮件形态:%s" % "、".join(email_hits[:4])]
            if biz_hits:
                ev.append("业务词:%s" % "、".join(biz_hits[:4]))
            ev.append("正式条款结构不足(%d/必要)" % len(struct_hits))
            return AttachmentKind(KIND_EMAIL_AS_CONTRACT,
                                  KIND_LABEL[KIND_EMAIL_AS_CONTRACT], ev)

    # 3) 其余（含判不清）按正式合同，保守走全量核查
    struct_hits = [h for h in _CONTRACT_STRUCT_HINTS if h in t]
    ev = ["文件名/条款结构:%s" % ("、".join(struct_hits[:4]) or "未检出强特征，保守按合同")]
    return AttachmentKind(KIND_CONTRACT, KIND_LABEL[KIND_CONTRACT], ev)
