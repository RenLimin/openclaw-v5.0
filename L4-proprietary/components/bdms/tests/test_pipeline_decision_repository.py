# -*- coding: utf-8 -*-
"""人工 Pipeline 决策叠加层仓储测试（DESIGN-FORECAST-PIPELINE-DRILL-v1.0 · g1）。

覆盖：
  - forecast_pipeline_decision 建表幂等（ensure_schema 连调）；
  - upsert 枚举/月域校验；excluded/keep_pipeline 强制 scheduled_month=NULL；
  - 同键 upsert 幂等不翻倍；重存把 stale 重置为 active；
  - query_pipeline_detail：只取 IN_PIPELINE、join 决策+备注、kw/decision 过滤、stale 置顶；
  - pipeline_basis_fingerprints + reconcile：指纹同→unchanged，变/消失→stale，空快照不判 stale；
  - 与 forecast_line 解耦：决策写独立表，不动 line。
"""
from __future__ import annotations

import pytest

from bdms.modules.revenue_forecast.repository import ForecastRepository


def _ins(repo, ob, counted=1000.0, contract="C1", due=""):
    repo.conn.execute(
        """INSERT INTO forecast_line
           (period,obligation_id,budget_id,contract_no,contract_name,customer,
            category_group,locked_year,actual_ytd,dyn_category,amount_future,
            dyn_in_plan,dyn_counted,source,due_date,raw_due)
           VALUES('202611',?,'B',?,?,'cust','新签',0,0,'IN_PIPELINE',?,0,?,
                  'report',?,'')""",
        (ob, contract, f"合同{ob}", counted, counted, due))
    repo.conn.commit()


@pytest.fixture()
def repo():
    r = ForecastRepository(":memory:")
    r.ensure_schema(); r.ensure_schema()   # 幂等
    yield r
    r.close()


def test_table_created_idempotent(repo):
    cols = {r[1] for r in repo.conn.execute(
        "PRAGMA table_info(forecast_pipeline_decision)")}
    assert {"period", "source", "obligation_id", "decision",
            "scheduled_month", "confidence", "verdict_status"} <= cols


def test_enum_and_month_domain(repo):
    _ins(repo, "O1")
    with pytest.raises(ValueError):
        repo.upsert_pipeline_decision("202611", "O1", "bogus")
    for bad in (0, 13, 99):
        with pytest.raises(ValueError):
            repo.upsert_pipeline_decision("202611", "O1", "scheduled",
                                          scheduled_month=bad)
    out = repo.upsert_pipeline_decision(
        "202611", "O1", "scheduled", scheduled_month=12)
    assert out["scheduled_month"] == 12


def test_non_scheduled_clears_month_and_idempotent(repo):
    _ins(repo, "O1")
    repo.upsert_pipeline_decision("202611", "O1", "scheduled", scheduled_month=11)
    repo.upsert_pipeline_decision("202611", "O1", "excluded")
    row = repo.get_pipeline_decisions("202611")["O1"]
    assert row["decision"] == "excluded" and row["scheduled_month"] is None
    assert repo.conn.execute(
        "SELECT COUNT(*) FROM forecast_pipeline_decision").fetchone()[0] == 1


def test_resave_resets_stale(repo):
    _ins(repo, "O1")
    repo.upsert_pipeline_decision("202611", "O1", "excluded")
    repo.conn.execute(
        "UPDATE forecast_pipeline_decision SET verdict_status='stale'")
    repo.conn.commit()
    repo.upsert_pipeline_decision("202611", "O1", "excluded", reviewer="Rex")
    row = repo.get_pipeline_decisions("202611")["O1"]
    assert row["verdict_status"] == "active" and row["reviewer"] == "Rex"


def test_detail_filter_join_and_stale_first(repo):
    _ins(repo, "O1", 1000, contract="AAA")
    _ins(repo, "O2", 2000, contract="BBB")
    repo.upsert_note("202611", "report", "O1", "人工备注X")
    repo.upsert_pipeline_decision("202611", "O2", "scheduled", scheduled_month=11)
    det = repo.query_pipeline_detail("202611")
    assert det["total"] == 2
    by = {x["obligation_id"]: x for x in det["items"]}
    assert by["O1"]["note"] == "人工备注X"
    assert by["O2"]["decision"] == "scheduled" and by["O2"]["scheduled_month"] == 11
    # kw
    assert repo.query_pipeline_detail("202611", kw="AAA")["total"] == 1
    # decision 过滤
    assert repo.query_pipeline_detail("202611", decision="none")["total"] == 1
    assert repo.query_pipeline_detail("202611", decision="scheduled")["total"] == 1
    # stale 置顶
    repo.conn.execute(
        "UPDATE forecast_pipeline_decision SET verdict_status='stale' "
        "WHERE obligation_id='O2'")
    repo.conn.commit()
    det2 = repo.query_pipeline_detail("202611")
    assert det2["items"][0]["obligation_id"] == "O2"
    assert repo.query_pipeline_detail("202611", decision="stale")["total"] == 1


def test_detail_excludes_non_pipeline_lines(repo):
    _ins(repo, "O1")
    repo.conn.execute(
        "INSERT INTO forecast_line(period,obligation_id,category_group,locked_year,"
        "actual_ytd,dyn_category,amount_future,dyn_in_plan,dyn_counted,source) "
        "VALUES('202611','D1','新签',500,0,'DUE_2026',500,1,500,'report')")
    repo.conn.commit()
    assert repo.query_pipeline_detail("202611")["total"] == 1


