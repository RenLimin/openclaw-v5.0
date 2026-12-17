"""Slice 11 tests: cdi.use_cpr three-state flag + CPR→CDI shadow bridge.

All fixtures are synthetic PDL objects; no network, no real browser, and CDI
sources are never imported or modified.
"""
from __future__ import annotations

import datetime as dt

import pytest

from pdl import (Contract, CustomerEntity, DedupStatus, Evidenced,
                 EvidenceGrade, Ledger, Link, LinkConfidence, Project,
                 ProjectType)
from cpr.cdi_bridge import (ArtifactView, Caliber, CDIContractRow,
                            CDIProjectRow, FieldMismatch, ShadowCompareError,
                            ShadowDiff, diff_views, ledger_to_artifact_view,
                            run_shadow)
from cpr.feature_flag import (CutoverNotAuthorized, UseCPRMode,
                              ensure_cutover_authorized, load_mode,
                              parse_use_cpr)

NOW = "2026-12-17T00:00:00+08:00"


def _ev(note: str | None = None) -> Evidenced:
    return Evidenced(EvidenceGrade.VERIFIED, "ones://x", NOW, note)


def _contract(no: str, *, amount=1000.0, status="已归档",
              dedup=DedupStatus.UNIQUE, ext=None, buyer="甲客户股份有限公司",
              start="2026-01-01", end="2026-12-31") -> Contract:
    return Contract(
        contract_no=no, name=f"{no}合同", buyer=buyer, seller="梆梆安全",
        end_user="甲最终用户", amount=amount, currency="CNY", status=status,
        service_start=start, service_end=end, dedup_status=dedup,
        duplicate_of=None, evidence=_ev(), vendor_ext=dict(ext or {}))


def _project(pno: str) -> Project:
    return Project(project_no=pno, name=f"{pno}项目", ptype=ProjectType.FORMAL,
                   status_raw="进行中", year=2026, evidence=_ev())


def _ledger() -> Ledger:
    return Ledger(
        customer=CustomerEntity("甲客户股份有限公司"), ambiguity=None,
        generated_at=NOW, spec_version="test",
        contracts=[_contract("HT-001"), _contract("HT-002", amount=None)],
        projects=[_project("PRJ-1"), _project("PRJ-2")],
        links=[
            Link("HT-001", "PRJ-1", LinkConfidence.EXACT, 1.0, _ev(),
                 gate1_decided=True),
            Link(None, "PRJ-2", LinkConfidence.NONE, 0.0, _ev()),
        ])


# ---------- ① parse: three states + invalid rejects ----------
@pytest.mark.parametrize("raw,expected", [
    ("off", UseCPRMode.OFF), ("OFF", UseCPRMode.OFF), (" false ", UseCPRMode.OFF),
    ("0", UseCPRMode.OFF), (False, UseCPRMode.OFF), (0, UseCPRMode.OFF),
    ("shadow", UseCPRMode.SHADOW), ("SHADOW", UseCPRMode.SHADOW),
    ("on", UseCPRMode.ON), ("true", UseCPRMode.ON), ("1", UseCPRMode.ON),
    (True, UseCPRMode.ON), (1, UseCPRMode.ON), (UseCPRMode.SHADOW, UseCPRMode.SHADOW),
])
def test_parse_three_states(raw, expected):
    assert parse_use_cpr(raw) is expected


@pytest.mark.parametrize("bad", ["maybe", "", 2, None, "enable"])
def test_parse_invalid_raises(bad):
    with pytest.raises(ValueError, match="cdi.use_cpr"):
        parse_use_cpr(bad)


# ---------- ② precedence: env > config > default ----------
def test_precedence_env_over_config():
    cfg = {"cdi": {"use_cpr": "on"}}
    assert load_mode(cfg, {"CPR_USE_CPR": "shadow"}) is UseCPRMode.SHADOW
    assert load_mode(cfg, {"CPR_USE_CPR": "off"}) is UseCPRMode.OFF


def test_precedence_config_when_env_absent():
    assert load_mode({"cdi": {"use_cpr": "shadow"}}, {}) is UseCPRMode.SHADOW
    assert load_mode({"cdi": {"use_cpr": "on"}}, {}) is UseCPRMode.ON


def test_empty_env_falls_through_to_config():
    assert load_mode({"cdi": {"use_cpr": "shadow"}},
                     {"CPR_USE_CPR": "  "}) is UseCPRMode.SHADOW


