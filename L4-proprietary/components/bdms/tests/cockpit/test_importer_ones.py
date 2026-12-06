"""ONES CSV → 快照导入器（D19）：去重、字段映射、端到端写库。"""
import sqlite3
from datetime import date
import pytest
from bdms.modules.cockpit.schema import COCKPIT_SCHEMA
from bdms.modules.cockpit.importer import (
    normalize_ones_row, load_ones_rows, dry_run, import_ones_snapshot,
    _extract_project_id)

HEADER = ("BI-履约ID,标题,所属项目,项目状态,责任销售所属团队,负责人,客户名称,"
          "最终用户名称,状态,履约项异常/变更备注,预算-预估交付完成日期,"
          "预算-预估验收完成日期,基线-预估结项日期,ID\n")


def _write(tmp, rows_text):
    p = tmp / "ones.csv"
    p.write_text(HEADER + rows_text, encoding="utf-8")
    return p


def test_extract_project_id_variants():
    assert _extract_project_id("【SSXM-2026-1008-2629】某项目") == "SSXM-2026-1008-2629"
    assert _extract_project_id("无编号文本") == ""


def test_normalize_maps_chinese_columns(tmp_path):
    p = _write(tmp_path, "B1,加固服务,【SSXM-2026-0001-001】P,已归档,北区金融部,张三,代理A,最终用户X,验收文件已归档,,,2026-05-01,2026-06-01,#1\n")
    rows, dup = load_ones_rows(p)
    assert dup == 0 and len(rows) == 1
    r = rows[0]
    assert r["bi_pob_id"] == "B1" and r["project_id"] == "SSXM-2026-0001-001"
    assert r["dept"] == "北区金融部" and r["owner"] == "张三"
    assert r["customer_name"] == "代理A" and r["end_user_name"] == "最终用户X"
    assert r["lifecycle_ab"] == "验收文件已归档" and r["project_status"] == "已归档"


def test_duplicate_bi_kept_first(tmp_path):
    p = _write(tmp_path,
               "B1,标题一,【SSXM-2026-1-1】P,实施未开始,团队,张三,,,,,,,,#1\n"
               "B1,标题二,【SSXM-2026-1-1】P,实施未开始,团队,张三,,,,,,,,#2\n")
    rows, dup = load_ones_rows(p)
    assert len(rows) == 1 and dup == 1 and rows[0]["pob_title"] == "标题一"


def test_dry_run_and_import_end_to_end(tmp_path):
    # 1 应交未交（AF 已过 + 交付前段），1 正常交付（无日期）
    p = _write(tmp_path,
               "B1,逾期交付,【SSXM-2026-1-1】P,实施已完成,团队,张三,代理,最终X,实施已完成,,2026-05-01,,,#1\n"
               "B2,未到期,【SSXM-2026-1-2】P,实施未开始,团队,李四,代理,最终Y,实施未开始,,,,,,#2\n")
    dr = dry_run(p, date(2026, 6, 30))
    assert dr["rows"] == 2
    assert dr["distribution"]["2"] == 1 and dr["distribution"]["1"] == 1
    assert dr["risk_rows"] == 1

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(COCKPIT_SCHEMA)
    out = import_ones_snapshot(conn, p, date(2026, 6, 30))
    assert out["rows_written"] == 2
    n = conn.execute(
        "SELECT COUNT(*) FROM cockpit_pob_state_snapshot WHERE cutoff_date='2026-06-30'").fetchone()[0]
    assert n == 2
    code = conn.execute(
        "SELECT state_code FROM cockpit_pob_state_snapshot WHERE bi_pob_id='B1'").fetchone()[0]
    assert code == 2
    # 幂等：再导一次不翻倍
    out2 = import_ones_snapshot(conn, p, date(2026, 6, 30))
    assert conn.execute(
        "SELECT COUNT(*) FROM cockpit_pob_state_snapshot WHERE cutoff_date='2026-06-30'").fetchone()[0] == 2
    assert out2["batch_id"] == out["batch_id"] and out2["batch_reused"] is True


def test_empty_bi_rows_skipped(tmp_path):
    p = _write(tmp_path, ",无BI,【SSXM-2026-1-1】P,实施未开始,团队,张三,,,,,,,,#1\n")
    rows, _ = load_ones_rows(p)
    assert rows == []
