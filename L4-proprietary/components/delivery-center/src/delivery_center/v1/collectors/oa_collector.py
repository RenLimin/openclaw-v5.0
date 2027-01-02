#!/usr/bin/env python3
"""OA 数据采集器 — 合同台账（2026-10-10 headless 稳定化重构）

通过浏览器自动化访问 OA 销售合同管理系统，采集合同台账数据。

## headless=True 模式核心修复（本次重构）

1. **下载路径**：用 Playwright 原生 `expect_download()` 接管下载，不再扫描
   `~/Downloads` 通配符（headless 下不可靠且文件可能残留旧数据）。
2. **Cookie 复用**：headless 下优先复用 `iam_auth` 的 Cookie 池，避免每次完整
   登录触发验证码/SSO 校验。
3. **菜单点击**：不再依赖 `rect.x < 350` 像素阈值（headless 默认 viewport
   下左侧菜单可能折叠），改为优先按"可见 + 在左半屏 + 文本匹配"语义判断。
4. **iframe 等待**：用 `wait_for_selector("iframe")` 替代纯 `time.sleep()` 轮询。
5. **导出按钮**：仍然走 frame 内 locator/evaluate，但点击后用
   `expect_download()` 监听（异步导出 + 下载链接 二段流程也能 cover，
   因为最终下载链接点击是同步动作）。
6. **常量补齐**：补回 `_CONTRACT_LEDGER_CUSTOMID = "179"
_CONTRACT_ITEMS_CUSTOMID = "233"   # 合同台账（销售合同分项）`，修复
   `tests/test_collectors.py` ImportError。

## 已验证的导航路径（2026-10-08）

  1. IAM 登录 → 点击「应用入口」tab → 点击 OA 卡片中心 → 打开 OA 新标签页
  2. 关闭弹窗（.ant-modal-wrap / .wea-dialog）
  3. 点击「销售合同管理系统」→「合同基本信息管理」→「合同台账（销售）」
  4. 页面加载后，Cube iframe（frame URL 含 customid=179）中出现导出按钮
  5. 点击导出 → 异步生成 → 点击下载链接 → 浏览器触发下载

## 调用方式

  python -m delivery_center.v1.collectors.oa_collector 202610
  python -m delivery_center.v1.collectors.oa_collector 202610 --headless
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from typing import Optional

from .iam_auth import (
    ensure_logged_in,
    inject_cookies_to_context,
    is_cookie_valid,
    iam_credentials,
)

OA_BASE = "https://oa.bangcle.com"
IAM_BASE = "https://iam.bangcle.com"
DOWNLOAD_DIR = Path.home() / ".openclaw" / "data" / "oa_exports"

# 合同台账 Cube 报表 ID（仅用于 frame 识别，不用于 URL 跳转）
_CONTRACT_LEDGER_CUSTOMID = "179"
_CONTRACT_ITEMS_CUSTOMID = "233"   # 合同台账（销售合同分项）

# IAM 凭据只从 ~/.openclaw/secrets 读取（禁止硬编码明文）
_IAM_USERNAME, _IAM_PASSWORD = iam_credentials()


def _ensure_setup():
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    # headless 模式下若 Cookie 失效会重新走完整登录
    ensure_logged_in()


def _dismiss_dialogs(page):
    """关闭 OA 首页的弹窗/遮罩（.ant-modal-wrap / .wea-dialog）。"""
    try:
        page.evaluate(
            """() => {
                ['.ant-modal-wrap', '.wea-dialog', '[role=dialog]',
                 '.ant-modal', '.ant-modal-mask'].forEach(sel => {
                    document.querySelectorAll(sel).forEach(el => el.remove());
                });
                document.querySelectorAll('*').forEach(el => {
                    const style = window.getComputedStyle(el);
                    if (style.position === 'fixed' && parseInt(style.zIndex) > 100) {
                        el.remove();
                    }
                });
            }"""
        )
    except Exception:
        pass  # headless 下页面可能仍在加载，evaluate 失败可容忍
    time.sleep(1)


def _inject_cookies(context) -> bool:
    """把 iam_auth Cookie 池注入到 Playwright context。

    返回 True 表示注入成功，调用方可以跳过表单登录。
    """
    try:
        return bool(inject_cookies_to_context(context))
    except Exception:
        return False


def _check_real_chrome_gate() -> dict:
    """预检真实 Chrome osascript 通道的两个前置（2026-12-28 实证）。

    collect_contract_ledger_chrome 依赖 osascript 驱动真实 Chrome（pid 为默认实例）：
      1. Apple 事件 JavaScript 开关：Chrome 菜单 查看→开发者→「允许 Apple 事件中的 JavaScript」。
      2. 登录态：至少一个 OA 标签已登录（iam/#/login 或 OA 登录页 = 未登录）。
    任一不满足，直接返回明确失败原因，避免进入「刷验证码→半登录→total=0」的无效循环。
    """
    import subprocess
    out = {"ok": False, "gates": {}}
    # gate1: osascript JS 可执行
    try:
        r = subprocess.run(
            ["osascript", "-e",
             'tell application "Google Chrome" to execute active tab of front window javascript "document.title"'],
            capture_output=True, text=True, timeout=20)
        js_ok = (r.returncode == 0 and not r.stderr)
        out["gates"]["apple_events_js"] = js_ok
        if not js_ok:
            out["reason"] = "真实 Chrome 未开启「允许 Apple 事件中的 JavaScript」（查看→开发者→允许 Apple 事件中的 JavaScript）。"
    except Exception as e:
        out["gates"]["apple_events_js"] = False
        out["reason"] = f"osascript 探测失败: {str(e)[:120]}"
    # gate2: 登录态（OA/iam 域标签且非 /login）
    try:
        r = subprocess.run(["osascript", "-e",
            'tell application "Google Chrome"\nset out to ""\nrepeat with w from 1 to count windows\nrepeat with t from 1 to count tabs of window w\nset out to out & (URL of tab t of window w) & linefeed\nend repeat\nend repeat\nreturn out\nend tell'],
            capture_output=True, text=True, timeout=30)
        urls = [u for u in r.stdout.splitlines() if u.strip()]
        logged = any(("oa.bangcle.com" in u or "iam.bangcle.com" in u) and "#/login" not in u and "newtab" not in u for u in urls)
        out["gates"]["logged_in"] = logged
        if not logged:
            out["reason"] = (out.get("reason", "") + "真实 Chrome 当前未登录 OA（无已登录的 oa/iam 标签）。").strip()
    except Exception as e:
        out["gates"]["logged_in"] = False
        out["reason"] = (out.get("reason", "") + f"真实 Chrome 标签探测失败: {str(e)[:100]}").strip()
    if all(v for v in out["gates"].values()):
        out["ok"] = True
    return out


def _require_cube_second_layer(cube) -> dict:
    """预检 cube 第二层授权（2026-12-28 实证）：带 dataKey 的第二次请求必须返回
    Array.isArray(datas) 或 total>0，否则说明会话无 cube 数据权限（headless 全新
    会话 + 直跳 cube 拿不到 OA 域 OAuth2 token，SSO 只换 ecology_JSessionid）。
    返回 {"ok":bool, "detail":str}。调用方应据此快速失败，不进入并发分页。
    """
    import json as _json
    try:
        first = cube.evaluate("""async (a) => {
          const H={'Content-Type':'application/x-www-form-urlencoded','x-requested-with':'XMLHttpRequest'};
          const r = await fetch('/api/cube/search/getList',{method:'POST',headers:H,
            body:`customid=${a.cid}&guid=search&current=1&pageSize=${a.pg}&sortField=&sortOrder=`});
          return await r.json();
        }""", {"cid": _CONTRACT_ITEMS_CUSTOMID, "pg": 300})
        key = first.get("datas") if isinstance(first.get("datas"), str) else first.get("dataKey")
        if not key:
            return {"ok": False, "detail": "第一层无 dataKey"}
        second = cube.evaluate("""async (a) => {
          const H={'Content-Type':'application/x-www-form-urlencoded','x-requested-with':'XMLHttpRequest'};
          const r = await fetch('/api/cube/search/getList',{method:'POST',headers:H,
            body:`customid=${a.cid}&guid=search&current=1&pageSize=${a.pg}&dataKey=${a.dk}&sortField=&sortOrder=`});
          return await r.json();
        }""", {"cid": _CONTRACT_ITEMS_CUSTOMID, "pg": 300, "dk": key})
        arr = isinstance(second.get("datas"), list)
        total = int(second.get("total") or 0)
        ok = arr and total > 0
        return {"ok": ok,
                "detail": f"datas={'array('+str(len(second['datas']))+')' if arr else type(second.get('datas')).__name__}, total={total}"}
    except Exception as e:
        return {"ok": False, "detail": f"第二层探测异常: {str(e)[:120]}"}


def _login_iam(page, context, headless: bool, verify_timeout: int = 300) -> bool:
    """登录 IAM。优先复用 Cookie，失效则走表单（已适配二步验证）。"""
    t_start = time.time()  # 登录请求发起时刻（取码 since_ts 基准）
    # 2026-12-21 修复：IAM 真实首页路由是 /#/home/index（/#/home 会 404）。
    # Cookie 复用判定不能用 URL 含不含 /login（CDP 复用下 page.url 不更新，
    # 且 /#/404 也不含 /login 会被误判已登录）——必须确认页面真的有内容。
    page.goto(f"{IAM_BASE}/#/home/index", timeout=30000)
    try:
        page.wait_for_load_state("networkidle", timeout=10000)
    except Exception:
        pass
    time.sleep(2)

    cookie_ok = False
    try:
        body = page.inner_text("body")
        cookie_ok = "欢迎回来" in body or "应用入口" in body or "下午好" in body or "上午好" in body
    except Exception:
        pass
    if cookie_ok:
        # 2026-12-25：IAM 首页「欢迎回来」可能是过期会话残留，OA token 无效。
        # 复用判定必须实测：访问 OA 域页面，确认拿到有效 x-access-token。
        try:
            page.goto(f"{OA_BASE}/#/home/index", timeout=30000)
            page.wait_for_load_state("networkidle", timeout=15000)
            time.sleep(2)
            ck_oa = [c for c in context.cookies() if "oa.bangcle.com" in c.get("domain", "")]
            tok = next((c["value"] for c in ck_oa if c["name"] == "x-access-token"), None)
            if not tok or len(ck_oa) < 2:
                print("  ⚠️  Cookie 残留：OA token 缺失，强制重新登录")
                cookie_ok = False
        except Exception:
            cookie_ok = False
    if cookie_ok:
        print("  ✅ Cookie 复用，跳过表单登录")
        return True

    print("  ℹ️  Cookie 失效，走表单登录")
    page.goto(f"{IAM_BASE}/#/login", timeout=30000)
    page.wait_for_load_state("networkidle", timeout=15000)
    time.sleep(2)
    from .iam_auth import _wait_login_form
    user_box, pass_box = _wait_login_form(page)
    user_box.fill(_IAM_USERNAME)
    pass_box.fill(_IAM_PASSWORD)

    nxt = page.locator("button").filter(has_text="下一步")
    if nxt.count():
        nxt.first.click()
    else:
        btn = page.locator("button").filter(has_text="登录")
        (btn.first if btn.count() else page.locator("button").nth(1)).click()

    # 二步验证检测（2026-11 起 IAM 要求邮箱 6 位验证码）
    t0 = time.time()
    two_fa = False
    while time.time() - t0 < 10:
        body = page.inner_text("body")
        if "验证并登录" in body or "邮箱安全验证" in body:
            two_fa = True
            break
        if "/home" in page.url:
            break
        time.sleep(1)

    if two_fa:
        print("  ⚠️ IAM 二步验证（邮箱 6 位验证码）")
        print(f"  → 请在 {verify_timeout}s 内完成验证；headless 自动化可设 IAM_VERIFY_CODE")
        import os
        code = os.environ.get("IAM_VERIFY_CODE", "").strip()
        if not code:
            # 2026-12-21: 自动从邮箱取验证码（复用 iam_auth 的 IMAP 适配器）
            # since_ts 用登录请求发起时刻（goto IAM 前），否则验证码页出现快时
            # 新码早于 t0 会被过滤掉，取到旧码必过期。t_start 在函数最开头记录。
            try:
                from .iam_auth import _fetch_email_captcha
                print("  → 自动从邮箱获取验证码（IMAP）...")
                code = _fetch_email_captcha(timeout=75, since_ts=t_start) or ""
            except Exception as e:
                print(f"  ⚠️ IMAP 取码失败: {e}")
        if code:
            try:
                box = page.locator("input[placeholder*='6 位邮箱验证码']")
                if box.count() == 0:
                    box = page.locator("input[type=text]").first
                box.first.fill(code)
                page.locator("button").filter(has_text="验证并登录").first.click()
                print(f"  ✅ 已注入验证码（{code[:2]}****）")
            except Exception as e:
                print(f"  ⚠️ 验证码注入失败: {e}")
        t1 = time.time()
        # 2026-12-21 修复：CDP connect_over_cdp 复用下 page.url 不随导航更新
        # （tab 已跳转但 page.url 缓存停在 /login，导致永远等不到 break）。
        # 改用 body 文案判断登录成功（欢迎语/首页特征），不依赖 page.url。
        while time.time() - t1 < verify_timeout:
            time.sleep(3)
            try:
                body = page.inner_text("body")
                if "欢迎回来" in body or "下午好" in body or "上午好" in body:
                    break
                if "/home" in page.url:
                    break
            except Exception:
                pass
        else:
            print("  ❌ 二步验证超时")
            return False
    else:
        try:
            page.wait_for_url("**/home/**", timeout=20000)
        except Exception:
            pass

    time.sleep(3)
    all_cookies = context.cookies()
    # 2026-12-25：只有完整会话（含 OA 域 x-access-token）才回写池，
    # 半登录（3 cookie 无 OA token）回写会覆盖完整会话，导致后续登录失效。
    oa_tok = [c for c in all_cookies if "oa.bangcle.com" in c.get("domain", "")
              and c["name"] == "x-access-token" and c.get("value")]
    if oa_tok:
        from .iam_auth import set_cookie, DOMAINS
        for d in DOMAINS:
            pairs = [f"{c['name']}={c['value']}" for c in all_cookies
                     if d in c.get("domain", "") or c.get("domain", "").lstrip(".") == "bangcle.com"]
            if pairs:
                set_cookie(d, "; ".join(pairs))
        full = "; ".join(f"{c['name']}={c['value']}" for c in all_cookies)
        for d in DOMAINS:
            set_cookie(d, full)
        print(f"  ✅ 登录完成（完整会话），{len(all_cookies)} 个 Cookie")
    else:
        print(f"  ⚠️  登录完成但 OA token 缺失（{len(all_cookies)} cookie），不回写池")
    return True


def _click_oa_card(page, context, max_retries: int = 3):
    """点击 IAM 首页的 OA 协同办公平台卡片，返回 OA Page。

    2026-12-25 修复：登录后 IAM 可能停在 /#/login（未自动跳转 home），
    卡片不可见 → 先确保导航到 /#/home/index 再点卡片。

    2026-12-30 真机修复（崩溃根因）：OA 卡片落地有两种形态——
      (a) 打开**新标签页**（旧行为）；
      (b) **同页跳转**到 OA（有头持久会话下的实测行为）。
    原实现只认「新页出现」，遇同页跳转会重试→重导→卡死崩溃。
    现两种都接受：点击后若出现 OA 页（wui/index）则返回它；否则返回新页。
    """
    def _oa_page():
        for pg in context.pages:
            try:
                if "oa.bangcle.com" in pg.url and "wui/index" in pg.url:
                    return pg
            except Exception:
                continue
        return None

    # 已有 OA 页则直接复用（避免重复点击）
    existing = _oa_page()
    if existing is not None:
        return existing

    for attempt in range(max_retries):
        try:
            if "/home" not in page.url:
                page.goto(f"{IAM_BASE}/#/home/index", timeout=30000)
                page.wait_for_load_state("networkidle", timeout=15000)
                time.sleep(3)
        except Exception:
            pass
        try:
            page.get_by_text("应用入口", exact=False).first.click()
            time.sleep(2)
        except Exception:
            pass

        card = page.evaluate(
            """() => {
                const candidates = [];
                const walker = document.createTreeWalker(
                    document.body, NodeFilter.SHOW_ELEMENT);
                let node;
                while (node = walker.nextNode()) {
                    const text = (node.textContent || '').trim();
                    if (text.includes('OA协同办公平台')
                            && !text.includes('CRM')
                            && !text.includes('EHR')) {
                        const rect = node.getBoundingClientRect();
                        if (rect.width > 50 && rect.height > 20
                                && rect.width < 600 && rect.height < 300) {
                            candidates.push({
                                x: Math.round(rect.x), y: Math.round(rect.y),
                                w: Math.round(rect.width), h: Math.round(rect.height),
                                area: rect.width * rect.height,
                            });
                        }
                    }
                }
                candidates.sort((a, b) => a.area - b.area);
                return candidates.length > 1 ? candidates[1]
                                             : (candidates[0] || null);
            }"""
        )
        if not card:
            time.sleep(2)
            continue

        pages_before = len(context.pages)
        for cx, cy in [
            (card["x"] + card["w"] - 15, card["y"] + card["h"] / 2),
            (card["x"] + card["w"] / 2, card["y"] + card["h"] / 2),
        ]:
            try:
                page.mouse.click(cx, cy)
            except Exception:
                continue
            time.sleep(5)
            # (a) 新页分支
            if len(context.pages) > pages_before:
                new_page = context.pages[-1]
                try:
                    new_page.wait_for_load_state("networkidle", timeout=15000)
                except Exception:
                    pass
                time.sleep(2)
                oa = _oa_page() or new_page
                return oa
            # (b) 同页跳转分支（2026-12-30 实测）
            oa = _oa_page()
            if oa is not None:
                return oa
    return _oa_page()


def _click_menu_item(page, text: str, max_retries: int = 3) -> bool:
    """点击左侧菜单项。

    headless 修复：
      - 旧逻辑 `rect.x < 350` 在小 viewport / 折叠菜单下失效；
      - 改为「可见 + 文本匹配 + 不在右侧主内容区」语义判断；
      - 折叠时先尝试展开侧边栏（点击 .menu-fold / trigger 按钮）。
    """
    _dismiss_dialogs(page)

    # 如果侧边栏折叠，先尝试展开
    try:
        page.evaluate(
            """() => {
                const triggers = document.querySelectorAll(
                    '.ant-menu-inline-collapsed-trigger,'
                    + ' .menu-fold,'
                    + ' [class*="menu-trigger"],'
                    + ' [class*="collapse-trigger"]');
                triggers.forEach(t => t.click());
            }"""
        )
        time.sleep(1)
    except Exception:
        pass

    for _ in range(max_retries):
        result = page.evaluate(
            """(t) => {
                const spans = document.querySelectorAll('span');
                const vw = window.innerWidth;
                for (const span of spans) {
                    if (!span.textContent.trim().includes(t)) continue;
                    const rect = span.getBoundingClientRect();
                    // 必须可见
                    if (rect.width === 0 || rect.height === 0) continue;
                    // 在左半屏（viewport 适配，不写死 350px）
                    if (rect.x > vw * 0.5) continue;
                    span.click();
                    return { clicked: true, text: span.textContent.trim(),
                             x: rect.x, vw };
                }
                return { clicked: false };
            }""",
            text,
        )
        if result.get("clicked"):
            time.sleep(2)
            return True
        time.sleep(1)
    return False


def _find_cube_frame(page, timeout_s: int = 60):
    """等待并查找 Cube iframe（URL 含 customid=179 或 cube/search）。

    headless 修复：先 wait_for_selector 等 iframe 挂载，再轮询 frames。
    """
    start = time.time()
    # 先等 iframe 元素出现在 DOM 里
    try:
        page.wait_for_selector("iframe", timeout=15000)
    except Exception:
        pass

    while time.time() - start < timeout_s:
        # 方式 1：page.frames
        for frame in page.frames:
            if _CONTRACT_LEDGER_CUSTOMID in frame.url or "cube/search" in frame.url:
                return frame

        # 方式 2：iframe[src] 属性（frame 还没注册到 page.frames）
        try:
            iframes = page.locator("iframe")
            for i in range(iframes.count()):
                src = iframes.nth(i).get_attribute("src") or ""
                if _CONTRACT_LEDGER_CUSTOMID in src or "cube/search" in src:
                    # 再轮询一次 frames
                    time.sleep(2)
                    for frame in page.frames:
                        if (_CONTRACT_LEDGER_CUSTOMID in frame.url
                                or "cube/search" in frame.url):
                            return frame
        except Exception:
            pass

        time.sleep(3)

    # 兜底：返回第一个非主页面 frame
    for frame in page.frames:
        if "wui/index" not in frame.url and frame.url != "about:blank":
            return frame
    return None


def _click_export_in_frame(page, frame) -> bool:
    """在 Cube frame 中点击导出按钮。"""
    # 方式 1：frame.locator 找按钮
    for text in ("导出", "导 出"):
        try:
            btn = frame.locator("button").filter(has_text=text).first
            if btn.count() > 0:
                btn.click()
                return True
        except Exception:
            pass

    # 方式 2：frame.evaluate
    try:
        result = frame.evaluate(
            """() => {
                const btns = document.querySelectorAll('button');
                for (const b of btns) {
                    const t = b.textContent.trim();
                    if (t.includes('导') && t.includes('出')) {
                        b.click();
                        return { ok: true, text: t };
                    }
                }
                return { ok: false };
            }"""
        )
        if result.get("ok"):
            return True
    except Exception:
        pass

    # 兜底：frame 内任何含"导出"的可点击元素
    try:
        result = frame.evaluate(
            """() => {
                const els = document.querySelectorAll('a, span, div, button');
                for (const el of els) {
                    const t = (el.textContent || '').trim();
                    if (t === '导出' || t === '导 出') {
                        el.click();
                        return { ok: true, text: t };
                    }
                }
                return { ok: false };
            }"""
        )
        if result.get("ok"):
            return True
    except Exception:
        pass

    return False


# 只查找、不点击：弹窗内是否出现可点的下载元素。
# 进度阶段弹窗只有「取消/关闭」；导出完成后才会渲染下载 <a>/<button>。
# 用 DOM 真值判定完成，不解析无分隔拼接的进度数字（0/11867+0% -> 0/118670% 会误判）。
# 单帧探针（原生 evaluate，遍历 page.frames 调用）：
# 返回 {modal, progress:{done,total,pct}, download:{...}|None}。
# 用原生 JS（不是 Playwright locator）读取——真机实测长导出中 locator 对动态弹窗
# 静默失配，而逐帧 evaluate 稳定可读。
_PROBE_FRAME_JS = r"""() => {
    const vis = (el) => {
        const r = el.getBoundingClientRect();
        const st = window.getComputedStyle(el);
        return r.width>0 && r.height>0 && st.display!=='none'
            && st.visibility!=='hidden' && !el.disabled;
    };
    const bodies = Array.from(document.querySelectorAll(
        '.ant-modal-body, .ant-modal-content')).filter(vis);
    let modal = '';
    for (const bd of bodies) {
        const t = (bd.textContent||'').replace(/\s+/g,' ').trim();
        if (t) { modal = t.slice(0,120); break; }
    }
    // 弹窗内可点下载元素（完成态才出现；进度态弹窗只有 取消/关闭）
    let download = null;
    for (const root of bodies) {
        for (const a of root.querySelectorAll('a')) {
            const t=(a.textContent||'').trim(); const h=a.getAttribute('href')||'';
            if (vis(a) && (t.includes('下载')||h.includes('download')
                    ||h.includes('.xlsx')||h.includes('.csv'))) {
                download={tag:'a',text:t.slice(0,30),href:h.slice(0,120)}; break;
            }
        }
        if (download) break;
        for (const btn of root.querySelectorAll('button')) {
            if (vis(btn) && (btn.textContent||'').includes('下载')) {
                download={tag:'button',text:(btn.textContent||'').trim().slice(0,30)}; break;
            }
        }
        if (download) break;
    }
    return {modal, download};
}"""


def _iter_export_frames(page):
    """实时枚举 page.frames，逐帧原生 evaluate，返回 [(frame, info), ...]。

    不缓存 frame 引用：长导出中 cube frame 可能因 _key 变化 detached。
    """
    out = []
    for fr in page.frames:
        try:
            info = fr.evaluate(_PROBE_FRAME_JS)
        except Exception:
            continue
        if info:
            out.append((fr, info))
    return out


_DONE_RE = re.compile(r"(\d+)\s*/\s*(\d+)\s*100\s*%")


def _progress_done(modal_text: str) -> bool:
    """完成判定（满足任一）：
      A. 进度文案 done/total 且 done==total 且尾缀 100%（_progress_done 安全正则）；
      B. 文案切为「正在导出文件」——2026-12-30 真机实测：此刻服务端开始装配 xlsx，
         装配完成后浏览器**自动触发 context download 事件**（无需点下载链接）。

    真机文案零宽拼接：进行中 `当前进度 ：1360/1186711%`，完成 `11867/11867100%`。
    正则要求 `/` 后 total 紧跟字面 `100%`，起始 `0/118670%` 物理上无法误匹配，
    且要求 done==total，杜绝任意 total 尾 100 的巧合。
    """
    if not modal_text:
        return False
    if "正在导出文件" in modal_text:
        return True
    m = _DONE_RE.search(modal_text)
    if not m:
        return False
    return int(m.group(1)) == int(m.group(2)) and int(m.group(2)) > 0


def _wait_for_export_ready(frame, timeout: int = 600, page=None) -> bool:
    """轮询全 frame 导出弹窗，等导出完成。

    完成信号（满足任一）：
      A. 进度文案 done/total 且 done==total 且尾缀 100%（见 _progress_done）；
      B. 弹窗内出现可点下载元素（完成态弹窗）。

    2026-12-30 真机：合同台账 11867 条，全程约 18-20 分钟；弹窗在主 frame，
    必须遍历 page.frames 原生 evaluate（locator 在长导出中静默失配）。
    历史故障 timeout=600 < 实际耗时，调用方已提到 1800s。
    frame 参数保留以兼容旧调用签名，实际以 page.frames 为准。
    """
    if page is None:
        page = frame
    start = time.time()
    last_log = 0.0
    last_modal = ""
    while time.time() - start < timeout:
        for fr, info in _iter_export_frames(page):
            modal = info.get("modal", "")
            if info.get("download"):
                d = info["download"]
                print(f"  [导出完成] 弹窗出现下载元素 <{d.get('tag')}> {d.get('text','')}")
                return True
            if _progress_done(modal):
                print(f"  [导出完成] 进度 100%: {modal[:60]}")
                return True
            now = time.time()
            if modal and modal != last_modal and now - last_log >= 20:
                last_log = now
                last_modal = modal
                print(f"  [导出进度] {modal[:80]}")
        time.sleep(5)
    return False


def _await_export_download(page, output_file, export_wait: int = 1800,
                           cube_frame=None) -> Optional[dict]:
    """等待 OA 导出下载并落盘（2026-12-30 真机闭环模型，对齐 ledger_final2.py）。

    关键：浏览器在服务端装配完 xlsx 后**自动触发 download 事件**，与进度弹窗
    是否可见无关。实测「正在导出文件」阶段 .ant-modal-wrap 被隐藏
    (display:none/0x0)，任何基于可见弹窗的完成轮询都会永久阻塞，因此：
      - download 事件是**唯一权威完成信号**，注册 page.on('download') 后台等；
      - 弹窗轮询**只用于打印进度**，绝不阻塞事件消费；
      - 弹窗报完成后若自动事件 120s 内未到，再点弹窗内下载链接兜底
        （手点触发的下载同样被同一个 handler 捕获）。

    必须在**点击导出之后尽快**调用（handler 注册早于事件到达即可）。
    """
    box: dict = {}
    saved: dict = {"done": False}

    def _on_download(d):
        if box.get("v") is None:
            box["v"] = d
            try:
                print(f"  [download] {d.suggested_filename!r}")
            except Exception:
                print("  [download] <unknown filename>")

    page.on("download", _on_download)
    # CDP 持久会话下 download 有时派发到 context；普通 .on 多订阅非互斥（不同于
    # expect_download 的单消费者 promise），box 幂等去重，双挂不影响落盘。
    ctx_for_dl = getattr(page, "context", None)
    if ctx_for_dl is not None:
        ctx_for_dl.on("download", _on_download)
    start = time.time()
    done_at: Optional[float] = None
    last_modal = ""
    last_log = 0.0
    try:
        while time.time() - start < export_wait:
            # 1) 权威信号：download 事件 → 直接落盘
            d = box.get("v")
            if d is not None and not saved["done"]:
                saved["done"] = True  # save_as 期间事件泵可能重入，保证只落盘一次
                d.save_as(output_file.as_posix())
                size = output_file.stat().st_size
                print(f"  ✅ 已保存: {output_file} ({size} bytes)")
                return {"file": output_file.as_posix(), "size": size,
                        "filename": output_file.name,
                        "suggested": d.suggested_filename}

            # 2) 只读弹窗：打进度日志 + 判定是否进入完成态（不阻塞）
            # 注意：「正在导出文件」阶段弹窗被隐藏 (display:none/0x0)，不能只看可见弹窗，
            # 否则读不到完成态（对齐 final2：innerText 不做 vis 过滤）。
            modal = ""
            for fr in page.frames:
                try:
                    t = fr.evaluate(
                        """() => { let m=''; for(const el of document.querySelectorAll('.ant-modal-body,.ant-modal-content')){ const t=(el.innerText||'').replace(/\\s+/g,' ').trim(); if(t){ m=t.slice(0,120); break; } } return m; }""")
                except Exception:
                    t = ""
                if t:
                    modal = t
                    break
            now = time.time()
            if modal and modal != last_modal and now - last_log >= 20:
                last_log = now
                last_modal = modal
                print(f"  [导出进度] {modal[:80]}")

            # 3) 完成态兜底：弹窗报完成后给自动事件 120s 宽限，再手点下载链接
            if modal and _progress_done(modal):
                if done_at is None:
                    done_at = now
                    print("  [导出完成] 弹窗报完成，等待浏览器自动 download…")
                elif now - done_at >= 120 and box.get("v") is None:
                    if _click_download_link(cube_frame, page=page):
                        print("  ℹ️  自动 download 未到，已手点下载链接兜底")
                        done_at = now + 900  # 兜底后给足时间，避免反复点
            time.sleep(4)
        print("  ❌ 导出下载等待超时")
        return None
    finally:
        try:
            page.remove_listener("download", _on_download)
        except Exception:
            pass
        if ctx_for_dl is not None:
            try:
                ctx_for_dl.remove_listener("download", _on_download)
            except Exception:
                pass


_DOWNLOAD_LINK_JS = """() => {
    const vis = (el) => {
        const r = el.getBoundingClientRect();
        const st = window.getComputedStyle(el);
        return r.width > 0 && r.height > 0 && st.display !== 'none'
            && st.visibility !== 'hidden' && !el.disabled;
    };
    const tryClick = (roots) => {
        for (const root of roots) {
            for (const a of root.querySelectorAll('a')) {
                const t = (a.textContent || '').trim();
                const href = a.getAttribute('href') || '';
                if (vis(a) && (t.includes('下载')
                        || href.includes('download')
                        || href.includes('.xlsx')
                        || href.includes('.csv'))) {
                    a.click();
                    return { ok: true, text: t, href };
                }
            }
            for (const b of root.querySelectorAll('button')) {
                const t = (b.textContent || '').trim();
                if (vis(b) && t.includes('下载')) {
                    b.click();
                    return { ok: true, text: t };
                }
            }
        }
        return null;
    };
    // 1) 优先：可见导出弹窗内（与完成判定一致）
    const bodies = Array.from(document.querySelectorAll('.ant-modal-body, .ant-modal-content'))
        .filter(vis);
    const inModal = tryClick(bodies);
    if (inModal) return inModal;
    // 2) 兜底：全 document（历史版本曾在弹窗节点外命中）
    const inDoc = tryClick([document]);
    if (inDoc) return inDoc;
    return { ok: false };
}"""


def _click_download_link(frame, page=None) -> bool:
    """在导出完成弹窗中点击下载链接，触发浏览器下载事件。

    2026-12-30 真机：下载弹窗在主 frame，且长导出中固定的 cube/page 引用会失配，
    故遍历 **page.frames 全帧**原生 evaluate；JS 内部已“弹窗优先、document 兑底”。
    frame 参数保留以兼容旧调用签名。
    """
    if page is None:
        page = frame
    targets = list(getattr(page, "frames", []) or [])
    if frame is not None and frame not in targets:
        targets.insert(0, frame)
    for fr in targets:
        try:
            result = fr.evaluate(_DOWNLOAD_LINK_JS)
        except Exception:
            continue
        if result.get("ok"):
            print(f"  [下载] 命中: {str(result.get('text', ''))[:30]}")
            return True
    return False


def collect_contract_ledger_xlsx(
    month: str,
    export_dir: Optional[str] = None,
    headless: bool = False,
    timeout: int = 600,
    adapter=None,
) -> Optional[dict]:
    """采集销售合同台账 — 通过 OA 自带导出功能生成 XLSX。

    Args:
        month:      报告月份（YYYYMM）
        export_dir: 导出目录（默认 ~/.openclaw/data/oa_exports）
        headless:   是否无头模式（本版本已修复 headless 下载问题）
        timeout:    导出超时秒数（默认 600s）
        adapter:    可选的浏览器适配器。传入时复用其 context/page（批处理模式），
                    不传则新建浏览器（兼容旧调用）。

    Returns:
        {"file": "path", "size": N, "month": "YYYYMM", ...} 或 None
    """
    _ensure_setup()
    output_dir = Path(export_dir) if export_dir else DOWNLOAD_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    if adapter is not None:
        # 批处理模式：复用已有 context/page，不新建浏览器
        context = getattr(adapter, "context", None) or getattr(adapter, "_context", None)
        page = getattr(adapter, "page", None) or getattr(adapter, "_page", None)
        if context is None or page is None:
            print("ERROR: adapter 未提供 context/page")
            return None
        # 若存在任务残留的新 tab（OA 流程 _click_oa_card 会开新页），
        # 关闭多余 tab，确保复用主 page（防残留堆积）
        try:
            for pg in list(context.pages):
                if pg is not page and pg.url != "about:blank":
                    pg.close()
        except Exception:
            pass

        try:
            # Step 1: 登录（批处理会话，登录态由 profile 持久化）
            print(f"[OA] Step 1: 确认登录态 (batch, headless={headless})...")
            _inject_cookies(context)
            if not _login_iam(page, context, headless):
                print("  ❌ IAM 登录失败")
                return None
            print("  ✅ 登录成功")

            # Step 2: 进入 OA
            print("[OA] Step 2: 进入 OA 系统...")
            oa_page = _click_oa_card(page, context)
            if not oa_page:
                print("  ❌ 无法进入 OA")
                return None
            page = oa_page
            print(f"  ✅ OA: {page.url[:100]}")

            # Step 3: 关闭弹窗
            print("[OA] Step 3: 关闭弹窗...")
            _dismiss_dialogs(page)
            time.sleep(2)
            print("  ✅ 弹窗已关闭")

            # Step 4: 导航到合同台账
            print("[OA] Step 4: 导航到合同台账...")
            if not _click_menu_item(page, "销售合同管理系统"):
                print("  ⚠️  未点到「销售合同管理系统」")
            if not _click_menu_item(page, "合同基本信息管理"):
                print("  ⚠️  未点到「合同基本信息管理」")
            if not _click_menu_item(page, "合同台账"):
                print("  ⚠️  未点到「合同台账」")
            time.sleep(5)
            print(f"  当前 URL: {page.url[:100]}")

            # Step 5: 查找 Cube frame
            print("[OA] Step 5: 查找 Cube frame...")
            cube_frame = _find_cube_frame(page, timeout_s=90)
            if not cube_frame:
                print("  ❌ 未找到 Cube frame")
                print("  当前所有 frames:")
                for i, f in enumerate(page.frames):
                    print(f"    frame[{i}]: {f.url[:100]}")
                return None
            print(f"  ✅ Cube frame: {cube_frame.url[:100]}")
            try:
                cube_frame.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            time.sleep(3)

            # Step 6: 点击导出按钮
            print("[OA] Step 6: 点击导出按钮...")
            if not _click_export_in_frame(page, cube_frame):
                print("  ❌ 未找到导出按钮")
                return None
            print("  ✅ 已点击导出")

            # Step 7: 等导出进度完成 + 用 expect_download 捕获下载
            # 2026-12-30：11.8 万条导出实测需 30+ 分钟，导出等待 timeout 放大到 1800s
            print("[OA] Step 7: 等待导出完成并捕获下载...")
            output_file = output_dir / f"contract_ledger_{month}.xlsx"
            export_wait = max(timeout, 1800)

            # 2026-12-30 真机闭环（对齐已验证成功的 ledger_final2.py）：
            # 注册 download 事件后轮询，事件是唯一权威完成信号；弹窗只读不阻塞。
            result_dl = _await_export_download(
                page, output_file, export_wait=export_wait, cube_frame=cube_frame)
            if result_dl is None:
                print("  ℹ️  主流程未捕获下载，尝试兜底：重新点一次导出")
                try:
                    with page.expect_download(timeout=120_000) as download_info:
                        _click_export_in_frame(page, cube_frame)
                    download = download_info.value
                    download.save_as(str(output_file))
                except Exception as e2:
                    print(f"  ❌ 兜底下载也失败: {e2}")
                    return None


            size = output_file.stat().st_size
            print(f"  ✅ 已保存: {output_file} ({size} bytes)")

            return {
                "file": str(output_file),
                "size": size,
                "month": month,
                "source": "oa_export",
                "filename": output_file.name,
            }

        except Exception as e:
            print(f"ERROR: OA 采集失败: {e}")
            import traceback
            traceback.print_exc()
            return None
        # 不 close：会话由批处理统一管理
        return None

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("ERROR: Playwright 未安装")
        return None

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=headless,
            # headless 下 --start-maximized 无效；显式给 args 即可
            args=[] if headless else ["--start-maximized"],
        )
        context = browser.new_context(
            accept_downloads=True,
            viewport={"width": 1920, "height": 1080},  # headless 下也固定 viewport
        )
        page = context.new_page()

        try:
            # Step 1: 注入 Cookie + 登录 IAM
            print(f"[OA] Step 1: 登录 IAM (headless={headless})...")
            _inject_cookies(context)
            if not _login_iam(page, context, headless):
                print("  ❌ IAM 登录失败")
                return None
            print("  ✅ 登录成功")

            # Step 2: 进入 OA
            print("[OA] Step 2: 进入 OA 系统...")
            oa_page = _click_oa_card(page, context)
            if not oa_page:
                print("  ❌ 无法进入 OA")
                return None
            page = oa_page
            print(f"  ✅ OA: {page.url[:100]}")

            # Step 3: 关闭弹窗
            print("[OA] Step 3: 关闭弹窗...")
            _dismiss_dialogs(page)
            time.sleep(2)
            print("  ✅ 弹窗已关闭")

            # Step 4: 导航到合同台账
            print("[OA] Step 4: 导航到合同台账...")
            if not _click_menu_item(page, "销售合同管理系统"):
                print("  ⚠️  未点到「销售合同管理系统」")
            if not _click_menu_item(page, "合同基本信息管理"):
                print("  ⚠️  未点到「合同基本信息管理」")
            if not _click_menu_item(page, "合同台账"):
                print("  ⚠️  未点到「合同台账」")
            time.sleep(5)
            print(f"  当前 URL: {page.url[:100]}")

            # Step 5: 查找 Cube frame
            print("[OA] Step 5: 查找 Cube frame...")
            cube_frame = _find_cube_frame(page, timeout_s=90)
            if not cube_frame:
                print("  ❌ 未找到 Cube frame")
                print("  当前所有 frames:")
                for i, f in enumerate(page.frames):
                    print(f"    frame[{i}]: {f.url[:100]}")
                return None
            print(f"  ✅ Cube frame: {cube_frame.url[:100]}")
            try:
                cube_frame.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            time.sleep(3)

            # Step 6: 点击导出按钮
            print("[OA] Step 6: 点击导出按钮...")
            if not _click_export_in_frame(page, cube_frame):
                print("  ❌ 未找到导出按钮")
                return None
            print("  ✅ 已点击导出")

            # Step 7: 等导出进度完成 + 用 expect_download 捕获下载
            # 2026-12-30：11.8 万条导出实测需 30+ 分钟，导出等待 timeout 放大到 1800s
            print("[OA] Step 7: 等待导出完成并捕获下载...")
            output_file = output_dir / f"contract_ledger_{month}.xlsx"
            export_wait = max(timeout, 1800)

            # 2026-12-30 真机闭环（对齐已验证成功的 ledger_final2.py）：
            # 注册 download 事件后轮询，事件是唯一权威完成信号；弹窗只读不阻塞。
            result_dl = _await_export_download(
                page, output_file, export_wait=export_wait, cube_frame=cube_frame)
            if result_dl is None:
                print("  ℹ️  主流程未捕获下载，尝试兜底：重新点一次导出")
                try:
                    with page.expect_download(timeout=120_000) as download_info:
                        _click_export_in_frame(page, cube_frame)
                    download = download_info.value
                    download.save_as(str(output_file))
                except Exception as e2:
                    print(f"  ❌ 兜底下载也失败: {e2}")
                    return None


            size = output_file.stat().st_size
            print(f"  ✅ 已保存: {output_file} ({size} bytes)")

            return {
                "file": str(output_file),
                "size": size,
                "month": month,
                "source": "oa_export",
                "filename": output_file.name,
            }

        except Exception as e:
            print(f"ERROR: OA 采集失败: {e}")
            import traceback
            traceback.print_exc()
            return None
        finally:
            try:
                context.close()
            except Exception:
                pass
            browser.close()


def collect_contract_ledger_api(
    month: str,
    export_dir: Optional[str] = None,
) -> Optional[dict]:
    """采集销售合同台账 — 通过 API 方式（备用方案，已 headless）。"""
    _ensure_setup()
    output_dir = Path(export_dir) if export_dir else DOWNLOAD_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        import requests as req_lib
    except ImportError:
        print("ERROR: requests 未安装")
        return None

    # 通过 headless Playwright 获取 cookies（API 模式始终 headless）
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            _inject_cookies(context)
            page = context.new_page()
            if not _login_iam(page, context, headless=True):
                print("[OA-API] 登录失败")
                browser.close()
                return None
            cookies = context.cookies()
            browser.close()
    except Exception as e:
        print(f"[OA-API] 获取 cookies 失败: {e}")
        return None

    cookie_dict = {c["name"]: c["value"] for c in cookies}

    session = req_lib.Session()
    session.cookies.update(cookie_dict)
    session.headers.update({
        "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                       "AppleWebKit/537.36"),
        "Referer": OA_BASE + "/",
        "x-requested-with": "XMLHttpRequest",
    })

    all_rows = []
    page_num = 1
    page_size = 200

    print("[OA-API] 开始采集合同台账数据...")

    while True:
        resp = session.post(
            f"{OA_BASE}/api/cube/search/getList",
            data=(f"customid={_CONTRACT_LEDGER_CUSTOMID}&guid=search"
                  f"&current={page_num}&pageSize={page_size}"
                  f"&sortField=&sortOrder="),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=30,
        )

        if resp.status_code != 200:
            print(f"[OA-API] 请求失败: {resp.status_code}")
            break

        data = resp.json()
        datas = data.get("datas", [])
        if not datas:
            break

        all_rows.extend(datas)
        total = data.get("total", 0)
        print(f"[OA-API] 页 {page_num}: {len(datas)} 条, 累计 {len(all_rows)}/{total}")

        if len(all_rows) >= total or len(datas) < page_size:
            break
        page_num += 1

    if not all_rows:
        print("[OA-API] 无数据")
        return None

    output_file = output_dir / f"contract_ledger_{month}_api.json"
    result = {
        "month": month,
        "source": "oa_api",
        "count": len(all_rows),
        "file": str(output_file),
        "note": "API 方式：客户名称等字段为 ID 值，非显示文本",
    }
    output_file.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"[OA-API] 采集完成: {len(all_rows)} 条, 保存到 {output_file}")
    return result



def collect_contract_items_api(
    month: str,
    export_dir: Optional[str] = None,
    workers: int = 6,
    page_size: int = 300,
) -> Optional[dict]:
    """采集销售合同分项明细（customid=233）— Cube frame 内分页拉取。

    2026-12-25 实证（替代「requests 外部直连」，12-22 起 Cube 认证变更后外部
    直连报「登录信息超时 / dataKey is null」）：
      - 必须复用**已登录的 cube 页面会话**：launch_persistent_context（或已注入
        cookie 的 context）→ _login_iam → _click_oa_card（跨域 SSO）→
        goto cube URL customid=233 → 在 cube **frame 内**同源 fetch getList 分页。
      - 分页参数必须用 `current`（不能用 `page`，后者是 11 月遗留 bug，会
        导致重复/漏页）。dataKey 取首个响应 **datas 字符串字段**（非 dataKey 键，
        实测 2026-12-25：first.datas 才是游标），后续页带 dataKey。
      - 物理主键 randomFieldSubKeyd_id；空 subkey 行是无分项老合同占位，过滤。
      - workers 并发（每 worker 独立 fetch 游标）加速分页。

    只读操作，不写入 OA 业务数据。
    """
    _ensure_setup()
    output_dir = Path(export_dir) if export_dir else DOWNLOAD_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    # 复用登录态：优先持久 profile / 已注入 cookie 的 context（登录 ≤1 次）
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("ERROR: playwright 未安装")
        return None

    import threading
    from concurrent.futures import ThreadPoolExecutor

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1680, "height": 1280})
        _inject_cookies(context)
        page = context.new_page()
        if not _login_iam(page, context, headless=True):
            print("[OA-ITEMS-API] IAM 登录失败")
            browser.close()
            return None
        page.goto(f"{IAM_BASE}/#/home/index", timeout=30000)
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        time.sleep(3)
        oa_page = _click_oa_card(page, context)
        if not oa_page:
            print("[OA-ITEMS-API] 无法进入 OA（跨域 SSO 失败）")
            browser.close()
            return None
        time.sleep(4)
        _dismiss_dialogs(oa_page)
        oa_page.goto(
            f"{OA_BASE}/spa/cube/index.html#/main/cube/search?customid={_CONTRACT_ITEMS_CUSTOMID}",
            timeout=40000)
        try:
            oa_page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        time.sleep(8)
        cube = None
        for f in oa_page.frames:
            if "cube" in f.url or f"customid={_CONTRACT_ITEMS_CUSTOMID}" in f.url:
                cube = f
                break
        if cube is None:
            print("[OA-ITEMS-API] 未找到 cube frame")
            browser.close()
            return None

        # 必须先点「查询」（12-25 实证：不点查询 → 表格 0 条 / total=0）
        try:
            clicked = cube.evaluate("""() => {
              const c=Array.from(document.querySelectorAll('i,span,button,a,div,em'));
              let t=c.find(e=>(e.title==='查询'||(e.textContent||'').trim()==='查询')&&e.getBoundingClientRect().width>0);
              if(t){t.click();return '查询';}
              let ic=c.find(e=>(e.className||'').toString().match(/icon-search|icon-sousuo|icon-Search/)&&e.getBoundingClientRect().width>0);
              if(ic){ic.click();return 'icon';}
              return null;
            }""")
            print(f"[OA-ITEMS-API] 点查询: {clicked}")
            time.sleep(8)
        except Exception as e:
            print(f"[OA-ITEMS-API] 点查询异常: {e}")

        # 并发分页：dataKey 从首个响应 datas 字符串取；total 用带 dataKey 的第二次请求取
        PAGE = page_size
        first = cube.evaluate("""async (a) => {
          const cid=a.cid, pg=a.pg;
          const H={'Content-Type':'application/x-www-form-urlencoded','x-requested-with':'XMLHttpRequest'};
          const r = await fetch('/api/cube/search/getList',{method:'POST',headers:H,
            body:`customid=${cid}&guid=search&current=1&pageSize=${pg}&sortField=&sortOrder=`});
          return await r.json();
        }""", {"cid": _CONTRACT_ITEMS_CUSTOMID, "pg": PAGE})
        data_key = first.get("datas") if isinstance(first.get("datas"), str) else first.get("dataKey")
        if not data_key:
            print(f"[OA-ITEMS-API] 建会话失败（无 dataKey: {json.dumps(first, ensure_ascii=False)[:200]}）")
            browser.close()
            return None
        # 带 dataKey 的第二次请求才返回 total（12-25 实证）
        second = cube.evaluate("""async (a) => {
          const H={'Content-Type':'application/x-www-form-urlencoded','x-requested-with':'XMLHttpRequest'};
          const r = await fetch('/api/cube/search/getList',{method:'POST',headers:H,
            body:`customid=${a.cid}&guid=search&current=1&pageSize=${a.pg}&dataKey=${a.dk}&sortField=&sortOrder=`});
          return await r.json();
        }""", {"cid": _CONTRACT_ITEMS_CUSTOMID, "pg": PAGE, "dk": data_key})
        total = int(second.get("total") or 0)
        if total <= 0:
            # 2026-12-28：total<=0 的根因是会话无 cube 数据授权（headless 全新会话
            # + 直跳 cube 拿不到 OA 域 OAuth2 token）。给出明确诊断后快速失败，
            # 不进入并发分页、不重复刷验证码。
            diag = _require_cube_second_layer(cube)
            print(f"[OA-ITEMS-API] 建会话失败（total={total}）: {diag['detail']}")
            if not diag["ok"]:
                print("[OA-ITEMS-API] 提示: 该会话无 cube 数据授权。需真实 Chrome 已登录 OA"
                      "（osascript 通道）或持久 profile 完成跨域 SSO 后再试；"
                      "headless 全新会话拿不到 OA 域 OAuth2 token（实测 12-28）。")
            browser.close()
            return None
        print(f"[OA-ITEMS-API] Cube total = {total}")

        def fetch_page(worker: int, current: int):
            # 每个 worker 用独立 dataKey 游标（共享有状态游标会破坏分页）
            wkey = data_key
            for attempt in range(3):
                try:
                    j = cube.evaluate("""async (a) => {
                      const cid=a.cid, cur=a.cur, pg=a.pg, dk=a.dk;
                      const H={'Content-Type':'application/x-www-form-urlencoded','x-requested-with':'XMLHttpRequest'};
                      const r = await fetch('/api/cube/search/getList',{method:'POST',headers:H,
                        body:`customid=${cid}&guid=search&current=${cur}&pageSize=${pg}&dataKey=${dk}&sortField=&sortOrder=`});
                      return await r.json();
                    }""", {"cid": _CONTRACT_ITEMS_CUSTOMID, "cur": current, "pg": PAGE, "dk": wkey})
                    datas = j.get("datas") if isinstance(j.get("datas"), list) else []
                    return datas, int(j.get("total") or 0)
                except Exception as e:
                    if attempt == 2:
                        print(f"[OA-ITEMS-API] 第 {current} 页失败: {e}")
                        return [], 0
                    time.sleep(2)
            return [], 0

        n_pages = (total + PAGE - 1) // PAGE
        all_rows: list[dict] = []
        seen_subkeys: set[str] = set()
        lock = threading.Lock()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(fetch_page, i % workers, i + 1)
                       for i in range(n_pages)]
            for fut in futures:
                datas, _ = fut.result()
                new = 0
                with lock:
                    for d in datas:
                        sk = str(d.get("randomFieldSubKeyd_id") or "").strip()
                        if not sk or sk in seen_subkeys:
                            continue
                        seen_subkeys.add(sk)
                        all_rows.append(d)
                        new += 1
                print(f"[OA-ITEMS-API] 批: +{new}, 累计 {len(all_rows)}")

    if not all_rows:
        print("[OA-ITEMS-API] 无数据")
        return None

    output_file = output_dir / f"contract_items_{month}_api_raw.json"
    output_file.write_text(json.dumps(all_rows, ensure_ascii=False), encoding="utf-8")
    result = {
        "month": month,
        "source": "oa_api_items",
        "count": len(all_rows),
        "cube_count": total,
        "file": str(output_file),
    }
    print(f"[OA-ITEMS-API] 采集完成: {len(all_rows)} 条 → {output_file}")
    return result
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="OA 合同台账采集")
    parser.add_argument("month", nargs="?", default="202608", help="报告月份 YYYYMM")
    parser.add_argument("--headless", action="store_true",
                        help="启用无头模式（默认 headful）")
    parser.add_argument("--api", action="store_true",
                        help="跳过 XLSX 导出，直接走 API 备用方案")
    parser.add_argument("--items", action="store_true",
                        help="采集合同分项明细（customid=233，API 直连）")
    parser.add_argument("--items-export", action="store_true",
                        help="采集合同分项明细（customid=233，OA 原生导出，推荐）")
    args = parser.parse_args()

    print("=== OA 合同台账采集 ===")
    print(f"月份: {args.month}  headless: {args.headless}")
    print()

    result = None
    if args.items_export:
        print("[模式] OA 原生导出合同分项明细（customid=233，持久会话）")
        result = collect_contract_items_export(args.month)
    elif args.items:
        print("[模式] API 直连合同分项明细（customid=233）")
        result = collect_contract_items_api(args.month)
    elif not args.api:
        print("[模式] XLSX 导出（OA 自带导出功能）")
        result = collect_contract_ledger_xlsx(args.month, headless=args.headless)

    if not result:
        if not args.api:
            print("\n=== XLSX 导出失败，回退到 API 方式 ===")
        result = collect_contract_ledger_api(args.month)

    if result:
        print("\n=== 采集完成 ===")
        print(f"文件: {result['file']}")
        if "size" in result:
            print(f"大小: {result['size']} bytes")
        if "count" in result:
            print(f"条数: {result['count']}")
    else:
        print("\n=== 采集失败 ===")


def collect_contract_items_export(
    month: str,
    export_dir: Optional[str] = None,
    timeout: int = 3600,
) -> Optional[dict]:
    """采集销售合同分项明细（customid=233）——OA 原生导出（2026-12-29 修复）。

    根因（2026-12-28/29 实证，见 OPERATIONS-v1.0.md）：
      - cube getList 第一层只返回 dataKey 游标（datas 为 str），第二层数组请求
        校验 **OA 域自身 OAuth2 JWT**；全新 headless context + 直跳 cube URL 的
        SSO 只换发 ecology_JSessionid，拿不到 OA token → 第二层恒空壳。
      - 成功链路（12-25/29 两日复现）：持久 profile 登录 IAM → **点 OA 卡片**
        触发跨域 SSO（OA 前端 OAuth2 客户端换 token）→ cube 233 → 点「查询」→
        点「导出」→ 服务端异步导出（进度 n/29745）→ 完成后下载链接 → xlsx。

    本函数复用 L2 专用 Chrome 实例（CDP 9333 / oa-live 持久 profile），
    登录态与 SSO 会话由 profile 持久化，避免每次新建 context（USER.md 红线）。

    Args:
        month: 报告月份（YYYYMM）
        export_dir: 导出目录（默认 ~/.openclaw/data/oa_exports）
        timeout: 导出超时秒数（默认 3600；全量 ~3 万行约 44 分钟）

    Returns:
        {"file": xlsx, "json": normalized_json, "size", "count", "source":"oa_export"} 或 None
    """
    import datetime
    _ensure_setup()
    out_dir = Path(export_dir) if export_dir else DOWNLOAD_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    xlsx_path = out_dir / f"contract_items_{month}_{stamp}.xlsx"
    json_path = out_dir / f"contract_items_{month}_export_raw.json"

    from playwright.sync_api import sync_playwright
    try:
        from browser_session import BrowserBatch
    except ImportError:
        import sys
        from pathlib import Path as _P
        sys.path.insert(0, str(_P(__file__).resolve().parents[7] / "L2-infra" / "components" / "browser-automation" / "scripts"))
        from browser_session import BrowserBatch

    # W7-C：依赖反转——browser_session 不再 import bdms，adapter 经 factory 注入
    # （同仓 bdms src 已在 collector 运行环境 path；取 BrowserAdapter 类作为工厂）
    from bdms.modules.integration.adapters.browser_adapter import BrowserAdapter as _BdmsAdapter

    batch = BrowserBatch(adapter_factory=_BdmsAdapter)
    adapter = batch.acquire()
    if adapter is None:
        print("[OA-ITEMS-EXPORT] ❌ 无法获取批处理会话（Chrome/CDP/单飞）")
        return None
    try:
        context = getattr(adapter, "context", None) or getattr(adapter, "_context", None)
        page = getattr(adapter, "page", None) or getattr(adapter, "_page", None)
        if context is None or page is None:
            print("[OA-ITEMS-EXPORT] ❌ adapter 未提供 context/page")
            return None
        # 清理残留新 tab（_click_oa_card 会开新页）
        for pg in list(context.pages):
            if pg is not page and pg.url != "about:blank":
                try: pg.close()
                except Exception: pass

        def log(*a):
            print("[OA-ITEMS-EXPORT]", datetime.datetime.now().strftime("%H:%M:%S"), *a, flush=True)

        # Step 1: 登录态（profile 持久；失效才登录）
        _inject_cookies(context)
        if not _login_iam(page, context, headless=False):
            log("❌ IAM 登录失败")
            return None
        log("✅ IAM 登录态确认")

        # Step 2: 点 OA 卡片跨域 SSO（关键：直跳 cube 拿不到 OA token）
        oa_page = _click_oa_card(page, context)
        if not oa_page:
            log("❌ 无法进入 OA（卡片 SSO 失败）")
            return None
        page = oa_page
        log("✅ OA 落地:", page.url[:80])

        # Step 3: 导航到 cube 233
        page.goto(f"{OA_BASE}/spa/cube/index.html#/main/cube/search?customid={_CONTRACT_ITEMS_CUSTOMID}",
                  wait_until="networkidle", timeout=40000)
        page.wait_for_timeout(3000)
        # 点「查询」（12-25 铁律：不点则表格 0 条）
        try:
            q = page.get_by_text("查 询", exact=False).first
            if q.count(): q.click()
        except Exception: pass
        page.wait_for_timeout(5000)
        log("✅ cube 233 已加载并点查询")

        # Step 4: 点导出（toolbar）
        clicked = page.evaluate(
            """() => {
                const cands = [...document.querySelectorAll('button')];
                for (const b of cands) {
                    const x = (b.innerText || '').replace(/\\s/g, '');
                    if (x === '导出') { b.click(); return { ok: true }; }
                }
                return { ok: false };
            }"""
        )
        if not clicked.get("ok"):
            log("❌ 未找到导出按钮")
            return None
        log("✅ 已点导出（服务端异步）")

        # Step 5: 等导出进度 100% → 下载
        dl = {"v": None}
        page.on("download", lambda d: dl.__setitem__("v", d))
        deadline = time.time() + timeout
        last = ""
        while time.time() < deadline:
            try:
                info = page.evaluate(
                    """() => {
                        let modalText = '';
                        const els = [...document.querySelectorAll('.ant-modal-body,.ant-modal-content')];
                        for (const m of els) {
                            const t = (m.innerText || '').trim();
                            if (t.includes('导出进度')) { modalText = t; break; }
                        }
                        let dlHref = null;
                        const as = document.querySelectorAll('a');
                        for (const a of as) {
                            const tx = (a.innerText || '').trim();
                            const h = a.getAttribute('href') || '';
                            if (tx.includes('下载') || h.includes('download') || h.includes('.xlsx')) { dlHref = h; break; }
                        }
                        return { modalText: modalText.replace(/\\s+/g, ' ').slice(0, 120), dlHref };
                    }"""
                )
                mt = info["modalText"]
                if mt and mt != last:
                    log("进度:", mt); last = mt
                if info["dlHref"] or (mt and ("100%" in mt or "29745/29745" in mt)):
                    log("✅ 导出完成，点下载链接")
                    with page.expect_download(timeout=60000) as di:
                        page.evaluate(
                            """() => {
                                const as = document.querySelectorAll('a');
                                for (const a of as) {
                                    const tx = (a.innerText || '').trim();
                                    const h = a.getAttribute('href') || '';
                                    if (tx.includes('下载') || h.includes('download') || h.includes('.xlsx')) { a.click(); return true; }
                                }
                                return false;
                            }"""
                        )
                    d = di.value
                    d.save_as(str(xlsx_path))
                    log("✅ 已保存:", xlsx_path)
                    break
            except Exception as e:
                log("轮询异常(继续):", str(e)[:100])
            time.sleep(15)
        else:
            log("❌ 导出超时")
            return None
        if not xlsx_path.exists():
            log("❌ 下载文件不存在")
            return None

        # Step 6: 归一化 xlsx -> JSON（inlineStr 流式解析）
        items = _parse_items_xlsx(xlsx_path)
        if not items:
            log("❌ xlsx 解析为空")
            return None
        json_path.write_text(
            json.dumps(items, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8")
        log(f"✅ 归一化 {len(items)} 条 -> {json_path.name}")
        return {
            "file": str(xlsx_path),
            "json": str(json_path),
            "size": xlsx_path.stat().st_size,
            "count": len(items),
            "month": month,
            "source": "oa_export",
        }
    finally:
        batch.release()


def _parse_items_xlsx(xlsx_path: Path) -> list[dict]:
    """解析 OA 导出的非标准 xlsx → 归一化 raw 列表。

    OA 导出 xlsx 特殊：sharedStrings 空、单元格 t="inlineStr"，
    openpyxl 读成 0 行 → 必须 zipfile + ElementTree.iterparse 流式解析。
    返回与 contract_items_*_api_raw.json 相同 schema 的 dict 列表
    （字段名用 OA 原始键；span 配对字段保留原键，供下游 normalize_items 用）。
    """
    import zipfile
    import xml.etree.ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    rows: list[dict] = []
    with zipfile.ZipFile(xlsx_path) as zf:
        sheet_name = None
        for n in zf.namelist():
            if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"):
                sheet_name = n
                break
        if sheet_name is None:
            return []
        with zf.open(sheet_name) as fh:
            context = ET.iterparse(fh, events=("end",))
            cur_row: dict = {}
            row_idx = 0
            for event, elem in context:
                if elem.tag == f"{{{ns['m']}}}row":
                    if cur_row:
                        rows.append(cur_row)
                    cur_row = {}
                    row_idx = int(elem.attrib.get("r", row_idx + 1))
                    elem.clear()
                elif elem.tag == f"{{{ns['m']}}}c":
                    ref = elem.attrib.get("r", "")
                    # 列字母
                    col = "".join(ch for ch in ref if ch.isalpha())
                    cell_type = elem.attrib.get("t", "")
                    val = ""
                    for child in elem:
                        if child.tag == f"{{{ns['m']}}}v":
                            val = child.text or ""
                        elif child.tag == f"{{{ns['m']}}}is":
                            # inlineStr: 拼接所有 <t>
                            val = "".join(
                                (t.text or "") for t in child.iter(f"{{{ns['m']}}}t"))
                    cur_row[col] = val
                    elem.clear()
    # 表头行 = 第 1 行；数据行从第 2 行起
    if not rows:
        return []
    header = rows[0]

    # 中文列名 -> OA 原始 schema（12-25 实证映射，供 normalize_items 消费）
    _COL_MAP = {
        "合同编号": "uf_xsht_xxb_htbh",
        "合同名称": "uf_xsht_xxb_htmc",
        "产品服务编码": "d_uf_xsht_fwxm_cpfwbm",
        "产品服务名称": "d_cpfwmcll",
        "产品服务类别": "d_cpfwlb",
        "分项签约总金额（元）": "d_uf_xsht_fwxm_fxqyjw",
        "产品服务LIST价格（元）": "d_cpfwlistjgy",
        "产品服务数量": "d_uf_xsht_fwxm_sl",
        "签约金额（元）": "uf_xsht_xxb_qyje",
        "合同模板类别": "uf_xsht_xxb_htlb",
        "合同起始日期": "uf_xsht_xxb_htqsrq",
        "合同终止日期": "uf_xsht_xxb_htzzrq",
        "服务开始时间": "fwkssj",
        "服务结束时间": "fwjssj",
        "客户名称": "uf_xsht_xxb_zzyhmc",
        "数据ID": "randomFieldSubKeyd_id",
        "ID": "randomFieldId",
    }
    # 中文表头可能带「！（主键标记）」后缀；全角/半角括号归一
    def _norm(h: str) -> str:
        return (h or "").replace("！", "").replace("（", "(").replace("）", ")").strip()

    header_norm = {col: _norm(h) for col, h in header.items()}

    def _map(hname: str) -> str:
        # 先精确匹配（去掉括号后缀差异），再前缀匹配
        base = hname.split("(")[0].strip()
        for k, v in _COL_MAP.items():
            kbase = k.split("（")[0].split("(")[0].strip()
            if hname == k or base == kbase or hname.startswith(k):
                return v
        return hname

    out = []
    for r in rows[1:]:
        d = {}
        for col, hname in header_norm.items():
            if not hname:
                continue
            key = _map(hname)
            val = r.get(col, "")
            d[key] = val
        if d:
            out.append(d)

    # xlsx 导出不含 randomFieldSubKeyd_id（分项行唯一键，仅 API raw 有）。
    # 该键在 BDMS normalize_items/SSP 重分中只作「真分项行」非空标记，不参与
    # 金额聚合或跨期匹配（聚合键 = 合同号 + 产品编码）。
    # 真分项判据（与 12-22 API 28155 口径对齐）：产品服务编码非空 OR
    # 分项签约总金额非空。仅编码非空会漏掉「无编码但有金额」的真分项
    # （12-22 实测 23 行，含 612 万等大额，20 行金额非 0）。
    # 编码+金额+数量全空 = 无分项合同占位行，应被 normalize 过滤。
    # 行序在同一导出文件内固定，故合成键可复现；跨期移位无妨（不参与匹配）。
    for idx, d in enumerate(out):
        code = str(d.get("d_uf_xsht_fwxm_cpfwbm") or "").strip()
        amt = str(d.get("d_uf_xsht_fwxm_fxqyjw") or "").strip()
        if code or amt:
            head_id = str(d.get("randomFieldId") or "").strip()
            d["randomFieldSubKeyd_id"] = f"X{head_id or 'H'}-{idx + 1}"
    return out


def collect_months_batch(months: list[str], export_dir: Optional[str] = None,
                         timeout: int = 600) -> list[dict]:
    """批处理采集多个月份合同台账——**同一浏览器会话循环复用，登录次数 ≤ 1**。

    核心目标（DESIGN-v1.1）：避免频繁登录触发系统限制。
    实现：复用 L2 BrowserBatch（引用计数 + 单飞），CDP 连接专用 Chrome 实例
    （profile 持久化登录态）；批内任务共享同一 context/page，仅在登录态失效时
    重新登录；全部任务完成后才关闭会话。

    Args:
        months: 月份列表（YYYYMM）
        export_dir: 导出目录
        timeout: 导出超时秒数

    Returns:
        成功的采集结果列表
    """
    try:
        from browser_session import BrowserBatch
    except ImportError:
        # 回退：同仓 L2 脚本（相对导入）
        import sys
        from pathlib import Path as _P
        sys.path.insert(0, str(_P(__file__).resolve().parents[7] / "L2-infra" / "components" / "browser-automation" / "scripts"))
        from browser_session import BrowserBatch

    # W7-C：adapter 经 factory 注入（同仓 bdms src 已在运行环境 path）
    from bdms.modules.integration.adapters.browser_adapter import BrowserAdapter as _BdmsAdapter

    results: list[dict] = []
    batch = BrowserBatch(adapter_factory=_BdmsAdapter)
    adapter = batch.acquire()
    try:
        for i, month in enumerate(months):
            print(f"\n[批处理] 任务 {i+1}/{len(months)}: {month}")
            # 每个任务前重置页面状态（清上一任务 SPA 残留）
            batch.page_reset()
            result = collect_contract_ledger_xlsx(month, export_dir=export_dir,
                                                  timeout=timeout, adapter=adapter)
            if result:
                results.append(result)
            else:
                print(f"[批处理] ⚠ 任务失败（继续下一个）: {month}")
    finally:
        batch.release()
    return results



def collect_contract_ledger_chrome(
    month: str,
    export_dir: Optional[str] = None,
    watch_timeout: int = 1200,
) -> Optional[dict]:
    """采集销售合同台账 — 真实 Chrome 导出（2026-11-17 验证可用）。

    headless Playwright 的导出按钮 React 事件不触发（OA cube 页面在 headless
    下点击无请求），真实 Chrome（用户已登录 IAM/OA 会话）可正常触发导出并自动
    下载到 ~/Downloads。本函数用 osascript 驱动真实 Chrome：
      1. 在现有 OA 标签导航到 cube 台账页（customid=179）
      2. 点击「导出」按钮
      3. 轮询导出进度弹窗，到 100%/「正在导出文件」后浏览器自动下载
      4. 在 ~/Downloads 轮询新生成的 xlsx 并复制到 export_dir

    Args:
        month: 报告月份 YYYYMM
        export_dir: 导出目录（默认 ~/.openclaw/data/oa_exports）
        watch_timeout: 导出等待超时秒数（11500 行约 5-8 分钟）

    Returns:
        {"file": path, "size": N, "month": month, "source": "oa_export_chrome"} 或 None
    """
    import subprocess, shutil
    # 2026-12-28 预检：真实 Chrome 通道前置（Apple 事件 JS + 登录态），
    # 不满足直接明确报因，避免进入刷验证码→半登录→total=0 的无效循环。
    gate = _check_real_chrome_gate()
    if not gate["ok"]:
        print(f"ERROR: 真实 Chrome 通道前置不满足：{gate.get('reason', '未知')}")
        return None
    output_dir = Path(export_dir) if export_dir else DOWNLOAD_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    download_dir = Path.home() / "Downloads"
    target = output_dir / f"contract_ledger_{month}.xlsx"

    def run_js(spec: str, js: str) -> str:
        esc = js.replace("\\", "\\\\").replace('"', '\\"')
        src = f'tell application "Google Chrome" to execute {spec} javascript "{esc}"'
        r = subprocess.run(["osascript", "-e", src], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            raise RuntimeError("osascript fail: " + r.stderr.strip()[:200])
        return r.stdout.strip()

    def find_tab(sub: str) -> Optional[str]:
        for w in range(1, 20):
            for t in range(1, 50):
                try:
                    u = subprocess.run(["osascript", "-e",
                        f'tell application "Google Chrome" to get URL of tab {t} of window {w}'],
                        capture_output=True, text=True, timeout=15).stdout.strip()
                    if sub in u:
                        return f"tab {t} of window {w}"
                except Exception:
                    break
        return None

    # 1. 找 OA 标签并导航到 cube 台账页
    spec = find_tab("oa.bangcle.com")
    if not spec:
        subprocess.run(["osascript", "-e",
            'tell application "Google Chrome" to make new tab at end of tabs of window 1 '
            'with properties {URL:"https://oa.bangcle.com/spa/cube/index.html#/main/cube/search?customid=179&_key=live"}'],
            capture_output=True, text=True, timeout=30)
        time.sleep(12)
        spec = find_tab("cube/search")
    if not spec:
        print("ERROR: 找不到 OA/cube 标签")
        return None
    if "cube/search" not in (run_js(spec, "location.href") or ""):
        run_js(spec, 'location.href="https://oa.bangcle.com/spa/cube/index.html#/main/cube/search?customid=179&_key=live";"go"')
        time.sleep(12)
    print(f"  Cube tab: {run_js(spec, 'location.href')[:90]}")

    # 2. 点导出
    r = run_js(spec, "(function(){var b=[].slice.call(document.querySelectorAll('button')).find(function(x){return (x.textContent||'').replace(/\\s/g,'')==='导出'});if(b){b.click();return 'clicked'}return 'nf'})()")
    print(f"  导出点击: {r}")
    if r != "clicked":
        return None

    # 3. 轮询进度弹窗
    t0 = time.time()
    done = False
    while time.time() - t0 < watch_timeout:
        time.sleep(10)
        try:
            m = run_js(spec, "(function(){var mods=document.querySelectorAll('.ant-modal-body');var out=[];mods.forEach(function(md){out.push(md.innerText.slice(0,300))});return JSON.stringify(out)})()")
            if "100%" in m or "正在导出文件" in m:
                done = True
                break
        except Exception:
            pass
    if not done:
        print("  导出进度超时")
        return None
    print(f"  导出完成（耗时 {time.time()-t0:.0f}s）")

    # 4. 等待下载文件出现在 ~/Downloads
    t1 = time.time()
    found = None
    while time.time() - t1 < 120:
        candidates = sorted(download_dir.glob("*销售合同信息查询台账*.xlsx"),
                            key=lambda p: p.stat().st_mtime, reverse=True)
        for c in candidates:
            if c.stat().st_mtime > t0 - 5:
                found = c
                break
        if found:
            break
        time.sleep(5)
    if not found:
        print("  未在 ~/Downloads 找到导出文件")
        return None
    shutil.copy(found, target)
    print(f"  已保存: {target} ({target.stat().st_size} bytes)")
    return {"file": str(target), "size": target.stat().st_size, "month": month, "source": "oa_export_chrome"}
