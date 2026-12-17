"""对象化管线（business-ontology O2）：档案 → 候选 → 人确认 → 正式对象。

DESIGN-DETAIL-business-ontology-O2-v1.0。

流程：
    stage_candidate  ：结构化源提出候选（pending），经 O1 registry fail-closed 校验
    confirm_candidate：人工确认 → 幂等落 entity/entity_attr，溯源入 entity.metadata
    reject_candidate ：驳回（不落正式对象）
    list_candidates   ：确认队列

设计约束：
- LLM 自动抽取不在 O2（留 O4）；候选来自显式结构化源（如 PDL 台账导入）。
- stage 与 confirm 都重跑 registry 校验，防 schema 漂移造成脏写。
- 档案溯源以 evidence 指针存 entity.metadata（source_doc_id + chunk span）；
  业务对象之间的 kb_relation 边属 O3，O2 不写，避免 document/doc_asset 口径混淆。
- 不侵入 ingest_single_file，对象化是独立显式通道。
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Mapping, Optional

from .object_registry import ObjectRegistry, RegistryError

_VALID_STATUSES = ("pending", "confirmed", "rejected")


class ObjectifyError(ValueError):
    """对象化流程非法操作（候选不存在/状态不符/证据缺失）。"""


def _now(db) -> str:
    return db.get_now()


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _validate_evidence(evidence: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    if not isinstance(evidence, Mapping) or not evidence:
        raise ObjectifyError("evidence 必为非空映射（至少含 source/grade）")
    if not evidence.get("source"):
        raise ObjectifyError("evidence.source 必填（溯源出处）")
    return dict(evidence)


def stage_candidate(
    db,
    registry: ObjectRegistry,
    *,
    domain_id: int,
    object_type: str,
    object_key: str,
    display_name: str,
    attrs: Optional[Mapping[str, Any]] = None,
    evidence: Optional[Mapping[str, Any]] = None,
    source_doc_id: Optional[int] = None,
    proposer: str = "manual",
    instance_status: str = "active",
) -> int:
    """提出候选（幂等 upsert）。未注册类型/越界属性 → RegistryError。

    已是 confirmed 的候选受保护，不能被重新 stage（防覆盖已确认事实）。
    返回 obj_candidate.id。
    """
    attrs = dict(attrs or {})
    ev = _validate_evidence(evidence)

    # fail-closed：写入注册层认可的类型 + 属性子集 + 合法实例状态
    # 有效实例状态：attrs.status 优先（注册属性含 status 时），否则取显式参数
    registry.require_object_type(object_type)
    registry.validate_entity_attrs(object_type, attrs)
    effective_status = str(attrs["status"]) if "status" in attrs else instance_status
    registry.validate_instance_status(object_type, effective_status)

    if not object_key or not display_name:
        raise ObjectifyError("object_key 与 display_name 必填")

    row = db.execute(
        "SELECT id, status FROM obj_candidate "
        "WHERE domain_id=? AND object_type=? AND object_key=?",
        (domain_id, object_type, object_key),
    ).fetchone()

    if row and row["status"] == "confirmed":
        raise ObjectifyError(
            f"候选 {object_type}/{object_key} 已确认（id={row['id']}），禁止覆盖；"
            "如需变更请走新一轮对象修订"
        )

    if row:
        cid = row["id"]
        db.execute(
            "UPDATE obj_candidate SET display_name=?, attrs_json=?, evidence_json=?, "
            "source_doc_id=?, proposer=?, status='pending', reject_reason=NULL, "
            "created_at=? WHERE id=?",
            (display_name, _dump(attrs), _dump(ev), source_doc_id,
             proposer, _now(db), cid),
        )
        db.commit()
        return cid

    cur = db.execute(
        "INSERT INTO obj_candidate (domain_id, object_type, object_key, display_name, "
        "attrs_json, evidence_json, source_doc_id, status, proposer, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            domain_id, object_type, object_key, display_name,
            _dump(attrs), _dump(ev), source_doc_id, "pending", proposer, _now(db),
        ),
    )
    db.commit()
    return cur.lastrowid


def _find_entity_by_code(db, domain_id: int, object_type: str, code: str):
    """O4.5：按 (domain_id, entity_type, code) 解析正式对象。

    类型作用域身份——不同类型允许同码（SKU 与 product 共码合法），
    故必须带 entity_type，不能只按 (domain_id, code)（同域共码会误判）。
    """
    return db.execute(
        "SELECT id FROM entity WHERE domain_id=? AND entity_type=? AND code=?",
        (domain_id, object_type, code),
    ).fetchone()


def confirm_candidate(
    db,
    registry: ObjectRegistry,
    *,
    domain_id: int,
    candidate_id: int,
    confirmed_by: str,
) -> Dict[str, Any]:
    """确认候选 → 幂等落正式对象（entity + entity_attr + metadata.evidence）。"""
    cand = db.execute(
        "SELECT * FROM obj_candidate WHERE id=? AND domain_id=?",
        (candidate_id, domain_id),
    ).fetchone()
    if cand is None:
        raise ObjectifyError(f"候选不存在：id={candidate_id} domain={domain_id}")
    if cand["status"] == "confirmed":
        raise ObjectifyError(f"候选 {candidate_id} 已确认，不能重复确认")
    if cand["status"] == "rejected":
        raise ObjectifyError(f"候选 {candidate_id} 已驳回，不能确认")

    object_type = cand["object_type"]
    object_key = cand["object_key"]
    attrs: Dict[str, Any] = json.loads(cand["attrs_json"] or "{}")
    evidence: Dict[str, Any] = json.loads(cand["evidence_json"])

    # 实例状态取 attrs.status（注册属性含 status 时），否则 active
    instance_status = str(attrs.get("status", "active"))

    # confirm 时重跑校验，防 schema 漂移
    registry.require_object_type(object_type)
    registry.validate_entity_attrs(object_type, attrs)
    registry.validate_instance_status(object_type, instance_status)

    meta = {
        "ontology": {
            "object_type": object_type,
            "confirmed_by": confirmed_by,
            "candidate_id": candidate_id,
            "source_doc_id": cand["source_doc_id"],
            "evidence": evidence,
        }
    }

    existing = _find_entity_by_code(db, domain_id, object_type, object_key)
    if existing:
        entity_id = existing["id"]
        db.update_entity(
            entity_id,
            entity_type=object_type,
            name=cand["display_name"],
            status=instance_status,
            metadata=_dump(meta),
        )
        created = False
    else:
        entity_id = db.create_entity(
            domain_id=domain_id,
            collection_id=None,
            entity_type=object_type,
            family=object_type,
            name=cand["display_name"],
            aliases=None,
            code=object_key,
            version_latest=None,
            status=instance_status,
            summary=None,
            metadata=_dump(meta),
        )
        created = True

    for k, v in attrs.items():
        db.set_entity_attr(entity_id, k, "" if v is None else str(v),
                           attr_type=type(v).__name__ if v is not None else "null")

    db.execute(
        "UPDATE obj_candidate SET status='confirmed', confirmed_by=?, confirmed_at=? "
        "WHERE id=?",
        (confirmed_by, _now(db), candidate_id),
    )
    db.commit()
    return {
        "candidate_id": candidate_id,
        "entity_id": entity_id,
        "object_type": object_type,
        "object_key": object_key,
        "created": created,
    }


def reject_candidate(
    db, *, domain_id: int, candidate_id: int, rejected_by: str, reason: str
) -> None:
    cand = db.execute(
        "SELECT id, status FROM obj_candidate WHERE id=? AND domain_id=?",
        (candidate_id, domain_id),
    ).fetchone()
    if cand is None:
        raise ObjectifyError(f"候选不存在：id={candidate_id}")
    if cand["status"] == "confirmed":
        raise ObjectifyError("已确认候选不能驳回（须走对象修订流程）")
    db.execute(
        "UPDATE obj_candidate SET status='rejected', reject_reason=?, confirmed_by=? "
        "WHERE id=?",
        (reason, rejected_by, candidate_id),
    )
    db.commit()


def list_candidates(
    db, *, domain_id: int, status: Optional[str] = None
) -> List[Dict[str, Any]]:
    if status is not None and status not in _VALID_STATUSES:
        raise ObjectifyError(f"非法 status {status!r}；合法 {_VALID_STATUSES}")
    sql = (
        "SELECT id, object_type, object_key, display_name, status, proposer, "
        "source_doc_id, created_at, confirmed_by, confirmed_at, reject_reason "
        "FROM obj_candidate WHERE domain_id=?"
    )
    args: List[Any] = [domain_id]
    if status:
        sql += " AND status=?"
        args.append(status)
    sql += " ORDER BY id"
    return [dict(r) for r in db.execute(sql, args).fetchall()]