# ---------- ③ no config -> OFF ----------
def test_default_off():
    assert load_mode() is UseCPRMode.OFF
    assert load_mode(None, {}) is UseCPRMode.OFF
    assert load_mode({}, {}) is UseCPRMode.OFF
    assert load_mode({"other": 1}, {}) is UseCPRMode.OFF


# ---------- ④ OFF path never touches the CPR provider ----------
def _exploding_provider():
    raise AssertionError("CPR provider must not be called in OFF mode")


def test_off_does_not_invoke_cpr_provider():
    mode = load_mode()
    assert mode is UseCPRMode.OFF
    # Simulate the CDI-side gate: OFF skips the bridge entirely.
    shadow_diff = None
    if mode is UseCPRMode.SHADOW:
        shadow_diff = run_shadow(_exploding_provider, _exploding_provider)
    assert shadow_diff is None


# ---------- ⑥ ON without authorization -> CutoverNotAuthorized ----------
def test_on_cutover_guard():
    with pytest.raises(CutoverNotAuthorized, match="owner second confirmation"):
        ensure_cutover_authorized(UseCPRMode.ON)
    with pytest.raises(CutoverNotAuthorized):
        ensure_cutover_authorized("on")
    # explicit authorization later slice: no raise
    ensure_cutover_authorized(UseCPRMode.ON, authorized=True)
    ensure_cutover_authorized(UseCPRMode.OFF)
    ensure_cutover_authorized(UseCPRMode.SHADOW)


def test_on_config_resolves_but_guard_blocks():
    mode = load_mode({"cdi": {"use_cpr": "on"}}, {})
    assert mode is UseCPRMode.ON
    with pytest.raises(CutoverNotAuthorized):
        ensure_cutover_authorized(mode)


# ---------- ⑦ ledger -> view field mapping ----------
def test_ledger_to_view_mapping_and_none_gaps():
    view = ledger_to_artifact_view(_ledger())
    assert view.caliber == Caliber.STRICT_EFFECTIVE.value
    assert view.customer == "甲客户股份有限公司"
    assert {c.contract_no for c in view.contracts} == {"HT-001", "HT-002"}

    c1 = next(c for c in view.contracts if c.contract_no == "HT-001")
    assert c1.amount == 1000.0
    assert c1.customer == "甲客户股份有限公司"
    assert c1.seller == "梆梆安全"
    assert c1.end_user == "甲最终用户"
    assert c1.service_start == "2026-01-01"
    assert c1.dedup_status == "unique"
    assert c1.archived is True
    # PDL cannot supply these CDI deep fields -> None, never fabricated.
    assert c1.sign_date is None and c1.payment_status is None

    c2 = next(c for c in view.contracts if c.contract_no == "HT-002")
    assert c2.amount is None  # missing amount stays None

    p1 = next(p for p in view.projects if p.project_no == "PRJ-1")
    assert p1.contract_no == "HT-001"
    assert p1.contract_amount == 1000.0
    assert p1.ptype_raw == "formal"
    assert p1.phase_status is None and p1.acceptance_status is None
    p2 = next(p for p in view.projects if p.project_no == "PRJ-2")
    assert p2.contract_no is None and p2.contract_amount is None


# ---------- ⑧ diff: only-in-each-side + field mismatch ----------
def test_diff_views():
    cpr_view = ArtifactView(
        customer="甲", generated_at=NOW, caliber="strict_effective",
        contracts=[
            CDIContractRow("HT-1", "n1", "甲", "梆梆", "用户", 100.0, "CNY",
                           None, None, "已归档", "unique", True),
            CDIContractRow("HT-2", "n2", "甲", "梆梆", "用户", 200.0, "CNY",
                           None, None, "已归档", "unique", True),
        ],
        projects=[
            CDIProjectRow("P1", "p", "甲", "HT-1", 100.0, "CNY", None, None,
                          "formal"),
        ])
    baseline_view = ArtifactView(
        customer="甲", generated_at=NOW, caliber="strict_effective",
        contracts=[
            CDIContractRow("HT-1", "n1", "甲", "梆梆", "用户", 999.0, "CNY",
                           None, None, "已归档", "unique", True),
            CDIContractRow("HT-3", "n3", "甲", "梆梆", "用户", 300.0, "CNY",
                           None, None, "已归档", "unique", True),
        ],
        projects=[
            CDIProjectRow("P1", "p", "甲", "HT-1", 100.0, "CNY", None, None,
                          "formal"),
            CDIProjectRow("P9", "q", "甲", None, None, None, None, None, None),
        ])

    d = diff_views(cpr_view, baseline_view)
    assert isinstance(d, ShadowDiff)
    assert d.only_in_cpr == {"contracts": ["HT-2"], "projects": []}
    assert d.only_in_baseline == {"contracts": ["HT-3"], "projects": ["P9"]}
    assert len(d.field_mismatches) == 1
    mm = d.field_mismatches[0]
    assert (mm.kind, mm.key, mm.field, mm.cpr_value, mm.baseline_value) == (
        "contract", "HT-1", "amount", 100.0, 999.0)
    assert not d.is_clean


