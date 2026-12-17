"""CPR identity resolver + gate0 decision (slice 5, pure logic).

Data-driven whitelist (config/bangcle_entities.yaml) replaces the CDI
"first 4 chars" heuristic: one key hit => resolved; multiple non-mergeable
entities => ambiguous; no hit => ambiguous with an explicit reason.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, Union

from pdl import (AmbiguityReport, CustomerEntity, Evidenced, EvidenceGrade,
                 ResolveState)
from pdl.normalize import normalize_company_name, normalize_text

from .blockers import block_key, build_blocks  # noqa: F401 re-exported

SHANGHAI_TZ = timezone(timedelta(hours=8))
DEFAULT_REGISTRY = (Path(__file__).resolve().parents[2]
                    / "config" / "bangcle_entities.yaml")
VOID_STATUSES = frozenset({"作废", "无效"})
ARCHIVED_MARKERS = frozenset({"已归档"})
FAMILY_MARKER = "梆梆"

CandidateIn = Union[CustomerEntity, tuple[CustomerEntity, dict]]


class EntityRegistryError(Exception):
    """Whitelist missing or structurally invalid (fail-closed)."""


@dataclass(frozen=True)
class EntityEntry:
    canonical_name: str
    aliases: tuple[str, ...]
    exclude_keywords: tuple[str, ...]
    entity_type: str          # company | institute
    region: str
    keys: frozenset


@dataclass(frozen=True)
class EntityRegistry:
    path: str
    entries: tuple[EntityEntry, ...]


def load_entity_registry(path: Optional[Union[str, Path]] = None) -> EntityRegistry:
    """Load YAML whitelist; missing/malformed => EntityRegistryError (fail-closed)."""
    yaml_path = Path(path) if path is not None else DEFAULT_REGISTRY
    if not yaml_path.exists():
        raise EntityRegistryError(
            f"entity registry file unavailable/missing: {yaml_path}")
    try:
        import yaml
        with open(yaml_path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except ImportError as exc:  # pragma: no cover
        raise EntityRegistryError("PyYAML required") from exc
    except yaml.YAMLError as exc:
        raise EntityRegistryError(
            f"entity registry YAML malformed: {type(exc).__name__}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("entities"), list):
        raise EntityRegistryError(
            "entity registry malformed: top-level 'entities' list required")
    raw_entries: list[dict] = []
    seen: set[str] = set()
    for i, raw in enumerate(data["entities"]):
        if not isinstance(raw, dict) or not raw.get("canonical_name"):
            raise EntityRegistryError(
                f"entity registry entry #{i} missing canonical_name")
        canonical = str(raw["canonical_name"]).strip()
        if normalize_company_name(canonical) in seen:
            raise EntityRegistryError(
                f"duplicate canonical_name: {canonical}")
        seen.add(normalize_company_name(canonical))
        etype = str(raw.get("type") or "company").strip()
        if etype not in ("company", "institute"):
            raise EntityRegistryError(f"entity {canonical}: bad type")
        raw_entries.append({"canonical": canonical, "type": etype,
            "aliases": tuple(str(a).strip() for a in raw.get("aliases") or []),
            "excludes": [str(k).strip() for k in raw.get("exclude_keywords") or []],
            "region": str(raw.get("region") or "").strip()})
    if not raw_entries:
        raise EntityRegistryError("entity registry contains zero entities")
    entries = []
    for r in raw_entries:
        excludes = tuple(k for k in r["excludes"] if k != r["region"])
        keys = frozenset({normalize_company_name(r["canonical"]),
                          *(normalize_company_name(a) for a in r["aliases"])})
        entries.append(EntityEntry(r["canonical"], r["aliases"], excludes,
                                   r["type"], r["region"], keys))
    return EntityRegistry(str(yaml_path), tuple(entries))


def _collect(candidates: Iterable[CandidateIn]
             ) -> list[tuple[CustomerEntity, dict]]:
    return [(i, {}) if isinstance(i, CustomerEntity) else (i[0], dict(i[1] or {}))
            for i in (candidates or [])]


def _surfaces(entity: CustomerEntity) -> list[str]:
    return [entity.canonical_name, *(a for a in entity.aliases if a)]


def _source_of(entity: CustomerEntity, ext: dict) -> str:
    src = entity.evidence.source if entity.evidence else None
    tags = [t for t, k in (("oa", "matched_columns"), ("ones", "contract_no_hint"))
            if ext.get(k)]
    if tags:
        src = ",".join(sorted({*(src or "").split(","), *tags} - {""}))
    return src or "whitelist"


@dataclass
class _Hit:
    entry: EntityEntry
    surfaces: list[str]
    sources: set[str]
    exact: bool = False


def resolve_customer(
    customer_ref: str,
    oa_candidates: Iterable[CandidateIn],
    ones_candidates: Iterable[CandidateIn],
    registry: EntityRegistry,
    *,
    observed_at: Optional[str] = None,
) -> tuple[CustomerEntity, Optional[AmbiguityReport]]:
    """Resolve one customer reference against recalled candidates."""
    ref_raw = (customer_ref or "").strip()
    ref_norm = normalize_company_name(ref_raw)
    observed_at = observed_at or datetime.now(tz=SHANGHAI_TZ).isoformat(
        timespec="seconds")
    recalled = _collect(list(oa_candidates) + list(ones_candidates))

    hits: dict[str, _Hit] = {}
    exclude_hits: list[str] = []

    def add_hit(entry, surface, source, exact):
        hit = hits.setdefault(entry.canonical_name,
                              _Hit(entry, [], set(), False))
        if surface not in hit.surfaces:
            hit.surfaces.append(surface)
        hit.sources.add(source)
        hit.exact = hit.exact or exact

    for entity, ext in recalled:
        source = _source_of(entity, ext)
        for surface in _surfaces(entity):
            surf_norm = normalize_company_name(surface)
            if not surf_norm:
                continue
            related = bool(ref_norm) and (
                ref_norm in surf_norm or surf_norm in ref_norm)
            same_family = (FAMILY_MARKER in ref_norm
                           and FAMILY_MARKER in surf_norm)
            matched = [e for e in registry.entries if surf_norm in e.keys]
            if not matched:
                exclude_hits.append(surface)
                continue
            for entry in matched:
                if not related:
                    # distinct same-family entity the ref did not ask for
                    if same_family and surface not in exclude_hits:
                        exclude_hits.append(surface)
                    continue
                if any(k and normalize_text(k) in surf_norm
                       for k in entry.exclude_keywords):
                    if surface not in exclude_hits:
                        exclude_hits.append(surface)
                    continue
                add_hit(entry, surface, source, exact=True)

    # Inferred: non-key surface variant contained in one block only.
    if ref_norm and not hits and len(ref_norm) >= 3:
        for entity, ext in recalled:
            for surface in _surfaces(entity):
                sn = normalize_company_name(surface)
                if not sn or ref_norm not in sn:
                    continue
                blk = [e for e in registry.entries
                       if block_key(e.canonical_name) == block_key(surface)
                       and not any(k and normalize_text(k) in sn
                                   for k in e.exclude_keywords)]
                if len(blk) == 1:
                    if surface in exclude_hits:
                        exclude_hits.remove(surface)
                    add_hit(blk[0], surface, _source_of(entity, ext), False)
                elif surface not in exclude_hits:
                    exclude_hits.append(surface)

    # The ref itself may be a whitelist key.
    if ref_norm and not hits:
        for entry in registry.entries:
            if ref_norm in entry.keys:
                src = ",".join(sorted({_source_of(e, x)
                                       for e, x in recalled})) or "whitelist"
                add_hit(entry, ref_raw, src, exact=True)

    hit_list = sorted(hits.values(), key=lambda h: h.entry.canonical_name)

    if len(hit_list) == 1:
        hit = hit_list[0]
        aliases = sorted({
            *hit.entry.aliases,
            *(s for s in hit.surfaces if normalize_company_name(s)
              != normalize_company_name(hit.entry.canonical_name))})
        sources = ",".join(sorted(hit.sources)) or "whitelist"
        entity = CustomerEntity(
            canonical_name=hit.entry.canonical_name, aliases=aliases,
            exclude=[*hit.entry.exclude_keywords],
            resolve_state=ResolveState.RESOLVED,
            evidence=Evidenced(
                EvidenceGrade.VERIFIED if hit.exact else EvidenceGrade.INFERRED,
                sources, observed_at,
                f"whitelist {'exact/alias' if hit.exact else 'containment'} "
                f"hit; ref={ref_raw!r}; surfaces={hit.surfaces}"))
        report = (AmbiguityReport(customer_ref=ref_raw,
                                  exclude_hits=exclude_hits)
                  if exclude_hits else None)
        return entity, report

    ambiguous = [
        CustomerEntity(
            canonical_name=h.entry.canonical_name, aliases=[*h.entry.aliases],
            exclude=[*h.entry.exclude_keywords],
            resolve_state=ResolveState.AMBIGUOUS,
            evidence=Evidenced(
                EvidenceGrade.INFERRED,
                ",".join(sorted(h.sources)) or "whitelist", observed_at,
                f"candidate surfaces: {h.surfaces}"))
        for h in hit_list]
    reasons: list[str] = []
    if not hit_list:
        reasons.append(
            f"客户参考 {ref_raw!r} 未命中任何白名单主体"
            + ("（召回为空）" if not recalled else "（召回主体均不在白名单）")
            + "；不伪造 resolved，gate0 不通过")
    else:
        regions = sorted({h.entry.region for h in hit_list if h.entry.region})
        types = sorted({h.entry.entity_type for h in hit_list})
        if len(types) > 1:
            reasons.append("命中主体跨越公司/研究院类型边界，禁止互相合并")
        if len(regions) > 1:
            reasons.append(f"命中多个同名异地独立主体（地域: {regions}），各为独立甲方")
        if len(regions) == 1 and len(hit_list) > 1:
            reasons.append("同一地域存在业务后缀不同的多个独立主体（信息科技 vs 信息技术咨询）")
        reasons.append(f"共 {len(hit_list)} 个候选主体，需人工在 gate0 确认")
    sources = ",".join(sorted({s for h in hit_list for s in h.sources}))
    placeholder = CustomerEntity(
        canonical_name=ref_raw or "<empty-ref>",
        resolve_state=ResolveState.AMBIGUOUS,
        evidence=Evidenced(EvidenceGrade.MISSING, sources or None,
                           observed_at, "ambiguous placeholder; not resolved"))
    report = AmbiguityReport(
        customer_ref=ref_raw, candidates=ambiguous, reasons=reasons,
        exclude_hits=exclude_hits,
        evidence=Evidenced(EvidenceGrade.INFERRED, sources or None,
                           observed_at,
                           f"{len(hit_list)} hits; "
                           f"{len(exclude_hits)} excluded/non-whitelisted"))
    return placeholder, report


@dataclass
class Gate0Decision:
    approved: bool
    resolved: Optional[CustomerEntity]
    ambiguity: Optional[AmbiguityReport]
    decided_at: str
    basis: list[str] = field(default_factory=list)
    grade: EvidenceGrade = EvidenceGrade.MISSING
    excluded: list[str] = field(default_factory=list)


def build_basis(recalled: list[tuple[CustomerEntity, dict]]) -> list[str]:
    """Audit basis lines from OA matched_columns + ONES contract_no_hint."""
    basis = []
    for entity, ext in recalled:
        name = entity.canonical_name
        if ext.get("matched_columns"):
            basis.append(f"oa:{name}:matched_columns={','.join(map(str, ext['matched_columns']))}")
        if ext.get("contract_no_hint"):
            basis.append(f"ones:{name}:contract_no_hint={ext['contract_no_hint']}")
        if not ext.get("matched_columns") and not ext.get("contract_no_hint"):
            src = entity.evidence.source if entity.evidence else None
            if src:
                basis.append(f"{src}:{name}:normalized-recall")
    return basis


def approve_gate0(
    customer_ref: str,
    oa_candidates: Iterable[CandidateIn],
    ones_candidates: Iterable[CandidateIn],
    registry: EntityRegistry,
    *,
    clock: Optional[Callable[[], datetime]] = None,
) -> Gate0Decision:
    """Pure gate0: only a single resolved entity is approved (never skippable)."""
    now = clock() if clock is not None else datetime.now(tz=SHANGHAI_TZ)
    decided_at = now.isoformat(timespec="seconds")
    entity, report = resolve_customer(
        customer_ref, oa_candidates, ones_candidates, registry,
        observed_at=decided_at)
    recalled = _collect(list(oa_candidates) + list(ones_candidates))
    approved = entity.resolve_state == ResolveState.RESOLVED
    if approved:
        grade = entity.evidence.grade
    else:
        grade = EvidenceGrade.INFERRED if recalled else EvidenceGrade.MISSING
    return Gate0Decision(
        approved=approved, resolved=entity if approved else None,
        ambiguity=None if approved else report, decided_at=decided_at,
        basis=build_basis(recalled), grade=grade,
        excluded=list(report.exclude_hits) if report else [])


class FilingClass:
    VALID = "valid"          # 已归档且非无效
    PENDING = "pending"      # 未归档/待归档
    INVALID = "invalid"      # 作废/无效（无效原因非空）


def classify_contract_filing(contract: Any) -> str:
    """Classify one OA-backed contract: valid | pending | invalid (口径 A)."""
    status = normalize_text(getattr(contract, "status", "") or "")
    ext = getattr(contract, "vendor_ext", None) or {}
    invalid_reason = ext.get("invalid_reason")
    archive = normalize_text(ext.get("archive_status") or status)
    if (status in VOID_STATUSES or archive in VOID_STATUSES
            or (invalid_reason and str(invalid_reason).strip())):
        return FilingClass.INVALID
    if archive in ARCHIVED_MARKERS:
        return FilingClass.VALID
    return FilingClass.PENDING


def is_archived_contract(contract: Any) -> bool:
    """口径 A: an effective contract is archived AND not void/invalid."""
    return classify_contract_filing(contract) == FilingClass.VALID
