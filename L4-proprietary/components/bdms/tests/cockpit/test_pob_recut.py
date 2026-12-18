"""POB 九级态按当天 cutoff 重算（修复驾驶舱截止日冻结）。

场景：周报明细只到 10-23，日期推进到 12-18 时，同一份明细中 AF/AK/K 落在
区间内的履约项应被推进为逾期态；明细本身不变。重算须幂等、拒绝回退。
"""
from __future__ import annotations

from datetime import date

import pytest

from bdms.core.db import get_connection
from bdms.modules.cockpit import snapshot as snap


@pytest.fixture()
def conn(tmp_path):
    c = get_connection(tmp_path / "recut_test.sqlite")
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


def _seed(conn, src: date, rows):
    bid = snap.create_batch(
        conn, source_kind="ones_weekly", cutoff_date=src.isoformat(),
        source_file="weekly.csv", file_sha256="h0", period_label="20261023-ones")
    n = snap.write_snapshot(conn, batch_id=bid, cutoff=src, rows=rows)
    conn.commit()
    return n


def test_recut_advances_overdue_without_changing_detail(conn):
    src = date(2026, 10, 23)
    tgt = date(2026, 12, 18)
    rows = [
        # 交付段：AF=11-30 在 10-23 时未逾期(1)，到 12-18 应交未交(2)
        _row("P1", "实施进行中", af="2026-11-30"),
        # 验收段：AK=12-05 同理 4→5
        _row("P2", "交付邮件已归档", ak="2026-12-05"),
        # 已结项(9) 与 cutoff 无关，保持
        _row("P3", "验收文件已归档", kd="2026-09-01", archived=True),
    ]
    assert _seed(conn, src, rows) == 3
    before = snap.state_distribution(conn, src.isoformat())
    assert before.get(1) == 1 and before.get(4) == 1 and before.get(9) == 1

    r = snap.recompute_pob_snapshot(conn, target_cutoff=tgt.isoformat())
    assert r["cutoff"] == tgt.isoformat()
    assert r["source_cutoff"] == src.isoformat()
    assert r["rows"] == 3 and r["batch_created"] is True
    after = snap.state_distribution(conn, tgt.isoformat())
    assert after.get(2) == 1 and after.get(5) == 1 and after.get(9) == 1
    # 旧分区原样保留
    assert snap.state_distribution(conn, src.isoformat()) == before
    # MAX cutoff 已推进（驾驶舱 latest_cutoff 据此取值）
    mx = conn.execute(
        "SELECT MAX(cutoff_date) m FROM cockpit_pob_state_snapshot").fetchone()["m"]
    assert mx == tgt.isoformat()


def test_recut_is_idempotent_same_target(conn):
    src = date(2026, 10, 23)
    tgt = date(2026, 12, 18)
    _seed(conn, src, [_row("P1", "实施进行中", af="2026-11-30")])
    r1 = snap.recompute_pob_snapshot(conn, target_cutoff=tgt.isoformat())
    r2 = snap.recompute_pob_snapshot(conn, target_cutoff=tgt.isoformat())
    assert r2["batch_created"] is False
    assert r2["batch_id"] == r1["batch_id"]
    cnt = conn.execute(
        "SELECT COUNT(*) c FROM cockpit_pob_state_snapshot "
        "WHERE cutoff_date=? AND bi_pob_id='P1'", (tgt.isoformat(),)).fetchone()["c"]
    assert cnt == 1


def test_recut_rejects_backward_cutoff(conn):
    src = date(2026, 10, 23)
    _seed(conn, src, [_row("P1", "实施进行中", af="2026-10-01")])
    with pytest.raises(ValueError, match="早于源分区"):
        snap.recompute_pob_snapshot(conn, target_cutoff="2026-01-01")


def test_recut_empty_source_raises(conn):
    with pytest.raises(ValueError, match="尚无 POB 快照"):
        snap.recompute_pob_snapshot(conn, target_cutoff="2026-12-18")
