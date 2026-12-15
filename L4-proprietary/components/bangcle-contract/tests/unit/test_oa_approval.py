"""OA 销售合同审批触发链回归（真实数据，禁 mock）。

覆盖：
- 固定核查 L1（body.txt）：合同编号缺失=warn（归档才生成，不阻断）；服务期已明确=pass
- 固定核查 L2 无原文：三项 manual（fail-closed，不伪造）
- 固定核查 L2 有原文：甲方邮箱=block、最终用户信息表=block、版本描述=warn
- 备注渲染：block→退回补充；无 block 有 manual→退回补充（待原文）；全 pass→同意
- 待办发现：真实 OA（会话失效则 skip 留证）
- 端到端：真实 886377 全链出标准备注

依赖缺失（无 raw / 会话失效）→ pytest.skip，不伪 pass。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from services.oa.enhance.checks import CheckResult, run_fixed_checks
from services.oa.enhance.oa_form import OrderForm, parse_order_form
from services.oa.enhance.remark import derive_verdict, render_remark
from services.oa.enhance.todo import discover_todos

COMPONENT_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = COMPONENT_ROOT.parents[2]
RAW_DIR = REPO_ROOT / "tmp" / "oa-pif" / "raw"
BODY = RAW_DIR / "886377" / "body.txt"
CONTRACT_TXT = REPO_ROOT / "tmp" / "oa-757" / "886377" / "contract.txt"


@pytest.fixture
def form():
    if not (RAW_DIR / "886377" / "xhrs.json").exists():
        pytest.skip("缺 886377 raw（未捕获）")
    return parse_order_form(RAW_DIR, "886377")


@pytest.fixture
def body():
    if not BODY.exists():
        pytest.skip("缺 886377 body.txt")
    return BODY.read_text(encoding="utf-8", errors="replace")


def _lv(checks, cid):
    return next(c.level for c in checks if c.check_id == cid)


def test_l1_form_checks(form, body):
    """L1 表单层：合同编号缺失=warn（不阻断，归档时才生成）；服务期已明确=pass。"""
    checks = run_fixed_checks(form, body, None)
    assert _lv(checks, "contract_no_missing") == "warn"
    assert _lv(checks, "service_period") == "pass"


def test_l2_without_contract_text_is_manual(form, body):
    """无原文 → L2 三项 manual（不伪造）。"""
    checks = run_fixed_checks(form, body, None)
    for cid in ("party_a_email", "end_user_table", "version_desc"):
        assert _lv(checks, cid) == "manual", cid


def test_l2_party_a_email_external_domain_detected(form, body):
    """甲方官方邮箱识别：非 @bangcle.com 域名即甲方邮箱（pass）。

    2026-11-27 实测修正：旧版只认「甲方指定授权…邮箱」单处，漏检
    「向甲方 <外部邮箱> 邮箱（官方邮箱）」形态（888194/888171/888166 均误报 manual）。
    """
    text = ("第一条 合同标的\nAndroid应用加固软件V7.0\n"
            "3.1 乙方通过 limin.ren@bangcle.com 邮箱（官方邮箱）向甲方 "
            "zhangyu33@xiaomi.com 邮箱发送授权码，同时抄送 delivery@bangcle.com。")
    checks = run_fixed_checks(form, body, text)
    assert _lv(checks, "party_a_email") == "pass"


def test_l2_party_a_email_only_bangcle_is_block(form, body):
    """仅乙方域名邮箱（占位未填甲方）→ 甲方官方邮箱未明确（block），维持 886377 口径。"""
    text = ("4.2 验收；甲方指定授权          邮箱（官方邮箱）向"
            "huijuan.lin@bangcle.com 邮箱（官方邮箱）发送验收确认信息，"
            "同时抄送至乙方delivery@bangcle.com备份邮箱。")
    checks = run_fixed_checks(form, body, text)
    assert _lv(checks, "party_a_email") == "block"


def test_l2_manual_evidence_not_claiming_missing_source(form, body):
    """已有原文却未检索到条款时，evidence 不得写「未提供合同原文」（防误导人工）。"""
    checks = run_fixed_checks(form, body, "第一条 合同标的\nAndroid应用加固软件V7.0\n")
    for cid in ("party_a_email", "end_user_table"):
        c = next(x for x in checks if x.check_id == cid)
        assert c.level == "manual", cid
        assert "未提供合同原文" not in c.evidence, cid


def test_l2_without_text_evidence_says_missing(form, body):
    """无原文时才允许写「未提供合同原文」。"""
    checks = run_fixed_checks(form, body, None)
    c = next(x for x in checks if x.check_id == "party_a_email")
    assert c.level == "manual" and c.evidence == "未提供合同原文"


def test_l2_with_contract_text(form, body):
    """有原文 → 甲方邮箱 block、最终用户信息表 block、版本描述 warn。"""
    if not CONTRACT_TXT.exists():
        pytest.skip("缺 886377 合同原文")
    text = CONTRACT_TXT.read_text(encoding="utf-8")
    checks = run_fixed_checks(form, body, text)
    assert _lv(checks, "party_a_email") == "block"
    assert _lv(checks, "end_user_table") == "block"
    assert _lv(checks, "version_desc") == "warn"


def test_verdict_derivation(form, body):
    """v1.23 三态判级：block→退回补充；无原文 manual→待原文；有原文 manual/全 pass→同意。

    理由（2026-12-15 v1.23）：有原文时的 manual 是机器抽取召回缺口（甲方邮箱/
    最终用户信息表未检索到），申请人无法关闭重提补该数据，不得顶成退回——
    12-14 六单重放 892521/892526/892554 均因此误退。Rex 实批 5/6 批准。
    """
    checks = run_fixed_checks(form, body, None)
    # 无原文：仅 L2 manual → 待原文（请申请人补附件，保持原契约）
    assert derive_verdict(checks) == "退回补充（待原文）"
    # 有原文但条款未检索到（机器缺口）→ 同意（新契约，非退回）
    assert derive_verdict(checks, contract_text=True) == "同意"
    assert derive_verdict([c for c in checks if c.level not in ("manual",)]) == "同意"
    assert derive_verdict(
        [type(checks[0])(check_id="x", level="block", message="bad")]  # noqa: SLF001
    ) == "退回补充"


def test_remark_format_block(form, body):
    """备注含标准结构；显式 block 存在时结论=退回补充。"""
    checks = [CheckResult("x_block", "block", "示例退回项")]
    md = render_remark(form, checks, {"verdict": "提示", "queried_at": "2026-11-19 11:00:00"},
                       {"verdict": "超概算（提醒级）", "total_estimate": "60000.00",
                        "total_actual": "64000.00"}, degraded=[])
    assert md.startswith("【审批建议】退回补充")
    assert "合同：海通恒信加固产品销售合同（886377" in md
    assert "退回项（需关闭后重提）：" in md
    assert "R1 履约义务：提示" in md
    assert "R2 概算一致性：超概算（提醒级）" in md


def test_remark_has_answer_contract_footer(form, body):
    """ADR-035 fail-closed：备注必须自带时间戳 + 溯源链（否则交付门禁 BLOCK）。"""
    checks = run_fixed_checks(form, body, None)
    md = render_remark(form, checks + [CheckResult("x_block", "block", "示例")],
                       {"verdict": "正常", "queried_at": "2026-11-24 15:00:00"},
                       {"verdict": "一致", "billid": "9938",
                        "total_estimate": "100.00", "total_actual": "100.00"},
                       degraded=["R1"])
    assert "【已验证 2026-" in md
    assert "溯源链：" in md
    assert "ONES GraphQL" in md
    # 正文（可贴 OA）在前，脚注在分隔线之后
    body_part, _, foot = md.partition("\n---\n")
    assert body_part.startswith("【审批建议】")
    assert "溯源链：" in foot


def test_discover_todos_real_oa():
    """真实 OA 待办发现（会话失效 skip 留证；0 条也算有效结果）。"""
    try:
        todos = discover_todos("757")
    except Exception as exc:  # noqa: BLE001
        pytest.skip("OA 会话不可用：%s" % exc)
    assert isinstance(todos, list)
    assert all(t.workflow_id == "757" for t in todos)


def test_end_to_end_real_886377():
    """端到端：真实 886377 全链出标准备注（ONES/OA 不可用则 skip）。"""
    from services.oa.enhance.orchestrator import run_approval

    if not (RAW_DIR / "886377" / "xhrs.json").exists():
        pytest.skip("缺 886377 raw")
    out_dir = REPO_ROOT / "tmp" / "oa-approval-e2e"
    try:
        payload = run_approval(
            raw_dir=RAW_DIR,
            out_dir=out_dir,
            request_ids=["886377"],
            contract_file=CONTRACT_TXT if CONTRACT_TXT.exists() else None,
            discover=False,
        )
    except Exception as exc:  # noqa: BLE001
        pytest.skip("端到端依赖不可用（ONES/OA）：%s" % exc)
    r = payload["results"][0]
    assert r["error"] is None, r["error"]
    assert r["remark"].startswith("【审批建议】")
    assert "R1 履约义务：" in r["remark"]
    assert "R2 概算一致性：" in r["remark"]
    assert (out_dir / "remark-886377.md").exists()


# ── R3：合同原文 → 条款拆解 + 风险点（Rex 2026-11-24）──────────────

def test_build_contract_review_without_text():
    """无原文 → 空结构 + NO_CONTRACT_TEXT 降级（不伪造）。"""
    from services.oa.enhance.orchestrator import _build_contract_review

    cr = _build_contract_review(None)
    assert cr["clauses"]["clauses"] == []
    assert cr["risk_points"]["overall_risk"] == "unknown"
    assert "NO_CONTRACT_TEXT" in cr["degraded"]

    cr2 = _build_contract_review("   ")
    assert "NO_CONTRACT_TEXT" in cr2["degraded"]


def test_build_contract_review_real_sample():
    """真实 886377 合同原文 → 条款拆解 + 风险点非空且法条回溯 L3。"""
    from services.oa.enhance.orchestrator import _build_contract_review

    if not CONTRACT_TXT.exists():
        pytest.skip("缺 886377 contract.txt")
    text = CONTRACT_TXT.read_text(encoding="utf-8", errors="replace")
    cr = _build_contract_review(text)

    st = cr["clauses"]["stats"]
    assert st["extracted"] > 0
    # parser v1.4：886377 的 11.3 主合同生效句已可结构化抽出，missing 允许为空；
    # 这里只校验不变式（无提取器类别不计缺失），不绑定具体漏抽数量。
    uns = set(cr["clauses"]["unsupported_categories"])
    miss = {m["category"] for m in cr["clauses"]["missing_required"]}
    assert not (uns & miss)
    # 合同生效应已被结构化抽出（不再依赖二次确认闸）
    assert "合同生效" in {c["category"] for c in cr["clauses"]["clauses"]}

    # 法条回溯 L3：抽出的条款须携带法条锚点（§条）
    laws = {c.get("law", "") for c in cr["clauses"]["clauses"]}
    assert any(x.startswith("§") for x in laws), f"条款应回溯 L3 法条: {laws}"

    # 纯文本 R3：parser v1.4 抽齐必备条款且 L3 引擎全 pass 时，风险点允许为空（不伪造）。
    # 886377 的真实风险（version_desc/end_user）来自 OA 表单交叉核对，不在纯文本 R3。
    pts = cr["risk_points"]["points"]
    for p in pts:
        if p["source"] == "CLAUSE_MISSING":
            assert p["level"] == "low" and p["status"] == "missing"
        else:
            assert p["source"] in ("L3_CHECK_RULES", "CLAUSE_MISSED")


def test_remark_r3_section_and_contract_gate(form):
    """备注含 R3 段；全文审查 md 过 ADR-035 门禁。"""
    from services.oa.enhance.orchestrator import (
        _build_contract_review, _render_contract_review_md,
    )

    if not CONTRACT_TXT.exists():
        pytest.skip("缺 886377 contract.txt")
    text = CONTRACT_TXT.read_text(encoding="utf-8", errors="replace")
    cr = _build_contract_review(text)

    md = render_remark(form, [CheckResult("x", "pass", "ok")], {"verdict": "正常",
                      "queried_at": "2026-11-24"}, {"verdict": "一致"},
                      clauses=cr["clauses"], risk_points=cr["risk_points"],
                      contract_text=True)
    assert "R3 合同全文风险点：" in md
    assert "contract-review-%s.md" % form.request_id in md
    assert "【已验证 2026-" in md

    # 无原文时不出 R3 结论，只转人工
    md2 = render_remark(form, [], {}, {}, contract_text=False)
    assert "R3 合同全文条款/风险点：未执行" in md2

    # 全文审查 md 过 ADR-035
    import subprocess, sys, tempfile
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "contract-review-test.md"
        path.write_text(_render_contract_review_md(
            "TEST-1", cr, str(CONTRACT_TXT)), encoding="utf-8")
        r = subprocess.run([sys.executable,
                            "/Users/bangcle/.openclaw/workspace/L2-infra/prompts/tools/check_answer_contract.py",
                            str(path)], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr


def test_remark_r1_degrade_reason_exposed(form):
    """R1=未知 时必须透出原因（P5：不把 project_not_found 藏进 missing）。"""
    md = render_remark(form, [], {"verdict": "未知", "queried_at": "2026-11-24",
                                  "missing": ["ones_project_not_found: SSXM-1-1"],
                                  "projects": []}, {})
    assert "原因：ones_project_not_found" in md
    assert "数据源降级" in md


def test_party_mixing_warning_function():
    """告警函数：构造串用样本必须命中；正常样本不命中（防御性保留）。"""
    from services.oa.enhance.orchestrator import _party_mixing_warnings

    same = {"name": "A公司", "address": "同址", "bank": "同行"}
    warn = _party_mixing_warnings(same, dict(same, name="B公司"))
    assert warn and "主体字段疑似串用" in warn[0]
    # 正常样本：两方地址不同 → 无告警
    clean_a = {"name": "A公司", "address": "上海路1号"}
    clean_b = {"name": "B公司", "address": "北京路2号"}
    assert _party_mixing_warnings(clean_a, clean_b) == []
    # 名称相同不算串用
    assert _party_mixing_warnings(same, same) == []


def test_real_sample_886377_no_party_mixing_after_l3_fix():
    """L3 v1.1 修复后，886377 不应再触发主体串用告警（回归锁定）。"""
    from services.oa.enhance.orchestrator import _build_contract_review

    if not CONTRACT_TXT.exists():
        pytest.skip("缺 886377 contract.txt")
    text = CONTRACT_TXT.read_text(encoding="utf-8", errors="replace")
    cr = _build_contract_review(text)
    assert not [w for w in (cr["warnings"] or []) if "串用" in w], cr["warnings"]
    pa, pb = cr["clauses"]["party_a"], cr["clauses"]["party_b"]
    assert pa.get("address") != pb.get("address"), "甲乙方地址应分属"
