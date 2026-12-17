"""CPR slice 8 — md_p2 render + gate2 sign-off + check_answer_contract wiring.

Strict TDD. Pure local rendering, ZERO network, synthetic Ledger only.
The real L2 check_answer_contract.py is invoked for real (never mocked).
"""
from __future__ import annotations

import datetime
import subprocess
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

from pdl import (
    Contract, CustomerEntity, DedupStatus, Evidenced, EvidenceGrade,
    FetchProof, Link, LinkConfidence, ObligationState, PerformanceObligation,
    Project, ProjectType, ResolveState, WorkItem,
)

from cpr.aggregator import assemble_and_validate
from cpr.linker import match as linker_match
from cpr.render import check_report, gate2_sign, render_ledger_md, render_ledger_xlsx
from cpr.engine import S5_READY, S4_FAILED

SH = datetime.timezone(datetime.timedelta(hours=8))
FIXED_NOW = datetime.datetime(2026, 12, 17, 12, 0, 0, tzinfo=SH)
OBS = "2026-12-17T12:00:00+08:00"
ACME = "合成示例有限公司"
SPEC = "1.0.0-slice8"
INTERNAL_SECRET = "内部备注_SECRET_4f8c"

COMPONENT_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_ROOT = COMPONENT_ROOT.parents[2]
REAL_TOOL = WORKSPACE_ROOT / "L2-infra" / "prompts" / "tools" / \
    "check_answer_contract.py"


def ev(grade=EvidenceGrade.VERIFIED, source="oa", note="synthetic"):
    return Evidenced(grade, source, OBS, note)


def make_contract(no, amount, currency="CNY", status="已归档"):
    return Contract(
        contract_no=no, name=f"合成合同-{no}", buyer=ACME, seller=ACME,
        end_user=ACME, amount=amount, currency=currency, status=status,
        service_start="2026-01-01", service_end="2026-12-31",
        dedup_status=DedupStatus.UNIQUE, duplicate_of=None,
        evidence=ev(note=f"oa row {no}"),
        vendor_ext={"product_category": "安全检测"})


def make_project(pno="SSXM-2026-0001", *, hint="XSZS2601019001",
                 ptype=ProjectType.FORMAL):
    return Project(
        project_no=pno, name=f"合成示例安全平台项目 {pno}", ptype=ptype,
        status_raw="进行中", year=2026,
        evidence=Evidenced(EvidenceGrade.VERIFIED, "ones", OBS,
                           "ones project row"),
        vendor_ext={"ones_uuid": f"uuid-{pno}", "contract_no_hint": hint})


def make_ledger(*, capped=False, with_pending=True, warn_stale=False):
    """A healthy S5-ready synthetic ledger (口径 A)."""
    customer = CustomerEntity(
        canonical_name=ACME, aliases=["合成示例"],
        resolve_state=ResolveState.RESOLVED,
        evidence=Evidenced(EvidenceGrade.VERIFIED, "oa+ones", OBS,
                           INTERNAL_SECRET))
    contracts = [
        make_contract("XSZS2601019001", 10000.0, "CNY"),
        make_contract("XSZS2601019002", 2500.5, "USD"),
    ]
    if with_pending:
        contracts.append(make_contract("XSZS2601019003", 5000.0,
                                       status="未归档"))
    projects = [
        make_project("SSXM-2026-0001", hint="XSZS2601019001"),
        make_project("SSXM-2026-0002", hint=None, ptype=ProjectType.POC),
    ]
    work_items = [WorkItem(
        number="900001", project_no="SSXM-2026-0001", name="交付工作项",
        status_raw="进行中", owner="合成人员甲", issue_type="任务",
        attachment_count=0, discussion_count=0,
        evidence=ev(source="ones", note="ones wi row"))]
    obligations = [
        PerformanceObligation(
            obligation_no="900101", project_no="SSXM-2026-0001",
            name="授权交付", product_line="安全检测",
            product_line_grade=EvidenceGrade.VERIFIED,
            state=ObligationState.DONE, status_raw="已完成",
            evidence=ev(source="ones", note="ones obl row")),
        PerformanceObligation(
            obligation_no="900102", project_no="SSXM-2026-0001",
            name="维保一年", product_line="安全检测",
            product_line_grade=EvidenceGrade.VERIFIED,
            state=ObligationState.OPEN, status_raw="进行中",
            evidence=ev(source="ones", note="ones obl row")),
    ]
    oa_at = OBS
    ones_at = "2026-12-10T12:00:00+08:00" if warn_stale else OBS
    proofs = {
        "oa": FetchProof("oa", "oa", oa_at, False, 3, 100, False,
                         "synthetic://oa/ledger"),
        "ones": FetchProof("ones", "ones", ones_at, capped, 2, 100,
                           False if not capped else None,
                           "synthetic://ones/graphql"),
    }
    pair_links = linker_match(contracts[:2], projects)
    r = assemble_and_validate(
        customer=customer, contracts=contracts, projects=projects,
        work_items=work_items, obligations=obligations, proofs=proofs,
        now=FIXED_NOW, links=pair_links,
        expected_sources=("oa", "ones"))
    assert r.report.codes("error") == []
    return r.ledger


