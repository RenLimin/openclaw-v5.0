"""KPI3 收入确认材料合格率（纯函数，D16）。

数据源（2026交付月报）：
- 确收交接 sheet：『财务是否接收』（交付邮件）
- 验收交接 sheet：『是否合格』（验收文件，已把"是-最终用户"等归一）

口径（Rex 2026-12-02 + D16）：
- 分母＝财务**已给结论**的提交数（合格+不合格）；流程中空白（未结论）不进分母；
- 凡值以"是"开头判合格，"否"判不合格，其余视为未结论；
- 同一 BI-履约ID 当月多次交接：若结论冲突以**交接日期最晚**的最终结果为准
  （202606 实测同组无是/否冲突，去重与否结果一致；引擎保留该归并以符合字典）。
- 黄金锚点：交接统计!C5 确收合格率 ≈ 0.9688（按交接记录行口径）。
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable, Optional


def _verdict(raw: Any) -> Optional[str]:
    """是→Y；否→N；空白/其他未结论→None。"""
    s = "" if raw is None else str(raw).strip()
    if not s:
        return None
    if s.startswith("是"):
        return "Y"
    if s == "否":
        return "N"
    return None


def _dedup_final(rows: Iterable[dict]) -> list[str]:
    """同一(month,grp) 多次交接取交接日期最晚的结论；无 grp 时每行独立。"""
    groups: dict[tuple, list] = defaultdict(list)
    standalone: list[str] = []
    for r in rows:
        v = _verdict(r.get("accept_raw"))
        if v is None:
            # 未结论也保留占位，但若该组后有结论会被覆盖
            key = (r.get("month", ""), r.get("grp", ""))
            if r.get("grp"):
                groups[key].append((r.get("handover_date", ""), None))
            continue
        if r.get("grp"):
            groups[(r.get("month", ""), r.get("grp"))].append(
                (r.get("handover_date", ""), v))
        else:
            standalone.append(v)
    finals = list(standalone)
    for key, items in groups.items():
        concluded = [v for _, v in items if v is not None]
        if not concluded:
            continue                      # 整组未结论 → 不进分母
        if len(set(concluded)) == 1:
            finals.append(concluded[0])
        else:
            # 结论冲突：取交接日期最晚者（最终结果）
            items_sorted = sorted(
                [it for it in items if it[1] is not None],
                key=lambda x: x[0] or "")
            finals.append(items_sorted[-1][1])
    return finals


def quality_rate(rows: Iterable[dict], dedup: bool = False) -> dict:
    """合格率。dedup=False（默认，对齐黄金按交接记录行）；True 按 BI 最终结果归并。"""
    rows = list(rows)
    if dedup:
        verdicts = _dedup_final(rows)
    else:
        verdicts = [v for r in rows if (v := _verdict(r.get("accept_raw"))) is not None]
    decided = len(verdicts)
    passed = sum(1 for v in verdicts if v == "Y")
    return {
        "passed": passed,
        "decided": decided,
        "concluded_total_rows": len(rows),
        "rate": round(passed / decided, 6) if decided else None,
    }


def combined_rate(confirm_rows: Iterable[dict], accept_rows: Iterable[dict],
                  dedup: bool = False) -> dict:
    """KPI3：交付邮件 + 验收文件 合并材料合格率（等权按提交条数）。"""
    c = quality_rate(confirm_rows, dedup=dedup)
    a = quality_rate(accept_rows, dedup=dedup)
    passed = c["passed"] + a["passed"]
    decided = c["decided"] + a["decided"]
    return {
        "confirm": c, "accept": a,
        "passed": passed, "decided": decided,
        "rate": round(passed / decided, 6) if decided else None,
    }
