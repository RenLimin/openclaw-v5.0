# browser-automation — VERIFICATION-v3.0（批处理会话复用）

> L2 基础设施层 · 浏览器自动化基础设施 · **VERIFICATION-v3.0**
>
> **2026-12-20**：验证 v1.1「批处理会话复用」机制（DESIGN-v1.1）。
> **版本**: v3.0 · **前置**: VERIFICATION-v2.0.md（ensure_chrome 幂等启动器）

## 1. 验证范围

| 组件 | 验证内容 | 方式 |
|---|---|---|
| `scripts/browser_session.py`（新增） | 引用计数 / 单飞锁 / 陈旧清理 / page_reset / 上下文管理器 / CLI | 单测（19 例，不启真浏览器） |
| `tests/test_batch_integration.py`（新增） | 批处理与 collector 集成（mock adapter） | 单测（4 例） |
| `BrowserAdapter` CDP page 复用 | 连接已有实例复用业务页（非新建） | 真实 CDP 验证 |
| `ones_collector.collect_all_batch` | 3 筛选器批处理：零登录、同会话、全成功 | **真实 ONES 集成验证** |

## 2. 单测结果

```
41 passed in 0.06s
```

- `test_browser_session.py`：19 例（acquire/release、单飞、陈旧清理、page_reset、上下文管理器、CLI）
- `test_batch_integration.py`：4 例（launch 只一次、归零关闭、page_reset、批内多任务共享）
- `test_ensure_chrome.py`：18 例（原有，无回归）

## 3. 真实 ONES 集成验证（2026-12-20）

### 3.1 环境
- 专用实例：`ensure_chrome.py ensure`（profile oa-live，CDP 9333）
- 登录态：profile 持久化（已有 ONES 会话）
- 批处理入口：`ones_collector.collect_all_batch()`

### 3.2 结果（3 筛选器）

```
[批处理] 任务 1/3: 2026周报-签约项目统计
[ONES] ✅ 批处理会话登录态有效（profile 持久化）
[导航] 已在筛选器视图（.../filter/view/LF5VJyHP），跳过导航
✅ ONES 采集完成: .../2026周报-签约项目统计_项目交付管理.csv

[批处理] 任务 2/3: 2026周报-POC&提前实施统计
[ONES] ✅ 批处理会话登录态有效（profile 持久化）
[导航] 已在筛选器视图，跳过导航
✅ ONES 采集完成

[批处理] 任务 3/3: 2026-签约项目异常处置
[ONES] ✅ 批处理会话登录态有效（profile 持久化）
[导航] 已在筛选器视图，跳过导航
✅ ONES 采集完成

成功: 3 / 3  耗时: 175.5 s
```

### 3.3 验收断言

| 验收项 | 断言 | 结果 |
|---|---|---|
| 登录次数 ≤ 1 | 每任务日志「批处理会话登录态有效」，**无**「邮箱密码登录」 | ✅ 全程 **0 次登录**（profile 复用） |
| 浏览器启动次数 = 1 | 批处理内无 `chromium.launch` 日志 | ✅ 0 次新启动（CDP 复用） |
| 3 筛选器全成功 | 3/3 | ✅ |
| 批处理结束释放 | `browser_session.py status` ref_count=0 | ✅ |
| 文件不互相覆盖 | 文件名带筛选器前缀（`2026周报-签约项目统计_项目交付管理.csv`） | ✅ |
| 数据正确 | CSV 15122 行工作项，字段齐全（ID/标题/状态/负责人…） | ✅ |
| 用后即关 | `ensure_chrome.py stop` 实例关闭 + 端口释放 | ✅ |

## 4. 实测修复的问题（实现期发现）

| # | 问题 | 修复 |
|---|---|---|
| 1 | CDP 连接总是新建 page，残留业务页不复用 | `BrowserAdapter.launch(cdp_url)` 优先复用第一个非空白业务页 |
| 2 | `_navigate_to_filter` UI 点击链被残留 modal/宽泛文本匹配干扰 | 幂等短路（URL 已含 /filter 且无 task 则跳过）+ 直接 goto 筛选器列表页 |
| 3 | ONES 残留 modal（task-detail / table-setting）拦截点击 | 导航后 + 导出前强制清理 modal |
| 4 | 导出菜单选择器 `[class*=more]` 误匹配顶栏 tabs-more | 精确选择 `.more-menu-icon`，导出项用「导出工作项」菜单项 |
| 5 | 3 筛选器导出同名 `项目交付管理.csv` 互相覆盖 | 文件名加筛选器前缀 |
| 6 | 批处理 SIGTERM 泄漏引用计数 | BrowserBatch 捕获 SIGTERM/SIGINT 确保 release；陈旧计数可被清理 |

## 5. 遗留

- ONES 导出文件名由 ONES 决定（`项目交付管理.csv`），前缀区分已解决覆盖，但文件名不含月份/筛选器语义——如需更名可后续加映射。
- `collect_all_batch` 依赖 `bdms`（BrowserAdapter）与 `browser_session` 的 sys.path 注入；已内置回退（同仓相对路径）。

## 6. 变更记录

| 日期 | 变更 |
|---|---|
| 2026-12-20 | v3.0 创建：批处理会话复用验证（单测 41 例 + 真实 ONES 3 筛选器集成） |
