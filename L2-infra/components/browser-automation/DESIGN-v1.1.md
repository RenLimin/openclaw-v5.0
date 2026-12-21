# browser-automation v1.1 — 浏览器会话批处理复用（避免频繁登录）

> L2 基础设施层 · 浏览器自动化基础设施 · **v1.1**
>
> **2026-12-20**：新增「批处理会话复用」机制。目标：一批采集任务（如 ONES 多筛选器导出、
> OA 多月份台账）共享**同一个浏览器页面/登录态**，只在批处理开始时登录一次，
> 全部任务完成后才关闭，避免「每次任务 launch→login→close」触发系统登录频次限制。
> **版本**: v1.1 · **前置**: DESIGN-v1.0.md（空占位定位 + 真实能力分布）
> **变更历史**:
> - 2026-12-13 · v1.0 · 存量文档版本号统一治理（内容不变）
> - 2026-12-20 · v1.1 · 新增批处理会话复用机制（本文件）

## 1. 问题定义

### 1.1 现状（实证）

| 位置 | 现状 | 风险 |
|---|---|---|
| `ones_collector.collect_all()` (L4) | `for f in FILTERS: collect(f)` — 每次 `collect()` 内 `sync_playwright() + chromium.launch() + login + close` | **N 个筛选器 = N 次独立浏览器会话 + N 次登录态验证** |
| `oa_collector.collect_contract_ledger_xlsx()` (L4) | 单次调用内 launch→login→close；被外层多次调用时同样重复 | 多月份采集时重复登录 |
| `BrowserAdapter` (L4 bdms) | 单任务适配，无批处理入口；`launch(cdp_url=...)` 默认 `None`（走新起浏览器） | CDP 复用能力存在但默认关闭 |
| `ensure_chrome.py` (L2) | 进程级幂等（ensure/status/stop），**不管页面级任务编排** | 实例常驻但无「任务队列+单页复用」 |

### 1.2 根因

- **会话生命周期 = 单任务生命周期**：没有「批处理」抽象，任务之间无法共享浏览器上下文。
- **无引用计数**：无法判断「全部任务完成」，也就无法安全地延迟关闭。
- **登录态复用只做了一半**：Cookie 池（`iam_cookies.json`，TTL 12h）减少了密码输入，但每次新浏览器仍要注入 cookie + 验证登录态；ONES 的 `localStorage.ct` 同步也只在新 context 内有效。

### 1.3 业务目标

> **避免频繁登录触发系统限制**（用户 2026-12-20 明确）。

量化目标：一批 N 个任务，**登录次数 ≤ 1**（首个任务登录，后续复用；仅当登录态失效才重新登录）。

## 2. 设计目标与非目标

### 目标
1. 一批任务共享**同一个浏览器 context + 同一个 page**（或受控的 tab 池）。
2. 引用计数：最后一个任务完成才关闭会话。
3. 登录态复用：批处理内首个任务触发登录，后续任务直接复用。
4. 失败隔离：单个任务失败不阻塞其他任务；失败任务的页面状态可恢复。
5. 向后兼容：`collect()` 不传 adapter 时行为完全不变。

### 非目标
- 不改 `ensure_chrome.py` 的进程级管理（它管的是 Chrome 进程，不是页面任务）。
- 不做跨机器/分布式会话。
- 不改企微 `wecom_doc_connector` 的 CDP 9222 路径（独立链路）。

## 3. 方案：三层改造

```
┌─────────────────────────────────────────────────────────────┐
│ L2  browser-automation/scripts/browser_session.py（新增）   │
│   BrowserBatch：引用计数 + 文件锁 + 受管 CDP 连接            │
│   - acquire() / release() / close_when_zero()                │
│   - 同一时刻只允许一个批处理持有 CDP（防并发抢会话）          │
└───────────────────────────┬─────────────────────────────────┘
                            │ 被 L4 消费
┌───────────────────────────┴─────────────────────────────────┐
│ L4 bdms  BrowserAdapter（扩展）                              │
│   - 新增 batch_adapter() -> BatchBrowser 包装                │
│   - 持有单个 adapter，循环执行任务；提供 page_reset()         │
└───────────────────────────┬─────────────────────────────────┘
                            │ 被 L4 消费
┌───────────────────────────┴─────────────────────────────────┐
│ L4 delivery-center collectors（改造）                        │
│   - collect(filter_name, adapter=None)                       │
│   - collect_all(export_dir=None, adapter=None)               │
│     传入 adapter 时复用；否则新建（兼容）                     │
└─────────────────────────────────────────────────────────────┘
```

### 3.1 L2：`browser_session.py`（新增）

核心：**引用计数租约**。

