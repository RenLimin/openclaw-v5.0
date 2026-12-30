"""ONES 数据采集器

通过 Playwright 浏览器自动化访问 ONES 系统，导出项目数据。

登录流程：
  1. 优先使用已保存的 cookie（~/.openclaw/data/oa_exports/ones_auth.json）
  2. Cookie 过期时，用邮箱密码自动登录（limin.ren@bangcle.com）
  3. 登录成功后保存 cookie 供后续复用

ONES 认证方式（两种方案）：
  1. IAM SSO（推荐）：IAM 登录后点击 ONES 面板 → 打开新标签页 → 经过 OA shell 中转 → ONES 自动认证
  2. 邮箱密码（备用）：凭据取自 ~/.openclaw/secrets（ones.basic / iam.email_*）
  - 认证成功后 ONES 设置 ones-lt cookie（= token）
  - 注意：面板点击用 context.on('page') 监听，不能手动检查 context.pages

3 个筛选器：
  1. 2026周报-签约项目统计
  2. 2026周报-POC&提前实施统计
  3. 2026-签约项目异常处置
"""

import json
import time
from pathlib import Path
from typing import Optional

from .iam_auth import (
    ensure_logged_in, get_cookie, set_cookie, login_ones, ones_credentials,
)

ONES_BASE = "https://ones.bangcle.com"
EXPORT_DIR = Path.home() / ".openclaw" / "data" / "ones_exports"
AUTH_FILE = Path.home() / ".openclaw" / "data" / "oa_exports" / "ones_auth.json"

# 3 个筛选器配置（filter_id 待探索后填充）
FILTERS = [
    {"name": "2026周报-签约项目统计", "filter_id": ""},
    {"name": "2026周报-POC&提前实施统计", "filter_id": ""},
    {"name": "2026-签约项目异常处置", "filter_id": ""},
    {"name": "2026-递延合同履约项-签约项目", "filter_id": ""},
]

# 导出全量列（owner 2026-12-29：预测需全量 ONES 数据，不得因视图导出配置缺列而失真）。
# 该视图「导出工作项」可选属性共 1075 个；视图默认导出列可被人为改坏（如被重置为
# 系统默认 11 列），导致 repredict 拿到的 CSV 缺 BI-履约ID/验收时点/验收方式 等关键列。
# 因此采集时显式逐列勾选，与视图保存配置解耦（只变更本次导出，不保存共享视图）。
# 顺序 = 参考报表「原始列 0-39」（compute_columns.get_sign_column_order）。
EXPORT_FULL_COLUMNS = [
    "BI-履约ID", "最终用户名称", "客户名称", "责任销售（履约项）", "责任销售所属团队",
    "负责人", "所属项目", "项目类型(概览)", "项目状态", "立项日期",
    "基线-预估结项日期", "实际结项日期", "销售合同编号", "合同名称", "直签或代理",
    "合同归档日期", "合同开始日期", "合同结束日期", "交付服务开始日期", "交付服务结束日期",
    "合同验收条款", "验收时点", "验收方式", "标题", "标准产品/服务序号",
    "履约类型", "所属产线", "状态", "履约项异常/变更备注", "履约项优先级",
    "预估交付完成日期", "预算-预估交付完成日期", "交付邮件发送日期",
    "实际服务/授权开始日期", "实际服务/授权结束日期", "预估验收完成日期",
    "预算-预估验收完成日期", "备注", "PMO备注", "ID",
]
# 额外关键字段：服务级「创建时间」（用于判定履约项是否在上次预测之后新增）
EXPORT_EXTRA_COLUMNS = ["创建时间"]


def _ensure_setup():
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)


def _load_ones_cookies() -> list[dict]:
    """加载已保存的 ONES cookie"""
    if AUTH_FILE.exists():
        data = json.loads(AUTH_FILE.read_text(encoding="utf-8"))
        return data.get("cookies", [])
    return []


def _inject_cookies(context, cookies: list[dict]):
    """注入 cookie 到 Playwright context"""
    for c in cookies:
        try:
            context.add_cookies([{
                "name": c["name"],
                "value": c["value"],
                "domain": c.get("domain", ".ones.bangcle.com"),
                "path": c.get("path", "/"),
                "secure": c.get("secure", True),
                "httpOnly": c.get("httpOnly", True),
            }])
        except Exception:
            pass


def _is_ones_authenticated(page) -> bool:
    """检查 ONES 是否已认证"""
    body = page.evaluate("() => document.body.innerText")
    return "工作台" in body or "交付中心" in body


