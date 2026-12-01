"""A3 门禁测试 — generate_with_job 在 service 层的 fail-closed 与 job 终态。

契约：DESIGN-DETAIL-REVENUE-ANALYSIS-v1.1 §A3（Rex 2026-11-30）+ A3-HTTP（2026-12-01）
  - 确收偏差分析报告依赖当月交付月报，先编制月报再生成；
  - generate_with_job 三模式（auto/read/regenerate）缺交付月报 → 抛 ImportError_，
    且 job 必须落终态 failed/progress=0/message 含原因（不得静默 running）；
  - read 模式无数据可读 → failed/progress=0；
  - check_sources 暴露 has_delivery_report / delivery_report_generated_at。

本文件不依赖真实财报：只测门禁失败路径，任何环境都应可运行（无 skipif）。
"""

from __future__ import annotations

import pytest

from bdms.core import db as _db
from bdms.modules.base import ImportError_, MODE_AUTO, MODE_READ, MODE_REGENERATE
from bdms.modules.revenue_analysis.service import RevenueAnalysisService


def _make_job(db_path, month="202609", mode="auto"):
    conn = _db.get_connection(db_path)
    try:
        jid = _db.create_job(conn, "revenue_analysis", month, mode)
        conn.commit()
        return jid
    finally:
        conn.close()


def _job(db_path, job_id):
    conn = _db.get_connection(db_path)
    try:
        return _db.get_job(conn, job_id)
    finally:
        conn.close()


def _reg_delivery(db_path, month):
    conn = _db.get_connection(db_path)
    try:
        _db.register_month(conn, "delivery_report", month)
        conn.commit()
    finally:
        conn.close()


@pytest.mark.parametrize("mode", [MODE_AUTO, MODE_READ, MODE_REGENERATE])
def test_generate_with_job_fail_closed_without_delivery_report(tmp_path, mode):
    """三模式缺当月交付月报：抛 ImportError_，job 落 failed/progress=0。"""
    svc = RevenueAnalysisService(tmp_path / "a3_job.db")
    job_id = _make_job(svc.meta_db_path, "202609", mode)

    with pytest.raises(ImportError_) as ei:
        svc.generate_with_job(job_id, "202609", mode)
    assert "交付月报未编制" in str(ei.value)

    job = _job(svc.meta_db_path, job_id)
    assert job["status"] == "failed"
    assert job["progress"] == 0
    assert "交付月报未编制" in (job["message"] or "")
    assert job["finished_at"] is not None


def test_generate_with_job_read_no_data_failed(tmp_path):
    """有交付月报但无确收数据，read 模式 → failed/progress=0（不伪造）。"""
    svc = RevenueAnalysisService(tmp_path / "a3_read.db")
    _reg_delivery(svc.meta_db_path, "202609")
    job_id = _make_job(svc.meta_db_path, "202609", MODE_READ)

    with pytest.raises(ValueError) as ei:
        svc.generate_with_job(job_id, "202609", MODE_READ)
    assert "无数据可读" in str(ei.value)

    job = _job(svc.meta_db_path, job_id)
    assert job["status"] == "failed"
    assert job["progress"] == 0
    assert "无数据可读" in (job["message"] or "")


def test_generate_with_job_other_month_still_blocked(tmp_path):
    """门禁按月份精确匹配：只登记了别的月份，目标月仍 fail-closed。"""
    svc = RevenueAnalysisService(tmp_path / "a3_month.db")
    _reg_delivery(svc.meta_db_path, "202608")  # 只有 8 月
    job_id = _make_job(svc.meta_db_path, "202609", MODE_AUTO)

    with pytest.raises(ImportError_):
        svc.generate_with_job(job_id, "202609", MODE_AUTO)
    assert _job(svc.meta_db_path, job_id)["status"] == "failed"


def test_check_sources_reports_delivery_report_dependency(tmp_path):
    """check_sources 暴露交付月报依赖明细；登记后翻转。"""
    svc = RevenueAnalysisService(tmp_path / "a3_src.db")
    before = svc.engine.check_sources("202609")
    assert before["has_delivery_report"] is False
    assert before["delivery_report_generated_at"] is None

    _reg_delivery(svc.meta_db_path, "202609")
    after = svc.engine.check_sources("202609")
    assert after["has_delivery_report"] is True
    assert after["delivery_report_generated_at"] is not None
