# delivery-center 采集器排障手册（TROUBLESHOOTING）

> 版本：v1.0（2026-12-30）
> 范围：`L4-proprietary/components/delivery-center/src/delivery_center/v1/collectors/`
> 触发：Rex 2026-12-30 指示「把过程中所有尝试过的技术方案记录下来，放开发文档备查」。
> **核心结论（先读这句）**：OA/ONES 采集**唯一可靠路径 = 最简单浏览器自动化，模拟人工操作**——
> 持久会话（CDP 9333 / oa-live profile）→ 点 OA 卡片触发跨域 SSO → 逐级菜单导航 →
> 点查询 → 点导出 → 轮询进度 → 完成后下载。任何「直跳 cube + 全新 headless context」
> 的捷径都因拿不到 OA 域 OAuth2 token 而失败。历史成功产物（4.3MB 台账 / 15MB 分项）
> 全部走这条路径。

---

## 0. 权威事实（2026-12-30 真机实证）

| 事实 | 值 | 证据 |
|---|---|---|
| OA 合同台账总条数 | **11867** | 进度弹窗 `当前进度 ：N/11867X%`，N 从 0 递增到 11867 |
| 导出耗时 | 约 18–20 分钟（11867 条） | 进度 90s→11.5%，全程线性；实测 0→98% 约 22 分钟 |
| 导出文件体量 | 约 4.3 MB（xlsx） | 历史 `contract_ledger_202611*.xlsx` = 4,368,548 / 4,372,249 bytes |
| 进度弹窗所在 | **page 主 frame**（f0），非 cube iframe | 探针逐帧 `evaluate` 命中 f0 |
| 进度文案格式 | `导出进度当前进度 ：{done}/{total}{pct}%取 消关 闭` | total 与百分比**零宽拼接**（见 §3 陷阱） |
| cube 第二层授权 | headless 全新会话 **total=0（无授权）** | `_require_cube_second_layer` 返回 `datas=str,total=0` |
| 授权根因 | cube getList 第二层校验 **OA 域自身 OAuth2 JWT**；直跳 cube 的 SSO 只换发 `ecology_JSessionid` | 提交 `55b3980d`/`768f394f` 注释 + 实测 |
| 拿授权的必要动作 | **点 OA 卡片触发跨域 SSO** + 持久 profile | 12-25/29 两日成功链路共同点（提交 `768f394f`） |
| 持久会话实例 | CDP **9333** / Chrome 159 / `oa-live` profile（在线） | `lsof -iTCP:9333` 实测监听 |
| 下载触发 | 完成后出现可点下载 `<a>`/`<button>`（或 `page.on('download')`） | 12-29 分项链路实测 |

---

## 1. 尝试过的技术方案（逐条 + 结论）

### 方案 A：headless 全新 context + 直跳 cube（❌ 失败，本轮走了很久的弯路）
- **做法**：`p.chromium.launch(headless=True)` → `_login_iam` → `_click_oa_card` → 菜单导航 → `_find_cube_frame` → `_click_export_in_frame` → 轮询进度。
- **现象**：导出进度正常推进到 **98%（11744/11867）后停滞约 10 分钟不动**；完成态下载元素**永不出现**；1800s 超时后报「未找到下载链接」。
- **根因**：headless 全新 context 直跳 cube，SSO 只换到 `ecology_Jsessionid`，**拿不到 OA 域 OAuth2 JWT** → cube 第二层 `total=0`，无数据授权。导出任务能发起（服务端记录），但**最后文件生成/下载环节被授权拦截**。
- **结论**：❌ 不作为台账导出路径。授权预检（`_require_cube_second_layer`）应前置拦截，避免 30 分钟空跑。

### 方案 B：复用 CDP 9333 持久会话 + 点 OA 卡片跨域 SSO（✅ 成功路径，12-29 已验证）
- **做法**：`BrowserBatch().acquire()` 复用 oa-live 持久 profile（CDP 9333）→ `_inject_cookies` + `_login_iam`（登录态失效才登录）→ **`_click_oa_card` 点卡片触发跨域 SSO** → 导航 → 点查询 → 点导出 → 轮询 → 下载。
- **证据**：`collect_contract_items_export`（customid=233 分项）12-29 12:15 产出 `contract_items_20261229.xlsx`（15,327,009 bytes）+ `_export_raw.json`（87MB）。
- **结论**：✅ **台账（customid=179）必须复用同一路径**。

