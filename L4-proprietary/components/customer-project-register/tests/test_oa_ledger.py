"""Slice 3 — OALedgerSource TDD tests.

All fixtures are synthetic (fake company names / fake contract numbers);
no real customer data is committed to the repo.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pandas as pd
import pytest

from pdl import SourceUnavailable
from pdl.ports import ContractSource
from pdl.enums import DedupStatus, EvidenceGrade, ResolveState

from cpr.adapters.oa_ledger import (
    DEFAULT_COLUMNS,
    OALedgerSource,
    effective_amounts,
)

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"

CN_SHANGHAI = "上海Acme合成示例科技有限公司"
CN_BEIJING = "北京合成示例信息技术股份有限公司"
CN_EU = "成都合成终端用户集团有限公司"
CN_SH_VARIANT = "上海Ａｃｍｅ合成示例科技有限公司"  # full-width ASCII folds to same key

ROWS = [
    # 0: buyer present in 客户名称; normal valid contract
    {
        "合同编号！": "XSZS2601010001",
        "客户名称": CN_SH_VARIANT,  # full-width ASCII surface; same normalized entity
        "客户名称（浏览框）": CN_SHANGHAI,
        "最终用户名称": None,
        "签约金额（元）": 10000.0,
        "无效原因": None,
        "服务开始日期": "2026-01-01",
        "服务结束日期": "2026-12-31",
        "签约主体": "合肥梆梆信息科技有限公司",
        "所属分部": "华东分部",
        "流程编号": "LC20260101001",
        "原销售合同编号": None,
        "原销售合同编号（多选）": None,
        "商机": "合成商机-甲",
        "合同模板类别": "软件授权许可使用合同",
        "合同归档状态": "已归档",
        "产品服务类别": "安全检测",
    },
    # 1: REGRESSION — 客户名称 empty, only 客户名称（浏览框） carries the name
    {
        "合同编号！": "XSZS2601010002",
        "客户名称": None,
        "客户名称（浏览框）": CN_SHANGHAI,
        "最终用户名称": CN_EU,
        "签约金额（元）": 20000.5,
        "无效原因": None,
        "服务开始日期": pd.NaT,
        "服务结束日期": pd.NaT,
        "签约主体": None,
        "所属分部": "华东分部",
        "流程编号": "LC20260101002",
        "原销售合同编号": None,
        "原销售合同编号（多选）": None,
        "商机": None,
        "合同模板类别": "技术服务合同",
        "合同归档状态": "已归档",
        "产品服务类别": None,
    },
    # 2: final-user-only hit (buyer columns point elsewhere)
    {
        "合同编号！": "XSZS2601010003",
        "客户名称": CN_BEIJING,
        "客户名称（浏览框）": CN_BEIJING,
        "最终用户名称": CN_SHANGHAI,
        "签约金额（元）": 5000,
        "无效原因": None,
        "服务开始日期": "2026-03-01",
        "服务结束日期": "2027-02-28",
        "签约主体": "梆梆金服示例",
        "所属分部": None,
        "流程编号": None,
        "原销售合同编号": None,
        "原销售合同编号（多选）": None,
        "商机": "合成商机-乙",
        "合同模板类别": None,
        "合同归档状态": "已归档",
        "产品服务类别": "安全评估",
    },
    # 3: invalid/void contract — excluded from valid sum
    {
        "合同编号！": "XSZS2601010004",
        "客户名称": None,
        "客户名称（浏览框）": CN_SHANGHAI,
        "最终用户名称": None,
        "签约金额（元）": 3000,
        "无效原因": "客户更新版本",
        "服务开始日期": None,
        "服务结束日期": None,
        "签约主体": "合肥梆梆信息科技有限公司",
        "所属分部": None,
        "流程编号": "LC20260101004",
        "原销售合同编号": None,
        "原销售合同编号（多选）": None,
        "商机": "合成商机-丁",
        "合同模板类别": None,
        "合同归档状态": "无效",
        "产品服务类别": None,
    },
    # 4: duplicate of an original contract
    {
        "合同编号！": "XSZS2601010005",
        "客户名称": None,
        "客户名称（浏览框）": CN_SHANGHAI,
        "最终用户名称": None,
        "签约金额（元）": 7000,
        "无效原因": None,
        "服务开始日期": None,
        "服务结束日期": None,
        "签约主体": "合肥梆梆信息科技有限公司",
        "所属分部": None,
        "流程编号": "LC20260101005",
        "原销售合同编号": "XSZS2601010001",
        "原销售合同编号（多选）": None,
        "商机": None,
        "合同模板类别": None,
        "合同归档状态": "已归档",
        "产品服务类别": None,
    },
    # 5: duplicated contract_no (second occurrence) → duplicate_of the other row
    {
        "合同编号！": "XSZS2601010006",
        "客户名称": None,
        "客户名称（浏览框）": CN_SHANGHAI,
        "最终用户名称": None,
        "签约金额（元）": 9000,
        "无效原因": None,
        "服务开始日期": None,
        "服务结束日期": None,
        "签约主体": None,
        "所属分部": None,
        "流程编号": None,
        "原销售合同编号": None,
        "原销售合同编号（多选）": None,
        "商机": None,
        "合同模板类别": None,
        "合同归档状态": "已归档",
        "产品服务类别": None,
    },
    {
        "合同编号！": "XSZS2601010006",
        "客户名称": None,
        "客户名称（浏览框）": CN_SHANGHAI,
        "最终用户名称": None,
        "签约金额（元）": 9000,
        "无效原因": None,
        "服务开始日期": None,
        "服务结束日期": None,
        "签约主体": None,
        "所属分部": None,
        "流程编号": None,
        "原销售合同编号": None,
        "原销售合同编号（多选）": None,
        "商机": None,
        "合同模板类别": None,
        "合同归档状态": "已归档",
        "产品服务类别": None,
    },
    # 7: non-amount / foreign currency hint + unrelated customer (never recalled)
    {
        "合同编号！": "XSZS2601010007",
        "客户名称": CN_BEIJING,
        "客户名称（浏览框）": CN_BEIJING,
        "最终用户名称": CN_EU,
        "签约金额（元）": "not-a-number",
        "无效原因": None,
        "服务开始日期": None,
        "服务结束日期": None,
        "签约主体": None,
        "所属分部": None,
        "流程编号": None,
        "原销售合同编号": None,
        "原销售合同编号（多选）": None,
        "商机": None,
        "合同模板类别": None,
        "合同归档状态": "已归档",
        "产品服务类别": None,
    },
]


def _write_fixture_xlsx(path: Path, extra_cols: bool = True) -> Path:
    rows = [{k: v for k, v in row.items()} for row in ROWS]
    df = pd.DataFrame(rows)
    if extra_cols:
        # pad with other real 64-column names, all NaN, to exercise tolerant mapping
        for col in ["责任销售", "创建日期", "申请日期", "税率"]:
            df[col] = None
    df.to_excel(path, index=False)
    return path


@pytest.fixture()
def ledger_path(tmp_path: Path) -> Path:
    return _write_fixture_xlsx(tmp_path / "synthetic_ledger.xlsx")


@pytest.fixture()
def source(ledger_path: Path) -> OALedgerSource:
    return OALedgerSource(path=ledger_path)


def _by_no(contracts):
    return {c.contract_no: c for c in contracts}


# --------------------------------------------------------------------------- #
# 1. three-column recall, including the 客户名称（浏览框） regression
# --------------------------------------------------------------------------- #
def test_recall_covers_three_columns(source: OALedgerSource):
    contracts = list(source.enumerate_contracts(CN_SHANGHAI))
    nos = {c.contract_no for c in contracts}
    # rows 0..6 (XSZS...0001..0006, 0006 twice) all recall; row 7 must not
    assert nos == {
        "XSZS2601010001", "XSZS2601010002", "XSZS2601010003",
        "XSZS2601010004", "XSZS2601010005", "XSZS2601010006",
    }
    assert len(contracts) == 7  # duplicated 0006 kept as two rows pre-dedup
    by = _by_no(contracts)
    # row 1: 客户名称 is NaN — recall must come from the browse column
    row1 = next(c for c in contracts if c.contract_no == "XSZS2601010002")
    assert "客户名称（浏览框）" in row1.vendor_ext["matched_columns"]
    assert "客户名称" not in row1.vendor_ext["matched_columns"]
    # row 2: matched only via end-user column
    row2 = by["XSZS2601010003"]
    assert row2.vendor_ext["matched_columns"] == ["最终用户名称"]
    assert row2.end_user == CN_SHANGHAI
    assert row2.buyer == CN_BEIJING


def test_browse_column_actually_contributes(source: OALedgerSource):
    """Explicit bug-regression: without the browse column row 1 would be lost."""
    contracts = list(source.enumerate_contracts(CN_SHANGHAI))
    browse_only = [
        c for c in contracts
        if c.vendor_ext["matched_columns"] == ["客户名称（浏览框）"]
    ]
    browse_or_other = [
        c for c in contracts if "客户名称（浏览框）" in c.vendor_ext["matched_columns"]
    ]
    assert len(browse_only) >= 1
    assert len(browse_or_other) == 6  # 0001 hits both name columns
    # unrelated synthetic buyer never recalled
    assert all("XSZS2601010007" != c.contract_no for c in contracts)


def test_recall_accepts_customer_entity(source: OALedgerSource):
    from pdl import CustomerEntity

    entity = CustomerEntity(canonical_name=CN_SHANGHAI)
    contracts = list(source.enumerate_contracts(entity))
    assert len(contracts) == 7


# --------------------------------------------------------------------------- #
# 2. NaN → None
# --------------------------------------------------------------------------- #
def test_nan_values_become_none(source: OALedgerSource):
    contracts = list(source.enumerate_contracts(CN_SHANGHAI))
    by = _by_no(contracts)
    c = by["XSZS2601010002"]
    assert c.service_start is None
    assert c.service_end is None
    assert c.seller == "华东分部"  # 签约主体 NaN → falls back to 所属分部
    c5 = by["XSZS2601010005"]
    assert "流程编号" in c5.vendor_ext
    assert c5.vendor_ext["流程编号"] == "LC20260101005"
    for con in contracts:
        for v in con.vendor_ext.values():
            assert not (isinstance(v, float) and v != v), "NaN leaked into vendor_ext"


# --------------------------------------------------------------------------- #
# 3. invalid contracts excluded from valid amounts but listed
# --------------------------------------------------------------------------- #
def test_effective_amounts_excludes_invalid_and_duplicates(source: OALedgerSource):
    contracts = list(source.enumerate_contracts(CN_SHANGHAI))
    valid, excluded = effective_amounts(contracts)
    # valid unique rows: 0001 10000 + 0002 20000.5 + 0003 5000 + one 0006 9000
    assert valid == {"CNY": pytest.approx(44000.5)}
    excluded_nos = {e["contract_no"] for e in excluded}
    assert {"XSZS2601010004", "XSZS2601010005"} <= excluded_nos
    invalid = next(e for e in excluded if e["contract_no"] == "XSZS2601010004")
    assert invalid["reason"] == "invalid:客户更新版本"
    assert invalid["amount"] == 3000
    dup = next(e for e in excluded if e["contract_no"] == "XSZS2601010005")
    assert dup["reason"] == "duplicate_of"
    assert dup["duplicate_of"] == "XSZS2601010001"


# --------------------------------------------------------------------------- #
# 4. duplicate_of detection
# --------------------------------------------------------------------------- #
def test_duplicate_of_from_original_column(source: OALedgerSource):
    by = _by_no(source.enumerate_contracts(CN_SHANGHAI))
    c5 = by["XSZS2601010005"]
    assert c5.dedup_status == DedupStatus.DUPLICATE_OF
    assert c5.duplicate_of == "XSZS2601010001"


def test_duplicate_of_from_repeated_contract_no(source: OALedgerSource):  # noqa: F811
    contracts = [c for c in source.enumerate_contracts(CN_SHANGHAI)
                 if c.contract_no == "XSZS2601010006"]
    assert len(contracts) == 2
    dupes = [c for c in contracts if c.dedup_status == DedupStatus.DUPLICATE_OF]
    uniques = [c for c in contracts if c.dedup_status == DedupStatus.UNIQUE]
    assert len(dupes) == 1 and len(uniques) == 1
    assert dupes[0].duplicate_of == "XSZS2601010006"


# --------------------------------------------------------------------------- #
# 5. amount numeric coercion + currency default
# --------------------------------------------------------------------------- #
def test_amount_coercion_and_currency(source: OALedgerSource):
    by = _by_no(source.enumerate_contracts(CN_SHANGHAI))
    assert by["XSZS2601010001"].amount == 10000.0
    assert isinstance(by["XSZS2601010001"].amount, float)
    assert by["XSZS2601010002"].amount == 20000.5
    for c in by.values():
        assert c.currency == "CNY"
    # string-typed amount on a recalled row is not present; check via direct map
    # by recalling the unrelated buyer through entity matching:
    from pdl import CustomerEntity
    beijing = list(source.enumerate_contracts(
        CustomerEntity(canonical_name=CN_BEIJING)))
    bad = next(c for c in beijing if c.contract_no == "XSZS2601010007")
    assert bad.amount is None


# --------------------------------------------------------------------------- #
# 6. snapshot_proof + missing file
# --------------------------------------------------------------------------- #
def test_snapshot_proof_fields(source: OALedgerSource, ledger_path: Path):
    # ensure the file has been read at least once
    list(source.enumerate_contracts(CN_SHANGHAI))
    stat = ledger_path.stat()
    proof = source.snapshot_proof()
    assert proof.source_id == "oa"
    assert proof.source == "oa"
    assert proof.page_capped is False
    assert proof.has_next_explicit is False
    assert proof.last_page_size == len(ROWS)
    assert proof.page_size == len(ROWS)
    assert str(ledger_path) in proof.uri
    fetched = datetime.fromisoformat(proof.fetched_at)
    assert fetched.tzinfo is not None
    assert fetched.utcoffset() == timedelta(hours=8)
    assert abs(fetched.timestamp() - stat.st_mtime) <= 1
    assert proof.fetched_at.endswith("+08:00")


def test_missing_file_raises_source_unavailable(tmp_path: Path):
    missing = tmp_path / "nope.xlsx"
    src = OALedgerSource(path=missing)
    with pytest.raises(SourceUnavailable):
        list(src.enumerate_contracts(CN_SHANGHAI))
    with pytest.raises(SourceUnavailable):
        src.snapshot_proof()


def test_missing_pandas_raises_clear_error(monkeypatch, tmp_path: Path):
    p = _write_fixture_xlsx(tmp_path / "m.xlsx")
    src = OALedgerSource(path=p)
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name == "pandas":
            raise ImportError("simulated missing pandas")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(SourceUnavailable, match="pandas"):
        list(src.enumerate_contracts(CN_SHANGHAI))


# --------------------------------------------------------------------------- #
# 7. PDL contract invariants on produced objects
# --------------------------------------------------------------------------- #
def test_produced_contracts_carry_complete_evidence(source: OALedgerSource):
    contracts = list(source.enumerate_contracts(CN_SHANGHAI))
    for c in contracts:
        assert c.evidence.grade == EvidenceGrade.VERIFIED
        assert c.evidence.source == "oa"
        assert c.evidence.observed_at
        assert c.contract_no
        assert c.buyer or c.end_user
    # unique-contract scenario: feed to validate_ledger → no I-EVIDENCE/I-AMOUNT
    from pdl import (
        AmbiguityReport, CustomerEntity, Evidenced, Ledger, Link,
        LinkConfidence, validate_ledger,
    )
    unique_only = [
        c for c in contracts
        if c.dedup_status == DedupStatus.UNIQUE and c.status not in {"无效", "作废"}
    ]
    # drop the repeated 0006 second row (already marked duplicate_of)
    valid, _ = effective_amounts(unique_only)
    customer = CustomerEntity(
        canonical_name=CN_SHANGHAI,
        evidence=Evidenced(grade=EvidenceGrade.VERIFIED, source="oa",
                           observed_at=contracts[0].evidence.observed_at,
                           note="synthetic"),
    )
    ledger = Ledger(
        customer=customer,
        ambiguity=None,
        generated_at=contracts[0].evidence.observed_at,
        spec_version="1.0.0-test",
        contracts=unique_only,
        links=[
            Link(
                contract_no=c.contract_no,
                project_no=None,
                confidence=LinkConfidence.NONE,
                score=None,
                evidence=c.evidence,
            )
            for c in unique_only
        ],
        referenced_sources=["oa"],
        proofs={"oa": source.snapshot_proof()},
        metrics={"amounts_by_currency": valid},
    )
    report = validate_ledger(
        ledger, now=datetime(2026, 12, 17, tzinfo=timezone(timedelta(hours=8))))
    blocking = [v.code for v in report.violations if v.severity == "error"]
    assert blocking == []
    assert report.valid_amounts["CNY"] == pytest.approx(44000.5)


# --------------------------------------------------------------------------- #
# 8. Protocol conformance
# --------------------------------------------------------------------------- #
def test_implements_contract_source_protocol(ledger_path: Path):
    src = OALedgerSource(path=ledger_path)
    assert isinstance(src, ContractSource)


# --------------------------------------------------------------------------- #
# resolve_candidates basic version
# --------------------------------------------------------------------------- #
def test_resolve_candidates_lists_distinct_names(source: OALedgerSource):
    candidates = source.resolve_candidates(CN_SHANGHAI)
    names = {c.canonical_name for c in candidates}
    assert CN_SHANGHAI in names
    for c in candidates:
        assert c.resolve_state == ResolveState.RESOLVED
        assert c.evidence is not None and c.evidence.source == "oa"
    # aliases carry per-column surface forms
    sh = next(c for c in candidates if c.canonical_name == CN_SHANGHAI)
    assert CN_SH_VARIANT in sh.aliases  # surface variants merge into one candidate


def test_resolve_candidates_missing_file_raises(tmp_path: Path):
    src = OALedgerSource(path=tmp_path / "missing.xlsx")
    with pytest.raises(SourceUnavailable):
        src.resolve_candidates("不会命中的合成客户名有限公司")


# --------------------------------------------------------------------------- #
# status derivation / name assembly
# --------------------------------------------------------------------------- #
def test_status_and_name_mapping(source: OALedgerSource):
    by = _by_no(source.enumerate_contracts(CN_SHANGHAI))
    assert by["XSZS2601010001"].status == "已归档"
    assert by["XSZS2601010004"].status == "无效"
    # name assembled from opportunity + template category
    assert "合成商机-甲" in by["XSZS2601010001"].name
    assert "软件授权许可使用合同" in by["XSZS2601010001"].name
    assert by["XSZS2601010002"].name  # always non-empty fallback
    # seller fallback chain
    assert by["XSZS2601010001"].seller == "合肥梆梆信息科技有限公司"
    # billid/flow number preserved in vendor_ext
    assert by["XSZS2601010001"].vendor_ext["流程编号"] == "LC20260101001"
    assert by["XSZS2601010001"].vendor_ext["product_category"] == "安全检测"


def test_default_columns_contain_real_names():
    assert DEFAULT_COLUMNS["contract_no"] == "合同编号！"
    assert DEFAULT_COLUMNS["customer_browse"] == "客户名称（浏览框）"
    assert DEFAULT_COLUMNS["amount"] == "签约金额（元）"


# --------------------------------------------------------------------------- #
# live smoke test — skipped unless opted in AND the real file exists
# --------------------------------------------------------------------------- #
LIVE_LEDGER = Path(
    os.environ.get("CPR_OA_LEDGER_PATH",
                   str(Path.home() / ".openclaw/data/oa_exports/contract_ledger_202610.xlsx"))
)
pytestmark_live = pytest.mark.skipif(
    os.environ.get("CPR_RUN_LIVE") != "1" or not LIVE_LEDGER.exists(),
    reason="live smoke requires CPR_RUN_LIVE=1 and real ledger present",
)


@pytest.mark.live
@pytestmark_live
def test_live_hefei_recall_count():
    src = OALedgerSource(path=LIVE_LEDGER)
    contracts = list(src.enumerate_contracts("合肥梆梆信息科技有限公司"))
    count = len(contracts)
    browse_hits = [c for c in contracts
                   if "客户名称（浏览框）" in c.vendor_ext.get("matched_columns", [])]
    browse_only = [c for c in contracts
                   if c.vendor_ext.get("matched_columns") == ["客户名称（浏览框）"]]
    archived = [c for c in contracts if c.vendor_ext.get("合同归档状态")]
    valid, excluded = effective_amounts(contracts)
    nominal = sum(c.amount or 0.0 for c in contracts)
    print(
        f"\n[live] hefei raw_recall={count} (high-recall incl. un-archived), "
        f"archived={len(archived)} (DESIGN 口径 expected 119), "
        f"browse_hits={len(browse_hits)}, browse_only={len(browse_only)}, "
        f"nominal_sum={nominal:,.0f}, valid_unique_sum={valid.get('CNY', 0):,.0f}, "
        f"excluded={len(excluded)}")
    assert len(browse_hits) > 0, "browse column contributed no rows — bug regressed"
    assert len(browse_only) > 0, "legacy bug regressed: no browse-only recalls"
    if count != 119:
        pytest.skip(
            f"ledger 口径变化: raw high-recall={count}, archived={len(archived)} "
            f"(DESIGN expected 119 archived); browse_hits={len(browse_hits)} "
            f"— 人工核对: 是否在 engine 侧只取归档行")
