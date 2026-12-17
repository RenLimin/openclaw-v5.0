"""Slice 4 — ONESProjectSource TDD tests (offline replay, ZERO network).

All fixtures are synthetic (fake company "合成示例", fake UUIDs like
SynProj..., fake task numbers 9xxxxx); no real customer data is committed.
Every transport is injected; the default path must never touch the network.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest

from pdl import SourceUnavailable
from pdl.enums import EvidenceGrade, ObligationState, ProjectType, ResolveState
from pdl.ports import ProjectSource

from cpr.adapters.ones_replay import (
    ONESProjectSource,
    ReplayTransport,
    build_issue_types_query,
    build_name_match_tasks_query,
    build_obligations_query,
    build_projects_query,
    build_tasks_query,
    classify_project_type,
    graphql_escape,
    infer_project_year,
    micro_to_shanghai_iso,
    normalize_obligation_state,
    normalize_work_item_state,
)

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "ones"
SHANGHAI = timezone(timedelta(hours=8))
TEAM = "SynTeamUUID0001"
SYN_OBL_UUID = "SynTypeObl0001"
FIXED_NOW = datetime(2026, 12, 17, 12, 0, 0, tzinfo=SHANGHAI)


def make_source(fixture: str = "acme", **kw):
    transport = ReplayTransport(FIXTURE_DIR / fixture)
    kwargs = dict(
        transport=transport,
        team_uuid=TEAM,
        obligation_uuids=(SYN_OBL_UUID,),
        obligation_names=("项目履约义务",),
        clock=lambda: FIXED_NOW,
        sleeper=lambda _s: None,
    )
    kwargs.update(kw)
    return ONESProjectSource(**kwargs)


def customer(name="合成示例"):
    from pdl import CustomerEntity
    return CustomerEntity(canonical_name=name)


# ── ① query construction ────────────────────────────────────────────
class TestQueryBuilders:
    def test_projects_query_wrapped_and_fields(self):
        q = build_projects_query()
        assert q.startswith("query {")
        assert "projects { uuid name _7KF6tXvk }" in q

    def test_issue_types_query(self):
        q = build_issue_types_query()
        assert "query {" in q and "issueTypes { uuid name }" in q

    def test_tasks_query_project_in_wrapped(self):
        q = build_tasks_query("SynProjFormal01")
        assert q.startswith("query {")
        assert 'project_in:["SynProjFormal01"]' in q
        # object fields must carry selection sets
        assert "status { name category }" in q
        assert "issueType { uuid name }" in q

    def test_obligations_query_uses_issue_type_uuid(self):
        q = build_obligations_query("SynProjFormal01", SYN_OBL_UUID)
        assert 'project_in:["SynProjFormal01"]' in q
        assert f'uuid_equal:"{SYN_OBL_UUID}"' in q

    def test_keyword_graphql_escape_prevents_injection(self):
        evil = 'a"}\\n#${}\\'  # quote, brace, backslash-n, dollar, backslash
        escaped = graphql_escape(evil)
        # every surviving double-quote MUST be backslash-escaped, so it can
        # never terminate the GraphQL string literal / inject a new clause
        for i, ch in enumerate(escaped):
            if ch == '"':
                assert i > 0 and escaped[i - 1] == "\\"
        assert '\\"' in escaped        # quote became \"
        assert "\\\\" in escaped       # backslash was doubled
        assert "\n" not in escaped       # no raw control newline
        q = build_name_match_tasks_query(evil)
        assert q.startswith("query {")
        assert "name_match:" in q

    def test_name_match_query_is_one_wrapped_statement(self):
        q = build_name_match_tasks_query("合成示例")
        assert q.count("query {") == 1
        assert '"合成示例"' in q


# ── ② projects → Project ────────────────────────────────────────────
class TestEnumerateProjects:
    def test_filter_and_count_synthetic(self):
        src = make_source()
        projects = list(src.enumerate_projects(customer()))
        # 6 match 合成示例 (name or contract hint); 合成友商... is excluded
        assert len(projects) == 6
        nos = {p.project_no for p in projects}
        assert "SSXM-2026-0001" in nos
        assert "SynProjFormal05" in nos  # no SSXM → uuid fallback

    def test_ssxm_parsing_and_contract_hint(self):
        src = make_source()
        by_no = {p.project_no: p for p in src.enumerate_projects(customer())}
        formal = by_no["SSXM-2026-0001"]
        assert formal.vendor_ext["ones_uuid"] == "SynProjFormal01"
        assert formal.vendor_ext["contract_no_hint"] == "XSZS2601019001"

    def test_fallback_project_number_marked(self):
        src = make_source()
        by_no = {p.project_no: p for p in src.enumerate_projects(customer())}
        fb = by_no["SynProjFormal05"]
        assert fb.vendor_ext["project_no_fallback"] is True
        assert fb.vendor_ext["ssxm_no"] is None

    def test_ptype_branches(self):
        src = make_source()
        by_no = {p.project_no: p for p in src.enumerate_projects(customer())}
        assert by_no["SSXM-2026-0001"].ptype == ProjectType.FORMAL
        assert by_no["SSXM-2025-0088"].ptype == ProjectType.POC
        assert by_no["SSXM-2026-0042"].ptype == ProjectType.PRE_SALES
        assert by_no["SSXM-2024-0007"].ptype == ProjectType.SUPPLEMENT
        # contract-number-only project is treated formal
        assert by_no["SSXM-2026-0100"].ptype == ProjectType.FORMAL

    def test_classify_pure_function_all_branches(self):
        assert classify_project_type("某 POC 验证") == ProjectType.POC
        assert classify_project_type("试点项目") == ProjectType.POC
        assert classify_project_type("售前支持") == ProjectType.PRE_SALES
        assert classify_project_type("能力预研") == ProjectType.PRE_SALES
        assert classify_project_type("提前实施") == ProjectType.PRE_SALES
        assert classify_project_type("补充协议工程") == ProjectType.SUPPLEMENT
        assert classify_project_type("续签扩容") == ProjectType.SUPPLEMENT
        assert classify_project_type("变更协议") == ProjectType.SUPPLEMENT
        assert classify_project_type("正式交付") == ProjectType.FORMAL
        assert classify_project_type("毫无线索的名字") == ProjectType.UNKNOWN

    def test_year_heuristic(self):
        assert infer_project_year("x SSXM-2026-0001", None) == 2026
        assert infer_project_year("2024年度专项", None) == 2024
        assert infer_project_year("无年份", 1768188645000000) == 2026
        assert infer_project_year("无年份", None) is None

    def test_project_years(self):
        src = make_source()
        by_no = {p.project_no: p for p in src.enumerate_projects(customer())}
        assert by_no["SSXM-2026-0001"].year == 2026
        assert by_no["SSXM-2025-0088"].year == 2025
        assert by_no["SSXM-2024-0007"].year == 2024
        assert by_no["SynProjFormal05"].year is None

    def test_evidence_verified_ones(self):
        src = make_source()
        p = list(src.enumerate_projects(customer()))[0]
        assert p.evidence.grade == EvidenceGrade.VERIFIED
        assert p.evidence.source == "ones"
        assert p.evidence.observed_at == FIXED_NOW.isoformat(timespec="seconds")

    def test_contract_no_also_recalls_project(self):
        # SynProjContract07's NAME has no keyword; only its contract hint does
        src = make_source()
        by_uuid = {p.vendor_ext["ones_uuid"]: p
                   for p in src.enumerate_projects(customer())}
        assert "SynProjContract07" in by_uuid


# ── ③ tasks → WorkItem ──────────────────────────────────────────────
class TestEnumerateWorkItems:
    def _project(self, src, uuid):
        return next(p for p in src.enumerate_projects(customer())
                    if p.vendor_ext["ones_uuid"] == uuid)

    def test_mapping_basic_fields(self):
        src = make_source()
        proj = self._project(src, "SynProjFormal01")
        items = list(src.enumerate_work_items(proj))
        assert len(items) == 3
        by_no = {i.number: i for i in items}
        first = by_no["900101"]
        assert first.project_no == "SSXM-2026-0001"
        assert first.name == "合成任务-安全平台联调"
        assert first.status_raw == "已完成"
        assert first.owner == "合成张三"
        assert first.issue_type == "任务"
        assert first.attachment_count == 2
        assert first.discussion_count == 1

    def test_missing_fields_default(self):
        src = make_source()
        proj = self._project(src, "SynProjFormal01")
        miss = next(i for i in src.enumerate_work_items(proj)
                    if i.number == "900103")
        assert miss.owner is None
        assert miss.issue_type == ""
        assert miss.attachment_count == 0
        assert miss.discussion_count == 0
        # status object null → fall back to statusCategory
        assert miss.status_raw == "TODO"

    def test_microsecond_to_shanghai_iso(self):
        src = make_source()
        proj = self._project(src, "SynProjFormal01")
        items = list(src.enumerate_work_items(proj))
        wi = next(i for i in items if i.number == "900101")
        assert wi.evidence.source == "ones"
        # createTime carried (microseconds) in vendor_ext
        assert wi.vendor_ext["create_time_iso"] == "2026-03-05T09:15:30+08:00"

    def test_micro_helper(self):
        assert micro_to_shanghai_iso(1772673330000000) == \
            "2026-03-05T09:15:30+08:00"
        assert micro_to_shanghai_iso(None) is None

    def test_obligation_typed_task_excluded_from_work_items(self):
        # obligations are separately enumerated; must not be double-counted
        src = make_source()
        proj = self._project(src, "SynProjFormal01")
        numbers = [i.number for i in src.enumerate_work_items(proj)]
        assert "910001" not in numbers


# ── ④ obligations ───────────────────────────────────────────────────
class TestEnumerateObligations:
    def _project(self, src, uuid):
        return next(p for p in src.enumerate_projects(customer())
                    if p.vendor_ext["ones_uuid"] == uuid)

    def test_product_line_grade_and_state(self):
        src = make_source()
        proj = self._project(src, "SynProjFormal01")
        obls = list(src.enumerate_obligations(proj))
        assert len(obls) == 2
        by_no = {o.obligation_no: o for o in obls}

        done = by_no["910001"]
        assert done.product_line == "合成安全检测平台"
        assert done.product_line_grade == EvidenceGrade.VERIFIED
        assert done.state == ObligationState.DONE
        assert done.status_raw == "已完成"

        missing = by_no["910002"]
        assert missing.product_line is None
        assert missing.product_line_grade == EvidenceGrade.MISSING
        assert missing.state == ObligationState.OPEN

    def test_archived_chinese_status_is_done(self):
        src = make_source()
        proj = self._project(src, "SynProjPoc02")
        obls = list(src.enumerate_obligations(proj))
        assert len(obls) == 1
        assert obls[0].state == ObligationState.DONE
        assert obls[0].status_raw == "验收文件已归档"

    def test_empty_project_obligations(self):
        src = make_source()
        proj = self._project(src, "SynProjPre03")
        assert list(src.enumerate_obligations(proj)) == []


# ── ⑤ state normalization table ─────────────────────────────────────
@pytest.mark.parametrize("raw,category,expected", [
    ("已完成", "DONE", ObligationState.DONE),
    ("完成", None, ObligationState.DONE),
    ("closed", "DONE", ObligationState.DONE),
    ("DONE", None, ObligationState.DONE),
    ("实施已完成", None, ObligationState.DONE),
    ("义务已拆分", None, ObligationState.DONE),
    ("验收文件已归档", None, ObligationState.DONE),
    ("进行中", "IN_PROGRESS", ObligationState.OPEN),
    ("待开始", "TODO", ObligationState.OPEN),
    (None, "DONE", ObligationState.DONE),     # category alone proves done
    (None, "TODO", ObligationState.OPEN),
    ("", None, ObligationState.OPEN),
])
def test_obligation_state_table(raw, category, expected):
    assert normalize_obligation_state(raw, category) == expected


@pytest.mark.parametrize("raw,category,expected", [
    ("已完成", "DONE", ObligationState.DONE),
    ("已关闭", "CLOSED", ObligationState.DONE),
    ("closed", None, ObligationState.DONE),
    ("进行中", "IN_PROGRESS", ObligationState.OPEN),
    ("待处理", "TODO", ObligationState.OPEN),
    (None, "DONE", ObligationState.DONE),
    (None, "OPEN", ObligationState.OPEN),
])
def test_work_item_state_table(raw, category, expected):
    assert normalize_work_item_state(raw, category) == expected


# ── ⑥ fail-toward-capped ────────────────────────────────────────────
class ScriptedTransport:
    """Minimal injected transport: routes queries to canned envelopes."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = 0

    def post_graphql(self, query, team_uuid):
        self.calls += 1
        if "projects {" in query:
            return self.routes["projects"]
        if "issueTypes {" in query:
            return {"data": {"issueTypes": []}}
        import re
        m = re.search(r'project_in:\["([^"]+)"\]', query)
        uuid = m.group(1) if m else "?"
        key = "obligations" if "uuid_equal" in query else "tasks"
        return self.routes[key][uuid]


