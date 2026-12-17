"""自动提议（business-ontology O4）：机器提议 → staging → 人确认。

DESIGN-DETAIL-business-ontology-O4-v1.0。

确定性优先：用"已确认对象词典"做实体提及识别（entity linking），同证据窗口
共现的两个对象，用其类型组合反查 O1 注册表，唯一命中注册 pair 才提议一条
pending link。零 LLM 依赖、可解释、可回归；LLM 仅留可插拔后端位（默认不开）。

铁律：
- 机器只产 pending 候选，绝不自动落正式 entity/kb_relation（人 confirm）。
- 关系类型由两端类型组合反查注册表：零个或多个匹配都不提议（fail-closed）。
- 提议端点只能是 confirmed 正式对象（词典只含 confirmed 对象）。
- 同一证据重复扫描幂等，靠 O2/O3 staging 唯一约束 + confirmed 保护去重。
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .object_registry import ObjectRegistry, RegistryError
from . import linkify as _linkify
from . import objectify as _objectify


# ---------------- 对象提及识别（entity linking） ----------------

def _word_pattern(name: str) -> str:
    """ASCII 名称加边界环视，避免子串误命中；含非 ASCII（中文）直接匹配。"""
    esc = re.escape(name)
    if re.fullmatch(r"[A-Za-z0-9_.\- ]+", name):
        return r"(?<![A-Za-z0-9])" + esc + r"(?![A-Za-z0-9])"
    return esc


def load_object_dictionary(db, domain_ids: Optional[Sequence[int]] = None) -> List[Dict[str, Any]]:
    """拉取 confirmed/active 正式对象作为提及词典（绝不含未确认对象）。

    返回 [{domain_id, object_type, object_key, name, alias}]，
    name 与每个 alias 各占一条（alias 便于别名命中）。
    """
    sql = (
        "SELECT id, domain_id, entity_type, name, aliases, code, status "
        "FROM entity WHERE code IS NOT NULL"
    )
    args: List[Any] = []
    if domain_ids:
        sql += " AND domain_id IN (%s)" % ",".join("?" * len(domain_ids))
        args.extend(domain_ids)
    entries: List[Dict[str, Any]] = []
    for row in db.execute(sql, args).fetchall():
        # 词典只收非 expired 的正式对象
        if row["status"] == "expired":
            continue
        names = [row["name"]]
        try:
            al = json.loads(row["aliases"]) if row["aliases"] else []
            if isinstance(al, list):
                names.extend(str(a) for a in al if a)
        except (json.JSONDecodeError, TypeError):
            pass
        for nm in names:
            nm = (nm or "").strip()
            if nm:
                entries.append({
                    "domain_id": row["domain_id"],
                    "object_type": row["entity_type"],
                    "object_key": row["code"],
                    "name": nm,
                })
    return entries


def link_mentions(
    db,
    registry: ObjectRegistry,
    *,
    text: str,
    domain_ids: Optional[Sequence[int]] = None,
) -> List[Dict[str, Any]]:
    """识别文本中的已确认对象提及。最长匹配优先，去重叠，按出现位置排序。"""
    dictionary = load_object_dictionary(db, domain_ids)
    # 长名优先，避免短名遮蔽长名
    dictionary.sort(key=lambda e: len(e["name"]), reverse=True)

    spans: List[Dict[str, Any]] = []
    occupied: List[Tuple[int, int]] = []

    def _overlaps(s: int, e: int) -> bool:
        return any(not (e <= os_ or s >= oe_) for os_, oe_ in occupied)

    for ent in dictionary:
        pat = _word_pattern(ent["name"])
        for m in re.finditer(pat, text, re.IGNORECASE):
            s, e = m.start(), m.end()
            if _overlaps(s, e):
                continue
            occupied.append((s, e))
            spans.append({
                "domain_id": ent["domain_id"],
                "object_type": ent["object_type"],
                "object_key": ent["object_key"],
                "name": ent["name"],
                "start": s,
                "end": e,
            })
    spans.sort(key=lambda x: x["start"])
    return spans


# ---------------- link pair 反查（fail-closed） ----------------

def _resolve_link_type(
    registry: ObjectRegistry, type_a: str, type_b: str
) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """由两端类型组合反查唯一 active link_type，并定方向。

    返回 (relation_type, subject_kind, object_kind, reason)；
    subject_kind/object_kind ∈ {'a','b'} 标识方向。
    零个或多个（含双向都有）匹配 → (None, None, None, reason)。
    """
    active = [lt for lt in registry.list_link_types() if lt.status == "active"]

    ab = [lt.code for lt in active if lt.allows_endpoints(type_a, type_b)]
    ba = [lt.code for lt in active if lt.allows_endpoints(type_b, type_a)]

    # 仅单向唯一命中才提议；双向都有 = 歧义
    if len(ab) == 1 and not ba:
        return ab[0], "a", "b", None  # type: ignore[return-value]
    if len(ba) == 1 and not ab:
        return ba[0], "b", "a", None  # type: ignore[return-value]
    if not ab and not ba:
        return None, None, None, "no_registered_pair"
    return None, None, None, "ambiguous_pair"


# ---------------- link 自动提议 ----------------

def propose_links_from_text(
    db,
    registry: ObjectRegistry,
    *,
    text: str,
    source_doc_id: int,
    chunk_span: str,
    domain_ids: Optional[Sequence[int]] = None,
    proposer: str = "auto",
    evidence_grade: str = "C",
) -> Dict[str, Any]:
    """同证据窗口内共现对象 → 反查注册 pair → 提议 pending link 候选。

    不写 kb_relation；任何产出经 linkify.stage_link 的 fail-closed 校验。
    """
    mentions = link_mentions(db, registry, text=text, domain_ids=domain_ids)

    staged: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    seen_pairs: set = set()

    for i in range(len(mentions)):
        for j in range(i + 1, len(mentions)):
            a, b = mentions[i], mentions[j]
            # 同一对象不与自身配对
            if (a["domain_id"], a["object_key"]) == (b["domain_id"], b["object_key"]):
                continue
            rel, sk, ok, reason = _resolve_link_type(
                registry, a["object_type"], b["object_type"]
            )
            if rel is None:
                if reason == "no_registered_pair":
                    skipped.append({
                        "a": a["object_key"], "b": b["object_key"],
                        "reason": "no_registered_pair",
                    })
                else:
                    skipped.append({
                        "a": a["object_key"], "b": b["object_key"],
                        "reason": "ambiguous_pair",
                    })
                continue

            subj = a if sk == "a" else b
            obj = b if ok == "b" else a
            dedup_key = (subj["domain_id"], subj["object_type"], subj["object_key"],
                         rel, obj["domain_id"], obj["object_type"], obj["object_key"])
            if dedup_key in seen_pairs:
                continue
            seen_pairs.add(dedup_key)

            evidence = {
                "source": f"auto:doc{source_doc_id}:chunk{chunk_span}",
                "grade": evidence_grade,
                "evidence_doc_id": source_doc_id,
                "chunk_span": str(chunk_span),
            }
            try:
                cid = _linkify.stage_link(
                    db, registry,
                    subject={"domain_id": subj["domain_id"], "type": subj["object_type"],
                             "key": subj["object_key"]},
                    relation_type=rel,
                    object={"domain_id": obj["domain_id"], "type": obj["object_type"],
                            "key": obj["object_key"]},
                    evidence=evidence, proposer=proposer,
                )
                staged.append({"candidate_id": cid, "relation_type": rel,
                               "subject_key": subj["object_key"],
                               "object_key": obj["object_key"]})
            except _linkify.LinkifyError as e:
                skipped.append({"a": subj["object_key"], "b": obj["object_key"],
                                "relation_type": rel, "reason": f"protected:{e}"})
            except RegistryError as e:
                skipped.append({"a": subj["object_key"], "b": obj["object_key"],
                                "relation_type": rel, "reason": f"rejected:{e}"})

    return {"staged": staged, "skipped": skipped,
            "mention_count": len(mentions)}


# ---------------- object 自动提议（辅助） ----------------

def propose_objects_from_text(
    db,
    registry: ObjectRegistry,
    *,
    domain_id: int,
    object_type: str,
    text: str,
    pattern: str,
    source: str = "auto",
    proposer: str = "auto",
) -> Dict[str, Any]:
    """从文本按显式正则抽"疑似新对象"编号，去重后提 pending 对象候选。

    仅当该 key 既无 confirmed entity 也无既有候选时才提议。
    """
    registry.require_object_type(object_type)
    staged: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    seen: set = set()

    for m in re.finditer(pattern, text):
        key = m.group(0).strip()
        if key in seen:
            continue
        seen.add(key)

        if _objectify._find_entity_by_code(db, domain_id, object_type, key) is not None:
            skipped.append({"key": key, "reason": "entity_exists"})
            continue
        existing = db.execute(
            "SELECT id, status FROM obj_candidate WHERE domain_id=? "
            "AND object_type=? AND object_key=?",
            (domain_id, object_type, key),
        ).fetchone()
        if existing is not None:
            skipped.append({"key": key, "reason": "candidate_exists"})
            continue

        try:
            cid = _objectify.stage_candidate(
                db, registry, domain_id=domain_id, object_type=object_type,
                object_key=key, display_name=key, attrs={},
                evidence={"source": source, "grade": "C"}, proposer=proposer,
            )
            staged.append({"candidate_id": cid, "object_key": key})
        except (RegistryError, _objectify.ObjectifyError) as e:
            skipped.append({"key": key, "reason": f"rejected:{e}"})

    return {"staged": staged, "skipped": skipped}


# ---------------- 批处理 ----------------

def propose_from_doc(
    db,
    registry: ObjectRegistry,
    *,
    doc_id: int,
    domain_ids: Optional[Sequence[int]] = None,
    proposer: str = "auto",
) -> Dict[str, Any]:
    """逐 chunk 扫描档案，自动提议 link。只读档案 + 只写 link_candidate。"""
    doc = db.execute("SELECT id FROM doc_asset WHERE id=?", (doc_id,)).fetchone()
    if doc is None:
        raise ValueError(f"doc_asset 不存在：id={doc_id}")

    chunks = db.get_chunks_by_doc(doc_id, limit=10000)
    total_staged: List[Dict[str, Any]] = []
    total_skipped: List[Dict[str, Any]] = []
    for ch in chunks:
        rep = propose_links_from_text(
            db, registry, text=ch["text"], source_doc_id=doc_id,
            chunk_span=str(ch["chunk_index"]), domain_ids=domain_ids,
            proposer=proposer,
        )
        total_staged.extend(rep["staged"])
        total_skipped.extend(rep["skipped"])

    # staged 去重计数（同一候选可能跨 chunk 命中，stage_link 已幂等返回同 id）
    unique_ids = {s["candidate_id"] for s in total_staged}
    return {
        "doc_id": doc_id,
        "chunks_scanned": len(chunks),
        "staged": total_staged,
        "staged_unique": len(unique_ids),
        "skipped": total_skipped,
    }
