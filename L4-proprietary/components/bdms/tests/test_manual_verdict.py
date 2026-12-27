"""人工裁决（forecast_verdict）测试 — BDMS 系统内人工审核闭环 v1.0。

覆盖：
  - forecast_verdict 建表 + upsert/list/summary；
  - 枚举与 counted 推导（剔除=0，其余=1）；
  - 反馈日期/反馈人审计字段；
  - 五段聚合在导入裁决后金额不变（本轮纯标记、零金额改动）。

隔离：全部走 ForecastRepository(tmp_path)，不触碰默认生产库。
"""
from __future__ import annotations

from bdms.modules.revenue_forecast.repository import ForecastRepository


def _repo(tmp_path) -> ForecastRepository:
    r = ForecastRepository(str(tmp_path / "t.db"))
    r.ensure_schema()
    return r


def test_verdict_table_created(tmp_path):
    repo = _repo(tmp_path)
    cols = {r[1] for r in repo.conn.execute("PRAGMA table_info(forecast_verdict)")}
    assert {"period", "source", "obligation_id", "verdict", "review_date",
            "reviewer", "note", "counted"} <= cols
    repo.close()


def test_upsert_and_counted_derivation(tmp_path):
    repo = _repo(tmp_path)
    repo.upsert_verdict("202611", "ones_adjust", "O1", "剔除本年",
                        review_date="2026-12-27", reviewer="Rex", note="无交付日")
    repo.upsert_verdict("202611", "ones_adjust", "O2", "确认计入本年",
                        review_date="2026-12-27", reviewer="Rex")
    repo.upsert_verdict("202611", "ones_adjust", "O3", "待议",
                        review_date="2026-12-27", reviewer="Rex")
    rows = {r["obligation_id"]: r for r in repo.list_verdicts("202611")}
    assert rows["O1"]["counted"] == 0
    assert rows["O2"]["counted"] == 1
    assert rows["O3"]["counted"] == 1
    assert rows["O1"]["reviewer"] == "Rex"
    assert rows["O1"]["review_date"] == "2026-12-27"
    repo.close()


def test_upsert_idempotent(tmp_path):
    repo = _repo(tmp_path)
    repo.upsert_verdict("202611", "ones_adjust", "O1", "待议", reviewer="Rex")
    repo.upsert_verdict("202611", "ones_adjust", "O1", "剔除本年", reviewer="Rex")
    assert len(repo.list_verdicts("202611")) == 1
    assert repo.list_verdicts("202611")[0]["verdict"] == "剔除本年"
    repo.close()


def test_summary_distribution_and_missing_date(tmp_path):
    repo = _repo(tmp_path)
    repo.upsert_verdict("202611", "ones_adjust", "O1", "确认计入本年", review_date="2026-12-27")
    repo.upsert_verdict("202611", "ones_adjust", "O2", "待议")  # 缺反馈日期
    s = repo.verdict_summary("202611")
    assert s["distribution"]["确认计入本年"]["count"] == 1
    assert s["missing_review_date"] == 1
    repo.close()


def test_fivepart_amount_unchanged_by_verdict_marker(tmp_path):
    """本轮纯标记：导入裁决不改变五段聚合金额（counted 未接入聚合）。"""
    from bdms.modules.revenue_forecast.fivepart import aggregate_fivepart
    rows = [{"category_group": "新签", "source": "ones_adjust",
             "human_review": "adjust_early:2026-12-31", "dyn_counted": 100000.0,
             "amount_future": 0.0}]
    before = aggregate_fivepart(rows)["total"]
    repo = _repo(tmp_path)
    repo.upsert_verdict("202611", "ones_adjust", "O1", "剔除本年", review_date="2026-12-27")
    after = aggregate_fivepart(rows)["total"]
    assert before == after == 100000.0
    repo.close()


# ─────────────── 持续规则（Rex 2026-12-27 拍板：规则固定、数据每次重判）───────────────

