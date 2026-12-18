"""product 域确定性 handler：set_product_status 前置校验（O5）。

规则（状态转移有向图，owner 拍板）：
- 合法转移：active → controlled | reported | retired；controlled → retired；
  reported → retired。
- retired 为终态，不可回跳；draft 非业务在售态，业务动作不可转移至 draft。
- 校验依据 metadata.status（投影镜像）；状态缺失/非法一律 fail-closed。
- handler 契约 (snapshot, params) -> {"ok", "violations", "data"}；
  非法必须返回 violations（ok=False），绝不抛异常。
"""
from typing import Any, Dict, List

# 有向图：key=当前态，value=允许的目标态集合
ALLOWED_TRANSITIONS: Dict[str, set] = {
    "active": {"controlled", "reported", "retired"},
    "controlled": {"retired"},
    "reported": {"retired"},
    # retired 终态：无任何出边（不可回跳）
    "retired": set(),
    # draft/third_party 不参与业务转移
    "draft": set(),
    "third_party": set(),
}

_STANDARD_STATES = {
    "active", "controlled", "reported", "retired", "draft", "third_party",
}


def _violation(rule: str, message: str) -> Dict[str, str]:
    return {"rule": rule, "message": message}


def _identities(snapshot: Dict[str, Any]) -> List[Dict[str, Any]]:
    return snapshot.get("identities", []) if isinstance(snapshot, dict) else []


def _metadata(ident: Dict[str, Any]) -> Dict[str, Any]:
    md = ident.get("metadata")
    if isinstance(md, str):
        try:
            import json
            return json.loads(md)
        except Exception:
            return {}
    return md if isinstance(md, dict) else {}


def validate_set_product_status(
    snapshot: Dict[str, Any],
    params: Dict[str, Any],
) -> Dict[str, Any]:
    """set_product_status 前置：产品存在、当前态已知、目标态合法转移。"""
    violations: List[Dict[str, str]] = []
    idents = _identities(snapshot)
    if not idents:
        violations.append(_violation(
            "no_object", "product not found in closed world",
        ))
        return {"ok": False, "violations": violations}

    target = params.get("target_status")
    if not target:
        violations.append(_violation(
            "missing_target", "params.target_status required",
        ))
        return {"ok": False, "violations": violations}

    if target not in _STANDARD_STATES:
        violations.append(_violation(
            "illegal_target",
            f"target_status {target!r} not in standard states",
        ))
        return {"ok": False, "violations": violations}

    for ident in idents:
        md = _metadata(ident)
        current = md.get("status")
        if not current:
            violations.append(_violation(
                "missing_status",
                f"object {ident.get('canonical_key')} has no status in metadata",
            ))
            continue
        if current not in _STANDARD_STATES:
            violations.append(_violation(
                "unknown_status",
                f"object {ident.get('canonical_key')} status {current!r} "
                f"not standard",
            ))
            continue
        allowed = ALLOWED_TRANSITIONS.get(current, set())
        if target not in allowed:
            violations.append(_violation(
                "illegal_transition",
                f"product {ident.get('canonical_key')} cannot transition "
                f"{current} -> {target}",
            ))

    return {"ok": not violations, "violations": violations}
