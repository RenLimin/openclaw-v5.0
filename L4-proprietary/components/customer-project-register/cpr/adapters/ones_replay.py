"""Offline-replayable ONES project adapter — implements PDL ProjectSource.

Slice 4 (CPR-REQ-01/03/08). ZERO network on the default path: the transport is
injected (ONESTransport); unconfigured => SourceUnavailable, never a faked
empty result. ReplayTransport replays recorded JSON; the real browser
transport is a later slice and only needs post_graphql(query, team_uuid) (the
sole injection point, in _execute).

Measured ONES facts (references/ones-query.md): queries wrapped in
``query { ... }``; tasks(project_in) returns ALL matches (page/pageSize
ignored) => count-cap check, >= TASK_CAP => page_capped (fail-toward-capped,
E-3); task times are microseconds -> Asia/Shanghai; obligations are a
configurable issueType uuid/name (never one hardcoded uuid); code 801 =>
exponential backoff, persistent => SourceUnavailable.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, Protocol, Union, runtime_checkable

from pdl import (CustomerEntity, Evidenced, EvidenceGrade, FetchProof,
                 ObligationState, PerformanceObligation, Project, ProjectType,
                 ResolveState, SourceUnavailable, WorkItem)  # noqa: E402

SHANGHAI_TZ = timezone(timedelta(hours=8))
SOURCE_ID = "ones"
DEFAULT_TASK_CAP = 5000
DEFAULT_MAX_RETRIES = 3
DEFAULT_BACKOFF_BASE = 2.0
ENDPOINT_TEMPLATE = "https://ones.bangcle.com/project/api/project/team/{team_uuid}/items/graphql"

_SSXM_RE = re.compile(r"SSXM-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
_YEAR_RE = re.compile(r"(20\d{2})")
DEFAULT_OBLIGATION_NAMES = ("项目履约义务",)
_OBL_DONE_NAMES = frozenset({"end", "done", "closed", "close", "义务已拆分"})
_OBL_DONE_KEYWORDS = ("完成", "归档", "已拆分")
_WI_DONE_NAMES = frozenset({"已完成", "完成", "已关闭", "关闭", "end",
                            "done", "closed", "close"})
_DONE_CATEGORIES = frozenset({"DONE", "CLOSED", "COMPLETED", "FINISHED"})


# ── pure query / parse / normalize helpers ──────────────────────────
def graphql_escape(value: str) -> str:
    """Escape for a GraphQL double-quoted string; a keyword can't end it."""
    esc = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r",
           "\t": "\\t"}
    return "".join(esc.get(ch, ch) for ch in str(value))


def build_projects_query() -> str:
    return "query { projects { uuid name _7KF6tXvk } }"


def build_issue_types_query() -> str:
    return "query { issueTypes { uuid name } }"


_TASK_SELECTION = (
    "number uuid name statusCategory createTime planStartDate planEndDate "
    "progress attachmentCount discussionCount status { name category } "
    "owner { name } issueType { uuid name } project { uuid name } "
    "parent { number name } products { uuid name }")


def build_tasks_query(project_uuid: str) -> str:
    uuid = graphql_escape(project_uuid)
    return ("query { tasks(filter:{project_in:[\"" + uuid + "\"]}) { "
            + _TASK_SELECTION + " } }")


def build_obligations_query(project_uuid: str, issue_type_uuid: str) -> str:
    puuid, itype = graphql_escape(project_uuid), graphql_escape(issue_type_uuid)
    filt = ("project_in:[\"" + puuid + "\"] issueType:{uuid_equal:\""
            + itype + "\"}")
    return "query { tasks(filter:{" + filt + "}) { " + _TASK_SELECTION + " } }"


def build_name_match_tasks_query(keyword: str) -> str:
    kw = graphql_escape(keyword)
    return ("query { tasks(filter:{name_match:\"" + kw + "\"}) { "
            + _TASK_SELECTION + " } }")


def extract_ssxm(name: Optional[str]) -> Optional[str]:
    m = _SSXM_RE.search(name or "")
    return m.group(0) if m else None


def classify_project_type(name: Optional[str],
                          contract_no: Optional[str] = None) -> ProjectType:
    text = name or ""
    if "POC" in text.upper() or "试点" in text:
        return ProjectType.POC
    if any(k in text for k in ("售前", "预研", "提前")):
        return ProjectType.PRE_SALES
    if any(k in text for k in ("补充", "续签", "变更")):
        return ProjectType.SUPPLEMENT
    if "正式" in text or (contract_no or "").strip():
        return ProjectType.FORMAL
    return ProjectType.UNKNOWN