def _ensure_ones_logged_in(context, page, batch_mode: bool = False):
    """确保 ONES 已登录

    Args:
        batch_mode: 批处理模式（CDP 连接专用实例，登录态已在 profile）。
                    此时只验证登录态，不注入 cookie（避免覆盖 profile 更全会话）。
    """
    if batch_mode:
        # 批处理：登录态由专用 Chrome profile 持久化，直接验证
        try:
            page.goto(f"{ONES_BASE}/project/", timeout=30000)
            time.sleep(15)
            if _is_ones_authenticated(page):
                print("[ONES] ✅ 批处理会话登录态有效（profile 持久化）")
                return True
            print("[ONES] ⚠️ 批处理会话登录态失效，尝试重新登录...")
        except Exception as e:
            print(f"[ONES] ⚠️ 批处理会话验证异常: {e}")
        # 失效：走邮箱密码登录（独立浏览器，登录后 cookie 回写池）
        print("[ONES] 邮箱密码登录（批处理失效重登）...")
        _ones_email, _ones_pass = ones_credentials()
        if login_ones(_ones_email, _ones_pass):
            cookies = _load_ones_cookies()
            _inject_cookies(context, cookies)
            return True
        return False

    # 尝试用保存的 cookie
    cookies = _load_ones_cookies()
    if cookies:
        _inject_cookies(context, cookies)
        page.goto(f"{ONES_BASE}/project/", timeout=30000)
        time.sleep(15)
        if _is_ones_authenticated(page):
            print("[ONES] ✅ Cookie 认证成功")
            return True
        print("[ONES] ⚠️ Cookie 已过期，重新登录...")
    
    # Cookie 不可用，用邮箱密码登录
    print("[ONES] 邮箱密码登录...")
    _ones_email, _ones_pass = ones_credentials()
    if login_ones(_ones_email, _ones_pass):
        cookies = _load_ones_cookies()
        _inject_cookies(context, cookies)
        return True
    
    return False