@pytest.fixture
def ledger():
    return make_ledger()


def render(ledger, audience="internal"):
    return render_ledger_md(ledger, ACME, audience, OBS, SPEC)


# ── ① real check_answer_contract.py passes (tool invoked for real) ──────
def test_md_passes_real_check_answer_contract(tmp_path, ledger):
    assert REAL_TOOL.exists(), REAL_TOOL
    md = render(ledger)
    out = tmp_path / "p2.md"
    out.write_text(md, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(REAL_TOOL), str(out)],
        capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PASS" in proc.stdout


# ── ② envelope F1-F5 elements ───────────────────────────────────────────
def test_envelope_f1_f5(ledger):
    md = render(ledger)
    lines = md.splitlines()
    assert lines[0] == f"# 客户项目汇总（P2）— {ACME}"          # F1
    quote = next(l for l in lines[:8] if l.startswith(">"))    # F2
    for kw in ("生成", "契约版本", "归属", "Bangcle L4 CPR"):
        assert kw in quote
    assert "数据基准" in quote                                  # F3
    assert "【已验证 2026-12-17|" in md
    assert "## 0. 溯源链" in md                                 # F4
    assert "数据源 →" in md
    assert "## 5. 风险与质量信号" in md or "## 6. 质量信号" in md  # F5
    assert "质量信号" in md
    assert "## 6. 降级声明" in md
    assert sum(1 for l in lines if l.startswith("## ")) >= 6


# ── ③ numbers reconcile with ledger ─────────────────────────────────────
def test_numbers_match_ledger(ledger):
    md = render(ledger)
    m = ledger.metrics
    assert f"台账合同数：{len(ledger.contracts)}" in md
    assert f"项目数：{m['projects_count']}" in md
    assert f"履约义务数：{m['obligations_count']}" in md
    assert "10,000.00 CNY" in md
    assert "2,500.50 USD" in md
    # pending (not 口径 A) listed but never counted
    assert "XSZS2601019003" in md
    assert "待归档" in md


# ── ④ audience redaction ────────────────────────────────────────────────
def test_external_redacts_internal_fields(ledger):
    internal = render(ledger, "internal")
    external = render(ledger, "external")
    assert INTERNAL_SECRET in internal
    assert INTERNAL_SECRET not in external
    assert "uuid-SSXM" in internal
    assert "uuid-SSXM" not in external
    assert "synthetic://" in internal
    assert "synthetic://" not in external
    # external still carries the customer name and core tables
    assert ACME in external
    assert "SSXM-2026-0001" in external


# ── ⑤ gate2 decision matrix ─────────────────────────────────────────────
def gate_config(**kw):
    base = {"state": S5_READY, "gate0_passed": True, "gate1_passed": True,
            "skip": False}
    base.update(kw)
    return base


def test_gate2_external_approved(ledger):
    d = gate2_sign(ledger, "external", gate_config(), clock=lambda: FIXED_NOW)
    assert d.approved is True
    assert d.skip_reason is None


def test_gate2_external_rejects_errors(ledger):
    # corrupt the ledger with a link to an unknown contract -> I-LINK-BUCKET
    ledger.links.append(Link(
        "XSZS-GHOST", None, LinkConfidence.NONE, None,
        Evidenced(EvidenceGrade.INFERRED, "cpr:test", OBS, "ghost")))
    d = gate2_sign(ledger, "external", gate_config(), clock=lambda: FIXED_NOW)
    assert d.approved is False
    assert "I-LINK-BUCKET" in d.reason


