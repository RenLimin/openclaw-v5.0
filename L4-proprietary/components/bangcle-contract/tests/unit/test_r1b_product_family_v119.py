"""v1.19 G7：R1b 历史交付按产品族关联度分级（892523 iOS/风险评估噪音降级）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.oa.enhance.history_delivery import check_history_delivery
from services.oa.enhance.ones_obigation import (
    ObligationRecord, ProjectObligations)


def _mk_proj(code, name, records):
    return ProjectObligations(
        project_code=code, project_name=name,
        project_status="已完成", records=records)


def _rec(code, task_name, status="实施未开始"):
    return ObligationRecord(
        project_code=code, project_name="x", project_status="已完成",
        task_number="1", task_name=task_name, status=status)


def _run(monkeypatch, projects, codes=(), names=()):
    import services.oa.enhance.history_delivery as hd
    monkeypatch.setattr(hd, "locate_projects_by_name",
                        lambda eu, c="": [{"number": "1"}])
    monkeypatch.setattr(hd, "_projects_from_tasks",
                        lambda tasks: projects)
    return check_history_delivery(
        contract_no="", end_user="测试客户有限公司", customer="",
        product_codes=codes, product_names=names)


def test_v119_hetero_family_downgraded_to_attention(monkeypatch):
    """892523 形态：本单 Android，历史 iOS/风险评估 → 异族降为提示。"""
    projs = [
        _mk_proj("SSXM-2026-0202-0314", "iOS加固", [
            _rec("SSXM-2026-0202-0314", "iOS应用加固-公有云软件-iOS应用加固软件V4.0")]),
        _mk_proj("SSXM-2024-1218-4029", "风险评估", [
            _rec("SSXM-2024-1218-4029", "风险评估服务-扩展服务-监管符合性评估服务")]),
    ]
    r = _run(monkeypatch, projs, codes=["SP-AAP-7.0-PC-PLUS"], names=["Android应用加固软件V7.0"])
    levels = {i.level for i in r.issues}
    # iOS（可归族且异族）→ 降提示；风险评估（归不到族）→ 保持关注+待确认标注
    assert "提示" in levels and "关注" in levels
    assert r.verdict == "关注"
    ios = [i for i in r.issues if "iOS" in i.detail][0]
    assert ios.level == "提示" and "与本单产品族" in ios.detail
    risk = [i for i in r.issues if "风险评估" in i.detail][0]
    assert risk.level == "关注" and "无法归族" in risk.detail


def test_v119_same_family_keeps_attention(monkeypatch):
    """892520 形态：本单 Android，历史 Android → 保持关注。"""
    projs = [
        _mk_proj("SSXM-2024-1106-3427", "Android加固", [
            _rec("SSXM-2024-1106-3427", "Android应用加固-公有云软件-Android应用加固软件V7.0",
                 status="义务已拆分")]),
    ]
    r = _run(monkeypatch, projs, codes=["SP-AAP-7.0-PC-PLUS"], names=["Android应用加固软件V7.0"])
    assert {i.level for i in r.issues} == {"关注"}
    assert r.verdict == "关注"


def test_v119_no_family_keeps_level_with_note(monkeypatch):
    """归不到族（如记录类任务）→ 保持原级 + 待确认标注。"""
    projs = [
        _mk_proj("SSXM-2024-1106-3427", "Android加固", [
            _rec("SSXM-2024-1106-3427", "合同信息任务（无产品族可归）", status="义务已拆分")]),
    ]
    r = _run(monkeypatch, projs, codes=["SP-AAP-7.0-PC-PLUS"], names=["Android应用加固软件V7.0"])
    assert {i.level for i in r.issues} == {"关注"}
    assert "无法归族" in r.issues[0].detail


def test_v119_no_product_codes_no_downgrade(monkeypatch):
    """未传产品编码/名称（老调用方）→ 不分级，行为与旧版一致。"""
    projs = [
        _mk_proj("SSXM-2026-0202-0314", "iOS加固", [
            _rec("SSXM-2026-0202-0314", "iOS应用加固-公有云软件-iOS应用加固软件V4.0")]),
    ]
    r = _run(monkeypatch, projs)
    assert {i.level for i in r.issues} == {"关注"}
    assert r.verdict == "关注"
    assert "与本单产品族" not in r.issues[0].detail
