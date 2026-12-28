#!/usr/bin/env python3
"""scheduler-guard 「已加载但上次退出码非 0」巡检回归测试（DESIGN-CHANGE-last-exit-probe-v1.0）。

覆盖事故根因（2026-12-28）：oa-sync 被 launchctl 加载、manifest 登记、intent 对账全绿，
但每日 exit 1——scheduler-guard 只验加载/登记不验退出码，假接线长期不可见。
口径：仅查 status:scheduled 条目；last_exit="-"（未运行过）不报；非 0 一律报。
"""
from pathlib import Path

import audit as sg


def _manifest(entries):
    return {"version": 1, "entries": entries}


# ① scheduled + 已加载 + 非 0 → 报 job_failed
def test_scheduled_loaded_nonzero_exit_reported():
    m = _manifest([{
        "script": "/x/components/oa/scripts/oa_sync_pipeline.sh",
        "plist": "/Users/x/Library/LaunchAgents/ai.openclaw.oa-sync.plist",
        "status": "scheduled",
    }])
    loaded = {"ai.openclaw.oa-sync": {"pid": "-", "last_exit": "1"}}
    problems = sg.find_failed_jobs(manifest=m, loaded=loaded)
    assert len(problems) == 1
    p = problems[0]
    assert p["kind"] == "job_failed"
    assert p["label"] == "ai.openclaw.oa-sync"
    assert p["last_exit"] == "1"
    assert "假接线" in p["detail"]


# ② scheduled + 已加载 + 0 → 干净
def test_scheduled_loaded_zero_exit_clean():
    m = _manifest([{
        "script": "/x/components/oa/scripts/oa_sync_pipeline.sh",
        "plist": "/Users/x/Library/LaunchAgents/ai.openclaw.oa-sync.plist",
        "status": "scheduled",
    }])
    loaded = {"ai.openclaw.oa-sync": {"pid": "5", "last_exit": "0"}}
    assert sg.find_failed_jobs(manifest=m, loaded=loaded) == []


# ③ scheduled + 已加载 + "-"（未运行过）→ 不报（防误报）
def test_never_run_dash_not_reported():
    m = _manifest([{
        "script": "/x/components/oa/scripts/oa_sync_pipeline.sh",
        "plist": "/Users/x/Library/LaunchAgents/ai.openclaw.oa-sync.plist",
        "status": "scheduled",
    }])
    loaded = {"ai.openclaw.oa-sync": {"pid": "-", "last_exit": "-"}}
    assert sg.find_failed_jobs(manifest=m, loaded=loaded) == []


# ④ unscheduled 条目即便有 job 非 0 → 不报（口径只查 scheduled）
def test_unscheduled_entry_not_checked():
    m = _manifest([{
        "script": "/x/components/x/scripts/manual.py",
        "plist": "/Users/x/Library/LaunchAgents/ai.openclaw.x.plist",
        "status": "unscheduled",
    }])
    loaded = {"ai.openclaw.x": {"pid": "-", "last_exit": "78"}}
    assert sg.find_failed_jobs(manifest=m, loaded=loaded) == []


# ⑤ scheduled 但未加载 → 不在本门禁范围（归 intent/一致性检测）
def test_scheduled_not_loaded_not_reported_here():
    m = _manifest([{
        "script": "/x/components/oa/scripts/oa_sync_pipeline.sh",
        "plist": "/Users/x/Library/LaunchAgents/ai.openclaw.oa-sync.plist",
        "status": "scheduled",
    }])
    assert sg.find_failed_jobs(manifest=m, loaded={}) == []


# ⑥ 多个失败项全部捕获
def test_multiple_failed_all_captured():
    m = _manifest([
        {"script": "/x/components/a/scripts/a.sh",
         "plist": "/Users/x/Library/LaunchAgents/ai.openclaw.a.plist", "status": "scheduled"},
        {"script": "/x/components/b/scripts/b.sh",
         "plist": "/Users/x/Library/LaunchAgents/ai.openclaw.b.plist", "status": "scheduled"},
    ])
    loaded = {
        "ai.openclaw.a": {"pid": "-", "last_exit": "1"},
        "ai.openclaw.b": {"pid": "-", "last_exit": "2"},
    }
    probs = sg.find_failed_jobs(manifest=m, loaded=loaded)
    assert {p["label"] for p in probs} == {"ai.openclaw.a", "ai.openclaw.b"}


# ⑦ KeepAlive 常驻 daemon 正在运行（pid 非 "-"）→ 不报（防 SIGTERM=143 误报）
def test_keepalive_running_not_reported():
    m = _manifest([{
        "script": "/x/components/guard/scripts/service_guardian.sh",
        "plist": "/Users/x/Library/LaunchAgents/ai.openclaw.service-guardian-daemon.plist",
        "status": "scheduled",
    }])
    loaded = {"ai.openclaw.service-guardian-daemon": {"pid": "32810", "last_exit": "143"}}
    assert sg.find_failed_jobs(manifest=m, loaded=loaded) == []