def _navigate_to_filter(page, filter_name: str) -> bool:
    """导航到指定筛选器（通过 我的工作台 → 筛选器 tab）

    操作步骤：
    1. 点击左侧菜单 '我的工作台'
    2. 点击右侧 '筛选器' tab
    3. 点击对应筛选器子 tab（如 '2026周报-签约项目'）

    幂等优化（2026-12-20 批处理修复）：
      若当前页面已在筛选器视图（URL 含 /filter/），直接返回 True，
      避免 UI 点击链被残留弹窗/宽泛文本匹配干扰。
    """
    # 筛选器名称 → tab 显示名称映射
    filter_tab_map = {
        "2026周报-签约项目统计": "2026周报-签约项目",
        "2026周报-POC&提前实施统计": "2026周报-POC&提前实施",
        "2026-签约项目异常处置": "2026-签约项目异常处置",
    }
    tab_name = filter_tab_map.get(filter_name, filter_name)

    # Step 0.0: 筛选器视图 ID 直跳（2026-12-21 根治）
    # 直接从筛选器列表抓到的真实 view ID。URL 直跳绕开 ONES 任务详情 modal
    # 对 UI 点击链的拦截（task-detail-module-title-text 截获 pointer events），
    # 也避免批处理复用 page 时 tab 高亮误判。
    filter_view_ids = {
        "2026周报-签约项目统计": "5wY9X4m8",
        "2026周报-POC&提前实施统计": "KxnjPRY7",
        "2026-签约项目异常处置": "NWPaa48w",
        "2026-递延合同履约项-签约项目": "CKJdFrxS",
    }
    view_id = filter_view_ids.get(filter_name)
    if view_id:
        try:
            target_url = f"{ONES_BASE}/project/#/workspace/team/RZxvwUZ8/filter/view/{view_id}"
            if "/filter/view/" + view_id not in page.url:
                print(f"  [导航] 直跳筛选器视图 {filter_name} ({view_id})...")
                page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
                time.sleep(5)
                # 清理任务详情 modal（直跳后仍可能弹出）
                try:
                    page.evaluate("""() => {
                        var modals = document.querySelectorAll('.ones-modal-wrap');
                        for (var i = 0; i < modals.length; i++) {
                            var m = modals[i];
                            if (m.className.indexOf('task-detail-dialog') !== -1
                                    || m.className.indexOf('table-setting-dialog') !== -1) {
                                m.remove();
                            }
                        }
                        var masks = document.querySelectorAll('.ones-modal-mask');
                        for (var i = 0; i < masks.length; i++) { masks[i].remove(); }
                    }""")
                    time.sleep(2)
                except Exception:
                    pass
                print(f"  [导航] 已到达 {page.url[-50:]}")
                return True
            else:
                print(f"  [导航] 已在目标视图（{view_id}），跳过")
                return True
        except Exception as e:
            print(f"  [导航] 直跳失败: {e}，回退 UI 导航链")

    # Step 0: 幂等短路——已在**目标筛选器**视图则直接返回
    # 2026-12-21 修复：原短路只看 URL 含 /filter/，批处理复用同一 page 时
    # 第 2/3 个筛选器会误判"已在视图"而跳过导航，导致全部导出同一视图。
    # 现要求当前页面确实处于目标筛选器（URL 视图 ID 或页面标题/高亮 tab 匹配）。
    try:
        current = page.url
        if "/filter" in current and "task/" not in current:
            # 尝试读当前筛选器名：优先取页面中处于激活态的 tab 文本
            active_name = None
            try:
                active_name = page.evaluate("""() => {
                    // 常见 ONES 激活 tab 特征：aria-selected/active class + 文本
                    const cands = document.querySelectorAll('[aria-selected="true"], .ones-tab-active, [class*="active"][class*="tab"], li[class*="selected"]');
                    for (const el of cands) {
                        const t = (el.textContent || '').trim();
                        if (t && t.length > 2 && t.length < 30) return t;
                    }
                    return null;
                }""")
            except Exception:
                pass
            # 归一化后比较（tab 名可能带省略号/前后缀）
            def norm(x):
                return re.sub(r"[\s\u2026…]+", "", x or "")
            if active_name and norm(active_name) and                (norm(tab_name) in norm(active_name) or norm(active_name) in norm(tab_name)):
                print(f"  [导航] 已在目标筛选器视图（{active_name}），跳过导航")
                return True
            # URL 带视图 ID 时无法直接反查名称，保守起见不短路（走导航链，可幂等）
            print(f"  [导航] 当前视图 {active_name or '未知'} 与目标 {tab_name} 不一致，继续导航")
    except Exception:
        pass

    # Step 0.5: 直接导航到筛选器列表页（root 路由，避开残留任务详情页）
    # 2026-12-20 修复：复用 page 时 ONES SPA 会保留上次任务详情 hash，
    # UI 点击链会被任务详情页的 div 拦截；直接导航到干净列表页更可靠。
    try:
        page.goto(f"{ONES_BASE}/project/#/workspace/team/RZxvwUZ8/filter",
                  wait_until="domcontentloaded", timeout=30000)
        time.sleep(5)
        # 2026-12-21 修复：ONES 打开筛选器列表时默认弹出任务详情 modal，
        # 会拦截后续 tab 点击（pointer events 被 task-detail-module-title-text 截获）。
        # goto 后立即清理 modal，避免导航链卡死。
        try:
            page.evaluate("""() => {
                var modals = document.querySelectorAll('.ones-modal-wrap');
                for (var i = 0; i < modals.length; i++) {
                    var m = modals[i];
                    if (m.className.indexOf('task-detail-dialog') !== -1
                            || m.className.indexOf('table-setting-dialog') !== -1) {
                        m.remove();
                    }
                }
                var masks = document.querySelectorAll('.ones-modal-mask');
                for (var i = 0; i < masks.length; i++) {
                    masks[i].remove();
                }
            }""")
            time.sleep(2)
        except Exception:
            pass
    except Exception as e:
        print(f"  [警告] 直接导航筛选器列表失败: {e}")

    # Step 1: 点击左侧 '我的工作台'
    print(f"  [导航] 点击 '我的工作台'...")
    try:
        workspace_link = page.locator('a, span, div').filter(has_text='我的工作台').first
        if workspace_link.count() > 0:
            workspace_link.click()
            time.sleep(3)
        else:
            # 直接导航
            page.goto(f"{ONES_BASE}/project/#/workspace", timeout=20000)
            time.sleep(5)
    except Exception as e:
        print(f"  [警告] 点击工作台失败: {e}，尝试直接导航")
        page.goto(f"{ONES_BASE}/project/#/workspace", timeout=20000)
        time.sleep(5)

    # Step 2: 点击 '筛选器' tab
    print(f"  [导航] 点击 '筛选器' tab...")
    try:
        filter_tab = page.locator('[role=tab], [class*=tab], a, span, div').filter(has_text='筛选器').first
        if filter_tab.count() > 0:
            filter_tab.click()
            time.sleep(3)
        else:
            print("  [警告] 未找到 '筛选器' tab")
    except Exception as e:
        print(f"  [警告] 点击筛选器失败: {e}")

    # Step 3: 点击具体筛选器子 tab
    print(f"  [导航] 点击 '{tab_name}'...")
    try:
        sub_tab = page.locator('[role=tab], [class*=tab], a, span, div, li').filter(has_text=tab_name).first
        if sub_tab.count() > 0:
            sub_tab.click()
            time.sleep(5)
        else:
            print(f"  [警告] 未找到 '{tab_name}'，尝试部分匹配")
            sub_tab = page.locator('a, span, div, li').filter(has_text=tab_name[:6]).first
            if sub_tab.count() > 0:
                sub_tab.click()
                time.sleep(5)
    except Exception as e:
        print(f"  [警告] 点击子 tab 失败: {e}")

    # Step 3.5: 关闭可能弹出的任务详情弹窗（ONES 打开筛选器时默认弹第一个任务）
    try:
        page.evaluate("""() => {
            var modals = document.querySelectorAll('.ones-modal-wrap');
            for (var i = 0; i < modals.length; i++) {
                var m = modals[i];
                if (m.className.indexOf('task-detail-dialog') !== -1
                        || m.className.indexOf('table-setting-dialog') !== -1) {
                    m.remove();
                }
            }
            var masks = document.querySelectorAll('.ones-modal-mask');
            for (var i = 0; i < masks.length; i++) {
                masks[i].remove();
            }
        }""")
        time.sleep(2)
    except Exception:
        pass

    return True