### 方案 C：真实 Chrome + osascript 模拟人工点击（✅ 成功路径，2026-11-17 验证）
- **做法**：`collect_contract_ledger_chrome` 用 osascript 驱动 Rex 已登录的真实 Chrome（默认实例）→ 导航 cube → 点导出 → 轮询到 `100%`/`正在导出文件` → 浏览器自动下载到 `~/Downloads` → 复制到 `oa_exports`。
- **前置 gate**（`_check_real_chrome_gate`）：① Chrome 开启「允许 Apple 事件中的 JavaScript」（查看→开发者）；② 至少一个已登录 OA 标签。
- **本轮状态**：gate 两项均不满足（Apple 事件 JS 未开 + 无已登录 OA 标签）→ 需 Rex 本机操作。
- **结论**：✅ 备选路径（无需 Playwright，纯模拟人工）；依赖 Rex 在场设置。

### 方案 D：ONES API 直采（❌ 已否决，红线）
- ONES API 仅支持受限数量记录筛选/导出，不满足全量。已回退，不得复活（`export_via_api`/`add_export_task_job`/`FILTER_EXPORT_CONFIG` 均已否决）。

### 方案 E：OA API 直采（❌ 已否决，红线）
- OA 无开放 API 权限。历史残留 `contract_ledger_202611_api.json`（222B/32 条）已否决，不得作为数据源。

---

## 2. `collect_contract_ledger_xlsx` 的真 bug 与修复（本轮闭环）

### Bug 1：`_click_oa_card` 只认「新标签页」→ 同页跳转时崩溃（致命）
- 现象：collector 主函数在 Step 2 后**静默退出、无 traceback**。
- 真机：OA 卡片在有头持久会话下是**同页跳转**（`iam/#/home` → `oa/wui/index`，标签数不变）；原实现死等「新页出现」，重试→重导→卡死崩溃。
- 修复：`_click_oa_card` 接受两种形态（新页 / 同页），点击后扫 `context.pages` 找 `oa.bangcle.com/wui/index`；已有 OA 页直接复用。

### Bug 2：完成判定读取方式错误（locator + 陈旧 frame 引用）
- 原 `frame.locator('.ant-modal-body')` + 固定 `cube_frame`/`page` 引用；长导出中 cube frame 因 `_key` 变化 detached，locator 静默失配，异常被吞 → 永远读不到进度。
- 修复：改为**遍历 `page.frames` 实时枚举 + 原生 `frame.evaluate`**（`_iter_export_frames`），不缓存引用。

### Bug 3：完成信号错误（这是“卡死”的最终真相）
- 进度到 99% 后文案切为 **「正在导出文件」**（不是 `100%`、不是「完成」）。此刻服务端开始装配 xlsx。
- **装配完成后浏览器自动触发 context `download` 事件**（无需点下载链接）。
- 修复：`_progress_done` 新增识别「正在导出文件」；Step 7 用 `expect_download` 捕获自动 download（不叠加 `context.on`，否则互相抢事件）。

### Bug 4：下载链接只在 cube frame 找（漏主 frame）
- 下载/进度弹窗在**主 frame（f0）**；`_click_download_link` 遍历 `page.frames` 全帧。

### Bug 5：采集进程被误杀（操作陷阱）
- 用 `process kill` 杀等待用的 sleep exec 时，会连带 SIGKILL 同进程组的 nohup 采集子进程（无 traceback）。
- 修复：采集必须用 `background:true` 独立会话跑；等待只读日志，绝不 kill 采集会话。

### 陷阱：进度数字零宽拼接（见 §3）
- `118671%` = `total 11867` + `pct 11%`；正则贪婪吞位会误判。

---

## 3. 关键陷阱：进度数字零宽拼接（不要解析，用 DOM 真值）

进度文案把 `{done}/{total}` 与 `{pct}%` **零宽拼接**，正则/子串解析必然踩坑：

| 状态 | 原始文本 | 危险误读 |
|---|---|---|
| 起始 | `当前进度 ：0/118670%` | 贪婪正则读成 `0/11867` + `0%` 尚可；但 `(\d+)\s*/\s*(\d+)\s*%` 会读成 `0/118670%` → 118670% 假完成 |
| 进行 | `当前进度 ：1360/1186711%` | 读成 total=1186711（实际 11867，pct=11） |
| 完成 | `当前进度 ：11867/11867100%` | `100%` 子串存在，但 total=11867 尾 `7`+`100` 巧合 |

**正确做法（已落地）**：
- 完成判定用**安全正则** `(\d+)\s*/\s*(\d+)\s*100\s*%` 且要求 `done == total`（`_progress_done` / `_DONE_RE`）——起始 `0/118670%` 物理上无法匹配。
- 或改用**下载元素 DOM 出现**作完成信号（进度弹窗只有「取消/关闭」，完成才渲染下载入口）。
- 真值表已自测：起始/11%/99%/100%/done≠total尾100/空 全部符合预期。

---

## 4. 正确实现（已落地 collector）