def test_diff_clean():
    v = ledger_to_artifact_view(_ledger())
    assert diff_views(v, v).is_clean


# ---------- ⑤ SHADOW runs diff and leaves baseline untouched ----------
def test_shadow_runs_and_returns_diff_without_changing_baseline():
    cpr_view = ledger_to_artifact_view(_ledger())
    baseline = ledger_to_artifact_view(_ledger())
    calls = {"n": 0}

    def cpr_provider():
        return cpr_view

    def baseline_provider():
        calls["n"] += 1
        # baseline provider returns an independent object; it is only read.
        return ArtifactView(baseline.customer, baseline.generated_at,
                            baseline.caliber, list(baseline.contracts),
                            list(baseline.projects))

    d = run_shadow(cpr_provider, baseline_provider)
    assert d.is_clean
    assert calls["n"] == 1
    # baseline object content unchanged by shadow
    assert baseline is not None and len(baseline.contracts) == 2


# ---------- ⑨ run_shadow provider failure -> ShadowCompareError ----------
@pytest.mark.parametrize("fail_side", ["cpr", "baseline"])
def test_shadow_provider_failure_wrapped(fail_side):
    def boom():
        raise RuntimeError("upstream exploded")

    ok = lambda: ledger_to_artifact_view(_ledger())
    with pytest.raises(ShadowCompareError, match="provider failed"):
        if fail_side == "cpr":
            run_shadow(boom, ok)
        else:
            run_shadow(ok, boom)


def test_shadow_error_does_not_reach_main_path_semantics():
    """CDI main delivery continues when shadow raises: catch and carry on."""
    delivered = []

    def cdi_main_delivery():
        delivered.append("artifact")  # main path never calls shadow providers

    def cpr_provider():
        raise RuntimeError("shadow only failure")

    try:
        run_shadow(cpr_provider, cpr_provider)
    except ShadowCompareError as exc:
        assert "shadow only failure" in str(exc)
    cdi_main_delivery()  # still executed
    assert delivered == ["artifact"]


# ---------- ⑩ caliber: STRICT drops the void contract; INCLUDE keeps it ----------
def _ledger_with_void() -> Ledger:
    led = _ledger()
    led.contracts.append(
        _contract("HT-VOID", amount=500.0, status="无效",
                  ext={"invalid_reason": "客户取消"}))
    return led


def test_caliber_strict_vs_unique_include_void():
    led = _ledger_with_void()
    strict = ledger_to_artifact_view(led, Caliber.STRICT_EFFECTIVE)
    include = ledger_to_artifact_view(led, Caliber.UNIQUE_INCLUDE_VOID)

    assert len(strict.contracts) == 2
    assert len(include.contracts) == 3  # exactly one more (the void row)
    assert "HT-VOID" not in {c.contract_no for c in strict.contracts}
    void_row = next(c for c in include.contracts if c.contract_no == "HT-VOID")
    assert void_row.archived is False
    assert void_row.status == "无效"

    # caliber recorded in views and in the diff (explainability of 119 vs 116)
    d = diff_views(include, strict)
    assert d.caliber == "unique_include_void"
    assert d.only_in_cpr == {"contracts": ["HT-VOID"], "projects": []}
    assert d.only_in_baseline == {"contracts": [], "projects": []}


def test_duplicate_contract_excluded_in_both_calibers():
    led = _ledger_with_void()
    led.contracts.append(
        _contract("HT-DUP", dedup=DedupStatus.DUPLICATE_OF,
                  status="已归档"))
    for caliber in Caliber:
        view = ledger_to_artifact_view(led, caliber)
        nos = {c.contract_no for c in view.contracts}
        assert "HT-DUP" not in nos
