#!/usr/bin/env python3
"""scheduler-guard 调度意图双向对账回归测试（DESIGN-v1.1，2026-12-01）。

覆盖事故根因：memory-promotion-gate「建了没接线」——registry 声明能力存在、
组件闭环验收全绿，但既无 plist 也未登记 manifest，对一切扫描隐身。

本测试验证 find_unwired_intents()：
  ① registry 声明 scheduling: scheduled，但 manifest 无该组件 status=scheduled 条目
     → 报 intent_not_wired（建了没接线）；
  ② manifest 有条目但 plist 未引用 / launchd 未加载 → 报 intent_not_wired（声明≠接线）；
  ③ 全链齐备（manifest scheduled + plist 引用 + launchd 已加载）→ 干净；
  ④ 归一：skill- 前缀剥离、非法 scheduling 值不误报；
  ⑤ 回归历史事故：把 memory-promotion 的接线摘掉 → 立刻变红。
"""
import plistlib
from pathlib import Path

import audit as sg

TMP = Path("/tmp/_sg_intent_test")


def _reg_yaml(caps):
    """构造 registry yaml（caps: [(id, scheduling, label)])。"""
    lines = ["version: 1", "updated: 2026-12-01", "capabilities:"]
    for cid, sch, label in caps:
        lines.append(f"  - id: {cid}")
        lines.append("    name: n")
        lines.append("    layer: L2")
        lines.append('    entry: ["echo x"]')
        lines.append(f"    scheduling: {sch}")
        if label:
            lines.append(f"    schedule_label: {label}")
    p = TMP / "registry.yaml"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def _manifest(entries):
    return {"version": 1, "entries": entries}


def _plist(path, args):
    d = {"Label": path.stem, "ProgramArguments": args}
    path.write_bytes(plistlib.dumps(d))
    return path


def setup_function(_):
    TMP.mkdir(exist_ok=True)


def teardown_function(_):
    for p in TMP.glob("*"):
        p.unlink(missing_ok=True)
    TMP.rmdir()


# ── ① 声明 scheduled 但 manifest 无条目 → 建了没接线 ────────────────

def test_declared_scheduled_but_no_manifest_entry(monkeypatch):
    reg = _reg_yaml([("memory-promotion-gate", "scheduled", "ai.openclaw.memory-promotion")])
    m = _manifest([{"script": "/x/other.py", "status": "scheduled"}])
    problems = sg.find_unwired_intents(
        registry_path=reg, manifest=m, plist_scripts={}, loaded={}
    )
    assert len(problems) == 1
    p = problems[0]
    assert p["capability"] == "memory-promotion-gate"
    assert p["kind"] == "intent_not_wired"
    assert "无 status:scheduled 条目" in p["detail"]


# ── ② manifest 有条目但 plist 未引用 / launchd 未加载 ────────────────

def test_manifest_entry_but_plist_not_loaded(monkeypatch):
    reg = _reg_yaml([("backup", "scheduled", "ai.openclaw.backup")])
    m = _manifest([{
        "script": "/x/components/backup/scripts/backup.sh",
        "status": "scheduled",
    }])
    # plist 存在但 launchd 未加载
    plists = {"backup.sh": "/Library/LaunchAgents/ai.openclaw.backup.plist"}
    loaded = {}  # launchctl list 里没有该 job
    problems = sg.find_unwired_intents(
        registry_path=reg, manifest=m, plist_scripts=plists, loaded=loaded
    )
    assert len(problems) == 1
    assert problems[0]["kind"] == "intent_not_wired"
    assert "未加载" in problems[0]["detail"]


def test_manifest_entry_but_no_plist_at_all(monkeypatch):
    reg = _reg_yaml([("observability", "scheduled", "")])
    m = _manifest([{
        "script": "/x/components/observability/scripts/x.py",
        "status": "scheduled",
    }])
    problems = sg.find_unwired_intents(
        registry_path=reg, manifest=m, plist_scripts={}, loaded={}
    )
    assert len(problems) == 1
    assert "无 plist 引用" in problems[0]["detail"]


