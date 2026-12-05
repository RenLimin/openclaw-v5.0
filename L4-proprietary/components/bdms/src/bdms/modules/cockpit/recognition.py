"""K1/K2 收入确收度（履约义务个数口径，D20）。

个数单位＝履约义务：ONES「BI-履约ID」 ↔ 财报「预算执行表」G 履约ID（同级）。
当前月报只有金额完成率、无个数黄金单元格，故本模块按 KPI 字典定义做
**确定性推导**（见 tests/cockpit/test_recognition_definition.py），不宣称逐格对齐。

口径（Rex 2026-12-05 D20）：
- 分母：ONES「预算-预估交付完成日期」落在目标年度的履约义务；
  归档年==目标年→K1 新签；归档年<目标年→K2 递延。
- 交付完成率：ONES 状态 ∈ DELIVERY_STATES（交付侧已交付/交接中）。
- 财务确收率（字典分子）：ONES 3 态 **且** 财报该履约义务累计实际确收 AD>0。
  两者之差＝"已交未确收"在途盘。
- 仅 G 精确命中才自动判定；未命中只生成模糊候选（合同号相容 + 服务名相似度），
  一律进待核定队列（has_candidate / no_contract），留在分母但不计分子。

纯函数：输入标准化记录，便于离线锁"定义基准"回归。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Iterable, Optional

# 交付侧视为"已交付/交接中"的 ONES 状态（字典 9 级中的 5/6/7）
DELIVERY_STATES = {"交付邮件已归档", "验收文件交接中", "验收文件已归档"}

# 模糊候选阈值：≥ 此分才作为"有候选待确认"，否则视为财报无此合同
FUZZY_SUGGEST_THRESHOLD = 0.55


def _s(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def norm_contract(c: Any) -> str:
    """合同号归一：去 '-' 并截掉 BC…/校准后缀，供相容匹配。"""
    x = _s(c).replace("-", "")
    return re.split(r"BC", x)[0]


def _title_sim(a: Any, b: Any) -> float:
    a, b = _s(a), _s(b)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def is_new(arch_year: str, target_year: str) -> Optional[bool]:
    """归档年判定：==目标年→新签 True；<目标年→递延 False；其余（空/未来）→None 不入两组。"""
    y = _s(arch_year)[:4]
    if not y or not y.isdigit():
        return None
    if y == target_year:
        return True
    if y < target_year:
        return False
    return None


@dataclass
class Obligation:
    bi: str
    af_month: str          # ONES 预算-预估交付完成日期 YYYYMM
    arch_year: str         # 合同归档年 YYYY
    state: str
    contract: str = ""
    title: str = ""


@dataclass
class PendingItem:
    bi: str
    contract: str
    title: str
    bucket: str            # has_candidate / no_contract
    candidate_g: str = ""
    candidate_name: str = ""
    score: float = 0.0


@dataclass
class KpiResult:
    code: str              # K1 / K2
    denom: int = 0
    exact_matched: int = 0
    delivered: int = 0
    fin_recognized: int = 0
    recognized: int = 0
    pending: list[PendingItem] = field(default_factory=list)

    @property
    def delivery_rate(self) -> Optional[float]:
        return round(self.delivered / self.denom, 6) if self.denom else None

    @property
    def fin_rate(self) -> Optional[float]:
        return round(self.fin_recognized / self.denom, 6) if self.denom else None

    @property
    def recognition_rate(self) -> Optional[float]:
        """字典口径：ONES 已交付 ∩ 财报已入账 / 分母。"""
        return round(self.denom and self.recognized / self.denom, 6) if self.denom else None

    @property
    def in_transit(self) -> int:
        """已交未确收在途：交付了但财报没入账（含未匹配财报，保守计为在途）。"""
        return self.delivered - self.recognized

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "denom": self.denom,
            "exact_matched": self.exact_matched,
            "delivered": self.delivered,
            "fin_recognized": self.fin_recognized,
            "recognized": self.recognized,
            "delivery_rate": self.delivery_rate,
            "fin_rate": self.fin_rate,
            "recognition_rate": self.recognition_rate,
            "in_transit": self.in_transit,
            "pending_has_candidate": sum(1 for p in self.pending if p.bucket == "has_candidate"),
            "pending_no_contract": sum(1 for p in self.pending if p.bucket == "no_contract"),
            "pending": [p.__dict__ for p in self.pending],
        }


def _fuzzy_candidates(ob: Obligation, fin_by_contract: dict[str, list[dict]]) -> PendingItem:
    """对未精确命中项，在同合同号财报行里找服务名最相似的候选（仅建议，不自动判定）。"""
    best = (0.0, None)
    for fr in fin_by_contract.get(norm_contract(ob.contract), []):
        sc = _title_sim(ob.title, fr.get("name"))
        if sc > best[0]:
            best = (sc, fr)
    sc, fr = best
    if fr is not None and sc >= FUZZY_SUGGEST_THRESHOLD:
        return PendingItem(ob.bi, ob.contract, ob.title, "has_candidate",
                           candidate_g=_s(fr.get("g")),
                           candidate_name=_s(fr.get("name")), score=round(sc, 4))
    return PendingItem(ob.bi, ob.contract, ob.title, "no_contract")


def compute_kpi(code: str, obligations: Iterable[Obligation],
                fin_index: dict[str, dict], fin_by_contract: dict[str, list[dict]],
                target_year: str, want_new: bool) -> KpiResult:
    """计算单个 K1/K2。fin_index: g→{actual:bool}；fin_by_contract 供模糊候选。"""
    res = KpiResult(code=code)
    for ob in obligations:
        if not _s(ob.af_month).startswith(target_year):
            continue                       # AF 不落目标年 → 不入分母
        if is_new(ob.arch_year, target_year) != want_new:
            continue
        res.denom += 1
        fr = fin_index.get(ob.bi)
        matched = fr is not None
        if matched:
            res.exact_matched += 1
        delivered = ob.state in DELIVERY_STATES
        actual = bool(matched and fr.get("actual"))
        if delivered:
            res.delivered += 1
        if actual:
            res.fin_recognized += 1
        if delivered and actual:
            res.recognized += 1
        if not matched:
            res.pending.append(_fuzzy_candidates(ob, fin_by_contract))
    return res


def compute_k1_k2(obligations: Iterable[Obligation],
                  fin_index: dict[str, dict],
                  fin_rows: Iterable[dict],
                  target_year: str = "2026") -> dict:
    """主入口。fin_rows: 财报行 [{g,contract,name,actual}]，用于建合同号倒排。"""
    obligations = list(obligations)
    fin_by_contract: dict[str, list[dict]] = {}
    for fr in fin_rows:
        fin_by_contract.setdefault(norm_contract(fr.get("contract")), []).append(fr)
    k1 = compute_kpi("K1", obligations, fin_index, fin_by_contract, target_year, True)
    k2 = compute_kpi("K2", obligations, fin_index, fin_by_contract, target_year, False)
    return {"target_year": target_year, "K1": k1.to_dict(), "K2": k2.to_dict()}


# ───────────────────────── 数据源装载（适配层，非纯函数）─────────────────────────
def _ym_from_date(v: Any) -> str:
    """YYYY-MM-DD / YYYY/MM/DD / datetime 串 → YYYYMM；无法解析→''。"""
    x = _s(v)
    if not x:
        return ""
    head = x[:10].replace("/", "-")
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", head)
    return f"{m.group(1)}{m.group(2)}" if m else ""


def load_obligations_from_ones_csv(csv_path: str) -> list[Obligation]:
    """从 ONES 签约项目统计 CSV 装载履约义务；同 BI 仅保留首次（VLOOKUP 语义）。"""
    import csv as _csv
    obs: list[Obligation] = []
    seen: set[str] = set()
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        for row in _csv.DictReader(f):
            bi = _s(row.get("BI-履约ID"))
            if not bi or bi in seen:
                continue
            seen.add(bi)
            obs.append(Obligation(
                bi=bi,
                af_month=_ym_from_date(row.get("预算-预估交付完成日期")),
                arch_year=_ym_from_date(row.get("合同归档日期"))[:4],
                state=_s(row.get("状态")),
                contract=_s(row.get("销售合同编号")),
                title=_s(row.get("标题")),
            ))
    return obs


def load_fin_from_rows(rows: Iterable[dict], actual_col: str = "AD") -> tuple[dict, list]:
    """财报预算执行表投影行 → (fin_index[g]={actual}, fin_rows 供模糊)。

    rows 为已投影为 202609 规范字母的 data dict：
    G=履约ID，B=合同号，F=服务名称，AD=目标期累计实际确收（202601-06/09确收）。
    """
    fin_index: dict[str, dict] = {}
    fin_rows: list[dict] = []

    def _num(v: Any) -> bool:
        try:
            return v not in (None, "") and abs(float(v)) > 1e-9
        except (TypeError, ValueError):
            return False

    for d in rows:
        g = _s(d.get("G"))
        if not g or g == "0":
            continue
        actual = _num(d.get(actual_col))
        fin_index[g] = {"actual": actual}
        fin_rows.append({"g": g, "contract": _s(d.get("B")),
                         "name": _s(d.get("F")), "actual": actual})
    return fin_index, fin_rows
