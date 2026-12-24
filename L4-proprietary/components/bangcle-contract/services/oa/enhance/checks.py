"""固定核查项（只读，纯函数 + 本地文件）— 757 单据审批前置检查。

分层（fail-closed）：
  L1 表单层：始终判定（数据源 = ``body.txt`` 渲染表单）。
    - contract_no_missing  合同编号缺失 → **warn（不阻断）**
      口径（Rex 2026-11-27）：合同编号于**合同归档时生成**，OA 销售合同
      审核流程中该字段默认为空属正常态，不得作为退回理由。
    - service_period       服务期未明确起止 → warn
  L2 原文层：调用方提供合同原文（显式 ``--contract-file`` 或编排层自动从 OA
  表单附件下载，见 ``attachment.fetch_contract_text``）时判定，否则 ``manual``
  （**不伪造**）。
    - party_a_email        甲方官方邮箱留空 → block
    - end_user_table       最终用户信息表声明为附件但未随附 → block
    - version_desc         流程分项版本描述 vs 合同正文不一致 → warn

口径修正（Rex 2026-11-27 实测）：旧注释称「757 附件 REST 下载无权限」系
**会话过期误判**——未登录时 ``FileDownload`` 返回的是登录跳转 HTML（235B
``<script>...login</script>``），并非权限文案。会话有效时 ``loadlink`` 可
直接下载真实文档（886502 docx=PK/25339B；888194/888171/888166 doc=OLE2）。
因此 L2 **会**在编排层自动取原文后判定；仍拿不到时才 ``manual`` 转人工。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .oa_form import OrderForm

# ---- body.txt 字段标签（实测 886377 渲染表单）----
_LABELS = [
    "合同名称", "合同编号！", "合同编号", "合同甲方（浏览框）", "最终用户名称",
    "签约金额（元）", "合同起始日期", "合同终止日期", "服务开始日期", "服务结束日期",
    "销售合同概算名称", "合同模板类别", "合同开票税率", "业务模式", "销售类别",
    "申请人", "流程编号", "合同类型", "合同备注说明",
]
_LABEL_SET = set(_LABELS)


@dataclass
class CheckResult:
    """单条核查结果。"""

    check_id: str          # contract_no_missing / service_period / party_a_email / end_user_table / version_desc
    level: str             # block | warn | pass | manual
    message: str
    evidence: str = ""
    source: str = "form"   # form | contract_text | none

    def to_dict(self) -> Dict[str, Any]:
        return {
            "check_id": self.check_id,
            "level": self.level,
            "message": self.message,
            "evidence": self.evidence,
            "source": self.source,
        }


def parse_body_fields(body_text: str) -> Dict[str, str]:
    """从 ``body.txt`` 渲染表单抽取「标签 → 值」扁平映射。

    规则：命中标签行后，取其后首个非空且非标签行作为值（实测 886377 结构）。
    """
    lines = [l.strip() for l in (body_text or "").splitlines()]
    out: Dict[str, str] = {}
    for i, line in enumerate(lines):
        if line in _LABEL_SET and line not in out:
            for j in range(i + 1, min(i + 4, len(lines))):
                nxt = lines[j]
                if nxt == "":
                    continue
                if nxt in _LABEL_SET:
                    break
                out[line] = nxt
                break
    return out


_CONTRACT_NO_RE = re.compile(r"(XSZS\d{8}\d+(?:[A-Z0-9-]*)?)")


def extract_contract_no(body_text: str, contract_name: str = "") -> tuple:
    """提取合同编号：表单字段优先，合同名称回退。

    返回 ``(值, 来源)``；来源 ∈ {form, contract_name, none}。

    背景（P3）：实测 887756 表单「合同编号！」为空，但合同名称含
    `20261106-01KP` 类编号 —— 仅凭表单判缺失会产生误报。回退命中须在
    evidence 注明来源（可审计）。
    """
    fields = parse_body_fields(body_text)
    v = (fields.get("合同编号！") or fields.get("合同编号") or "").strip()
    if v and v not in ("【空】", "-", "/"):
        return v, "form"
    name = (contract_name or "").strip()
    m = _CONTRACT_NO_RE.search(name or "")
    if not m:
        # 非 XSZS 前缀的松散编号（如「…-01KP-…」）也记录，但标来源为 name_loose
        m2 = re.search(r"(\d{8}-[A-Z0-9]{2,})", name or "")
        if m2:
            return m2.group(1), "contract_name_loose"
        return "", "none"
    return m.group(1), "contract_name"


_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_BANGGLE_DOMAIN = "@bangcle.com"


# ---- v1.7（890780 实证）补充协议检测 ----
# 独立于 lineage.classify_nature（避免 checks←→lineage 循环 import）；
# 口径与之一致：合同名/正文含「补充协议」且带原合同 XSZS。
_AMEND_NAME_RE = re.compile(r"补充协议")
_AMEND_REASON_RE = re.compile(
    r"(重复下单|重复采购|下错单|误下单|表述不清|已付.{0,4}款|已开票|已付款|冲减|冲红|退[款货]|价差|调价)")
_ORIG_DATE_PLACEHOLDER = re.compile(r"20\d{0,2}年月日")  # 202年月日 / 20年月日 空白模板
_ORIG_NAME_BLANK = "《》"
_ORIG_NO_BLANK = re.compile(r"合同编号为[\s　]*[，,。]")


def _is_amendment(body_text: str, form: "OrderForm") -> bool:
    """补充协议判定：合同名/正文含「补充协议」且带原合同 XSZS（v1.7 890780）。"""
    name = getattr(form, "contract_name", "") or ""
    text = body_text or ""
    has_kw = bool(_AMEND_NAME_RE.search(name)) or ("补充协议" in text)
    has_xszs = bool(_CONTRACT_NO_RE.search(text)) or bool(_CONTRACT_NO_RE.search(name))
    return has_kw and has_xszs


def _manual(check_id: str, message: str, evidence: str = "") -> CheckResult:
    """转人工项。``evidence`` 必须如实反映当前数据源状态。

    注意（2026-11-27）：旧实现恒定写「未提供合同原文」，在自动下载附件后
    该文案与事实不符（有原文但未检索到条款）→ 会误导人工复核方向。
    """
    return CheckResult(check_id=check_id, level="manual", message=message,
                       evidence=evidence or "未提供合同原文", source="none")


def _party_a_email_windows(text: str) -> List[str]:
    """收集「向甲方…邮箱」相关上下文窗口（供甲方官方邮箱判定）。"""
    wins: List[str] = []
    for m in re.finditer(r"向甲方", text):
        wins.append(text[m.start(): m.start() + 160])
    for m in re.finditer(r"甲方[^。\n]{0,50}?邮箱（官方邮箱）", text):
        wins.append(text[max(0, m.start() - 120): m.end() + 40])
    return wins


def _external_emails(window: str) -> List[str]:
    """窗口内的非乙方域名邮箱（甲方官方邮箱）。"""
    return [e for e in _EMAIL_RE.findall(window)
            if not e.lower().endswith(_BANGGLE_DOMAIN)]


# ---- v1.25 H2：验收邮箱占位/裸域名归并 ----
_BARE_DOMAIN_RE = re.compile(r"@([a-zA-Z0-9][a-zA-Z0-9\-]*\.[a-zA-Z]{2,})")


def _bare_domains(window: str) -> List[str]:
    """窗口内**真前缀占位**的裸域名。

    仅认「@」前无邮箱前缀字符的形态（如「向甲方 @qiyuan-robot.com」），
    排除「zhangyu33@xiaomi.com」这类完整邮箱被正则误当裸域名。
    """
    out = []
    _LOCAL = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._%+-")
    for m in _BARE_DOMAIN_RE.finditer(window):
        i = m.start()
        # 回溯 @ 前的「邮箱本地部分」字符数：>0 属完整邮箱；=0 属前缀占位裸域名
        j = i - 1
        while j >= 0 and window[j] in _LOCAL:
            j -= 1
        if i - 1 - j >= 1:
            continue  # 完整邮箱本地部分
        out.append(m.group(1))
    return out


def _domain_of(email: str) -> str:
    return email.lower().split("@")[-1] if "@" in email else ""


def _full_emails_with_domain(text: str, domain: str) -> List[str]:
    """全文检索某域名的完整邮箱（前缀非空）。"""
    d = domain.lower()
    return [e for e in _EMAIL_RE.findall(text or "")
            if e.lower().endswith("@" + d)]

# ---- 2026-12-01 校准新增：专名一致性 / 技术服务验收 ----
_REGION_PREFIX = ("北京", "上海", "广东", "浙江", "江苏", "山东", "四川", "湖北",
                  "湖南", "河南", "河北", "福建", "安徽", "陕西", "天津", "重庆",
                  "深圳", "广州", "杭州", "苏州", "南京", "武汉", "成都", "中国")
_NAME_CORE_RE = re.compile(r"(科技|银行|集团|公司|研究院|保险|租赁|证券|信托|基金|控股)")


def _name_core(name: str) -> str:
    """公司/项目专名归一核：去空白、去地域前缀、截到首个组织词。"""
    n = re.sub(r"\s+", "", name or "")
    for r in _REGION_PREFIX:
        if n.startswith(r) and len(n) > len(r):
            n = n[len(r):]
            break
    m = _NAME_CORE_RE.search(n)
    if m:
        n = n[:m.end()]
    return n


def _extract_party_a(text: str) -> str:
    """合同甲方名称。

    兼容三种形态（实测 894564/894543）：
      ①「甲方： 上海网腾信息科技有限公司」（冒号后空格）
      ②「甲    方：上纬新材料科技股份有限公司」（甲方两字间空白，落款）
      ③「（盖章）甲方：…」
    公司名以地域/组织词收尾，取首段非空。
    """
    t = text or ""
    m = re.search(r"甲\s*方\s*[：:]\s*([^\n]{2,40})", t)
    if not m:
        return ""
    name = m.group(1).strip()
    # 截到组织词（公司/研究院/中心…）收尾，去掉后续无关
    core = _name_core(name)
    return core or name


def _lev1(a: str, b: str) -> bool:
    """等长单字符差异（欧数 vs 欧树）。"""
    if not a or not b or len(a) != len(b):
        return False
    return sum(1 for i in range(len(a)) if a[i] != b[i]) == 1


def _find_name_typo(text: str) -> Optional[Dict[str, Any]]:
    """检测合同内专名一字之差变体（多数派≥3、少数派≥1 才报，防误伤）。"""
    cands: List[str] = []
    for m in re.finditer(r"[【\[]([^】\]]{2,30})[】\]]", text or ""):
        cands.append(m.group(1))
    m_pa = re.search(r"甲方[：:]\s*([^\n]{2,40})", text or "")
    if m_pa:
        cands.append(m_pa.group(1).strip())
    m_eu = re.search(r"最终(?:客户|用户)[为是：:][^。；\n]{0,40}", text or "")
    if m_eu:
        cands.append(m_eu.group(0).split("为", 1)[-1].split("是", 1)[-1].strip())
    title = re.search(r"^\s*[《（(]?([^《（(\n]{4,40})[）》)]?\s*$", (text or "").split("\n")[0])
    cores = [(_name_core(c), c) for c in cands if _name_core(c)]
    core_map: Dict[str, int] = {}
    for core, _ in cores:
        core_map[core] = core_map.get(core, 0) + 1
    uniq = [c for c in core_map if len(c) >= 3]
    best = None
    for i in range(len(uniq)):
        for j in range(i + 1, len(uniq)):
            a, b = uniq[i], uniq[j]
            if _lev1(a, b):
                an, bn = core_map[a], core_map[b]
                major, minor = ((a, an), (b, bn)) if an >= bn else ((b, bn), (a, an))
                if major[1] >= 3 and minor[1] >= 1:
                    if best is None or major[1] > best[1]:
                        best = (major, minor)
    if not best:
        return None
    (ma, man, mi, minn) = best[0] + best[1]
    return {"major": ma, "major_n": man, "minor": mi, "minor_n": minn,
            "evidence": "%s（%d 次）vs %s（%d 次）" % (ma, man, mi, minn)}


_ACCEPTANCE_IMPLICIT_RE = re.compile(
    r"(\d+)\s*(?:工作日|日|天)\s*(?:后|内|之)?[^。\n]{0,30}?"
    r"(?:未|没有)\s*(?:反馈|回复|异议|提出|确认)[^。\n]{0,40}?(?:视为|视作|视同)")
_SERVICE_KEYWORDS = ("服务名称", "技术服务", "测评", "服务交付物", "服务内容",
                     "服务描述", "项目实施", "驻场", "咨询")


def run_fixed_checks(
    form: OrderForm,
    body_text: str,
    contract_text: Optional[str] = None,
    *,
    non_contract_kind: str = "",
) -> List[CheckResult]:
    """执行固定核查项（L1 表单 + L2 原文）。

    Args:
        form: 已解析的 OA 单据（R1/R2 输入同源）。
        body_text: ``oa_workflow_ones.py --capture`` 落盘的 ``body.txt``。
        contract_text: 合同原文全文（docx/txt）；``None`` 时 L2 三项转人工。

    Returns:
        5 条 ``CheckResult``（顺序固定）。
    """
    fields = parse_body_fields(body_text)
    results: List[CheckResult] = []

    # ---- L1-a 合同编号（表单优先，合同名回退；来源入 evidence）----
    contract_no, cn_source = extract_contract_no(
        body_text, getattr(form, "contract_name", "") or "")
    if contract_no:
        label = {"form": "表单", "contract_name": "合同名称回退",
                 "contract_name_loose": "合同名称（松散编号）"}.get(cn_source, cn_source)
        results.append(CheckResult(
            "contract_no_missing", "pass",
            "合同编号已明确（来源：%s）" % label,
            evidence="%s=%s（来源 %s）" % (
                "合同编号", contract_no, cn_source),
            source=cn_source))
    else:
        # Rex 2026-11-27：合同编号在合同归档时生成，OA 销售合同审核流程默认为空
        # → 提示级（warn），不阻断审批，也不作为「退回补充」依据。
        results.append(CheckResult(
            "contract_no_missing", "warn",
            "合同编号暂缺（归档时生成，非阻断项）",
            evidence="合同编号！=【空】且合同名称无编号；口径：归档环节生成，"
                     "OA 审核阶段允许为空（2026-11-27 Rex 规则）", source="none"))

    # ---- L1-b 服务期 ----
    start = (fields.get("服务开始日期") or fields.get("合同起始日期") or "").strip()
    end = (fields.get("服务结束日期") or fields.get("合同终止日期") or "").strip()
    if start and end and re.fullmatch(r"\d{4}-\d{2}-\d{2}", start) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", end):
        results.append(CheckResult(
            "service_period", "pass", "服务期已明确起止日期",
            evidence="%s ~ %s" % (start, end), source="form"))
    else:
        results.append(CheckResult(
            "service_period", "warn",
            "服务期未明确（仅「签订之日起 N 年」或起止缺失）",
            evidence="服务开始=%r 服务结束=%r" % (start, end), source="form"))

    # ---- L2 原文层 ----
    text = (contract_text or "").strip()
    amend = _is_amendment(body_text, form)
    if non_contract_kind:
        # v1.8：附件为续约确认函/客户邮件代合同 → 合同条款专属三项不适用（豁免，非缺失）
        _klabel = {"renewal_confirmation": "续约/顺延确认函",
                   "email_as_contract": "客户邮件/截图代合同"}.get(
                       non_contract_kind, "非合同附件")
        for cid, msg in (
            ("party_a_email", "%s：甲方授权邮箱条款不适用（非正式合同，豁免）" % _klabel),
            ("end_user_table", "%s：最终用户信息表条款不适用（非正式合同，豁免）" % _klabel),
            ("version_desc", "%s：版本描述一致性条款不适用（非正式合同，豁免）" % _klabel)):
            results.append(CheckResult(cid, "pass", msg,
                                       evidence="附件类型=%s" % non_contract_kind,
                                       source="attachment_kind"))
        return results
    if not text:
        if amend:
            # 补充协议：授权邮箱/最终用户信息表在原合同已签，豁免转人工
            results.append(CheckResult(
                "party_a_email", "pass",
                "补充协议：甲方授权邮箱沿用原合同（豁免完整合同校验）",
                evidence="合同性质=补充协议", source="contract_text"))
            results.append(CheckResult(
                "end_user_table", "pass",
                "补充协议：最终用户信息表沿用原合同（豁免完整合同校验）",
                evidence="合同性质=补充协议", source="contract_text"))
        else:
            results.append(_manual("party_a_email", "甲方官方邮箱——合同原文未提供，转人工"))
            results.append(_manual("end_user_table", "最终用户信息表——合同原文未提供，转人工"))
        results.append(_manual("version_desc", "版本描述一致性——合同原文未提供，转人工"))
        return results

    # L2-a 甲方官方邮箱（交付/验收条款）
    # 口径（2026-11-27 实测修正）：旧版只看「甲方指定授权…邮箱」单处，
    # 漏检了「向甲方 <外部邮箱> 邮箱（官方邮箱）」形态（888194/888171/888166
    # 均有真实甲方邮箱却报 manual）。现扫描全部相关窗口：
    #   · 存在非 @bangcle.com 邮箱 → 甲方官方邮箱已明确（pass）
    #   · 仅有乙方域名邮箱/占位符（"/"）→ 甲方官方邮箱未明确（block）
    #   · 全文无邮箱痕迹 → manual（不臆断）
    wins = _party_a_email_windows(text)
    ext = sorted({e for w in wins for e in _external_emails(w)})
    # v1.25 H2：裸域名归并——「@域名」占位 + 全文同域完整邮箱 → 合并前缀，判 warn
    bare = sorted({d for w in wins for d in _bare_domains(w)
                   if _domain_of("@" + d) != _BANGGLE_DOMAIN.lstrip("@")})
    merged = []   # (domain, [full emails])
    for d in bare:
        fulls = _full_emails_with_domain(text, d)
        if fulls:
            merged.append((d, sorted(set(fulls))))
    # v1.25 判定顺序（按「交付/验收条款实际指向的邮箱形态」优先）：
    #   ① 条款指向裸域名占位：
    #       全文无同域完整邮箱 → block；有同域完整邮箱 → warn（请补全前缀）
    #   ② 条款指向完整外部邮箱 → pass
    #   ③ 仅乙方域名/占位 → block
    _ext_nobare = [e for e in ext if _domain_of(e) not in bare]
    if bare and not merged and not _ext_nobare:
        d0 = bare[0]
        results.append(CheckResult(
            "party_a_email", "block",
            "合同交付/验收条款甲方邮箱仅为裸域名占位（@%s），全文无同域完整邮箱，"
            "无法作为验收回执通道" % d0,
            evidence="占位 @%s；全文未检索到该域完整邮箱" % d0,
            source="contract_text"))
    elif bare and merged and not _ext_nobare:
        d0, f0 = merged[0]
        results.append(CheckResult(
            "party_a_email", "warn",
            "验收条款甲方邮箱为占位形态（@%s），同合同另有同域邮箱 %s；请补全为完整邮箱"
            % (d0, "、".join(f0[:2])),
            evidence="占位 @%s + 同域完整 %s" % (d0, f0[0]),
            source="contract_text"))
    elif ext:
        # evidence 取命中邮箱的局部上下文（±窗口），避免拿无关句充证据
        e0 = ext[0]
        i = text.find(e0)
        ev = text[max(0, i - 80): i + 40].replace("\n", " ").strip()
        results.append(CheckResult(
            "party_a_email", "pass", "甲方官方邮箱已明确",
            evidence="%s → %s" % (ev[-60:], e0),
            source="contract_text"))
    elif wins:
        results.append(CheckResult(
            "party_a_email", "block",
            "合同交付/验收条款未见甲方官方邮箱（仅有乙方邮箱/占位符）",
            evidence=wins[0].replace("\n", " ")[:100], source="contract_text"))
    else:
        if amend:
            results.append(CheckResult(
                "party_a_email", "pass",
                "补充协议：甲方授权邮箱沿用原合同（豁免完整合同校验）",
                evidence="合同性质=补充协议，授权邮箱以原合同为准",
                source="contract_text"))
        else:
            results.append(_manual(
                "party_a_email", "未检索到甲方授权邮箱条款，转人工",
                evidence="已有合同原文，全文未检出「向甲方…邮箱」等授权邮箱条款"))

    # L2-b 最终用户信息表（11.6 声明为附件）
    # 2026-12-01 校准（F4）：旧版全文无「最终用户信息表」四字即转人工，
    # 对不涉及转售/不声明该附件的合同（如 889422/889421）过度转人工。
    # 新三态：声明且随附→pass；声明未随附→block；未声明时正文已载明
    # 最终客户/最终用户，或最终用户=合同甲方（自用无转售）→pass；其余→manual。
    if "最终用户信息表" in text:
        has_table_body = bool(re.search(r"最终用户信息表[\s\S]{0,400}?(序号|产品名称)", text))
        if has_table_body:
            results.append(CheckResult(
                "end_user_table", "pass", "最终用户信息表已随附",
                evidence="正文含最终用户信息表内容", source="contract_text"))
        else:
            results.append(CheckResult(
                "end_user_table", "block",
                "合同 11.6 声明附件「最终用户信息表」但未随附",
                evidence="11.6 本合同附件：最终用户信息表", source="contract_text"))
    else:
        m_eu = re.search(r"最终(?:客户|用户)[为是：:][^。；\n]{0,40}", text)
        if m_eu:
            results.append(CheckResult(
                "end_user_table", "pass", "未声明最终用户信息表，但正文已载明最终用户",
                evidence=m_eu.group(0).replace("\n", " ").strip(), source="contract_text"))
        else:
            eu = (getattr(form, "end_user", "") or "").strip()
            pa = _extract_party_a(text)
            if eu and pa and _name_core(eu) == _name_core(pa):
                results.append(CheckResult(
                    "end_user_table", "pass", "未声明最终用户信息表；最终用户=合同甲方（自用，无转售）",
                    evidence="form 最终用户 %s / 合同甲方 %s" % (eu, pa),
                    source="contract_text"))
            elif amend:
                results.append(CheckResult(
                    "end_user_table", "pass",
                    "补充协议：最终用户信息表沿用原合同（豁免完整合同校验）",
                    evidence="合同性质=补充协议，最终用户口径以原合同为准",
                    source="contract_text"))
            else:
                results.append(_manual(
                    "end_user_table", "未检索到最终用户信息表条款，转人工",
                    evidence="已有合同原文，全文未检出「最终用户信息表」表述且未载明最终用户"))


    # L2-c 版本描述一致性（流程分项标准服务内容 vs 合同正文）
    item_desc = " ".join(
        (getattr(i, "product_name", "") or "") for i in form.items
    )
    # 2026-12-01 校准（F3）：旧版把「许可增强版」误判为「许可版+增强版」冲突
    # （该词同时含两子串）；PLUS 也可能仅存在于 SKU 编码。现按档位一致性判定：
    #   流程分项为高档（增强版/PLUS/许可增强版）且正文含高档词 → 一致 pass；
    #   流程分项高档但正文只有低档（许可版/标准版）→ 冲突 warn。
    body_up = body_text.upper()
    b_hi = ("增强版" in body_text or "PLUS" in body_up
            or "许可增强版" in body_text)
    t_hi = ("增强版" in text or "许可增强版" in text)
    t_lo = ("许可版" in text or "标准版" in text)
    if b_hi and not t_hi and t_lo:
        results.append(CheckResult(
            "version_desc", "warn",
            "版本描述不一致（流程分项含「增强版/PLUS」，合同正文仅见「许可版/标准版」）",
            evidence="分项含增强档 vs 正文仅低档", source="contract_text"))
    else:
        results.append(CheckResult(
            "version_desc", "pass", "版本描述未见冲突",
            evidence="分项/正文版本档位一致（含复合词「许可增强版」不再自碰撞）",
            source="contract_text"))


    # L2-e v1.25 H5：验收时点 / 验收凭证形式（894589 人工关注点）
    # 人工（任立民）：「请明确验收时点，以及验收方式（如，是否提供签字+盖章版验收文件等）。」
    _acc_text = " ".join(
        text[m.start():m.start() + 400] for m in re.finditer(r"验收", text))
    _has_time = bool(re.search(
        r"(验收(?:时间|时点|期限)|验收合格(?:之日|之日起)|\d+\s*(?:个工作日|日|天)[^。\n]{0,12}验收"
        r"|验收[^。\n]{0,12}(?:完成|截止))", _acc_text))
    _has_voucher = bool(re.search(
        r"(签字[^。\n]{0,6}盖章|盖章[^。\n]{0,6}签字|验收(?:确认)?(?:单|书|报告|文件)"
        r"|验收确认单|签章)", _acc_text))
    if _has_time and _has_voucher:
        results.append(CheckResult(
            "acceptance_terms", "pass", "验收时点与验收凭证形式已明确",
            evidence="含验收时点 + 验收凭证形式表述", source="contract_text"))
    else:
        miss = []
        if not _has_time:
            miss.append("验收时点")
        if not _has_voucher:
            miss.append("验收凭证形式（签字+盖章验收文件）")
        results.append(CheckResult(
            "acceptance_terms", "warn",
            "未明确%s，请补充（对齐人工口径：明确验收时点及验收方式，如签字+盖章版验收文件）"
            % "、".join(miss),
            evidence="验收条款命中缺失维度：%s" % "、".join(miss),
            source="contract_text"))


    # L2-f v1.25 H1（2026-12-24 收口，29 单离线统计数据驱动，纯表单口径不依赖 .doc 抽取）：
    # 流程「合同甲方（浏览框）」填写口径正确性。
    # 实测分布（tmp/oa-pif/raw 29 单）：
    #   type=0 直签(15)：浏览框=最终用户 14/15 → 直签甲方即最终用户，应相同；
    #   type=1 直销客户商务公司(3) + type=2 代理商(11)：转售结构，浏览框应=中间商（≠最终用户），
    #                    14 单中仅 894564/892442 两单把浏览框填成最终用户（894564 即人工退回点）。
    pa_browse = (getattr(form, "contract_party_a_browse", "") or "").strip()
    pa_text = (getattr(form, "contract_party_a", "") or "").strip()
    end_user = (getattr(form, "end_user", "") or "").strip()
    party_type = str(getattr(form, "party_type", "") or "").strip()
    flow_pa = pa_browse or pa_text
    _RESELL_TYPES = {"1", "2"}  # 1=直销客户商务公司，2=代理商，均为转售
    if flow_pa and end_user:
        c_flow, c_end = _name_core(flow_pa), _name_core(end_user)
        same_as_end_user = bool(c_flow and c_end and c_flow == c_end)
        if party_type == "0":
            # 直签：流程甲方应=最终用户
            if same_as_end_user:
                results.append(CheckResult(
                    "party_a_consistency", "pass", "直签单流程甲方与最终用户一致",
                    evidence="甲方类型=直签；流程甲方=%s＝最终用户" % flow_pa,
                    source="form"))
            else:
                results.append(CheckResult(
                    "party_a_consistency", "warn",
                    "直签单流程甲方（浏览框）=「%s」，与最终用户「%s」不一致；"
                    "直签甲方通常即最终用户，请确认是否填错主体" % (flow_pa, end_user),
                    evidence="甲方类型=直签；流程甲方=%s / 最终用户=%s" % (flow_pa, end_user),
                    source="form"))
        elif party_type in _RESELL_TYPES:
            _type_label = "代理商" if party_type == "2" else "直销客户商务公司"
            if same_as_end_user:
                results.append(CheckResult(
                    "party_a_consistency", "warn",
                    "甲方类型=%s（转售），但流程甲方（浏览框）填成最终用户「%s」；"
                    "应填合同签约主体（%s/中间商），请确认后修改（开票/回款/验收主体须一致）"
                    % (_type_label, flow_pa, _type_label),
                    evidence="甲方类型=%s；流程甲方=%s＝最终用户（转售单应为签约中间商）"
                             % (_type_label, flow_pa),
                    source="form"))
            else:
                # 纯表单口径正常（中间商≠最终用户）；再与合同抽取甲方弱交叉，能抽到且三方都不同才提示
                contract_pa = _extract_party_a(text)
                c_contract = _name_core(contract_pa)
                if c_contract and c_contract not in (c_flow, c_end):
                    results.append(CheckResult(
                        "party_a_consistency", "warn",
                        "流程甲方（浏览框）=「%s」、最终用户=「%s」，合同正文签约甲方=「%s」"
                        "三者互不一致；请核对开票/回款/验收主体及授权链路"
                        % (flow_pa, end_user, contract_pa),
                        evidence="流程甲方=%s / 最终用户=%s / 合同甲方=%s"
                                 % (flow_pa, end_user, contract_pa),
                        source="form+contract_text"))
                else:
                    results.append(CheckResult(
                        "party_a_consistency", "pass",
                        "转售单流程甲方=签约中间商（≠最终用户），口径正常",
                        evidence="甲方类型=%s；流程甲方=%s / 最终用户=%s"
                                 % (_type_label, flow_pa, end_user),
                        source="form"))
        else:
            # 甲方类型缺失/未知：不臆测，转人工
            results.append(CheckResult(
                "party_a_consistency", "manual",
                "甲方类型缺失，无法判定流程甲方（浏览框）=「%s」相对最终用户「%s」的填写口径（转人工）"
                % (flow_pa, end_user),
                evidence="流程甲方=%s / 最终用户=%s / 甲方类型=空" % (flow_pa, end_user),
                source="form"))

    # L2-c2 流程分项 vs 合同标的服务名一致性（v1.7，G4：Rex 2026-12-04 890793 实批
    # 「如下服务未在概算/流程中，请补充」）。流程分项产品名（如「合规评估服务」）
    # 与合同正文标的服务名（如「小程序隐私合规检测」）无共同关键词 → 提示。
    # 仅 warn 不阻断（可能是口径差异而非真缺失，人工确认）；已存在共同词则 pass。
    _item_names = " ".join((getattr(i, "product_name", "") or "") for i in form.items)
    _common = None
    for _it in set(re.split(r"[、,，;；\s]+", _item_names)):
        _it = (_it or "").strip()
        if len(_it) >= 4 and _it in (text or ""):
            _common = _it
            break
    if _common:
        results.append(CheckResult(
            "item_contract_coverage", "pass",
            "流程分项与合同标的一致（分项「%s」在合同正文可见）" % _common,
            evidence="分项名∈合同正文", source="contract_text"))
    elif text and _item_names.strip():
        results.append(CheckResult(
            "item_contract_coverage", "warn",
            "如下服务未在概算/流程中明确对应，请补充：流程分项「%s」在合同正文未见直接表述；"
            "或合同标的服务与流程分项口径不一致（如合同「隐私合规检测」vs 分项「合规评估服务」），"
            "请确认服务范围与分项一一对应" % _item_names[:40],
            evidence="分项=%s vs 合同正文首部=%s" % (
                _item_names[:40], re.sub(r"\s+", "", (text or "")[:60])),
            source="contract_text"))

    # ---- L2-amend 补充协议专属强校验（v1.7，Rex 2026-12-04 890780 实批）----
    # 补充协议豁免完整合同通用条款后，真正要卡的是这三项：
    #   ①协议正文甲方名称是否填全（OA 表单甲方 vs 协议落款）；
    #   ②原合同三要素（签订日期/名称/编号）是否回填——空白模板属未闭环；
    #   ③负向冲减价格是否有冲减事由 + 折扣/毛利/成本覆盖说明。
    # 均 warn 级（对齐 Rex 890780 放行事实：申请人已说明「重复下单、已付全款及开票」，
    # Rex 仅补项目关联备注即提交，未退回）；但必须作为提示进入备注。
    if amend:
        # ① 协议正文甲方名称：「甲方：」后同行无主体名即空白
        pa_form = (getattr(form, "contract_party_a", "") or "").strip()
        pa_blank = bool(re.search(r"甲方[：:]\s*[\r\n]", text)) or (
            pa_form and pa_form not in text and "甲方：【" in text)
        if pa_blank:
            results.append(CheckResult(
                "amend_party_a", "warn",
                "补充协议正文甲方名称空白（落款仅有占位/空行），请填写并核对与 OA 甲方"
                "%s一致" % ("「%s」" % pa_form if pa_form else ""),
                evidence="协议正文「甲方：」后无主体名；OA 表单甲方=%s" % (pa_form or "空"),
                source="contract_text"))
        else:
            results.append(CheckResult(
                "amend_party_a", "pass", "补充协议甲方名称已明确",
                evidence="正文甲方已填", source="contract_text"))

        # ② 原合同三要素：日期占位/名称《》空白/编号空白
        miss_refs = []
        if _ORIG_DATE_PLACEHOLDER.search(text) or re.search(r"于\s*20\d{0,2}年\s*月\s*日", text):
            miss_refs.append("签订日期")
        if _ORIG_NAME_BLANK in text:
            miss_refs.append("原合同名称")
        if _ORIG_NO_BLANK.search(text) or re.search(r"编号为\s*[，,。]", text):
            miss_refs.append("原合同编号")
        orig_no = ""
        m_orig = _CONTRACT_NO_RE.search(body_text or "")
        if m_orig:
            orig_no = m_orig.group(1)
        if miss_refs:
            results.append(CheckResult(
                "amend_original_ref", "warn",
                "补充协议「鉴于」条款原合同要素未回填：%s%s；请补全以锁定所变更的原合同"
                % ("、".join(miss_refs),
                   "（OA 原销售合同编号=%s）" % orig_no if orig_no else ""),
                evidence="正文空白模板：%s" % "、".join(miss_refs),
                source="contract_text"))
        else:
            results.append(CheckResult(
                "amend_original_ref", "pass", "原合同签订日期/名称/编号已回填",
                evidence="鉴于条款要素齐全", source="contract_text"))

        # ③ 负向冲减价格闭环
        neg = [i for i in getattr(form, "items", [])
               if i.amount is not None and i.amount < 0]
        if neg:
            neg_sum = sum(i.amount for i in neg)
            reason = _AMEND_REASON_RE.search(body_text or "")
            if reason:
                results.append(CheckResult(
                    "amend_negative_price", "pass",
                    "负向冲减金额 %s 元已有冲减事由（命中「%s」）；仍请确认折扣/毛利/成本覆盖闭环"
                    % (neg_sum, reason.group(0)),
                    evidence="分项负价 %s；body 含冲减事由「%s」" % (neg_sum, reason.group(0)),
                    source="form"))
            else:
                results.append(CheckResult(
                    "amend_negative_price", "warn",
                    "负向冲减金额 %s 元未见冲减事由/折扣·毛利·成本覆盖说明，请补充"
                    "（如重复下单、调价、退款等业务原因 + 已付款/开票处理）" % neg_sum,
                    evidence="分项负价 %s，body 未检出冲减事由关键词" % neg_sum,
                    source="form"))

    # L2-d 合同内专名一致性（错别字）——2026-12-01 新增（N1，人工批注「请修改错别字」）
    typo = _find_name_typo(text)
    if typo:
        results.append(CheckResult(
            "name_consistency", "block",
            "合同内专名疑似错别字：「%s」出现 %d 次 vs「%s」出现 %d 次（多数派≥3，建议确认更正）"
            % (typo["major"], typo["major_n"], typo["minor"], typo["minor_n"]),
            evidence=typo["evidence"], source="contract_text"))

    # L2-e 技术服务验收方式（默示验收）——2026-12-01 新增（N2，人工批注「请明确技术服务验收方式」）
    m_acc = _ACCEPTANCE_IMPLICIT_RE.search(text)
    has_service = any(k in text for k in _SERVICE_KEYWORDS)
    if m_acc and has_service:
        results.append(CheckResult(
            "service_acceptance", "block",
            "技术服务验收方式未明确：默认『%s日未反馈/未异议即视为交付完成』，"
            "需明确客户确认验收（外部验收应取得客户确认，邮件需双方公司邮箱并抄送证据邮箱/纸质签字盖章）"
            % m_acc.group(1),
            evidence=m_acc.group(0)[:120], source="contract_text"))


    # L2-f 公有云交付形态（v1.7，G1：Rex 2026-12-04 890790 实批
    # 「公有云软件交付，不涉及安装部署，请按照我司标准合同模版条款编写」）
    # 信号：body/合同全文含「公有云软件/公有云版/公有云增强版」，且无私有化部署/驻场信号。
    _PUBLIC_CLOUD_HINTS = ("公有云软件", "公有云版", "公有云增强版", "公有云")
    _PRIVATE_DEPLOY_HINTS = ("私有化", "驻场", "本地部署", "机房部署", "私有云")
    text_all = (body_text or "") + " " + (contract_text or "")
    if any(h in text_all for h in _PUBLIC_CLOUD_HINTS) and             not any(h in text_all for h in _PRIVATE_DEPLOY_HINTS):
        results.append(CheckResult(
            "public_cloud_delivery", "warn",
            "公有云软件交付，不涉及安装部署，请按照我司标准合同模板条款编写",
            evidence="body/合同含公有云交付信号（%s），未含私有化/驻场信号"
                     % "、".join(h for h in _PUBLIC_CLOUD_HINTS if h in text_all),
            source="body/contract_text"))

    # ---- v1.18 G5：空白占位符 / 附件援引链 / 验收签字人身份（892522 人工退回 3 点）----
    # 全部基于 contract_text 正文，warn 级，不阻断；附件可得的单据由编排层在
    # fetch_contract_text 时并入附件文本后重查，此处不伪造「附件已随附」。
    if text:
        for _check in (_check_placeholder_blanks, _check_attachment_reference_gap,
                       _check_acceptance_signer_identity,
                       _check_acceptance_email_reachability):
            r = _check(text)
            if r:
                results.append(r)
    return results


# ======================================================================
# v1.18 G5：空白占位符 / 附件援引链 / 验收签字人身份（892522 京东人工退回 3 点）
# ======================================================================
# 被正文援引为权利义务依据的关键字段（采购单/报价单/验收单常见空白项）
_KEY_FIELD_HINTS = (
    "产品使用期限", "产品免费质保期", "免费质保期", "质保期", "使用期限",
    "验收标准", "验收方式", "产品数量", "数量", "含税总价", "总价", "金额",
    "交付时间", "服务期限", "有效期", "技术规格", "单价",
)
# 空白占位形态（全角/半角）
_PLACEHOLDER_RE = re.compile(
    r"【\s*】|【[＿_]{1,6}】|（\s*）|(\s*)\[\]|＿{3,}|_{3,}|××{2,}|XXX+")
# 「字段名：」后同行无内容（空值单元格）
_FIELD_EMPTY_VALUE_RE = re.compile(
    r"(产品使用期限|免费质保期|质保期|使用期限|验收标准|验收方式|产品数量|含税总价|"
    r"总价|单价|技术规格)\s*[：:]\s*[\r\n]")
# 验收条款：验收单/确认单/签收 + 签字/盖章
_ACCEPT_SIGN_RE = re.compile(
    r"(验收确认单|验收单|验收报告|验收文件|签收[单据]?|确认单)[^。；\n]{0,40}"
    r"(签字|签章|盖章)")
# 签字人身份识别信息（职务/授权）
_SIGNER_IDENTITY_RE = re.compile(
    r"(项目负责人|项目经理|经办人|授权代表|法定代表人|部门负责人|技术负责人|"
    r"负责人|签字人[职务为是：:]|经甲方[^。；\n]{0,20}(授权|委派))")
# 附件援引（以附件为准 / 详见附件 / 见附件）
_ATTACH_REF_RE = re.compile(
    r"(以附件|详见附件|见附件|以附件为准|见《?附件)[《《]?([^》】\s，。；、]{2,20})[》》]?")
_ATTACH_KEY_KIND = ("采购单", "验收单", "清单", "报价单", "技术规格", "订单", "明细")


def _check_placeholder_blanks(text: str) -> Optional[CheckResult]:
    """G5-a：正文空白占位符扫描（892522 采购单模板形态）。"""
    if not text:
        return None
    hits = []
    for m in _PLACEHOLDER_RE.finditer(text):
        frag = text[max(0, m.start() - 18): m.end() + 6].replace("\n", " ")
        hits.append(frag.strip())
    # 空值单元格（「字段：」后同行无内容）
    for m in _FIELD_EMPTY_VALUE_RE.finditer(text):
        frag = m.group(0).replace("\n", " ").strip()
        hits.append(frag)
    if not hits:
        return None
    # 分档：命中的字段名是否属于「权利义务依据关键字段」
    key_hits = [h for h in hits if any(k in h for k in _KEY_FIELD_HINTS)]
    if key_hits:
        return CheckResult(
            "placeholder_blanks", "warn",
            "合同/附件正文存在空白占位符，且涉及权利义务关键字段：%s；"
            "请逐项填实（此类字段常被正文援引为确定依据，空白将导致条款不可执行）"
            % "；".join(key_hits[:5]),
            evidence="占位上下文：%s" % " | ".join(key_hits[:5]),
            source="contract_text")
    # 纯格式性占位：仅提示（不阻断）
    return CheckResult(
        "placeholder_blanks", "warn",
        "合同正文存在空白占位符（%d 处）：%s；请确认是否遗漏待填项"
        % (len(hits), "；".join(hits[:4])),
        evidence="占位上下文：%s" % " | ".join(hits[:4]),
        source="contract_text")


def _check_attachment_reference_gap(text: str) -> Optional[CheckResult]:
    """G5-b：正文援引附件（以附件为准）→ 关键字段是否落值校验。

    892522 形态：正文 5.6「质保期的具体时间以附件《采购单》为准」+ 采购单模板
    `【】` 空白 → 援引链断裂。附件未下载时如实提示，不伪造「已随附」。
    """
    if not text:
        return None
    refs = []
    for m in _ATTACH_REF_RE.finditer(text):
        name = m.group(2).strip("《》 ")
        if any(k in name for k in _ATTACH_KEY_KIND):
            # 取该附件名后 200 字窗口，检查是否内嵌关键字段值
            win = text[m.end(): m.end() + 200]
            has_field = any(k in win for k in _KEY_FIELD_HINTS)
            has_blank = bool(_PLACEHOLDER_RE.search(win)) or \
                bool(_FIELD_EMPTY_VALUE_RE.search(win))
            refs.append({"name": name, "has_field": has_field,
                         "has_blank": has_blank,
                         "ctx": text[max(0, m.start() - 20): m.end() + 10]
                         .replace("\n", " ").strip()})
    if not refs:
        return None
    key_refs = [r for r in refs if r["has_field"]]
    if key_refs and all(r["has_blank"] for r in key_refs):
        return CheckResult(
            "attachment_reference_gap", "warn",
            "正文援引附件《%s》作为权利义务依据，但该附件对应关键字段（质保期/使用期限/"
            "验收标准/数量/总价等）为空白占位，条款不可执行；请填实后再提交"
            % "、".join(r["name"] for r in key_refs),
            evidence="援引上下文：%s；空白字段见占位扫描" % key_refs[0]["ctx"],
            source="contract_text")
    if key_refs:
        # 附件关键字段已在正文窗口内落值且无空白 → 援引链完整，pass
        return CheckResult(
            "attachment_reference_gap", "pass",
            "正文援引附件《%s》，关键字段已落值无空白，援引链完整"
            % "、".join(r["name"] for r in key_refs),
            evidence="援引上下文：%s" % key_refs[0]["ctx"], source="contract_text")
    # 附件被援引但正文未内嵌关键字段 → 提示（附件可能单独随附）
    return CheckResult(
        "attachment_reference_gap", "warn",
        "正文援引附件《%s》为准，但正文未见其关键字段落值（数量/总价/质保期/验收标准/"
        "验收方式）；若附件未随附或仍为模板空白，请补充完整后提交"
        % "、".join(r["name"] for r in refs),
        evidence="援引上下文：%s" % " | ".join(r["ctx"] for r in refs[:3]),
        source="contract_text")


def _check_acceptance_signer_identity(text: str) -> Optional[CheckResult]:
    """G5-c：验收签字人身份识别信息（892522 4.4「甲方签收验收确认单，经甲方签字后生效」）。"""
    if not text:
        return None
    m = _ACCEPT_SIGN_RE.search(text)
    if not m:
        return None
    # 该验收条款窗口内是否已明确签字人职务/授权
    win = text[m.start(): m.end() + 80]
    if _SIGNER_IDENTITY_RE.search(win):
        return CheckResult(
            "acceptance_signer_identity", "pass",
            "验收签字人身份识别信息已明确（职务/授权）",
            evidence=win[:120].replace("\n", " ").strip(), source="contract_text")
    return CheckResult(
        "acceptance_signer_identity", "warn",
        "验收签字人身份识别信息缺失：验收条款仅写「甲方签字/盖章」，未明确签字人职务/"
        "授权（如项目负责人/经办人/授权代表）；请明确由谁签收验收确认单，避免验收环节"
        "权责不清（892522 人工退回点 1）",
        evidence=m.group(0)[:120].replace("\n", " ").strip(), source="contract_text")


# ======================================================================
# v1.21 G1：验收邮箱核查（域结构校验 + 业务确认提示位，零对外网络）
# ======================================================================
# 892523 实证（任立民 14:07「请确认甲方官方邮箱是否可回复验收邮件？」）：
# L2-a 只校验「存在甲方外部邮箱」（pass），不核查该邮箱能否作为验收回执
# 通道。本检查只做本地域结构校验 + 业务确认提示位，**不做 MX/DNS/邮件探测**
# （可达性本质是业务确认事项，程序探测引入误判与隐私外泄风险）。
_PUBLIC_MAIL_DOMAINS = (
    "gmail.com", "qq.com", "163.com", "126.com", "outlook.com", "hotmail.com",
    "foxmail.com", "sina.com", "sohu.com", "139.com", "189.cn", "yahoo.com",
    "icloud.com", "live.com", "msn.com",
)
# 验收条款形态：「邮件反馈确认收到即为验收」/「发送验收确认信息」
_ACCEPT_BY_EMAIL_RE = re.compile(
    r"(邮件反馈确认收到即为验收|发送验收确认信息|邮件[^。\n]{0,20}验收|验收[^。\n]{0,20}邮件)")


def _check_acceptance_email_reachability(text: str) -> Optional[CheckResult]:
    """验收邮箱核查：域结构校验 + 业务确认提示位（v1.21 G1，892523）。"""
    if not text:
        return None
    wins = _party_a_email_windows(text)
    if not wins:
        return None
    ext = sorted({e for w in wins for e in _external_emails(w)})
    if not ext:
        return None
    # 是否验收条款（邮件反馈确认收到即为验收）
    is_accept = bool(_ACCEPT_BY_EMAIL_RE.search(text))
    if not is_accept:
        return None
    pub = [e for e in ext if e.lower().split("@")[-1] in _PUBLIC_MAIL_DOMAINS]
    msgs = []
    if pub:
        msgs.append("验收回执邮箱 %s 为公共免费邮箱域，无法确认其可作验收通道"
                    % "、".join(pub[:3]))
    # 企业域：提示业务确认（可达性需业务侧确认，不自动下结论）
    ent = [e for e in ext if e not in pub]
    if ent:
        msgs.append("验收回执邮箱 %s 域归属与可达性请业务确认"
                    "（合同仅以邮件反馈作为验收依据，域失效/拒收将导致验收无法闭环）"
                    % "、".join(ent[:3]))
    if not msgs:
        return None
    return CheckResult(
        "acceptance_email_reachability", "warn",
        "；".join(msgs),
        evidence="验收条款邮箱：%s（上下文：%s）"
                 % ("、".join(ext[:4]), wins[0].replace("\n", " ")[:80]),
        source="contract_text")
