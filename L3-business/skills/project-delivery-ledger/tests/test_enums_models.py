"""PDL slice-1: enums and §3 data models (source-neutral, zero IO)."""
import json
import pathlib

import pytest

from pdl import enums
from pdl import models

SKILL_ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_evidence_grade_members():
    assert enums.EvidenceGrade.VERIFIED.value == "verified"
    assert enums.EvidenceGrade.INFERRED.value == "inferred"
    assert enums.EvidenceGrade.MISSING.value == "missing"
    assert {m.value for m in enums.EvidenceGrade} == {"verified", "inferred", "missing"}


def test_resolve_state_project_type_link_confidence_obligation_dedup():
    assert {m.value for m in enums.ResolveState} == {"resolved", "ambiguous"}
    assert {m.value for m in enums.ProjectType} == {
        "formal", "poc", "pre_sales", "supplement", "unknown",
    }
    assert {m.value for m in enums.LinkConfidence} == {"exact", "fuzzy", "none"}
    assert {m.value for m in enums.ObligationState} == {"done", "open"}
    assert {m.value for m in enums.DedupStatus} == {"unique", "duplicate_of"}


def test_evidenced_constructible_with_three_grades():
    ev = models.Evidenced(
        grade=enums.EvidenceGrade.VERIFIED,
        source="jira",
        observed_at="2026-12-16T10:00:00+08:00",
        note=None,
    )
    assert ev.grade is enums.EvidenceGrade.VERIFIED
    assert ev.source == "jira"
    assert models.Evidenced(grade="inferred", source=None, observed_at=None, note="n").grade == "inferred"


def test_customer_entity_constructible():
    cust = models.CustomerEntity(
        canonical_name="acme",
        aliases=[],
        exclude=[],
        resolve_state=enums.ResolveState.RESOLVED,
        evidence=models.Evidenced(grade="missing", source=None, observed_at=None, note=None),
    )
    assert cust.canonical_name == "acme"
    assert cust.aliases == []


def test_ambiguity_report_constructible():
    cand = models.CustomerEntity(
        canonical_name="a", aliases=[], exclude=[], resolve_state="ambiguous",
        evidence=models.Evidenced(grade="missing", source=None, observed_at=None, note=None),
    )
    rep = models.AmbiguityReport(
        customer_ref="acme",
        candidates=[cand],
        reasons=["r"],
        exclude_hits=[],
        evidence=cand.evidence,
    )
    assert rep.candidates[0].canonical_name == "a"


def test_contract_project_workitem_obligation_constructible():
    ev = models.Evidenced(grade="missing", source=None, observed_at=None, note=None)
    c = models.Contract(
        contract_no="C1", name="n", buyer="b", seller="s", end_user="u",
        amount=None, currency="CNY", status="有效",
        service_start=None, service_end=None,
        dedup_status="unique", duplicate_of=None, evidence=ev, vendor_ext={},
    )
    assert c.contract_no == "C1"
    p = models.Project(
        project_no="P1", name="pn", ptype="formal", status_raw="进行中", year=2026,
        evidence=ev, vendor_ext={},
    )
    assert p.year == 2026
    w = models.WorkItem(
        number="W1", project_no="P1", name="wn", status_raw="open", owner=None,
        issue_type="task", attachment_count=0, discussion_count=0, evidence=ev,
    )
    assert w.attachment_count == 0
    o = models.PerformanceObligation(
        obligation_no="O1", project_no="P1", name="on",
        product_line=None, product_line_grade="missing",
        state="open", status_raw="x", evidence=ev,
    )
    assert o.state == "open"


def test_link_and_fetch_proof_constructible():
    ev = models.Evidenced(grade="verified", source="salesforce", observed_at="t", note=None)
    link = models.Link(
        contract_no="C1", project_no="P1", confidence="exact", score=None,
        evidence=ev, matched_by=["contract_no"], gate1_decided=False,
    )
    assert link.matched_by == ["contract_no"]
    proof = models.FetchProof(
        source="jira", source_id="jira", fetched_at="2026-12-16T10:00:00+08:00",
        page_capped=False, last_page_size=1, page_size=50,
        has_next_explicit=False, uri="https://example.test/jira",
    )
    assert proof.page_capped is False


def test_ledger_proofs_open_source_ids_no_vendor_keys():
    """B2: proofs is dict[str, FetchProof]; arbitrary source ids (jira/salesforce)."""
    ev = models.Evidenced(grade="verified", source="jira", observed_at="t", note=None)
    cust = models.CustomerEntity(
        canonical_name="acme", aliases=[], exclude=[], resolve_state="resolved", evidence=ev,
    )
    proofs = {
        "jira": models.FetchProof(
            source="Jira", source_id="jira", fetched_at="t", page_capped=False,
            last_page_size=1, page_size=50, has_next_explicit=False, uri="u",
        ),
        "salesforce": models.FetchProof(
            source="Salesforce", source_id="salesforce", fetched_at="t", page_capped=False,
            last_page_size=0, page_size=50, has_next_explicit=False, uri="u2",
        ),
    }
    ledger = models.Ledger(
        customer=cust, ambiguity=None, generated_at="t", spec_version="1.0",
        contracts=[], projects=[], work_items=[], obligations=[], links=[],
        proofs=proofs, referenced_sources=["jira", "salesforce"],
        metrics={}, quality={},
    )
    assert set(ledger.proofs) == {"jira", "salesforce"}
    assert "ones" not in ledger.proofs and "oa" not in ledger.proofs
    assert ledger.referenced_sources == ["jira", "salesforce"]
    # Arbitrary new source id can be added at runtime — open mapping.
    ledger.proofs["hubspot"] = models.FetchProof(
        source="HubSpot", source_id="hubspot", fetched_at="t", page_capped=False,
        last_page_size=0, page_size=50, has_next_explicit=False, uri="u3",
    )
    assert "hubspot" in ledger.proofs


def test_schema_file_parses_and_models_are_documented():
    schema_path = SKILL_ROOT / "contracts" / "ledger-schema.json"
    with open(schema_path, encoding="utf-8") as fh:
        schema = json.load(fh)
    assert schema["$schema"].replace("https://", "http://", 1).startswith("http://json-schema.org/draft/")
    defs = schema.setdefault("$defs", schema.get("definitions", {}))
    for name in (
        "EvidenceGrade", "ResolveState", "ProjectType", "LinkConfidence",
        "ObligationState", "DedupStatus", "Evidenced", "CustomerEntity",
        "AmbiguityReport", "Contract", "Project", "WorkItem",
        "PerformanceObligation", "Link", "FetchProof", "Ledger",
    ):
        assert name in defs, name
    ledger_def = defs["Ledger"]
    props = ledger_def["properties"]
    proofs = props["proofs"]
    # Open additionalProperties mapping to FetchProof; no hardcoded vendor keys.
    assert proofs["type"] == "object"
    assert proofs.get("properties") is None
    assert proofs["additionalProperties"]["$ref"] == "#/$defs/FetchProof"
    for bad in ("ones", "oa"):
        assert bad not in json.dumps(proofs)
    ref = props["referenced_sources"]["items"]["type"]
    assert ref == "string"