def _tasks_envelope(n):
    return {"data": {"tasks": [
        {"number": 900000 + i, "uuid": f"T{i}", "name": f"合成{i}",
         "statusCategory": "TODO", "createTime": 1772673330000000,
         "status": {"name": "待开始", "category": "TODO"},
         "owner": {"name": "合成人"}, "issueType": {"name": "任务"},
         "project": {"uuid": "P1"}, "products": []}
        for i in range(n)]}}


def _project_envelope(uuid="P1"):
    return {"data": {"projects": [
        {"uuid": uuid, "name": "合成示例正式项目 SSXM-2026-0001",
         "_7KF6tXvk": None}]}}


class TestCap:
    def _src(self, n, cap):
        routes = {"projects": _project_envelope(),
                  "tasks": {"P1": _tasks_envelope(n)},
                  "obligations": {"P1": {"data": {"tasks": []}}}}
        t = ScriptedTransport(routes)
        return ONESProjectSource(
            transport=t, team_uuid=TEAM, task_cap=cap,
            obligation_uuids=(SYN_OBL_UUID,), clock=lambda: FIXED_NOW,
            sleeper=lambda _s: None), t

    def test_equal_cap_marks_capped(self):
        src, _ = self._src(n=5, cap=5)
        proj = list(src.enumerate_projects(customer()))[0]
        list(src.enumerate_work_items(proj))
        proof = src.snapshot_proof()
        assert proof.page_capped is True
        assert proof.has_next_explicit is False
        assert proof.last_page_size == 5

    def test_over_cap_marks_capped(self):
        src, _ = self._src(n=6, cap=5)
        proj = list(src.enumerate_projects(customer()))[0]
        list(src.enumerate_work_items(proj))
        assert src.snapshot_proof().page_capped is True

    def test_under_cap_not_capped(self):
        src, _ = self._src(n=4, cap=5)
        proj = list(src.enumerate_projects(customer()))[0]
        list(src.enumerate_work_items(proj))
        proof = src.snapshot_proof()
        assert proof.page_capped is False
        assert proof.last_page_size == 4


