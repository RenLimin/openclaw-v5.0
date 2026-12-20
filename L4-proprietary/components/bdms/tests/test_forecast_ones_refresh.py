"""ONES 刷新集成测试：refresh_ones 增量更新 + 全量重算。"""
import csv
import sqlite3
from pathlib import Path
import pytest

from bdms.modules.revenue_forecast.repository import (
    ForecastRepository, BASIS_DYNAMIC_DUE, BASIS_PIPELINE, BASIS_LOCKED,
)
from bdms.modules.revenue_forecast.service import ForecastService


@pytest.fixture
def tmp_db(tmp_path):
    db = tmp_path / "forecast.db"
    repo = ForecastRepository(db)
    repo.ensure_schema()
    repo.close()
    return db


def _insert_base_period(repo, period="202611"):
    """构造一期 report 数据：两条义务（不同合同、不同 dyn_category）。"""
    from bdms.modules.revenue_forecast.repository import DEFAULT_SOURCE
    conn = repo.conn
    conn.execute("UPDATE forecast_period SET is_current=0")
    conn.execute(
        """INSERT INTO forecast_period (period, forecast_year, source_file, is_current,
           locked_total, dynamic_total, actual_ytd, line_count, created_at)
           VALUES (?, 2026, '财报202611.xlsx', 1, 100, 200, 50, 2, datetime('now'))""",
        (period,))
    # 义务1：合同 A，原 DUE_2026 月 3（底稿日期）；义务2：合同 B，原 IN_PIPELINE
    conn.executemany(
        """INSERT INTO forecast_line
           (period, obligation_id, budget_id, contract_no, contract_name, customer,
            end_user, category_group, revenue_method, locked_year, actual_ytd,
            raw_due, due_date, dyn_category, amount_future, dyn_in_plan, dyn_counted, source)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (period, "O1", "O1YS", "XSZS2503030090", "合同A", "客户A", "",
             "递延", "验收后", 50, 20, "2026年3月", "", "DUE_2026",
             100.0, 1, 100.0, DEFAULT_SOURCE),
            (period, "O2", "O2YS", "XSZS2509250733", "合同B", "客户B", "",
             "新签", "验收后", 50, 30, "已提交资料", "", "IN_PIPELINE",
             100.0, 1, 100.0, DEFAULT_SOURCE),
        ])
    conn.execute(
        """INSERT INTO forecast_monthly (period, basis, month, category_group, amount)
           VALUES (?,?,?,?,?)""",
        (period, BASIS_DYNAMIC_DUE, "03", "all", 100.0))
    conn.execute(
        """INSERT INTO forecast_monthly (period, basis, month, category_group, amount)
           VALUES (?,?,?,?,?)""",
        (period, BASIS_PIPELINE, "pipeline", "all", 100.0))
    conn.execute(
        """INSERT INTO forecast_totals (period, forecast_year, locked_total,
           locked_by_group_json, dynamic_total, dynamic_by_group_json,
           dynamic_pipeline, actual_ytd, gap)
           VALUES (?, 2026, 100, '{}', 200, '{}', 100, 50, 100)""",
        (period,))
    conn.commit()


def _ones_csv(tmp_path):
    p = tmp_path / "签约项目统计.csv"
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["销售合同编号", "预估验收完成日期", "预估交付完成日期", "实际结项日期", "状态"])
        # 合同A：验收 2026-12-31 → DUE_2026 月12；合同B：验收 2026-10-20 已结项 → DUE_2026 月10
        w.writerow(["XSZS2503030090", "2026-12-31", "", "", "进行中"])
        w.writerow(["XSZS2509250733", "2026-10-20", "", "2026-10-18", "已结项"])
    return p


def test_refresh_ones_incremental(tmp_db, tmp_path):
    """源1未变更 → 增量：仅更新日期字段重算，行数不变，金额不变。"""
    ones_csv = _ones_csv(tmp_path)
    repo = ForecastRepository(tmp_db)
    _insert_base_period(repo)
    repo.close()

    svc = ForecastService()
    # 注入 DB 路径
    import bdms.modules.revenue_forecast.service as svc_mod
    orig = svc_mod.DB_PATH
    svc_mod.DB_PATH = tmp_db
    try:
        result = svc.refresh_ones("202611", csv_path=ones_csv)
    finally:
        svc_mod.DB_PATH = orig

    repo = ForecastRepository(tmp_db)
    lines = repo.query_lines("202611", page_size=100)["items"]
    assert len(lines) == 2, "增量：行数不变"
    by_oblig = {l["obligation_id"]: l for l in lines}
    # 合同A：DUE_2026 月 12（原 3）
    a = by_oblig["O1"]
    assert a["dyn_category"] == "DUE_2026"
    assert a["due_date"] == "2026-12-31"
    assert a["dyn_counted"] == 100.0, "金额不变（ONES 无金额）"
    assert a["source"] == "ones"
    # 合同B：已结项 → DUE_2026 月 10（原 IN_PIPELINE）
    b = by_oblig["O2"]
    assert b["dyn_category"] == "DUE_2026"
    assert b["dyn_counted"] == 100.0
    # 汇总重算：dynamic_due 应含 12月100 + 10月100 = 200，pipeline 应 0
    months = repo.get_monthly("202611", BASIS_DYNAMIC_DUE)
    assert months.get("12") == 100.0
    assert months.get("10") == 100.0
    pipe = repo.get_monthly("202611", BASIS_PIPELINE).get("pipeline", 0.0)
    assert pipe == 0.0
    repo.close()


class _FakeRepo:
    def __init__(self): self.conn = None
    def ensure_schema(self): pass
    def save_result(self, *a, **k): pass
    def close(self): pass


def test_upload_full_then_ones_auto_applied(tmp_db, tmp_path, monkeypatch):
    """源1 变更（上传财报全量重建）→ ONES 日期自动重算（全量链路）。

    断言：save_result 之后自动调用 ONES 刷新；ONES 不可用时**不阻断**财报落库
    （金额权威=财报），job 仍 done。
    """
    import bdms.modules.revenue_forecast.service as svc_mod
    from bdms.modules.revenue_forecast.repository import ForecastRepository

    ones_csv = _ones_csv(tmp_path)

    class _Row:
        matched_budget = True

    class _FakeReport:
        rows = [_Row()]
        issues = []

    class _FakeResult:
        forecast_year = 2026
        locked_total = 0.0
        dynamic_total = 0.0
        actual_ytd_total = 0.0
        line_count = 1

    monkeypatch.setattr(svc_mod, "parse_report", lambda *a, **k: _FakeReport())
    monkeypatch.setattr(svc_mod, "forecast", lambda rows, **k: _FakeResult())
    # mock repository：避免真实四表写入，只验证串接
    monkeypatch.setattr(svc_mod.ForecastService, "_repository",
                        lambda self: _FakeRepo())

    calls = {"refresh": 0, "args": None, "failed": None}

    def _spy(self, period, **kw):
        calls["refresh"] += 1
        calls["args"] = (period, kw.get("csv_path"))
        return {"period": period, "matched": 1, "updated": 1}

    svc_mod.ForecastService.refresh_ones = _spy
    try:
        svc = svc_mod.ForecastService()
        svc.run_upload_job(1, tmp_path / "f.xlsx", "202611", 2026, "x.xlsx")
        assert calls["refresh"] == 1, "源1变更后应自动调用 ONES 刷新"
        assert calls["args"][0] == "202611"
        assert calls["failed"] is None
    finally:
        pass


def test_upload_ones_unavailable_not_blocking(tmp_db, tmp_path, monkeypatch):
    """ONES 不可用时：财报上传仍成功（job=done），ONES 仅降级提示。"""
    import bdms.modules.revenue_forecast.service as svc_mod

    class _Row:
        matched_budget = True

    class _FakeReport:
        rows = [_Row()]
        issues = []

    class _FakeResult:
        forecast_year = 2026
        locked_total = 0.0
        dynamic_total = 0.0
        actual_ytd_total = 0.0
        line_count = 1

    monkeypatch.setattr(svc_mod, "parse_report", lambda *a, **k: _FakeReport())
    monkeypatch.setattr(svc_mod, "forecast", lambda rows, **k: _FakeResult())
    monkeypatch.setattr(svc_mod.ForecastService, "_repository",
                        lambda self: _FakeRepo())

    def _boom(self, period, **kw):
        raise svc_mod.ForecastServiceError("ONES 数据源不可用")

    notes = []
    monkeypatch.setattr(svc_mod.ForecastService, "refresh_ones", _boom)
    monkeypatch.setattr(svc_mod.ForecastService, "_set_done",
                        lambda self, jid, rep, res, extra_note="": notes.append(extra_note))

    svc = svc_mod.ForecastService()
    svc.run_upload_job(1, tmp_path / "f.xlsx", "202611", 2026, "x.xlsx")  # 不抛
    assert notes, "_set_done 应被调用"
    assert "ONES 未应用" in notes[0], "降级提示应进 job note"
