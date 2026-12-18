"""源门禁测试 — generate_with_job 在 service 层的 fail-closed 与 job 终态。

2026-12-18 组件精简后契约（delivery_report 模块已下线，A3「先编制交付月报」门移除）：
  - 经核对 ra 计算只读 rr_ 宽表（预算执行表 + 计划确收底稿），从不读交付月报明细；
  - generate_with_job 三模式（auto/read/regenerate）宽表缺失 → 落 job failed/progress=0，
    含原因（不得静默 running）；auto/regenerate 抛 ImportError_，read 抛 ValueError；
  - check_sources 只暴露 has_budget / has_draft（无 has_delivery_report）。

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


@pytest.mark.parametrize("mode", [MODE_AUTO, MODE_REGENERATE])
def test_generate_with_job_fail_closed_without_wide_data(tmp_path, mode):
    """auto/regenerate 缺宽表：抛 ImportError_，job 落 failed/progress=0。"""
    svc = RevenueAnalysisService(tmp_path / "a3_job.db")
    job_id = _make_job(svc.meta_db_path, "202609", mode)

    with pytest.raises(ImportError_) as ei:
        svc.generate_with_job(job_id, "202609", mode)
    assert "宽表数据缺失" in str(ei.value)

    job = _job(svc.meta_db_path, job_id)
    assert job["status"] == "failed"
    assert job["progress"] == 0
    assert "宽表数据缺失" in (job["message"] or "")
    assert job["finished_at"] is not None


def test_generate_with_job_read_no_data_failed(tmp_path):
    """无确收数据，read 模式 → failed/progress=0（不伪造）。"""
    svc = RevenueAnalysisService(tmp_path / "a3_read.db")
    job_id = _make_job(svc.meta_db_path, "202609", MODE_READ)

    with pytest.raises(ValueError) as ei:
        svc.generate_with_job(job_id, "202609", MODE_READ)
    assert "无数据可读" in str(ei.value)

    job = _job(svc.meta_db_path, job_id)
    assert job["status"] == "failed"
    assert job["progress"] == 0
    assert "无数据可读" in (job["message"] or "")


def test_check_sources_only_wide_sheets(tmp_path):
    """check_sources 只暴露宽表依赖明细（budget/draft），无 delivery_report 字段。"""
    svc = RevenueAnalysisService(tmp_path / "a3_src.db")
    src = svc.engine.check_sources("202609")
    assert src["has_budget"] is False
    assert src["has_draft"] is False
    assert "has_delivery_report" not in src
    assert "delivery_report_generated_at" not in src
    assert svc.engine.sources_available("202609") is False
