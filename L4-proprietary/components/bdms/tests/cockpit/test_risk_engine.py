"""风险闭环 + 重点客户（DESIGN §6 / PROCESS-RISK v1.0 / D8/D9/D17）。"""
import json
import sqlite3
import pytest
from bdms.modules.cockpit.schema import COCKPIT_SCHEMA
from bdms.modules.cockpit import risk_engine as re_mod
from bdms.modules.cockpit.risk_engine import (
    evaluate_snapshot, regenerate_for_cutoff, take_action,
    upsert_key_account, merge_key_account_amounts,
    build_key_accounts_from_finance_rows)


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(COCKPIT_SCHEMA)
    c.execute("INSERT INTO cockpit_import_batch(source_kind,cutoff_date) VALUES('x','2026-06-30')")
    return c


def _snap(conn, bi, code, cutoff="2026-06-30", end_user="", af="2026-05-01"):
    conn.execute(
        """INSERT INTO cockpit_pob_state_snapshot
           (batch_id,cutoff_date,bi_pob_id,pob_title,state_code,end_user_name,
            plan_delivery_af,exception_ac)
           VALUES (1,?,?,?,?,?,?,?)""",
        (cutoff, bi, f"履约项{bi}", code, end_user, af,
         "交付异常" if code == 3 else ("验收异常" if code == 6 else "")))


def test_state_code_to_risk_level(conn):
    assert evaluate_snapshot({"state_code": 2, "bi_pob_id": "a"}, set(), "2026-06-30").level == "中"
    assert evaluate_snapshot({"state_code": 3, "bi_pob_id": "a"}, set(), "2026-06-30").level == "高"
    assert evaluate_snapshot({"state_code": 8, "bi_pob_id": "a"}, set(), "2026-06-30").level == "中"
    # 安全/正常码不构成风险
    for safe in (1, 4, 7, 9):
        assert evaluate_snapshot({"state_code": safe, "bi_pob_id": "a"}, set(), "2026-06-30") is None


def test_key_account_auto_escalates_medium_to_high(conn):
    upsert_key_account(conn, end_user_name="重点客户甲", annual_amount=600000,
                       customer_name="某代理商")
    rec_mid = evaluate_snapshot({"state_code": 2, "bi_pob_id": "a", "end_user_name": "重点客户甲"},
                                {"重点客户甲"}, "2026-06-30")
    assert rec_mid.level == "高" and rec_mid.auto_escalated is True
    # 高风险（码3）命中重点客户不重复升级，仍高、不标 auto_escalated
    rec_high = evaluate_snapshot({"state_code": 3, "bi_pob_id": "b", "end_user_name": "重点客户甲"},
                                 {"重点客户甲"}, "2026-06-30")
    assert rec_high.level == "高" and rec_high.auto_escalated is False


def test_regenerate_idempotent_hit_count_and_close(conn):
    _snap(conn, "P1", 2)
    _snap(conn, "P2", 3)
    r1 = regenerate_for_cutoff(conn, "2026-06-30")
    assert r1["new"] == 2 and r1["open_total"] == 2
    # 同快照重算：无新增，hit_count 累加
    r2 = regenerate_for_cutoff(conn, "2026-06-30")
    assert r2["new"] == 0 and r2["recurring"] == 2
    hc = conn.execute("SELECT hit_count FROM cockpit_risk_item WHERE bi_pob_id='P1'").fetchone()[0]
    assert hc == 2
    # P1 转安全码（已结项 9）→ 下期复算关闭
    conn.execute("UPDATE cockpit_pob_state_snapshot SET state_code=9 WHERE bi_pob_id='P1'")
    conn.commit()
    r3 = regenerate_for_cutoff(conn, "2026-06-30")
    st = conn.execute("SELECT current_status FROM cockpit_risk_item WHERE bi_pob_id='P1'").fetchone()[0]
    assert st == "closed" and r3["closed"] >= 1
    assert conn.execute("SELECT current_status FROM cockpit_risk_item WHERE bi_pob_id='P2'").fetchone()[0] == "open"


