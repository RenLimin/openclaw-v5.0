"""ones_supplement — 数据源2：补充财报快照月之后新归档的 ONES 履约义务。

背景（DESIGN-DETAIL-ACCEPTANCE-ROUND3-v1.1 §1/§4）：
  数据源1（财报）为按月快照；数据源2 = ONES 中「合同归档日期」在快照月之后
  的新增履约义务，金额取自 OA「合同台账（销售合同分项）」customid=233。
  本模块**只产补充行（source='ones_supplement'）**，不 UPDATE 任何 report 行。

owner 裁定（2026-12-22）：
  1. 时点/时段：数据源为 ONES 时按本模块判定（合同类别 + ONES 履约类型互证 +
     历史同基础合同增强）；数据源为财报时完全沿用财报既定方法。
  2. 0 元附赠组件：按**列表价(SSP)相对比例**分摊合同价。
  3. 软件产品（非公有云）含维保：交付确认 **95%**，剩余 **5%** 按维保摊至一年。
  4. 同一 (合同,编码) 被多个 ONES 子义务共享 → 按标题标记拆分，禁止复制全额。

纯函数：不读文件/DB、不取系统时间；金额单位元。
"""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from typing import Optional, Sequence

# ─── 方法常量 ───
METHOD_TIME = "时点法"
METHOD_PERIOD = "时段法"
# 软件产品（非公有云）含维保：95% 交付时点 + 5% 维保期内摊销
SOFTWARE_PRODUCT_955 = "软件产品95/5"

# ─── OA 合同类别码 → 默认方法 ───
# 10 公有云软件 / 11 年授权 / 12 永久授权 / 13 软硬一体 / 14 综合 / 15 安全服务
CONTRACT_CATEGORY_METHOD: dict[str, str] = {
    "10": METHOD_PERIOD,   # 公有云：订阅期内时段
    "11": METHOD_PERIOD,   # 年授权：授权期内时段
    "12": METHOD_TIME,     # 永久授权：交付转移时点
    "13": METHOD_TIME,     # 软硬一体：交付时点
    "14": METHOD_PERIOD,   # 综合类：含服务，默认时段（待细分）
    "15": METHOD_PERIOD,   # 安全服务：服务期内时段
}

# ─── ONES 履约类型码 → 方法 ───
# 1 分次服务 / 2 不可分次服务 / 4 软件公有云 / 5 软件年授权 / 9 外采服务
TITLE_METHOD: dict[str, str] = {
    "time": METHOD_TIME,
    "period": METHOD_PERIOD,
}

LTYPE_METHOD: dict[str, str] = {
    "1": METHOD_TIME,       # 分次服务：很短时间内完成并按次交付/计算 → 时点
    "2": METHOD_PERIOD,     # 不可分次服务：服务在一段时间内持续进行 → 时段
                           # （owner 2026-12-23 B 组规则：不可分次=持续=时段法）
    "4": METHOD_PERIOD,     # 软件公有云：时段
    "5": METHOD_PERIOD,     # 软件年授权：时段
    "9": METHOD_PERIOD,     # 外采服务：时段
}

# 软件产品（非公有云）= 年授权/永久授权/软硬一体 且编码非 SAAS
SOFTWARE_PRODUCT_CATEGORIES = {"11", "12", "13"}
SAAS_MARK_RE = re.compile(r"SAAS|公有云|云版|云软件", re.IGNORECASE)

# B 组第三层：财报与 ONES 均无信号时，按产品/服务描述关键词推断（low，必进人工）。
# owner 2027-01-02 裁决：咨询/检测/评估/实施/服务 等泛词在梆梆实际合同中可能时点交付，
# 不得仅凭泛词定方法；最终以合同描述为准——明确次数→时点；持续/未明确次数/仅上限次数→时段。
# 泛词不再命中 → 返回空串 → 上层 fail-closed 进人工，不臆造方法。
_DESC_PERIOD_KW = ("维保", "运维", "订阅", "驻场", "续费", "支持", "培训")
_DESC_TIME_KW = ("软件", "许可", "授权", "部署", "买断", "永久", "交付物", "硬件", "设备",
                 "一次", "单次", "按次", "次数", "份")
# 明确次数（数字+次/份/项/套）→ 时点交付；未明确次数 → 仅提示持续服务待人工
# 「个」是通用量词（12个月/1个服务包 均非交付次数），不列为次数单位
_COUNT_RE = re.compile(r"(\d+)\s*(次|份|项|套)")
_LIMIT_HINT_RE = re.compile(r"(上限|不超过|最多|以内)\s*(\d+)?\s*(次|份|项|套)")