def _selected_count(page) -> int:
    """读取「已选属性（共 N 个）」的 N（左栏=实际导出列，唯一可靠依据）。"""
    import re
    t = page.evaluate("() => {const m=document.querySelector('.ones-modal-wrap');return m?m.innerText:''}")
    m = re.search(r"已选属性\s*\n?\s*（共\s*(\d+)\s*个）", t)
    return int(m.group(1)) if m else -1


def _read_selected_columns(page) -> list:
    """读「已选属性」区当前已选列名（2026-12-30 新增）。

    弹窗「已选属性（共 N 个）」标题下的父容器即已选区。
    """
    try:
        info = page.evaluate(r"""() => {
      const m = document.querySelector('.ones-modal-wrap');
      if (!m) return null;
      const all = [...m.querySelectorAll('*')];
      const title = all.find(e => /^已选属性/.test((e.textContent||'').trim()) && (e.textContent||'').trim().length < 20);
      if (!title) return null;
      const box = title.parentElement;
      const names = [];
      box.querySelectorAll('*').forEach(e => {
        if (e === title) return;
        const t = (e.textContent || '').trim();
        if (t && t.length < 25 && !/已选属性|共\s*\d+\s*个/.test(t)) names.push(t);
      });
      const seen = new Set(); const uniq = [];
      for (const n of names) { if (!seen.has(n)) { seen.add(n); uniq.push(n); } }
      return uniq;
    }""")
        return info or []
    except Exception:
        return []


