"""CPR slice 7 — linker three-tier matching + gate1 adjudication (strict TDD).

Pure logic, synthetic fixtures only, ZERO network/browser. All clock values
are derived from input evidence (the linker itself never reads a clock).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pdl import (
    Contract, CustomerEntity, DedupStatus, Evidenced, EvidenceGrade,
    FetchProof, Link, LinkConfidence, ObligationState, PerformanceObligation,
    Project, ProjectType, ResolveState, WorkItem,
)
from pdl.scoring import LinkSignals, LinkWeights

from cpr import (
    CheckpointStore, Engine, EngineContext, S4_FUZZY_PENDING, S5_READY,
    assemble_and_validate,
)
from cpr.linker import (
    LinkThresholds, contract_year, end_user_equal, gate1_decide, match,
    name_similarity, normalize_contract_no, product_overlap, signals_for,
)

SH = timezone(timedelta(hours=8))
OBS = "2026-12-17T12:00:00+08:00"
ACME = "合成示例有限公司"


def ev(grade=EvidenceGrade.VERIFIED, source="oa", note="synthetic", at=OBS):
    return Evidenced(grade, source, at, note)


def contract(no="XSZS2601019001", *, name="合成示例安全平台合同", buyer=ACME,
             end_user=ACME, product="安全检测", status="已归档", ext=None):
    vx = {"product_category": product}
    if ext:
        vx.update(ext)
    return Contract(
        contract_no=no, name=name, buyer=buyer, seller=ACME, end_user=end_user,
        amount=1000.0, currency="CNY", status=status,
        service_start=None, service_end=None,
        dedup_status=DedupStatus.UNIQUE, duplicate_of=None,
        evidence=Evidenced(EvidenceGrade.VERIFIED, "oa", OBS, "oa row"),
        vendor_ext=vx)


def project(pno="SSXM-2026-0001", *, name="合成示例-安全平台正式项目 SSXM-2026-0001",
            year=2026, hint="XSZS2601019001", products=None, end_user=None,
            uuid="SynP1"):
    vx = {"ones_uuid": uuid, "contract_no_hint": hint}
    if products is not None:
        vx["products"] = products
    if end_user is not None:
        vx["end_user"] = end_user
    return Project(project_no=pno, name=name, ptype=ProjectType.FORMAL,
                   status_raw="进行中", year=year,
                   evidence=Evidenced(EvidenceGrade.VERIFIED, "ones", OBS,
                                      "ones project"), vendor_ext=vx)


# ── ① exact key hit → EXACT and excluded from fuzzy path ────────────────
def test_exact_key_hit_produces_exact_only():
    c, p = contract(), project()
    links = match([c], [p])
    assert len(links) == 1
    link = links[0]
    assert link.confidence == LinkConfidence.EXACT
    assert link.score == 1.0
    assert "contract_no_exact" in link.matched_by
    assert link.contract_no in link.matched_by  # I-EXACT-KEY requirement
    assert link.evidence.grade == EvidenceGrade.VERIFIED


def test_exact_normalizes_space_and_case():
    c = contract("xszs 2601019001")
    p = project(hint="  XSZS2601019001 ")
    links = match([c], [p])
    assert [l.confidence for l in links] == [LinkConfidence.EXACT]
    assert normalize_contract_no("xszs 26") == "XSZS26"


def test_exact_pair_excluded_from_fuzzy_output():
    c1 = contract("XSZS2601019001")
    c2 = contract("XSZS2599999999", end_user="无关客户有限公司",
                  buyer="无关客户有限公司", name="无关合同")
    p = project()
    links = match([c1, c2], [p])
    # only the exact pair exists; c2 x p never enters the fuzzy stage because
    # the project already has an exact contract (pair removed both sides)
    exact = [l for l in links if l.confidence == LinkConfidence.EXACT]
    assert [(l.contract_no, l.project_no) for l in exact] == \
           [("XSZS2601019001", "SSXM-2026-0001")]
    assert all(not (l.contract_no == "XSZS2599999999") for l in links)


# ── ② PDL-REQ-09 regression: a perfect score can NEVER be exact ─────────
def test_high_score_never_exact_without_key():
    # same contract-no digits as an exact key would carry, but the ONES side
    # has NO hint: the key path cannot fire even with four perfect signals.
    c = contract("XSZS2601017777", name="合成示例安全平台合同",
                 end_user=ACME, product="安全检测")
    p = project("SSXM-2026-0002", hint=None, year=2026,
                name="合成示例安全平台合同", products=[{"name": "安全检测"}],
                end_user=ACME, uuid="u2")
    links = match([c], [p])
    assert len(links) == 1
    link = links[0]
    assert link.confidence == LinkConfidence.FUZZY
    assert link.score == pytest.approx(1.0)
    assert "contract_no_exact" not in link.matched_by
    assert link.evidence.grade == EvidenceGrade.INFERRED


# ── ③ signal pure functions ─────────────────────────────────────────────
def test_end_user_signal_equal_missing_different():
    p = project(end_user=ACME)
    assert end_user_equal(contract(end_user=ACME), p) is True
    assert end_user_equal(contract(end_user="其他客户有限公司"),
                          project(end_user="其他客户有限公司")) is True
    # containment in project name also counts
    assert end_user_equal(contract(end_user=ACME), project(end_user=None)) is True
    assert end_user_equal(contract(end_user="毫不相干有限公司"),
                          project(end_user=None, name="某神秘工程 SSXM-2026-0100")) \
        is False
    # one side missing → degraded False, never an exception
    c_missing = contract(end_user="", buyer="")
    assert end_user_equal(c_missing, project(end_user=ACME)) is False


def test_year_signal_equal_off_by_one_missing():
    assert signals_for(contract(), project(year=2026)).year_equal is True
    assert signals_for(contract(), project(year=2025)).year_equal is False
    # year parsed from the XSZSYY prefix: positions 5-6 → 20YY
    assert contract_year(contract("XSZS2501018800")) == 2025
    p_no_year = project(year=None)
    assert signals_for(contract(), p_no_year).year_equal is False
    c_ext_year = contract("HT-9", ext={"签约年份": "归档于2024年Q1"})
    assert contract_year(c_ext_year) == 2024


def test_product_overlap_jaccard_boundaries():
    assert product_overlap(["a"], ["a"]) == pytest.approx(1.0)
    assert product_overlap(["a"], ["a", "b"]) == pytest.approx(0.5)
    assert product_overlap(["a"], ["b"]) == pytest.approx(0.0)
    # either side missing products → 0.0, deterministic
    assert product_overlap([], ["a"]) == 0.0
    # Chinese categories tokenize deterministically (char unigrams+bigrams)
    assert 0.0 < product_overlap(["安全检测"], ["安全检测服务"]) < 1.0


def test_name_similarity_is_order_insensitive_and_pure():
    assert name_similarity("a b", "b a") == pytest.approx(1.0)  # token-sort
    assert name_similarity("a b", "a c") == pytest.approx(1 / 3)
    assert name_similarity("a", "z") == 0.0
    # repeated calls are identical; full-width folding is applied
    assert name_similarity("安全平台 A", "a 安全平台") == name_similarity(
        "安全平台 A", "a 安全平台")


def test_signals_bundle_is_pdl_link_signals():
    c = contract(name="同名合同")
    p = project(name="同名合同", products=[{"name": "安全检测"}], end_user=ACME)
    s = signals_for(c, p)
    assert isinstance(s, LinkSignals)
    assert s.end_user_equal is True
    assert s.year_equal is True
    assert s.product_overlap == pytest.approx(1.0)
    assert s.name_similarity == pytest.approx(1.0)


# ── ④ bucket boundary: score == t_reject is fuzzy, below is none ────────
def test_bucket_boundary_inclusive():
    # end_user 0.30 + identical name 0.25 = exactly 0.55 == t_reject → fuzzy;
    # year is off (XSZS24 vs 2026) and products are disjoint token sets.
    c = contract("XSZS2401015500", product="完全不同的东西", name="甲甲乙乙")
    p = project("SSXM-2026-0003", hint=None, year=2026, products=[],
                end_user=ACME, name="甲甲乙乙", uuid="u3")
    sg = signals_for(c, p)
    assert sg.year_equal is False and sg.product_overlap == 0.0
    [link] = match([c], [p])
    assert link.score == pytest.approx(0.55)
    assert link.confidence == LinkConfidence.FUZZY

    # only year (0.20) < t_reject → none
    c2 = contract("XSZS2601012000", end_user="", buyer="", product="x",
                  name="y")
    p2 = project("SSXM-2026-0004", hint=None, year=2026, end_user=None,
                 products=[], name="z", uuid="u4")
    [link2] = match([c2], [p2])
    assert link2.score == pytest.approx(0.20)
    assert link2.confidence == LinkConfidence.NONE


def test_custom_thresholds_respected():
    c, p = contract("XSZS2601012000", end_user="", buyer="", product="x",
                    name="y"), project("SSXM-2026-0004", hint=None, year=2026,
                                       end_user=None, products=[], name="z",
                                       uuid="u4")
    [link] = match([c], [p], thresholds=LinkThresholds(0.85, 0.10))
    assert link.confidence == LinkConfidence.FUZZY  # 0.20 >= 0.10


# ── ⑤ fuzzy pending → validate I-FUZZY-GATE → gate1 → re-run clean ──────
def _assemble(links):
    customer = CustomerEntity(
        canonical_name=ACME, resolve_state=ResolveState.RESOLVED,
        evidence=ev(source="gate0", note="ok"))
    p = project()
    return assemble_and_validate(
        customer=customer, contracts=[contract()], projects=[p],
        work_items=[WorkItem("1", p.project_no, "w", "进行中", "张三", "任务",
                             0, 0, ev(source="ones"))],
        obligations=[PerformanceObligation(
            "2", p.project_no, "义务", "安全检测", EvidenceGrade.VERIFIED,
            ObligationState.OPEN, "进行中", ev(source="ones"))],
        proofs={"oa": FetchProof("oa", "oa", OBS, False, 1, 1, False, "x://oa"),
                "ones": FetchProof("ones", "ones", OBS, False, 1, 1, False,
                                   "x://ones")},
        now=datetime(2026, 12, 17, 12, 0, tzinfo=SH), links=links)


def test_gate1_fuzzy_error_then_exact_decision_clears():
    fuzzy = Link("XSZS2601019001", "SSXM-2026-0001", LinkConfidence.FUZZY, 0.6,
                 Evidenced(EvidenceGrade.INFERRED, "cpr:linker", OBS,
                           "fuzzy signals: end_user_equal"),
                 ["end_user_equal"], False)
    r1 = _assemble([fuzzy])
    assert "I-FUZZY-GATE" in r1.report.codes("error")

    decided = gate1_decide(fuzzy, LinkConfidence.EXACT, "人工核对合同号一致")
    assert decided.confidence == LinkConfidence.EXACT
    assert decided.gate1_decided is True
    assert "gate1:exact" in decided.matched_by
    assert decided.contract_no in decided.matched_by
    assert decided is not fuzzy  # immutable: new object
    r2 = _assemble([decided])
    assert "I-FUZZY-GATE" not in r2.report.codes("error")
    assert "I-EXACT-KEY" not in r2.report.codes("error")
    assert r2.report.ok is True


def test_gate1_none_decision_clears_and_link_is_none():
    fuzzy = Link("XSZS2601019001", "SSXM-2026-0001", LinkConfidence.FUZZY, 0.6,
                 Evidenced(EvidenceGrade.INFERRED, "cpr:linker", OBS,
                           "fuzzy signals"), ["year_equal"], False)
    decided = gate1_decide(fuzzy, "none", "人工确认无对应")
    assert decided.confidence == LinkConfidence.NONE
    assert "gate1:none" in decided.matched_by
    r = _assemble([decided])
    assert "I-FUZZY-GATE" not in r.report.codes("error")
    assert r.report.ok is True  # placeholders cover both explicit-none sides


def test_gate1_rejects_non_binary_or_non_fuzzy():
    fuzzy = Link("C1", "P1", LinkConfidence.FUZZY, 0.6,
                 Evidenced(EvidenceGrade.INFERRED, "cpr:linker", OBS, "n"),
                 ["year_equal"], False)
    with pytest.raises(ValueError):
        gate1_decide(fuzzy, LinkConfidence.FUZZY, "不允许留在 fuzzy")
    exact = Link("C1", "P1", LinkConfidence.EXACT, 1.0,
                 Evidenced(EvidenceGrade.VERIFIED, "oa", OBS, "n"),
                 ["contract_no_exact", "C1"], False)
    with pytest.raises(ValueError):
        gate1_decide(exact, "none", "只能裁决 fuzzy")


# ── ⑥ many-to-one exact conflict → fail-safe: no ambiguous exact ────────
def test_many_to_one_exact_conflict_demoted():
    c1 = contract("XSZS2601019001", name="甲合同")
    c2 = contract("XSZS2601019002", name="乙合同")
    p = project(hint="XSZS2601019001")  # hint collides; both contracts see it? no:
    # only c1 normalizes equal; craft real conflict: same normalized key twice
    p2 = project("SSXM-2026-0009", hint="XSZS2601019001", uuid="u9",
                 name="合成示例安全平台 SSXM-2026-0009")
    links = match([c1], [p, p2])  # one contract, two projects same hint
    assert not any(l.confidence == LinkConfidence.EXACT for l in links), links
    tags = {t for l in links for t in l.matched_by}
    assert "contract_no_exact_conflict" in tags
    # demoted pairs are scored via signals → fuzzy or none, never silently lost
    assert {l.project_no for l in links} == {"SSXM-2026-0001", "SSXM-2026-0009"}


# ── ⑦ explicit NONE pair link carries grade=missing ─────────────────────
def test_none_pair_link_grade_missing():
    # year matches (one weak positive signal = 0.20) but nothing else does
    c = contract("XSZS2601017700", end_user="", buyer="", product="α", name="β")
    p = project("SSXM-2026-0007", hint=None, year=2026, end_user=None,
                products=[], name="γ", uuid="u7")
    [link] = match([c], [p])
    assert link.confidence == LinkConfidence.NONE
    assert link.evidence.grade == EvidenceGrade.MISSING


# ── ⑧ end-to-end: synthetic OA + ONES replay → gate1 → re-run → S5 ──────
def test_engine_linker_full_flow_with_replay(tmp_path):
    from cpr.adapters.ones_replay import ONESProjectSource, ReplayTransport
    from cpr.identity.resolver import (
        EntityRegistry, approve_gate0, load_entity_registry,
    )

    reg_yaml = tmp_path / "entities.yaml"
    reg_yaml.write_text(
        "version: 1\n"
        "entities:\n"
        "  - canonical_name: 合成示例\n"
        "    aliases: [合成示例有限公司]\n"
        "    type: company\n"
        "    region: 合成\n"
        "    exclude_keywords: []\n", encoding="utf-8")

    fixture_dir = Path(__file__).resolve().parent / "fixtures" / "ones" / "acme"
    replay = ONESProjectSource(
        transport=ReplayTransport(fixture_dir), team_uuid="SynTeamUUID0001",
        obligation_uuids=("SynTypeObl0001",),
        clock=lambda: datetime(2026, 12, 17, 12, 0, tzinfo=SH),
        sleeper=lambda _s: None)

    # C1 carries the exact key held by the ONES Formal01 project; C2 only
    # resembles the hintless POC project (signals → fuzzy).
    c1 = contract("XSZS2601019001", name="合成示例安全平台合同")
    c2 = contract("XSZS2501018800", name="合成示例新功能试点合同")

    class FakeOA:
        def resolve_candidates(self, ref):
            return [CustomerEntity(
                canonical_name="合成示例", aliases=["合成示例有限公司"],
                resolve_state=ResolveState.RESOLVED,
                evidence=ev(source="oa", note="oa recall"))]

        def enumerate_contracts(self, client):
            return [c1, c2]

        def snapshot_proof(self):
            return FetchProof("oa", "oa", OBS, False, 2, 2, False, "x://oa")

    fixed = datetime(2026, 12, 17, 12, 0, tzinfo=SH)
    ctx = EngineContext(FakeOA(), replay, load_entity_registry(reg_yaml),
                        clock=lambda: fixed, timer=lambda: 0.0)
    engine = Engine(ctx, CheckpointStore(tmp_path / "flow.sqlite3"))
    state = engine.start("t-slice7", "合成示例")

    # S4 ran the linker: exact pair found; unresolved fuzzies pause gate1
    assert state["current_state"] == S4_FUZZY_PENDING
    # in-memory state stores the encoded link payloads
    links = state["links"]
    exact = [l for l in links if l["confidence"] == "exact"]
    assert (any(l["contract_no"] == "XSZS2601019001"
                and l["project_no"] == "SSXM-2026-0001" for l in exact))
    pending = [(l["contract_no"], l["project_no"]) for l in links
               if l["confidence"] == "fuzzy" and not l["gate1_decided"]]
    assert pending  # at least the C2 ↔ POC-2025 candidate is unresolved

    # human adjudicates every pending pair (C2/POC → exact, rest → none)
    decisions = []
    for cno, pno in pending:
        verdict = LinkConfidence.EXACT \
            if (cno == "XSZS2501018800" and pno == "SSXM-2025-0088") \
            else LinkConfidence.NONE
        decisions.append({"contract_no": cno, "project_no": pno,
                          "confidence": verdict, "note": "人工核对"})
    state = engine.decide_gate1("t-slice7", decisions)
    assert state["current_state"] == S5_READY, state["s4"]
    assert state["s4"]["error_codes"] == []
    # validate was re-run exactly once after write-back (none before decision)
    validates = [e for e in state["event_log"] if e["kind"] == "validate"]
    assert len(validates) == 1
    assert all(e["kind"] != "validate"
               for e in state["event_log"]
               if e["seq"] < next(e["seq"] for e in state["event_log"]
                                  if e["kind"] == "gate1"))


# ── ⑨ determinism: same inputs → identical links; linker reads no clock ─
def test_match_is_deterministic():
    cs = [contract("XSZS2601019001"),
          contract("XSZS2501018800", name="合成示例新功能试点合同")]
    ps = [project(), project("SSXM-2025-0088",
                             name="合成示例新功能试点 SSXM-2025-0088",
                             year=2025, hint=None, uuid="u8")]
    import dataclasses
    a = [dataclasses.asdict(l) for l in match(cs, ps)]
    b = [dataclasses.asdict(l) for l in match(cs, ps)]
    assert a == b


# ── ⑩ bad weights/thresholds raise — never silently default ────────────
def test_bad_weights_and_thresholds_raise():
    with pytest.raises(ValueError):
        match([contract()], [project()], weights={"end_user_equal": 2})
    with pytest.raises(ValueError):
        match([contract()], [project()], weights={"name_similarity": "x"})
    with pytest.raises(ValueError):
        match([contract()], [project()],
              thresholds=LinkThresholds(0.85, 1.5))
    with pytest.raises(ValueError):
        LinkThresholds(0.4, 0.6)  # t_reject must not exceed t_confirm
    with pytest.raises(ValueError):
        LinkWeights(end_user_equal=1.5)
