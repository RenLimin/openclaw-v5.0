#!/usr/bin/env python3
"""浏览器批处理会话（引用计数 + 单飞 + 页面重置）——避免频繁登录。

背景（缺口 2026-12-20，DESIGN-v1.1）：
  collector 层每次采集都 launch → login → close，N 个任务 = N 次登录。
  本模块提供「批处理会话」：同一 CDP 实例、同一 context、同一 page，
  循环复用；引用计数归零才关闭，登录次数 ≤ 1。

契约（对齐 DESIGN-v1.1 §3.1）：
  - 单飞：同一 profile 同时只允许一个批处理（fcntl.flock 排他锁，进程崩溃自动释放）
  - 引用计数：持久化到 <profile>.refcount（防进程崩溃残留；acquire 时清理陈旧）
  - 复用：acquire() 首次建立 CDP 连接（connect_over_cdp 9333），返回 adapter
  - 页面重置：page_reset() 导航到 about:blank，清上一任务 SPA 状态
  - 用后即关：release() 计数归零 → close CDP 连接（遵守「用后即关」红线）
  - 不碰用户 Chrome：只连 ensure_chrome.py 管理的专用实例（CDP 9333）

用法：
  # 上下文管理器（推荐）
  with browser_batch() as batch:
      for f in FILTERS:
          batch.page_reset()
          collector.collect(f["name"], adapter=batch.adapter)

  # 手动
  batch = BrowserBatch()
  adapter = batch.acquire()
  try:
      ...
  finally:
      batch.release()

退出码：acquire 0=成功；1=失败（无 Chrome / CDP 不可用 / 单飞冲突）
"""
from __future__ import annotations

import fcntl
import json
import os
import signal
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

# ---------- 端口依赖（W7-C 2027-01-02：依赖反转，删除 L2→L4 反向 sys.path）----------
# 原硬编码注入 L4-proprietary/components/bdms/src 引 BrowserAdapter（L2→L4 违规）。
# 现改经 ports.py 的 BrowserPort 契约：默认 CdpBrowser（L2 自包含），
# 或 BROWSER_ADAPTER_FACTORY 环境变量延迟 import L4 注入实现（DIP）。
try:
    from .ports import load_adapter_factory  # 包导入（scripts 为包时）
    _PORTS_LOADED = True
except ImportError:
    try:
        from ports import load_adapter_factory  # 裸导入（scripts 已在 sys.path，collectors 用法）
        _PORTS_LOADED = True
    except ImportError:
        # 隔离加载（tests 用 spec_from_file_location）无包上下文：最小回退（默认 CdpBrowser 内联）
        def load_adapter_factory():
            import os
            spec = os.environ.get("BROWSER_ADAPTER_FACTORY", "").strip()
            if not spec:
                from ports import CdpBrowser  # 同目录模块（隔离加载时由测试 fixture 注入）
                return CdpBrowser
            mod_name, _, attr = spec.partition(":")
            import importlib
            try:
                return getattr(importlib.import_module(mod_name), attr)
            except Exception:
                from ports import CdpBrowser
                return CdpBrowser
        _PORTS_LOADED = True

# ---------- 常量（与 ensure_chrome.py 对齐，可被测试 monkeypatch）----------
DATA_DIR = Path.home() / ".openclaw" / "data" / "chrome-profiles"
PROFILE_DIR = DATA_DIR / "oa-live"
CDP_URL = os.environ.get("ONES_CDP_URL", "http://127.0.0.1:9333")
CDP_PORT = int(os.environ.get("ONES_CDP_PORT", "9333"))

BATCH_LOCK_FILE = DATA_DIR / "oa-live.batch.lock"
REFCOUNT_FILE = DATA_DIR / "oa-live.refcount"
REFCOUNT_STALE_SEC = 3600  # 超过 1 小时且持有者 PID 不存活 → 视为陈旧
LOCK_TIMEOUT = float(os.environ.get("BATCH_LOCK_TIMEOUT", "30"))


class BatchBusy(RuntimeError):
    """已有批处理持有该 profile（单飞冲突）。"""


class BatchError(RuntimeError):
    """批处理会话失败。"""