def test_gate2_external_requires_gate0_gate1_and_s5(ledger):
    d = gate2_sign(ledger, "external", gate_config(gate0_passed=False),
                   clock=lambda: FIXED_NOW)
    assert d.approved is False and "gate0" in d.reason
    d = gate2_sign(ledger, "external", gate_config(gate1_passed=False),
                   clock=lambda: FIXED_NOW)
    assert d.approved is False and "gate1" in d.reason
    d = gate2_sign(ledger, "external", gate_config(state=S4_FAILED),
                   clock=lambda: FIXED_NOW)
    assert d.approved is False and "S5_READY" in d.reason


def test_gate2_internal_skip_records_event(ledger):
    d = gate2_sign(ledger, "internal", gate_config(skip=True),
                   clock=lambda: FIXED_NOW)
    assert d.approved is True
    assert d.skip_reason
    assert any(e["kind"] == "gate2_skip" for e in d.events)


# ── ⑥ check_report: real tool / fake exit-1 / missing tool / exit-0 ──────
def test_check_report_real_tool_ok(ledger, tmp_path):
    ok, output = check_report(render(ledger), tool_path=REAL_TOOL)
    assert ok is True, output
    assert "PASS" in output


def test_check_report_exit1_blocks(tmp_path):
    fake = tmp_path / "fake_check.py"
    fake.write_text(
        "import sys\nprint('simulated BLOCK')\nsys.exit(1)\n", encoding="utf-8")
    ok, output = check_report("# whatever\n", tool_path=fake)
    assert ok is False
    assert "simulated BLOCK" in output


def test_check_report_missing_tool_blocks():
    ok, output = check_report("# whatever\n",
                              tool_path="/nonexistent/check_answer_contract.py")
    assert ok is False
    assert "check_answer_contract" in output


def test_check_report_fake_exit0_passes(tmp_path):
    fake = tmp_path / "fake_check.py"
    fake.write_text("print('simulated PASS')\n", encoding="utf-8")
    ok, output = check_report("# whatever\n", tool_path=fake)
    assert ok is True and "simulated PASS" in output


# ── ⑦ xlsx: 3 sheets, headers, numeric amount format ────────────────────
def test_xlsx_three_sheets(ledger, tmp_path):
    out = tmp_path / "ledger.xlsx"
    render_ledger_xlsx(ledger, ACME, out)
    wb = load_workbook(out)
    assert wb.sheetnames == ["合同", "项目", "履约义务"]
    ws = wb["合同"]
    headers = [c.value for c in ws[1]]
    assert headers[:7] == ["合同号", "合同名称", "客户", "签约主体",
                           "最终用户", "金额", "币种"]
    amount_cells = [ws.cell(row=r, column=6) for r in range(2, ws.max_row + 1)]
    assert any(isinstance(c.value, (int, float)) for c in amount_cells)
    assert all("#,##0" in c.number_format for c in amount_cells
               if isinstance(c.value, (int, float)))
    assert [c.value for c in wb["项目"][1]][:3] == ["项目号", "项目名称", "类型"]
    assert [c.value for c in wb["履约义务"][1]][:4] == \
        ["义务号", "项目号", "名称", "产品线"]
    assert ws.max_row - 1 == len(ledger.contracts)
    assert wb["项目"].max_row - 1 == len(ledger.projects)
    assert wb["履约义务"].max_row - 1 == len(ledger.obligations)


def test_xlsx_missing_openpyxl_message(ledger, tmp_path, monkeypatch):
    import cpr.render.xlsx as xlsx_mod
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name == "openpyxl":
            raise ImportError("no openpyxl")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(RuntimeError, match="openpyxl"):
        xlsx_mod.render_ledger_xlsx(ledger, ACME, tmp_path / "x.xlsx")


# ── ⑧ deterministic rendering ───────────────────────────────────────────
def test_render_deterministic(ledger):
    a = render(ledger, "internal")
    b = render(ledger, "internal")
    assert a == b
    assert render(ledger, "external") == render(ledger, "external")
