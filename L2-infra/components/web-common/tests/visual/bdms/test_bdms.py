"""
BDMS 页面视觉回归测试用例
"""

import pytest
import sys
import os
sys.path.insert(0, os.path.abspath('/Users/bangcle/.openclaw/workspace/L2-infra/components/web-common/tests/visual'))
from base import VisualTestBase


class TestBDMSDashboard(VisualTestBase):
    """BDMS 仪表盘页面测试"""
    url = "http://127.0.0.1:8000/"
    viewport = (1440, 900)
    threshold = 0.001
    wait_for_selector = "body"

    def test_dashboard(self, page):
        self.assert_visual_match(page, "dashboard")


class TestBDMSDashView(VisualTestBase):
    """BDMS 仪表盘视图页面测试"""
    url = "http://127.0.0.1:8000/dashboard"
    viewport = (1440, 900)
    threshold = 0.001
    wait_for_selector = "body"

    def test_dashview(self, page):
        self.assert_visual_match(page, "dashview")


class TestBDMSMasterData(VisualTestBase):
    """BDMS 主数据页面测试"""
    url = "http://127.0.0.1:8000/master-data"
    viewport = (1440, 900)
    threshold = 0.001
    wait_for_selector = "body"

    def test_masterdata(self, page):
        self.assert_visual_match(page, "masterdata")


class TestBDMSReport(VisualTestBase):
    """BDMS 报表页面测试"""
    url = "http://127.0.0.1:8000/report"
    viewport = (1440, 900)
    threshold = 0.001
    wait_for_selector = "body"

    def test_report(self, page):
        self.assert_visual_match(page, "report")


class TestBDMSRevenue(VisualTestBase):
    """BDMS 收入页面测试"""
    url = "http://127.0.0.1:8000/revenue"
    viewport = (1440, 900)
    threshold = 0.001
    wait_for_selector = "body"
    settle_time = 1.5  # 等待 Chart.js 动画完成
    mask_selectors = ["canvas"]  # Chart.js 抗锯齿渲染有随机性，mask 图表区

    def test_revenue(self, page):
        self.assert_visual_match(page, "revenue")


class TestBDMSRevenueCompare(VisualTestBase):
    """BDMS 收入对比页面测试"""
    url = "http://127.0.0.1:8000/revenue/compare"
    viewport = (1440, 900)
    threshold = 0.001
    wait_for_selector = "body"
    settle_time = 1.5
    mask_selectors = ["canvas"]  # Chart.js 抗锯齿渲染有随机性，mask 图表区

    def test_revenue_compare(self, page):
        self.assert_visual_match(page, "revenuecompare")


class TestBDMSSettings(VisualTestBase):
    """BDMS 设置页面测试"""
    url = "http://127.0.0.1:8000/settings"
    viewport = (1440, 900)
    threshold = 0.001
    wait_for_selector = "body"

    def test_settings(self, page):
        self.assert_visual_match(page, "settings")


class TestBDMSError(VisualTestBase):
    """BDMS 错误页（404 是预期状态，允许截基准图）"""
    url = "http://127.0.0.1:8000/nonexistent-page"
    viewport = (1440, 900)
    threshold = 0.001
    wait_for_selector = "body"
    allowed_status_codes = {200, 404}

    def test_error(self, page):
        self.assert_visual_match(page, "error")


class TestBDMSForecast(VisualTestBase):
    """BDMS 收入预估页面测试（五段式主表 + 穿透 modal）

    owner 2026-12-28：此前 bdms 视觉用例缺 /forecast，五段 UI 多次被指出
    按钮乱/白底/无独立窗体等问题却无回归兜底。此用例补齐覆盖缺口。
    动态内容（五段金额、月度图、AI 窗）用 mask + settle 抑制渲染随机性。
    """
    url = "http://127.0.0.1:8000/forecast"
    viewport = (1440, 900)
    threshold = 0.001
    wait_for_selector = "#fc-fivepart-body tr"
    settle_time = 2.0
    mask_selectors = ["canvas", "#fc-fivepart-body", "#fc-bridge-body", "#fc-lines-card", "#fc-ai-chat"]

    def test_forecast(self, page):
        self.assert_visual_match(page, "forecast")


class TestBDMSRevenueAnalysis(VisualTestBase):
    """BDMS 确收分析页面测试（补覆盖缺口）"""
    url = "http://127.0.0.1:8000/revenue-analysis"
    viewport = (1440, 900)
    threshold = 0.001
    wait_for_selector = "body"
    settle_time = 1.5
    mask_selectors = ["canvas"]

    def test_revenue_analysis(self, page):
        self.assert_visual_match(page, "revenueanalysis")