def _read_refcount() -> dict:
    """读取持久化引用计数。返回 {count, pid, ts}；无则 {count:0}。"""
    try:
        if REFCOUNT_FILE.exists():
            return json.loads(REFCOUNT_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return {"count": 0, "pid": 0, "ts": 0}


def _write_refcount(count: int, pid: int, ts: float) -> None:
    REFCOUNT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REFCOUNT_FILE.write_text(
        json.dumps({"count": count, "pid": pid, "ts": ts}),
        encoding="utf-8",
    )
    try:
        os.chmod(REFCOUNT_FILE, 0o600)
    except OSError:
        pass


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _is_stale(info: dict) -> bool:
    """陈旧判定：无计数 / PID 不存活 / 超时。"""
    if info.get("count", 0) <= 0:
        return True
    if not _pid_alive(int(info.get("pid", 0))):
        return True
    if time.time() - float(info.get("ts", 0)) > REFCOUNT_STALE_SEC:
        return True
    return False


class BrowserBatch:
    """批处理会话：同一 CDP 实例 + 同一 context + 同一 page，循环复用。

    生命周期：
      batch = BrowserBatch(cdp_url="http://127.0.0.1:9333")
      adapter = batch.acquire()       # 首次建立 CDP 连接，返回 adapter
      try:
          for task in tasks:
              batch.page_reset()      # 清上一任务 SPA 状态
              task.run(adapter)
      finally:
          batch.release()              # 计数归零才 close

    并发安全：
      - fcntl.flock 排他锁串行化 acquire（单飞；进程崩溃自动释放）
      - 引用计数持久化，跨进程共享；release 归零才关闭
    """

    def __init__(self, cdp_url: Optional[str] = None,
                 lock_timeout: float = LOCK_TIMEOUT,
                 single_flight: bool = True,
                 adapter_factory: Optional[Any] = None):
        self._cdp_url = cdp_url or CDP_URL
        self._lock_timeout = lock_timeout
        self._single_flight = single_flight
        self._adapter_factory = adapter_factory  # 延迟到 acquire() 解析（status/close 等 CLI 操作无需 adapter）
        self._lock_fp = None
        self._adapter = None
        self._owns_connection = False
        self._old_sigterm = None
        self._old_sigint = None

    def _install_signal_handlers(self) -> None:
        """捕获 SIGTERM/SIGINT，确保 release 执行（防引用计数泄漏）。"""
        try:
            self._old_sigterm = signal.getsignal(signal.SIGTERM)
            self._old_sigint = signal.getsignal(signal.SIGINT)

            def _handler(signum, frame):
                # 先 release（计数归零才关连接），再恢复默认行为
                try:
                    self.release()
                except Exception:
                    pass
                if signum == signal.SIGTERM:
                    os._exit(128 + signum)
                else:
                    # SIGINT：抛 KeyboardInterrupt 让上层 finally 继续
                    raise KeyboardInterrupt()

            signal.signal(signal.SIGTERM, _handler)
            signal.signal(signal.SIGINT, _handler)
        except (ValueError, OSError):
            # 非主线程无法安装 handler，静默跳过
            pass

    def _restore_signal_handlers(self) -> None:
        try:
            if self._old_sigterm:
                signal.signal(signal.SIGTERM, self._old_sigterm)
            if self._old_sigint:
                signal.signal(signal.SIGINT, self._old_sigint)
        except (ValueError, OSError):
            pass

    # --- 引用计数（持久化）---

    @property
    def ref_count(self) -> int:
        return int(_read_refcount().get("count", 0))

    def _inc_ref(self) -> int:
        info = _read_refcount()
        if _is_stale(info):
            info = {"count": 0, "pid": 0, "ts": 0}
        count = int(info.get("count", 0)) + 1
        _write_refcount(count, os.getpid(), time.time())
        return count

    def _dec_ref(self) -> int:
        info = _read_refcount()
        count = max(0, int(info.get("count", 0)) - 1)
        if count == 0:
            try:
                REFCOUNT_FILE.unlink()
            except OSError:
                pass
        else:
            _write_refcount(count, os.getpid(), time.time())
        return count

    # --- 单飞锁 ---

    def _acquire_lock(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._lock_fp = open(BATCH_LOCK_FILE, "w")
        # 单飞 = 排他锁（同时只允许一个批处理）；非单飞 = 共享锁（可共存）
        lock_type = fcntl.LOCK_SH if not self._single_flight else fcntl.LOCK_EX
        try:
            fcntl.flock(self._lock_fp, lock_type | fcntl.LOCK_NB)
        except OSError as exc:
            self._lock_fp.close()
            self._lock_fp = None
            raise BatchBusy(
                f"已有批处理持有 {PROFILE_DIR.name}（单飞锁 {BATCH_LOCK_FILE}）"
            ) from exc
        # 锁内二次确认引用计数（可能在等锁期间已被清理）
        info = _read_refcount()
        if not _is_stale(info) and int(info.get("count", 0)) > 0 and self._single_flight:
            # 单飞：已有活跃引用且非本进程 → 拒绝
            if int(info.get("pid", 0)) != os.getpid():
                fcntl.flock(self._lock_fp, fcntl.LOCK_UN)
                self._lock_fp.close()
                self._lock_fp = None
                raise BatchBusy(
                    f"已有活跃批处理（pid={info.get('pid')}，ref={info.get('count')}）"
                )

    def _release_lock(self) -> None:
        if self._lock_fp:
            try:
                fcntl.flock(self._lock_fp, fcntl.LOCK_UN)
            except OSError:
                pass
            self._lock_fp.close()
            self._lock_fp = None

    # --- 核心 ---

    def acquire(self):
        """获取 adapter（首次建立 CDP 连接）。返回 BrowserAdapter。"""
        self._install_signal_handlers()
        self._acquire_lock()
        try:
            count = self._inc_ref()
        except Exception:
            self._release_lock()
            raise

        if self._adapter is not None:
            return self._adapter

        # 首次：建立 CDP 连接（W7-C：经 BrowserPort 契约 factory 注入，默认 CdpBrowser）
        try:
            factory = self._adapter_factory or load_adapter_factory()
            adapter = factory(headless=False)
        except Exception as exc:
            self._dec_ref()
            self._release_lock()
            raise BatchError(
                f"无法实例化浏览器适配器（需配置 BROWSER_ADAPTER_FACTORY 或默认 CdpBrowser）: {exc}"
            ) from exc

        try:
            adapter.launch(cdp_url=self._cdp_url)
        except Exception as exc:
            self._dec_ref()
            self._release_lock()
            raise BatchError(f"CDP 连接失败（{self._cdp_url}）: {exc}") from exc

        self._adapter = adapter
        self._owns_connection = True
        return adapter

    def page_reset(self) -> None:
        """重置页面状态（清上一任务 SPA 残留）。无连接则静默。"""
        if self._adapter is None:
            return
        try:
            self._adapter.navigate("about:blank", wait_network_idle=False, timeout=15000)
        except Exception:
            pass

    def release(self) -> None:
        """释放引用；计数归零才关闭 CDP 连接。"""
        if not self._owns_connection:
            self._release_lock()
            self._restore_signal_handlers()
            return
        try:
            remaining = self._dec_ref()
        finally:
            if remaining == 0 and self._adapter is not None:
                try:
                    self._adapter.close()
                except Exception:
                    pass
                self._adapter = None
                self._owns_connection = False
        self._release_lock()
        self._restore_signal_handlers()

    def close(self) -> None:
        """强制关闭（忽略引用计数）。仅用于异常恢复。"""
        if self._adapter is not None:
            try:
                self._adapter.close()
            except Exception:
                pass
            self._adapter = None
            self._owns_connection = False
        try:
            if REFCOUNT_FILE.exists():
                REFCOUNT_FILE.unlink()
        except OSError:
            pass
        self._release_lock()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *args):
        self.release()
        return False


@contextmanager
def browser_batch(cdp_url: Optional[str] = None,
                  lock_timeout: float = LOCK_TIMEOUT,
                  single_flight: bool = True):
    """上下文管理器：退出即 release。"""
    batch = BrowserBatch(cdp_url=cdp_url, lock_timeout=lock_timeout,
                         single_flight=single_flight)
    batch.acquire()
    try:
        yield batch
    finally:
        batch.release()


# ---------- CLI ----------

def _probe_cdp(timeout: float = 2.0) -> bool:
    import urllib.request
    try:
        with urllib.request.urlopen(f"{CDP_URL}/json/version", timeout=timeout) as r:
            return bool(r.read().strip())
    except Exception:
        return False


def main(argv: Optional[list] = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="浏览器批处理会话（引用计数 + 单飞）")
    ap.add_argument("action", nargs="?", default="status",
                    choices=["status", "acquire", "release", "reset", "close"])
    ap.add_argument("--cdp-url", default=CDP_URL)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.action == "status":
        info = _read_refcount()
        stale = _is_stale(info)
        out = {
            "cdp_url": args.cdp_url,
            "cdp_available": _probe_cdp(),
            "ref_count": info.get("count", 0),
            "holder_pid": info.get("pid", 0),
            "stale": stale,
            "lock_file": str(BATCH_LOCK_FILE),
            "refcount_file": str(REFCOUNT_FILE),
        }
        if args.json:
            print(json.dumps(out, ensure_ascii=False))
        else:
            print(f"CDP 可用={out['cdp_available']} ref_count={out['ref_count']} "
                  f"holder_pid={out['holder_pid']} stale={out['stale']}")
        return 0

    if args.action == "acquire":
        try:
            with browser_batch(cdp_url=args.cdp_url) as b:
                if args.json:
                    print(json.dumps({"acquired": True, "ref_count": b.ref_count}))
                else:
                    print(f"✅ 已获取批处理会话（ref_count={b.ref_count}）")
                # 持有直到用户 Ctrl-C（演示用）
                try:
                    while True:
                        time.sleep(1)
                except KeyboardInterrupt:
                    pass
            return 0
        except (BatchBusy, BatchError) as e:
            print(f"❌ {e}")
            return 1

    if args.action == "release":
        # 无持久化连接可关（每次 CLI 独立进程）；仅清理陈旧计数
        info = _read_refcount()
        if _is_stale(info):
            try:
                REFCOUNT_FILE.unlink()
            except OSError:
                pass
            print("✅ 已清理陈旧引用计数")
            return 0
        print(f"ref_count={info.get('count', 0)}（非本进程持有，未改动）")
        return 0

    if args.action == "reset":
        # 清页面状态需要活跃连接；CLI 无连接，仅报告
        print("ℹ️  reset 需在活跃批处理内调用 batch.page_reset()")
        return 0

    if args.action == "close":
        b = BrowserBatch(cdp_url=args.cdp_url)
        b.close()
        print("✅ 已强制关闭并清理引用计数")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
