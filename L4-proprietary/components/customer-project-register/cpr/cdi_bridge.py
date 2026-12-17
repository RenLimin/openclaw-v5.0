"""Slice 11: CPR→CDI bridge (CPR-side only; CDI files untouched).

Maps a PDL ``Ledger`` to CPR-owned mirror rows shaped like CDI P1/P2, plus
deterministic shadow diffing (cdi.use_cpr=shadow). Missing facts -> ``None``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional

from pdl import Ledger

from .identity.resolver import FilingClass, classify_contract_filing


class Caliber(str, Enum):
    """合同有效口径 (explains differences such as 119 vs 116)."""
    STRICT_EFFECTIVE = "strict_effective"        # 已归档 且 非无效 且 UNIQUE
    UNIQUE_INCLUDE_VOID = "unique_include_void"  # UNIQUE；不剔无效


@dataclass(frozen=True)
class CDIContractRow:
    """CPR-owned mirror of CDI P2 签约事实源 rows (no CDI import)."""

    contract_no: str
    official_name: Optional[str]
    customer: Optional[str]
    seller: Optional[str]
    end_user: Optional[str]
    amount: Optional[float]
    currency: Optional[str]
    service_start: Optional[str]
    service_end: Optional[str]
    status: Optional[str]
    dedup_status: Optional[str]
    archived: Optional[bool]
    sign_date: Optional[str] = None
    payment_status: Optional[str] = None


@dataclass(frozen=True)
class CDIProjectRow:
    """CPR-owned mirror of CDI P1 项目汇总 key fields (no CDI import)."""

    project_no: str
    project_name: Optional[str]
    customer: Optional[str]
    contract_no: Optional[str]       # gate1-decided Link；未匹配为 None
    contract_amount: Optional[float]
    currency: Optional[str]
    start_date: Optional[str]
    end_date: Optional[str]
    ptype_raw: Optional[str]
    project_type: Optional[str] = None
    phase_status: Optional[str] = None
    acceptance_status: Optional[str] = None
    payment_status: Optional[str] = None
    project_manager: Optional[str] = None


@dataclass
class ArtifactView:
    customer: str
    generated_at: str
    caliber: str
    contracts: list[CDIContractRow] = field(default_factory=list)
    projects: list[CDIProjectRow] = field(default_factory=list)


@dataclass
class FieldMismatch:
    kind: str
    key: str
    field: str
    cpr_value: Any
    baseline_value: Any


@dataclass
class ShadowDiff:
    caliber: str
    only_in_cpr: dict[str, list[str]]
    only_in_baseline: dict[str, list[str]]
    field_mismatches: list[FieldMismatch]

    @property
    def is_clean(self) -> bool:
        return not (self.only_in_cpr["contracts"] or self.only_in_cpr["projects"]
                    or self.only_in_baseline["contracts"]
                    or self.only_in_baseline["projects"] or self.field_mismatches)


class ShadowCompareError(RuntimeError):
    """A shadow provider/diff failed; callers log and continue delivery."""


_CONTRACT_FIELDS = tuple(CDIContractRow.__dataclass_fields__)[1:]
_PROJECT_FIELDS = tuple(CDIProjectRow.__dataclass_fields__)[1:]


def _dedup_unique(c: Any) -> bool:
    return getattr(c.dedup_status, "value", c.dedup_status) == "unique"


def _passes_caliber(c: Any, caliber: Caliber) -> bool:
    if not _dedup_unique(c):
        return False
    filing = classify_contract_filing(c)
    return (filing == FilingClass.VALID if caliber is Caliber.STRICT_EFFECTIVE
            else filing in (FilingClass.VALID, FilingClass.INVALID))


def _project_contract_map(ledger: Ledger) -> dict[str, str]:
    """project_no -> contract_no via gate1-decided links (exact wins)."""
    exact: dict[str, str] = {}
    fuzzy: dict[str, str] = {}
    for link in ledger.links:
        if not link.project_no or not link.contract_no or not link.gate1_decided:
            continue
        conf = getattr(link.confidence, "value", link.confidence)
        (exact if conf == "exact" else fuzzy).setdefault(
            link.project_no, link.contract_no)
    return {**fuzzy, **exact}


def ledger_to_artifact_view(
    ledger: Ledger, caliber: Caliber = Caliber.STRICT_EFFECTIVE
) -> ArtifactView:
    """Map a PDL Ledger to CDI-shaped P1/P2 rows; missing facts -> None."""
    caliber = Caliber(caliber)
    customer = ledger.customer.canonical_name
    p2c = _project_contract_map(ledger)
    kept = [c for c in ledger.contracts if _passes_caliber(c, caliber)]
    c_by_no = {c.contract_no: c for c in kept}
    contract_rows = [
        CDIContractRow(
            contract_no=c.contract_no, official_name=c.name or None,
            customer=c.buyer or None, seller=c.seller or None,
            end_user=c.end_user or None, amount=c.amount,
            currency=c.currency or None, service_start=c.service_start,
            service_end=c.service_end, status=c.status or None,
            dedup_status=getattr(c.dedup_status, "value", c.dedup_status),
            archived=classify_contract_filing(c) == FilingClass.VALID,
        )
        for c in sorted(kept, key=lambda x: x.contract_no)
    ]

    project_rows = []
    for p in sorted(ledger.projects, key=lambda x: x.project_no):
        cno = p2c.get(p.project_no)
        linked = c_by_no.get(cno) if cno else None
        project_rows.append(CDIProjectRow(
            project_no=p.project_no, project_name=p.name or None,
            customer=customer or None, contract_no=cno,
            contract_amount=linked.amount if linked else None,
            currency=linked.currency if linked else None,
            start_date=linked.service_start if linked else None,
            end_date=linked.service_end if linked else None,
            ptype_raw=getattr(p.ptype, "value", p.ptype),
        ))

    return ArtifactView(customer=customer, generated_at=ledger.generated_at,
                        caliber=caliber.value, contracts=contract_rows,
                        projects=project_rows)


def _diff_rows(cpr_rows, base_rows, key_attr, fields, kind):
    cm = {getattr(r, key_attr): r for r in cpr_rows}
    bm = {getattr(r, key_attr): r for r in base_rows}
    mm = [FieldMismatch(kind, k, f, getattr(cm[k], f), getattr(bm[k], f))
          for k in sorted(set(cm) & set(bm)) for f in fields
          if getattr(cm[k], f) != getattr(bm[k], f)]
    return sorted(set(cm) - set(bm)), sorted(set(bm) - set(cm)), mm


def diff_views(cpr_view: ArtifactView, baseline_view: ArtifactView) -> ShadowDiff:
    """Pure deterministic diff keyed by 合同号 / 项目号."""
    oc_c, ob_c, mm_c = _diff_rows(
        cpr_view.contracts, baseline_view.contracts, "contract_no",
        _CONTRACT_FIELDS, "contract")
    oc_p, ob_p, mm_p = _diff_rows(
        cpr_view.projects, baseline_view.projects, "project_no",
        _PROJECT_FIELDS, "project")
    return ShadowDiff(
        caliber=cpr_view.caliber,
        only_in_cpr={"contracts": oc_c, "projects": oc_p},
        only_in_baseline={"contracts": ob_c, "projects": ob_p},
        field_mismatches=mm_c + mm_p)


def run_shadow(
    cpr_view_provider: Callable[[], ArtifactView],
    baseline_view_provider: Callable[[], ArtifactView],
) -> ShadowDiff:
    """Run injected providers out-of-band; failures are wrapped (never blocks
    the CDI main path; no network here)."""
    try:
        cpr_view = cpr_view_provider()
    except Exception as exc:
        raise ShadowCompareError(f"cpr view provider failed: {exc}") from exc
    try:
        baseline_view = baseline_view_provider()
    except Exception as exc:
        raise ShadowCompareError(f"baseline view provider failed: {exc}") from exc
    try:
        return diff_views(cpr_view, baseline_view)
    except Exception as exc:
        raise ShadowCompareError(f"shadow diff failed: {exc}") from exc
