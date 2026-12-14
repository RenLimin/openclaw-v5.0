"""G2 产品族归一（v1.16）：把 OA 产品行与 ONES 履约义务归到同一产品族。

用途：续约/续签单逐行判定「同族续约 vs 异行增购」。
单一事实源：product-kb 的 product.family；SP 编码前缀与 ONES 任务名正则在
``config/product_family_map.yaml``（可维护，不写死判定分支）。

纯本地：不触网；ONES tasks 由调用方（lineage）已加载后传入。
归不到任何族 → ""（调用方按 unknown fail-closed，不硬判）。
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

_CONFIG_PATH = (
    Path(__file__).resolve().parents[3] / "config" / "product_family_map.yaml"
)


@lru_cache(maxsize=1)
def load_config() -> Dict[str, Any]:
    """加载族映射配置；缺失/解析失败返回安全空配置（row diff 自动降级关闭）。"""
    try:
        with open(_CONFIG_PATH, encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
    except (OSError, yaml.YAMLError):
        return {"enabled": False, "code_prefix": [], "family_keywords": []}
    data.setdefault("enabled", True)
    data.setdefault("code_prefix", [])
    data.setdefault("family_keywords", [])
    return data


def row_diff_enabled() -> bool:
    return bool(load_config().get("enabled", True))


def reset_cache() -> None:
    """测试辅助：清配置缓存。"""
    load_config.cache_clear()


# ---------------- OA 本单侧：SP 编码前缀 → family ----------------

def family_of_code(product_code: str) -> str:
    """按 OrderItem.product_code（SP-XX-…）前两段/长前缀归族。"""
    code = (product_code or "").strip().upper()
    if not code:
        return ""
    for rule in load_config().get("code_prefix", []):
        prefix = str(rule.get("prefix", "")).upper()
        if prefix and code.startswith(prefix + "-"):
            return str(rule.get("family", ""))
    return ""


# ---------------- ONES 侧：任务名/描述正则 → family ----------------

@lru_cache(maxsize=1)
def _name_res() -> List[tuple[str, "re.Pattern[str]"]]:
    out: List[tuple[str, re.Pattern[str]]] = []
    for rule in load_config().get("family_keywords", []):
        fam = str(rule.get("family", ""))
        pat = str(rule.get("pattern", ""))
        if fam and pat:
            out.append((fam, re.compile(pat, flags=re.IGNORECASE)))
    return out


def family_of_text(*texts: str) -> str:
    """从任意文本（任务名/描述）归族；自上而下首条命中，归不到返回空串。"""
    blob = " ".join(t or "" for t in texts)
    if not blob.strip():
        return ""
    for fam, rx in _name_res():
        if rx.search(blob):
            return fam
    return ""


def family_of_item(product_code: str, product_name: str) -> str:
    """本单产品行归族：优先编码前缀，缺失时退回产品名正则。"""
    fam = family_of_code(product_code)
    if fam:
        return fam
    return family_of_text(product_name)


def families_of_obligation_tasks(tasks: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    """原合同项目的履约义务 → {family: [证据任务号...]}。

    门控＝任务名+描述能成功归一到某族；客户信息/项目信息/子验收等任务名
    通常只含合同名、归不到族，被天然排除，无需硬编码任务类型黑名单。
    """
    found: Dict[str, List[str]] = {}
    for t in tasks or []:
        itype = (t.get("issueType") or {})
        it_name = itype.get("name") if isinstance(itype, dict) else ""
        # 只看履约义务（项目信息/客户信息/合同信息等记录类不携带交付产品族）
        if it_name and it_name != "项目履约义务":
            continue
        fam = family_of_text(str(t.get("name") or ""),
                             str(t.get("descriptionText") or ""))
        if fam:
            num = str(t.get("number") or "")
            found.setdefault(fam, [])
            if num not in found[fam]:
                found[fam].append(num)
    return found
