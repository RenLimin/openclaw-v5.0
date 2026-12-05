"""AC4：状态快照幂等 + 跨周期流转/停留时长。"""
from __future__ import annotations

from datetime import date

import pytest

from bdms.core.db import get_connection
from bdms.modules.cockpit import snapshot as snap


@pytest.fixture()
def conn(tmp_path):
    db = tmp_path / "cockpit_test.sqlite"
    c = get_connection(db)
    snap.ensure_schema(c)
    yield c
    c.close()


def _row(bi, ab, af="", ak="", kd="", ac="", archived=False):
    return {
        "bi_pob_id": bi, "pob_title": f"POB-{bi}", "dept": "项目管理部",
        "owner": "张三", "project_status": "已归档" if archived else "",
        "lifecycle_ab": ab, "exception_ac": ac,
        "plan_delivery": af, "plan_accept": ak, "baseline_close": kd,
    }


def _batch(conn, cutoff):
    return snap.create_batch(conn, source_kind="ones_weekly",
                             cutoff_date=cutoff.isoformat(),
                             source_file="x.csv", file_sha256=f"h{cutoff}")


def test_idempotent_upsert_same_cutoff(conn):
    cutoff = date(2026, 6, 30)
    bid = _batch(conn, cutoff)
    rows = [_row("P1", "实施进行中", af="2026-06-25")]  # 应交未交(2)
    n1 = snap.write_snapshot(conn, batch_id=bid, cutoff=cutoff, rows=rows)
    conn.commit()
    assert n1 == 1
    # 同截止日重导（幂等：不产生重复行）
    n2 = snap.write_snapshot(conn, batch_id=bid, cutoff=cutoff, rows=rows)
    conn.commit()
    assert n2 == 1
    cnt = conn.execute(
        "SELECT COUNT(*) c FROM cockpit_pob_state_snapshot WHERE bi_pob_id='P1'"
    ).fetchone()["c"]
    assert cnt == 1
    dist = snap.state_distribution(conn, cutoff.isoformat())
    assert dist.get(2) == 1


def test_transition_worsen_recover_and_dwell(conn):
    # 6/30 正常交付(1) → 7/31 应交未交(2) → 8/31 仍 2（停留2期）→ 9/30 恢复(1)
    cuts = [
        (date(2026, 6, 30), _row("P9", "实施进行中", af="2026-07-10")),  # 1
        (date(2026, 7, 31), _row("P9", "实施进行中", af="2026-07-10")),  # 2
        (date(2026, 8, 31), _row("P9", "实施进行中", af="2026-07-10")),  # 2
        (date(2026, 9, 30), _row("P9", "实施已完成", af="2026-10-10")),  # 1 未到期
    ]
    for cutoff, row in cuts:
        bid = _batch(conn, cutoff)
        snap.write_snapshot(conn, batch_id=bid, cutoff=cutoff, rows=[row])
    conn.commit()
    tl = snap.transitions(conn, "P9")
    assert [t["state_code"] for t in tl] == [1, 2, 2, 1]
    assert [t["direction"] for t in tl[1:]] == ["worsen", "stable", "recover"]
    # 截止 8/31 仍卡状态2，连续停留 2 期
    dwell = snap.risk_dwell(conn, date(2026, 8, 31).isoformat())
    hit = [d for d in dwell if d["bi_pob_id"] == "P9"]
    assert len(hit) == 1 and hit[0]["dwell_periods"] == 2
    # 9/30 恢复后不再出现在风险停留
    assert not [d for d in snap.risk_dwell(conn, date(2026, 9, 30).isoformat())
                if d["bi_pob_id"] == "P9"]
