"""受控指标注册表：种子完整性、幂等不覆盖校准、三态、值快照 upsert（D12）。"""
import sqlite3
import pytest
from bdms.modules.cockpit.schema import COCKPIT_SCHEMA
from bdms.modules.cockpit.kpi_registry import (
    KPI_SEED, seed_registry, classify_status, upsert_kpi_value, SEED_VERSION)


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.executescript(COCKPIT_SCHEMA)
    return c


def test_seed_has_15_kpis_and_unique_codes(conn):
    n = seed_registry(conn)
    assert n == 15
    codes = {r[0] for r in conn.execute("SELECT kpi_code FROM cockpit_kpi_registry")}
    assert codes == {f"K{i}" for i in range(1, 16)}
    # 不开放自由 SQL：algorithm_ref 仅函数路径，不含 SELECT/;
    bad = [d.code for d in KPI_SEED if "select " in (d.algorithm_ref or "").lower()
           or ";" in (d.algorithm_ref or "")]
    assert bad == []


def test_seed_idempotent_keeps_manual_tolerance(conn):
    seed_registry(conn)
    # Rex 人工校准 K1 tolerance 0.05→0.08
    conn.execute("UPDATE cockpit_kpi_registry SET tolerance=0.08 WHERE kpi_code='K1'")
    conn.commit()
    seed_registry(conn)                       # 再 seed 不应覆盖
    v = conn.execute("SELECT tolerance FROM cockpit_kpi_registry WHERE kpi_code='K1'").fetchone()[0]
    assert v == 0.08
    # 新行补齐仍 15
    assert conn.execute("SELECT COUNT(*) FROM cockpit_kpi_registry").fetchone()[0] == 15


def test_replace_overwrites_calibration(conn):
    seed_registry(conn)
    conn.execute("UPDATE cockpit_kpi_registry SET tolerance=0.08 WHERE kpi_code='K1'")
    conn.commit()
    seed_registry(conn, replace=True)
    v = conn.execute("SELECT tolerance FROM cockpit_kpi_registry WHERE kpi_code='K1'").fetchone()[0]
    assert v == 0.05


def test_classify_three_state_ge_and_le():
    # ge：K2 目标1.0 容差0.05
    assert classify_status(1.0, 1.0, "ge", 0.05) == "met"
    assert classify_status(0.97, 1.0, "ge", 0.05) == "partial"   # >=0.95
    assert classify_status(0.90, 1.0, "ge", 0.05) == "miss"
    # le：K4 目标0.5 容差0.1
    assert classify_status(0.4, 0.5, "le", 0.1) == "met"
    assert classify_status(0.55, 0.5, "le", 0.1) == "partial"   # <=0.6
    assert classify_status(0.7, 0.5, "le", 0.1) == "miss"
    # 占位：缺值 → None
    assert classify_status(None, 0.56, "ge", 0.05) is None


def test_upsert_kpi_value_idempotent_and_status(conn):
    seed_registry(conn)
    conn.execute("INSERT INTO cockpit_import_batch(source_kind,cutoff_date) VALUES('x','2026-06-30')")
    bid = conn.execute("SELECT id FROM cockpit_import_batch").fetchone()[0]
    r1 = upsert_kpi_value(conn, batch_id=bid, kpi_code="K1", cutoff_date="2026-06-30",
                          value=0.60, numerator=687, denominator=1145, target=0.56,
                          data_status="ok", target_op="ge", tolerance=0.05)
    assert r1["status"] == "met"
    # 同唯一键再写（值变化）→ 更新而非新增
    upsert_kpi_value(conn, batch_id=bid, kpi_code="K1", cutoff_date="2026-06-30",
                     value=0.40, numerator=458, denominator=1145, target=0.56,
                     data_status="ok", target_op="ge", tolerance=0.05)
    row = conn.execute(
        "SELECT value,status FROM cockpit_kpi_value WHERE kpi_code='K1'").fetchone()
    assert row[0] == 0.40 and row[1] == "miss"
    assert conn.execute("SELECT COUNT(*) FROM cockpit_kpi_value").fetchone()[0] == 1


def test_placeholder_value_has_null_status(conn):
    seed_registry(conn)
    conn.execute("INSERT INTO cockpit_import_batch(source_kind,cutoff_date) VALUES('x','2026-06-30')")
    bid = conn.execute("SELECT id FROM cockpit_import_batch").fetchone()[0]
    r = upsert_kpi_value(conn, batch_id=bid, kpi_code="K6", cutoff_date="2026-06-30",
                         data_status="placeholder", target=1.0,
                         target_op="ge", tolerance=0.05)
    assert r["status"] is None               # 占位不显示假红/假绿