def test_fingerprint_reconcile_changed_and_gone(repo):
    _ins(repo, "O1", 1000); _ins(repo, "O2", 2000)
    fp = repo.pipeline_basis_fingerprints("202611")
    repo.upsert_pipeline_decision("202611", "O1", "scheduled", scheduled_month=11,
                                  basis_snapshot=fp[("report", "O1")])
    repo.upsert_pipeline_decision("202611", "O2", "excluded",
                                  basis_snapshot=fp[("report", "O2")])
    # 同指纹 → 全 unchanged
    res = repo.reconcile_pipeline_decisions_after_repredict("202611", fp)
    assert res["stale"] == 0 and res["unchanged"] == 2
    # O1 金额变 → stale；O2 删除 → stale
    repo.conn.execute(
        "UPDATE forecast_line SET dyn_counted=1001 WHERE obligation_id='O1'")
    repo.conn.execute(
        "DELETE FROM forecast_line WHERE obligation_id='O2'")
    repo.conn.commit()
    fp2 = repo.pipeline_basis_fingerprints("202611")
    res2 = repo.reconcile_pipeline_decisions_after_repredict("202611", fp2)
    assert res2["stale"] == 2 and set(res2["stale_ids"]) == {"O1", "O2"}
    assert repo.pipeline_decision_stale_count("202611") == 2


def test_empty_snapshot_not_stale(repo):
    _ins(repo, "O1", 1000)
    repo.upsert_pipeline_decision("202611", "O1", "excluded")  # 无快照
    fp = repo.pipeline_basis_fingerprints("202611")
    res = repo.reconcile_pipeline_decisions_after_repredict("202611", fp)
    assert res["stale"] == 0


def test_decision_does_not_mutate_line(repo):
    _ins(repo, "O1", 1000)
    repo.upsert_pipeline_decision("202611", "O1", "scheduled", scheduled_month=11)
    row = repo.conn.execute(
        "SELECT dyn_month,dyn_counted,dyn_category FROM forecast_line "
        "WHERE obligation_id='O1'").fetchone()
    assert row[0] is None and row[1] == 1000 and row[2] == "IN_PIPELINE"


# ── g2 分桶守恒 ──
def _seed_pipe_lines(repo):
    # 三行 report IN_PIPELINE：1000 / 2000 / 3000
    for ob, amt in (("P1", 1000.0), ("P2", 2000.0), ("P3", 3000.0)):
        _ins(repo, ob, amt, contract=ob)
    # 一行非 pipeline 不应计入
    repo.conn.execute(
        "INSERT INTO forecast_line(period,obligation_id,category_group,locked_year,"
        "actual_ytd,dyn_category,amount_future,dyn_in_plan,dyn_counted,source) "
        "VALUES('202611','DUE1','新签',500,0,'DUE_2026',500,1,500,'report')")
    repo.conn.commit()


def test_buckets_no_decision_all_unsigned(repo):
    _seed_pipe_lines(repo)
    b = repo.pipeline_buckets("202611")
    assert b["gross_pipeline"] == 6000.0
    assert b["unsigned"] == 6000.0
    assert b["scheduled_total"] == 0 and b["excluded_total"] == 0
    assert b["n_unsigned"] == 3
    # 守恒
    assert b["gross_pipeline"] == (
        b["unsigned"] + b["scheduled_total"] + b["excluded_total"])


def test_buckets_scheduled_excluded_keep_conservation(repo):
    _seed_pipe_lines(repo)
    repo.upsert_pipeline_decision("202611", "P1", "scheduled", scheduled_month=11)
    repo.upsert_pipeline_decision("202611", "P2", "excluded")
    # P3 无决策 → unsigned
    b = repo.pipeline_buckets("202611")
    assert b["scheduled_total"] == 1000.0
    assert b["scheduled_by_month"]["11"] == 1000.0
    assert b["excluded_total"] == 2000.0
    assert b["unsigned"] == 3000.0
    assert b["gross_pipeline"] == 6000.0
    assert b["gross_pipeline"] == (
        b["unsigned"] + b["scheduled_total"] + b["excluded_total"])
    # 全口径计入 = unsigned + scheduled（剔除在外）
    assert b["unsigned"] + b["scheduled_total"] == 4000.0


def test_buckets_keep_pipeline_and_stale_return_to_unsigned(repo):
    _seed_pipe_lines(repo)
    repo.upsert_pipeline_decision("202611", "P1", "keep_pipeline")
    repo.upsert_pipeline_decision("202611", "P2", "scheduled", scheduled_month=3)
    repo.conn.execute(
        "UPDATE forecast_pipeline_decision SET verdict_status='stale' "
        "WHERE obligation_id='P2'")
    repo.conn.commit()
    b = repo.pipeline_buckets("202611")
    assert b["scheduled_total"] == 0          # stale 排定不生效
    assert b["unsigned"] == 6000.0            # keep + stale + 无决策全回桶
    assert b["stale_count"] == 1
    assert b["gross_pipeline"] == (
        b["unsigned"] + b["scheduled_total"] + b["excluded_total"])