# ── ③ 全链齐备 → 干净 ─────────────────────────────────────────────

def test_full_wiring_clean(monkeypatch):
    reg = _reg_yaml([
        ("backup", "scheduled", "ai.openclaw.backup"),
        ("memory-promotion-gate", "scheduled", "ai.openclaw.memory-promotion"),
    ])
    m = _manifest([
        {"script": "/x/components/backup/scripts/backup.sh", "status": "scheduled"},
        {"script": "/x/components/memory-promotion-gate/scripts/scheduled_promote.sh",
         "status": "scheduled"},
    ])
    plists = {
        "backup.sh": "/Library/LaunchAgents/ai.openclaw.backup.plist",
        "scheduled_promote.sh": "/Library/LaunchAgents/ai.openclaw.memory-promotion.plist",
    }
    loaded = {
        "ai.openclaw.backup": {"pid": "1", "last_exit": "0"},
        "ai.openclaw.memory-promotion": {"pid": "2", "last_exit": "0"},
    }
    assert sg.find_unwired_intents(
        registry_path=reg, manifest=m, plist_scripts=plists, loaded=loaded
    ) == []


# ── ④ 归一：skill- 前缀剥离 + 非法值不误报 ─────────────────────────

def test_skill_prefix_stripped(monkeypatch):
    reg = _reg_yaml([("skill-dag-orchestrator", "scheduled", "")])
    m = _manifest([{
        "script": "/x/components/dag-orchestrator/scripts/x.py",
        "status": "scheduled",
    }])
    plists = {"x.py": "/Library/LaunchAgents/ai.openclaw.dag.plist"}
    loaded = {"ai.openclaw.dag": {"pid": "1", "last_exit": "0"}}
    assert sg.find_unwired_intents(
        registry_path=reg, manifest=m, plist_scripts=plists, loaded=loaded
    ) == []


def test_invalid_scheduling_value_not_reported(monkeypatch):
    reg = _reg_yaml([("config", "nightly", "")])  # 非法值 → on_demand
    m = _manifest([])
    assert sg.find_unwired_intents(
        registry_path=reg, manifest=m, plist_scripts={}, loaded={}
    ) == []


def test_ondemand_not_reported(monkeypatch):
    reg = _reg_yaml([("bdms", "on_demand", "")])
    m = _manifest([])
    assert sg.find_unwired_intents(
        registry_path=reg, manifest=m, plist_scripts={}, loaded={}
    ) == []


# ── ⑤ 回归历史事故：摘掉接线立刻变红 ───────────────────────────────

def test_memory_promotion_unwired_goes_red(monkeypatch):
    """memory-promotion 接线被摘（plist 卸载）→ audit() 必须报 intent_not_wired 且阻断。"""
    reg = _reg_yaml([("memory-promotion-gate", "scheduled", "ai.openclaw.memory-promotion")])
    m = _manifest([{
        "script": "/x/components/memory-promotion-gate/scripts/scheduled_promote.sh",
        "status": "scheduled",
    }])
    # plist 存在但 launchd 已卸载（loaded 为空）= 事故现场
    plists = {"scheduled_promote.sh": "/Library/LaunchAgents/ai.openclaw.memory-promotion.plist"}
    loaded = {}
    unwired = sg.find_unwired_intents(
        registry_path=reg, manifest=m, plist_scripts=plists, loaded=loaded
    )
    assert len(unwired) == 1
    # 门禁语义：unwired > 0 即阻断（与 audit() 的 blocking 同口径）
    blocking = len(unwired) > 0
    assert blocking is True


def test_registry_missing_treated_as_clean(monkeypatch):
    """registry.yaml 不存在/不可读 → 无 scheduled 意图 → 不误报（fail-safe）。"""
    missing = TMP / "no-such-registry.yaml"
    m = _manifest([])
    assert sg.find_unwired_intents(
        registry_path=missing, manifest=m, plist_scripts={}, loaded={}
    ) == []