# ── ⑦ 801 retry / unavailability ────────────────────────────────────
class _801ThenOk:
    def __init__(self):
        self.attempt = 0
        self.waits = []

    def post_graphql(self, query, team_uuid):
        self.attempt += 1
        if self.attempt == 1:
            return {"errors": [{"code": 801, "message": "rate limited"}]}
        return {"data": {"projects": []}}


class _Always801:
    def __init__(self):
        self.calls = 0

    def post_graphql(self, query, team_uuid):
        self.calls += 1
        return {"code": 801, "errcode": "rate_limited"}


class _Boom:
    def post_graphql(self, query, team_uuid):
        raise ConnectionError("synthetic transport failure")


class TestRetryUnavailable:
    def test_retries_801_then_succeeds(self):
        t = _801ThenOk()
        waits = []
        src = ONESProjectSource(
            transport=t, team_uuid=TEAM, max_retries=3,
            clock=lambda: FIXED_NOW, sleeper=waits.append)
        assert src._fetch_projects() == []
        assert t.attempt == 2
        assert waits == [2.0, 4.0][:1]  # one backoff before success (2^1)

    def test_persistent_801_raises_source_unavailable(self):
        t = _Always801()
        src = ONESProjectSource(
            transport=t, team_uuid=TEAM, max_retries=3,
            clock=lambda: FIXED_NOW, sleeper=lambda _s: None)
        with pytest.raises(SourceUnavailable):
            list(src.enumerate_projects(customer()))
        assert t.calls == 3

    def test_transport_exception_raises_source_unavailable(self):
        src = ONESProjectSource(
            transport=_Boom(), team_uuid=TEAM, max_retries=2,
            clock=lambda: FIXED_NOW, sleeper=lambda _s: None)
        with pytest.raises(SourceUnavailable):
            list(src.enumerate_projects(customer()))

    def test_unconfigured_transport_raises(self):
        src = ONESProjectSource(team_uuid=TEAM, clock=lambda: FIXED_NOW)
        with pytest.raises(SourceUnavailable):
            list(src.enumerate_projects(customer()))
        # proof must not be fabricated either
        with pytest.raises(SourceUnavailable):
            src.snapshot_proof()

    def test_graphql_errors_block_is_failure_not_empty_success(self):
        class T:
            def post_graphql(self, q, tu):
                return {"errors": [{"message": "Malformed.GraphQL"}]}
        src = ONESProjectSource(
            transport=T(), team_uuid=TEAM, max_retries=1,
            clock=lambda: FIXED_NOW, sleeper=lambda _s: None)
        with pytest.raises(SourceUnavailable):
            list(src.enumerate_projects(customer()))


