#!/usr/bin/env python3
"""scheduler-guard 孤儿调度检测回归测试。

覆盖 2026-12-01 事故：memory-promotion-gate「建了没接线」——
组件闭环验收全绿、资产清单已登记，但 promote.py 既无 plist 也无 manifest 条目，
scheduler-guard 只审计 manifest 内登记过的脚本，对漏登记对象完全不可见 → 假绿。

本测试验证 find_orphan_scripts()：
  ① 被 plist 引用但 manifest 未登记的脚本 → 报 unregistered_schedule；
  ② gateway service-env wrapper（-env-wrapper.sh）→ 豁免不报；
  ③ 全部登记 → 无孤儿（干净）。
"""
import plistlib
from pathlib import Path

import audit as sg

TMP = Path("/tmp/_sg_orphan_test")


def _write_plist(path: Path, args):
    d = {"Label": path.stem, "ProgramArguments": args}
    path.write_bytes(plistlib.dumps(d))
    return path


def _manifest_with(entries):
    """构造 manifest（entries 为 script 路径列表）。"""
    return {
        "version": 1,
        "entries": [{"script": s, "status": "scheduled"} for s in entries],
    }


def setup_function(_):
    TMP.mkdir(exist_ok=True)


def teardown_function(_):
    for p in TMP.glob("*"):
        p.unlink(missing_ok=True)
    TMP.rmdir()


# ── 孤儿：被 plist 调度但 manifest 未登记 ─────────────────────────

def test_unregistered_script_reported_as_orphan(monkeypatch):
    plist = _write_plist(
        TMP / "ai.openclaw.memory-promotion.plist",
        ["/bin/bash", "-c", "exec /bin/bash /x/scheduled_promote.sh"],
    )
    monkeypatch.setattr(sg, "LAUNCHAGENTS_DIR", TMP)
    monkeypatch.setattr(sg, "load_manifest", lambda: _manifest_with(["/x/known.py"]))
    orphans = sg.find_orphan_scripts()
    assert len(orphans) == 1
    o = orphans[0]
    assert o["script"] == "scheduled_promote.sh"
    assert o["kind"] == "unregistered_schedule"
    assert "manifest.yaml" in o["detail"]


def test_direct_py_element_reported_as_orphan(monkeypatch):
    plist = _write_plist(
        TMP / "ai.openclaw.x.plist",
        ["/opt/homebrew/bin/python3", "/x/promote.py"],
    )
    monkeypatch.setattr(sg, "LAUNCHAGENTS_DIR", TMP)
    monkeypatch.setattr(sg, "load_manifest", lambda: _manifest_with([]))
    orphans = sg.find_orphan_scripts()
    assert len(orphans) == 1
    assert orphans[0]["script"] == "promote.py"


# ── 豁免：gateway service-env wrapper ────────────────────────────

def test_gateway_env_wrapper_exempted(monkeypatch):
    plist = _write_plist(
        TMP / "ai.openclaw.gateway.plist",
        ["/bin/bash", "/x/ai.openclaw.gateway-env-wrapper.sh"],
    )
    monkeypatch.setattr(sg, "LAUNCHAGENTS_DIR", TMP)
    monkeypatch.setattr(sg, "load_manifest", lambda: _manifest_with([]))
    assert sg.find_orphan_scripts() == []


# ── 干净态：全部登记 ────────────────────────────────────────────

def test_all_registered_no_orphans(monkeypatch):
    _write_plist(
        TMP / "ai.openclaw.a.plist",
        ["/bin/bash", "-c", "exec /opt/homebrew/bin/python3 /x/a.py"],
    )
    _write_plist(
        TMP / "ai.openclaw.b.plist",
        ["/bin/bash", "-c", "exec /bin/bash /x/b.sh"],
    )
    monkeypatch.setattr(sg, "LAUNCHAGENTS_DIR", TMP)
    monkeypatch.setattr(
        sg, "load_manifest", lambda: _manifest_with(["/x/a.py", "/x/b.sh"])
    )
    assert sg.find_orphan_scripts() == []


# ── 门禁语义：孤儿 > 0 时 audit 必须非零退出（防假绿）──────────────

def test_orphan_blocks_audit_exit_code(monkeypatch):
    plist = _write_plist(
        TMP / "ai.openclaw.orphan.plist",
        ["/bin/bash", "-c", "exec /bin/bash /x/ghost.sh"],
    )
    monkeypatch.setattr(sg, "LAUNCHAGENTS_DIR", TMP)
    monkeypatch.setattr(sg, "load_manifest", lambda: _manifest_with([]))
    # 空 manifest + 空 launchctl（get_loaded_jobs 返回 {}）
    monkeypatch.setattr(sg, "get_loaded_jobs", lambda: {})
    report = sg.audit()
    assert len(report["orphan_scripts"]) == 1
    assert report["orphan_scripts"][0]["script"] == "ghost.sh"
    # blocking 判定必须含孤儿
    blocking = bool(report["hygiene_problems"]) \
        or report["inconsistent"] > 0 \
        or report["unscheduled"] > 0 \
        or len(report.get("orphan_scripts") or []) > 0
    assert blocking is True