def micro_to_shanghai_iso(value_micro: Any) -> Optional[str]:
    if value_micro is None:
        return None
    dt = datetime.fromtimestamp(int(value_micro) / 1_000_000, tz=SHANGHAI_TZ)
    return dt.isoformat(timespec="seconds")


def infer_project_year(name: Optional[str],
                       create_time_micro: Optional[int] = None) -> Optional[int]:
    ssxm = extract_ssxm(name)
    m = _YEAR_RE.search(ssxm or (name or ""))
    if m:
        return int(m.group(1))
    if create_time_micro:
        dt = datetime.fromtimestamp(int(create_time_micro) / 1_000_000,
                                    tz=SHANGHAI_TZ)
        return dt.year
    return None


def _is_done(raw, category, exact: frozenset, keywords) -> bool:
    if raw:
        text, low = str(raw).strip(), str(raw).strip().lower()
        if text in exact or low in exact or any(k in text for k in keywords):
            return True
    return bool(category) and str(category).strip().upper() in _DONE_CATEGORIES


def normalize_obligation_state(raw_status, category=None) -> ObligationState:
    done = _is_done(raw_status, category, _OBL_DONE_NAMES, _OBL_DONE_KEYWORDS)
    return ObligationState.DONE if done else ObligationState.OPEN


def normalize_work_item_state(raw_status, category=None) -> ObligationState:
    done = _is_done(raw_status, category, _WI_DONE_NAMES, ("完成", "关闭"))
    return ObligationState.DONE if done else ObligationState.OPEN


# ── transport ───────────────────────────────────────────────────────
@runtime_checkable
class ONESTransport(Protocol):
    """Injected transport; returns the FULL decoded JSON envelope."""

    def post_graphql(self, query: str, team_uuid: str) -> dict:
        ...


class ReplayTransport:
    """Replays recorded ONES envelopes from a directory of synthetic JSON."""

    def __init__(self, fixture_dir: Union[str, Path]) -> None:
        self.fixture_dir = Path(fixture_dir)

    def post_graphql(self, query: str, team_uuid: str) -> dict:
        with open(self._route(query), "r", encoding="utf-8") as fh:
            return json.load(fh)

    def _route(self, query: str) -> Path:
        if "issueTypes {" in query:
            return self.fixture_dir / "issue_types.json"
        if "projects {" in query:
            return self.fixture_dir / "projects.json"
        m = re.search(r'project_in:\["([^"]+)"\]', query)
        if not m:  # a missing recording is never faked as an empty page
            raise FileNotFoundError("replay: query matched no recorded shape")
        prefix = "obligations_" if "uuid_equal" in query else "tasks_"
        return self.fixture_dir / f"{prefix}{m.group(1)}.json"


def _is_rate_limited(env: dict) -> bool:
    if env.get("code") == 801 or "801" in str(env.get("errcode", "")):
        return True
    return any(isinstance(e, dict)
               and (e.get("code") == 801 or "801" in str(e.get("message", "")))
               for e in (env.get("errors") or []))


