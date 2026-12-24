"""v1.25 差距修复单测（human-review-gap-20261224 H1–H5）。

覆盖：
- H1 流程甲方（浏览框）vs 合同签约甲方一致性（894564 人工首要退回点）
- H2 验收邮箱裸域名占位归并（894543 假阳性 block → warn）
- H5 验收时点 / 验收凭证形式（894589 人工关注点）
- H3 R1 提前实施项目 → 人工意见追认句（894543）
- P0 字段映射：contract_party_a_browse 解析
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from services.oa.enhance.checks import run_fixed_checks, _extract_party_a
from services.oa.enhance.oa_form import OrderForm
from services.oa.enhance.remark import _advance_from_r1


def _form(rid, name, end_user, party_a, party_a_browse, party_type="2"):
    f = OrderForm(request_id=rid, contract_name=name, end_user=end_user,
                  contract_party_a=party_a, contract_party_a_browse=party_a_browse,
                  party_type=party_type)
    return f


# ---------------- H1 流程甲方填写口径（29 单统计数据驱动） ----------------
def test_h1_direct_party_equals_end_user_pass():
    """type=0 直签：流程甲方=最终用户 → pass（14/15 历史单正常形态）。"""
    f = _form("894543", "上纬合同", "上纬新材料科技股份有限公司",
              "", "上纬新材料科技股份有限公司", "0")
    checks = run_fixed_checks(f, "body", "甲方：上纬新材料科技股份有限公司")
    c = next(c for c in checks if c.check_id == "party_a_consistency")
    assert c.level == "pass", c.message


def test_h1_direct_party_differs_end_user_warn():
    """type=0 直签但流程甲方≠最终用户 → warn。"""
    f = _form("X", "合同", "某最终用户有限公司", "", "某其他公司有限公司", "0")
    checks = run_fixed_checks(f, "body", "甲方：某签约主体有限公司")
    c = next(c for c in checks if c.check_id == "party_a_consistency")
    assert c.level == "warn", c.message


def test_h1_agent_filled_end_user_warn():
    """type=2 代理商却把流程甲方填成最终用户 → warn（894564 人工退回点）。"""
    f = _form("894564", "兴业研究加固合同", "兴业经济研究咨询股份有限公司",
              "", "兴业经济研究咨询股份有限公司", "2")
    checks = run_fixed_checks(f, "body", "甲方： 上海网腾信息科技有限公司")
    c = next(c for c in checks if c.check_id == "party_a_consistency")
    assert c.level == "warn", c.message
    assert "兴业经济研究咨询股份有限公司" in c.message and "代理商" in c.message


def test_h1_reseller_business_company_type1_warn():
    """type=1 直销客户商务公司（转售）填成最终用户 → warn（892442 形态，原代码漏判）。"""
    f = _form("892442", "合同", "国能互通内蒙古网络科技有限公司",
              "", "国能互通内蒙古网络科技有限公司", "1")
    checks = run_fixed_checks(f, "body", "甲方：国能互通内蒙古网络科技有限公司")
    c = next(c for c in checks if c.check_id == "party_a_consistency")
    assert c.level == "warn", c.message
    assert "商务公司" in c.message


def test_h1_reseller_normal_pass():
    """type=2 代理商、流程甲方=中间商≠最终用户，合同甲方与之一致 → pass（10/11 正常形态）。"""
    f = _form("894589", "安恒加固", "华数传媒网络有限公司",
              "", "杭州安恒信息技术股份有限公司", "2")
    checks = run_fixed_checks(f, "body", "甲方：杭州安恒信息技术股份有限公司")
    c = next(c for c in checks if c.check_id == "party_a_consistency")
    assert c.level == "pass", c.message


def test_h1_reseller_three_way_mismatch_warn():
    """转售单流程甲方/最终用户/合同甲方三方互异 → warn（授权链路核对）。"""
    f = _form("X", "合同", "某最终用户有限公司", "", "某代理商有限公司", "2")
    checks = run_fixed_checks(f, "body", "甲方：某第三方签约有限公司")
    c = next(c for c in checks if c.check_id == "party_a_consistency")
    assert c.level == "warn", c.message
    assert "三者互不一致" in c.message


def test_h1_party_type_missing_manual():
    """甲方类型缺失 → manual，不臆测。"""
    f = _form("X", "合同", "某最终用户有限公司", "", "某主体有限公司", "")
    checks = run_fixed_checks(f, "body", "甲方：某主体有限公司")
    c = next(c for c in checks if c.check_id == "party_a_consistency")
    assert c.level == "manual", c.message


# ---------------- H2 验收邮箱裸域名占位（894543） ----------------
def test_h2_bare_domain_merged_warn():
    """「@域名」占位 + 全文同域完整邮箱 → warn（不再 block）。"""
    f = _form("894543", "启元单次服务协议", "上纬新材料科技股份有限公司",
              "", "上纬新材料科技股份有限公司", "0")
    # 完整邮箱在文末签章区（不被「向甲方…邮箱（官方邮箱）」窗口覆盖），
    # 验收条款窗口仅裸域名占位（真实 894543：首部 shiyiwen@qiyuan-robot.com + 交付句 @qiyuan-robot.com）
    text = ("附件二 交付及验收方式：乙方通过 yadong.xu@bangcle.com 邮箱（官方邮箱）"
            "向甲方 @qiyuan-robot.com 邮箱（官方邮箱）发送公有云软件账号和验收邮件，"
            "甲方收到验收邮件且确认产品授权交付完成后需在5日内反馈确认验收。\n"
            "甲方联系人：师艺文，邮箱 shiyiwen@qiyuan-robot.com")
    checks = run_fixed_checks(f, "body", text)
    c = next(c for c in checks if c.check_id == "party_a_email")
    assert c.level == "warn", c.message
    assert "占位" in c.message and "qiyuan-robot.com" in c.message


def test_h2_bare_domain_no_prefix_block():
    """裸域名且全文无同域完整邮箱 → 仍 block。"""
    f = _form("X", "合同", "某客户有限公司", "", "某客户有限公司", "0")
    text = ("甲方向乙方开具发票；乙方向甲方 @qiyuan-robot.com 邮箱发送验收邮件。")
    checks = run_fixed_checks(f, "body", text)
    c = next(c for c in checks if c.check_id == "party_a_email")
    assert c.level == "block", c.message


# ---------------- H5 验收时点 / 验收凭证形式（894589） ----------------
def test_h5_acceptance_terms_missing_voucher_warn():
    f = _form("894589", "安恒加固", "华数传媒网络有限公司",
              "", "杭州安恒信息技术股份有限公司", "2")
    text = "第三条 验收：乙方完成服务后通知甲方，甲方进行验收。"
    checks = run_fixed_checks(f, "body", text)
    c = next(c for c in checks if c.check_id == "acceptance_terms")
    assert c.level == "warn", c.message


def test_h5_acceptance_terms_present_pass():
    f = _form("X", "合同", "某客户有限公司", "", "某客户有限公司", "0")
    text = ("第三条 验收：交付后 5 个工作日内验收；甲方向乙方出具签字并盖章的"
            "验收确认单作为验收凭证。")
    checks = run_fixed_checks(f, "body", text)
    c = next(c for c in checks if c.check_id == "acceptance_terms")
    assert c.level == "pass", c.message


# ---------------- H3 R1 提前实施 → 追认句（894543） ----------------
def test_h3_advance_from_r1():
    r1 = {"projects": [
        {"project_code": "SSXM-2026-1028-2892",
         "project_name": "【SSXM-2026-1028-2892】上纬新材料科技股份有限公司提前实施2026-10-18",
         "project_status": "进行中", "statuses": [], "verdict": "提示", "records": []},
    ]}
    adv = _advance_from_r1(r1)
    assert adv and adv["code"] == "SSXM-2026-1028-2892", adv


def test_h3_advance_from_r1_none():
    r1 = {"projects": [
        {"project_code": "SSXM-X", "project_name": "某普通项目", "project_status": "进行中"}]}
    assert _advance_from_r1(r1) is None


# ---------------- P0 合同甲方抽取（.doc 空格/落款形态） ----------------
def test_extract_party_a_handles_space_and_wide():
    assert _extract_party_a("甲方： 上海网腾信息科技有限公司\n") == "网腾信息科技"
    assert _extract_party_a("甲    方：上纬新材料科技股份有限公司乙    方：北京梆梆") == "上纬新材料科技"