# ── ⑧ empty but successful team ─────────────────────────────────────
class TestEmptyTeam:
    def test_empty_projects_is_success_not_error(self):
        src = make_source(fixture="empty")
        assert list(src.enumerate_projects(customer())) == []
        proof = src.snapshot_proof()
        assert proof.page_capped is False
        assert proof.last_page_size == 0
        assert proof.page_size == 0
        assert proof.has_next_explicit is False
        assert proof.source == proof.source_id == "ones"
        assert TEAM not in proof.uri  # uri is endpoint, identity-free enough
        assert proof.uri.startswith("https://ones.bangcle.com")
        assert "token" not in proof.uri.lower()


# ── ⑨ ProjectSource protocol ────────────────────────────────────────
def test_implements_project_source_protocol():
    src = make_source()
    assert isinstance(src, ProjectSource)


# ── ⑩ evidence / invariants-compatible objects ─────────────────────
class TestObjectIntegrity:
    def test_nonempty_keys_and_verified_evidence(self):
        src = make_source()
        projects = list(src.enumerate_projects(customer()))
        for p in projects:
            assert p.project_no
            ev = p.evidence
            assert ev.grade == EvidenceGrade.VERIFIED
            assert ev.source and ev.observed_at
        proj = next(p for p in projects
                    if p.vendor_ext["ones_uuid"] == "SynProjFormal01")
        for wi in src.enumerate_work_items(proj):
            assert wi.number and wi.project_no
            assert wi.evidence.source == "ones" and wi.evidence.observed_at
        for ob in src.enumerate_obligations(proj):
            assert ob.obligation_no and ob.project_no
            assert ob.evidence.grade == EvidenceGrade.VERIFIED

    def test_objects_validate_inside_a_ledger(self):
        # Build the smallest valid ledger shape and run the real PDL validator,
        # proving Slice-4 objects are invariants-compatible.
        from pdl import (CustomerEntity, Evidenced, Ledger, FetchProof, Link,
                         LinkConfidence)
        from pdl.invariants import validate_ledger
        src = make_source()
        projects = list(src.enumerate_projects(customer()))
        proj = next(p for p in projects
                    if p.vendor_ext["ones_uuid"] == "SynProjFormal01")
        work_items = list(src.enumerate_work_items(proj))
        obligations = list(src.enumerate_obligations(proj))
        only = [proj]
        ent = CustomerEntity(
            canonical_name="合成示例",
            evidence=Evidenced(EvidenceGrade.VERIFIED, "ones",
                               FIXED_NOW.isoformat(timespec="seconds"), None))
        # every project needs an explicit (none) placeholder link for I-NONE
        links = [Link(contract_no=None, project_no=proj.project_no,
                      confidence=LinkConfidence.NONE, score=None,
                      evidence=Evidenced(EvidenceGrade.VERIFIED, "ones",
                                         FIXED_NOW.isoformat(), "no contract"),
                      matched_by=[], gate1_decided=False)]
        proof = src.snapshot_proof()
        # force a non-capped proof for validation (capped is a real ERROR by design)
        proof.page_capped = False
        ledger = Ledger(
            customer=ent, ambiguity=None,
            generated_at=FIXED_NOW.isoformat(timespec="seconds"),
            spec_version="1.0-test", projects=only, work_items=work_items,
            obligations=obligations, links=links,
            proofs={"ones": proof}, referenced_sources=["ones"])
        report = validate_ledger(ledger, now=FIXED_NOW)
        assert not report.has_errors, [
            (v.code, v.message) for v in report.violations
            if v.severity == "error"]