# ── source ──────────────────────────────────────────────────────────
class ONESProjectSource:
    """ONES implementation of pdl.ports.ProjectSource (replay-safe)."""

    def __init__(self, *, transport: Optional[Any] = None, team_uuid: str,
                 endpoint_template: str = ENDPOINT_TEMPLATE,
                 obligation_uuids: Iterable[str] = (),
                 obligation_names: Iterable[str] = DEFAULT_OBLIGATION_NAMES,
                 task_cap: int = DEFAULT_TASK_CAP, max_retries: int = DEFAULT_MAX_RETRIES,
                 backoff_base: float = DEFAULT_BACKOFF_BASE,
                 clock: Optional[Callable[[], datetime]] = None,
                 sleeper: Optional[Callable[[float], None]] = None) -> None:
        import time
        self.transport = transport  # None => unconfigured; fetch raises
        self.team_uuid = team_uuid
        self.endpoint_template = endpoint_template
        self.obligation_uuids = tuple(obligation_uuids)
        self.obligation_names = tuple(obligation_names)
        self.task_cap = task_cap
        self.max_retries = max(1, max_retries)
        self.backoff_base = backoff_base
        self.clock = clock or (lambda: datetime.now(tz=SHANGHAI_TZ))
        self.sleeper = sleeper if sleeper is not None else time.sleep
        self._projects: Optional[list[dict]] = None
        self._observed_at: Optional[str] = None
        self._page_capped = False
        self._last_page_size = 0

    def _execute(self, query: str) -> dict:
        """The ONLY point a query leaves the adapter (via injected transport)."""
        if self.transport is None:
            raise SourceUnavailable(
                "ONES transport not configured (no network, no fake empty "
                "result); inject a ReplayTransport or browser transport")
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries):
            try:
                env = self.transport.post_graphql(query, self.team_uuid)
            except SourceUnavailable:
                raise
            except Exception as exc:  # transport failure: never fake empty
                raise SourceUnavailable(
                    f"ONES transport failed: {type(exc).__name__}") from exc
            if _is_rate_limited(env):
                last_exc = SourceUnavailable("ONES rate limited (801)")
                if attempt < self.max_retries - 1:
                    self.sleeper(self.backoff_base ** (attempt + 1))
                    continue
                break
            if isinstance(env, dict) and "errors" in env:
                raise SourceUnavailable(f"ONES GraphQL error: {env['errors']!r:.200}")
            if isinstance(env, dict) and "data" in env:
                self._observed_at = self.clock().isoformat(timespec="seconds")
                return env["data"]
            raise SourceUnavailable(f"ONES unrecognized envelope: {env!r:.200}")
        raise SourceUnavailable(
            f"ONES request failed after {self.max_retries} attempts") from last_exc

    def _evidence(self, note: str) -> Evidenced:
        when = self._observed_at or self.clock().isoformat(timespec="seconds")
        return Evidenced(EvidenceGrade.VERIFIED, SOURCE_ID, when, note)

    def _fetch_projects(self) -> list[dict]:
        if self._projects is None:
            data = self._execute(build_projects_query())
            projects = data.get("projects") if isinstance(data, dict) else None
            if not isinstance(projects, list):
                raise SourceUnavailable("ONES projects payload was not a list")
            self._projects = projects
        return self._projects

    @staticmethod
    def _matches_customer(project: dict, keyword: str) -> bool:
        name = str(project.get("name") or "")
        contract = str(project.get("_7KF6tXvk") or "")
        return keyword in name or (bool(contract) and keyword in contract)

    def resolve_candidates(self, customer_ref: str) -> list[CustomerEntity]:
        """Basic slice-4 keyword recall; gate0 whitelist is identity slice."""
        keyword = (customer_ref or "").strip()
        matched = [p for p in self._fetch_projects()
                   if not keyword or self._matches_customer(p, keyword)]
        if not matched:
            return []
        return [CustomerEntity(
            canonical_name=keyword, resolve_state=ResolveState.RESOLVED,
            evidence=self._evidence(
                f"ONES keyword recall matched {len(matched)} project(s); "
                "gate0 whitelist disambiguation pending"))]

    def enumerate_projects(self, customer: Union[CustomerEntity, str]
                           ) -> Iterable[Project]:
        keyword = (customer.canonical_name if isinstance(customer, CustomerEntity)
                   else str(customer)).strip()
        for raw in self._fetch_projects():
            if keyword and not self._matches_customer(raw, keyword):
                continue
            yield self._to_project(raw)

    def _to_project(self, raw: dict) -> Project:
        name = str(raw.get("name") or "")
        uuid = str(raw.get("uuid") or "")
        c = raw.get("_7KF6tXvk")
        contract = str(c).strip() if c else None
        ssxm = extract_ssxm(name)
        fallback = ssxm is None
        return Project(
            project_no=ssxm or uuid, name=name,
            ptype=classify_project_type(name, contract), status_raw="unknown",
            year=infer_project_year(name, raw.get("createTime")),
            evidence=self._evidence(
                "ONES project enum; project_no fallback to uuid"
                if fallback else "ONES project enum; SSXM parsed"),
            vendor_ext={"ones_uuid": uuid, "ssxm_no": ssxm,
                        "project_no_fallback": fallback, "contract_no_hint": contract})

    @staticmethod
    def _tasks_list(data: Any) -> list[dict]:
        tasks = data.get("tasks") if isinstance(data, dict) else None
        if not isinstance(tasks, list):
            raise SourceUnavailable("ONES tasks payload was not a list")
        return tasks

    @staticmethod
    def _obj(task: dict, key: str) -> dict:
        v = task.get(key)
        return v if isinstance(v, dict) else {}

    def _fetch_tasks(self, project_uuid: str, obligation: bool) -> list[dict]:
        if obligation and self.obligation_uuids:
            tasks, seen = [], set()
            for itype in self.obligation_uuids:  # env-specific, configurable
                for t in self._tasks_list(
                        self._execute(build_obligations_query(project_uuid, itype))):
                    key = str(t.get("uuid") or t.get("number"))
                    if key not in seen:
                        seen.add(key)
                        tasks.append(t)
            return tasks
        data = self._execute(build_tasks_query(project_uuid))
        tasks = self._tasks_list(data)
        if obligation:  # name-based fallback when no uuid configured
            names = set(self.obligation_names)
            tasks = [t for t in tasks
                     if self._obj(t, "issueType").get("name") in names]
        return tasks

    def _record_page(self, count: int) -> None:
        self._last_page_size = count
        self._page_capped = self._page_capped or count >= self.task_cap

    def enumerate_work_items(self, project: Project) -> Iterable[WorkItem]:
        uuid = str(project.vendor_ext.get("ones_uuid") or "")
        obl_uuids, obl_names = set(self.obligation_uuids), set(self.obligation_names)
        tasks = self._fetch_tasks(uuid, obligation=False)
        self._record_page(len(tasks))  # raw fetched count, before obl split
        for task in tasks:
            itype = self._obj(task, "issueType")
            if itype.get("uuid") in obl_uuids or itype.get("name") in obl_names:
                continue  # obligations enumerated separately, never twice
            yield self._to_work_item(task, project.project_no)

    def _to_work_item(self, task: dict, project_no: str) -> WorkItem:
        status, itype, owner = (self._obj(task, "status"),
                                self._obj(task, "issueType"),
                                self._obj(task, "owner"))
        wi = WorkItem(
            number=str(task.get("number") or task.get("uuid") or ""),
            project_no=project_no, name=str(task.get("name") or ""),
            status_raw=str(status.get("name") or task.get("statusCategory") or ""),
            owner=owner.get("name") or None,
            issue_type=str(itype.get("name") or ""),
            attachment_count=int(task.get("attachmentCount") or 0),
            discussion_count=int(task.get("discussionCount") or 0),
            evidence=self._evidence("ONES task"))
        # WorkItem (L3, fixed) has no vendor_ext; carry ONES extras dynamically.
        wi.vendor_ext = {  # type: ignore[attr-defined]
            "create_time_iso": micro_to_shanghai_iso(task.get("createTime")),
            "plan_start_iso": micro_to_shanghai_iso(task.get("planStartDate")),
            "plan_end_iso": micro_to_shanghai_iso(task.get("planEndDate")),
            "ones_uuid": task.get("uuid"), "progress": task.get("progress")}

        return wi

    def enumerate_obligations(self, project: Project
                              ) -> Iterable[PerformanceObligation]:
        uuid = str(project.vendor_ext.get("ones_uuid") or "")
        tasks = self._fetch_tasks(uuid, obligation=True)
        self._record_page(len(tasks))
        for task in tasks:
            yield self._to_obligation(task, project.project_no)

    def _to_obligation(self, task: dict, project_no: str) -> PerformanceObligation:
        status = self._obj(task, "status")
        products = task.get("products")
        products = products if isinstance(products, list) else []
        first = products[0] if products and isinstance(products[0], dict) else None
        product_line = (first.get("name") or None) if first else None
        raw = str(status.get("name") or task.get("statusCategory") or "")
        category = status.get("category") or task.get("statusCategory")
        return PerformanceObligation(
            obligation_no=str(task.get("number") or task.get("uuid") or ""),
            project_no=project_no, name=str(task.get("name") or ""),
            product_line=product_line,
            product_line_grade=(EvidenceGrade.VERIFIED if product_line
                                else EvidenceGrade.MISSING),
            state=normalize_obligation_state(raw, category), status_raw=raw,
            evidence=self._evidence("ONES performance obligation"))

    def snapshot_proof(self) -> FetchProof:
        if self.transport is None or self._observed_at is None:
            raise SourceUnavailable(
                "no successful ONES fetch: cannot fabricate a FetchProof")
        return FetchProof(
            source=SOURCE_ID, source_id=SOURCE_ID, fetched_at=self._observed_at,
            page_capped=self._page_capped, last_page_size=self._last_page_size,
            page_size=self._last_page_size, has_next_explicit=False,
            uri=self.endpoint_template)
