"""跨域类型化 Link 管线（business-ontology O3）：候选 → 人确认 → kb_relation 边。

DESIGN-DETAIL-business-ontology-O3-v1.0。

流程：
    stage_link   ：提出 link 候选（pending），经 O1 registry fail-closed 校验
    confirm_link ：人工确认 → 幂等落 kb_relation（去重防重复边），溯源入 metadata
    reject_link  ：驳回（不落边）
    list_links   ：确认队列

设计约束：
- 端点 pair 必须通过 O1 registry.validate_relation（未注册/非法 pair 全拒）。
- references 等带 evidence_fields 的 link，证据字段必填（validate_relation_metadata）。
- link 端点必须是 O2 confirmed 正式对象（按 (domain_id, code) 解析），禁止连悬空对象。
- kb_relation 无唯一约束 → 写入层 (subject_id, relation_type, object_id) 精确去重。
- link 可跨 domain（subject_domain_id != object_domain_id），这是与对象 O2 的本质区别。
- 不侵入 graphrag.add_relation 的裸写路径；对象间边只经本管线落库。
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Mapping, Optional

from .object_registry import ObjectRegistry, RegistryError

_VALID_STATUSES = ("pending", "confirmed", "rejected")


class LinkifyError(ValueError):
    """Link 流程非法操作（候选不存在/状态不符/端点未确认/证据缺失）。"""


def _now(db) -> str:
    return db.get_now()


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _validate_evidence(evidence: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    if not isinstance(evidence, Mapping) or not evidence:
        raise LinkifyError("evidence 必为非空映射（至少含 source）")
    if not evidence.get("source"):
        raise LinkifyError("evidence.source 必填（溯源出处）")
    return dict(evidence)


def _find_entity_by_key(db, domain_id: int, object_type: str, code: str):
    """O4.5：按 (domain_id, entity_type, code) 解析正式对象。

    类型作用域身份：必须带 entity_type，防同域跨类型共码（SKU/product）误判。
    """
    return db.execute(
        "SELECT id, entity_type, status FROM entity "
        "WHERE domain_id=? AND entity_type=? AND code=?",
        (domain_id, object_type, code),
    ).fetchone()


def _resolve_endpoint(db, domain_id: int, object_type: str, object_key: str) -> Dict[str, Any]:
    ent = _find_entity_by_key(db, domain_id, object_type, object_key)
    if ent is None:
        raise LinkifyError(
            f"端点对象不存在：domain={domain_id} type={object_type} key={object_key}；"
            "link 只能连 O2 confirmed 正式对象"
        )
    if ent["entity_type"] != object_type:
        raise LinkifyError(
            f"端点类型不匹配：{object_key} 实际 entity_type={ent['entity_type']}，"
            f"声明 {object_type}"
        )
    if ent["status"] == "expired":
        raise LinkifyError(f"端点对象 {object_key} 已 expired，禁止连边")
    return {"id": ent["id"]}


def _validate_pair(db, registry: ObjectRegistry, *, subject, relation_type, object):
    """stage/confirm 共用：fail-closed 校验 + 端点必须是正式对象。"""
    registry.validate_relation(subject["type"], relation_type, object["type"])
    subj = _resolve_endpoint(db, subject["domain_id"], subject["type"], subject["key"])
    obj = _resolve_endpoint(db, object["domain_id"], object["type"], object["key"])
    return subj["id"], obj["id"]


def stage_link(
    db,
    registry: ObjectRegistry,
    *,
    subject: Mapping[str, Any],   # {domain_id, type, key}
    relation_type: str,
    object: Mapping[str, Any],    # {domain_id, type, key}
    evidence: Optional[Mapping[str, Any]] = None,
    proposer: str = "manual",
) -> int:
    """提出 link 候选（幂等 upsert）。非法 pair/缺溯源/端点未确认 → 拒绝。

    已是 confirmed 的 link 受保护，不能被重新 stage（防覆盖已确认边）。
    返回 link_candidate.id。
    """
    subject = dict(subject)
    object = dict(object)
    for side, name in ((subject, "subject"), (object, "object")):
        for f in ("domain_id", "type", "key"):
            if not side.get(f):
                raise LinkifyError(f"{name}.{f} 必填")
    ev = _validate_evidence(evidence)

    # fail-closed：端点 pair → 溯源字段 → 端点必须是正式对象
    registry.validate_relation(subject["type"], relation_type, object["type"])
    registry.validate_relation_metadata(relation_type, ev)
    subj_id, obj_id = _validate_pair(
        db, registry, subject=subject, relation_type=relation_type, object=object
    )

    # confirmed link 受保护
    row = db.execute(
        "SELECT id, status FROM link_candidate "
        "WHERE subject_domain_id=? AND subject_type=? AND subject_key=? "
        "AND relation_type=? AND object_domain_id=? AND object_type=? AND object_key=?",
        (subject["domain_id"], subject["type"], subject["key"], relation_type,
         object["domain_id"], object["type"], object["key"]),
    ).fetchone()
    if row and row["status"] == "confirmed":
        raise LinkifyError(
            f"link 候选已确认（id={row['id']}），禁止覆盖；如需变更请走新一轮修订"
        )

    if row:
        cid = row["id"]
        db.execute(
            "UPDATE link_candidate SET evidence_json=?, proposer=?, "
            "status='pending', reject_reason=NULL, created_at=? WHERE id=?",
            (_dump(ev), proposer, _now(db), cid),
        )
        db.commit()
        return cid

    cur = db.execute(
        "INSERT INTO link_candidate (subject_domain_id, subject_type, subject_key, "
        "relation_type, object_domain_id, object_type, object_key, evidence_json, "
        "status, proposer, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (subject["domain_id"], subject["type"], subject["key"], relation_type,
         object["domain_id"], object["type"], object["key"], _dump(ev),
         "pending", proposer, _now(db)),
    )
    db.commit()
    return cur.lastrowid


def confirm_link(
    db,
    registry: ObjectRegistry,
    *,
    candidate_id: int,
    confirmed_by: str,
) -> Dict[str, Any]:
    """确认 link 候选 → 幂等落 kb_relation（去重防重复边）。

    重跑全部校验（防 schema/端点漂移）；同一边已存在则复用，不重复插。
    """
    cand = db.execute(
        "SELECT * FROM link_candidate WHERE id=?", (candidate_id,)
    ).fetchone()
    if cand is None:
        raise LinkifyError(f"link 候选不存在：id={candidate_id}")
    if cand["status"] == "confirmed":
        raise LinkifyError(f"link 候选 {candidate_id} 已确认，不能重复确认")
    if cand["status"] == "rejected":
        raise LinkifyError(f"link 候选 {candidate_id} 已驳回，不能确认")

    subject = {"domain_id": cand["subject_domain_id"], "type": cand["subject_type"],
               "key": cand["subject_key"]}
    object = {"domain_id": cand["object_domain_id"], "type": cand["object_type"],
              "key": cand["object_key"]}
    relation_type = cand["relation_type"]
    evidence = json.loads(cand["evidence_json"])

    # confirm 时重跑校验，防 schema/端点漂移
    subj_id, obj_id = _validate_pair(
        db, registry, subject=subject, relation_type=relation_type, object=object
    )
    registry.validate_relation_metadata(relation_type, evidence)

    from ai_kb.graphrag import GraphRAG
    graph = GraphRAG(db)

    # 应用层幂等去重：同一边已存在则复用（kb_relation 无唯一约束）
    existing = db.execute(
        "SELECT id FROM kb_relation WHERE subject_id=? AND relation_type=? AND object_id=?",
        (subj_id, relation_type, obj_id),
    ).fetchone()
    if existing:
        relation_id = existing["id"]
        created = False
    else:
        meta = {
            "evidence": evidence,
            "confirmed_by": confirmed_by,
            "candidate_id": candidate_id,
        }
        relation_id = graph.add_relation(
            subject["type"], subj_id, relation_type,
            object["type"], obj_id,
            metadata=_dump(meta),
        )
        created = True

    db.execute(
        "UPDATE link_candidate SET status='confirmed', confirmed_by=?, confirmed_at=? "
        "WHERE id=?",
        (confirmed_by, _now(db), candidate_id),
    )
    db.commit()
    return {
        "candidate_id": candidate_id,
        "relation_id": relation_id,
        "subject_key": subject["key"],
        "relation_type": relation_type,
        "object_key": object["key"],
        "created": created,
    }


def reject_link(
    db, *, candidate_id: int, rejected_by: str, reason: str
) -> None:
    cand = db.execute(
        "SELECT id, status FROM link_candidate WHERE id=?", (candidate_id,)
    ).fetchone()
    if cand is None:
        raise LinkifyError(f"link 候选不存在：id={candidate_id}")
    if cand["status"] == "confirmed":
        raise LinkifyError("已确认 link 不能驳回（须走新一轮修订）")
    db.execute(
        "UPDATE link_candidate SET status='rejected', reject_reason=?, confirmed_by=? "
        "WHERE id=?",
        (reason, rejected_by, candidate_id),
    )
    db.commit()


def list_links(
    db, *, status: Optional[str] = None
) -> List[Dict[str, Any]]:
    if status is not None and status not in _VALID_STATUSES:
        raise LinkifyError(f"非法 status {status!r}；合法 {_VALID_STATUSES}")
    sql = (
        "SELECT id, subject_domain_id, subject_type, subject_key, relation_type, "
        "object_domain_id, object_type, object_key, status, proposer, created_at, "
        "confirmed_by, confirmed_at, reject_reason "
        "FROM link_candidate"
    )
    args: List[Any] = []
    if status:
        sql += " WHERE status=?"
        args.append(status)
    sql += " ORDER BY id"
    return [dict(r) for r in db.execute(sql, args).fetchall()]
