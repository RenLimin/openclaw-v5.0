"""P8.1 Write Evidence Boundary — shared primitives (DESIGN §2 Phase B).

B1: exact-action binding. A proposal is bound at propose time to a canonical
hash of (action_type_id, object_refs, params); commit recomputes and refuses
on mismatch (prevents "approve A, execute B" / post-approval tampering).

B3: tamper-evident audit hash chain (see AuditChain in this module).

Standard library only (hashlib),延续 P1–P7 零第三方依赖纪律。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional, Sequence


class EvidenceMismatch(PermissionError):
    """Commit-time content hash differs from the approved proposal."""


def canonical_json(value: Any) -> str:
    """Deterministic serialization: sorted keys, no whitespace, unicode safe."""
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False,
        separators=(",", ":"), default=str,
    )


def compute_content_hash(
    action_type_id: int,
    object_refs: Sequence[str],
    params: Dict[str, Any],
) -> str:
    """SHA-256 over the exact approved content.

    object_refs are order-normalized (sorted) so that the same target set
    submitted in a different order does not look like tampering; params are
    canonicalized so whitespace/key-order differences do not false-positive,
    while any *value* change always changes the hash.
    """
    payload = {
        "v": 1,
        "action_type_id": int(action_type_id),
        "object_refs": sorted(str(r) for r in object_refs),
        "params": params,
    }
    digest = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def verify_content_hash(
    expected: Optional[str],
    action_type_id: int,
    object_refs: Sequence[str],
    params: Dict[str, Any],
) -> bool:
    """True when the hash matches OR the proposal predates B1 (NULL).

    Legacy proposals carry content_hash=NULL and keep the old commit path
    (backward compatible, per DESIGN §7 decision 2). Any non-NULL mismatch is
    a hard failure.
    """
    if expected is None:
        return True
    return compute_content_hash(action_type_id, object_refs, params) == expected


# --- B3: tamper-evident audit chain ---

GENESIS = "0" * 64


def chain_hash(
    seq: int,
    prev_hash: str,
    payload_canonical: str,
) -> str:
    """Hash one chain link: sha256(prev_hash | seq | payload_hash)."""
    payload_digest = hashlib.sha256(
        payload_canonical.encode("utf-8")
    ).hexdigest()
    return hashlib.sha256(
        f"{prev_hash}|{seq}|{payload_digest}".encode("utf-8")
    ).hexdigest()


def link_payload(
    policy_version: str,
    decision: str,
    reason: Optional[str],
    actor_kind: str,
    ts: str,
    extra: Optional[Dict[str, Any]] = None,
) -> str:
    return canonical_json({
        "policy_version": policy_version,
        "decision": decision,
        "reason": reason,
        "actor_kind": actor_kind,
        "ts": ts,
        "extra": extra or {},
    })


# --- B2: outcome classification + effect persistence ---

def classify_outcome(
    receiver_receipt: Optional[str],
    readback_matched: Optional[bool],
) -> str:
    """confirmed | failed | indeterminate.

    - readback mismatch is a hard failure regardless of a self-claimed receipt;
    - explicit independent readback match -> confirmed;
    - no receipt AND readback unavailable -> indeterminate (NOT success).
    """
    if readback_matched is False:
        return "failed"
    if readback_matched is True:
        return "confirmed"
    # readback unavailable
    if receiver_receipt:
        # a signed receiver receipt without contradicting readback:
        # still only "indeterminate" unless we could independently verify
        return "indeterminate"
    return "indeterminate"


class WriteEffectRecorder:
    """Persist writeback effect evidence + enforce the first-step canary rule."""

    def __init__(self, db: Any):
        self.db = db

    def record(
        self, *, proposal_id: int, step_seq: int, connector_key: Optional[str],
        outcome: str, receiver_receipt: Optional[str],
        readback_payload: Optional[str],
        readback_matched: Optional[bool], canary: int = 0,
        commit: bool = True,
    ) -> int:
        if outcome not in ("confirmed", "indeterminate", "failed"):
            raise ValueError(f"bad outcome {outcome!r}")
        now = self.db.get_now()
        cur = self.db.execute(
            "INSERT INTO ont_writeback_effect "
            "(proposal_id, step_seq, connector_key, outcome, "
            " receiver_receipt, readback_payload, readback_matched, "
            " canary, ts) VALUES (?,?,?,?,?,?,?,?,?)",
            (proposal_id, step_seq, connector_key, outcome,
             receiver_receipt, readback_payload,
             None if readback_matched is None else int(bool(readback_matched)),
             int(bool(canary)), now),
        )
        if commit:
            self.db.commit()
        return int(cur.lastrowid)

    def canary_may_continue(self, proposal_id: int) -> bool:
        """True only when the latest canary step for a proposal is confirmed."""
        row = self.db.execute(
            "SELECT outcome FROM ont_writeback_effect "
            "WHERE proposal_id=? AND canary=1 ORDER BY id DESC LIMIT 1",
            (proposal_id,),
        ).fetchone()
        return bool(row) and row["outcome"] == "confirmed"


# --- B3: tamper-evident audit chain ---

class AuditChain:
    """Append-only hash chain written only inside the governance path.

    Agents reach it via MCP/query reads only; there is no proposal/MCP API
    that inserts links, so it sits outside the agent write path. Any altered
    link breaks chain verification at the next link.
    """

    POLICY_VERSION = "p8.1-v1"

    def __init__(self, db: Any):
        self.db = db

    @staticmethod
    def _payload(policy_version, decision, result, reason, actor_kind, ts, extra):
        return canonical_json({
            "policy_version": policy_version,
            "decision": decision,
            "result": result,
            "reason": reason,
            "actor_kind": actor_kind,
            "ts": ts,
            "extra": extra or {},
        })

    def append(
        self, decision: str, result: str, reason: Optional[str], *,
        actor_kind: str, extra: Optional[Dict[str, Any]] = None,
    ) -> int:
        row = self.db.execute(
            "SELECT MAX(seq) AS m FROM ont_audit_chain"
        ).fetchone()
        seq = (row["m"] or 0) + 1
        prev = self.db.execute(
            "SELECT payload_hash FROM ont_audit_chain WHERE seq=?",
            (seq - 1,),
        ).fetchone()
        prev_hash = prev["payload_hash"] if prev else GENESIS
        now = self.db.get_now()
        payload = self._payload(
            self.POLICY_VERSION, decision, result, reason, actor_kind, now,
            extra or {})
        digest = chain_hash(seq, prev_hash, payload)
        cur = self.db.execute(
            "INSERT INTO ont_audit_chain "
            "(seq, prev_hash, payload_hash, policy_version, decision, "
            " result, reason, actor_kind, extra, ts) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (seq, prev_hash, digest, self.POLICY_VERSION, decision,
             result, reason, actor_kind,
             canonical_json(extra) if extra is not None else None, now),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def verify(self) -> Dict[str, Any]:
        rows = self.db.execute(
            "SELECT * FROM ont_audit_chain ORDER BY seq"
        ).fetchall()
        prev_hash = GENESIS
        for r in rows:
            payload = self._payload(
                r["policy_version"], r["decision"], r["result"],
                r["reason"], r["actor_kind"] or "", r["ts"],
                json.loads(r["extra"]) if r["extra"] else {},
            )
            expect = chain_hash(r["seq"], prev_hash, payload)
            if r["prev_hash"] != prev_hash or r["payload_hash"] != expect:
                return {"ok": False, "broken_at_seq": r["seq"]}
            prev_hash = r["payload_hash"]
        return {"ok": True, "links": len(rows)}

    def tail(self) -> Optional[Dict[str, Any]]:
        row = self.db.execute(
            "SELECT * FROM ont_audit_chain ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None
