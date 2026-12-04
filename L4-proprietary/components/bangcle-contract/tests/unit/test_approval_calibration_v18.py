"""v1.8 校准单测：附件分型 + 图片/扫描件 OCR 接线 + R4 反查修正 + ONES fail-closed。

黄金 ground truth＝Rex 2026-12-04 三单实批（890834 续约确认 / 890777 邮件代合同 /
890821 代理商转售追认 SSXM-2025-0714-1971 + 两级验收）。全部 mock，不触网。
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from services.oa.enhance import attachment_kind as ak
from services.oa.enhance import lineage
from services.oa.enhance.attachment_kind import classify_attachment_kind
from services.oa.enhance.oa_form import OrderForm
from services.oa.enhance import ones_client


# ---------------- A 附件类型分类 ----------------

def test_kind_890834_renewal_confirmation():
    text = ("发件人: 常怡涌 changsiyong@gdgzq.com.cn\n收件人: 曾铭\n"
            "主题: 东莞证券鸿蒙终端安全服务项目-续期\n"
            "产品授权期限 2025-12-05 至 2026-12-05，请确认是否自动顺延壹年。\n"
            "确认顺延壹年。")
    k = classify_attachment_kind("续期.pdf", text, nature="renewal")
    assert k.kind == ak.KIND_RENEWAL_CONFIRM
    assert k.is_contract is False  # 不跑 22 条


def test_kind_890777_email_as_contract():
    text = ("回复: [EXTERNAL] 【梆梆安全】自评估隐私整改报价单\n"
            "发件人: xianxianwang <xianxian.wang@bangcle.com>\n"
            "收件人: Lain Gao <lain.gao@manulife.com>\n发送时间: 2026年7月30日\n"
            "附件是我司报价单，请查收。麻烦开一下发票，谢谢。")
    k = classify_attachment_kind("邮件截图.png", text)
    assert k.kind == ak.KIND_EMAIL_AS_CONTRACT
    assert k.is_contract is False


def test_kind_normal_contract():
    text = ("甲方：某公司  乙方：梆梆安全\n本合同总价人民币（大写）肆万伍仟元整。\n"
            "违约责任：任何一方违反本合同应承担违约责任。\n争议解决：提交仲裁。\n"
            "本合同经双方签字盖章后生效。")
    k = classify_attachment_kind("销售合同.docx", text)
    assert k.kind == ak.KIND_CONTRACT
    assert k.is_contract is True


# ---------------- B 图片/扫描件 OCR 接线（mock tesseract/pdfplumber） ----------------

def test_read_png_uses_local_ocr(tmp_path, monkeypatch):
    from services.oa.enhance import attachment as att

    class _D:
        text = "回复: 报价单 发件人 a@b.com 麻烦开发票，谢谢 中宏人寿"
        quality = 0.85

    monkeypatch.setattr(
        "contract_review.tesseract_cli.ocr_image", lambda p: _D())
    png = tmp_path / "邮件截图.png"
    png.write_bytes(b"\x89PNG\r\n")
    r = att.read_attachment(png)
    assert r["method"] == "ocr_image"
    assert "中宏人寿" in r["text"]


def test_thin_text_pdf_falls_back_to_ocr(tmp_path, monkeypatch):
    from services.oa.enhance import attachment as att

    # 文本层极短（字形无映射/扫描），OCR 内容更丰富 → 采信 ocr_pdf
    monkeypatch.setattr(
        "contract_review.digitize.digitize",
        lambda *a, **k: type("D", (), {"full_text": "本合同服务期一年。"})())
    monkeypatch.setattr(att, "_pdf_native_avg_chars", lambda p: 200.0)
    monkeypatch.setattr(att, "_ocr_pdf", lambda p: "发件人 收件人 确认顺延壹年 " * 10)
    pdf = tmp_path / "scan.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    r = att.read_attachment(pdf)
    assert r["method"] == "ocr_pdf"
    assert "顺延壹年" in r["text"]


# ---------------- C R4 890821 反查修正（mock ones_client，形态据实测） ----------------

# ONES 实测：search_projects('通商') 含 1971（提前实施，进行中）与历史 POC；
# search_projects('华讯') 命中均为上海华讯自有项目（必须被最终用户锚点滤掉）。
_PROJ_1971 = {"uuid": "u1971", "name": "【SSXM-2025-0714-1971】宁波通商银行股份有限公司提前实施2025-07-14"}
_PROJ_POC = {"uuid": "upoc", "name": "【SSXM-2024-0923-2862】宁波通商银行股份有限公司提前实施2024-09-20"}
_PROJ_HUAXUN = {"uuid": "uhx", "name": "【SSXM-2024-1111-3474】上海华讯网络系统有限公司POC2024-11-08"}


def _tasks(period):
    return [{"name": "【license】Android应用加固 授权 %s" % period,
             "issueType": {"name": "项目履约义务"},
             "status": {"name": "进行中"}}]


@pytest.fixture
def mock_ones(monkeypatch):
    def fake_search_projects(kw):
        hits = []
        if "通商" in kw or "宁波" in kw:
            hits += [_PROJ_1971, _PROJ_POC]
        if "华讯" in kw:
            hits.append(_PROJ_HUAXUN)
        return hits

    monkeypatch.setattr(lineage.ones_client, "search_projects", fake_search_projects)
    # 任务级通道返回空（890821 实证：义务名不含客户全称），强制走项目级
    monkeypatch.setattr(
        "services.oa.enhance.ones_obigation.locate_projects_by_name",
        lambda end_user, customer="": [])

    def fake_tasks(uuid):
        return {"u1971": _tasks("2025-07-14~2026-07-13"),
                "upoc": _tasks("2024-09-20~2025-09-19")}.get(uuid, [])

    monkeypatch.setattr(lineage.ones_client, "project_tasks", fake_tasks)
    monkeypatch.setattr(lineage.ones_client, "project_status",
                        lambda uuid: "进行中" if uuid == "u1971" else "已完成")
    monkeypatch.setattr(lineage.ones_client, "search_obligations", lambda k: [])
    return monkeypatch


def _form_890821():
    return OrderForm(request_id="890821", contract_name="华讯app加固合同",
                     end_user="宁波通商银行股份有限公司", contract_party_a="",
                     items=[])


def test_c1_advance_1971_is_candidate_and_huaxun_filtered(mock_ones):
    cands = lineage._candidate_projects_by_name(
        "宁波通商银行股份有限公司", "", "华讯app加固合同")
    codes = {c["code"] for c in cands}
    assert "SSXM-2025-0714-1971" in codes          # 提前实施不再被排除
    assert "SSXM-2024-1111-3474" not in codes      # 渠道商华讯自有项目被锚点滤掉
    by = {c["code"]: c for c in cands}
    assert by["SSXM-2025-0714-1971"]["is_advance"] is True


def test_c2_lineage_890821_picks_1971_and_two_level_acceptance(mock_ones):
    body = ("产品续签 续保服务\n服务开始日期：2026-07-14\n服务结束日期：2027-07-13\n")
    res = lineage.check_lineage(body_text=body, form=_form_890821())
    kinds = [f.kind for f in res.findings]
    assert "adv_retroactive_candidate" in kinds
    assert "agent_two_level_acceptance" in kinds
    assert "agent_two_level_contract" in kinds
    msg = " ".join(f.message for f in res.findings if f.kind == "adv_retroactive_candidate")
    assert "SSXM-2025-0714-1971" in msg
    rel = [p["code"] for p in res.related_projects]
    assert "SSXM-2025-0714-1971" in rel


# ---------------- D ONES fail-closed ----------------

def test_d1_gql_silent_error_raises(monkeypatch):
    class _Mod:
        @staticmethod
        def gql(q):
            return {"__err__": "parse", "__raw": ""}

        @staticmethod
        def code_of(name):
            import re
            m = re.search(r"【(SSXM-[0-9\-]+)】", name or "")
            return m.group(1) if m else ""

    monkeypatch.setattr(ones_client, "_load", lambda: _Mod)
    with pytest.raises(ones_client.OnesUnavailable):
        ones_client.project_by_code("SSXM-2025-0714-1971")


def test_d2_ensure_available_blocks_when_down(monkeypatch):
    monkeypatch.setattr(ones_client, "ones_available", lambda: False)
    with pytest.raises(ones_client.OnesUnavailable):
        ones_client.ensure_available()


# ---------------- 数据边界：默认无云端外发 ----------------

def test_data_boundary_no_cloud_vision_default():
    comp = Path(__file__).resolve().parents[2]
    targets = [
        comp / "services" / "oa" / "enhance" / "attachment.py",
        comp / "services" / "oa" / "enhance" / "attachment_kind.py",
        comp / "contract_review" / "tesseract_cli.py",
    ]
    for fp in targets:
        src = fp.read_text(encoding="utf-8", errors="replace")
        # 不得向远端 POST 推送图片/合同字节（OCR 仅本地 tesseract 子进程）
        assert "requests.post" not in src, fp
        assert "urlopen" not in src, fp
    # 纯本地 OCR / 分类器不得含任何远端地址（attachment.py 的 http 仅 OA 入站下载）
    for fp in (targets[1], targets[2]):
        src = fp.read_text(encoding="utf-8", errors="replace")
        assert "http://" not in src and "https://" not in src, fp


# ---------------- A+ 非合同附件：合同条款专属三项豁免（不判 manual） ----------------

def test_non_contract_checks_exempt_no_manual():
    from services.oa.enhance.checks import run_fixed_checks
    f = OrderForm(request_id="890777", contract_name="中宏人寿自评估项目",
                  end_user="中宏人寿保险有限公司", contract_party_a="", items=[])
    body = "产品续签"
    # 无合同正文 + 邮件代合同 → 三项豁免 pass，不应产生 manual
    chk = run_fixed_checks(f, body, None, non_contract_kind="email_as_contract")
    assert not any(c.level == "manual" for c in chk), [(c.check_id, c.level) for c in chk]
    ids = {c.check_id: c.level for c in chk}
    assert ids["party_a_email"] == "pass"
    assert ids["end_user_table"] == "pass"
    assert ids["version_desc"] == "pass"


def test_normal_contract_missing_text_still_manual():
    from services.oa.enhance.checks import run_fixed_checks
    f = OrderForm(request_id="x", contract_name="某客户加固合同",
                  end_user="某客户有限公司", contract_party_a="某客户有限公司", items=[])
    chk = run_fixed_checks(f, "", None)  # 正式合同且无原文 → 仍转人工
    assert any(c.level == "manual" for c in chk)
