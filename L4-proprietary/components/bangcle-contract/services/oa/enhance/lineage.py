"""R4 — 合同性质驱动的关联履约追溯（只读）。

背景（Rex 2026-12-02 黄金标注，见 DESIGN-DETAIL-contract-lineage-r4-v1.0）：
R1/R2/R3/R1b 覆盖的是「本单产品/条款/同名历史交付」，但审批人真实关注点是
「这份合同是什么性质（终止/续约/框架补充/新签）→ 要追溯哪份原合同、哪个原项目」。
本模块据 OA 单据结构化信号分类合同性质，再沿 **原合同编号 XSZS → ONES 原项目**
追溯授权/维保区间、异常报备、跨代理商同名风险。

数据源：ONES 实时（GraphQL，浏览器自动化 CDP），复用 ones_client。
**fail-closed**：ONES 失败或关键字段缺失 → verdict=未知/转人工，绝不伪造日期或项目。
不重复财务批注（标准价/折扣/毛利由 OA 既有系统挂）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from . import ones_client
from . import product_family
from .checks import parse_body_fields
from .oa_form import OrderForm

# ---- 合同性质 ----
NATURE_NEW = "new"                    # 新签
NATURE_RENEWAL = "renewal"            # 续约/续签
NATURE_TERMINATION = "termination"    # 终止协议
NATURE_FRAMEWORK_AMEND = "framework_amendment"  # 框架补充协议
NATURE_AMEND = "amendment"                  # 补充协议（对既有销售合同的增购/变更，v1.7）

NATURE_LABEL = {
    NATURE_NEW: "新签",
    NATURE_RENEWAL: "续约/续签",
    NATURE_TERMINATION: "终止协议",
    NATURE_FRAMEWORK_AMEND: "框架补充协议",
    NATURE_AMEND: "补充协议",
}

_XSZS_RE = re.compile(r"XSZS\d{10,}")
_ISO_DATE_RE = re.compile(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})")

# 异常报备 / 未验收态（终止追溯专用，口径对齐 history_delivery）
_ABNORMAL_STATES = {
    "交付处置中", "交付异常", "应验未验", "验收异常", "应结未结",
    "实施未开始", "未开始",
}
_ABNORMAL_NAME_HINT = ("异常报备",)


class LineageError(RuntimeError):
    """R4 追溯失败（显式报错，不静默伪造）。"""


@dataclass
class LineageFinding:
    level: str          # 异常 / 关注 / 人工 / 提示
    kind: str           # renewal_gap / abnormal_report / service_period / framework_consistency / cross_agent / ...
    message: str
    evidence: str = ""  # 可审计证据（SSXM/任务号/日期来源）

    def to_dict(self) -> Dict[str, Any]:
        return {"level": self.level, "kind": self.kind,
                "message": self.message, "evidence": self.evidence}


@dataclass
class LineageResult:
    nature: str = NATURE_NEW
    nature_label: str = NATURE_LABEL[NATURE_NEW]
    original_contract_no: str = ""
    findings: List[LineageFinding] = field(default_factory=list)
    related_projects: List[Dict[str, Any]] = field(default_factory=list)
    verdict: str = "未知"
    queried_at: str = ""
    missing: List[str] = field(default_factory=list)
    data_source: str = "ONES 实时（GraphQL，浏览器自动化 CDP：原合同 XSZS→原项目追溯）"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "nature": self.nature,
            "nature_label": self.nature_label,
            "original_contract_no": self.original_contract_no,
            "findings": [f.to_dict() for f in self.findings],
            "related_projects": list(self.related_projects),
            "verdict": self.verdict,
            "queried_at": self.queried_at,
            "missing": list(self.missing),
            "data_source": self.data_source,
        }


# ---------- 性质分类 ----------

def classify_nature(body_text: str, form: Optional[OrderForm] = None,
                    *, current_contract_no: str = "") -> Dict[str, str]:
    """分类合同性质并抽原合同编号。

    优先级（结构化句 > 合同名 > 关键词），返回
    ``{"nature", "original_contract_no"}``。
    纯本地解析（body/合同名），不触网。
    """
    raw_text = body_text or ""
    name = (form.contract_name if form else "") or ""
    # v1.9（890928 实证）：明细表产品行有「服务类型目录下拉」，选项含「产品续签/服务续签」
    # （selectvalue 3，与产品型号 SP-xxx 并列），那是产品分类标签、非合同性质叙述；
    # 真续约在主表必有「老客户续约/续约」或条款「续保」等真凭证。匹配性质词前先剥离该目录标签。
    text = raw_text.replace("产品续签", "").replace("服务续签", "")
    # field10441 风格句子「该流程为合同编号XSZS…合同的终止协议」在 body 渲染版同样出现
    nature = NATURE_NEW
    original = ""

    # 1) 终止协议（最强信号：分类句或合同名）
    if ("终止协议" in text) or ("终止协议" in name):
        nature = NATURE_TERMINATION
    # 2) 补充协议（v1.7：合同名/正文含「补充协议」且带原合同 XSZS）。
    #    890780 实证：合同名「岚图-安全加固-2026补充协议」，正文「原合同…的补充协议」。
    #    区别于框架补充（框架=对框架合同，补充=对具体销售合同的增购/变更）。
    elif (("补充协议" in name) or ("补充协议" in text)) and (
            _XSZS_RE.search(text) or _XSZS_RE.search(name)):
        nature = NATURE_AMEND
    # 3) 框架补充协议（合同名/正文同时含「框架」与「补充」）
    elif (("框架" in name and ("补充" in name))
          or ("框架协议的补充" in text) or ("框架合同" in text and "补充合同" in text)):
        nature = NATURE_FRAMEWORK_AMEND
    # 3) 续约/续签
    elif any(k in text for k in ("老客户续约", "续保", "续约", "续签")) or \
            any(k in name for k in ("续约", "续签", "2027", "2026")) and ("续" in text):
        # 末项保守：仅当正文确有「续」才按年份推断，避免新签 2027 合同误判。
        # 「续保」为强续约叙述词（890821 实证：明细标签剥离后，续保附件/条款是唯一真凭证）；
        # 明细产品目录标签「产品续签」已在上方剥离，不再计入。
        if any(k in text for k in ("老客户续约", "续保", "续约", "续签")):
            nature = NATURE_RENEWAL

    # 原合同编号：终止分类句中的 XSZS 最可信；否则取正文全部 XSZS 中「非本单」者
    xszs_in_text = _XSZS_RE.findall(text)
    if current_contract_no:
        candidates = [x for x in dict.fromkeys(xszs_in_text)
                      if x != current_contract_no]
    else:
        candidates = list(dict.fromkeys(xszs_in_text))
    if candidates:
        original = candidates[0]
    return {"nature": nature, "original_contract_no": original}


# ---------- ONES 原项目追溯 ----------

def _projects_by_contract_no(contract_no: str) -> List[Dict[str, Any]]:
    """原合同 XSZS → ONES 任务 → 去重项目（含 uuid/name/code/tasks）。

    实测：search_obligations(XSZS) 命中的任务名常为
    「【异常报备】代理商-XSZS」「【交付】代理商-XSZS」，project 字段带项目归属。
    """
    hits = ones_client.search_obligations(contract_no)
    by_code: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for t in hits or []:
        proj = t.get("project") or {}
        pname = str(proj.get("name") or "")
        code = ones_client.code_of(pname) or pname
        if not code:
            continue
        if code not in by_code:
            by_code[code] = {"code": code, "name": pname,
                             "uuid": str(proj.get("uuid") or "")}
            order.append(code)
    out: List[Dict[str, Any]] = []
    for code in order:
        info = by_code[code]
        uuid = info["uuid"]
        tasks = ones_client.project_tasks(uuid) if uuid else []
        period, evid = ones_client.license_period(tasks) if tasks else ("", "")
        out.append({
            "code": code, "name": info["name"], "uuid": uuid,
            "tasks": tasks, "license_period": period, "license_evidence": evid,
        })
    return out


def _iso_date(value: str) -> Optional[date]:
    m = _ISO_DATE_RE.search(value or "")
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


# ---------- 续约漏填原合同号：客户名反查候选原项目 ----------

# 名称反查需排除的占位噪音（v1.8：不再排除「提前实施」——890821 实证真实追认
# 对象 SSXM-2025-0714-1971 正是提前实施项目，硬排除会使其永不可达，与 G2 追认矛盾）。
# POC=售前试用占位；售前=内部项目。
_NAME_FALLBACK_EXCLUDE = ("POC", "售前")
_ADVANCE_TAG = "提前实施"   # 提前实施＝签约前预装，v1.8 起作「追认候选」单列而非排除
# 合同名通用词（剔出后剩下的才是有区分度的产品关键词）
_CONTRACT_GENERIC_WORDS = ("合同", "协议", "产品", "服务", "销售", "有限", "公司",
                          "股份", "年", "的", "及", "与", "项目")


def _contract_keyword(contract_name: str, end_user: str, customer: str) -> str:
    """从合同名剔客户名/通用词，留产品关键词（如「智马达加固合同」→「加固」）。"""
    kw = contract_name or ""
    for c in (customer, end_user):
        bare = re.sub(r"[（(].*?[）)]", "", c or "").strip()
        for token in {c or "", bare, bare[:4], bare[:3], bare[:2]}:
            if token and len(token) >= 2:
                kw = kw.replace(token, "")
    for g in _CONTRACT_GENERIC_WORDS:
        kw = kw.replace(g, "")
    return re.sub(r"[\s（）()【】\-—_]", "", kw).strip()


# 短锚点恰停在行政区划边界（省/市/区/县/旗/盟/州）即为纯地名泛锚点：
# 如「四川省总工会」前3字=「四川省」会跨客户误召回「四川省医疗保障局」（890928 实证），
# 「深圳市…」前3字=「深圳市」同理。全称锚点精确、不受此限。
_RE_PURE_REGION_TAIL = re.compile(r"[省市区县旗盟州]$")


def _end_user_anchors(end_user: str, customer: str = "") -> List[str]:
    """最终用户硬锚点（去括号全称 + 前 4/3 字短锚点）。代理商名不进锚点。

    v1.9：短锚点若退化为纯行政区划名（尾字为省/市/区/县…）则剔除，防止跨省/市
    同地名的不同法人客户被误召回；保留含主体字的短锚点（如「四川省总」「深圳市元」）。
    """
    anchors: List[str] = []
    bare = re.sub(r"[（(].*?[）)]", "", end_user or "").strip()
    for token in (bare, bare[:4], bare[:3]):
        if not token or len(token) < 2 or token in anchors:
            continue
        # 仅对短锚点（非全称）做纯地名过滤
        if token != bare and _RE_PURE_REGION_TAIL.search(token):
            continue
        anchors.append(token)
    return anchors


def _project_level_by_end_user(end_user: str) -> List[Dict[str, str]]:
    """项目级检索（search_projects）：任务级 search_obligations 常漏（义务任务名不含
    客户全称）。890821 实证 search_projects('通商'/'宁波通商') 命中 1971。只读。"""
    out: List[Dict[str, str]] = []
    seen = set()
    for kw in _end_user_anchors(end_user):
        try:
            for p in ones_client.search_projects(kw) or []:
                uuid = str(p.get("uuid") or "")
                name = str(p.get("name") or "")
                if uuid and uuid not in seen:
                    seen.add(uuid)
                    out.append({"name": name, "uuid": uuid})
        except Exception:  # noqa: BLE001 - 单关键词失败不阻断
            continue
    return out


def _candidate_projects_by_name(end_user: str, customer: str,
                                contract_name: str) -> List[Dict[str, Any]]:
    """续约/续保单据漏填原合同号时反查 ONES 候选项目（只读，v1.8 重写）。

    v1.8 修正（890821 实证）：
      - **最终用户硬锚点**：仅项目名通过 end_user 锚点校验者入候选，渠道商
        （如合同名里的「华讯」）不作召回主键，杜绝翻到上海华讯自有 POC；
      - **项目级通道增补**：locate_projects_by_name（任务级）之外，并走
        search_projects(最终用户短词)（1971 由此命中）；
      - **提前实施不排除**：打 is_advance 标记，交主流程作追认候选；
      - 仅排除 POC/售前占位。**仅作候选**，调用方须标「需人工确认」。
    """
    from .ones_obigation import locate_projects_by_name
    anchors = _end_user_anchors(end_user, customer)
    # v1.17 G3：任务级强锚点——代理商提前实施项目（如 3238「广西塔易-提前实施」）
    # 项目名挂代理商、最终用户全称只出现在任务名/客户字段。仅通道 A 可用此放宽：
    # 全称（任意长度，精确）或去括号前 4 字；不接受 2/3 字短锚点，防跨客户误召回。
    bare_eu = re.sub(r"[（(].*?[）)]", "", end_user or "").strip()
    strong_anchors = [a for a in (bare_eu, bare_eu[:4]) if a and len(a) >= 4]
    if bare_eu and bare_eu not in strong_anchors:
        strong_anchors.insert(0, bare_eu)  # 全称即使 <4 字也保留（精确匹配）

    raw_proj: Dict[str, Dict[str, Any]] = {}

    def _consider(pname: str, uuid: str, task_anchor_text: str = "") -> None:
        uuid = str(uuid or "")
        pname = str(pname or "")
        if not uuid:
            return
        code = ones_client.code_of(pname) or pname
        if not code:
            return
        # 最终用户硬锚点：项目名命中锚点；或任务级强证据（命中任务名/客户字段含全称）
        proj_ok = (not anchors) or any(a in pname for a in anchors)
        task_ok = bool(task_anchor_text) and bool(strong_anchors) and any(
            a in task_anchor_text for a in strong_anchors)
        if not (proj_ok or task_ok):
            return
        if any(x in pname.upper() for x in _NAME_FALLBACK_EXCLUDE):
            return
        if code not in raw_proj:
            raw_proj[code] = {"code": code, "name": pname, "uuid": uuid}

    # 通道 A：任务级名称检索（义务/客户信息任务定位项目）
    try:
        for t in locate_projects_by_name(end_user, customer) or []:
            proj = t.get("project") or {}
            # v1.17：任务名 + 任务客户字段作为最终用户归属的任务级强锚点证据
            gv = t.get("_Gvi8gt9w")
            gv_val = gv.get("value", "") if isinstance(gv, dict) else ""
            task_text = " ".join(str(x or "") for x in
                                 (t.get("name"), t.get("_RnWqUALs"), gv_val))
            _consider(proj.get("name"), proj.get("uuid"), task_text)
    except Exception:  # noqa: BLE001
        pass
    # 通道 B：项目级检索（最终用户短词，890821 命中 1971 的关键通道）
    # v1.17：通道 B 无任务证据，仍只认项目名锚点，零放宽。
    for p in _project_level_by_end_user(end_user):
        _consider(p["name"], p["uuid"])

    out: List[Dict[str, Any]] = []
    for code in sorted(raw_proj):  # 确定性顺序
        info = raw_proj[code]
        try:
            ptasks = ones_client.project_tasks(info["uuid"])
            period, evid = ones_client.license_period(ptasks)
            status = ones_client.project_status(info["uuid"])
        except Exception:  # noqa: BLE001 - 单项目失败跳过
            continue
        cnoses = sorted(set(re.findall(r"XSZS[0-9A-Za-z]+",
                                       " ".join(str(x.get("name") or "") for x in ptasks))))
        out.append({"code": code, "name": info["name"], "uuid": info["uuid"],
                    "tasks": ptasks, "license_period": period,
                    "license_evidence": evid, "contract_nos": cnoses,
                    "is_advance": _ADVANCE_TAG in info["name"],
                    "status": status or ""})
    return out

def _agent_resale_checks(result: LineageResult, *, end_user: str,
                         customer: str, contract_name: str,
                         party_type: str = "",
                         contract_text_party_a: str = "") -> bool:
    """代理商转售两级核查（v1.8 起；v1.9 增结构化信号）。

    识别代理转售（合同以渠道商名义签订、最终用户为第三方）：
      · **v1.9 权威信号**：OA maindata field27999（甲方类型 jflx）party_type=="2"
        即代理商——即使附件文件名按最终用户命名（890839「元鼎智能…合同」、890910
        「华闻合同」）也必须判转售，不再被文件名启发短路。
      · **v1.8 回退启发**：party_type 缺失的旧单，按合同名/甲方是否含最终用户品牌推断。
    输出两条只读提示：① 明确最终用户↔代理商已签相关合同；② 明确两级验收方式
    （我司↔代理商、代理商↔最终用户）。
    """
    eu = re.sub(r"[（(].*?[）)]", "", end_user or "").strip()
    core = re.sub(r"(股份有限|有限责任|有限)?公司$", "", eu).strip()
    name = contract_name or ""
    party = (customer or "").strip()
    # v1.14：表单甲方（contract_party_a）为空时，用合同原文甲方兜底（892442：
    # 表单甲方空+原文甲方=内蒙古信雅达≠最终用户国能互通 → 仍应判渠道结构）。
    if not party:
        party = (contract_text_party_a or "").strip()
    if not eu:
        return False

    # v1.9：OA 结构化权威字段——甲方类型=代理商（selectvalue "2"）→ 直接判转售。
    structural_agent = (str(party_type or "").strip() == "2")

    # v1.14：权威信号缺失且甲方结构化名为空时，按合同性质区分（892403 vs 890821）：
    #   · 新签（nature=new）：甲方字段空更可能是直签表单未填（892403 甲方=蔚来=终端用户，
    #     合同名只是交付物名「自评估报告」），信号不足 → 不判，禁止用合同名顶替造名义方；
    #   · 续约/框架补充：存在历史合同关联，合同名启发是 v1.8 起的真实有效路径
    #     （890821 续约「华讯app加固合同」→ 终端宁波通商银行，ONES 反查 1971 佐证），保留。
    if not structural_agent and not party and result.nature == NATURE_NEW:
        return False

    # v1.14：关联方（集团内部授权）识别——甲方与我司签约主体同字号（如「梆梆」），
    #   属集团内对最终用户交付，不按外部代理商「授权断裂」定性（891787 实证）。
    if not structural_agent and _same_group_as_ours(party):
        if not any(f.kind == "intragroup_authorization" for f in result.findings):
            result.findings.append(LineageFinding(
                "关注", "intragroup_authorization",
                "甲方 %s 与我司为关联主体（同字号「%s」），系集团内部授权对最终用户交付，"
                "请确认对最终用户（%s）的交付与验收口径（交付确认/验收单/服务证明的回收）"
                % (party[:30], _group_token(party), eu)))
        return True

    if not structural_agent:
        # 回退启发（仅旧单无 party_type、且有真实甲方名时）：
        if not core or len(core) < 2:
            return False
        # 最终用户品牌已在真实甲方名中 → 直签（甲方即最终用户，无转售）。
        if core in party or eu in party:
            return False
        # 合同名含最终用户品牌（按最终用户命名的直签合同）→ 直签。
        if name and (core in name or eu in name):
            return False
        short_core = core[:4] if len(core) >= 4 else core
        if short_core and name and short_core in name:
            return False

    # 幂等：同一 result 不重复产出（防御多处调用）。
    if any(f.kind == "agent_two_level_contract" for f in result.findings):
        return False
    result.findings.append(LineageFinding(
        "关注", "agent_two_level_contract",
        "代理商转售结构（最终用户：%s；合同名义方非最终用户：%s）。"
        "请明确最终用户与代理商之间已签署相关合同（授权链路完整），避免授权断裂"
        % (eu, party[:30])))
    result.findings.append(LineageFinding(
        "关注", "agent_two_level_acceptance",
        "请明确验收方式，包括但不限于我司与代理商、以及代理商与最终用户的两级验收方式"
        "（交付确认/验收单/原厂服务证明的出具与回收口径）"))
    return True


# v1.14：我方集团字号（签约主体「北京梆梆安全科技有限公司」等共享的特征字）。
_OUR_GROUP_TOKENS = ("梆梆",)
# 去地名/组织前后缀时保留的最小特征长度，避免把「北京」「合肥」等地名当字号。
_GROUP_TOKEN_MIN_LEN = 2


def _group_token(name: str) -> str:
    """提取机构名中命中的我方集团字号；未命中返回空串。"""
    for tok in _OUR_GROUP_TOKENS:
        if tok in (name or ""):
            return tok
    return ""


def _same_group_as_ours(name: str) -> bool:
    """甲方是否与我司同属一个集团（共享核心字号）。"""
    return len(_group_token(name)) >= _GROUP_TOKEN_MIN_LEN


def _advance_retro_finding(result: LineageResult, advances: List[Dict[str, Any]]) -> bool:
    """进行中/最近提前实施项目 → 追认候选（v1.8，890821 实证 1971）。

    不按空档过滤（提前实施是签约前预装，授权可能已起算/与新单重叠），
    按编号新近度取最近一个，单列为「请确认是否追认」候选。
    """
    if not advances:
        return False
    advances = sorted(advances, key=lambda x: -_code_epoch(x.get("code", "")))
    best = advances[0]
    period_txt = ("，产品授权 %s" % best.get("license_period")) if best.get("license_period") else ""
    result.related_projects.append({
        "code": best["code"], "name": best["name"],
        "license_period": best.get("license_period") or "",
        "match_basis": "最终用户硬锚点反查命中提前实施项目（追认候选，需人工确认）",
        "is_advance": True, "status": best.get("status", ""),
    })
    result.findings.append(LineageFinding(
        "关注", "adv_retroactive_candidate",
        "单据未填原合同号；按最终用户反查到提前实施项目 %s（%s%s，状态：%s）。"
        "请确认是否追认该提前实施项目的交付内容（提前实施期间交付是否计入本单）"
        % (best["code"], best["name"][:42], period_txt, best.get("status") or "未知"),
        evidence="ONES project 级检索（最终用户硬锚点，未排除提前实施）；授权区间=%s"
                 % (best.get("license_period") or "ONES 未录")))
    if len(advances) > 1:
        result.findings.append(LineageFinding(
            "提示", "adv_retroactive_other",
            "其它同名提前实施候选：%s（请一并确认追认对象）"
            % "、".join(x.get("code", "") for x in advances[1:3] if x.get("code"))))
    return True


def _fallback_renewal_by_name(result: LineageResult, *, end_user: str,
                              customer: str, contract_name: str,
                              new_start_raw: str) -> bool:
    """续约/续保无原合同号 → 最终用户硬锚点反查（v1.8 重写）。

    两类命中：
      - 进行中/最近「提前实施」→ 追认候选（adv_retroactive_candidate，890821→1971）；
      - 普通前序签约项目 → 空档估算（renewal_origin_name_fallback）。
    全部标「需人工确认」，fail-closed，不拿名称匹配下硬结论。
    """
    new_start = _iso_date(new_start_raw)
    try:
        candidates = _candidate_projects_by_name(end_user, customer, contract_name)
    except Exception:  # noqa: BLE001 - 名称反查失败交回主流程转人工
        return False
    if not candidates:
        return False

    keyword = _contract_keyword(contract_name, end_user, customer)
    advances = [p for p in candidates if p.get("is_advance")]
    ordinary = [p for p in candidates if not p.get("is_advance")]

    hit = _advance_retro_finding(result, advances)

    # 普通前序项目：仅授权结束日 ≤ 新起算日者；按空档最小排序
    scored: List[tuple] = []
    for p in ordinary:
        period = p.get("license_period") or ""
        if "~" not in period:
            continue
        end_d = _iso_date(period.split("~")[1])
        if not end_d:
            continue
        if new_start is not None and end_d > new_start:
            continue
        gap_days = ((new_start - end_d).days - 1) if new_start is not None else 10**6
        name_hit = bool(keyword) and (
            keyword in p["name"]
            or keyword in " ".join(str(x.get("name") or "") for x in p.get("tasks") or []))
        cno_dates = [int(c[4:10]) for c in (p.get("contract_nos") or [])
                     if len(c) >= 10 and c[4:10].isdigit()]
        scored.append((gap_days, 0 if name_hit else 1, -max(cno_dates or [0]),
                       end_d.isoformat(), p["code"], p))

    if scored:
        scored.sort(key=lambda x: (x[0], x[1], x[2], x[3], x[4]))
        best = scored[0][5]
        best_gap = scored[0][0]
        cnos = best.get("contract_nos") or []
        cno_txt = ("，子任务回收合同号 %s" % "、".join(cnos[:2])) if cnos else ""
        gap_txt = ("，授权至 %s、新合同 %s 起，参考空档约 %d 天（按候选项目授权区间估算，"
                   "须以原合同约定为准）"
                   % (best.get("license_period", "").split("~")[1].strip(),
                      new_start.isoformat(), max(best_gap, 0))) if new_start is not None else ""
        result.related_projects.append({
            "code": best["code"], "name": best["name"],
            "license_period": best.get("license_period") or "",
            "match_basis": "最终客户名反查候选（单据漏填原合同号，需人工确认）",
        })
        result.findings.append(LineageFinding(
            "关注", "renewal_origin_name_fallback",
            "单据未填原合同号；按最终用户反查到最可能的前序项目 %s（%s%s%s）。"
            "该项目由名称/期间匹配得到，**请人工确认是否为本单续约原合同及空档口径**"
            % (best["code"], best["name"][:40], cno_txt, gap_txt),
            evidence="ONES 最终用户名称检索（项目级+任务级，已排除 POC/售前）；授权区间=%s，证据任务 %s"
                     % (best.get("license_period") or "无",
                        best.get("license_evidence") or "无")))
        others = [x[5] for x in scored[1:3]]
        if others:
            result.findings.append(LineageFinding(
                "提示", "renewal_origin_other_candidates",
                "同名其它前序项目候选：%s（请一并确认原合同归属）"
                % "、".join("%s(%s)" % (p["code"], p.get("license_period") or "无区间")
                            for p in others)))
        hit = True

    # v1.9：两级结构核查已上移到 check_lineage 主入口统一执行，此处不再耦合调用。
    return hit


def _party_a_from_body(body_text: str) -> str:
    """v1.14：从 OA 表单渲染正文取「合同甲方（浏览框）」值（body 有值而 maindata 为空时兜底）。

    892442 实证：maindata.field10430 空，body 第 170 行「合同甲方（浏览框）=国能互通…」。
    仅提取该字段行的值；无则返回空。
    """
    lines = (body_text or "").splitlines()
    for i, line in enumerate(lines):
        if "合同甲方" in line and i + 1 < len(lines):
            v = lines[i + 1].strip()
            if v:
                return v
    return ""


# ---------- 主入口 ----------

def check_lineage(*, body_text: str, form: Optional[OrderForm] = None,
                  current_contract_no: str = "") -> LineageResult:
    """R4 主入口：性质分类 + 原合同/原项目追溯（ONES 实时，只读）。

    fail-closed：任何 ONES 异常 → verdict=未知并留 missing；关键字段缺失 →
    「人工」级 finding，不伪造日期/项目。
    """
    result = LineageResult(queried_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    cls = classify_nature(body_text, form, current_contract_no=current_contract_no)
    result.nature = cls["nature"]
    result.nature_label = NATURE_LABEL[cls["nature"]]
    result.original_contract_no = cls["original_contract_no"]

    # v1.9：代理商转售两级结构核查——只依赖 OA 表单（甲方类型/最终用户/合同名），
    #   与「新签/续约」「ONES 能否反查到原项目」无关，故在所有追溯 return 之前统一执行一次。
    #   修 v1.8 门控盲区：890839（新签）/890910（续约但原项目查无）此前被早退吞掉。
    if form is not None:
        try:
            _agent_resale_checks(
                result,
                end_user=getattr(form, "end_user", "") or "",
                customer=getattr(form, "contract_party_a", "") or "",
                contract_name=getattr(form, "contract_name", "") or "",
                party_type=getattr(form, "party_type", "") or "",
                contract_text_party_a=_party_a_from_body(body_text))
        except Exception:  # noqa: BLE001 - 结构核查失败不阻断原项目追溯
            pass

    if result.nature == NATURE_NEW:
        # 新签无原合同追溯项；若正文却带了 XSZS（少见），仍追溯一次
        if not result.original_contract_no:
            result.verdict = "正常"
            return result

    fields = parse_body_fields(body_text)
    new_start_raw = (fields.get("服务开始日期") or fields.get("合同起始日期") or "").strip()
    new_end_raw = (fields.get("服务结束日期") or fields.get("合同终止日期") or "").strip()

    # 追溯原合同项目
    if not result.original_contract_no:
        # 续约且单据漏填原合同号：先按客户名反查候选前序项目（标「需人工确认」）
        if result.nature == NATURE_RENEWAL:
            end_user = (form.end_user if form else "") or ""
            customer = (form.contract_party_a if form else "") or ""
            contract_name = (form.contract_name if form else "") or ""
            try:
                hit = _fallback_renewal_by_name(
                    result, end_user=end_user, customer=customer,
                    contract_name=contract_name, new_start_raw=new_start_raw)
            except Exception:  # noqa: BLE001 - fallback 任何异常都回落 fail-closed
                hit = False
            if hit:
                result.missing.append(
                    "original_contract_no_not_in_form（续约单据漏填，已改客户名反查候选）")
                result.verdict = _aggregate(result)
                return result
        result.missing.append("original_contract_no_not_found（%s 未解析到原合同 XSZS）"
                              % result.nature_label)
        result.findings.append(LineageFinding(
            "人工", "original_contract_missing",
            "识别为%s，但未从单据解析到原合同编号 XSZS，无法自动追溯原项目，请人工核对"
            % result.nature_label))
        result.verdict = "未知"
        return result

    try:
        projects = _projects_by_contract_no(result.original_contract_no)
    except Exception as exc:  # noqa: BLE001 - ONES 失败 fail-closed
        result.missing.append("ones_lineage_query: %s (%s)"
                              % (result.original_contract_no, exc))
        result.verdict = "未知"
        return result

    result.related_projects = [
        {"code": p["code"], "name": p["name"],
         "license_period": p["license_period"]}
        for p in projects
    ]

    if not projects:
        result.missing.append("ones_project_not_found（原合同 %s 在 ONES 反查无项目）"
                              % result.original_contract_no)
        result.findings.append(LineageFinding(
            "人工", "original_project_not_found",
            "原合同 %s 在 ONES 按合同号反查无项目，无法自动核对原交付/授权，请人工确认"
            % result.original_contract_no))
        result.verdict = "未收录"
        return result

    # 分性质判定
    if result.nature == NATURE_RENEWAL:
        _judge_renewal(result, projects, new_start_raw)
        # v1.16 G2：本单产品行 × 原合同已交付义务 → 续约/增购行级 diff
        try:
            _renewal_row_diff(result, projects, form)
        except Exception:  # noqa: BLE001 - 行级 diff 失败不阻断空档判定
            pass
        # v1.9：代理商转售两级核查已上移主入口统一执行（覆盖新签/原项目查无各路径）。
        # v1.7 G2：续约场景客户有进行中提前实施项目 → 追认提示
        try:
            _adv_retroactive_check(result, end_user=(form.end_user if form else "") or "",
                                   customer=(form.contract_party_a if form else "") or "",
                                   contract_name=(form.contract_name if form else "") or "")
        except Exception:  # noqa: BLE001 - 追认检查失败不阻断主流程
            pass
    elif result.nature == NATURE_TERMINATION:
        _judge_termination(result, projects, body_text)
    elif result.nature == NATURE_FRAMEWORK_AMEND:
        _judge_framework(result, projects)
    elif result.nature == NATURE_AMEND:
        # v1.7 G3：补充协议关联签约项目链（客户+产品检索，Rex 890780 实批口径）
        try:
            _amend_signed_project_chain(
                result, end_user=(form.end_user if form else "") or "",
                customer=(form.contract_party_a if form else "") or "",
                contract_name=(form.contract_name if form else "") or "",
                body_text=body_text)
        except Exception:  # noqa: BLE001 - 补充协议链检索失败转人工提示
            result.findings.append(LineageFinding(
                "人工", "amend_chain_unavailable",
                "补充协议关联签约项目检索失败，请人工确认原合同对应签约项目编号"))
        # v1.7 G2：补充协议场景同样检查提前实施追认
        try:
            _adv_retroactive_check(result, end_user=(form.end_user if form else "") or "",
                                   customer=(form.contract_party_a if form else "") or "",
                                   contract_name=(form.contract_name if form else "") or "")
        except Exception:  # noqa: BLE001
            pass
        # 原合同反查项目仍按续约口径给空档参照
        _judge_renewal(result, projects, new_start_raw)
        # v1.16 G2：补充协议同样做产品行级续约/增购 diff
        try:
            _renewal_row_diff(result, projects, form)
        except Exception:  # noqa: BLE001
            pass
    else:  # 带 XSZS 的新签（罕见）：仅列关联，不阻断
        result.findings.append(LineageFinding(
            "提示", "related_contract",
            "单据关联原合同 %s，命中 %d 个 ONES 项目，请确认是否应为续约/补充性质"
            % (result.original_contract_no, len(projects))))

    result.verdict = _aggregate(result)
    return result


# ---------- v1.16 G2：产品行级 续约/增购 diff ----------

def _renewal_row_diff(result: "LineageResult",
                      projects: List[Dict[str, Any]],
                      form: "Optional[OrderForm]") -> None:
    """逐行比对本单产品族与原合同 ONES 已交付义务族。

    renewal=同族原项目已有义务；new_addon=原项目无同族；unknown=原义务族集合
    整体为空（ONES 无产品族信息，无法判定，fail-closed 转人工）。
    有增购 → 关注级 renewal_row_diff；仅 unknown → 人工级；纯续约 → 不出 finding。
    零新增 ONES 请求（复用 projects 已加载 tasks）。
    """
    if not product_family.row_diff_enabled() or form is None:
        return
    items = getattr(form, "items", None) or []
    if not items:
        return

    # 原合同全部项目履约义务族 → 证据任务号
    orig_families: Dict[str, List[str]] = {}
    for proj in projects:
        for fam, nums in product_family.families_of_obligation_tasks(
                proj.get("tasks") or []).items():
            orig_families.setdefault(fam, [])
            for n in nums:
                if n not in orig_families[fam]:
                    orig_families[fam].append(n)

    rows: List[str] = []
    addon_rows: List[str] = []
    unknown_rows: List[str] = []
    for it in items:
        code = getattr(it, "product_code", "") or ""
        name = getattr(it, "product_name", "") or ""
        label = name or code
        fam = product_family.family_of_item(code, name)
        if not fam:
            unknown_rows.append("%s（产品族无法识别）" % label)
            continue
        if not orig_families:
            unknown_rows.append(label)
            continue
        if fam in orig_families:
            rows.append("「%s」原项目已有同族%s义务 → 续约（证据任务 %s）"
                        % (label, fam, "、".join(orig_families[fam][:3])))
        else:
            addon_rows.append("「%s」（%s）原项目无同族义务 → 增购" % (label, fam))

    if addon_rows:
        lines = addon_rows + rows
        suffix = ("；另有 %s 无法自动判定，请人工确认" % "、".join(unknown_rows)
                  if unknown_rows else "")
        result.findings.append(LineageFinding(
            "关注", "renewal_row_diff",
            "本单产品与原合同 %s（%s）行级比对：%s。"
            "请确认增购产品行的定价依据、授权起算日与原服务的关系%s。"
            % (result.original_contract_no,
               "、".join(p.get("code", "") for p in projects[:3]),
               "；".join(lines), suffix)))
    elif unknown_rows:
        result.findings.append(LineageFinding(
            "人工", "renewal_row_diff_unknown",
            "本单含产品行 %s，但原合同 %s 在 ONES 的履约义务未能识别出产品族，"
            "无法自动判定续约/增购，请人工核对"
            % ("、".join(unknown_rows), result.original_contract_no)))


def _judge_renewal(result: LineageResult, projects: List[Dict[str, Any]],
                   new_start_raw: str) -> None:
    """续约：原授权/维保结束日 vs 新合同服务开始日，断档即关注。"""
    # 取原项目中「最晚」授权结束日（全局并集口径，与 license_period 一致）
    old_end: Optional[date] = None
    old_end_proj = ""
    old_period_evidence: List[str] = []
    for p in projects:
        period = p.get("license_period") or ""
        if "~" in period:
            end = _iso_date(period.split("~")[1])
            if end and (old_end is None or end > old_end):
                old_end = end
                old_end_proj = p["code"]
            if p.get("license_evidence"):
                old_period_evidence.append(
                    "%s[%s 任务%s]" % (p["code"], period, p["license_evidence"]))
    new_start = _iso_date(new_start_raw)

    if old_end is None:
        # v1.16 G4：license_period 已穷举「授权类任务描述文本 + 计划日期(跨度≥30天)」，
        # 仍无区间＝ONES 真未录（如 4140/3490），非解析漏抽；如实标注，不凭线下经验编造。
        result.findings.append(LineageFinding(
            "人工", "original_license_date_missing",
            "原合同 %s 的 ONES 授权/维保任务未取到结束日（已尝试任务描述文本与任务计划日期，"
            "均无授权区间，疑为 ONES 未登记或仅存于授权文件附件），无法自动计算新旧期间断档，"
            "请人工核对原授权截止日与新合同起算日是否空档" % result.original_contract_no,
            evidence="；".join(p["code"] for p in projects)))
        return
    if new_start is None:
        result.findings.append(LineageFinding(
            "人工", "new_service_start_missing",
            "原授权/维保至 %s（%s），但新合同服务开始日期未解析到，无法自动计算空档期，"
            "请人工确认起算日" % (old_end.isoformat(), old_end_proj),
            evidence="；".join(old_period_evidence)))
        return

    gap = (new_start - old_end).days - 1
    if new_start > old_end:
        result.findings.append(LineageFinding(
            "异常" if gap >= 15 else "关注", "renewal_gap",
            "原授权/维保至 %s，新合同 %s 起，中间空档 %d 天（空档期不提供 POC 支持）；"
            "请确认甲方在空档期无加固需求" % (old_end.isoformat(),
                                          new_start.isoformat(), gap),
            evidence="原项目 %s 授权区间（%s）；新合同服务开始=%s"
                     % (old_end_proj, "；".join(old_period_evidence),
                        new_start.isoformat())))
    else:
        result.findings.append(LineageFinding(
            "提示", "renewal_continuous",
            "续约期间连续/重叠（原授权至 %s，新合同 %s 起），无空档"
            % (old_end.isoformat(), new_start.isoformat()),
            evidence=old_end_proj))


def _abnormal_tasks(projects: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """从原项目挑异常报备 / 未验收态任务。"""
    out: List[Dict[str, Any]] = []
    for p in projects:
        for t in p.get("tasks") or []:
            tname = str(t.get("name") or "")
            st = str((t.get("status") or {}).get("name") or "")
            is_abn_name = any(h in tname for h in _ABNORMAL_NAME_HINT)
            is_abn_state = st in _ABNORMAL_STATES
            # 履约义务类任务才算（客户/项目信息任务的「未开始」是占位，忽略）
            itype = (t.get("issueType") or {}).get("name") or ""
            if itype == "项目履约义务" and (is_abn_name or is_abn_state):
                desc = re.sub(r"\s+", " ",
                              str(t.get("descriptionText") or "")).strip()
                out.append({"project": p["code"], "number": t.get("number"),
                            "name": tname, "status": st, "desc": desc[:160]})
    return out


def _judge_termination(result: LineageResult, projects: List[Dict[str, Any]],
                       body_text: str) -> None:
    """终止：原项目交付/确收/验收异常 + 服务期证明 + 跨代理商同名风险。"""
    abns = _abnormal_tasks(projects)
    if abns:
        for a in abns[:3]:
            result.findings.append(LineageFinding(
                "异常", "abnormal_report",
                "原合同 %s→%s 存在「%s」（状态：%s）；终止前须核实本次终止部分"
                "有无实际交付/确收/验收" % (result.original_contract_no, a["project"],
                                          a["name"][:50], a["status"] or "未标注"),
                evidence="任务%s%s" % (a["number"],
                                       ("：" + a["desc"]) if a["desc"] else "")))
    else:
        result.findings.append(LineageFinding(
            "关注", "termination_verify",
            "原合同 %s→%s 未见显式异常报备任务，仍须人工核实终止部分的实际交付/确收/验收状态"
            % (result.original_contract_no,
               "、".join(p["code"] for p in projects))))

    # 服务期证明：ONES 维保区间可取则给参照，缺失转人工
    periods = [p["license_period"] for p in projects if p.get("license_period")]
    if periods:
        result.findings.append(LineageFinding(
            "关注", "service_period",
            "终止协议须能证明服务期限；ONES 原项目授权/维保区间：%s（请与终止协议约定核对）"
            % "；".join(sorted(set(periods))),
            evidence="ONES license_period，任务级证据见 approval-summary"))
    else:
        result.findings.append(LineageFinding(
            "人工", "service_period_proof",
            "ONES 原项目无授权/维保日期，终止协议中的服务期限无法从 ONES 佐证，"
            "请人工依据原合同/license 证明服务期限"))

    # 跨代理商同名风险：以最终用户核心名检索其它项目的异常报备/交付任务
    # （在 check_lineage 层通过 form.end_user 触发，这里仅当能拿到名称）
    # 见 _cross_agent_check（由主入口按需调用，避免本函数重复 ONES 请求）


def _judge_framework(result: LineageResult, projects: List[Dict[str, Any]]) -> None:
    """框架补充：列原框架关联订单；条款一致性转人工（原框架合同本体 ONES 不含）。"""
    codes = "、".join(p["code"] for p in projects[:10])
    result.findings.append(LineageFinding(
        "人工", "framework_consistency",
        "框架补充协议：原框架 %s 在 ONES 关联 %d 个订单项目（%s%s）；"
        "补充协议的支付条款位置、报价/上限金额、服务期须与原框架合同核对一致"
        % (result.original_contract_no, len(projects), codes,
           " 等" if len(projects) > 10 else ""),
        evidence="ONES 按原合同号反查；原框架合同条款本体不在 ONES，须人工比对"))
    periods = sorted({p["license_period"] for p in projects if p.get("license_period")})
    if periods:
        result.findings.append(LineageFinding(
            "提示", "framework_periods",
            "关联订单授权/维保区间（ONES）：%s；若补充协议改了上限/有效期，确认服务期口径"
            % "；".join(periods[:5])))


# ---------- v1.7：补充协议关联签约项目链（G3）+ 提前实施追认（G2） ----------

def _amend_signed_project_chain(result: LineageResult, *, end_user: str,
                                customer: str, contract_name: str,
                                body_text: str = "") -> bool:
    """补充协议：按 客户+产品关键词 检索 ONES 签约项目，输出候选完整链。

    890780 实证：Rex 实批「原销售合同XSZS2511140905及补充协议XSZS2511140905BC
    对应签约项目 SSXM-2026-0917-2503（已交付已验收）」。该链**不能**按原合同号
    反查得到（反查命中 3685/0232 历史合同项目），必须按客户+产品语义检索
    （search_projects("岚图汽车") 命中 2503）。

    输出：related_projects 追加候选签约项目（编号/名称/交付状态/授权区间），
    finding 提示「请确认是否为本补充协议对应签约项目」。fail-closed：
    检索失败/无命中 → 转人工，不伪造。
    """
    kw = _contract_keyword(contract_name, end_user, customer)
    # 候选来源两路（v1.7 890780 实证）：
    #   A 客户名检索（locate_projects_by_name，长词两轮+锚点）——召回项目名含客户全称者；
    #   B search_projects(客户短词)（如「岚图汽车」）——召回项目名用简称/产品名者
    #     （2503「岚图汽车安全加固2026」不含「有限公司」，A 路漏、B 路命中）。
    #   两路去重合并；2503 与 2428 义务产品完全一致，靠产品命中数+新近度排序区分。
    try:
        from .ones_obigation import locate_projects_by_name
        tasks = list(locate_projects_by_name(end_user, customer) or [])
    except Exception:  # noqa: BLE001
        tasks = []
    import re as _re2
    for _cu in (customer, end_user):
        _short = _re2.sub(r"[（(].*?[）)]", "", _cu or "").strip()[:4]
        if len(_short) >= 2:
            try:
                # search_projects 返回 [{name, uuid}]（无 project 嵌套），
                # 统一包成任务结构 {project:{name,uuid}} 再合并（v1.7 890780 实证）
                for _p in (ones_client.search_projects(_short) or []):
                    tasks.append({"project": {"name": str(_p.get("name") or ""),
                                              "uuid": str(_p.get("uuid") or "")}})
            except Exception:  # noqa: BLE001
                pass
    by_code: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for t in tasks or []:
        proj = t.get("project") or {}
        pname = str(proj.get("name") or "")
        code = ones_client.code_of(pname) or pname
        if not code or not str(proj.get("uuid") or ""):
            continue
        if any(x in pname.upper() for x in _NAME_FALLBACK_EXCLUDE):
            continue  # 排除 POC/提前实施/售前占位（签约项目候选只留真签约）
        if code not in by_code:
            by_code[code] = {"code": code, "name": pname,
                             "uuid": str(proj.get("uuid"))}
            order.append(code)

    # v1.7（890780 实证）：产品名匹配优先——补充协议采购的产品（body 提取，
    # 如「鸿蒙NEXT应用加固软件V2.0/iOS应用加固软件V4.0/Android应用加固软件V7.0」）
    # 命中的候选项目义务产品数越多越可能是本补充协议对应签约项目（2503 三产品全命中，
    # 而 2428 仅部分命中 → 2503 应优先）。全命中同分时再按编号新近度。
    import re as _re
    body_products = sorted(set(_re.findall(
        r"(?:鸿蒙NEXT|iOS|Android)[\u4e00-\u9fa5A-Za-z0-9.]+?软件V[0-9.]+", body_text or "")),
        key=len, reverse=True)
    scored = []
    for code in order:
        info = by_code[code]
        try:
            pt = ones_client.project_tasks(info["uuid"]) or []
        except Exception:  # noqa: BLE001
            pt = []
        ob_names = " ".join(str(x.get("name") or "") for x in pt)
        hit = bool(kw) and (kw in info["name"] or kw in ob_names)
        n_prod = sum(1 for p in body_products if p and p in ob_names)
        scored.append((0 if hit else 1, -n_prod, -_code_epoch(code), code, info))
    scored.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    if not scored:
        return False

    picked = scored[0][4]
    puuid = picked["uuid"]
    try:
        ptasks = ones_client.project_tasks(puuid)
        period, evid = ones_client.license_period(ptasks)
        st = ones_client.project_status(puuid)
    except Exception:  # noqa: BLE001
        return False
    from .pm.ones_refs import _status_label
    obs = [x for x in ptasks
           if (x.get("issueType") or {}).get("name") == "项目履约义务"]
    sts = [str((x.get("status") or {}).get("name") or "") for x in obs]
    label, basis = _status_label(picked["name"], st, sts)

    result.related_projects.append({
        "code": picked["code"], "name": picked["name"],
        "license_period": period or "",
        "match_basis": "补充协议：客户+产品关键词检索签约项目，义务产品命中%d个（需人工确认对应关系）"
                 % n_prod,
        "delivery_status": label,
    })
    period_txt = ("，授权/维保%s" % period) if period else         "（授权区间 ONES 未录，须以合同/原合同约定为准）"
    result.findings.append(LineageFinding(
        "关注", "amend_signed_chain",
        "补充协议关联签约项目候选：%s（%s，%s%s）。请确认是否为本补充协议对应"
        "签约项目；如否，请补原合同对应项目编号"
        % (picked["code"], picked["name"][:36], label, period_txt),
        evidence="ONES 按最终用户/客户+产品关键词检索（排除 POC/提前实施/售前）；"
                 "交付状态依据义务任务状态推断" + ("；%s" % evid if evid else "")))
    return True


def _adv_retroactive_check(result: LineageResult, *, end_user: str,
                           customer: str, contract_name: str = "") -> bool:
    """提前实施追认（v1.7）：续约/补充协议场景，客户存在「进行中」提前实施项目时，
    提示「是否追认提前实施交付内容」。

    890717 实证：Rex 实批「是否追认提前实施SSXM-2026-0909-2397交付内容
    （授权自2026年09月10日-2026年12月10日）」。检索路径 search_projects("安徽深呈")
    命中 3 个提前实施项目，取**进行中**者（2397；其它 2024/2025 均已结项）。
    只提示，不阻断（Rex 对 890717 的 verdict 仍是「无异议」）。

    v1.7 修（890717 实证）：检索词不只 end_user/customer——代理/转售结构下
    最终用户（大汉软件）≠ 合同标的实体（安徽深呈），须追加**合同名里的实体名**
    （如「【安徽深呈移动应用加固项目】…」→ 安徽深呈）才能召回提前实施项目。
    """
    probes = [end_user, customer]
    import re as _re
    nm = contract_name or ""
    m = _re.search(r"[【\[]([^】\]]+)[】\]]", nm)
    if m:
        seg = m.group(1).strip()
        _garbage = ("移动应用加固", "应用加固", "安全加固", "加固", "项目", "服务",
                    "软件", "检测", "评估", "合规", "合同", "采购", "平台", "系统",
                    "授权", "公有云")
        for g in _garbage:
            seg = seg.replace(g, "")
        seg = seg.strip()
        if 2 <= len(seg) <= 12 and seg not in probes:
            probes.append(seg)
    active_status = ("进行中", "部分交付", "交付中")
    # code → (name, period, evid, evidence_basis)
    found: Dict[str, tuple] = {}

    def _collect(name: str, uuid: str, basis: str) -> None:
        name = str(name or "")
        uuid = str(uuid or "")
        if "提前实施" not in name or not uuid:
            return
        try:
            st = ones_client.project_status(uuid)
        except Exception:  # noqa: BLE001
            return
        if st not in active_status:
            return
        try:
            ptasks = ones_client.project_tasks(uuid)
            period, evid = ones_client.license_period(ptasks)
        except Exception:  # noqa: BLE001
            period, evid = "", ""
        code = ones_client.code_of(name) or name
        if code not in found:
            found[code] = (name, period, evid, basis)

    # 通道 1：项目级 probes（保留 v1.7 合同名实体词召回，890717 安徽深呈实证）
    for kw in probes:
        try:
            hits = ones_client.search_projects(kw or "")
        except Exception:  # noqa: BLE001
            continue
        for x in hits or []:
            _collect(x.get("name"), x.get("uuid"), "ONES 项目检索命中「提前实施」且状态进行中")

    # 通道 2（v1.17 G3）：任务级最终用户强锚点。代理商提前实施项目名挂代理商
    #   （如 3238「广西塔易-提前实施」），最终用户全称只出现在任务名/客户字段；
    #   locate_projects_by_name 长词轮（≥6字精确）已用最终用户全称召回这些任务，
    #   归属权威，据此补回项目级 probes 漏召的提前实施项目。
    try:
        from .ones_obigation import locate_projects_by_name as _lpn
        for t in _lpn(end_user, customer) or []:
            proj = t.get("project") or {}
            _collect(proj.get("name"), proj.get("uuid"),
                     "ONES 任务级检索：命中任务名/客户字段含最终用户全称，其所属提前实施项目")
    except Exception:  # noqa: BLE001
        pass

    if not found:
        return False
    # 按编号新近度排序（同一客户多个提前实施时，最近立项者最相关），最多 3 个
    ordered = sorted(found.items(), key=lambda kv: -_code_epoch(kv[0]))
    for code, (name, period, evid, basis) in ordered[:3]:
        period_txt = ("（授权自%s）" % period) if period else ""
        result.findings.append(LineageFinding(
            "关注", "adv_retroactive",
            "是否追认提前实施%s交付内容%s？——该客户存在进行中提前实施项目，"
            "立项交付前请确认追认口径（提前实施期间交付是否计入本单）"
            % (code, period_txt),
            evidence="%s；授权区间=%s%s"
                     % (basis, period or "ONES 未录",
                        ("，证据任务 %s" % evid) if evid else "")))
    return True


def _code_epoch(code: str) -> int:
    """SSXM-YYYY-MMDD-NNNN → 整数（新近度排序用）。"""
    import re as _re
    m = _re.search(r"SSXM-(\d{4})-(\d{2})(\d{2})", code or "")
    if not m:
        return 0
    return int(m.group(1)) * 10000 + int(m.group(2)) * 100 + int(m.group(3))


def cross_agent_check(result: LineageResult, end_user: str) -> None:
    """终止单附加：同最终用户其它签约项目（不同代理商）的终止/验收风险提示。

    严格召回（Rex 2026-12-02 实测，宁漏报不误报）：
      - 名称检索（复用 R1 两轮+锚点口径）得到候选项目，**排除 POC 项目**
        （POC 项目大量占位「未开始」，非签约交付，报了是噪音）；
      - 逐项目拉任务，仅当「存在异常报备」或「已交付但无验收归档（已交付未验收）」
        才报关注；
      - 召不回/无命中 → 仅一条人工提示（代理商项目名常不含最终用户全称，
        如奇安信「服务分包合同-中银保信」，名称检索天然漏，不伪造发现）。
    只读；失败降级人工提示。
    """
    if result.nature != NATURE_TERMINATION or not end_user.strip():
        return
    try:
        from .ones_obigation import locate_projects_by_name
        tasks = locate_projects_by_name(end_user, "")
    except Exception:  # noqa: BLE001 - 附加项失败转人工
        result.findings.append(LineageFinding(
            "人工", "cross_agent_unavailable",
            "同最终用户跨代理商项目检索失败，请人工排查其它代理商签约项目是否存在同类终止风险"))
        return

    origin_codes = {p["code"] for p in result.related_projects}
    candidates: Dict[str, Dict[str, Any]] = {}
    for t in tasks:
        proj = t.get("project") or {}
        pname = str(proj.get("name") or "")
        code = ones_client.code_of(pname) or pname
        if not code or code in origin_codes or code in candidates:
            continue
        if "POC" in pname.upper():
            continue  # POC 占位项目，非签约交付
        candidates[code] = {"name": pname, "uuid": str(proj.get("uuid") or "")}

    _DELIVERED = {"交付邮件已归档", "已完成", "客户确认版验收单"}
    _ACCEPTED = {"验收文件已归档", "客户确认版验收单"}
    flagged = 0
    for code, info in list(candidates.items())[:8]:
        if not info["uuid"]:
            continue
        try:
            ptasks = ones_client.project_tasks(info["uuid"])
        except Exception:  # noqa: BLE001
            continue
        ob = [t for t in ptasks
              if (t.get("issueType") or {}).get("name") == "项目履约义务"]
        has_abn = any(any(h in str(t.get("name") or "") for h in _ABNORMAL_NAME_HINT)
                      for t in ob)
        sts = {str((t.get("status") or {}).get("name") or "") for t in ob}
        delivered_not_accepted = bool(sts & _DELIVERED) and not bool(sts & _ACCEPTED)
        if has_abn or delivered_not_accepted:
            why = "存在异常报备" if has_abn else "已交付未见验收归档（已交付未验收）"
            result.findings.append(LineageFinding(
                "关注", "cross_agent",
                "同最终用户其它签约项目 %s（%s）%s，评估是否同样存在终止/验收风险"
                % (code, info["name"][:30], why),
                evidence="ONES 按最终用户名称检索（跨代理商，已排除 POC）"))
            flagged += 1

    if flagged == 0:
        result.findings.append(LineageFinding(
            "人工", "cross_agent_manual",
            "名称检索未自动发现同最终用户其它代理商的签约交付项目（代理商项目名常不含"
            "最终用户全称）；如已知其它代理商合同号（如 XSZS…），请人工核对其交付/验收状态"))


def _aggregate(result: LineageResult) -> str:
    levels = {f.level for f in result.findings}
    if "异常" in levels:
        return "异常"
    if "人工" in levels:
        # 有人工项：若同时有关注/异常则取较高，否则「关注」（需核实，非正常）
        return "异常" if "异常" in levels else "关注"
    if "关注" in levels:
        return "关注"
    if "提示" in levels:
        return "正常"
    return "正常"
