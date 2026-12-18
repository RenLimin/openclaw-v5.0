"""O6 反馈归集：kb_feedback → 结构化"知识库优化需求清单"。

设计取舍（见 DESIGN-DETAIL-business-ontology-O6-v1.0）：
- 纯 SQL 聚合，不依赖 embedding/numpy——0 数据上空算法无价值，先用确定性归集；
- 输出 JSON 可被人读、也可被后续 O6.1 转为治理候选（仍走人确认，不直写）；
- 反馈只生成需求，绝不自动改事实。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ai_kb.db import AIKB

NEGATIVE_TYPES = ("not_useful", "incorrect")


def _counts_by_type(db: AIKB, domain_id: int) -> Dict[str, int]:
    rows = db.execute(
        "SELECT feedback_type, COUNT(*) n FROM kb_feedback "
        "WHERE domain_id = ? GROUP BY feedback_type",
        (domain_id,),
    ).fetchall()
    return {r["feedback_type"]: r["n"] for r in rows}


def _low_score_entities(db: AIKB, domain_id: int,
                        threshold: int) -> List[Dict[str, Any]]:
    """负评聚合到对象（含名称，便于人工定题）。"""
    rows = db.execute(
        """
        SELECT e.id, e.name, e.entity_type, e.code,
               COUNT(CASE WHEN f.feedback_type = 'incorrect' THEN 1 END) incorrect_n,
               COUNT(CASE WHEN f.feedback_type = 'not_useful' THEN 1 END) not_useful_n,
               COUNT(*) total_n
        FROM kb_feedback f
        JOIN entity e ON e.id = f.entity_id
        WHERE f.domain_id = ?
          AND f.feedback_type IN ('not_useful', 'incorrect')
        GROUP BY e.id
        HAVING (incorrect_n + not_useful_n) >= ?
        ORDER BY incorrect_n DESC, not_useful_n DESC
        """,
        (domain_id, threshold),
    ).fetchall()
    return [dict(r) for r in rows]


def _incorrect_details(db: AIKB, domain_id: int,
                       limit: int) -> List[Dict[str, Any]]:
    """事实性错误明细——最高优先级，保留 query/answer 摘要与备注。"""
    rows = db.execute(
        """
        SELECT id, query_text, answer_text, feedback_comment,
               entity_id, doc_id, user_id, created_at
        FROM kb_feedback
        WHERE domain_id = ? AND feedback_type = 'incorrect'
        ORDER BY id DESC LIMIT ?
        """,
        (domain_id, limit),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for col in ("query_text", "answer_text", "feedback_comment"):
            if d.get(col) and len(d[col]) > 280:
                d[col] = d[col][:280] + "…"
        out.append(d)
    return out


def _negative_comments(db: AIKB, domain_id: int,
                       limit: int) -> List[Dict[str, Any]]:
    """负评备注原始流（人工定题素材）。"""
    rows = db.execute(
        """
        SELECT id, feedback_type, query_text, feedback_comment,
               entity_id, user_id, created_at
        FROM kb_feedback
        WHERE domain_id = ? AND feedback_type IN ('not_useful', 'incorrect')
          AND feedback_comment IS NOT NULL AND TRIM(feedback_comment) <> ''
        ORDER BY id DESC LIMIT ?
        """,
        (domain_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def build_optimization_report(
    db: AIKB,
    domain_id: int,
    *,
    threshold: int = 1,
    detail_limit: int = 50,
) -> Dict[str, Any]:
    """产出某域的"知识库优化需求清单"。

    返回结构：
    {
      domain_id, total, counts,
      low_score_entities: [...],   # 负评聚合对象（需求热点）
      incorrect: [...],            # 事实错误明细（最高优先级）
      negative_comments: [...],    # 带备注的负评流
      generated_at
    }
    无数据时各列表为空，不报错（验收标准 3）。
    """
    counts = _counts_by_type(db, domain_id)
    total = sum(counts.values())
    return {
        "domain_id": domain_id,
        "total": total,
        "counts": counts,
        "low_score_entities": _low_score_entities(db, domain_id, threshold),
        "incorrect": _incorrect_details(db, domain_id, detail_limit),
        "negative_comments": _negative_comments(db, domain_id, detail_limit),
        "generated_at": db.get_now(),
    }
