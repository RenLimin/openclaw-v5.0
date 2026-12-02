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
from .checks import parse_body_fields
from .oa_form import OrderForm

# ---- 合同性质 ----
NATURE_NEW = "new"                    # 新签
NATURE_RENEWAL = "renewal"            # 续约/续签
NATURE_TERMINATION = "termination"    # 终止协议
NATURE_FRAMEWORK_AMEND = "framework_amendment"  # 框架补充协议

NATURE_LABEL = {
    NATURE_NEW: "新签",
    NATURE_RENEWAL: "续约/续签",
    NATURE_TERMINATION: "终止协议",
    NATURE_FRAMEWORK_AMEND: "框架补充协议",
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
    text = body_text or ""
    name = (form.contract_name if form else "") or ""
    # field10441 风格句子「该流程为合同编号XSZS…合同的终止协议」在 body 渲染版同样出现
    nature = NATURE_NEW
    original = ""

    # 1) 终止协议（最强信号：分类句或合同名）
    if ("终止协议" in text) or ("终止协议" in name):
        nature = NATURE_TERMINATION
    # 2) 框架补充协议（合同名/正文同时含「框架」与「补充」）
    elif (("框架" in name and ("补充" in name))
          or ("框架协议的补充" in text) or ("框架合同" in text and "补充合同" in text)):
        nature = NATURE_FRAMEWORK_AMEND
    # 3) 续约/续签
    elif any(k in text for k in ("老客户续约", "产品续签", "续约", "续签")) or \
            any(k in name for k in ("续约", "续签", "2027", "2026")) and ("续" in text):
        # 末项保守：仅当正文确有「续」才按年份推断，避免新签 2027 合同误判
        if any(k in text for k in ("老客户续约", "产品续签", "续约", "续签")):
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

# 名称反查需排除的非签约/非前序交付项目（占位噪音）
# POC=售前试用占位；提前实施=签约前预装项目（非合同履约）；售前=内部项目
_NAME_FALLBACK_EXCLUDE = ("POC", "提前实施", "售前")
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


def _candidate_projects_by_name(end_user: str, customer: str,
                                contract_name: str) -> List[Dict[str, Any]]:
    """续约单据漏填原合同号时，按客户名反查 ONES 候选前序项目（只读）。

    复用 R1 两轮名称检索（含锚点校验）；项目级全量拉任务取授权区间；
    排除 POC 占位项目。**仅作候选**，调用方必须标「需人工确认」，禁止据此下断言。
    """
    from .ones_obigation import locate_projects_by_name
    tasks = locate_projects_by_name(end_user, customer)
    by_code: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for t in tasks:
        proj = t.get("project") or {}
        pname = str(proj.get("name") or "")
        code = ones_client.code_of(pname) or pname
        if not code or not str(proj.get("uuid") or ""):
            continue
        if any(x in pname.upper() for x in _NAME_FALLBACK_EXCLUDE):
            continue
        if code not in by_code:
            by_code[code] = {"code": code, "name": pname,
                             "uuid": str(proj.get("uuid"))}
            order.append(code)
    out: List[Dict[str, Any]] = []
    for code in sorted(by_code):  # 确定性顺序，避免名称检索返回顺序漂移
        info = by_code[code]
        try:
            ptasks = ones_client.project_tasks(info["uuid"])
            period, evid = ones_client.license_period(ptasks)
        except Exception:  # noqa: BLE001 - 单项目失败跳过，不阻断候选召回
            continue
        # 从子任务名回收原合同号（如「…（合同编号:XSZS2511190934)」）
        cnoses = sorted(set(re.findall(r"XSZS[0-9A-Za-z]+",
                                       " ".join(str(x.get("name") or "") for x in ptasks))))
        out.append({"code": code, "name": info["name"], "uuid": info["uuid"],
                    "tasks": ptasks, "license_period": period,
                    "license_evidence": evid, "contract_nos": cnoses})
    return out


def _fallback_renewal_by_name(result: LineageResult, *, end_user: str,
                              customer: str, contract_name: str,
                              new_start_raw: str) -> bool:
    """续约无原合同号 → 客户名反查候选前序项目并估算空档。

    命中则写入候选 finding（标「需人工确认」）并返回 True；召不回返回 False。
    """
    new_start = _iso_date(new_start_raw)
    try:
        candidates = _candidate_projects_by_name(end_user, customer, contract_name)
    except Exception:  # noqa: BLE001 - 名称反查失败交回主流程转人工
        return False
    keyword = _contract_keyword(contract_name, end_user, customer)

    # 评分：仅「前序项目」（授权结束日 ≤ 新合同起算日）；
    # 主排序＝授权结束日距新起算日最近（直接前一份年框的语义），
    # 产品关键词命中优先、回收合同号较新优先。全程确定性。
    scored: List[tuple] = []
    for p in candidates:
        period = p.get("license_period") or ""
        if "~" not in period:
            continue
        end_d = _iso_date(period.split("~")[1])
        if not end_d:
            continue
        if new_start is not None and end_d > new_start:
            continue  # 在执行/重叠项目，不作前序原合同
        gap_days = ((new_start - end_d).days - 1) if new_start is not None else 10**6
        name_hit = bool(keyword) and (
            keyword in p["name"]
            or keyword in " ".join(str(x.get("name") or "") for x in p.get("tasks") or []))
        # 回收合同号内嵌日期 YYMMPP（XSZS2511190934 → 251119），较新优先
        cno_dates = [int(c[4:10]) for c in (p.get("contract_nos") or [])
                     if len(c) >= 10 and c[4:10].isdigit()]
        cno_recency = max(cno_dates) if cno_dates else 0
        # 主键＝空档最小（结束日距新起算日最近＝直接前序年框）；
        # 「加固」等产品词在同名客户项目中几乎个个命中、无区分度，仅作次序。
        scored.append((gap_days, 0 if name_hit else 1, -cno_recency,
                       end_d.isoformat(), p["code"], p))

    if not scored:
        return False
    scored.sort(key=lambda x: (x[0], x[1], x[2], x[3], x[4]))
    best = scored[0][5]
    best_gap = scored[0][0]
    cnos = best.get("contract_nos") or []
    cno_txt = ("，子任务回收合同号 %s" % "、".join(cnos[:2])) if cnos else ""
    gap_txt = ("，授权至 %s、新合同 %s 起，参考空档约 %d 天（按候选项目授权区间估算，"
               "须以原合同约定为准）"
               % (best.get("license_period", "").split("~")[1].strip(),
                  new_start.isoformat(), max(best_gap, 0))) if new_start is not None else ""
    # 名称匹配的原合同归属未经证实：无论空档长短，一律「关注·候选需人工确认」，
    # 绝不据此判「异常」（fail-closed，不拿猜测项目下硬结论）。
    result.related_projects.append({
        "code": best["code"], "name": best["name"],
        "license_period": best.get("license_period") or "",
        "match_basis": "客户名反查候选（单据漏填原合同号，需人工确认）",
    })
    result.findings.append(LineageFinding(
        "关注", "renewal_origin_name_fallback",
        "单据未填原合同号；按客户名反查到最可能的前序项目 %s（%s%s%s）。"
        "该项目由名称/期间匹配得到，**请人工确认是否为本单续约原合同及空档口径**"
        % (best["code"], best["name"][:40], cno_txt, gap_txt),
        evidence="ONES 客户名名称检索（已排除 POC/提前实施）；授权区间=%s，证据任务 %s"
                 % (best.get("license_period") or "无",
                    best.get("license_evidence") or "无")))
    # 次优候选按确定性顺序列 2 个（附回收合同号），供人工核对归属
    others = [x[5] for x in scored[1:3]]
    if others:
        result.findings.append(LineageFinding(
            "提示", "renewal_origin_other_candidates",
            "同名其它前序项目候选：%s（请一并确认原合同归属）"
            % "、".join("%s(%s%s)" % (
                p["code"], p.get("license_period") or "无区间",
                ("，" + (p.get("contract_nos") or [""])[0]) if p.get("contract_nos") else "")
                for p in others)))
    return True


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
    elif result.nature == NATURE_TERMINATION:
        _judge_termination(result, projects, body_text)
    elif result.nature == NATURE_FRAMEWORK_AMEND:
        _judge_framework(result, projects)
    else:  # 带 XSZS 的新签（罕见）：仅列关联，不阻断
        result.findings.append(LineageFinding(
            "提示", "related_contract",
            "单据关联原合同 %s，命中 %d 个 ONES 项目，请确认是否应为续约/补充性质"
            % (result.original_contract_no, len(projects))))

    result.verdict = _aggregate(result)
    return result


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
        result.findings.append(LineageFinding(
            "人工", "original_license_date_missing",
            "原合同 %s 的 ONES 授权/维保任务未取到结束日，无法自动计算新旧期间断档，"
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
