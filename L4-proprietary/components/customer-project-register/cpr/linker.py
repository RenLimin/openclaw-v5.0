"""CPR slice 7 — three-tier linker (exact / fuzzy / none) + gate1 (pure).

Rules (DETAIL §3; PDL-REQ-09 / C10):
* ``exact`` is produced ONLY by the high-confidence contract-no key path:
  OA ``contract_no`` == ONES ``vendor_ext['contract_no_hint']`` after
  whitespace/case normalization. A high fuzzy score can NEVER be exact.
* remaining candidate pairs are scored from four pure signals through
  ``pdl.score_link`` / ``pdl.bucket`` (fuzzy needs human gate1; weak pairs
  become explicit none links when at least one positive signal exists).
* exact conflicts (the same key matches >1 counterpart) are fail-safe
  demoted to fuzzy and tagged ``contract_no_exact_conflict``.

No IO, no clock: evidence timestamps reuse the input records' observed_at.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Sequence, Union

from pdl import Contract, Evidenced, EvidenceGrade, Link, LinkConfidence, Project
from pdl.normalize import normalize_company_name, normalize_text
from pdl.scoring import (
    DEFAULT_WEIGHTS,
    LinkSignals,
    LinkWeights,
    bucket,
    score_link,
)

CONTRACT_NO_EXACT = "contract_no_exact"
CONTRACT_NO_CONFLICT = "contract_no_exact_conflict"
SIGNAL_TAGS = ("end_user_equal", "year_equal", "product_overlap",
               "name_similarity")


@dataclass(frozen=True)
class LinkThresholds:
    t_confirm: float = 0.85
    t_reject: float = 0.55

    def __post_init__(self) -> None:
        for name in ("t_confirm", "t_reject"):
            v = getattr(self, name)
            if not isinstance(v, (int, float)) or not 0.0 < float(v) <= 1.0:
                raise ValueError(f"{name} must be within (0, 1], got {v!r}")
        if self.t_reject > self.t_confirm:
            raise ValueError(
                f"t_reject ({self.t_reject}) must be <= t_confirm "
                f"({self.t_confirm})")


def _as_weights(weights: Optional[Mapping[str, Any]]) -> LinkWeights:
    if weights is None:
        return DEFAULT_WEIGHTS
    if not isinstance(weights, Mapping):
        raise ValueError(f"weights must be a mapping, got {type(weights).__name__}")
    bad = set(weights) - set(SIGNAL_TAGS)
    if bad:
        raise ValueError(f"unknown weight keys: {sorted(bad)}")
    return LinkWeights(**dict(weights))  # LinkWeights validates ranges/raises


def normalize_contract_no(value: Any) -> str:
    """Key normalization: strip whitespace (incl. inner spaces) + uppercase."""
    return re.sub(r"\s+", "", str(value or "")).upper()


# ── signal helpers (pure) ───────────────────────────────────────────────
def _contract_products(c: Contract) -> list[str]:
    raw = c.vendor_ext.get("product_category") if c.vendor_ext else None
    return [raw] if raw else []


def _project_products(p: Project) -> list[str]:
    items = p.vendor_ext.get("products") if p.vendor_ext else None
    out = []
    if isinstance(items, list):
        for item in items:
            name = item.get("name") if isinstance(item, dict) else item
            if name:
                out.append(str(name))
    return out


def _tokens(text: Any) -> list[str]:
    """Deterministic token set: ASCII words plus Chinese char unigrams+bigrams."""
    norm = normalize_text(str(text or ""))
    toks = re.findall(r"[a-z0-9]+|[^\x00-\x7f]", norm)
    cjk = [t for t in toks if re.match(r"[^\x00-\x7f]$", t)]
    return toks + [cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1)]


def product_overlap(a: Sequence[str], b: Sequence[str]) -> float:
    """Jaccard over tokenized product names; empty side => 0."""
    ta, tb = {t for x in a for t in _tokens(x)}, {t for x in b for t in _tokens(x)}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def name_similarity(a: str, b: str) -> float:
    """Pure token-set similarity (token-sort invariant; Jaccard of tokens)."""
    ta, tb = set(_tokens(a)), set(_tokens(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def end_user_equal(c: Contract, p: Project) -> bool:
    """True when any normalized customer face matches the project-side end
    user or is contained in the project name (ONES carries no end-user field)."""
    p_user = p.vendor_ext.get("end_user") if p.vendor_ext else None
    faces = [x for x in (c.buyer, c.end_user) if x]
    if not faces:
        return False
    if p_user:
        pu = normalize_company_name(str(p_user))
        if pu and any(normalize_company_name(f) == pu for f in faces):
            return True
    pname = normalize_text(p.name)
    return any((normalize_company_name(f) in pname) for f in faces
               if normalize_company_name(f))


def contract_year(c: Contract) -> Optional[int]:
    """XSZSYY… prefix: digits at positions 5-6 → 20YY; else a vendor_ext year."""
    m = re.match(r"^XSZS(\d{2})\D?\d", normalize_contract_no(c.contract_no))
    if m:
        return 2000 + int(m.group(1))
    for value in (c.vendor_ext or {}).values():
        ym = re.search(r"(20\d{2})", str(value))
        if ym:
            return int(ym.group(1))
    return None


def year_equal(c: Contract, p: Project) -> bool:
    cy, py = contract_year(c), p.year
    if cy is None or py is None:  # missing side degrades to False
        return False
    return cy == int(py)


def signals_for(c: Contract, p: Project) -> LinkSignals:
    return LinkSignals(
        end_user_equal=end_user_equal(c, p),
        year_equal=year_equal(c, p),
        product_overlap=product_overlap(_contract_products(c),
                                        _project_products(p)),
        name_similarity=name_similarity(c.name, p.name))


def _observed_at(c: Contract, p: Project) -> str:
    return (c.evidence.observed_at or p.evidence.observed_at or "")


# ── exact key path ──────────────────────────────────────────────────────
def _exact_pairs(contracts: Sequence[Contract], projects: Sequence[Project]):
    """Return (exact_pairs, conflict_pairs).

    Pairs are grouped by normalized contract-no key. A group is exact ONLY
    when it contains exactly one contract AND one project; every other group
    (one-to-many / many-to-one) is fail-safe demoted as a conflict and later
    re-scored via signals — never silently dropped, never ambiguous exact.
    """
    by_hint: dict[str, list[Project]] = {}
    for p in projects:
        hint = p.vendor_ext.get("contract_no_hint") if p.vendor_ext else None
        if hint:
            by_hint.setdefault(normalize_contract_no(hint), []).append(p)
    groups: dict[str, list[tuple[Contract, Project]]] = {}
    for c in contracts:
        for p in by_hint.get(normalize_contract_no(c.contract_no), []):
            groups.setdefault(normalize_contract_no(c.contract_no), []).append((c, p))
    exact: list[tuple[Contract, Project]] = []
    conflict: list[tuple[Contract, Project]] = []
    for group in groups.values():
        (exact if len(group) == 1 else conflict).extend(group)
    return exact, conflict


def _exact_link(c: Contract, p: Project) -> Link:
    at = _observed_at(c, p)
    return Link(
        c.contract_no, p.project_no, LinkConfidence.EXACT, 1.0,
        Evidenced(EvidenceGrade.VERIFIED, "cpr:linker", at,
                  f"{CONTRACT_NO_EXACT}: OA contract_no == ONES "
                  "contract_no_hint after normalization"),
        [CONTRACT_NO_EXACT, c.contract_no], False)


# ── fuzzy / none path ───────────────────────────────────────────────────
def _signal_tags(signals: LinkSignals) -> list[str]:
    tags = ["end_user_equal"] if signals.end_user_equal else []
    tags += ["year_equal"] if signals.year_equal else []
    tags += [f"product_overlap={signals.product_overlap:.3f}"] \
        if signals.product_overlap > 0 else []
    tags += [f"name_similarity={signals.name_similarity:.3f}"] \
        if signals.name_similarity > 0 else []
    return tags


def _fuzzy_link(c: Contract, p: Project, signals: LinkSignals,
                weights: LinkWeights, thresholds: LinkThresholds,
                *, conflict: bool = False) -> Optional[Link]:
    score = score_link(signals, weights)
    label = bucket(score, thresholds.t_confirm, thresholds.t_reject)
    tags = _signal_tags(signals)
    at = _observed_at(c, p)
    if conflict:
        tags.insert(0, CONTRACT_NO_CONFLICT)
    has_signal = bool(tags and not (
        conflict and tags == [CONTRACT_NO_CONFLICT]))
    if label == LinkConfidence.FUZZY.value:
        return Link(c.contract_no, p.project_no, LinkConfidence.FUZZY, score,
                    Evidenced(EvidenceGrade.INFERRED, "cpr:linker", at,
                              "fuzzy signals: " + ",".join(tags)),
                    tags, False)
    # none pair link only when there was at least a weak candidate signal
    if has_signal:
        return Link(c.contract_no, p.project_no, LinkConfidence.NONE, score,
                    Evidenced(EvidenceGrade.MISSING, "cpr:linker", at,
                              "below t_reject; signals: " + ",".join(tags)),
                    tags, False)
    return None


def match(contracts: Sequence[Contract], projects: Sequence[Project], *,
          weights: Optional[Mapping[str, Any]] = None,
          thresholds: Optional[LinkThresholds] = None) -> list[Link]:
    """Three-tier match. Deterministic ordering: exact first, then remaining
    pairs ordered by (contract_no, project_no)."""
    w = _as_weights(weights)
    th = thresholds or LinkThresholds()
    exact, conflict = _exact_pairs(contracts, projects)
    links = [_exact_link(c, p) for c, p in exact]
    matched_c = {c.contract_no for c, _ in exact}
    matched_p = {p.project_no for _, p in exact}
    conflict_keys = {(c.contract_no, p.project_no) for c, p in conflict}
    for c in sorted((c for c in contracts if c.contract_no not in matched_c),
                    key=lambda x: x.contract_no):
        for p in sorted((p for p in projects if p.project_no not in matched_p),
                        key=lambda x: x.project_no):
            link = _fuzzy_link(
                c, p, signals_for(c, p), w, th,
                conflict=(c.contract_no, p.project_no) in conflict_keys)
            if link is not None:
                links.append(link)
    return links


# ── gate1 human adjudication ────────────────────────────────────────────
def gate1_decide(link: Link,
                 decision: Union[LinkConfidence, str],
                 evidence_note: str) -> Link:
    """Adjudicate a fuzzy link as exact/none (binary; staying fuzzy errors).

    Returns a NEW immutable Link; gate1_decided=true is recorded and a
    ``gate1:<verdict>`` tag is appended to matched_by. Re-running
    validate_ledger then clears the I-FUZZY-GATE error for this row.
    """
    conf = link.confidence.value if isinstance(link.confidence, LinkConfidence) \
        else link.confidence
    if conf != LinkConfidence.FUZZY.value or link.gate1_decided:
        raise ValueError("gate1 only adjudicates undecided fuzzy links")
    verdict = decision.value if isinstance(decision, LinkConfidence) else str(decision)
    if verdict not in (LinkConfidence.EXACT.value, LinkConfidence.NONE.value):
        raise ValueError(
            f"gate1 decision must be exact|none, got {verdict!r}")
    tag = f"gate1:{verdict}"
    matched_by = [m for m in link.matched_by if not m.startswith("gate1:")]
    note = f"gate1 human adjudication ({verdict}): {evidence_note}"
    if verdict == LinkConfidence.EXACT.value:
        # I-EXACT-KEY demands the contract_no key + verified evidence.
        if tag not in matched_by:
            matched_by = matched_by + [tag]
        if link.contract_no and link.contract_no not in matched_by:
            matched_by.append(link.contract_no)
        grade = EvidenceGrade.VERIFIED
    else:
        matched_by = matched_by + [tag]
        grade = EvidenceGrade.MISSING
    at = link.evidence.observed_at
    return Link(link.contract_no, link.project_no,
                LinkConfidence(verdict), link.score,
                Evidenced(grade, "gate1", at, note), matched_by, True)
