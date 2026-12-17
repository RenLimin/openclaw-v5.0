"""CPR slice 5 — identity disambiguation + gate0 (pure logic, TDD).

Covers: whitelist YAML loading, blocking, resolver exact/alias/generic/
cross-region/institute/no-hit cases, gate0 decisions, evidence grades,
filing classification (口径 A) and L3 invariant compatibility.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest

from pdl import (
    AmbiguityReport,
    CustomerEntity,
    Evidenced,
    EvidenceGrade,
    Ledger,
    ResolveState,
)
from pdl.invariants import validate_ledger

from cpr.identity import (
    Gate0Decision,
    EntityRegistryError,
    FilingClass,
    approve_gate0,
    build_blocks,
    classify_contract_filing,
    is_archived_contract,
    load_entity_registry,
    resolve_customer,
)

HEFEI = "合肥梆梆信息科技有限公司"
HEFEI_SHORT = "合肥梆梆"
BANGCLE_GENERIC = "梆梆"
CHENGDU = "成都梆梆"
INSTITUTE = "上海华东电信梆梆安全研究院"


def _ce(name, *, source="test", aliases=(), grade=EvidenceGrade.VERIFIED,
        matched_columns=None):
    ext = {}
    if matched_columns is not None:
        ext["matched_columns"] = matched_columns
    return CustomerEntity(
        canonical_name=name,
        aliases=list(aliases),
        resolve_state=ResolveState.RESOLVED,
        evidence=Evidenced(grade, source, "2026-12-17T10:00:00+08:00",
                           "synthetic candidate"),
    ), ext


def cand(name, **kw):
    entity, _ = _ce(name, **kw)
    return entity


# ── ① exact / alias hit → unique resolved ─────────────────────────────
def test_exact_canonical_hit_resolves_unique():
    reg = load_entity_registry()
    res, amb = resolve_customer(HEFEI, [cand(HEFEI)], [], reg)
    assert res.resolve_state == ResolveState.RESOLVED
    assert res.canonical_name == HEFEI
    assert amb is None


def test_alias_short_name_hit_resolves_unique():
    reg = load_entity_registry()
    res, amb = resolve_customer(HEFEI_SHORT, [cand(HEFEI)], [], reg)
    assert res.resolve_state == ResolveState.RESOLVED
    assert res.canonical_name == HEFEI
    assert HEFEI_SHORT in res.aliases


# ── ② generic "梆梆" hits multiple companies → ambiguous ──────────────
def test_generic_bangcle_is_ambiguous_with_reasons():
    reg = load_entity_registry()
    recalled = [cand(HEFEI), cand("湖北梆梆安全科技有限公司"),
                cand("深圳梆梆安全科技有限公司")]
    res, amb = resolve_customer(BANGCLE_GENERIC, recalled, [], reg)
    assert res.resolve_state == ResolveState.AMBIGUOUS
    assert isinstance(amb, AmbiguityReport)
    assert len(amb.candidates) >= 2
    assert amb.reasons  # non-empty explanation
    assert BANGCLE_GENERIC == amb.customer_ref


# ── ③ cross-region recall never merges: 合肥 must not pull 湖北/深圳 ───
def test_hefei_short_excludes_other_regions():
    reg = load_entity_registry()
    res, amb = resolve_customer(
        HEFEI_SHORT,
        [cand(HEFEI), cand("湖北梆梆安全科技有限公司"),
         cand("深圳梆梆安全科技有限公司"), cand("成都梆梆信息科技有限公司")],
        [], reg)
    assert res.resolve_state == ResolveState.RESOLVED
    assert res.canonical_name == HEFEI
    assert amb.exclude_hits  # excluded names are recorded, not silently dropped
    excluded_joined = "|".join(amb.exclude_hits) if amb else ""
    assert "湖北" in excluded_joined or "深圳" in excluded_joined
    assert "湖北梆梆安全科技有限公司" not in res.canonical_name


# ── ④ "成都梆梆" two distinct companies → ambiguous ───────────────────
def test_chengdu_two_companies_ambiguous():
    reg = load_entity_registry()
    res, amb = resolve_customer(
        CHENGDU,
        [cand("成都梆梆信息科技有限公司"),
         cand("成都梆梆信息技术咨询服务有限公司")],
        [], reg)
    assert res.resolve_state == ResolveState.AMBIGUOUS
    assert amb is not None
    assert len(amb.candidates) == 2
    assert any("后缀" in r or "业务" in r or "信息科技" in r for r in amb.reasons)


# ── ⑤ institute must not merge with a company ─────────────────────────
def test_institute_separated_from_company():
    reg = load_entity_registry()
    # generic ref recalls both an institute and companies
    res, amb = resolve_customer(
        BANGCLE_GENERIC,
        [cand(HEFEI), cand(INSTITUTE)],
        [], reg)
    assert res.resolve_state == ResolveState.AMBIGUOUS
    assert amb is not None
    types = {c.canonical_name: (c.exclude or []) for c in amb.candidates}
    assert INSTITUTE in types
    assert HEFEI in types


def test_institute_exact_ref_resolves_institute_only():
    reg = load_entity_registry()
    res, amb = resolve_customer(
        INSTITUTE,
        [cand(INSTITUTE), cand(HEFEI)],
        [], reg)
    assert res.resolve_state == ResolveState.RESOLVED
    assert res.canonical_name == INSTITUTE
    # the company candidate is blocked by the institute/company type boundary
    assert amb is None or HEFEI in "|".join(amb.exclude_hits)


# ── ⑥ blocking: deterministic block keys, same-name grouping ──────────
def test_build_blocks_deterministic_and_groups():
    names = [HEFEI, "湖北梆梆安全科技有限公司", "深圳梆梆安全科技有限公司",
             "成都梆梆信息科技有限公司", "成都梆梆信息技术咨询服务有限公司",
             "某无关客户有限公司"]
    blocks_a = build_blocks(names)
    blocks_b = build_blocks(list(reversed(names)))
    assert blocks_a == blocks_b  # input order independent
    key_sets = {k: frozenset(v) for k, v in blocks_a.items()}
    # both Chengdu companies must share a block (same region prefix)
    chengdu_groups = [v for v in key_sets.values()
                      if any("成都梆梆" in n for n in v)]
    assert chengdu_groups
    assert any("成都梆梆信息科技有限公司" in v
               and "成都梆梆信息技术咨询服务有限公司" in v
               for v in chengdu_groups)
    # every name assigned exactly once
    assigned = [n for v in blocks_a.values() for n in v]
    assert sorted(assigned) == sorted(names)


# ── ⑦ zero hits never fabricate resolved ──────────────────────────────
def test_zero_hit_is_unresolved_not_faked():
    reg = load_entity_registry()
    res, amb = resolve_customer("完全不存在的客户XYZ有限公司", [], [], reg)
    assert res.resolve_state == ResolveState.AMBIGUOUS
    assert amb is not None
    assert amb.candidates == []
    assert any("白名单" in r or "未" in r for r in amb.reasons)


def test_recalled_but_not_whitelisted_is_unresolved():
    reg = load_entity_registry()
    res, amb = resolve_customer("外来公司", [cand("外来公司有限公司")], [], reg)
    assert res.resolve_state == ResolveState.AMBIGUOUS
    assert amb is not None
    assert any("白名单" in r for r in amb.reasons)


# ── ⑧ Gate0Decision: only resolved+unique approved; never skippable ───
def _fixed_clock():
    return datetime(2026, 12, 17, 8, 0, 0, tzinfo=timezone.utc)


def test_gate0_approves_resolved():
    reg = load_entity_registry()
    res, _ = resolve_customer(HEFEI, [cand(HEFEI)], [], reg)
    decision = approve_gate0(BANGCLE_GENERIC, [cand(HEFEI)], [], reg,
                             clock=_fixed_clock)
    assert isinstance(decision, Gate0Decision)
    assert decision.approved is True
    assert decision.resolved is not None
    assert decision.resolved.canonical_name == HEFEI
    assert decision.ambiguity is None
    assert decision.decided_at == _fixed_clock().isoformat()
    assert decision.basis  # evidence basis populated


def test_gate0_rejects_ambiguous():
    reg = load_entity_registry()
    decision = approve_gate0(
        BANGCLE_GENERIC,
        [cand(HEFEI), cand("湖北梆梆安全科技有限公司")], [], reg,
        clock=_fixed_clock)
    assert decision.approved is False
    assert decision.resolved is None
    assert decision.ambiguity is not None
    assert len(decision.ambiguity.candidates) >= 2


def test_gate0_has_no_force_skip_switch():
    """API lock: no force/skip parameter may ever bypass gate0 (SPEC CPR-REQ-11)."""
    import inspect
    params = set(inspect.signature(approve_gate0).parameters)
    assert not params & {"force", "skip", "skip_gate0", "approved", "bypass"}
    reg = load_entity_registry()
    with pytest.raises(TypeError):
        approve_gate0(BANGCLE_GENERIC,
                      [cand(HEFEI), cand("湖北梆梆安全科技有限公司")],
                      [], reg, force=True)  # type: ignore[call-arg]


def test_gate0_rejects_zero_hit():
    reg = load_entity_registry()
    decision = approve_gate0("外来客户xyz", [], [], reg, clock=_fixed_clock)
    assert decision.approved is False
    assert decision.ambiguity is not None


# ── ⑨ registry YAML missing / malformed → explicit error ──────────────
def test_missing_registry_file_raises(tmp_path):
    with pytest.raises(EntityRegistryError, match="unavailable|missing|缺失"):
        load_entity_registry(tmp_path / "nope.yaml")


def test_malformed_registry_raises(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("entities: not-a-list\n", encoding="utf-8")
    with pytest.raises(EntityRegistryError):
        load_entity_registry(bad)


def test_registry_entry_requires_fields(tmp_path):
    bad = tmp_path / "bad2.yaml"
    bad.write_text("entities:\n  - aliases: []\n", encoding="utf-8")
    with pytest.raises(EntityRegistryError):
        load_entity_registry(bad)


# ── ⑩ 口径 A filing helpers ───────────────────────────────────────────
def _contract(status="已归档", invalid_reason=None, archive_status="已归档"):
    from pdl import Contract, DedupStatus
    return Contract(
        contract_no="XSZS-1", name="n", buyer="b", seller="s", end_user="",
        amount=1.0, currency="CNY", status=status,
        service_start=None, service_end=None,
        dedup_status=DedupStatus.UNIQUE, duplicate_of=None,
        evidence=Evidenced(EvidenceGrade.VERIFIED, "oa",
                           "2026-12-17T10:00:00+08:00", "x"),
        vendor_ext={"invalid_reason": invalid_reason,
                    "archive_status": archive_status})


def test_archived_valid_contract_is_effective():
    c = _contract()
    assert is_archived_contract(c) is True
    assert classify_contract_filing(c) == FilingClass.VALID


def test_unarchived_contract_pending():
    c = _contract(status="未归档", archive_status="未归档")
    assert is_archived_contract(c) is False
    assert classify_contract_filing(c) == FilingClass.PENDING


def test_invalid_reason_contract_excluded():
    c = _contract(status="无效", invalid_reason="客户取消项目",
                  archive_status="无效")
    assert is_archived_contract(c) is False
    assert classify_contract_filing(c) == FilingClass.INVALID


def test_void_status_contract_excluded():
    c = _contract(status="作废", archive_status="作废")
    assert classify_contract_filing(c) == FilingClass.INVALID


# ── ⑪ evidence grades verified / inferred / missing ───────────────────
def test_evidence_grade_verified_on_exact_whitelist_hit():
    reg = load_entity_registry()
    decision = approve_gate0(HEFEI, [cand(HEFEI, source="oa")], [], reg,
                             clock=_fixed_clock)
    assert decision.approved is True
    assert decision.grade == EvidenceGrade.VERIFIED


def test_evidence_grade_inferred_on_containment_only():
    reg = load_entity_registry()
    # surface variant NOT present as a whitelist key; only normalized
    # containment links it to the Hefei entity => inferred, not verified
    decision = approve_gate0(
        HEFEI_SHORT,
        [cand("合肥梆梆信息科技公司", source="oa", matched_columns=[])], [],
        reg, clock=_fixed_clock)
    assert decision.approved is True
    assert decision.grade == EvidenceGrade.INFERRED


def test_evidence_grade_missing_when_no_recall():
    reg = load_entity_registry()
    decision = approve_gate0("不存在xyz", [], [], reg, clock=_fixed_clock)
    assert decision.grade == EvidenceGrade.MISSING


# ── ⑫ produced objects satisfy pdl invariants construction ───────────
def test_resolved_entity_builds_valid_ledger_skeleton():
    reg = load_entity_registry()
    res, _ = resolve_customer(HEFEI, [cand(HEFEI)], [], reg)
    assert res.evidence is not None
    assert res.evidence.source
    assert res.evidence.observed_at
    ledger = Ledger(
        customer=res, ambiguity=None,
        generated_at="2026-12-17T10:00:00+08:00", spec_version="1.0")
    report = validate_ledger(
        ledger, now=datetime(2026, 12, 17, tzinfo=timezone.utc))
    assert "I-ENTITY" not in report.codes("error")
    assert report.ok


def test_ambiguous_carries_report_for_invariant():
    reg = load_entity_registry()
    res, amb = resolve_customer(
        BANGCLE_GENERIC,
        [cand(HEFEI), cand("湖北梆梆安全科技有限公司")], [], reg)
    ledger = Ledger(
        customer=res, ambiguity=amb,
        generated_at="2026-12-17T10:00:00+08:00", spec_version="1.0")
    report = validate_ledger(
        ledger, now=datetime(2026, 12, 17, tzinfo=timezone.utc))
    # ambiguous + report: I-ENTITY still blocks the formal ledger by design,
    # but the report is structurally carried (that is the gate0 contract).
    assert "I-ENTITY" in report.codes("error")
    assert ledger.ambiguity is not None and ledger.ambiguity.candidates


# ── basis consumes OA matched_columns + ONES contract_no_hint ─────────
def test_basis_records_oa_columns_and_ones_hint():
    reg = load_entity_registry()
    oa = cand(HEFEI, source="oa")
    ones, ones_ext = _ce(HEFEI, source="ones")
    ones_ext["contract_no_hint"] = "XSZS2026-001"
    decision = approve_gate0(
        HEFEI, [(oa, {"matched_columns": ["客户名称", "最终用户名称"]})],
        [(ones, ones_ext)], reg, clock=_fixed_clock)
    assert decision.approved is True
    basis_text = " ".join(str(b) for b in decision.basis)
    assert "客户名称" in basis_text
    assert "XSZS2026-001" in basis_text


# ── live smoke (opt-in) ───────────────────────────────────────────────
@pytest.mark.live
def test_live_hefei_recall_resolves_unique():
    if os.environ.get("CPR_RUN_LIVE") != "1":
        pytest.skip("opt-in live smoke; set CPR_RUN_LIVE=1")
    ledger_path = os.environ.get(
        "CPR_OA_LEDGER_PATH",
        os.path.expanduser("~/.openclaw/data/oa_exports/contract_ledger_202610.xlsx"))
    if not os.path.exists(ledger_path):
        pytest.skip("OA ledger export absent")
    from cpr.adapters.oa_ledger import OALedgerSource
    src = OALedgerSource(ledger_path)
    # Recall with the GENERIC family keyword: pulls every Bangcle entity
    # (22 in 202610) plus third-party end users. The resolver must then
    # isolate Hefei and reject all same-family cross-region distractors.
    recalled = src.resolve_candidates(BANGCLE_GENERIC)
    reg = load_entity_registry()
    decision = approve_gate0(HEFEI_SHORT, recalled, [], reg)
    assert decision.approved is True
    assert decision.resolved is not None
    assert decision.resolved.canonical_name == HEFEI
    excluded = decision.excluded
    family = sorted(n for n in excluded if "梆梆" in n)
    print(f"\n[live] recalled={len(recalled)} excluded_total={len(excluded)} "
          f"excluded_bangcle_family={len(family)}")
    print("[live] excluded same-family distractors:", family)
    assert len(family) >= 10  # the other independent Bangcle entities
