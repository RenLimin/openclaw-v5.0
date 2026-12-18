"""business-ontology O5：entity 图谱 → ont_identity 单向投影（方案 A）。

把 O2–O4.5 已确认（confirmed）的 entity 幂等镜像为 ont_identity 行，
使既有 Proposal Gate（封闭世界只读 ont_identity）能对图谱对象提动作。

铁律：
- 只投影 status=confirmed 的 entity；pending/rejected 候选绝不投影
  （封闭世界 = 只有人确认过的对象可被操作）。
- 单向：entity 是 SSOT；ont_identity 是镜像。投影可随时 drop 重建。
- 幂等：重复 reconcile 结果一致，零重复行。
- canonical_key = entity.code；跨类型共码由 (domain, type, key) 唯一天然区分。
- 合同域直接注册的 ont_identity（无对应 entity）不受影响，原样保留。
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from .object_registry import ObjectRegistry


class ProjectionError(Exception):
    pass


def _metadata_for(
    entity: Dict[str, Any],
    registry: ObjectRegistry,
    projected_at: str,
    existing_md: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """镜像 metadata：entity 指针 + 状态 + 权威源 + 证据等级。

    existing_md：已有镜像时保留原 projected_at（幂等：时间戳不随每次
    reconcile 刷新，避免虚假 updated）。
    """
    ot = registry.require_object_type(entity["entity_type"])
    sor = ot.authoritative_source if ot else "unknown"
    return {
        "entity_id": entity["id"],
        "entity_type": entity["entity_type"],
        "status": entity["status"],
        "authoritative_source": sor,
        "projected_at": (existing_md or {}).get("projected_at") or projected_at,
        "evidence_grade": "A",
        "source": f"projection:entity#{entity['id']}",
    }


def project_entity(
    db,
    registry: ObjectRegistry,
    entity_id: int,
    *,
    projected_at: Optional[str] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """投影单个已确认 entity → ont_identity（幂等 upsert）。

    返回 {"action": "projected"|"updated"|"in_sync"|"skipped",
          "identity_id": int|None, "reason": str|None}
    """
    row = db.execute(
        "SELECT * FROM entity WHERE id = ?", (entity_id,),
    ).fetchone()
    if row is None:
        raise ProjectionError(f"entity not found: {entity_id}")
    entity = dict(row)

    etype = entity["entity_type"]
    code = entity.get("code") or ""
    if not code:
        return {
            "action": "skipped",
            "identity_id": None,
            "reason": "entity has no code (identity derived, not projectable)",
        }

    # 只投影"人确认过"的对象：obj_candidate.status=confirmed 且落库 entity。
    # （entity.status 是业务实例态如 active/retired，不是确认标记；
    #   确认标记在 obj_candidate.status，二者不可混。）
    cand = db.execute(
        "SELECT status FROM obj_candidate WHERE object_type=? AND object_key=? "
        "AND domain_id=? AND status='confirmed'",
        (etype, code, entity["domain_id"]),
    ).fetchone()
    if cand is None:
        return {
            "action": "skipped",
            "identity_id": None,
            "reason": f"entity {etype}:{code} has no confirmed candidate "
                      f"(pending/rejected/manual not projectable)",
        }

    ot = registry.require_object_type(etype)
    sor = ot.authoritative_source if ot else "unknown"
    domain_id = entity["domain_id"]

    # 已存在 → 更新镜像（幂等）；不存在 → 新建
    existing = db.execute(
        "SELECT * FROM ont_identity WHERE domain_id = ? AND object_type = ? "
        "AND canonical_key = ?",
        (domain_id, etype, code),
    ).fetchone()

    now = projected_at or db.get_now()
    existing_md = {}
    if existing is not None and existing["metadata"]:
        try:
            existing_md = json.loads(existing["metadata"])
        except json.JSONDecodeError:
            existing_md = {}
    md = _metadata_for(entity, registry, now, existing_md)

    if dry_run:
        return {
            "action": "in_sync" if existing else "projected",
            "identity_id": existing["id"] if existing else None,
            "reason": "dry-run",
        }

    if existing is not None:
        # 幂等：内容未变 → in_sync（不写库）；仅 metadata 镜像漂移 → updated
        new_md = json.dumps(md, ensure_ascii=False)
        changed = (
            existing["status"] != entity["status"]
            or existing["display_name"] != (entity.get("name") or code)
            or existing_md != md
        )
        if not changed:
            return {"action": "in_sync", "identity_id": existing["id"],
                    "reason": None}
        # 镜像更新：status + metadata 对齐（canonical_key/object_type 不可变）
        db.execute(
            "UPDATE ont_identity SET status = ?, metadata = ?, "
            "display_name = ?, updated_at = ? WHERE id = ?",
            (entity["status"], new_md,
             entity.get("name") or code, now, existing["id"]),
        )
        db.commit()
        return {"action": "updated", "identity_id": existing["id"],
                "reason": None}

    from .identity import IdentityService
    svc = IdentityService(db)
    identity_id = svc.register_identity(
        domain_id, etype, code, sor,
        display_name=entity.get("name") or code,
    )
    db.execute(
        "UPDATE ont_identity SET status = ?, metadata = ? WHERE id = ?",
        (entity["status"], json.dumps(md, ensure_ascii=False), identity_id),
    )
    # alias：原始 code（与 canonical 相同，供 resolve 命中）
    try:
        svc.add_alias(identity_id, sor, code, confidence=1.0)
    except Exception:
        # UNIQUE(source_system, source_key) 冲突 → 已存在，幂等忽略
        pass
    db.commit()
    return {"action": "projected", "identity_id": identity_id, "reason": None}


def reconcile_identities(
    db,
    registry: ObjectRegistry,
    domain_id: int,
    *,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """批量投影：domain 内全部已确认 entity → ont_identity。

    返回 {"projected", "updated", "in_sync", "skipped", "orphan",
          "identity_total", "entity_confirmed_total", "details"}。
    orphan = ont_identity 由投影产生但对应 entity 已不存在/被撤
    （报告，不自动删）。
    """
    entities = db.execute(
        "SELECT e.* FROM entity e JOIN obj_candidate c "
        "ON c.object_type = e.entity_type AND c.object_key = e.code "
        "AND c.domain_id = e.domain_id AND c.status = 'confirmed' "
        "WHERE e.domain_id = ? ORDER BY e.id",
        (domain_id,),
    ).fetchall()
    confirmed = list(entities)

    out: Dict[str, Any] = {
        "projected": [], "updated": [], "in_sync": [], "skipped": [],
        "orphan": [],
    }
    for e in confirmed:
        r = project_entity(
            db, registry, e["id"], dry_run=dry_run,
        )
        out[r["action"]].append({"entity_id": e["id"],
                                 "entity_type": e["entity_type"],
                                 "code": e["code"],
                                 "identity_id": r["identity_id"]})

    # 孤儿检测：投影产生的 identity 无对应已确认 entity
    if not dry_run:
        rows = db.execute(
            "SELECT * FROM ont_identity WHERE domain_id = ? "
            "AND metadata LIKE ?",
            (domain_id, "%projection:entity#%"),
        ).fetchall()
        for i in rows:
            md = json.loads(i["metadata"]) if i["metadata"] else {}
            eid = md.get("entity_id")
            ent = None
            if eid is not None:
                ent = db.execute(
                    "SELECT entity_type, code FROM entity WHERE id = ?", (eid,),
                ).fetchone()
            # 孤儿：entity 行不存在，或已无 confirmed 候选（对象被撤回/未确认）
            cand_ok = None
            if ent is not None:
                cand_ok = db.execute(
                    "SELECT id FROM obj_candidate WHERE object_type=? "
                    "AND object_key=? AND domain_id=? AND status='confirmed'",
                    (ent["entity_type"], ent["code"], i["domain_id"]),
                ).fetchone()
            if eid is None or ent is None or cand_ok is None:
                out["orphan"].append({
                    "identity_id": i["id"], "object_type": i["object_type"],
                    "canonical_key": i["canonical_key"], "entity_id": eid,
                })

    out["entity_confirmed_total"] = len(confirmed)
    out["identity_total"] = db.execute(
        "SELECT COUNT(*) FROM ont_identity WHERE domain_id = ?",
        (domain_id,),
    ).fetchone()[0]
    return out


def apply_status_change(
    db,
    registry: ObjectRegistry,
    *,
    domain_id: int,
    object_type: str,
    canonical_key: str,
    new_status: str,
    operator: str,
    changed_at: Optional[str] = None,
) -> Dict[str, Any]:
    """动作 commit 后同步状态（审计一致）：ont_identity.metadata.status + entity.status。

    用途：ProposalService 的 NullConnector 只落 decision_record（审计），
    不会自动改 identity/entity；本函数在 commit 成功后由编排层调用，
    把新状态写回镜像与图谱 SSOT，保证"动作可审计地生效"。
    返回 {"identity_id", "entity_id", "prev_status", "new_status"}。
    """
    ident = db.execute(
        "SELECT * FROM ont_identity WHERE domain_id = ? AND object_type = ? "
        "AND canonical_key = ?",
        (domain_id, object_type, canonical_key),
    ).fetchone()
    if ident is None:
        raise ProjectionError(
            f"identity not found for {object_type}:{canonical_key}"
        )
    md = {}
    if ident["metadata"]:
        try:
            md = json.loads(ident["metadata"])
        except json.JSONDecodeError:
            md = {}
    prev = md.get("status")
    md["status"] = new_status
    md["status_changed_by"] = operator
    md["status_changed_at"] = changed_at or db.get_now()
    now = db.get_now()
    db.execute(
        "UPDATE ont_identity SET metadata = ?, updated_at = ? WHERE id = ?",
        (json.dumps(md, ensure_ascii=False), now, ident["id"]),
    )
    # 图谱 SSOT 同步（entity.status 业务态）
    eid = md.get("entity_id")
    if eid:
        db.execute(
            "UPDATE entity SET status = ? WHERE id = ?", (new_status, eid),
        )
    db.commit()
    return {
        "identity_id": ident["id"], "entity_id": eid,
        "prev_status": prev, "new_status": new_status,
    }
