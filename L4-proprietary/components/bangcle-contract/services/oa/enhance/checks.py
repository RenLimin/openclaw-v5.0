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
    """合同甲方名称（甲方：X 行首提取）。"""
    m = re.search(r"甲方[：:]\s*([^\n]{2,40})", text or "")
    return m.group(1).strip() if m else ""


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
    if not text:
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
    if ext:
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
    return results