def _select_full_export_columns(page, timeout: int = 30) -> dict:
    """在「选择表头导出内容」弹窗中确保全量列在左栏「已选属性」（只改本次导出，不保存视图）。

    2026-12-30 优化（浏览器路径内）：
      原实现无脑逐列勾选全部 40 列（每列 ~3.5s → ~63 分钟），且视图默认配置
      往往已含目标 40 列。改为**增量勾选**：先读已选名单，只勾缺失列
      （实测仅「创建时间」1 列），耗时从 63 分钟降到 ~5s。
      若视图被改坏（已选 0 列），自动回退到全量逐列勾选。

    ONES 导出弹窗结构：
      - 可选属性搜索框：input[placeholder='搜索可选属性']（结果区在**上部**）
      - 已选属性面板：**下部**，标题「已选属性（共 N 个）」，N = 实际导出列数
      - 点击可选行即把该属性加入左栏（+1）；再点则取消（-1）
    判定依据用**左栏计数变化**（可选区 checked 状态不可靠）。

    Returns:
        {"selected": [...已加入...], "missing": [...未找到...], "added": int, "left_count": int}
    """
    targets = list(EXPORT_FULL_COLUMNS) + list(EXPORT_EXTRA_COLUMNS)
    already = _read_selected_columns(page)
    missing_cols = [c for c in targets if c not in already]
    if already:
        print(f"  [列选择] 视图已选 {len(already)} 列，目标 {len(targets)} 列，"
              f"需补勾 {len(missing_cols)} 列: {missing_cols}")
    else:
        print(f"  [列选择] 视图已选 0 列（可能被改坏），回退全量逐列勾选 {len(targets)} 列")

    search = page.locator("input[placeholder='搜索可选属性']").first
    # 短路：目标列已全部在已选面板中（ONES 会按用户持久化勾选，重跑常已 47 列），
    # 直接返回，跳过逐列搜索+点击（2026-12-30：每视图省约 2 分钟）。
    if already and not missing_cols:
        cnt0 = _selected_count(page)
        if cnt0 >= len(targets):
            print(f"  [列选择] 已覆盖全部 {len(targets)} 目标列（左栏 {cnt0}），跳过勾选")
            return {"selected": list(targets), "missing": [], "added": 0, "left_count": cnt0}
        print(f"  [列选择] 列名虽齐但左栏计数 {cnt0} < {len(targets)}，回退逐列校验")
    selected, missing, added = [], [], 0
    for col in missing_cols:
        ok = False
        for attempt in range(2):
            try:
                before = _selected_count(page)
                search.click(timeout=8000)
                search.fill("")
                time.sleep(0.4)
                search.fill(col)
                time.sleep(1.3)
                items = page.evaluate(r"""() => {
      const out=[];
      document.querySelectorAll('input[type=checkbox]').forEach(c=>{
        const l=c.closest('label')||c.parentElement;
        const t=(l?(l.innerText||''):'').trim();
        const r=c.getBoundingClientRect();
        if(r.width||r.height) out.push({txt:t, checked:c.checked, disabled:c.disabled,
                                     x:Math.round(r.x), y:Math.round(r.y)});
      });
      return out;
    }""")
                match = [i for i in items if i["txt"] == col]
                if not match:
                    break
                t = match[0]
                page.mouse.click(t["x"] + 7, t["y"] + 7)
                time.sleep(1.0)
                after = _selected_count(page)
                if after == before + 1:
                    ok = True
                    break
                if after == before - 1:
                    page.mouse.click(t["x"] + 7, t["y"] + 7)
                    time.sleep(1.0)
                    if _selected_count(page) == before:
                        ok = True
                        break
            except Exception:
                continue
        if ok:
            selected.append(col)
            added += 1
        else:
            missing.append(col)
    try:
        search.fill("")
        time.sleep(0.3)
    except Exception:
        pass
    # 权威校验：左栏计数必须 >= 目标数
    cnt = _selected_count(page)
    if cnt < len(targets):
        missing = sorted(set(missing) | set(c for c in targets if c not in already and c not in selected))
    return {"selected": selected, "missing": missing, "added": added, "left_count": cnt}


def _open_export_dialog(page) -> bool:
    """打开「导出工作项」→「选择表头导出内容」弹窗。返回是否成功。"""
    try:
        page.locator('.more-menu-icon').first.click()
        time.sleep(1.2)
        item = page.locator('.ones-dropdown-menu-item-content').filter(has_text='导出工作项').first
        if item.count() == 0:
            item = page.locator('.ones-dropdown-menu-item-content').filter(has_text='导出').first
        if item.count() == 0:
            return False
        item.click()
        time.sleep(2.5)
        return page.locator('.ones-modal-wrap').count() > 0
    except Exception:
        return False