def _description_method(title: str, product_code: str = "") -> str:
    """从产品/服务描述推断收入方法；无明确信号返回空串（fail-closed）。

    owner 2027-01-02 规则：
      - 明确次数（N次/份/项/套）或单次/一次性交付 → 时点法
      - 持续服务/未明确次数/仅上限次数 → 时段法（维保/运维/订阅/驻场/续费/支持/培训）
      - 咨询/检测/评估/实施/服务 等泛词**不**单凭关键词定方法，无其他信号即返回空串
        （梆梆实际合同中可能时点交付，最终以合同描述为准，进人工）
    """
    text = f"{title or ''} {product_code or ''}"
    # 0) 仅明确上限次数（≤N次）→ 时段法（持续服务，未精确次数，owner 2027-01-02）
    #    优先于明确次数："服务上限3次" 是持续服务仅设上限，非按次交付
    if _LIMIT_HINT_RE.search(text):
        return METHOD_PERIOD
    # 1) 明确次数/单次交付 → 时点法（最高优先，避免泛词误判时段）
    if _COUNT_RE.search(text) or any(k in text for k in ("单次", "一次性", "按次", "次数")):
        return METHOD_TIME
    # 2) 明确持续义关键词 → 时段法
    if any(k in text for k in _DESC_PERIOD_KW):
        return METHOD_PERIOD
    # 4) 软件/许可/硬件交付 → 时点法
    if any(k in text for k in _DESC_TIME_KW):
        return METHOD_TIME
    # 5) 泛词（咨询/检测/评估/实施/服务 等）不再命中 → 无信号，上层 fail-closed
    return ""
MAINT_MARK_RE = re.compile(r"维保|保修|质保|运维支持")
FRACTION_RE = re.compile(r"【服务\s*(\d+)\s*/\s*(\d+)\s*】")
PERCENT_RE = re.compile(r"【[^】]*?(\d+(?:\.\d+)?)\s*%[^】]*?】")
DEPLOY_RE = re.compile(r"【部署】")
MAINT_BRACKET_RE = re.compile(r"【维保】")

# 交付形态关键词（义务级判定；合同类别仅作交叉校验）
# 1) 分次交付（【服务N/M】/【服务】）→ 时点（每次交付确认）
TITLE_BATCH_RE = re.compile(r"【服务\s*\d*\s*/?\s*\d*】|【服务】")
# 2) 单次成果型服务 → 时点
TITLE_TIME_RE = re.compile(
    r"安全测试|安全评估|合规评估|测评|评估报告|渗透|"
    r"单次|人天|外包|试运行|定制服务")
# 3) 持续服务型 → 时段
TITLE_PERIOD_RE = re.compile(
    r"公有云|云版|云软件|订阅|年授权|年付费|许可版|维保|"
    r"运营服务|监测服务|增值服务|维保服务")


# ─── 数据结构 ───

@dataclass(frozen=True)
class ItemRow:
    """OA 合同分项行（customid=233 一条）的规范化视图。"""
    subkey: str
    contract_no: str
    product_code: str
    product_name: str
    item_amount: float
    qty: float
    list_price: float
    contract_total: float
    category_code: str


@dataclass(frozen=True)
class Obligation:
    """ONES 履约义务的规范化视图。"""
    obligation_id: str
    contract_no: str
    product_code: str
    title: str
    ltype: str                 # 履约类型码（"1".."9" 或 ""）
    accept_point: str
    service_start: str
    service_end: str
    est_deliver: str
    est_deliver_reported: str = ""   # 原「预估交付完成日期」字段，缺失提示用
    amount: float = 0.0
    revenue_method: Optional[str] = None
    confidence: str = ""       # high / med / low / unknown
    basis: str = ""            # 判定依据说明
    human_review: Optional[str] = None


@dataclass(frozen=True)
class SupplementLine:
    """落库行（source='ones_supplement'）。"""
    period: str
    obligation_id: str
    bi_obligation_id: str
    contract_no: str
    contract_name: str
    product_code: str
    category_group: str
    revenue_method: str
    dyn_category: str
    dyn_month: Optional[int]
    amount: float
    source: str = "ones_supplement"
    confidence: str = ""
    basis: str = ""
    human_review: Optional[str] = None


# ─── 金额聚合 ───

# ─── 产品名取值（OA 分项 span title）───

_SPAN_TITLE_RE = re.compile(r"title=['\"]([^'\"]*)['\"]", re.IGNORECASE)
# 货物或服务名里的分类前缀，如 "*软件*移动应用合规软件V3.0"
_STAR_PREFIX_RE = re.compile(r"^\*[^*]*\*\s*")