```python
class BrowserBatch:
    """批处理会话：同一 CDP 实例、同一 context、同一 page，循环复用。

    生命周期：
      batch = BrowserBatch(cdp_url="http://127.0.0.1:9333")
      batch.acquire()            # 引用计数 +1；首次 acquire 时建立 CDP 连接
      try:
          for task in tasks:
              task.run(batch.adapter)
      finally:
          batch.release()         # 引用计数 -1；归零时关闭 CDP 连接

    并发安全：
      - 文件锁（~/.openclaw/data/chrome-profiles/<name>.batch.lock）串行化 acquire
      - 锁内二次确认：已有批处理在跑 → 等待或报错（可配置）
    """

    def __init__(self, cdp_url: str, lock_timeout: float = 30.0): ...
    def acquire(self) -> "BrowserAdapter": ...   # 返回已 launch 的 adapter
    def release(self) -> None: ...                # 归零时 close
    def page_reset(self) -> None: ...             # 导航到 about:blank，清页面状态
    @property
    def ref_count(self) -> int: ...

@contextmanager
def browser_batch(cdp_url: str = CDP_URL):
    """上下文管理器版本：退出即 release。"""
```

设计要点：
- **引用计数持久化到文件**（`<profile>.refcount`），防进程崩溃后残留；`acquire` 时清理陈旧计数（锁 + 时间戳）。
- **单飞**：同一 profile 同时只允许一个批处理（`single_flight=True` 默认）；第二个 `acquire` 等待或抛 `BatchBusy`。
- **不碰用户 Chrome**：只连 `ensure_chrome.py` 管理的专用实例（CDP 9333）。

### 3.2 L4 bdms：`BrowserAdapter` 扩展

新增 `BatchBrowser`（薄包装，不改动原 `BrowserAdapter` 语义）：

```python
class BatchBrowser:
    """批处理浏览器包装：持有单个 adapter，提供任务间复用与页面重置。"""

    def __init__(self, cdp_url: Optional[str] = None, headless: bool = False):
        self._adapter = BrowserAdapter(headless=headless)
        self._adapter.launch(cdp_url=cdp_url)
        self._task_count = 0

    @property
    def adapter(self) -> BrowserAdapter: ...

    def before_task(self) -> None:
        """每个任务开始前调用：重置页面状态，避免上一任务残留。"""
        self._task_count += 1
        try:
            self._adapter.navigate("about:blank", wait_network_idle=False)
        except Exception:
            pass

    def login_once(self) -> bool:
        """批处理内首次登录；后续任务直接复用。"""
        ...

    def close(self) -> None: ...
```

> 关键：`before_task()` 导航到 `about:blank` 清掉上一任务的 SPA 状态（ONES/OA 都是 SPA，
> 直接跳业务页可能命中缓存/路由守卫）。这是「复用页面」的必要配套，否则任务间状态污染。

### 3.3 L4 collectors：改造 `collect_all()`

```python
# ones_collector.py
def collect(filter_name: str, export_dir: Optional[str] = None,
            adapter: Optional["BrowserAdapter"] = None) -> Optional[str]:
    """adapter 传入时复用其 context/page；否则新建（兼容旧调用）。"""
    own_adapter = adapter is None
    if own_adapter:
        from playwright.sync_api import sync_playwright
        p = sync_playwright().start()
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True, viewport=...)
        page = context.new_page()
        adapter = ...  # 包装成 BrowserAdapter-like
    try:
        # 复用原有 Step 1-7，但 page/context 来自传入 adapter
        ...
    finally:
        if own_adapter:
            browser.close()

def collect_all(export_dir: Optional[str] = None,
                adapter: Optional["BrowserAdapter"] = None) -> list[str]:
    """批处理：传入 adapter 时，N 个筛选器共享同一会话。"""
    results = []
    for f in FILTERS:
        path = collect(f["name"], export_dir, adapter=adapter)
        if path:
            results.append(path)
    return results
```

调用方：

```python
# 批处理入口（推荐）
from bdms.modules.integration.adapters.browser_adapter import BatchBrowser
with BatchBrowser(cdp_url="http://127.0.0.1:9333") as bb:
    for f in FILTERS:
        bb.before_task()
        ones_collector.collect(f["name"], adapter=bb.adapter)
# 退出即关闭
```

## 4. 登录态复用时序

```
批处理开始
  │
  ├─ acquire() → 首次：CDP connect_over_cdp(9333) → 注入 cookie 池
  │
  ├─ 任务1: before_task() → navigate(about:blank) → 业务页
  │         → 检测到登录页 → _sso_login_if_needed() → 登录成功 → 保存 cookie
  │         → 导出 → 下载
  │
  ├─ 任务2: before_task() → navigate(about:blank) → 业务页
  │         → cookie 仍有效 → 直接进业务页（无需登录）
  │         → 导出 → 下载
  │
  ├─ 任务3: 同任务2
  │
  └─ release() → 引用计数归零 → close CDP 连接
```