def _click_export(page, timeout: int = 30, filename_prefix: str = "") -> Optional[str]:
    """点击导出按钮并等待下载

    操作步骤：
    1. 关闭残留的任务详情弹窗（modal，复用 page 时常见）
    2. 点击 ONES 功能菜单中的 '导出原始数据'
    3. 等待弹窗出现
    4. 点击 '确认' 按钮
    5. 等待下载完成

    Args:
        filename_prefix: 文件名前缀（区分不同筛选器的导出）

    Returns:
        下载文件路径或 None
    """
    print("  [导出] 关闭残留弹窗...")
    try:
        page.evaluate("""() => {
            var modals = document.querySelectorAll('.ones-modal-wrap');
            for (var i = 0; i < modals.length; i++) {
                var m = modals[i];
                if (m.className.indexOf('task-detail-dialog') !== -1
                        || m.className.indexOf('table-setting-dialog') !== -1) {
                    m.remove();
                }
            }
            var masks = document.querySelectorAll('.ones-modal-mask');
            for (var i = 0; i < masks.length; i++) {
                masks[i].remove();
            }
        }""")
        time.sleep(1)
    except Exception:
        pass

    print("  [导出] 打开功能菜单 → 导出工作项（全量列）...")
    try:
        menu_btn = page.locator('.more-menu-icon').first
        menu_btn.click()
        time.sleep(1.5)
        item = page.locator('.ones-dropdown-menu-item-content').filter(has_text='导出工作项').first
        if item.count() == 0:
            item = page.locator('.ones-dropdown-menu-item-content').filter(has_text='导出').first
        if item.count() == 0:
            print("  [导出] ❌ 未找到「导出工作项」菜单项")
            return None
        # 用真实坐标点击（避免 Playwright 命中隐藏同名节点）
        box = item.bounding_box()
        if box:
            page.mouse.click(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
        else:
            item.click()
        time.sleep(2.5)
        if page.locator('.ones-modal-wrap').count() == 0:
            print("  [导出] ❌ 「选择表头导出内容」弹窗未打开")
            return None

        info = _select_full_export_columns(page, timeout=timeout)
        _total = len(EXPORT_FULL_COLUMNS) + len(EXPORT_EXTRA_COLUMNS)
        _cnt = info.get("left_count", -1)
        print(f"  [导出] 全量列选择: 左栏计数 {_cnt}/{_total}，"
              f"本次新增 {info['added']}，未生效 {info['missing'] or '无'}")
        if _cnt < _total:
            print(f"  [导出] ❌ 左栏计数不足（{_cnt}<{_total}），中止导出")
            return None

        # 确定下载（primary 按钮精确匹配）
        with page.expect_download(timeout=timeout * 1000) as download_info:
            confirm = page.locator('button.ones-button-primary').filter(has_text='确定').first
            if confirm.count() == 0:
                confirm = page.locator('button').filter(has_text='确定').first
            if confirm.count() == 0:
                confirm = page.locator('button').filter(has_text='确认').first
            cbox = confirm.bounding_box()
            if cbox:
                page.mouse.click(cbox['x'] + cbox['width'] / 2, cbox['y'] + cbox['height'] / 2)
            else:
                confirm.click()
        download = download_info.value
        if filename_prefix:
            save_path = EXPORT_DIR / f"{filename_prefix}_{download.suggested_filename}"
        else:
            save_path = EXPORT_DIR / download.suggested_filename
        download.save_as(str(save_path))
        # 哨兵校验 0：0 字节直接判失败（ONES 异步导出竞态会偶发空流，2026-12-30 #3 首跑实测）。
        # 必须在读表头之前判，否则空文件 next(csv.reader) 抛 StopIteration 被下方 except 吞掉，造成假成功。
        if save_path.stat().st_size == 0:
            print(f"  [导出] ❌ 下载文件 0 字节（异步导出竞态），判定失败: {save_path}")
            try:
                save_path.unlink()
            except Exception:
                pass
            return None
        # 哨兵校验：下载文件必须含全量关键列，否则删除残表并判失败（防静默失真）
        try:
            import csv as _csv
            with open(save_path, newline="", encoding="utf-8-sig") as f:
                header = next(_csv.reader(f))
            lack = [c for c in ("BI-履约ID", "验收时点", "验收方式", "创建时间") if c not in header]
            if lack:
                print(f"  [导出] ❌ 下载文件缺关键列 {lack}，判定失败并删除残表: {save_path}")
                try:
                    save_path.unlink()
                except Exception:
                    pass
                return None
        except Exception as e:
            print(f"  [导出] ⚠️ 下载文件列校验异常: {e}")
        print(f"  [导出] 下载完成: {save_path}")
        return str(save_path)
    except Exception as e:
        print(f"  [导出] 导出失败: {e}")

    return None


def _export_with_retry(page, filter_name: str) -> Optional[str]:
    """点击导出；若首轮失败（如 ONES 异步导出竞态导致 0 字节），重新导航后自动重试 1 次。

    2026-12-30 真机实测：视图 #3 首跑落 0 字节被判失败，人工重跑即成功，证明瞬时竞态可自愈。
    只重试导出阶段（导航成功后）；导航本身失败不在此重试。
    """
    download_path = _click_export(page, timeout=60, filename_prefix=filter_name)
    if download_path:
        return download_path
    print("  [ONES] 首轮导出失败，重新导航后自动重试 1 次…")
    if not _navigate_to_filter(page, filter_name):
        return None
    return _click_export(page, timeout=60, filename_prefix=filter_name)


def collect(filter_name: str, export_dir: Optional[str] = None,
           adapter=None) -> Optional[str]:
    """导出指定筛选器的数据（通过 ONES 自带导出功能）

    操作流程（基于人工操作截图）：
    1. 登录 ONES
    2. 点击左侧 '我的工作台'
    3. 点击右侧 '筛选器' tab
    4. 点击具体筛选器子 tab（如 '2026周报-签约项目'）
    5. 点击 '导出原始数据'
    6. 点击弹窗 '确认'
    7. 等待下载完成

    Args:
        filter_name: 筛选器名称
        export_dir: 导出目录
        adapter: 可选的浏览器适配器。传入时复用其 context/page（批处理模式），
                 不传则新建浏览器（兼容旧调用）。adapter 需提供：
                 - adapter.context / adapter.page（Playwright context/page）
                 - adapter.navigate(url, wait_network_idle, timeout)
                 - adapter.close()

    Returns:
        导出的 CSV 文件路径
    """
    _ensure_setup()
    output_dir = Path(export_dir) if export_dir else EXPORT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    if adapter is not None:
        # 批处理模式：复用已有 context/page，不新建浏览器
        context = getattr(adapter, "context", None)
        page = getattr(adapter, "page", None)
        if context is None or page is None:
            # 兼容 BrowserAdapter（私有属性 _context/_page）
            context = getattr(adapter, "_context", None)
            page = getattr(adapter, "_page", None)
        # 清理任务残留的新 tab（防残留堆积）
        try:
            for pg in list(context.pages):
                if pg is not page and pg.url != "about:blank":
                    pg.close()
        except Exception:
            pass

        try:
            # Step 1: 登录（复用已有会话，仅失效时重登）
            print(f"[ONES] Step 1: 确认登录态...")
            if not _ensure_ones_logged_in(context, page, batch_mode=True):
                print("❌ ONES 登录失败")
                return None

            # Step 2-4: 导航到筛选器
            print(f"[ONES] Step 2-4: 导航到筛选器...")
            if not _navigate_to_filter(page, filter_name):
                return None

            # Step 5-7: 点击导出并等待下载（含 1 次瞬时竞态自动重试）
            print(f"[ONES] Step 5-7: 导出数据...")
            download_path = _export_with_retry(page, filter_name)
            if download_path:
                print(f"✅ ONES 采集完成: {download_path}")
                return download_path
            else:
                print("❌ 导出失败")
                return None

        except Exception as e:
            print(f"❌ ONES 采集异常: {e}")
            import traceback
            traceback.print_exc()
            return None
        # 不 close：会话由批处理统一管理
        return None

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        print(f"依赖未安装: {e}")
        return None

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True, viewport={"width": 1920, "height": 1080})
        page = context.new_page()

        try:
            # Step 1: 登录
            print(f"[ONES] Step 1: 登录...")
            if not _ensure_ones_logged_in(context, page):
                print("❌ ONES 登录失败")
                return None

            # Step 2-4: 导航到筛选器
            print(f"[ONES] Step 2-4: 导航到筛选器...")
            if not _navigate_to_filter(page, filter_name):
                return None

            # Step 5-7: 点击导出并等待下载（含 1 次瞬时竞态自动重试）
            print(f"[ONES] Step 5-7: 导出数据...")
            download_path = _export_with_retry(page, filter_name)
            if download_path:
                print(f"✅ ONES 采集完成: {download_path}")
                return download_path
            else:
                print("❌ 导出失败")
                return None

        except Exception as e:
            print(f"❌ ONES 采集异常: {e}")
            import traceback
            traceback.print_exc()
            return None
        finally:
            browser.close()


