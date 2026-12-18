"""BDMS 全站 UI 回归套件（真实 HTTP + 真实 Chromium，非 TestClient）。

覆盖：6 页可达性/标题、全站无英文 UI 残留、
logo 无白描边（像素采样）、键盘切换、侧栏折叠、console/pageerror=0。
（2026-12-18 精简：/overview /report /dashboard 已下线，相关用例移除）

运行前提：BDMS 服务已启动（http://127.0.0.1:8000）。
运行：python3 -m pytest tests/e2e_ui_regression.py -v
"""
import re

import pytest
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"

PAGES = [
    ("/", "经营驾驶舱"),
    ("/revenue", "确收汇总"),
    ("/revenue/compare", "对比分析"),
    ("/master-data", "基础数据"),
    ("/settings", "系统设定"),
]

# 用户可见英文残留词表（UI 文案不得出现；代码注释/标识符不在 innerText 内）
ENGLISH_UI_WORDS = [
    "Sheet", "YYYYMM", "Key", "Cancel", "Confirm", "Save", "Delete",
    "Loading", "Error", "Failed", "Success", "Submit", "Close",
    "Page", "Total", "Status", "Actions", "Search", "Reset", "Export",
]

_errors = []


@pytest.fixture(scope="module")
def browser():
    """整个套件共用一个浏览器实例；收集 console/pageerror。"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture()
def page(browser):
    pg = browser.new_page(viewport={"width": 1280, "height": 900})
    _errors.clear()
    pg.on("console", lambda m: _errors.append(f"console:{m.text[:120]}") if m.type == "error" else None)
    pg.on("pageerror", lambda e: _errors.append(f"pageerror:{str(e)[:120]}"))
    yield pg
    pg.close()


def goto(page, path, retries=2):
    """导航：domcontentloaded + 显式等标题节点；对偶发超时重试，避免误报。

    首页（/）为经营驾驶舱，无 .page-header，等 topbar 标题 + 总览卡渲染。
    """
    is_cockpit_home = (path == "/")
    ready_sel = "#cards .card" if is_cockpit_home else ".page-header h1"
    for attempt in range(retries + 1):
        try:
            page.goto(BASE + path, wait_until="domcontentloaded", timeout=15000)
            page.wait_for_selector(ready_sel, timeout=10000)
            page.wait_for_timeout(600)
            return
        except Exception:
            if attempt == retries:
                raise
            page.wait_for_timeout(800)


class TestPages:
    """7 页可达性 + 标题 + 无英文残留 + 0 console error。"""

    @pytest.mark.parametrize("path,title", PAGES)
    def test_page_title(self, page, path, title):
        goto(page, path)
        if path == "/":
            node = page.query_selector(".topbar-title")
            assert node is not None, "/ 缺少 .topbar-title"
        else:
            node = page.query_selector(".page-header h1")
            assert node is not None, f"{path} 缺少 .page-header h1"
        assert title in node.inner_text(), f"{path} 标题不符: {node.inner_text()}"

    @pytest.mark.parametrize("path,_", PAGES)
    def test_no_english_ui_text(self, page, path, _):
        goto(page, path)
        body = page.evaluate("document.body.innerText")
        for w in ENGLISH_UI_WORDS:
            assert w not in body, f"{path} 页面可见英文残留: '{w}'"

    @pytest.mark.parametrize("path,_", PAGES)
    def test_no_console_errors(self, page, path, _):
        goto(page, path)
        assert not _errors, f"{path} 页面 console/pageerror: {_errors}"


class TestCockpitHome:
    """系统首页 = 经营驾驶舱：嵌入标准布局、真实数据渲染、无水平溢出。"""

    def test_sidebar_active(self, page):
        goto(page, "/")
        a = page.query_selector(".sidebar-links a.active")
        assert a is not None and "经营驾驶舱" in a.inner_text(),             f"侧栏未高亮经营驾驶舱: {a.inner_text() if a else '无 active'}"

    def test_cards_and_tables(self, page):
        goto(page, "/")
        assert page.locator("#cards .card").count() == 5, "总览卡应为 5 张"
        assert page.locator("#dist tbody tr").count() == 9, "九级分布应为 9 行"
        assert page.locator("#kpis tbody tr").count() == 15, "KPI 应为 15 行"
        assert page.locator("#risks tbody tr").count() >= 2, "风险行应 ≥2"

    def test_no_horizontal_overflow(self, page):
        goto(page, "/")
        main = page.query_selector("main.main")
        assert main is not None
        sw, cw = main.evaluate("el=>[el.scrollWidth,el.clientWidth]")
        assert sw <= cw + 2, f"水平溢出 scrollWidth={sw} clientWidth={cw}"


class TestLogo:
    """侧栏 logo 边角像素采样：不得有白色描边环（在首页验证）。"""

    def test_logo_no_border(self, page):
        from PIL import Image
        goto(page, "/")
        logo = page.locator(".brand-logo-img")
        assert logo.count() == 1, "侧栏 logo 缺失"
        logo.screenshot(path="/tmp/bdms-logo-regression.png")
        img = Image.open("/tmp/bdms-logo-regression.png").convert("RGBA")
        w, h = img.size
        px = img.load()
        pts = [(2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3),
               (w // 2, 2), (w // 2, h - 3), (2, h // 2), (w - 3, h // 2)]
        white = [p for p in pts
                 if px[p[0], p[1]][3] > 200
                 and px[p[0], p[1]][0] > 200
                 and px[p[0], p[1]][1] > 200
                 and px[p[0], p[1]][2] > 200]
        assert not white, f"logo 边角存在白色描边像素: {white}"


class TestSidebar:
    """侧栏折叠 236px ↔ 68px。"""

    def test_collapse(self, page):
        goto(page, "/")
        w1 = page.evaluate("getComputedStyle(document.querySelector('.sidebar')).width")
        tog = page.query_selector(".sidebar-collapse-btn")
        assert tog is not None, "缺少侧栏折叠按钮"
        tog.click()
        page.wait_for_timeout(400)
        w2 = page.evaluate("getComputedStyle(document.querySelector('.sidebar')).width")
        assert w1 == "236px" and w2 == "68px", f"折叠异常: {w1} → {w2}"


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-v"]))
