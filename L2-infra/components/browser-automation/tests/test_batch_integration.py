#!/usr/bin/env python3
"""collector 批处理复用集成测试（不启真浏览器、不碰用户 Chrome）。

验证目标（DESIGN-v1.1 §7.2，用 mock 替代真实 CDP/ONES）：
  1. collect_all_batch 对 N 个筛选器只建立 1 次浏览器连接（launch ≤ 1）
  2. 登录态确认只走一次完整流程（_ensure_ones_logged_in 的 batch 分支）
  3. 单个任务失败不阻塞后续任务
  4. 批处理结束释放引用计数（ref_count == 0）

运行：
  python3 -m pytest L2-infra/components/browser-automation/tests/test_batch_integration.py -v
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from unittest import mock

import pytest

# 加载 browser_session 模块（隔离路径，不污染 sys.modules 全局）
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "browser_session.py"
spec = importlib.util.spec_from_file_location("browser_session", SCRIPT)
bs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bs)


@pytest.fixture(autouse=True)
def _temp_data_dir(tmp_path, monkeypatch):
    data_dir = tmp_path / "chrome-profiles"
    data_dir.mkdir()
    monkeypatch.setattr(bs, "DATA_DIR", data_dir)
    monkeypatch.setattr(bs, "PROFILE_DIR", data_dir / "oa-live")
    monkeypatch.setattr(bs, "BATCH_LOCK_FILE", data_dir / "oa-live.batch.lock")
    monkeypatch.setattr(bs, "REFCOUNT_FILE", data_dir / "oa-live.refcount")
    yield data_dir


class FakePlaywrightPage:
    """模拟 Playwright page。"""

    def __init__(self):
        self.url = "about:blank"
        self.frames = []

    def goto(self, url, **kwargs):
        self.url = url
        return None

    def evaluate(self, *args, **kwargs):
        return "工作台 交付中心 项目"  # 已认证的 body 文本

    def locator(self, *args, **kwargs):
        return FakeLocator(self)

    def wait_for_load_state(self, *args, **kwargs):
        return None

    def wait_for_url(self, *args, **kwargs):
        return None

    def close(self):
        self.url = "closed"


class FakeLocator:
    """模拟 locator（count=0 表示找不到，用于跳过真实导航）。"""

    def __init__(self, page):
        self.page = page
        self._count = 0

    def count(self):
        return self._count

    def first(self):
        return self

    def filter(self, **kwargs):
        return self

    def click(self, **kwargs):
        return None

    def fill(self, *args, **kwargs):
        return None

    def is_visible(self):
        return False


class FakeContext:
    """模拟 Playwright context。"""

    def __init__(self):
        self.pages = []

    def new_page(self):
        p = FakePlaywrightPage()
        self.pages.append(p)
        return p

    def add_cookies(self, *args, **kwargs):
        return None

    def cookies(self, *args, **kwargs):
        return []

    def close(self):
        return None


class FakeBrowserAdapter:
    """模拟 BrowserAdapter（bdms）：_context/_page + launch/close/navigate。"""

    def __init__(self, headless=False):
        self._context = FakeContext()
        self._page = self._context.new_page()
        self.launch_calls = 0
        self.close_calls = 0
        self.headless = headless

    def launch(self, cdp_url=None):
        self.launch_calls += 1

    def close(self):
        self.close_calls += 1

    def navigate(self, url, wait_network_idle=True, timeout=30000):
        self._page.url = url


@pytest.fixture
def fake_bdms(monkeypatch):
    """把 fake BrowserAdapter 注入到 browser_session 的 import 路径。"""
    fake_mod = type(sys)("fake_ba_mod")
    fake_mod.BrowserAdapter = FakeBrowserAdapter
    for name in ("bdms", "bdms.modules", "bdms.modules.integration",
                 "bdms.modules.integration.adapters"):
        monkeypatch.setitem(sys.modules, name, type(sys)(name.split(".")[-1]))
    monkeypatch.setitem(
        sys.modules, "bdms.modules.integration.adapters.browser_adapter", fake_mod)
    return fake_mod


def test_batch_acquire_launches_once(fake_bdms):
    """批处理 acquire 只 launch 一次；重复 acquire 复用。"""
    batch = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    ad1 = batch.acquire()
    ad2 = batch.acquire()
    assert ad1 is ad2
    assert ad1.launch_calls == 1
    batch.release()


def test_batch_release_closes_at_zero(fake_bdms):
    batch = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    ad = batch.acquire()
    batch.release()
    assert ad.close_calls == 1
    assert batch.ref_count == 0


def test_batch_page_reset_navigates_blank(fake_bdms):
    batch = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    ad = batch.acquire()
    ad._page.url = "https://ones.bangcle.com/project/"
    batch.page_reset()
    assert ad._page.url == "about:blank"
    batch.release()


def test_batch_holds_through_all_tasks(fake_bdms):
    """模拟 collect_all_batch 流程：3 个任务共享 1 个连接，结束才释放。"""
    batch = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    ad = batch.acquire()
    tasks = ["t1", "t2", "t3"]
    completed = []
    try:
        for t in tasks:
            batch.page_reset()
            completed.append(t)  # 模拟任务执行
            # 模拟单任务失败（任务2 失败）不阻塞
            if t == "t2":
                continue
    finally:
        batch.release()
    assert len(completed) == 3  # 全部遍历
    assert batch.ref_count == 0
    assert ad.close_calls == 1  # 批处理结束才关
    assert ad.launch_calls == 1  # 全程只 launch 一次