**关键保证**：登录次数 ≤ 1（除非登录态中途失效）。

## 5. 接口契约

| 组件 | 接口 | 语义 |
|---|---|---|
| L2 `BrowserBatch` | `acquire() / release() / page_reset()` | 引用计数租约，单飞保护 |
| L2 `browser_batch()` | 上下文管理器 | 退出即 release |
| L4 `BatchBrowser` | `adapter / before_task() / login_once() / close()` | 批处理包装，任务间重置 |
| L4 `collect()` | 新增 `adapter=None` 参数 | 传入即复用，否则新建 |
| L4 `collect_all()` | 新增 `adapter=None` 参数 | 批处理循环复用 |

## 6. 改造清单

| # | 文件 | 动作 | 风险 |
|---|---|---|---|
| 1 | `L2-infra/components/browser-automation/scripts/browser_session.py` | 新增 | 低（新文件） |
| 2 | `L2-infra/components/browser-automation/tests/test_browser_session.py` | 新增（单测，不启真浏览器） | 低 |
| 3 | `L4-proprietary/components/bdms/src/bdms/modules/integration/adapters/browser_adapter.py` | 新增 `BatchBrowser` 类 | 低（不改原类） |
| 4 | `L4-proprietary/components/delivery-center/src/delivery_center/v1/collectors/ones_collector.py` | `collect()` / `collect_all()` 增加 `adapter` 参数 | 中（改主流程，需回归） |
| 5 | `L4-proprietary/components/delivery-center/src/delivery_center/v1/collectors/oa_collector.py` | 同上 | 中 |
| 6 | `L2-infra/components/config/capability-registry/registry.yaml` | 更新 `browser-automation` 条目（新增 entry/接口） | 低 |
| 7 | `docs/architecture/components/browser-automation-*.md` | 同步方法论（新增「批处理复用」章节） | 低 |

## 7. 验收标准

### 7.1 单测（L2，不启真浏览器）
- `test_acquire_release`：acquire 后 ref_count=1，release 后归零
- `test_single_flight`：第二个 acquire 抛 `BatchBusy` 或等待
- `test_page_reset`：`page_reset()` 后 page.url == "about:blank"
- `test_stale_refcount`：进程崩溃后残留计数，下次 acquire 能清理

### 7.2 集成（真实 ONES，3 个筛选器）
- 日志断言：`chromium.launch` 只出现 **1 次**
- 日志断言：`_sso_login_if_needed` 只执行 **1 次**（首个任务）
- 3 个筛选器全部导出成功
- 批处理结束后 CDP 连接关闭（`ensure_chrome.py status` 确认）

### 7.3 回归
- `collect()` 不传 adapter 时，行为与改造前完全一致（新建浏览器）
- 现有 `oa_collector` / `ones_collector` 单任务调用不受影响

### 7.4 红线
- 仍走 `ensure_chrome.py` 专用实例（CDP 9333），**不碰用户 Chrome**
- 引用计数持久化文件权限 600
- 批处理异常退出时 `finally` 必须 release（防泄漏）

## 8. 风险与缓解

| 风险 | 缓解 |
|---|---|
| 单页复用导致 SPA 状态污染（任务2 命中任务1 的路由） | `before_task()` 强制 `navigate("about:blank")` + 等待 SPA 就绪 |
| 登录态中途失效（ONES 服务端踢会话） | `before_task()` 检测登录页，失效则重新登录；单任务失败不影响其他 |
| 批处理崩溃导致 CDP 连接泄漏 | 引用计数持久化 + 陈旧清理；`finally release` |
| 并发批处理抢同一实例 | 单飞锁，第二个等待/报错 |
| ONES 图形验证码无法自动处理 | 保持现行为：失败并提示人工，不阻塞其他任务 |

## 9. 变更记录

| 日期 | 变更 |
|---|---|
| 2026-12-20 | v1.1 创建：批处理会话复用机制设计 |
| 2026-12-20 | 实现落地（实测调整）：BrowserBatch 引用计数持久化+单飞锁+SIGTERM 防护；
  BrowserAdapter CDP 连接复用已有业务页（非新建 page）；
  ones_collector 导航幂等短路（已在筛选器视图则跳过）+ modal 清理 + 导出菜单精确选择器 + 文件名前缀区分；
  实测 3 筛选器批处理：3/3 成功、全程 0 登录、耗时 175.5s（原方案 3 次 launch+login） |
