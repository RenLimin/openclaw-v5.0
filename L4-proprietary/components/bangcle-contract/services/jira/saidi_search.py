"""赛迪专项 JIRA 证据检索（只读，复用 JiraClient）。

把一次性脚本固化成能力：多关键词 JQL → 并集去重 → summary 专项特征二次过滤，
并按主题分组（车联网专项平台 API 验证 / 2018 测试床 / 待核采购 / 车企商业合同）。

口径（2026-12-10 实测）：
- 宽词（威胁感知/测评平台）会命中大量他客户项目，必须靠 summary 专项特征收敛；
- 合同号 KJ* 在 JIRA 无记录（任务管理不挂合同号），命中 0 属正常，不是错误；
- 「3IN-工业APP安全技术研发与试验验证」甲方=工业互联网创新中心（上海），非赛迪，单列剔除。
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from .client import JiraClient

# 检索词（JIRA text 索引）。宽词命中量大但靠下游 summary 收敛。
DEFAULT_KEYWORDS: List[str] = [
    "赛迪", "车联网", "威胁感知", "智能网联", "中国软件评测中心",
    "工业APP", "工业微服务", "测评平台", "合规平台", "固件平台",
    "CSTC", "macp", "everisk", "fwsst",
    "KJ190926043", "KJ190927046", "KJ200624019",
]

# summary 层专项强特征
_STRONG = re.compile(
    r"赛迪|CSTC|中国软件评测|车联网|智能网联|工业\s*APP|工业微服务|测试床|评测中心"
)
# 已核实的非赛迪采购（甲方=工业互联网创新中心上海）
_THREEIN = re.compile(r"3IN|工业APP安全技术研发与试验验证")
# 车企商业车联网合同（计入车企服务证据，不计课题研发）
_OEM = re.compile(r"上汽大众|长安汽车|知豆|奔驰|乘用车")


def _slim(issue: Dict[str, Any]) -> Dict[str, Any]:
    f = issue.get("fields", {})
    return {
        "key": issue.get("key"),
        "project": (f.get("project") or {}).get("key"),
        "summary": f.get("summary"),
        "status": (f.get("status") or {}).get("name"),
        "created": (f.get("created") or "")[:10],
    }


def keyword_sweep(
    client: JiraClient,
    keywords: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """多关键词检索并去重。

    返回 {per_keyword:{kw:[total,fetched]}, union_count, issues:[精简...]}.
    fail-closed：任一关键词检索异常上抛（不静默跳过），由调用方决定降级。
    """
    kws = keywords or DEFAULT_KEYWORDS
    union: Dict[str, Dict[str, Any]] = {}
    per_keyword: Dict[str, List[int]] = {}
    for kw in kws:
        res = client.search(f'text ~ "{kw}"')
        per_keyword[kw] = [int(res["total"]), len(res["issues"])]
        for issue in res["issues"]:
            union[issue["key"]] = _slim(issue)
    issues = sorted(union.values(), key=lambda x: (x.get("created") or "", x.get("key") or ""))
    return {
        "per_keyword": per_keyword,
        "union_count": len(issues),
        "issues": issues,
    }


def filter_saidi(issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """从并集里按 summary 专项特征收敛（输入/输出均为精简 issue）。"""
    return [i for i in issues if _STRONG.search(i.get("summary") or "")]


def classify(issues: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """把专项相关 issue 按主题分组，便于归档取证。"""
    groups: Dict[str, List[Dict[str, Any]]] = {
        "车联网专项平台_API验证": [],
        "赛迪与测试床_直属": [],
        "待核采购_非赛迪_3IN上海": [],
        "车企商业车联网合同": [],
        "其他专项相关": [],
    }
    api_pat = re.compile(r"车联网专项|验证API接口有效性|API接口")
    bed_pat = re.compile(r"赛迪|CSTC|中国软件评测|测试床|评测中心|工业微服务|工业APP(?!.*研发与试验)")
    for i in issues:
        s = i.get("summary") or ""
        if _THREEIN.search(s):
            groups["待核采购_非赛迪_3IN上海"].append(i)
        elif _OEM.search(s) and not api_pat.search(s):
            groups["车企商业车联网合同"].append(i)
        elif api_pat.search(s) and "车联网专项" in s:
            groups["车联网专项平台_API验证"].append(i)
        elif bed_pat.search(s):
            groups["赛迪与测试床_直属"].append(i)
        else:
            groups["其他专项相关"].append(i)
    return groups
