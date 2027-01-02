#!/usr/bin/env python3
"""L2 浏览器端口契约（BrowserPort）+ Playwright-CDP 默认实现。

W7-C（2027-01-02）依赖反转：L2 browser-automation 不再硬编码 sys.path 指向
L4 bdms/src 引 BrowserAdapter（原 L2→L4 反向依赖）。改为：
  - 本模块定义 BrowserPort Protocol（launch/navigate/close + context/page 属性）
  - 提供无业务语义的 Playwright-CDP 默认实现 CdpBrowser
  - browser_session 经 factory 注入：默认 CdpBrowser，或环境变量
    BROWSER_ADAPTER_FACTORY='module:callable' 延迟 import L4 实现（DIP）

契约对齐 bdms BrowserAdapter 实际使用面（browser_session 只用到）：
  launch(cdp_url: str|None)、navigate(url, wait_network_idle=True, timeout=30000)、close()，
  以及 context/page 属性（下游 collector 用 getattr 兜底访问）。
"""
from __future__ import annotations

import json
import logging
import os
import urllib.request
from typing import Any, Optional, Protocol

logger = logging.getLogger(__name__)


class BrowserPort(Protocol):
    """L2 浏览器批处理端口契约（依赖反转，L4 实现结构性子类型）。"""

    def __init__(self, headless: bool = False) -> None: ...

    def launch(self, cdp_url: Optional[str] = None) -> None:
        """建立浏览器连接；cdp_url 为 None 时启动新实例。"""

    def navigate(self, url: str, wait_network_idle: bool = True,
                 timeout: int = 30000) -> None:
        """导航到 URL（等待 networkidle 可关）。"""

    def close(self) -> None:
        """关闭浏览器与 Playwright。"""

    @property
    def context(self) -> Any:
        """浏览器上下文（Playwright BrowserContext）。"""

    @property
    def page(self) -> Any:
        """当前页面（Playwright Page）。"""


class CdpBrowser:
    """Playwright-CDP 默认实现（纯通用，无业务语义）。

    复制自 bdms BrowserAdapter 的通用连接逻辑（connect_over_cdp + 0-page 兜底 +
    复用业务页），剔除 oa_*/ones_* 业务方法与 cookie 池。
    登录态由 ensure_chrome.py 管理的专用 Chrome profile 承载（CDP 复用即可）。
    """

    def __init__(self, headless: bool = False):
        self.headless = headless
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None

    def __enter__(self) -> "CdpBrowser":
        return self

    def __exit__(self, *args) -> None:
        self.close()

    # --- 契约面 ---

    def close(self) -> None:
        if self._browser:
            try:
                self._browser.close()
            except Exception:
                pass
        if self._playwright:
            try:
                self._playwright.stop()
            except Exception:
                pass

    def launch(self, cdp_url: Optional[str] = None) -> None:
        from playwright.sync_api import sync_playwright

        try:
            self._playwright = sync_playwright().start()
            env = {**os.environ, "NO_PROXY": "*", "no_proxy": "*"}

            if cdp_url:
                try:
                    # 0-page 兜底：裸 CDP 实例无活跃 page 时 connect_over_cdp 会
                    # setDownloadBehavior 失败 → 先探测 /json，0 page 则 PUT /json/new 开空白页
                    import urllib.request
                    try:
                        with urllib.request.urlopen(f"{cdp_url}/json", timeout=3) as r:
                            targets = json.load(r)
                        pages = [t for t in targets if t.get("type") == "page"]
                        if not pages:
                            req = urllib.request.Request(
                                f"{cdp_url}/json/new?about:blank", method="PUT")
                            urllib.request.urlopen(req, timeout=5).read()
                            logger.info("CDP 实例无活跃 page，已兜底开空白页")
                    except Exception as e:
                        logger.warning("CDP page 探测/兜底失败: %s", e)
                    self._browser = self._playwright.chromium.connect_over_cdp(cdp_url)
                    self._context = (self._browser.contexts[0]
                                     if self._browser.contexts
                                     else self._browser.new_context())
                except Exception as e:
                    logger.warning("CDP 连接失败，回退启动新浏览器: %s", e)
                    cdp_url = None
            if not cdp_url:
                self._browser = self._playwright.chromium.launch(
                    headless=self.headless,
                    args=(["--start-maximized", "--remote-debugging-port=9222"]
                          if not self.headless else []),
                    env=env,
                )
                self._context = self._browser.new_context(
                    accept_downloads=True,
                    viewport={"width": 1920, "height": 1080},
                )
            # 优先复用非空白业务页（保留登录态/路由），否则新建
            if cdp_url:
                existing = [p for p in self._context.pages
                            if p.url and p.url != "about:blank"]
                self._page = existing[0] if existing else self._context.new_page()
            else:
                self._page = self._context.new_page()
        except Exception:
            raise

    def navigate(self, url: str, wait_network_idle: bool = True,
                 timeout: int = 30000) -> None:
        if not self._page:
            raise RuntimeError("Browser not launched, call launch() first")
        self._page.goto(url, timeout=timeout)
        if wait_network_idle:
            self._page.wait_for_load_state("networkidle", timeout=min(timeout, 15000))

    @property
    def context(self) -> Any:
        return self._context

    @property
    def page(self) -> Any:
        return self._page


def load_adapter_factory() -> Any:
    """按 BROWSER_ADAPTER_FACTORY 环境变量解析 L4 注入的工厂。

    格式：'module.path:callable'，延迟 import（导入失败抛 BatchError 语义由调用方处理）。
    未配置 → 返回 CdpBrowser（L2 默认实现）。
    """
    spec = os.environ.get("BROWSER_ADAPTER_FACTORY", "").strip()
    if not spec:
        return CdpBrowser
    mod_name, _, attr = spec.partition(":")
    if not mod_name or not attr:
        raise ValueError(f"BROWSER_ADAPTER_FACTORY 格式应为 'module:callable': {spec!r}")
    import importlib
    mod = importlib.import_module(mod_name)
    factory = getattr(mod, attr)
    if not callable(factory):
        raise TypeError(f"{spec} 不是可调用对象")
    return factory