def test_aggregate_excludes_active_verdict(tmp_path):
    """active 剔除行在聚合层被扣减；excluded_count/amount 可审计。"""
    from bdms.modules.revenue_forecast.fivepart import aggregate_fivepart
    rows = [
        {"category_group": "新签", "source": "ones_adjust", "obligation_id": "KEEP",
         "human_review": "adjust_early:2026-12-31", "dyn_counted": 100000.0,
         "amount_future": 0.0},
        {"category_group": "新签", "source": "ones_adjust", "obligation_id": "DROP",
         "human_review": "adjust_early:2026-12-31", "dyn_counted": 40000.0,
         "amount_future": 0.0},
    ]
    # 不剔除：14 万
    assert aggregate_fivepart(rows)["total"] == 140000.0
    segs = aggregate_fivepart(rows, excluded_keys={("ones_adjust", "DROP")})
    assert segs["total"] == 100000.0
    assert segs["excluded_count"] == 1
    assert segs["excluded_amount"] == 40000.0


def test_active_excluded_keys_only_active(tmp_path):
    repo = _repo(tmp_path)
    repo.upsert_verdict("202611", "ones_adjust", "A", "剔除本年", verdict_status="active")
    repo.upsert_verdict("202611", "ones_adjust", "B", "剔除本年", verdict_status="stale")
    repo.upsert_verdict("202611", "ones_adjust", "C", "确认计入本年", verdict_status="active")
    keys = repo.active_excluded_keys("202611")
    assert keys == {("ones_adjust", "A")}
    repo.close()


def test_reconcile_marks_stale_when_basis_changes(tmp_path):
    repo = _repo(tmp_path)
    # 旧快照=在表指纹 v1
    repo.upsert_verdict("202611", "ones_adjust", "O", "剔除本年",
                        basis_snapshot="adjust_early:2026-12-31|high|IN_YEAR|12|1000.0",
                        verdict_status="active")
    # 新指纹变了（交付日/状态变化）
    res = repo.reconcile_verdicts_after_repredict(
        "202611", {("ones_adjust", "O"): "adjust_early:2027-01-15|low|IN_YEAR|1|1000.0"})
    assert res["stale"] == 1 and res["stale_ids"] == ["O"]
    row = repo.list_verdicts("202611")[0]
    assert row["verdict_status"] == "stale" and row["stale_reason"]
    # stale 后不再参与剔除
    assert repo.active_excluded_keys("202611") == set()
    repo.close()


def test_reconcile_keeps_when_basis_unchanged(tmp_path):
    repo = _repo(tmp_path)
    fp = "adjust_early:2026-12-31|high|IN_YEAR|12|1000.0"
    repo.upsert_verdict("202611", "ones_adjust", "O", "剔除本年",
                        basis_snapshot=fp, verdict_status="active")
    res = repo.reconcile_verdicts_after_repredict("202611", {("ones_adjust", "O"): fp})
    assert res["unchanged"] == 1 and res["stale"] == 0
    assert repo.active_excluded_keys("202611") == {("ones_adjust", "O")}
    repo.close()


def test_reconcile_row_disappears_then_reappears(tmp_path):
    """行从有到无→stale；持续不在（NOT_IN→NOT_IN）→持续生效。"""
    repo = _repo(tmp_path)
    # 持续不在表：快照 NOT_IN，对账也无指纹 → unchanged
    repo.upsert_verdict("202611", "ones_adjust", "GONE", "剔除本年",
                        basis_snapshot="NOT_IN_ADJUST", verdict_status="active")
    res = repo.reconcile_verdicts_after_repredict("202611", {})
    assert res["unchanged"] == 1 and res["stale"] == 0
    # 该行本期进入调整层（条件变好）→ stale 待重核
    res2 = repo.reconcile_verdicts_after_repredict(
        "202611", {("ones_adjust", "GONE"): "adjust_early:2026-12-31|high|IN_YEAR|12|500.0"})
    assert res2["stale"] == 1
    repo.close()


def test_reconcile_only_exclusion_verdict(tmp_path):
    """对账只针对剔除裁决；确认/待议不制造 stale 噪声。"""
    repo = _repo(tmp_path)
    repo.upsert_verdict("202611", "ones_adjust", "C", "确认计入本年",
                        basis_snapshot="whatever", verdict_status="active")
    repo.upsert_verdict("202611", "ones_adjust", "W", "待议",
                        basis_snapshot="whatever", verdict_status="active")
    res = repo.reconcile_verdicts_after_repredict("202611", {})
    assert res == {"unchanged": 0, "stale": 0, "stale_ids": []}
    repo.close()