def _item_product_name(raw: dict) -> str:
    """从 OA 分项原始行取产品名（优先干净的 span title，回退编码）。

    - d_cpfwmcllspan title：产品材料名（实测有效 72%，无 *前缀*，最干净）
    - d_hwhysfwmcspan title：货物或服务名（74%，带 *软件* 等前缀，剥离）
    - d_cpfwmcll 非 span：产品材料名原值
    全空 → 返回 product_code（编码即可追溯，不 fail）。
    """
    for key in ("d_cpfwmcllspan", "d_hwhysfwmcspan"):
        m = _SPAN_TITLE_RE.search(str(raw.get(key) or ""))
        if m and m.group(1).strip():
            name = _STAR_PREFIX_RE.sub("", m.group(1)).strip()
            if name:
                return name
    name = str(raw.get("d_cpfwmcll") or "").strip()
    if name:
        return name
    return str(raw.get("d_uf_xsht_fwxm_cpfwbm") or "").strip()

def _f(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def normalize_items(raw: Sequence[dict]) -> list[ItemRow]:
    """把 OA 分项原始 dict 规范化；过滤空 subkey 占位行。"""
    out = []
    for r in raw:
        subkey = str(r.get("randomFieldSubKeyd_id") or "").strip()
        if not subkey:
            continue
        out.append(ItemRow(
            subkey=subkey,
            contract_no=str(r.get("uf_xsht_xxb_htbh") or "").strip(),
            product_code=str(r.get("d_uf_xsht_fwxm_cpfwbm") or "").strip(),
            product_name=_item_product_name(r),
            item_amount=_f(r.get("d_uf_xsht_fwxm_fxqyjw")),
            qty=_f(r.get("d_uf_xsht_fwxm_sl")),
            list_price=_f(r.get("d_cpfwlistjgy")),
            contract_total=_f(r.get("uf_xsht_xxb_qyje")),
            category_code=str(r.get("uf_xsht_xxb_htlb") or "").strip(),
        ))
    return out


def aggregate_items(items: Sequence[ItemRow]) -> dict[tuple[str, str], float]:
    """按 (合同号, 产品编码) 汇总分项金额（同编码多行求和）。"""
    agg: dict[tuple[str, str], float] = {}
    for it in items:
        if not it.contract_no or not it.product_code:
            continue
        if not it.subkey:            # 空 subkey = 无分项老合同占位行，忽略
            continue
        key = (it.contract_no, it.product_code)
        agg[key] = agg.get(key, 0.0) + it.item_amount
    return agg


def contract_totals(items: Sequence[ItemRow]) -> dict[str, float]:
    """每合同分项金额合计（用于对账）。"""
    tot: dict[str, float] = {}
    for it in items:
        if it.contract_no:
            tot[it.contract_no] = tot.get(it.contract_no, 0.0) + it.item_amount
    return tot


# ─── SSP 分摊（0 元附赠组件）───

def allocate_zero_components(
    agg: dict[tuple[str, str], float],
    items: Sequence[ItemRow],
) -> dict[tuple[str, str], float]:
    """对合同内 item_amount=0 的组件按列表价相对比例分摊合同价。

    返回新的分配表；非 0 组件金额不变。合同本身为 0 元时保持 0（计入并标记）。
    """
    return allocate_zero_components_with_review(agg, items)[0]


def allocate_zero_components_with_review(
    agg: dict[tuple[str, str], float],
    items: Sequence[ItemRow],
) -> tuple[dict[tuple[str, str], float], list[tuple[str, str]]]:
    """SSP 分摊 + 人工清单（0 元组件无列表价无法分摊）。"""
    out = dict(agg)
    review: list[tuple[str, str]] = []
    # 合同 → 行
    by_contract: dict[str, list[ItemRow]] = {}
    for it in items:
        if it.contract_no and it.subkey:      # 忽略空 subkey 占位行
            by_contract.setdefault(it.contract_no, []).append(it)
    for ht, rows in by_contract.items():
        total = _f(rows[0].contract_total) if rows else 0.0
        if total <= 0:
            total = sum(_f(r.item_amount) for r in rows)
        if total <= 0:
            continue  # 0 元合同：保持 0，不臆造
        zero_rows = [r for r in rows if _f(r.item_amount) == 0 and r.product_code]
        if not zero_rows:
            continue
        nonzero = [r for r in rows if _f(r.item_amount) > 0 and r.product_code]
        ssp_nonzero = sum(_f(r.list_price) * _f(r.qty) for r in nonzero)
        ssp_zero = sum(_f(r.list_price) * _f(r.qty) for r in zero_rows)
        ssp_total = ssp_nonzero + ssp_zero
        if ssp_total <= 0:
            for r in zero_rows:
                out[(ht, r.product_code)] = 0.0
                review.append((ht, r.product_code))
            continue
        for r in zero_rows:
            ssp = _f(r.list_price) * _f(r.qty)
            if ssp <= 0:
                out[(ht, r.product_code)] = 0.0
                review.append((ht, r.product_code))
            else:
                out[(ht, r.product_code)] = total * ssp / ssp_total
    return out, review


# ─── 合同级 SSP 重分（owner 2026-12-23 确认，对齐财报口径）───
#
# 规则（owner Limin Ren 2026-12-23）：
#   - 合同分项存在 0 金额分项 → 按 SSP 相对比例把「签约金额」全合同重排，
#     合计与「签约金额」一致；
#   - 合同分项无 0 金额分项 → 按「分项签约总金额」为准（不重排）；
#   - 合同编号含 ZZ = 终止协议（金额为负，无 0 分项）→ 按分项负金额红冲；
#   - 合同编号含 BC = 补充协议，可能 0 金额 → 按上述规则处理；框架合同同理。
# 说明：SSP=0 的可观察项（如「其他（非梆梆服务）」）保留其合同价、不参与
#   SSP 池；剩余对价在有 SSP 的组件间按比例分配。

def reallocate_by_ssp(
    agg: dict[tuple[str, str], float],
    items: Sequence[ItemRow],
) -> dict[tuple[str, str], float]:
    """合同级 SSP 重分：含 0 元分项的正数合同按 SSP 重排，合计对齐签约金额。

    返回新的 (合同,产品编码) → 金额 表；未触发重分的合同金额保持不变。
    """
    by_contract: dict[str, list[ItemRow]] = {}
    for it in items:
        if it.contract_no and it.subkey:          # 忽略空 subkey 占位行
            by_contract.setdefault(it.contract_no, []).append(it)
    out = dict(agg)
    for ht, rows in by_contract.items():
        total = _f(rows[0].contract_total) if rows else 0.0
        if total <= 0:
            continue                              # 0 元/负额合同：不重分
        zero_rows = [r for r in rows if _f(r.item_amount) == 0 and r.product_code]
        if not zero_rows:
            continue                              # 无 0 元分项：按分项金额为准
        ssp_pool = sum(_f(r.list_price) * _f(r.qty) for r in rows
                       if _f(r.list_price) * _f(r.qty) > 0)
        fixed = sum(_f(r.item_amount) for r in rows
                    if _f(r.list_price) * _f(r.qty) <= 0)   # SSP=0 项保留原价
        pool = total - fixed                       # 参与 SSP 重分的对价
        if ssp_pool <= 0:
            continue                              # 无 SSP 无法分摊
        for r in rows:
            if not r.product_code:
                continue
            ssp = _f(r.list_price) * _f(r.qty)
            new_amt = _f(r.item_amount) if ssp <= 0 else pool * ssp / ssp_pool
            key = (ht, r.product_code)
            # 同编码多行：在既有汇总值上按行替换，保持与 aggregate_items 口径一致
            out[key] = out.get(key, 0.0) - _f(r.item_amount) + new_amt
    return out


# ─── 收入方法判定 ───

def classify_obligations(
    obligations: Sequence[Obligation],
    agg: dict[tuple[str, str], float],
    category_code: str,
    *,
    history_methods: Optional[dict[str, str]] = None,
) -> list[Obligation]:
    out, _ = classify_with_review(obligations, agg, category_code, history_methods)
    return out


def classify_with_review(
    obligations: Sequence[Obligation],
    agg: dict[tuple[str, str], float],
    category_code: str,
    history_methods: Optional[dict[str, str]] = None,
) -> tuple[list[Obligation], list[tuple[str, str]]]:
    """义务级收入方法判定（合同类别仅作交叉校验，不作主锚）。"""
    """判定每条义务的收入方法 + 置信度 + 人工清单。

    优先级：
      1. ONES 履约类型（明确）
      2. OA 合同类别（权威主锚）
      3. 历史同基础合同（增强）
      4. 编码后缀关键词（低置信）
    冲突 / 无信号 → human_review。
    软件产品（非公有云）含维保 → 95/5。
    """
    history_methods = history_methods or {}
    out: list[Obligation] = []
    review: list[tuple[str, str]] = []
    for o in obligations:
        key = (o.contract_no, o.product_code)
        if agg.get(key, 0.0) == 0:          # 负金额（ZZ 终止协议）视为有金额，放行
            review.append(key)
            out.append(_replace(o, amount=0.0, confidence="low",
                                basis="金额缺失(0)，fail-closed"))
            continue
        ltype_method = LTYPE_METHOD.get(_ltype_code(o.ltype), "")
        cat_method = CONTRACT_CATEGORY_METHOD.get(category_code.strip(), "")
        hist_method = (history_methods.get(o.contract_no) or "").strip()
        # 软件产品（非公有云）且含维保成分 → 95/5
        is_software = (
            category_code.strip() in SOFTWARE_PRODUCT_CATEGORIES
            and not SAAS_MARK_RE.search(o.product_code or "")
        )
        # B 组优先级（owner 2026-12-23）：
        #   1. 财报已存在 → 用财报收入确认方法（合同级，report 无产品编码）
        #   2. 财报无 → ONES 履约类型（1 分次=时点 / 2 不可分次=时段）
        #   3. 仍无 → 合同类别 / 产品服务描述推断（会计原则兜底）
        if hist_method:
            # 财报方法为最高权威（可能是「时段法、时点法」组合 → 取首个明确词）
            m0 = "时段法" if "时段法" in hist_method else ("时点法" if "时点法" in hist_method else "")
            if m0:
                method, conf, basis = m0, "high", f"财报已存在:方法={hist_method}"
            else:
                method, conf, basis = ltype_method or cat_method, "low", f"财报方法异常:{hist_method}"
                review.append((o.contract_no, o.product_code))
        elif ltype_method and cat_method and ltype_method != cat_method:
            # 冲突 → ONES 履约类型优先（owner B 组规则2：ONES 履约类型是明确信号，
            # 财报无时才落到类别/产品推断；此处 ltype 明确即采用，不再降级进人工）
            method, conf, basis = ltype_method, "high", f"ONES履约类型:{_ltype_code(o.ltype)}→{ltype_method}(类别{cat_method}冲突,取履约)"
        elif is_software:
            # 软件产品（非公有云）→ 95/5 政策（交付 95% + 维保 5%）
            method, conf, basis = SOFTWARE_PRODUCT_955, "high", "软件产品95/5"
        elif ltype_method and cat_method:
            method, conf, basis = ltype_method, "high", "履约类型与合同类别一致"
        elif ltype_method:
            method, conf, basis = ltype_method, "med", "仅履约类型"
        elif cat_method:
            method, conf, basis = cat_method, "med", "仅合同类别"
        elif is_software:
            # 软件产品（非公有云）无冲突信号 → 95/5 政策
            method, conf, basis = SOFTWARE_PRODUCT_955, "med", "软件产品95/5（类别推断）"
        else:
            # 第三层：财报/ONES/类别均无信号 → 产品服务描述关键词推断（low，进人工）
            desc_m = _description_method(o.title, o.product_code)
            if desc_m:
                method, conf, basis = desc_m, "low", f"产品描述推断:{desc_m}(财报/ONES无信号,需人工复核)"
            else:
                method, conf, basis = "", "unknown", "无信号"
            review.append((o.contract_no, o.product_code))
        # amount 优先保留义务自身值（C 组分摊后子义务=1/N）；仅金额缺失(0)时兜底取 agg
        amt = o.amount if o.amount else agg.get((o.contract_no, o.product_code), 0.0)
        out.append(_replace(o, revenue_method=method, confidence=conf, basis=basis,
                            amount=amt))
    return out, review


def _title_method(title: str) -> str:
    """从义务标题判断交付形态（时点/时段）。分次交付优先于关键词。"""
    if TITLE_BATCH_RE.search(title):
        return METHOD_TIME
    if TITLE_TIME_RE.search(title):
        return METHOD_TIME
    if TITLE_PERIOD_RE.search(title):
        return METHOD_PERIOD
    return ""


def _ltype_code(ltype: str) -> str:
    """从 ONES 履约类型文本（如 '2：不可分次服务'）提取前导码 '2'。"""
    s = (ltype or "").strip()
    m = re.match(r"(\d+)", s)
    return m.group(1) if m else ""


def _replace(o: Obligation, **kw) -> Obligation:
    from dataclasses import replace
    return replace(o, **kw)


# ─── 多子义务拆分 ───

def split_multi_sub_obligations(
    obligations: Sequence[Obligation],
    agg: dict[tuple[str, str], float],
    category_code: str = "",
) -> list[Obligation]:
    """把共享一个 (合同,编码) 金额的多条子义务按 C 组规则拆分。

    C 组优先级（owner 2026-12-23）：
      1. 财报已存在 → 按财报拆分金额确收（本模块无 report 产品编码，无法下钻；
         财报合同级存在时金额已由 report 行覆盖，supplement 只补盲区，此处不重复确收）。
      2. 财报无 → 按 ONES 拆分方法：
         - 拆分为多条**分次交付子义务**（【服务1/N】…【服务N/N】）→ 金额 **N 次分摊**
           （每次交付确认 1/N；若在 forecast_year 内则落相应月份）。
         - 未拆分（1 条）→ 确认一次（全额）。
         - 拆分但为**组成部分**（【产品】+【维保】/【部署】+【维保】/【产品-6%】+【维保-6%】
           等 95/5 组合、或同标题重复行）→ 仍只确认一次（全额），标记供人工核对。

    判定「分次交付」：标题含 【服务N/M】 且 N/M 匹配（N>=2）。
    """
    groups: dict[tuple[str, str], list[Obligation]] = {}
    for o in obligations:
        groups.setdefault((o.contract_no, o.product_code), []).append(o)

    result: list[Obligation] = []
    for key, members in groups.items():
        total = agg.get(key, 0.0)
        if len(members) == 1:
            result.append(_replace(members[0], amount=total))
            continue
        # 是否分次交付（【服务N/M】）
        frac = None
        for o in members:
            m = FRACTION_RE.search(o.title or "")
            if m:
                n, m_ = int(m.group(1)), int(m.group(2))
                if n >= 2 and m_ == len(members) and m_ >= n:
                    frac = (n, m_)
                    break
        if frac:
            # C 组规则2：分次交付 → 金额 M 次分摊（M=分母），每次交付确收 1/M。
            n, m_ = frac
            each = total / m_
            out_members = []
            for o in sorted(members, key=lambda x: (x.obligation_id or "")):
                out_members.append(_replace(
                    o, amount=each,
                    basis=(o.basis + f" | 多子义务{m_}条按分次交付均摊(每次1/{m_})"
                           if o.basis else f"多子义务{m_}条按分次交付均摊(每次1/{m_})"),
                    human_review=f"multi_sub_split:{m_}",
                ))
            result.extend(out_members)
            continue
        # 非分次（组成部分/重复行）→ 去重为单条（金额只计一次）
        def sort_key(o: Obligation):
            has_bracket = 1 if ("【" in (o.title or "")) else 0
            m = re.match(r"#?(\d+)", o.obligation_id or "")
            return (has_bracket, int(m.group(1)) if m else 0)
        rep = sorted(members, key=sort_key)[0]
        result.append(_replace(
            rep, amount=total,
            basis=(rep.basis + f" | 多子义务{len(members)}条共享本金额(去重取代表)"
                   if rep.basis else f"多子义务{len(members)}条共享本金额(去重取代表)"),
            human_review=f"multi_sub_dedup:{len(members)}",
        ))
    return result


# ─── 收入确认切分（时点/时段/95-5）───

def _parse_date(s: str) -> Optional[datetime.date]:
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d"):
        try:
            return datetime.datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    return None


def _months_overlap(start: datetime.date, end: datetime.date, year: int) -> list[int]:
    """返回 [start,end] 与 year 年相交的月份列表（升序）。"""
    months = []
    for m in range(1, 13):
        m_start = datetime.date(year, m, 1)
        m_end = (datetime.date(year, 12, 31) if m == 12
                 else datetime.date(year, m + 1, 1) - datetime.timedelta(days=1))
        if start <= m_end and end >= m_start:
            months.append(m)
    return months


def _days_overlap(start: datetime.date, end: datetime.date, month: int,
                  year: int) -> int:
    """[start,end] 与 year 年第 month 月的重叠天数。"""
    m_start = datetime.date(year, month, 1)
    m_end = (datetime.date(year, 12, 31) if month == 12
             else datetime.date(year, month + 1, 1) - datetime.timedelta(days=1))
    lo = max(start, m_start)
    hi = min(end, m_end)
    if hi < lo:
        return 0
    return (hi - lo).days + 1


def recognize_revenue(
    obligation: Obligation,
    *,
    forecast_year: int = 2026,
) -> dict[int, float]:
    """返回 {月份: 该月确收额}（仅 forecast_year 内月份）。

    - 时点法：交付/验收月一次性（取 est_deliver，缺失取服务结束月）
    - 时段法：服务期内按天直线，仅落 forecast_year 的月份
    - 软件产品95/5：95% 交付月时点 + 5% 在服务期内按天直线
    无日期 → {} （保守，fail-closed，由调用方进人工/ pipeline）
    """
    method = obligation.revenue_method
    amt = obligation.amount
    if amt == 0 or not method:
        return {}   # 负金额（ZZ 终止协议）放行，按方法出负行红冲
    start = _parse_date(obligation.service_start)
    end = _parse_date(obligation.service_end)
    deliver = _parse_date(obligation.est_deliver) or end

    out: dict[int, float] = {}
    if method == METHOD_TIME:
        d = deliver or end
        if d and d.year == forecast_year:
            out[d.month] = out.get(d.month, 0.0) + amt
        return out

    if method == METHOD_PERIOD:
        if not (start and end):
            return {}
        total_days = (end - start).days + 1
        if total_days <= 0:
            return {}
        # 按服务真实起止年份逐月切，只保留 forecast_year 的月份
        y0, y1 = start.year, end.year
        for y in range(y0, y1 + 1):
            for m in _months_overlap(start, end, y):
                if y != forecast_year:
                    continue
                days = _days_overlap(start, end, m, y)
                out[m] = out.get(m, 0.0) + amt * days / total_days
        return out

    if method == SOFTWARE_PRODUCT_955:
        d = deliver or end
        if not d:
            return {}
        if d.year == forecast_year:
            out[d.month] = out.get(d.month, 0.0) + amt * 0.95
        # 5% 维保：服务期内按天直线（无服务期则交付月起 12 个月）
        if start and end and end >= start:
            m_start, m_end = start, end
        else:
            m_start = d
            m_end = datetime.date(d.year, 12, 31)
        total_days = (m_end - m_start).days + 1
        if total_days <= 0:
            return out
        for y in range(m_start.year, m_end.year + 1):
            for m in _months_overlap(m_start, m_end, y):
                if y != forecast_year:
                    continue
                days = _days_overlap(m_start, m_end, m, y)
                out[m] = out.get(m, 0.0) + amt * 0.05 * days / total_days
        return out
    return out


def supplement_lines(
    obligations: Sequence[Obligation],
    agg: dict[tuple[str, str], float],
    category_code: str,
    *,
    period: str = "202611",
    forecast_year: int = 2026,
    history_methods: Optional[dict[str, str]] = None,
    fail_closed: bool = True,
) -> tuple[list[SupplementLine], list[SupplementLine]]:
    """生成补充行（source='ones_supplement'）。仅 INSERT，不碰 report 行。

    完整流程：多子义务去重 → 义务级方法判定 → 收入切分 → 行。
    fail_closed=True：低置信(冲突)/无信号/0 元 **不落行**，进人工清单。
    返回 (确认行, 人工清单行)。
    """
    split = split_multi_sub_obligations(obligations, agg, category_code)
    classified, _review = classify_with_review(split, agg, category_code,
                                               history_methods)
    confirmed: list[SupplementLine] = []
    review: list[SupplementLine] = []
    for o in classified:
        # 用义务自身金额（C 组分摊后子义务为 1/N；父键全额由 split 处理）
        amt = o.amount if o.amount else agg.get((o.contract_no, o.product_code), 0.0)
        has_reported = bool(_parse_date(o.est_deliver_reported))
        is_review = (amt == 0 or not o.revenue_method     # 负金额放行（ZZ 终止协议红冲）
                     or (fail_closed and o.confidence == "low"))
        monthly = {} if is_review else recognize_revenue(o, forecast_year=forecast_year)
        if not monthly and not is_review:
            # 有方法但 2026 无确收（全在 2027+）→ 仍记 0 行？保守：记 pipeline 行
            monthly = {}
        for m, a in sorted(monthly.items()):
            line = SupplementLine(
                period=period,
                obligation_id=o.obligation_id,
                bi_obligation_id=o.obligation_id,
                contract_no=o.contract_no,
                contract_name="",
                product_code=o.product_code,
                category_group="新签",
                revenue_method=o.revenue_method or "",
                dyn_category="DUE_2026",
                dyn_month=m,
                amount=a,
                confidence=o.confidence,
                basis=o.basis,
                human_review=(o.human_review if is_review
                              else ("missing_deliver_date" if not has_reported else None)),
            )
            (review if is_review else confirmed).append(line)
        if (not is_review) and amt < 0 and not monthly:
            # ZZ 终止协议负额、但服务期/交付全在 forecast_year 之外 → 2026 无
            # 可冲减月份。仍落一条占位行（金额=负额），标记待红冲，避免静默消失。
            review.append(SupplementLine(
                period=period, obligation_id=o.obligation_id,
                bi_obligation_id=o.obligation_id, contract_no=o.contract_no,
                contract_name="", product_code=o.product_code,
                category_group="新签", revenue_method=o.revenue_method or "",
                dyn_category="PENDING_REVERSE", dyn_month=None, amount=amt,
                confidence=o.confidence, basis=o.basis,
                human_review="zz_negative_outside_forecast_year",
            ))
        if not monthly:
            # 占位行：覆盖三类——
            #   ① is_review（低置信/0元/无信号）→ human_review 保留原标记；
            #   ② 有方法但服务期在 2026 之外（2027 起）→ future_period（非缺陷，
            #      金额=0，避免人工清单虚高）；
            #   ③ C 组分次义务时点交付在 2027 → multi_sub_split:N（金额=分摊额，
            #      供后续月份跟踪）。
            # 均落 IN_PIPELINE，避免键从人工清单静默消失（fail-closed 可审计）。
            if is_review:
                hr = o.human_review or "low_confidence_or_zero"
                amt_ph = 0.0
            elif o.human_review and o.human_review.startswith("multi_sub_split"):
                hr = o.human_review
                amt_ph = amt
            elif not has_reported:
                # 无原「预估交付完成日期」（owner 点3：即便预算列/服务期可回退推，也须提示补录）。
                # 落占位并单独标记，区别于 future_period / 缺服务期。
                hr = "missing_deliver_date"
                amt_ph = 0.0
            else:
                hr = "future_period"
                amt_ph = 0.0
            review.append(SupplementLine(
                period=period, obligation_id=o.obligation_id,
                bi_obligation_id=o.obligation_id, contract_no=o.contract_no,
                contract_name="", product_code=o.product_code,
                category_group="新签", revenue_method=o.revenue_method or "",
                dyn_category="IN_PIPELINE", dyn_month=None, amount=amt_ph,
                confidence=o.confidence, basis=o.basis,
                human_review=hr,
            ))
    return confirmed, review


def generate_supplement(
    obligations: Sequence[Obligation],
    items_raw: Sequence[dict],
    *,
    period: str = "202611",
    forecast_year: int = 2026,
    history_methods: Optional[dict[str, str]] = None,
    fail_closed: bool = True,
) -> tuple[list[SupplementLine], list[SupplementLine], dict[tuple[str, str], float]]:
    """顶层入口：原始 OA 分项 + ONES 义务 → (确认行, 人工清单, 聚合表)。

    按合同分组（同一合同类别一致），逐合同判定后合并。
    """
    items = normalize_items(items_raw)
    agg = aggregate_items(items)
    # 合同级 SSP 重分（owner 2026-12-23 确认）：含 0 元分项的正数合同，全合同按
    # 列表价(SSP)相对比例重排，合计对齐「签约金额」，与财报口径一致（对照合同
    # XSZS2611040865）。ZZ 终止协议为负金额、无 0 分项 → 不触发，按分项负额红冲；
    # 签约金额=0 的合同重分后仍为 0（严格按规则）。
    agg = reallocate_by_ssp(agg, items)
    htlb: dict[str, str] = {}
    for it in items:
        if it.contract_no and it.contract_no not in htlb:
            htlb[it.contract_no] = it.category_code
    by_ht: dict[str, list[Obligation]] = {}
    for o in obligations:
        by_ht.setdefault(o.contract_no, []).append(o)
    confirmed: list[SupplementLine] = []
    review: list[SupplementLine] = []
    for ht, os in by_ht.items():
        c, r = supplement_lines(
            os, agg, htlb.get(ht, ""), period=period,
            forecast_year=forecast_year, history_methods=history_methods,
            fail_closed=fail_closed,
        )
        confirmed += c
        review += r
    return confirmed, review, agg


def human_review_items(lines: Sequence[SupplementLine]) -> list[SupplementLine]:
    """筛出需人工复核的补充行。"""
    return [l for l in lines if l.human_review]


# ─── CDI P3 适配（2026-12-23；复用 classify/recognize，不复制规则）───

def obligations_from_items(
    items: Sequence[ItemRow],
    *,
    category_code: str = "11",
    service_start: str = "",
    service_end: str = "",
    est_deliver: str = "",
) -> list[Obligation]:
    """按 OA 分项行（ItemRow）生成 ONES 形态的履约义务清单（供 CDI P3 使用）。

    - 复用 aggregate_items 汇总金额，避免同编码多行重复计数；
    - title 用产品名（无则编码）；ltype 留空（CDI 无 ONES 履约类型 → classify 走
      合同类别/软件95-5 判定）；日期可传空（缺省 → recognize 保守 {}）。
    - 返回的 Obligation.amount 已填汇总金额。
    """
    agg = aggregate_items(items)
    out: list[Obligation] = []
    for (contract_no, product_code), amount in sorted(agg.items()):
        if not contract_no or not product_code:
            continue
        # 产品名从首个同键行取
        name = next((i.product_name for i in items
                     if i.contract_no == contract_no and i.product_code == product_code), "")
        out.append(Obligation(
            obligation_id=f"PO-{contract_no}-{product_code}",
            contract_no=contract_no,
            product_code=product_code,
            title=name or product_code,
            ltype="",
            accept_point="",
            service_start=service_start,
            service_end=service_end,
            est_deliver=est_deliver,
            amount=amount,
        ))
    return out


def classify_cdi_obligations(
    obligations: Sequence[Obligation],
    *,
    category_code: str = "11",
    history_methods: Optional[dict[str, str]] = None,
) -> list[Obligation]:
    """义务级收入方法判定（CDI P3 用）；纯复用 classify_with_review。"""
    agg = { (o.contract_no, o.product_code): o.amount for o in obligations }
    classified, _review = classify_with_review(obligations, agg, category_code,
                                               history_methods)
    return classified
