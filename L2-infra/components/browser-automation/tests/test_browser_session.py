#!/usr/bin/env python3
"""browser_session.py 单测（不启真浏览器、不碰用户 Chrome）。

覆盖：
  - 引用计数 acquire/release
  - 单飞锁（BatchBusy）
  - 陈旧计数清理（PID 死亡 / 超时）
  - page_reset（mock adapter）
  - 上下文管理器
  - CLI status（--json）

运行：python3 -m pytest L2-infra/components/browser-automation/tests/test_browser_session.py -v
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from unittest import mock

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "browser_session.py"
spec = importlib.util.spec_from_file_location("browser_session", SCRIPT)
bs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bs)


@pytest.fixture(autouse=True)
def _temp_data_dir(tmp_path, monkeypatch):
    """隔离到临时目录，绝不碰真实 ~/.openclaw/data/chrome-profiles。"""
    data_dir = tmp_path / "chrome-profiles"
    data_dir.mkdir()
    monkeypatch.setattr(bs, "DATA_DIR", data_dir)
    monkeypatch.setattr(bs, "PROFILE_DIR", data_dir / "oa-live")
    monkeypatch.setattr(bs, "BATCH_LOCK_FILE", data_dir / "oa-live.batch.lock")
    monkeypatch.setattr(bs, "REFCOUNT_FILE", data_dir / "oa-live.refcount")
    yield data_dir


@pytest.fixture
def fake_adapter_cls(monkeypatch):
    """mock BrowserAdapter，避免真实 CDP/Playwright。"""
    created = []

    class FakeAdapter:
        def __init__(self, headless=False):
            self.headless = headless
            self.launch_calls = []
            self.close_calls = 0
            self.navigate_calls = []
            created.append(self)

        def launch(self, cdp_url=None):
            self.launch_calls.append(cdp_url)
            if cdp_url is None:
                raise RuntimeError("need cdp_url")

        def close(self):
            self.close_calls += 1

        def navigate(self, url, wait_network_idle=True, timeout=30000):
            self.navigate_calls.append((url, wait_network_idle))

    fake_mod = type(sys)("fake_ba_mod")
    fake_mod.BrowserAdapter = FakeAdapter
    # 注入到 bs 的 import 路径
    monkeypatch.setitem(sys.modules, "bdms", type(sys)("bdms"))
    monkeypatch.setitem(sys.modules, "bdms.modules", type(sys)("bdms.modules"))
    monkeypatch.setitem(sys.modules, "bdms.modules.integration", type(sys)("bdms.modules.integration"))
    monkeypatch.setitem(sys.modules, "bdms.modules.integration.adapters", type(sys)("bdms.modules.integration.adapters"))
    monkeypatch.setitem(sys.modules, "bdms.modules.integration.adapters.browser_adapter", fake_mod)
    return created


# ---------- 引用计数 ----------

def test_acquire_release_refcount(fake_adapter_cls):
    b = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    assert b.ref_count == 0
    ad = b.acquire()
    assert b.ref_count == 1
    assert ad is b._adapter
    b.release()
    assert b.ref_count == 0
    assert ad.close_calls == 1  # 归零才关


def test_acquire_reuses_connection(fake_adapter_cls):
    b = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    ad1 = b.acquire()
    ad2 = b.acquire()  # 同实例内重复 acquire 复用
    assert ad1 is ad2
    assert len(fake_adapter_cls) == 1  # 只建一个 adapter
    assert len(ad1.launch_calls) == 1  # 只 launch 一次
    b.release()


def test_refcount_persists_across_instances(fake_adapter_cls):
    """引用计数写入文件后，另一实例能读到（跨进程共享的持久化验证）。"""
    b1 = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    b1.acquire()
    assert bs.REFCOUNT_FILE.exists()
    b2 = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    assert b2.ref_count == 1  # 从文件读到，非内存
    b1.release()
    assert not bs.REFCOUNT_FILE.exists()  # 归零清理


def test_release_only_closes_at_zero(fake_adapter_cls):
    b = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    ad = b.acquire()
    b.release()  # 归零
    b.release()  # 再 release 不应再 close
    assert ad.close_calls == 1


# ---------- 单飞 ----------

def test_single_flight_blocks_second_batch(fake_adapter_cls):
    b1 = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    b1.acquire()
    try:
        b2 = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
        with pytest.raises(bs.BatchBusy):
            b2.acquire()
    finally:
        b1.release()


def test_no_single_flight_allows_second(fake_adapter_cls):
    b1 = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333", single_flight=False)
    b1.acquire()
    try:
        b2 = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333", single_flight=False)
        ad2 = b2.acquire()  # 不应抛
        assert ad2 is not None
        b2.release()
    finally:
        b1.release()


def test_batch_lock_prevents_concurrent(fake_adapter_cls):
    """两个 BrowserBatch 实例并发 acquire：第二个应 BatchBusy。"""
    b1 = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    b1.acquire()
    b2 = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    with pytest.raises(bs.BatchBusy):
        b2.acquire()
    b1.release()


# ---------- 陈旧计数清理 ----------

def test_stale_dead_pid_cleaned(fake_adapter_cls):
    # 写入一个「死 PID + 非零计数」的陈旧状态
    bs._write_refcount(3, 999999, time.time())
    assert bs._is_stale(bs._read_refcount()) is True
    b = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    ad = b.acquire()  # 应清理陈旧后正常获取
    assert ad is not None
    b.release()


def test_stale_timeout_cleaned(fake_adapter_cls):
    bs._write_refcount(3, os.getpid(), time.time() - bs.REFCOUNT_STALE_SEC - 10)
    assert bs._is_stale(bs._read_refcount()) is True
    b = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    b.acquire()
    b.release()


def test_live_count_not_stale(fake_adapter_cls):
    bs._write_refcount(2, os.getpid(), time.time())
    assert bs._is_stale(bs._read_refcount()) is False


# ---------- page_reset ----------

def test_page_reset_navigates_about_blank(fake_adapter_cls):
    b = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    ad = b.acquire()
    b.page_reset()
    assert ("about:blank", False) in ad.navigate_calls
    b.release()


def test_page_reset_noop_without_connection():
    b = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    b.page_reset()  # 不应抛
    assert b._adapter is None


# ---------- 上下文管理器 ----------

def test_context_manager_acquires_and_releases(fake_adapter_cls):
    with bs.BrowserBatch(cdp_url="http://127.0.0.1:9333") as b:
        assert b.ref_count >= 1
        assert b._adapter is not None
    assert b.ref_count == 0


def test_context_manager_releases_on_exception(fake_adapter_cls):
    b = None
    with pytest.raises(RuntimeError):
        with bs.BrowserBatch(cdp_url="http://127.0.0.1:9333") as batch:
            b = batch
            raise RuntimeError("boom")
    assert b.ref_count == 0


# ---------- acquire 失败 ----------

def test_acquire_fails_without_bdms(fake_adapter_cls, monkeypatch):
    # 移除 bdms mock，模拟 ImportError
    monkeypatch.setitem(sys.modules, "bdms.modules.integration.adapters.browser_adapter", None)
    b = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    with pytest.raises(bs.BatchError):
        b.acquire()


def test_acquire_cdp_failure_rolls_back_refcount(monkeypatch):
    class FailAdapter:
        def __init__(self, headless=False): pass
        def launch(self, cdp_url=None): raise RuntimeError("cdp down")
    fake_mod = type(sys)("fake_mod")
    fake_mod.BrowserAdapter = FailAdapter
    monkeypatch.setitem(sys.modules, "bdms", type(sys)("bdms"))
    monkeypatch.setitem(sys.modules, "bdms.modules", type(sys)("m"))
    monkeypatch.setitem(sys.modules, "bdms.modules.integration", type(sys)("i"))
    monkeypatch.setitem(sys.modules, "bdms.modules.integration.adapters", type(sys)("a"))
    monkeypatch.setitem(sys.modules, "bdms.modules.integration.adapters.browser_adapter", fake_mod)

    b = bs.BrowserBatch(cdp_url="http://127.0.0.1:9333")
    with pytest.raises(bs.BatchError):
        b.acquire()
    assert b.ref_count == 0  # 失败回滚


# ---------- CLI ----------

def test_cli_status_json(monkeypatch, capsys):
    rc = bs.main(["status", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert "ref_count" in out
    assert "cdp_available" in out


def test_cli_release_stale(monkeypatch, capsys):
    bs._write_refcount(5, 999999, time.time())
    rc = bs.main(["release"])
    assert rc == 0
    assert not bs.REFCOUNT_FILE.exists()


def test_cli_close_cleans(monkeypatch, capsys):
    bs._write_refcount(5, os.getpid(), time.time())
    rc = bs.main(["close"])
    assert rc == 0
    assert not bs.REFCOUNT_FILE.exists()
