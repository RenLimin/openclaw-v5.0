"""R4 合同性质驱动的关联履约追溯（lineage）单元测试。

原则（DESIGN-DETAIL-contract-lineage-r4-v1.0 §5）：**不触网**，
注入 fake ones_client 验证判定逻辑；真实 ONES 数据由 E2E/集成测试覆盖。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

COMPONENT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(COMPONENT_ROOT))

from services.oa.enhance import lineage  # noqa: E402
from services.oa.enhance.lineage import (  # noqa: E402
    check_lineage, classify_nature, cross_agent_check, LineageResult)


# ---------------------------------------------------------------
# 性质分类（纯本地，不触网）
# ---------------------------------------------------------------
def test_classify_termination():
    body = "该流程为合同编号XSZS2412241148合同的终止协议"
    cls = classify_nature(body)
    assert cls["nature"] == lineage.NATURE_TERMINATION
    assert cls["original_contract_no"] == "XSZS2412241148"


def test_classify_renewal():
    cls = classify_nature("老客户续约，原合同 XSZS2511180917")
    assert cls["nature"] == lineage.NATURE_RENEWAL


def test_classify_framework_amendment_contract_name():
    form = lineage.OrderForm() if hasattr(lineage, "OrderForm") else None
    cls = classify_nature("", form=None, current_contract_no="")
    # 无合同名时：正文含「框架协议的补充合同」→ 框架补充
    cls = classify_nature("本流程为框架协议的补充合同，原框架 XSZS2508250616 扩容")
    assert cls["nature"] == lineage.NATURE_FRAMEWORK_AMEND
    assert cls["original_contract_no"] == "XSZS2508250616"


def test_classify_new():
    cls = classify_nature("新签销售合同，产品加固")
    assert cls["nature"] == lineage.NATURE_NEW
    assert cls["original_contract_no"] == ""


def test_classify_excludes_current_contract_no():
    # current_contract_no 与正文同一编号 → 不当作原合同
    cls = classify_nature("合同编号XSZS8888888888的终止协议", current_contract_no="XSZS8888888888")
    assert cls["nature"] == lineage.NATURE_TERMINATION
    assert cls["original_contract_no"] == ""


# ---------------------------------------------------------------
# 追溯判定（fake ones_client，不触网）
# ---------------------------------------------------------------
class FakeOnes:
    def __init__(self, projects):
        # projects: {code: {"name", "uuid", "tasks":[...], "license_period", "license_evidence"}}
        self.projects = projects
        self.by_code = {p["code"]: p for p in projects}
        self.by_uuid = {p["uuid"]: p for p in projects if p.get("uuid")}

    def search_obligations(self, kw):
        # 语义对齐真实场景：XSZS 合同号反查命中归属任务的 project（任务名带 XSZS）；
        # 注册项目即该合同号的关联项目。名称检索（非 XSZS）按项目名匹配。
        if kw.startswith("XSZS"):
            hits = []
            for code, p in self.by_code.items():
                hits.append({"number": "t1", "name": "【交付】代理商-" + kw,
                             "issueType": {"name": "项目履约义务"},
                             "project": {"name": p["name"], "uuid": p.get("uuid", "")},
                             "status": {"name": "交付邮件已归档"}})
            return hits
        for code, p in self.by_code.items():
            if kw in code or kw in p["name"]:
                return [{"number": "t1", "name": "【交付】代理商-" + kw,
                         "issueType": {"name": "项目履约义务"},
                         "project": {"name": p["name"], "uuid": p.get("uuid", "")},
                         "status": {"name": "交付邮件已归档"}}]
        return []

    def code_of(self, name):
        for code, p in self.by_code.items():
            if p["name"] == name:
                return code
        return ""

    def project_tasks(self, uuid):
        p = self.by_uuid.get(uuid)
        return (p or {}).get("tasks", [])

    def license_period(self, tasks):
        for code, p in self.by_code.items():
            if p.get("license_period"):
                return p["license_period"], p.get("license_evidence", "")
        return "", ""


def _ob_task(num, name, status, pname, puuid):
    return {"number": num, "name": name,
            "issueType": {"name": "项目履约义务"},
            "status": {"name": status},
            "project": {"name": pname, "uuid": puuid}}


@pytest.fixture
def fake_ones(monkeypatch):
    def _install(projects):
        fake = FakeOnes(projects)
        monkeypatch.setattr(lineage.ones_client, "search_obligations", fake.search_obligations)
        monkeypatch.setattr(lineage.ones_client, "code_of", fake.code_of)
        monkeypatch.setattr(lineage.ones_client, "project_tasks", fake.project_tasks)
        monkeypatch.setattr(lineage.ones_client, "license_period", fake.license_period)
        return fake
    return _install


def test_renewal_gap_27_days(fake_ones):
    fake_ones([{
        "code": "SSXM-2025-1127-3656", "name": "【SSXM-2025-1127-3656】嘉安智",
        "uuid": "u1", "license_period": "2025-12-05 ~ 2026-12-04",
        "license_evidence": "340104",
        "tasks": [_ob_task("340104", "【云端】license", "已完成", "嘉安智", "u1")],
    }])
    body = "老客户续约，原合同 XSZS2511180917\n服务开始日期\n2027-01-01\n服务结束日期\n2027-12-31"
    r = check_lineage(body_text=body)
    assert r.nature == lineage.NATURE_RENEWAL
    assert "27 天" in r.findings[0].message
    assert r.verdict == "异常"


def test_renewal_missing_new_start_manual(fake_ones):
    fake_ones([{
        "code": "SSXM-2025-1127-3656", "name": "嘉安智", "uuid": "u1",
        "license_period": "2025-12-05 ~ 2026-12-04", "license_evidence": "340104",
        "tasks": [_ob_task("340104", "license", "已完成", "嘉安智", "u1")],
    }])
    body = "老客户续约，原合同 XSZS2511180917"  # 无新合同服务开始日期
    r = check_lineage(body_text=body)
    assert any(f.level == "人工" for f in r.findings)
    assert r.verdict != "正常"


def test_renewal_continuous_no_gap(fake_ones):
    fake_ones([{
        "code": "SSXM-1", "name": "项目A", "uuid": "u1",
        "license_period": "2026-12-01 ~ 2026-12-31", "license_evidence": "1",
        "tasks": [_ob_task("1", "license", "已完成", "项目A", "u1")],
    }])
    body = "老客户续约，原合同 XSZS1111111111\n服务开始日期\n2026-12-31\n服务结束日期\n2027-12-31"
    r = check_lineage(body_text=body)
    assert any(f.kind == "renewal_continuous" for f in r.findings)


def test_termination_abnormal_report(fake_ones):
    fake_ones([{
        "code": "SSXM-2024-1225-4144", "name": "中银保信项目", "uuid": "u1",
        "license_period": "", "license_evidence": "",
        "tasks": [_ob_task("323461", "【异常报备】神州绿盟-XSZS2412241148",
                           "交付处置中", "中银保信项目", "u1")],
    }])
    body = "该流程为合同编号XSZS2412241148合同的终止协议"
    r = check_lineage(body_text=body)
    abn = [f for f in r.findings if f.kind == "abnormal_report"]
    assert abn and "SSXM-2024-1225-4144" in abn[0].message
    assert "交付处置中" in abn[0].message
    assert r.verdict == "异常"


def test_termination_no_license_date_manual(fake_ones):
    fake_ones([{
        "code": "SSXM-2024-1225-4144", "name": "中银保信项目", "uuid": "u1",
        "license_period": "", "license_evidence": "",
        "tasks": [_ob_task("1", "【维保】iOS", "交付邮件已归档", "中银保信项目", "u1")],
    }])
    body = "该流程为合同编号XSZS2412241148合同的终止协议"
    r = check_lineage(body_text=body)
    sp = [f for f in r.findings if f.kind == "service_period_proof"]
    assert sp and sp[0].level == "人工"
    # 不伪造日期：消息不应含伪造的具体日期
    assert "2025" not in sp[0].message


def test_framework_amendment_lists_orders(fake_ones):
    projs = [{
        "code": "SSXM-2025-1127-364%d" % i, "name": "中电信订单%d" % i, "uuid": "u%d" % i,
        "license_period": "", "license_evidence": "",
        "tasks": [_ob_task(str(i), "任务", "已完成", "订单%d" % i, "u%d" % i)],
    } for i in range(3)]
    fake_ones(projs)
    body = "框架协议的补充合同，原框架 XSZS2508250616 扩容"
    r = check_lineage(body_text=body)
    fc = [f for f in r.findings if f.kind == "framework_consistency"]
    assert fc and "SSXM-2025-1127-364" in fc[0].message
    assert r.verdict == "关注"


def test_new_no_blocking():
    r = check_lineage(body_text="新签销售合同")
    assert r.nature == lineage.NATURE_NEW
    assert r.verdict == "正常"
    assert not r.findings


def test_ones_error_fail_closed(fake_ones):
    def boom(*a, **k):
        raise RuntimeError("ONES down")
    fake_ones([])
    import services.oa.enhance.lineage as m
    m.ones_client.search_obligations = boom
    r = check_lineage(body_text="该流程为合同编号XSZS2412241148合同的终止协议")
    assert r.verdict == "未知"
    assert any("ones_lineage_query" in x for x in r.missing)


def test_cross_agent_excludes_poc_and_unaccepted(fake_ones):
    # 原合同项目 + 候选：POC 项目（排除）、已交付未验收（报关注）、正常（不报）
    projs = [{
        "code": "SSXM-2024-1225-4144", "name": "原项目", "uuid": "u0",
        "license_period": "", "license_evidence": "",
        "tasks": [_ob_task("1", "【异常报备】A", "交付处置中", "原项目", "u0")],
    }]
    fake_ones(projs)
    # 名称检索注入：POC 项目 + 已交付未验收项目 + 正常项目
    fake_ones(projs)

    class FakeSearch:
        def __init__(self):
            self.called = False
        def search_obligations(self, kw):
            self.called = True
            return [
                {"number": "p1", "name": "中国银行保险POC2025", "issueType": {"name": "项目履约义务"},
                 "project": {"name": "中国银行保险信息技术管理有限公司POC", "uuid": "up"},
                 "status": {"name": "未开始"}},
                {"number": "p2", "name": "【交付】奇安信-XSZS", "issueType": {"name": "项目履约义务"},
                 "project": {"name": "服务分包合同", "uuid": "u2"},
                 "status": {"name": "交付邮件已归档"}},
                {"number": "p3", "name": "【部署】正常", "issueType": {"name": "项目履约义务"},
                 "project": {"name": "正常项目", "uuid": "u3"},
                 "status": {"name": "验收文件已归档"}},
            ]
    fs = FakeSearch()
    lineage.ones_client.search_obligations = fs.search_obligations

    # project_tasks：u2 已交付无验收；u3 已验收；up POC
    def _tasks(uuid):
        if uuid == "u2":
            return [_ob_task("p2", "【交付】奇安信", "交付邮件已归档", "服务分包合同", "u2")]
        if uuid == "u3":
            return [_ob_task("p3", "【部署】", "验收文件已归档", "正常项目", "u3")]
        return []
    lineage.ones_client.project_tasks = _tasks
    lineage.ones_client.code_of = lambda n: "SSXM-X" if "服务分包" in n else "SSXM-Y" if "正常" in n else "SSXM-P"
    lineage.ones_client.license_period = lambda t: ("", "")

    result = LineageResult(nature=lineage.NATURE_TERMINATION, verdict="未知")
    result.related_projects = [{"code": "SSXM-2024-1225-4144"}]
    cross_agent_check(result, "中国银行保险信息技术管理有限公司")
    kinds = [f.kind for f in result.findings]
    assert "cross_agent" in kinds          # 已交付未验收 → 关注
    assert not any("POC" in f.message for f in result.findings)  # POC 被排除
    assert not any("正常项目" in f.message for f in result.findings)  # 已验收不报


# ---------------------------------------------------------------
# 续约漏填原合同号 → 客户名反查候选原项目（fallback，不触网）
# ---------------------------------------------------------------
from services.oa.enhance.oa_form import OrderForm  # noqa: E402
from services.oa.enhance import ones_obigation  # noqa: E402


def _ob_task_full(num, name, status, pname, puuid, itype="项目履约义务"):
    return {"number": num, "name": name, "issueType": {"name": itype},
            "status": {"name": status}, "project": {"name": pname, "uuid": puuid}}


def test_renewal_missing_contract_no_name_fallback(monkeypatch):
    """续约单据漏填原合同号：客户名反查命中候选原项目 + 回收 XSZS + 空档 1 天。"""
    pname = "【SSXM-2025-1203-3712】智马达汽车加固合同"
    tasks = [_ob_task_full("340650",
        "【子验收任务】精灵汽车-【smart加固】（合同编号:XSZS2511190934)",
        "验收文件已归档", pname, "u1")]
    monkeypatch.setattr(ones_obigation, "locate_projects_by_name",
                        lambda eu, c="": tasks)
    monkeypatch.setattr(lineage.ones_client, "project_tasks", lambda u: tasks)
    monkeypatch.setattr(lineage.ones_client, "license_period",
                        lambda t: ("2025-12-09 ~ 2026-11-30", "340641"))
    # v1.8：项目级通道（本例仅验证任务级路径）+ project_status
    monkeypatch.setattr(lineage.ones_client, "search_projects", lambda kw: [])
    monkeypatch.setattr(lineage.ones_client, "project_status", lambda u: "已完成")

    form = OrderForm(request_id="890495", end_user="智马达汽车有限公司",
                     contract_party_a="智马达汽车有限公司",
                     contract_name="智马达加固合同")
    body = "老客户续约\n服务开始日期\n2026-12-02\n服务结束日期\n2027-12-01"
    r = check_lineage(body_text=body, form=form)
    assert r.nature == lineage.NATURE_RENEWAL
    assert r.original_contract_no == ""           # 单据确实没填
    codes = [p["code"] for p in r.related_projects]
    assert "SSXM-2025-1203-3712" in codes
    fb = [f for f in r.findings if f.kind == "renewal_origin_name_fallback"]
    assert fb and fb[0].level == "关注"
    assert "XSZS2511190934" in fb[0].message
    assert "1 天" in fb[0].message
    assert "人工确认" in fb[0].message
    assert r.verdict in ("关注", "异常")


def test_renewal_fallback_excludes_poc(monkeypatch):
    """名称反查只召回到 POC 占位项目 → 视为无候选，回落人工。"""
    pname = "【SSXM-2023-0714-1437】智马达汽车有限公司POC2023"
    tasks = [_ob_task_full("1", "license", "未开始", pname, "up")]
    monkeypatch.setattr(ones_obigation, "locate_projects_by_name",
                        lambda eu, c="": tasks)
    monkeypatch.setattr(lineage.ones_client, "project_tasks", lambda u: tasks)
    monkeypatch.setattr(lineage.ones_client, "license_period",
                        lambda t: ("2023-07-01 ~ 2024-06-30", "1"))
    # v1.8：项目级通道无命中（POC 占位仍应被锚点入候选前排除）
    monkeypatch.setattr(lineage.ones_client, "search_projects", lambda kw: [])
    monkeypatch.setattr(lineage.ones_client, "project_status", lambda u: "已完成")
    form = OrderForm(request_id="x", end_user="智马达汽车有限公司",
                     contract_name="智马达加固合同")
    body = "老客户续约\n服务开始日期\n2026-12-02"
    r = check_lineage(body_text=body, form=form)
    assert not any(f.kind == "renewal_origin_name_fallback" for f in r.findings)
    assert any(f.kind == "original_contract_missing" for f in r.findings)
    assert r.verdict == "未知"


def test_renewal_fallback_no_hit_manual(monkeypatch):
    """名称反查零命中 → 回落人工（不伪造原合同）。"""
    monkeypatch.setattr(ones_obigation, "locate_projects_by_name",
                        lambda eu, c="": [])
    monkeypatch.setattr(lineage.ones_client, "search_projects", lambda kw: [])
    form = OrderForm(request_id="x", end_user="某客户有限公司",
                     contract_name="某客户加固合同")
    r = check_lineage(body_text="老客户续约\n服务开始日期\n2026-12-02", form=form)
    assert any(f.kind == "original_contract_missing" for f in r.findings)
    assert r.verdict == "未知"


# ======================================================================
# v1.16 G2：产品行级续约/增购 diff（2026-12-14 人工金标准 892521）
# ======================================================================
from services.oa.enhance.oa_form import OrderForm, OrderItem  # noqa: E402
from services.oa.enhance import product_family  # noqa: E402


def _ob(num, name, desc=""):
    return {"number": num, "name": name, "descriptionText": desc,
            "issueType": {"name": "项目履约义务"},
            "status": {"name": "已完成"}, "owner": {"name": "管理员"}}


def _rowdiff_form():
    f = OrderForm()
    f.end_user = "北京市地铁运营有限公司技术创新研究院分公司"
    f.contract_party_a = "北京鑫睿泰格科技有限公司"
    f.contract_name = "北京地铁创新研究院APP项目2027公有云软件授权许可使用合同"
    f.items = [
        OrderItem(product_code="SP-AAP-7.0-SAPLV-PLUS",
                  product_name="Android应用加固软件V7.0"),
        OrderItem(product_code="SP-H5AP-3.3-SAPLV",
                  product_name="H5应用加固软件V3.3"),
    ]
    return f


def test_v116_rowdiff_892521_android_renew_h5_addon(fake_ones):
    """金标准：原 4140 仅 Android 义务 → Android 续约、H5 增购，关注级 finding。"""
    orig = {
        "code": "SSXM-2025-1231-4140",
        "name": "【SSXM-2025-1231-4140】北京地铁创新研究院APP项目公有云软件授权许可使用合同",
        "uuid": "u4140", "license_period": "", "license_evidence": "",
        "tasks": [
            _ob(346789, "【维保】Android应用加固软件V7.0-软件年付费许可增强版-1APP-1年"),
            _ob(346181, "【部署】Android应用加固软件V7.0-软件年付费许可增强版-1APP-1年"),
            _ob(368866, "【子验收】软件授权许可使用合同（合同编号：XSZS2512301169）"),
        ],
    }
    fake_ones([orig])
    body = "老客户续约，原合同 XSZS2512301169\n服务开始日期\n2027-05-01\n服务结束日期\n2028-04-30"
    r = check_lineage(body_text=body, form=_rowdiff_form())
    diffs = [f for f in r.findings if f.kind == "renewal_row_diff"]
    assert len(diffs) == 1
    msg = diffs[0].message
    assert diffs[0].level == "关注"
    assert "H5应用加固软件V3.3" in msg and "增购" in msg
    assert "Android应用加固软件V7.0" in msg and "续约" in msg


def test_v116_rowdiff_pure_android_renew_no_finding(fake_ones):
    """892523 型：本单仅 Android，原项目有 Android → 不出 renewal_row_diff。"""
    orig = {
        "code": "SSXM-2025-1224-4014",
        "name": "【SSXM-2025-1224-4014】2026年picopicoAPP安全加固项目公有云软件授权许可使用合同",
        "uuid": "u4014",
        "license_period": "2026-01-01 ~ 2026-12-31", "license_evidence": "344070",
        "tasks": [
            _ob(344070, "【云端】北京青牛出关科技有限公司-应用加固-license授权延期",
                "时间：2026年1月1日-2026年12月31日"),
            _ob(344062, "【部署】Android应用加固软件V7.0-公有云增强版-1APP-1年"),
        ],
    }
    fake_ones([orig])
    f = OrderForm()
    f.items = [OrderItem(product_code="SP-AAP-7.0-PC-PLUS",
                         product_name="Android应用加固软件V7.0")]
    body = "老客户续约，原合同 XSZS2512221095\n服务开始日期\n2027-01-01\n服务结束日期\n2027-12-31"
    r = check_lineage(body_text=body, form=f)
    assert not [x for x in r.findings if x.kind == "renewal_row_diff"]
    assert not [x for x in r.findings if x.kind == "renewal_row_diff_unknown"]


def test_v116_rowdiff_harmony_renew(fake_ones):
    """892526 型：鸿蒙NEXT，原 3490 有同族部署义务 → 续约，不出增购 finding。"""
    orig = {
        "code": "SSXM-2025-1117-3490",
        "name": "【SSXM-2025-1117-3490】国海证券-鸿蒙加固项目-2025",
        "uuid": "u3490", "license_period": "", "license_evidence": "",
        "tasks": [
            _ob(335517, "【部署】公有云软件-鸿蒙NEXT应用加固软件V2.0"),
        ],
    }
    fake_ones([orig])
    f = OrderForm()
    f.items = [OrderItem(product_code="SP-NEXTAP-2.0-PC",
                         product_name="鸿蒙NEXT应用加固软件V2.0")]
    body = "老客户续约，原合同 XSZS2511100884\n服务开始日期\n2027-03-01\n服务结束日期\n2028-02-28"
    r = check_lineage(body_text=body, form=f)
    assert not [x for x in r.findings if x.kind.startswith("renewal_row_diff")]


def test_v116_rowdiff_orig_tasks_empty_unknown(fake_ones):
    """原项目无任何可识别产品族义务 → unknown 人工 finding，不硬判增购、不抛异常。"""
    orig = {
        "code": "SSXM-2025-0000-0001",
        "name": "【SSXM-2025-0000-0001】某客户合同",
        "uuid": "uX", "license_period": "", "license_evidence": "",
        "tasks": [
            {"number": 1, "name": "客户信息任务",
             "issueType": {"name": "客户信息"}, "status": {"name": "未开始"}},
        ],
    }
    fake_ones([orig])
    f = OrderForm()
    f.items = [OrderItem(product_code="SP-H5AP-3.3-SAPLV",
                         product_name="H5应用加固软件V3.3")]
    body = "老客户续约，原合同 XSZS2500000001\n服务开始日期\n2027-01-01\n服务结束日期\n2027-12-31"
    r = check_lineage(body_text=body, form=f)
    unk = [x for x in r.findings if x.kind == "renewal_row_diff_unknown"]
    assert len(unk) == 1 and unk[0].level == "人工"


def test_v116_rowdiff_disabled(monkeypatch, fake_ones):
    """配置开关 enabled=false → 行级 diff 关闭，行为回退。"""
    product_family.reset_cache()
    cfg = product_family.load_config()
    monkeypatch.setitem(cfg, "enabled", False)
    orig = {
        "code": "SSXM-X", "name": "【SSXM-X】x", "uuid": "uX",
        "license_period": "2026-01-01 ~ 2026-12-31", "license_evidence": "1",
        "tasks": [_ob(1, "【维保】Android应用加固软件V7.0")],
    }
    fake_ones([orig])
    f = OrderForm()
    f.items = [OrderItem(product_code="SP-H5AP-3.3-SAPLV",
                         product_name="H5应用加固软件V3.3")]
    body = "老客户续约，原合同 XSZS2510000001\n服务开始日期\n2027-01-01\n服务结束日期\n2027-12-31"
    r = check_lineage(body_text=body, form=f)
    assert not [x for x in r.findings if x.kind.startswith("renewal_row_diff")]
    product_family.reset_cache()


# ======================================================================
# v1.17 G3：代理商提前实施项目的任务级最终用户强锚点补召回（892526→3238）
# ======================================================================
def _adv_proj_task(num, name, pname, puuid):
    return {"number": num, "name": name, "project": {"name": pname, "uuid": puuid}}


def test_v117_task_anchor_recalls_agent_advance_project(monkeypatch):
    """项目名挂代理商（无最终用户锚点），但任务名含最终用户全称 → 任务级补召回。"""
    pname = "【SSXM-2026-1130-3238】广西塔易信息技术有限公司-鸿蒙next-提前实施2026-11-24"
    tasks = [_adv_proj_task(
        "401544", "【云端】国海证券股份有限公司-鸿蒙next应用加固-license授权", pname, "u3238")]
    monkeypatch.setattr(ones_obigation, "locate_projects_by_name",
                        lambda eu, c="": tasks)
    monkeypatch.setattr(lineage.ones_client, "project_tasks", lambda u: tasks)
    monkeypatch.setattr(lineage.ones_client, "license_period",
                        lambda t: ("2026-11-30 ~ 2027-02-28", "401544"))
    monkeypatch.setattr(lineage.ones_client, "project_status", lambda u: "进行中")
    monkeypatch.setattr(lineage.ones_client, "search_projects", lambda kw: [])

    cands = lineage._candidate_projects_by_name(
        "国海证券股份有限公司", "广西塔易信息技术有限公司", "国海证券鸿蒙加固项目-2026")
    codes = [c["code"] for c in cands]
    assert "SSXM-2026-1130-3238" in codes
    hit = [c for c in cands if c["code"] == "SSXM-2026-1130-3238"][0]
    assert hit["is_advance"] is True
    assert hit["license_period"] == "2026-11-30 ~ 2027-02-28"


def test_v117_short_anchor_only_not_recalled(monkeypatch):
    """项目名无锚点、任务名仅含 2 字短词（不含全称/前4字）→ 不放宽，排除（防跨客户）。"""
    pname = "【SSXM-2026-1130-3238】广西塔易信息技术有限公司-提前实施"
    tasks = [_adv_proj_task("1", "某仅有短词国海的任务", pname, "u3238")]
    monkeypatch.setattr(ones_obigation, "locate_projects_by_name",
                        lambda eu, c="": tasks)
    monkeypatch.setattr(lineage.ones_client, "project_tasks", lambda u: tasks)
    monkeypatch.setattr(lineage.ones_client, "license_period",
                        lambda t: ("2026-11-30 ~ 2027-02-28", "1"))
    monkeypatch.setattr(lineage.ones_client, "project_status", lambda u: "进行中")
    monkeypatch.setattr(lineage.ones_client, "search_projects", lambda kw: [])

    cands = lineage._candidate_projects_by_name(
        "国海证券股份有限公司", "", "国海鸿蒙加固项目")
    assert "SSXM-2026-1130-3238" not in [c["code"] for c in cands]


def test_v117_project_level_channel_still_requires_proj_anchor(monkeypatch):
    """通道 B（项目级，无任务证据）项目名无锚点 → 仍排除；只有任务级通道放宽。"""
    pname = "【SSXM-2026-1130-3238】广西塔易信息技术有限公司-提前实施"
    # 通道 A 零召回
    monkeypatch.setattr(ones_obigation, "locate_projects_by_name",
                        lambda eu, c="": [])
    # 通道 B 却返回该代理商项目（短词 search_projects 的误召回）
    monkeypatch.setattr(lineage.ones_client, "search_projects",
                        lambda kw: [{"name": pname, "uuid": "u3238"}] if kw == "国海证券" else [])
    monkeypatch.setattr(lineage.ones_client, "project_tasks", lambda u: [])
    monkeypatch.setattr(lineage.ones_client, "license_period", lambda t: ("", ""))
    monkeypatch.setattr(lineage.ones_client, "project_status", lambda u: "进行中")

    cands = lineage._candidate_projects_by_name(
        "国海证券股份有限公司", "", "国海鸿蒙加固项目")
    assert "SSXM-2026-1130-3238" not in [c["code"] for c in cands]


def test_v117_adv_retroactive_check_hits_task_anchor_3238(monkeypatch):
    """无条件追认路径（合同号已填）经任务级强锚点补召回归属代理商的进行中提前实施项目。"""
    pname = "【SSXM-2026-1130-3238】广西塔易信息技术有限公司-鸿蒙next-提前实施2026-11-24"
    tasks = [_adv_proj_task(
        "401544", "【云端】国海证券股份有限公司-鸿蒙next应用加固-license授权", pname, "u3238")]
    # 通道 1（项目级 probes）搜不到 3238（项目名挂代理商）
    monkeypatch.setattr(lineage.ones_client, "search_projects", lambda kw: [])
    monkeypatch.setattr(ones_obigation, "locate_projects_by_name",
                        lambda eu, c="": tasks)
    monkeypatch.setattr(lineage.ones_client, "project_status", lambda u: "进行中")
    monkeypatch.setattr(lineage.ones_client, "project_tasks", lambda u: tasks)
    monkeypatch.setattr(lineage.ones_client, "license_period",
                        lambda t: ("2026-11-30 ~ 2027-02-28", "401544"))

    r = LineageResult(queried_at="")
    hit = lineage._adv_retroactive_check(
        r, end_user="国海证券股份有限公司",
        customer="广西塔易信息技术有限公司",
        contract_name="国海证券鸿蒙加固项目-2026")
    assert hit is True
    adv = [f for f in r.findings if f.kind == "adv_retroactive"]
    assert adv and "SSXM-2026-1130-3238" in adv[0].message
    assert "2026-11-30 ~ 2027-02-28" in adv[0].message


def test_v117_adv_retroactive_probes_channel_preserved(monkeypatch):
    """回归 890717：合同名实体词 probes 经项目级 search_projects 命中提前实施，通道1保留。"""
    pname = "【SSXM-2026-0909-2397】安徽深呈移动应用加固项目-提前实施"
    def fake_search(kw):
        return [{"name": pname, "uuid": "u2397"}] if kw == "安徽深呈" else []
    monkeypatch.setattr(lineage.ones_client, "search_projects", fake_search)
    monkeypatch.setattr(ones_obigation, "locate_projects_by_name",
                        lambda eu, c="": [])  # 任务级通道零召回
    monkeypatch.setattr(lineage.ones_client, "project_status", lambda u: "进行中")
    monkeypatch.setattr(lineage.ones_client, "project_tasks", lambda u: [])
    monkeypatch.setattr(lineage.ones_client, "license_period", lambda t: ("", ""))

    r = LineageResult(queried_at="")
    hit = lineage._adv_retroactive_check(
        r, end_user="大汉软件股份有限公司", customer="",
        contract_name="【安徽深呈移动应用加固项目】技术服务合同")
    assert hit is True
    adv = [f for f in r.findings if f.kind == "adv_retroactive"]
    assert adv and "SSXM-2026-0909-2397" in adv[0].message
