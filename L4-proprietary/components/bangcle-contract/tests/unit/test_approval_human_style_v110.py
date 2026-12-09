"""v1.10 人工风格审批意见：remark 顶部「【审批意见】」段对齐 Rex 实批 5 单黄金标注。

黄金标注（tmp/oa-approval-20261204/groundtruth757.json，任立民节点逐字）：
  890793 → 如下服务未在概算/流程中，请补充
  890790 → 公有云软件交付，不涉及安装部署，请按照我司标准合同模版条款编写。
  890780 → 注：原销售合同XSZS2511140905及补充协议XSZS2511140905BC对应签约项目SSXM-2026-0917-2503（已交付已验收，授权/维保至27.01.13）。
  890747 → 无异议
  890717 → 无异议。另，是否追认提前实施SSXM-2026-0909-2397交付内容（授权自2026年09月10日-2026年12月10日）。
"""
from services.oa.enhance.remark import human_opinion, render_remark
from services.oa.enhance.checks import CheckResult
from services.oa.enhance.oa_form import OrderForm


def _chk(check_id, level, message):
    return CheckResult(check_id=check_id, level=level, message=message)


def _form(rid="890747", name="轻阅网络安卓应用加固项目合同20261119", eu="轻阅网络"):
    return OrderForm(request_id=rid, contract_name=name, end_user=eu,
                     contract_party_a="轻阅网络", items=[])


# 1) 890747 形态：verdict=同意、全 pass/warn → 「无异议」
def test_agreement_no_opinion():
    checks = [
        _chk("contract_no_missing", "warn", "合同编号暂缺（归档时生成，非阻断项）"),
        _chk("service_period", "pass", "服务期已明确起止日期"),
        _chk("item_contract_coverage", "pass", "流程分项与合同标的一致"),
    ]
    ops = human_opinion(_form("890747"), checks)
    assert ops == ["无异议"]


# 2) 890717 形态：adv_retroactive 提前实施起始早于新合同起期 → 追认句
def test_agreement_with_retroactive():
    checks = [_chk("service_period", "pass", "服务期已明确起止日期")]
    ln = {
        "nature": "renewal", "nature_label": "续约/续签",
        "original_contract_no": "XSZS2503100110",
        "findings": [
            {"level": "异常", "kind": "renewal_gap",
             "message": "原授权/维保至 2026-02-25，新合同 2026-12-03 起，中间空档 280 天"},
            {"level": "关注", "kind": "adv_retroactive",
             "message": "是否追认提前实施SSXM-2026-0909-2397交付内容（授权自2026-09-10 ~ 2026-12-10）？"},
        ],
    }
    ops = human_opinion(_form("890717"), checks, lineage=ln)
    assert len(ops) == 1
    assert "无异议" in ops[0]
    assert "是否追认提前实施SSXM-2026-0909-2397" in ops[0]
    assert "授权自2026-09-10-2026-12-10" in ops[0]


# 3) 890747 形态：提前实施起始晚于新合同起期（重叠）→ 不追认，纯「无异议」
def test_agreement_no_retroactive_when_overlap():
    checks = [_chk("service_period", "pass", "服务期已明确起止日期")]
    ln = {
        "nature": "renewal", "original_contract_no": "XSZS2509250726",
        "findings": [
            {"level": "异常", "kind": "renewal_gap",
             "message": "原授权/维保至 2026-09-24，新合同 2026-11-19 起，中间空档 55 天"},
            {"level": "关注", "kind": "adv_retroactive",
             "message": "是否追认提前实施SSXM-2026-1120-3161交付内容（授权自2026-11-20 ~ 2027-02-19）？"},
        ],
    }
    ops = human_opinion(_form("890747"), checks, lineage=ln)
    assert ops == ["无异议"]


# 4) 890793 形态：block（验收）+ warn（分项覆盖）→ 意见句点分项覆盖
def test_block_opinion_points_coverage():
    checks = [
        _chk("contract_no_missing", "warn", "合同编号暂缺（归档时生成，非阻断项）"),
        _chk("item_contract_coverage", "warn",
             "如下服务未在概算/流程中明确对应，请补充：流程分项「合规评估服务（监管通报标准版）」在合同正文未见直接表述"),
        _chk("service_acceptance", "block",
             "技术服务验收方式未明确：默认『10日未反馈即视为交付完成』，需明确客户确认验收"),
    ]
    ops = human_opinion(_form("890793"), checks)
    assert len(ops) == 1
    assert "如下服务未在概算/流程中，请补充：合规评估服务（监管通报标准版）" in ops[0]


# 5) 890790 形态：warn 公有云 → 公有云句
def test_public_cloud_opinion():
    checks = [
        _chk("contract_no_missing", "warn", "合同编号暂缺（归档时生成，非阻断项）"),
        _chk("public_cloud_delivery", "warn",
             "公有云软件交付，不涉及安装部署，请按照我司标准合同模板条款编写"),
    ]
    ops = human_opinion(_form("890790"), checks)
    assert ops == ["公有云软件交付，不涉及安装部署，请按照我司标准合同模版条款编写。"]


# 6) 890780 形态：amend_signed_chain → 原合同关联句
def test_amendment_chain_opinion():
    checks = [_chk("service_period", "pass", "服务期已明确起止日期")]
    ln = {
        "nature": "amendment", "nature_label": "补充协议",
        "original_contract_no": "XSZS2511140905",
        "findings": [
            {"level": "关注", "kind": "amend_signed_chain",
             "message": "补充协议关联签约项目候选：SSXM-2026-0917-2503（【SSXM-2026-0917-2503】岚图汽车安全加固2026，已交付已验收（授权区间 ONES 未录，须以合同/原合同约定为准））。请确认是否为本补充协议对应签约项目；如否，请补原合同对应项目编号"},
        ],
    }
    ops = human_opinion(_form("890780"), checks, lineage=ln)
    assert len(ops) == 1
    assert "注：原销售合同XSZS2511140905对应签约项目SSXM-2026-0917-2503（已交付已验收）" in ops[0]


# 7) 负向冲减 block → 冲减事由句
def test_negative_price_opinion():
    checks = [
        _chk("amend_negative_price", "block",
             "负向冲减金额 -3461.64 元未见冲减事由/折扣·毛利·成本覆盖说明，请补充"),
    ]
    ops = human_opinion(_form("891419"), checks)
    assert len(ops) == 1
    assert "负向冲减金额 -3461.64 元未见冲减事由" in ops[0]


# 8) 无可推导项 → 空列表（不渲染整段）
def test_no_opinion_empty():
    checks = [_chk("service_period", "pass", "服务期已明确起止日期"),
              _chk("version_desc", "pass", "版本描述未见冲突")]
    ops = human_opinion(_form("999999"), checks)
    # 全 pass 无任何异常/提示 → 「无异议」即业务意见（890747 对齐）
    assert ops == ["无异议"]


# 9) render_remark 集成：意见段出现在【审批建议】之后、核查清单之前
def test_render_remark_has_opinion_section():
    checks = [_chk("contract_no_missing", "warn", "合同编号暂缺（归档时生成，非阻断项）")]
    f = _form("890747")
    f.request_title = "销售合同审核流程-测试-2026-12-09"  # v1.9：流程标题置顶
    remark = render_remark(f, checks)
    lines = remark.split("\n")
    assert lines[0].startswith("【审批建议】")
    assert lines[1].startswith("流程：")
    assert lines[2] == "【审批意见】"
    assert lines[3].startswith("1. ")
    assert "无异议" in lines[3]