def collect_all(export_dir: Optional[str] = None) -> list[str]:
    """导出所有筛选器的数据（每次任务新建浏览器，兼容旧行为）

    Returns:
        导出的文件路径列表
    """
    results = []
    for f in FILTERS:
        path = collect(f["name"], export_dir)
        if path:
            results.append(path)
    return results


def collect_all_batch(export_dir: Optional[str] = None) -> list[str]:
    """批处理导出所有筛选器——**同一浏览器会话循环复用，登录次数 ≤ 1**。

    核心目标（DESIGN-v1.1）：避免频繁登录触发系统限制。
    实现：复用 L2 BrowserBatch（引用计数 + 单飞），CDP 连接专用 Chrome 实例
    （profile 持久化登录态）；批内任务共享同一 context/page，仅在登录态失效时
    重新登录；全部任务完成后才关闭会话。

    Returns:
        导出的文件路径列表
    """
    try:
        from browser_session import BrowserBatch
    except ImportError:
        # 回退：同仓 L2 脚本（相对导入）
        import sys
        from pathlib import Path as _P
        sys.path.insert(0, str(_P(__file__).resolve().parents[7] / "L2-infra" / "components" / "browser-automation" / "scripts"))
        from browser_session import BrowserBatch
    # 确保 bdms（BrowserAdapter）在 path（browser_session.acquire 内部 import）
    import sys
    from pathlib import Path as _P
    _bdms_src = _P(__file__).resolve().parents[7] / "L4-proprietary" / "components" / "bdms" / "src"
    if str(_bdms_src) not in sys.path:
        sys.path.insert(0, str(_bdms_src))

    results: list[str] = []
    batch = BrowserBatch()
    adapter = batch.acquire()
    try:
        for i, f in enumerate(FILTERS):
            print(f"\n[批处理] 任务 {i+1}/{len(FILTERS)}: {f['name']}")
            # 每个任务前重置页面状态（清上一任务 SPA 残留）
            batch.page_reset()
            path = collect(f["name"], export_dir, adapter=adapter)
            if path:
                results.append(path)
            else:
                print(f"[批处理] ⚠ 任务失败（继续下一个）: {f['name']}")
    finally:
        batch.release()
    return results


