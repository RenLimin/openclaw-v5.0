"""D18 人工填报台账：仅 C 类、空值不造假色、幂等、三态。"""
import sqlite3
from bdms.modules.cockpit.schema import COCKPIT_SCHEMA
from bdms.modules.cockpit.kpi_registry import seed_registry
from bdms.modules.cockpit.manual_input import load_manual_csv, MANUAL_HEADER


def _db():
    c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
    c.executescript(COCKPIT_SCHEMA); seed_registry(c)
    return c


def _csv(tmp, rows):
    p = tmp / "manual.csv"
    p.write_text(",".join(MANUAL_HEADER) + "\n" + "\n".join(rows), encoding="utf-8")
    return p


def test_loads_class_c_and_computes_status(tmp_path):
    # K8 target=4 ge tol=0：填 5→met；K11 target=10：填 3→miss
    p = _csv(tmp_path, [
        "2026-09-30,month,K8,5,,,,Rex,",
        "2026-09-30,month,K11,3,,,,Rex,",
    ])
    c = _db()
    out = load_manual_csv(c, p)
    assert out["loaded"] == 2 and out["errors"] == []
    k8 = c.execute("SELECT * FROM cockpit_kpi_value WHERE kpi_code='K8'").fetchone()
    assert k8["data_status"] == "manual" and k8["status"] == "met"
    k11 = c.execute("SELECT * FROM cockpit_kpi_value WHERE kpi_code='K11'").fetchone()
    assert k11["status"] == "miss"
    c.close()


def test_blank_value_skipped_no_fake_color(tmp_path):
    p = _csv(tmp_path, ["2026-09-30,month,K9,,,,Rex,"])  # value 空
    c = _db()
    out = load_manual_csv(c, p)
    assert out["loaded"] == 0 and out["skipped"] == 1
    n = c.execute("SELECT COUNT(*) FROM cockpit_kpi_value WHERE kpi_code='K9'").fetchone()[0]
    assert n == 0                      # 不写假值
    c.close()


def test_rejects_non_class_c(tmp_path):
    p = _csv(tmp_path, ["2026-09-30,month,K1,0.6,,,,Rex,"])  # K1=A 自动指标
    c = _db()
    out = load_manual_csv(c, p)
    assert out["loaded"] == 0 and out["skipped"] == 1 and out["errors"]
    c.close()


def test_idempotent_same_cutoff(tmp_path):
    p = _csv(tmp_path, ["2026-09-30,month,K8,5,,,,Rex,"])
    c = _db()
    load_manual_csv(c, p)
    load_manual_csv(c, p)
    n = c.execute("SELECT COUNT(*) FROM cockpit_kpi_value WHERE kpi_code='K8'").fetchone()[0]
    assert n == 1
    c.close()