`collect_contract_ledger_xlsx(..., adapter=...)` 复用 9333 授权会话，内部已固化：
1. `_click_oa_card`：点 OA 卡片跨域 SSO，**接受同页跳转**（Bug 1 修复）；
2. 逐级菜单导航 → `_find_cube_frame(179)` → `_click_export_in_frame`；
3. Step 7：`_await_export_download` 用 `page.on('download')` 后台等**自动 download 事件**（唯一权威完成信号），
   同时遍历 `page.frames` 原生 evaluate 只读打进度日志（**不阻塞**）；识别「正在导出文件」/100% 后
   给 120s 宽限，再不点下载链接兜底。（Bug 2/3/4/5 修复，详见 §7）

**实测结果（2026-12-30）**：`contract_ledger_202611.xlsx`
- 4,527,746 bytes；**11870 数据行 + 表头 + 合计 = 11873 行**；**64 列**（合 DESIGN §3.3）；
- 表头含 合同编号/客户名称/责任销售/签约金额 等；数据真实（XSZS2612301177 / 金邦达 / 35000.0）；
- 耗时约 14 分钟（11870 条）。

注：headless 全新会话直跳 cube 仍会因无 OA token 卡 98%（方案 A），**台账必须走 adapter/持久会话**。

---

## 5. 运行命令备查

```bash
cd L4-proprietary/components/delivery-center
# 台账（应走持久会话+点卡片 SSO；当前 adapter 分支待补齐 §4）
python3 -c "import sys; sys.path.insert(0,'src'); \
from delivery_center.v1.collectors.oa_collector import collect_contract_ledger_xlsx; \
print(collect_contract_ledger_xlsx('202611', headless=True, timeout=1800))"
# 分项（12-29 成功路径，直接可用）
python3 -c "import sys; sys.path.insert(0,'src'); \
from delivery_center.v1.collectors.oa_collector import collect_contract_items_export; \
print(collect_contract_items_export('202612'))"
```

---

## 6. 变更历史

- 2026-12-30：初版。记录 headless 直跳 cube 失败根因（OA token 缺失，total=0）、locator 失效 bug、零宽拼接陷阱；确认成功路径 = 持久会话 + 点卡片 SSO（方案 B）/ 真实 Chrome osascript（方案 C）。
- 2026-12-30（傍晚）：修复 Bug 5（§7）——完成态弹窗被隐藏导致阻塞式完成轮询永不返回；Step 7 改为事件优先模型（对齐已验证的 ledger_final2.py）。

---

## 7. Bug 5：完成态弹窗隐藏 + 阻塞式轮询 → expect_download 永久挂起（2026-12-30 傍晚）

**现象**：collector 主函数（adapter/独立两分支）跑到 99%（如 `11842/1188799%`）后永久挂住，
直到 1800s 超时；XLSX 不落盘。但独立脚本 `ledger_final2.py` 同账号同路径 14 分钟成功。

**真机 DOM 证据**（只读探针，未抢事件）：进度到「正在导出文件」阶段时，进度弹窗仍在 DOM，
但 **`.ant-modal-wrap` 已 `display:none` / 0x0 / offsetParent=null**：

```
ant-modal-wrap wea-dialog  vis=false 0x0 :: 导出进度正在导出文件取 消关 闭
```

**根因（结构性，两处叠加）**：
1. `_PROBE_FRAME_JS` 只读 `.filter(vis)` 的**可见**弹窗 → 完成态弹窗隐藏后 `modal=''`，
   `_progress_done('正在导出文件')` 永远不被调用；
2. Step 7 把 `_wait_for_export_ready()`（阻塞到「读到完成文案」才返回）放在
   `with page.expect_download(...)` **内部**：轮询永不返回 → 永远走不到 `download_info.value`；
   即便 download 事件已被 promise 缓存也取不到（旧版还叠加过 context.on 抢事件，雪上加霜）。

**修复**（新增 `_await_export_download`，两处 Step 7 统一调用）：
- `page.on('download')` 注册后台 handler，事件一到立即 `save_as`——**事件是唯一权威完成信号**，
  与弹窗可见性无关（对齐 final2：`innerText` 对隐藏元素仍可读，不做 vis 过滤）；
- 主循环同时读全部 frame 的 `.ant-modal-body/.ant-modal-content`（含隐藏），只打进度日志，**绝不阻塞**；
- 读到完成文案后给 120s 宽限等自动事件，仍未到才点弹窗内下载链接兜底（手点触发的下载同一 handler 收）；
- finally 里 `remove_listener`，不污染批处理复用的 page。

**教训**：① 长导出的「完成」不能以弹窗可见性为准；② 永远不要在 `expect_download` 上下文里放
可能永不返回的阻塞轮询——事件监听与状态轮询必须解耦；③ 以已验证成功的最简脚本（事件直收）
为权威模型，不要在集成时自作主张加中间判定层。
