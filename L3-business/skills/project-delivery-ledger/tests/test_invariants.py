"""PDL slice 2 — §4 invariant validator tests (ACCEPTANCE §2, T-05..T-15).

Pure in-memory fixtures; no network, no IO. A valid baseline ledger is built
by :func:`build_ledger`; every negative case mutates exactly one rule.
Source ids are arbitrary (jira/salesforce/...) to prove source neutrality.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from pdl import (
    Contract,
    CustomerEntity,
    Evidenced,
    FetchProof,
    Ledger,
    Link,
    PerformanceObligation,
    Project,
    Thresholds,
    WorkItem,
    validate_ledger,
)

NOW = datetime.fromisoformat("2026-12-16T12:00:00+08:00")
TS_JIRA = "2026-12-16T10:00:00+08:00"
TS_SF = "2026-12-16T11:00:00+08:00"


# --------------------------------------------------------------------------- #
# Fixture builders
# --------------------------------------------------------------------------- #

def ev(grade="verified", source="jira", observed_at=TS_JIRA, note=None):
    return Evidenced(grade=grade, source=source, observed_at=observed_at, note=note)


def customer(resolved=True):
    return CustomerEntity(
        canonical_name="acme",
        aliases=["Acme Co"],
        exclude=[],
        resolve_state="resolved" if resolved else "ambiguous",
        evidence=ev(),
    )


def contract(no="C-1", amount=100000.0, currency="CNY", status="生效",
             dedup="unique", duplicate_of=None):
    return Contract(
        contract_no=no, name=f"contract {no}", buyer="acme", seller="bangcle",
        end_user="acme", amount=amount, currency=currency, status=status,
        service_start=None, service_end=None, dedup_status=dedup,
        duplicate_of=duplicate_of, evidence=ev(source="salesforce",
                                               observed_at=TS_SF),
    )


def project(no="P-1", ptype="formal"):
    return Project(project_no=no, name=f"project {no}", ptype=ptype,
                   status_raw="进行中", year=2026, evidence=ev())


def wi(number="WI-1", project_no="P-1", owner="alice"):
    return WorkItem(number=number, project_no=project_no, name=f"wi {number}",
                    status_raw="open", owner=owner, issue_type="task",
                    attachment_count=0, discussion_count=0, evidence=ev())


def obl(number="OB-1", project_no="P-1", state="done", product_grade="verified"):
    return PerformanceObligation(
        obligation_no=number, project_no=project_no, name=f"obl {number}",
        product_line="suite", product_line_grade=product_grade, state=state,
        status_raw=state, evidence=ev())


def link(contract_no="C-1", project_no="P-1", confidence="exact", *,
         matched_by=None, gate1_decided=True, evidence=None):
    if matched_by is None and confidence == "exact":
        matched_by = [contract_no]
    return Link(contract_no=contract_no, project_no=project_no,
                confidence=confidence, score=None,
                evidence=evidence or ev(), matched_by=matched_by or [],
                gate1_decided=gate1_decided)


def proof(source_id, fetched_at=TS_JIRA, page_capped=False):
    return FetchProof(source=source_id, source_id=source_id,
                      fetched_at=fetched_at, page_capped=page_capped,
                      last_page_size=10, page_size=50,
                      has_next_explicit=False, uri=f"https://example.test/{source_id}")


def build_ledger(**overrides):
    """A valid, deliverable baseline ledger."""
    defaults = dict(
        customer=customer(),
        ambiguity=None,
        generated_at="2026-12-16T12:05:00+08:00",
        spec_version="1.0",
        contracts=[contract()],
        projects=[project()],
        work_items=[wi()],
        obligations=[obl("OB-1", "P-1", "done"), obl("OB-2", "P-1", "open")],
        links=[link()],
        proofs={"jira": proof("jira", TS_JIRA),
                "salesforce": proof("salesforce", TS_SF)},
        referenced_sources=["jira", "salesforce"],
        metrics={"amounts_by_currency": {"CNY": 100000.0}},
        quality={},
    )
    defaults.update(overrides)
    return Ledger(**defaults)


def codes(report, severity=None):
    return sorted(v.code for v in report.violations
                  if severity is None or v.severity == severity)


# --------------------------------------------------------------------------- #
# T-05 / T-05b — I-ENTITY
# --------------------------------------------------------------------------- #

def test_T05_ambiguous_entity_with_report_is_error():
    ledger = build_ledger(
        customer=customer(resolved=False),
        ambiguity=__import__("pdl").AmbiguityReport(
            customer_ref="acme", candidates=[customer(False)],
            reasons=["two distinct legal entities"], exclude_hits=[],
            evidence=ev()),
    )
    report = validate_ledger(ledger, now=NOW)
    assert "I-ENTITY" in codes(report, "error")
    assert report.violations[0].ref == {"customer": "acme"}
    assert not report.ok


def test_T05_ambiguous_entity_without_report_is_error():
    ledger = build_ledger(customer=customer(resolved=False), ambiguity=None)
    assert "I-ENTITY" in codes(validate_ledger(ledger, now=NOW), "error")


def test_T05b_resolved_entity_passes():
    report = validate_ledger(build_ledger(), now=NOW)
    assert "I-ENTITY" not in codes(report)


# --------------------------------------------------------------------------- #
# T-06 / T-06b — I-WI-COUNT
# --------------------------------------------------------------------------- #

def test_T06_work_item_unknown_project_is_error():
    ledger = build_ledger(work_items=[wi("WI-9", "P-404")])
    report = validate_ledger(ledger, now=NOW)
    assert "I-WI-COUNT" in codes(report, "error")
    v = [v for v in report.violations if v.code == "I-WI-COUNT"][0]
    assert v.ref == {"work_item": "WI-9", "project_no": "P-404"}


def test_T06b_work_item_count_conservation_passes():
    ledger = build_ledger(work_items=[wi("WI-1", "P-1"), wi("WI-2", "P-1")])
    assert "I-WI-COUNT" not in codes(validate_ledger(ledger, now=NOW))


# --------------------------------------------------------------------------- #
# T-07 / T-07b — I-OBL-SUM
# --------------------------------------------------------------------------- #

def test_T07_obligation_done_open_sum_broken_is_error():
    ledger = build_ledger(obligations=[obl("OB-1", "P-1", state="blocked")])
    report = validate_ledger(ledger, now=NOW)
    assert "I-OBL-SUM" in codes(report, "error")


def test_T07_obligation_unknown_project_is_error():
    ledger = build_ledger(obligations=[obl("OB-1", "P-404", "open")])
    assert "I-OBL-SUM" in codes(validate_ledger(ledger, now=NOW), "error")


def test_T07b_obligation_sum_passes():
    assert "I-OBL-SUM" not in codes(validate_ledger(build_ledger(), now=NOW))


# --------------------------------------------------------------------------- #
# T-08a / T-08b — I-LINK-BUCKET
# --------------------------------------------------------------------------- #

def test_T08a_one_project_two_contracts_passes():
    ledger = build_ledger(
        contracts=[contract("C-1", 100000.0), contract("C-2", 200000.0)],
        links=[link("C-1", "P-1", "exact"), link("C-2", "P-1", "exact")],
        metrics={"amounts_by_currency": {"CNY": 300000.0}},
    )
    report = validate_ledger(ledger, now=NOW)
    assert "I-LINK-BUCKET" not in codes(report)
    assert report.ok


def test_T08b_link_references_unknown_contract_is_error():
    ledger = build_ledger(links=[
        link("C-404", "P-1", "fuzzy"),
        link("C-1", None, "none", matched_by=[], gate1_decided=False),
    ])
    report = validate_ledger(ledger, now=NOW)
    assert codes(report, "error") == ["I-LINK-BUCKET"]


def test_link_bucket_row_counts_must_sum_to_total():
    ledger = build_ledger(links=[
        link("C-1", "P-1", "exact"),
        replace(link(), confidence="weird", contract_no=None, project_no=None,
                matched_by=[]),
    ])
    report = validate_ledger(ledger, now=NOW)
    assert "I-LINK-BUCKET" in codes(report, "error")


# --------------------------------------------------------------------------- #
# T-09c — I-EXACT-KEY
# --------------------------------------------------------------------------- #

def test_T09c_exact_without_verified_evidence_is_error():
    ledger = build_ledger(links=[link(
        "C-1", "P-1", "exact", evidence=ev("inferred", None, None, "guess"))])
    report = validate_ledger(ledger, now=NOW)
    assert "I-EXACT-KEY" in codes(report, "error")
    assert "I-FUZZY-GATE" not in codes(report)  # downgrade is the upstream's job


def test_exact_without_contract_no_key_in_matched_by_is_error():
    bad = link("C-1", "P-1", "exact", matched_by=["fuzzy-name-similarity"])
    ledger = build_ledger(links=[bad])
    assert "I-EXACT-KEY" in codes(validate_ledger(ledger, now=NOW), "error")


def test_exact_pointing_at_missing_contract_is_error():
    ledger = build_ledger(links=[
        link("C-404", "P-1", "exact", matched_by=["C-404"]),
        link("C-1", None, "none", matched_by=[], gate1_decided=False),
    ])
    report = validate_ledger(ledger, now=NOW)
    assert "I-EXACT-KEY" in codes(report, "error")
    assert "I-LINK-BUCKET" in codes(report, "error")


def test_exact_key_path_positive_has_no_error():
    assert "I-EXACT-KEY" not in codes(validate_ledger(build_ledger(), now=NOW))


# --------------------------------------------------------------------------- #
# T-10 / T-10b — I-FUZZY-GATE
# --------------------------------------------------------------------------- #

def test_T10_fuzzy_undecided_is_error():
    ledger = build_ledger(links=[
        link("C-1", "P-1", "fuzzy", gate1_decided=False)])
    assert "I-FUZZY-GATE" in codes(validate_ledger(ledger, now=NOW), "error")


def test_T10b_fuzzy_decided_passes():
    ledger = build_ledger(links=[
        link("C-1", "P-1", "fuzzy", gate1_decided=True)])
    assert "I-FUZZY-GATE" not in codes(validate_ledger(ledger, now=NOW))


# --------------------------------------------------------------------------- #
# T-11p / T-11c / T-11b — I-NONE-EXPLICIT (two-sided)
# --------------------------------------------------------------------------- #

def test_T11p_project_without_none_placeholder_is_error():
    ledger = build_ledger(projects=[project("P-1"), project("P-2", "poc")])
    report = validate_ledger(ledger, now=NOW)
    assert "I-NONE-EXPLICIT" in codes(report, "error")
    v = [v for v in report.violations if v.code == "I-NONE-EXPLICIT"][0]
    assert v.ref == {"project_no": "P-2", "side": "project"}


def test_T11c_contract_without_none_placeholder_is_error():
    ledger = build_ledger(
        contracts=[contract("C-1"), contract("C-2", amount=None)],
    )
    report = validate_ledger(ledger, now=NOW)
    assert "I-NONE-EXPLICIT" in codes(report, "error")
    v = [v for v in report.violations if v.code == "I-NONE-EXPLICIT"][0]
    assert v.ref == {"contract_no": "C-2", "side": "contract"}


def test_T11b_both_sides_have_none_placeholders_passes():
    ledger = build_ledger(
        contracts=[contract("C-1"), contract("C-2", amount=None)],
        projects=[project("P-1"), project("P-2", "poc")],
        links=[
            link("C-1", "P-1", "exact"),
            link(None, "P-2", "none", matched_by=[], gate1_decided=False),
            link("C-2", None, "none", matched_by=[], gate1_decided=False),
        ],
    )
    assert "I-NONE-EXPLICIT" not in codes(validate_ledger(ledger, now=NOW))


# --------------------------------------------------------------------------- #
# T-12 — I-NO-DUP-PROJ
# --------------------------------------------------------------------------- #

def test_T12_duplicate_project_no_is_error():
    ledger = build_ledger(projects=[project("P-1"), project("P-1")])
    report = validate_ledger(ledger, now=NOW)
    assert "I-NO-DUP-PROJ" in codes(report, "error")
    assert {"project_no": "P-1"} in [
        v.ref for v in report.violations if v.code == "I-NO-DUP-PROJ"]


def test_unique_project_no_positive():
    assert "I-NO-DUP-PROJ" not in codes(validate_ledger(build_ledger(), now=NOW))


# --------------------------------------------------------------------------- #
# T-13 / T-13b / T-13jira — I-PROOF (source-neutral, fail-closed)
# --------------------------------------------------------------------------- #

def test_T13_page_capped_proof_is_error():
    proofs = {"jira": proof("jira", TS_JIRA, page_capped=True),
              "salesforce": proof("salesforce", TS_SF)}
    ledger = build_ledger(proofs=proofs)
    report = validate_ledger(ledger, now=NOW)
    assert "I-PROOF" in codes(report, "error")
    v = [v for v in report.violations if v.code == "I-PROOF"][0]
    assert v.ref == {"source_id": "jira"}


def test_T13b_missing_proof_for_referenced_source_is_error():
    ledger = build_ledger(proofs={"jira": proof("jira")})  # salesforce dropped
    report = validate_ledger(ledger, now=NOW)
    assert "I-PROOF" in codes(report, "error")
    assert {"source_id": "salesforce"} in [
        v.ref for v in report.violations if v.code == "I-PROOF"]


def test_T13jira_logic_is_source_id_neutral():
    # No ones/oa assumptions whatsoever: arbitrary ids work the same way.
    ledger = build_ledger(
        proofs={"jira": proof("jira"), "salesforce": proof("salesforce", TS_SF)},
        referenced_sources=["jira", "salesforce"])
    assert "I-PROOF" not in codes(validate_ledger(ledger, now=NOW))

    capped = build_ledger(
        proofs={"jira": proof("jira"),
                "salesforce": proof("salesforce", TS_SF, page_capped=True)},
        referenced_sources=["jira", "salesforce"])
    v = [v for v in validate_ledger(capped, now=NOW).violations
         if v.code == "I-PROOF"]
    assert v and v[0].ref == {"source_id": "salesforce"}

    custom = build_ledger(
        proofs={"crm-x": proof("crm-x"), "ticketing-y": proof("ticketing-y", TS_SF)},
        referenced_sources=["crm-x", "ticketing-y"])
    assert "I-PROOF" not in codes(validate_ledger(custom, now=NOW))


# --------------------------------------------------------------------------- #
# I-EVIDENCE
# --------------------------------------------------------------------------- #

def test_verified_evidence_requires_source_and_observed_at():
    # missing source
    c1 = contract()
    c1.evidence = ev("verified", source=None, observed_at=TS_SF)
    r1 = validate_ledger(build_ledger(contracts=[c1]), now=NOW)
    assert "I-EVIDENCE" in codes(r1, "error")
    # missing observed_at
    c2 = contract()
    c2.evidence = ev("verified", source="salesforce", observed_at=None)
    r2 = validate_ledger(build_ledger(contracts=[c2]), now=NOW)
    assert "I-EVIDENCE" in codes(r2, "error")


def test_inferred_evidence_requires_note():
    p1 = project()
    p1.evidence = ev("inferred", source=None, observed_at=None, note=None)
    report = validate_ledger(build_ledger(projects=[p1]), now=NOW)
    assert "I-EVIDENCE" in codes(report, "error")


def test_evidence_complete_positive():
    assert "I-EVIDENCE" not in codes(validate_ledger(build_ledger(), now=NOW))


# --------------------------------------------------------------------------- #
# T-14 / T-14b — I-AMOUNT
# --------------------------------------------------------------------------- #

def _dedup_ledger(declared_cny):
    master = contract("C-1", 1000.0)
    dupe = contract("C-2", 100.0, dedup="duplicate_of", duplicate_of="C-1")
    void = contract("C-3", 50.0, status="作废")
    return build_ledger(
        contracts=[master, dupe, void],
        links=[
            link("C-1", "P-1", "exact"),
            link("C-2", None, "none", matched_by=[], gate1_decided=False),
            link("C-3", None, "none", matched_by=[], gate1_decided=False),
        ],
        metrics={"amounts_by_currency": {"CNY": declared_cny}},
    )


def test_T14_void_and_duplicate_excluded_but_listed_separately():
    report = validate_ledger(_dedup_ledger(1000.0), now=NOW)
    assert "I-AMOUNT" not in codes(report, "error")
    assert report.valid_amounts == {"CNY": 1000.0}
    excluded = {e["contract_no"]: e for e in report.excluded_contracts}
    assert set(excluded) == {"C-2", "C-3"}
    assert excluded["C-2"]["reason"] == "duplicate_of"
    assert excluded["C-2"]["duplicate_of"] == "C-1"
    assert excluded["C-3"]["reason"] == "void_status:作废"
    assert report.ok  # W-DEDUP may warn, but no error blocks delivery


def test_T14_invalid_status_also_excluded():
    invalid = contract("C-4", 70.0, status="无效")
    ledger = build_ledger(
        contracts=[contract("C-1", 1000.0), invalid],
        links=[
            link("C-1", "P-1", "exact"),
            link("C-4", None, "none", matched_by=[], gate1_decided=False),
        ],
        metrics={"amounts_by_currency": {"CNY": 1000.0}},
    )
    report = validate_ledger(ledger, now=NOW)
    assert report.valid_amounts == {"CNY": 1000.0}
    assert report.excluded_contracts[0]["reason"] == "void_status:无效"


def test_T14b_per_currency_aggregate_mismatch_is_error():
    report = validate_ledger(_dedup_ledger(999.0), now=NOW)
    assert "I-AMOUNT" in codes(report, "error")
    v = [v for v in report.violations if v.code == "I-AMOUNT"][0]
    assert v.ref["currency"] == "CNY"
    assert v.ref["declared"] == 999.0
    assert v.ref["recomputed"] == 1000.0


def test_amount_multicurrency_buckets_reconcile():
    ledger = build_ledger(
        contracts=[contract("C-1", 100.0, "CNY"),
                   contract("C-2", 50.0, "USD")],
        links=[link("C-1", "P-1", "exact"),
               link("C-2", None, "none", matched_by=[], gate1_decided=False)],
        metrics={"amounts_by_currency": {"CNY": 100.0, "USD": 50.0}},
    )
    report = validate_ledger(ledger, now=NOW)
    assert "I-AMOUNT" not in codes(report)
    assert report.valid_amounts == {"CNY": 100.0, "USD": 50.0}


# --------------------------------------------------------------------------- #
# T-15 — WARNs never block
# --------------------------------------------------------------------------- #

def test_T15_all_warns_fire_but_ledger_deliverable():
    stale_jira = (NOW - timedelta(days=10)).isoformat()
    dup = contract("C-2", amount=None, dedup="duplicate_of", duplicate_of="C-1")
    ledger = build_ledger(
        contracts=[contract("C-1", 100000.0), dup],
        work_items=[wi("WI-1", "P-1", owner=None),
                    wi("WI-2", "P-1", owner=""),
                    wi("WI-3", "P-1", owner="bob"),
                    wi("WI-4", "P-1", owner="carol")],
        obligations=[obl("OB-1", "P-1", "done", "verified"),
                     obl("OB-2", "P-1", "open", "inferred")],
        links=[link("C-1", "P-1", "exact"),
               link("C-2", None, "none", matched_by=[], gate1_decided=False)],
        proofs={"jira": proof("jira", stale_jira),
                "salesforce": proof("salesforce", TS_SF)},
        metrics={"amounts_by_currency": {"CNY": 100000.0}},
    )
    report = validate_ledger(ledger, now=NOW)
    assert codes(report, "warn") == [
        "W-DEDUP", "W-OWNER-MISSING", "W-PRODUCT-INFERRED", "W-STALE-SOURCE"]
    assert codes(report, "error") == []
    assert report.has_errors is False
    assert report.ok is True


def test_threshold_injection_suppresses_stale_warning():
    stale_jira = (NOW - timedelta(days=10)).isoformat()
    ledger = build_ledger(
        proofs={"jira": proof("jira", stale_jira),
                "salesforce": proof("salesforce", TS_SF)})
    report = validate_ledger(
        ledger, now=NOW, thresholds=Thresholds(stale_days=30))
    assert "W-STALE-SOURCE" not in codes(report, "warn")


# --------------------------------------------------------------------------- #
# Purity / signature
# --------------------------------------------------------------------------- #

def test_purity_same_ledger_same_now_replays_identically():
    ledger = build_ledger()
    r1 = validate_ledger(ledger, now=NOW)
    r2 = validate_ledger(ledger, now=NOW)
    assert r1 == r2
    assert [tuple(v.__dict__.values()) for v in r1.violations] == \
           [tuple(v.__dict__.values()) for v in r2.violations]
    # the T-15 warn-heavy ledger replays identically too
    warnish = build_ledger(proofs={"jira": proof("jira"),
                                   "salesforce": proof("salesforce")})
    w1 = validate_ledger(warnish, now=NOW)
    w2 = validate_ledger(warnish, now=NOW)
    assert w1 == w2


def test_now_is_required_and_must_be_datetime():
    with pytest.raises(TypeError):
        validate_ledger(build_ledger(), now="2026-12-16T12:00:00+08:00")


def test_baseline_report_is_deliverable():
    report = validate_ledger(build_ledger(), now=NOW)
    assert report.violations == []
    assert report.ok and not report.has_errors