def load_ones_abnormal_projects() -> "pd.DataFrame":
    """加载 ONES 异常项目数据

    优先从已保存的 JSON 文件加载（快速），
    如果文件不存在则通过 ONES API 采集。

    Returns:
        异常项目 DataFrame
    """
    import urllib.request
    import urllib.error
    import pandas as pd

    # 方案1: 从已保存的 JSON 文件加载
    json_file = EXPORT_DIR / "ones_projects_api.json"
    if json_file.exists():
        all_projects = json.loads(json_file.read_text(encoding="utf-8"))
    else:
        # 方案2: 通过 ONES API 采集
        AUTH_FILE = Path.home() / ".openclaw" / "data" / "oa_exports" / "ones_auth.json"
        data = json.loads(AUTH_FILE.read_text(encoding="utf-8"))
        cookies = data.get("cookies", [])
        cookie_str = "; ".join(f'{c["name"]}={c["value"]}' for c in cookies)

        url = "https://ones.bangcle.com/project/api/project/auth/login"
        _ones_email, _ones_pass = ones_credentials()
        payload = json.dumps({"email": _ones_email, "password": _ones_pass}).encode()
        req = urllib.request.Request(url, data=payload, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Cookie", cookie_str)
        resp = urllib.request.urlopen(req, timeout=10)
        result = json.loads(resp.read().decode())
        token = result["user"]["token"]
        user_id = result["user"]["uuid"]

        headers = {
            "Ones-User-Id": user_id,
            "Ones-Auth-Token": token,
            "Referer": "https://ones.bangcle.com/",
            "Content-Type": "application/json",
        }
        graphql_url = "https://ones.bangcle.com/project/api/project/team/RZxvwUZ8/items/graphql"

        all_projects = []
        offset = 0
        page_size = 200
        while True:
            query = f'{{ projects(limit: {page_size}, offset: {offset}) {{ uuid name type status {{ name }} owner {{ name }} createTime }} }}'
            gq = json.dumps({"query": query}).encode()
            req = urllib.request.Request(graphql_url, data=gq, method="POST", headers=headers)
            resp = urllib.request.urlopen(req, timeout=30)
            body = json.loads(resp.read().decode())
            projects = body.get("data", {}).get("projects", [])
            if not projects:
                break
            all_projects.extend(projects)
            offset += page_size
            if len(projects) < page_size:
                break

    # 筛选异常项目
    abnormal = [p for p in all_projects if p.get("status", {}).get("name") == "项目异常"]

    # 转换为 DataFrame
    df = pd.DataFrame(abnormal)
    if not df.empty:
        df["status_name"] = df["status"].apply(lambda x: x.get("name", "") if isinstance(x, dict) else "")
        df["owner_name"] = df["owner"].apply(lambda x: x.get("name", "") if isinstance(x, dict) else "")
        df = df.drop(columns=["status", "owner"], errors="ignore")
        df = df.rename(columns={"status_name": "状态", "owner_name": "项目经理", "uuid": "项目UUID", "name": "项目名称", "type": "类型", "createTime": "创建时间"})

    return df


if __name__ == "__main__":
    import sys
    filter_name = sys.argv[1] if len(sys.argv) > 1 else "2026周报-签约项目统计"
    result = collect(filter_name)
    if result:
        print(f"\n=== 导出完成 ===")
        print(f"文件: {result}")
    else:
        print("\n=== 导出失败 ===")
