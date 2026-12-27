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
