"""OA 757 审批备注·类型映射层（v1.15）。

把现有核查产物（form / body_fields / clauses / risk_points / lineage / checks /
审批链 entries）确定性映射为对齐人工金标准的 **note_type 命中**（NOTE-TYPE
catalog-human-golden v1.0，22 类型 / 7 域）。

设计原则（见 docs/DESIGN-INCREMENT-note-type-coverage-v1.15.md）：
- 只保证「该提的类型/内容点不漏」，**不模仿人工句式**；措辞用中性规范模板。
- 纯规则、可离线、可审计；信号不足 -> requires_human=True，绝不硬判/伪造。
- 不重算已有核查：能从 checks/lineage/clauses 读到的直接复用。

一期范围：C 税务三类型 + A 结论三类型 + B 验收(clarify/email_deemed)
+ D 日期/次数一致。其余类型在后续增量补齐（命中列表可空，向后兼容）。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

# 本文件位置 .../services/oa/enhance/note_types.py → 组件根在其上 3 级
_COPYRIGHTS_PATH = Path(__file__).resolve().parent / "software_copyrights.json"

# level 语义：block=退回项 / adv=意见项(不阻断) / pass=结论项
LEVEL_BLOCK = "block"
LEVEL_ADV = "adv"
LEVEL_PASS = "pass"

# 评审/申请节点（跨部门意见识别时排除这些"自己人/发起人"）
_REVIEW_NODES = ("合同评审小组", "申请人")


@dataclass
class NoteTypeHit:
    """单个备注类型命中。"""

    note_type: str
    domain: str                 # A..G
    level: str                  # block | adv | pass
    content_points: List[str] = field(default_factory=list)
    evidence: str = ""
    source: str = "rule"        # rule | chain | whitelist
    requires_human: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "note_type": self.note_type,
            "domain": self.domain,
            "level": self.level,
            "content_points": list(self.content_points),
            "evidence": self.evidence,
            "source": self.source,
            "requires_human": self.requires_human,
        }


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------

def _load_copyrights() -> Dict[str, Any]:
    try:
        return json.loads(_COPYRIGHTS_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - 台账缺失则退化为纯模式（全部待人工）
        return {"products": [], "pattern": "",
                "product_tax_rate": "13%", "service_tax_rate": "6%"}


def _extract_rate(text: str) -> Optional[str]:
    """从形如「增值税专用发票6%」抽税率百分数；无则 None。"""
    if not text:
        return None
    m = re.search(r"(\d{1,2})\s*%", str(text))
    return (m.group(1) + "%") if m else None


def _extract_rates(text: str):
    """抽全部税率百分数，如「增值税专用发票6%和增值税专用发票13%」→ {'6%','13%'}。"""
    if not text:
        return set()
    return {m + "%" for m in re.findall(r"(\d{1,2})\s*%", str(text))}


def _is_service_item(name: str) -> bool:
    """分项是否为服务（非软件产品）。"""
    return bool(name) and ("服务" in name) and not re.search(r"软件\s*V\s*\d", name)


def _copyright_products_in_items(item_names: List[str], cr: Dict[str, Any]):
    """返回 (确认软著产品名, 疑似软著产品名)。

    确认 = 命中软著模式且在白名单；疑似 = 命中模式但白名单外（待人工）。
    """
    try:
        pat = re.compile(cr.get("pattern") or "")
    except re.error:
        pat = None
    whitelist = set(cr.get("products") or [])
    confirmed: List[str] = []
    suspected: List[str] = []
    for raw in item_names:
        name = (raw or "").strip()
        if not name:
            continue
        if name in whitelist:
            confirmed.append(name)
            continue
        # 白名单可能写的是规范名，分项名可能带前后缀，做包含匹配
        if any(w in name or name in w for w in whitelist):
            confirmed.append(name)
            continue
        if pat and pat.search(name):
            suspected.append(name)
    # 去重保序
    def _uniq(seq: List[str]) -> List[str]:
        seen, out = set(), []
        for x in seq:
            if x not in seen:
                seen.add(x); out.append(x)
        return out
    return _uniq(confirmed), _uniq(suspected)


# ---------------------------------------------------------------------------
# C 域：税务/报价
# ---------------------------------------------------------------------------

def tax_checks(form: Any, body_fields: Dict[str, str],
               contract_text: str = "") -> List[NoteTypeHit]:
    """自有软件产品软著分项 / 服务化 / 混合拆分 税务核查。

    信号（均已实测可得）：
      - 分项 product_name：软著名（…软件Vx.y）/ 服务名（含「服务」）
      - body「合同开票税率」：6% / 13%
      - body「合同模板类别」：安全服务销售合同 vs 软件授权许可…
      - 正文措辞：产品/授权/账号
    """
    cr = _load_copyrights()
    hits: List[NoteTypeHit] = []
    names = [getattr(it, "product_name", "") or "" for it in getattr(form, "items", [])]
    confirmed, suspected = _copyright_products_in_items(names, cr)
    _rates = _extract_rates(body_fields.get("合同开票税率", ""))
    product_rate = cr.get("product_tax_rate", "13%")
    service_rate = cr.get("service_tax_rate", "6%")
    # 主显示税率：优先产品税率（用于纯产品单判定）；多税率拆分见 already_split
    rate = product_rate if product_rate in _rates else (
        service_rate if service_rate in _rates else (
            sorted(_rates)[0] if _rates else None))
    already_split = product_rate in _rates and service_rate in _rates
    template = body_fields.get("合同模板类别", "")
    ctext = contract_text or ""
    has_service_item = any(_is_service_item(n) for n in names)
    # 合同是否以服务口径描述（服务模板，或正文产品/授权/账号措辞）
    service_wording = bool(re.search(r"产品|授权|账号", ctext))

    # C3 混合：软著产品分项 + 服务分项并存 → 必须分别 13% / 6% 计税。
    # 独立于当前单一税率——单一税率无法同时正确反映两类（金标准 889410）。
    if confirmed and has_service_item and not already_split:
        hits.append(NoteTypeHit(
            note_type="tax_product_service_split", domain="C", level=LEVEL_BLOCK,
            content_points=[
                "本单含自有软件产品与服务，请按产品和服务分别分项报价开票："
                "软件产品部分按软著名称分项、适用税率 %s；服务部分单独列示、适用税率 %s"
                % (product_rate, service_rate),
            ],
            evidence="软件分项=%s；并存服务分项；当前开票税率=%s"
                     % ("、".join(confirmed), rate or "未取到"),
            source="rule"))
    # C1 纯软件产品但未按 13% 计税
    elif confirmed and rate != product_rate:
        extra = ""
        if "服务" in template or rate == service_rate:
            extra = ("；当前按服务计税（%s），如客户仅支持以服务形式销售，"
                     "请全文（产品/授权/账号/验收/附件）统一按服务描述与分项报价"
                     % (rate or ""))
        hits.append(NoteTypeHit(
            note_type="tax_software_copyright_split", domain="C", level=LEVEL_BLOCK,
            content_points=[
                "本合同为销售自有软件产品，为避免退税损失，请按软著名称分项报价：%s，"
                "适用产品税率 %s%s"
                % ("、".join("「%s」" % n for n in confirmed), product_rate, extra),
            ],
            evidence="软著分项=%s；开票税率=%s；模板=%s"
                     % ("、".join(confirmed), rate or "未取到", template or "未取到"),
            source="whitelist"))
        # 纯软件产品却按服务口径（正文产品/授权/账号 + 服务模板）→ 补服务化一致性
        if ("服务" in template or rate == service_rate) and service_wording:
            hits.append(NoteTypeHit(
                note_type="tax_service_split", domain="C", level=LEVEL_ADV,
                content_points=[
                    "如以服务形式销售，请将合同中产品、授权、账号、验收及附件描述"
                    "全部按服务统一口径描述并分项报价",
                ],
                evidence="模板=%s；正文含产品/授权/账号；税率=%s"
                         % (template, rate or "未取到"),
                source="rule"))
    # confirmed 且纯产品、税率已=13% → 不报（精确率反例：已正确计税）

    # 疑似软著（模式命中白名单外）：仅在税率≠13% 时提示待人工；已按13%计税不打扰
    if product_rate not in _rates:
        for n in suspected:
            hits.append(NoteTypeHit(
                note_type="tax_software_copyright_split", domain="C", level=LEVEL_ADV,
                content_points=[
                    "分项「%s」疑似自有软件产品（软著），请确认是否按软著名称分项报价、"
                    "适用产品税率 %s（白名单外，转人工确认）" % (n, product_rate),
                ],
                evidence="软著模式命中但不在白名单：%s；当前税率=%s" % (n, rate or "未取到"),
                source="rule", requires_human=True))
    return hits


# ---------------------------------------------------------------------------
# D 域：合同 ↔ 流程/概算 一致性
# ---------------------------------------------------------------------------

def _norm_date(s: str) -> str:
    m = re.search(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})", str(s or ""))
    return "%s-%02d-%02d" % (m.groups()[0], int(m.groups()[1]), int(m.groups()[2])) if m else ""


def consistency_checks(form: Any, body_fields: Dict[str, str]) -> List[NoteTypeHit]:
    hits: List[NoteTypeHit] = []

    # D1 四日期：合同起止 vs 服务起止（任一不一致即提示，对齐 891787 第 3 条）
    c_s, c_e = _norm_date(body_fields.get("合同起始日期", "")), _norm_date(body_fields.get("合同终止日期", ""))
    s_s, s_e = _norm_date(body_fields.get("服务开始日期", "")), _norm_date(body_fields.get("服务结束日期", ""))
    if c_s and s_s and (c_s != s_s or (c_e and s_e and c_e != s_e)):
        hits.append(NoteTypeHit(
            note_type="consist_date_range", domain="D", level=LEVEL_BLOCK,
            content_points=[
                "请将流程中合同与服务起止日期修改为与合同一致"
                "（合同 %s~%s；服务 %s~%s）" % (c_s, c_e or "?", s_s, s_e or "?"),
            ],
            evidence="合同起止=%s~%s 服务起止=%s~%s" % (c_s, c_e, s_s, s_e),
            source="form"))
    return hits


# ---------------------------------------------------------------------------
# B 域：验收（收敛现有风险信号）
# ---------------------------------------------------------------------------

def acceptance_checks(clauses: Dict[str, Any], risk_points: Dict[str, Any],
                      contract_text: str = "") -> List[NoteTypeHit]:
    hits: List[NoteTypeHit] = []
    ctext = contract_text or ""

    # B2 邮件确认但缺「即为验收」（外部验收效力，对齐 891787 第 2 条）
    if re.search(r"邮件.{0,12}(确认|反馈).{0,6}收到", ctext):
        if "即为验收" not in ctext and "视为验收" not in ctext and "视为完成验收" not in ctext:
            hits.append(NoteTypeHit(
                note_type="acceptance_email_deemed", domain="B", level=LEVEL_BLOCK,
                content_points=[
                    "为保证外部验收效力，请在「甲方邮件反馈确认收到」后补充「即为验收」",
                ],
                evidence="正文含邮件确认收到，但无「即为/视为验收」措辞",
                source="rule"))

    # B1 验收方式不明确：从 risk_points 收敛（验收类 high/medium finding）
    rp_findings = (risk_points or {}).get("findings") or []
    accept_terms = ("验收", "验收方式", "验收标准", "验收单", "验收报告")
    accept_bad = [f for f in rp_findings
                  if f.get("status") == "fail"
                  and any(t in str(f.get("title", "")) + str(f.get("clause", "")) for t in accept_terms)]
    # 也看 clauses 里验收条款是否沉默推定
    clauses_blob = json.dumps(clauses or {}, ensure_ascii=False)
    silent = ("沉默" in clauses_blob or "默认验收" in clauses_blob or "视为验收" in clauses_blob)
    if accept_bad and not any(h.note_type == "acceptance_email_deemed" for h in hits):
        hits.append(NoteTypeHit(
            note_type="acceptance_clarify", domain="B", level=LEVEL_BLOCK,
            content_points=["请明确验收方式（验收标准、验收单据及出具时限）"],
            evidence="验收类风险点 %d 条：%s"
                     % (len(accept_bad), str(accept_bad[0].get("title", ""))[:40]),
            source="rule"))
    return hits


# ---------------------------------------------------------------------------
# A 域：总体结论
# ---------------------------------------------------------------------------

def verdict_hits(*, has_block: bool, has_adv: bool = False,
                 substantive_manual: bool,
                 lineage: Dict[str, Any], chain_entries: Optional[List[Dict[str, Any]]] = None
                 ) -> List[NoteTypeHit]:
    hits: List[NoteTypeHit] = []
    ln = lineage or {}
    findings = ln.get("findings") or []

    # A2 不同意：原项目已交付已验收仍走续约/终止（金标准 886502/888141）
    def _delivered_and_accepted(msg: str) -> bool:
        msg = str(msg or "")
        if "交付" not in msg or "验收" not in msg:
            return False
        if "未验收" in msg or "未交付" in msg:  # 888166「已交付未验收」不算
            return False
        return ("已验收" in msg) or ("全部验收" in msg) or ("验收完成" in msg)

    delivered_accepted = any(_delivered_and_accepted(f.get("message", "")) for f in findings)
    nature = ln.get("nature") or ""
    if delivered_accepted and nature in ("renewal", "termination", "amendment"):
        oc = ln.get("original_contract_no") or "原合同"
        hits.append(NoteTypeHit(
            note_type="verdict_reject", domain="A", level=LEVEL_BLOCK,
            content_points=[
                "不同意：%s 对应签约项目已全部交付并验收，请说明本次续约/终止的必要性"
                % oc,
            ],
            evidence="lineage nature=%s 且原项目已交付已验收" % nature,
            source="rule"))

    # A3 跨部门意见引用（机会型，仅当审批链确有非评审/申请节点的实质意见）
    seen_depts = []
    for e in (chain_entries or []):
        node = str(e.get("node") or "")
        op = str(e.get("opinion") or "").strip()
        action = str(e.get("action") or "")
        if any(k in node for k in _REVIEW_NODES):
            continue
        if not op:
            continue
        if action in ("抄送",) or "来自iPhone" in op or op in ("同意", "同意。", "已登记"):
            continue
        if node not in seen_depts:
            seen_depts.append(node)
    for node in seen_depts:
        dept = node.replace("节点", "")
        # v1.20 G6：该节点意见若含图片证据 → 标注（人工截图常承载退回核心依据，
        # 892522/892523 实证；OCR 文本由编排层并入 remark 附件目录）
        _img = [e for e in chain_entries or []
                if str(e.get("node") or "") == node and e.get("opinion_images")]
        _img_note = "；该意见含 %d 张图片证据，请查看附件截图" % len(_img[0]["opinion_images"]) if _img else ""
        hits.append(NoteTypeHit(
            note_type="verdict_defer_other_dept", domain="A", level=LEVEL_ADV,
            content_points=["请参考%s审批建议修改%s" % (dept, _img_note)],
            evidence="审批链节点「%s」存在非空意见%s" % (node, _img_note),
            source="chain"))

    # A1 无异议：无 block、无实质待人工项、无抬升 verdict 的 finding
    # v1.23：仅 level=异常 抑制无异议（如终止 abnormal_report）；level=人工 全为
    # ONES 数据/识别缺口（original_license_date_missing 等），不抑制无异议。
    _NON_BLOCKING = {"renewal_gap", "amend_signed_chain", "adv_retroactive",
                     "renewal_continuous"}
    hard = [f for f in findings
            if f.get("level") == "异常" and f.get("kind") not in _NON_BLOCKING]
    has_defer = any(h.note_type == "verdict_defer_other_dept" for h in hits)
    if not has_block and not has_adv and not has_defer and not substantive_manual and not hard \
            and not any(h.note_type == "verdict_reject" for h in hits):
        hits.append(NoteTypeHit(
            note_type="verdict_no_objection", domain="A", level=LEVEL_PASS,
            content_points=["无异议"], evidence="无阻断项/无实质待人工项",
            source="rule"))
    return hits


# ---------------------------------------------------------------------------
# 汇总入口
# ---------------------------------------------------------------------------

def build_note_types(form: Any, body_fields: Dict[str, str], checks: List[Any],
                     *, clauses: Optional[Dict[str, Any]] = None,
                     risk_points: Optional[Dict[str, Any]] = None,
                     lineage: Optional[Dict[str, Any]] = None,
                     contract_text: str = "",
                     chain_entries: Optional[List[Dict[str, Any]]] = None
                     ) -> List[NoteTypeHit]:
    """聚合一期全部 note_type 命中。纯函数，便于单测。"""
    hits: List[NoteTypeHit] = []
    hits += tax_checks(form, body_fields, contract_text)
    hits += consistency_checks(form, body_fields)
    hits += acceptance_checks(clauses or {}, risk_points or {}, contract_text)

    # v1.23：仅「合同原文未提供」manual 抑制无异议（与 derive_verdict 待原文态对齐）；
    # 有原文的抽取漏检 manual（甲方邮箱/最终用户信息表未检索到）是系统核实缺口，
    # 不否决无异议（12-14 892521/892526/892554 误退推手）。
    substantive_manual = any(
        c.level == "manual" and "合同原文未提供" in c.message
        for c in checks)
    has_block = any(c.level == "block" for c in checks) or \
        any(h.level == LEVEL_BLOCK for h in hits)
    has_adv = any(h.level == LEVEL_ADV for h in hits)
    hits += verdict_hits(has_block=has_block, has_adv=has_adv,
                         substantive_manual=substantive_manual,
                         lineage=lineage or {},
                         chain_entries=chain_entries)
    return hits


# ---------------------------------------------------------------------------
# 审批链：从已捕获 raw xhrs 读前置节点意见（不触网）
# ---------------------------------------------------------------------------

def read_chain_entries_from_raw(raw_dir: Any, request_id: str) -> List[Dict[str, str]]:
    """从 ``raw/<rid>/xhrs.json`` 中的 getRequestLogList 响应解析审批条目。

    纯本地、只读；raw 缺失/无日志返回空列表（机会型输入，缺失不阻断）。
    返回 [{node, operator, action, opinion, date, time}]，opinion 已去标签。
    """
    try:
        from ..approval_log import normalize_opinion, extract_opinion_images
    except Exception:  # noqa: BLE001
        def normalize_opinion(x: Any) -> str:  # type: ignore
            import re as _re
            t = _re.sub(r"<[^>]+>", "", str(x or ""))
            return _re.sub(r"\s+", " ", t).strip()
        def extract_opinion_images(x: Any) -> list:  # type: ignore
            return []

    path = Path(raw_dir) / str(request_id) / "xhrs.json"
    if not path.exists():
        return []
    try:
        xhrs = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []
    entries: List[Dict[str, str]] = []
    items = xhrs if isinstance(xhrs, list) else []
    for it in items:
        if not isinstance(it, dict) or "getRequestLogList" not in str(it.get("url", "")):
            continue
        body = it.get("body")
        try:
            payload = json.loads(body) if isinstance(body, str) else body
        except Exception:  # noqa: BLE001
            continue
        for row in (payload or {}).get("loglist") or []:
            imgs = extract_opinion_images(row.get("log_remarkHtml"))
            entries.append({
                "node": str(row.get("log_nodename") or ""),
                "operator": str(row.get("displayname") or ""),
                "action": str(row.get("operationname") or ""),
                "opinion": normalize_opinion(row.get("log_remarkHtml")),
                "date": str(row.get("log_operatedate") or ""),
                "time": str(row.get("log_operatetime") or ""),
                "opinion_images": imgs,
            })
    return entries