def test_suppress_blocks_until_expiry_then_reopens(conn):
    _snap(conn, "P1", 2)
    regenerate_for_cutoff(conn, "2026-06-30")
    key = conn.execute("SELECT risk_key FROM cockpit_risk_item WHERE bi_pob_id='P1'").fetchone()[0]
    take_action(conn, key, "suppress", operator="Rex", reason="已知悉，下季度处理",
                suppress_until="2026-07-31")

    def status_at(cutoff):
        return conn.execute(
            "SELECT current_status FROM cockpit_risk_item WHERE bi_pob_id='P1' AND cutoff_date=? "
            "ORDER BY rowid DESC LIMIT 1", (cutoff,)).fetchone()[0]

    # 7月仍在抑制窗内 → 新一期记录结转 suppressed（不打扰）
    conn.execute("UPDATE cockpit_pob_state_snapshot SET cutoff_date='2026-07-31'")
    conn.commit()
    r = regenerate_for_cutoff(conn, "2026-07-31")
    assert r["suppressed_kept"] == 1 and status_at("2026-07-31") == "suppressed"

    # 8月抑制过期且仍命中 → 重开 open
    conn.execute("UPDATE cockpit_pob_state_snapshot SET cutoff_date='2026-08-31'")
    conn.commit()
    regenerate_for_cutoff(conn, "2026-08-31")
    assert status_at("2026-08-31") == "open"


def test_suppress_requires_until_and_action_audit(conn):
    _snap(conn, "P1", 2)
    regenerate_for_cutoff(conn, "2026-06-30")
    key = conn.execute("SELECT risk_key FROM cockpit_risk_item WHERE bi_pob_id='P1'").fetchone()[0]
    with pytest.raises(ValueError):
        take_action(conn, key, "suppress", operator="Rex")     # 无 until → 拒绝
    out = take_action(conn, key, "ack", operator="Rex", reason="确认跟进")
    assert out["status"] == "ack"
    audit = conn.execute("SELECT audit_hash,reason FROM cockpit_risk_action WHERE action='ack'").fetchone()
    assert audit["audit_hash"] and audit["reason"] == "确认跟进"
    assert conn.execute("SELECT current_status FROM cockpit_risk_item WHERE risk_key=?",
                        (key,)).fetchone()[0] == "ack"


def test_merge_key_account_by_end_user_d17(conn):
    # 客户名是代理商，但以最终用户为准归并；同一最终用户两份合同合并过 50 万
    contracts = [
        {"customer_name": "代理商A", "end_user_name": "最终用户X", "amount": 300000},
        {"customer_name": "代理商B", "end_user_name": "最终用户X", "amount": 250000},
        {"customer_name": "直签", "end_user_name": "小额用户Y", "amount": 100000},
    ]
    out = merge_key_account_amounts(contracts, year="2026")
    assert len(out) == 1
    assert out[0]["end_user_name"] == "最终用户X"
    assert out[0]["annual_amount"] == 550000 and out[0]["auto_rule_hit"] is True


def test_build_key_accounts_dedups_contract_amount_per_obligation():
    """BM 合同额在每个履约义务行重复，必须按合同号去重，不能按行累加。"""
    rows = [
        # 合同 C1=60万，3 个履约义务行，每行 BM 都是 600000（去重后应只算一次）
        {"B": "C1", "customer": "代理A", "end_user": "最终X", "BM": 600000, "D": "202603"},
        {"B": "C1", "customer": "代理A", "end_user": "最终X", "BM": 600000, "D": "202603"},
        {"B": "C1", "customer": "代理A", "end_user": "最终X", "BM": 600000, "D": "202603"},
        # 合同 C2=20万 同最终用户，单份不过阈值，但与 C1 合并 80 万过线（多份合同合并）
        {"B": "C2", "customer": "代理B", "end_user": "最终X", "BM": 200000, "D": "202605"},
        # 小额用户：40 万不过线
        {"B": "C3", "customer": "直签", "end_user": "小额Y", "BM": 400000, "D": "202601"},
    ]
    out = build_key_accounts_from_finance_rows(rows, year="2026")
    assert len(out) == 1
    assert out[0]["end_user_name"] == "最终X"
    # 60万(去重一次)+20万 = 80万，而非 60*3+20=200万
    assert out[0]["annual_amount"] == 800000


def test_build_key_accounts_year_filter():
    rows = [
        {"B": "OLD", "customer": "c", "end_user": "历年客户", "BM": 500000, "D": "202506"},
        {"B": "NEW", "customer": "c", "end_user": "当年客户", "BM": 500000, "D": "202601"},
    ]
    assert len(build_key_accounts_from_finance_rows(rows, year="2026")) == 1
    assert build_key_accounts_from_finance_rows(rows, year="2026")[0]["end_user_name"] == "当年客户"
    # year=None 不按年过滤，历年+当年都纳入
    assert len(build_key_accounts_from_finance_rows(rows, year=None)) == 2
