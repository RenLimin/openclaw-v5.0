# OPERATIONS-v1.0.md — BDMS 交付月报系统操作手册

> **版本**: 1.0 · **变更历史**:
> - 2026-12-13 · 1.0 · P8 版本治理回填（内容不变）


## 1. 依赖环境

- Python 3.10+
- 系统：macOS / Linux 均可
- Python 依赖包：
  ```
  pip install pandas openpyxl python-docx fastapi uvicorn
  ```

## 2. 运行方式

### 2.1 CLI 入口

```bash
cd delivery-center

# 生成月报（后台异步）
python -m v2 generate 2026-08

# 生成月报并等待完成
python -m v2 generate 2026-08 --wait

# 查看所有报告
python -m v2 list

# 查看任务状态
python -m v2 status 1

# 查看报告概要
python -m v2 summary 1

# v1 → v2 数据迁移
python -m v2 migrate --dry-run   # 预检
python -m v2 migrate             # 执行

# 启动 Web UI
python -m v2 serve --port 8000
```

### 2.2 Web UI 入口

启动后访问 http://localhost:8000

| 页面 | 路径 | 说明 |
|------|------|------|
| 报告列表 | `/` | 所有月报一览 + 生成入口 |
| 生成报告 | `/generate` | 选择月份提交生成任务 |
| 报告详情 | `/reports/{id}` | 概要 + 预览 + 下载 |

## 3. 数据准备

1. 从 OA 系统导出合同数据 Excel，放到指定目录
2. 从 ONES 系统导出土时数据 Excel，放到指定目录
3. 配置文件中确认文件路径（参考 `v2/config/paths.toml.example`）

### 3.1 OA 合同台账导出（2026-11-17 实测可用）

**权威路径：真实 Chrome 导出，不要用 headless Playwright。**

- headless 下 cube 台账页（customid=179）的「导出」按钮 React 事件不触发（点击无任何请求）；真实 Chrome 可正常触发，导出文件自动落 `~/Downloads/`。
- 组件入口：`delivery_center.v1.collectors.oa_collector.collect_contract_ledger_chrome(month, export_dir=None, watch_timeout=1200)` → 落 `~/.openclaw/data/oa_exports/contract_ledger_<YYYYMM>.xlsx`。
- 手工等价流程：真实 Chrome 打开 `https://oa.bangcle.com/spa/cube/index.html#/main/cube/search?customid=179` → 点「导出」→ 轮询进度弹窗至「正在导出文件」→ 取 `~/Downloads/*销售合同信息查询台账*.xlsx`。
- 依赖：真实 Chrome 已登录 IAM/OA（`iam_auth` 自动取码可打通二步验证，IMAP 取 6 位邮箱验证码，注意 60s 重发限流）。
- 不要用 `/api/ec/dev/table/datas` 分页拉全量：`page` 参数无效（固定返回 300 行），会漏早期合同。
- 校验：`openpyxl` 读 `max_row-1` 应 ≈11500+，年份覆盖 2017–2026。

### 3.2 OA 合同分项明细导出（customid=233，2026-12-25 实证）

**用途**：合同分项签约金额（BDMS §5 补充确收层输入）。字段：
`合同编号→uf_xsht_xxb_htbh`、`产品服务编码→d_uf_xsht_fwxm_cpfwbm`、
`分项签约总金额→d_uf_xsht_fwxm_fxqyjw`、`列表价→d_cpfwlistjgy`、`数量→d_uf_xsht_fwxm_sl`。

**通道一（推荐，headless 可跑）**：`delivery_center.v1.collectors.oa_collector.collect_contract_items_api(month, export_dir=None)`
→ 落 `contract_items_<YYYYMM>_api_raw.json`（28186+ 行，subkey 全唯一）。
实现 = 浏览器会话内 cube frame 同源 fetch getList 分页：

```
launch_persistent_context（持久 profile，勿每次新建 context 注入 cookie）
→ _login_iam（池 cookie 复用优先；失效才表单+二步验证，IMAP 自动取码）
→ _click_oa_card（跨域 SSO，点 IAM 首页 OA 卡片开新页）
→ goto https://oa.bangcle.com/spa/cube/index.html#/main/cube/search?customid=233
→ 定位 cube frame → 必须先点「查询」（icon-search），否则 0 条
→ fetch /api/cube/search/getList：首请求拿 dataKey（**first.datas 字符串字段**，非 dataKey 键）
→ 带 dataKey 分页拉全量（current 递增，pageSize=300，page 参数无效）
```

**通道二（真实 Chrome，12-25 全量导出）**：persistent profile → IAM 一次验证 → 点 OA 卡片
→ goto cube 233 → 点「查询」→ 点「导出」→ 后台进度框 `当前进度 n/29668` → 100% 后
浏览器原生 download 事件落 xlsx（全量 ~44 分钟，14.7MB，sheet1.xml 解压 168MB）。
导出 xlsx 非标准（sharedStrings 空、单元格 `t="inlineStr"`），openpyxl 读 0 行，
必须 `zipfile + ElementTree.iterparse` 流式解析。

**已知坑（2026-12-28 复测沉淀）**：
- **Cube API 外部直连（requests.Session）已失效**（12-22 起报「登录信息超时 / dataKey is null」），
  必须走浏览器会话内同源 fetch。
- **getList 是两层、且数据查询层校验 IAM↔OA 联合 SSO（2026-12-28 22:57 精确定位）**：
  第 1 层 `current=1`（不带 dataKey）永远回 `datas=<32位字符串句柄>`、`status=1`，
  **只要 OA 本地 JSESSIONID 在就给句柄**；第 2 层带 dataKey 才是真数据查询——
  联合 SSO 票据缺失时它**不报错**，而是再回一个新字符串句柄空壳（无 total、datas 永不数组）。
  实测：CDP oa-live（仅 OA 域 3 cookie、直接 goto cube 没走 IAM 卡片）连续 8 次
  pageSize=300 链式轮询，datas 始终是字符串 → 0 行。**所以"能拿 dataKey"完全不代表会话有效**，
  判定成功必须看第 2 层 `Array.isArray(datas)` / `total`，不能只看第 1 层 status。
  必须走 `_login_iam` → IAM 首页「点 OA 卡片」完成跨域 SSO 票据交换（12-25 成功姿势），
  只在 OA 域直接打开 cube 永远只有第一层。
- **复用 owner 已登录真实 Chrome 的现成技能**：browser-automation 的 `profile="user"`
  （chrome-mcp existing-session）或 `importprofile`（从真实 Chrome profile 复制 cookie），
  可免二步验证直接拿到联合会话。前置：websocket 控制需 gateway.auth.token；
  若 exec 侧报 `unauthorized: gateway token mismatch`，说明 `~/.openclaw/openclaw.json`
  里 token 与运行中 gateway 不一致（已轮换/配置漂移），需配对设备或用当前 gateway 的 token，
  不要猜 token。`chrome` extension profile（relay 18799）需浏览器装并启用 OpenClaw 扩展。
- 二步验证码 **60s 重发限流**：连刷会取到过期码（半登录 1 cookie），冷却 ≥3 分钟再试。
- 空 subkey 行是无分项老合同占位，过滤（物理主键 `randomFieldSubKeyd_id`）。

**校验**：`count ≈ 29500`（含 ~1360 空占位），subkey 唯一性 `len(set)==len(rows)`。

## 4. 常见问题排查

### 问题 1：`ImportError: attempted relative import with no known parent package`

**原因**：直接运行 `python main.py` 导致相对导入失败，必须从项目根目录启动。

**解决**：使用 `python -m v2 serve` 启动，不要直接进入 web 目录运行。

### 问题 2：生成时报错 `FileNotFoundError`

**原因**：配置文件中的 OA/ONES 文件路径不正确。

**解决**：检查配置文件中的路径是否正确，确保文件存在。

### 问题 3：Web 无法访问

**原因**：端口被占用，或者启动失败。

**解决**：
1. 检查端口是否被占用：`lsof -i :<port>`
2. 换一个端口启动：`python -m v2 serve --port 8080`

### 问题 4：报告生成后下载失败

**原因**：报告文件目录权限不足。

**解决**：检查报告输出目录权限，确保进程有写入权限。

### 问题 5：迁移后数据不全

**原因**：v1 原始数据路径不正确，或者 dry-run 没执行。

**解决**：
1. 检查 v1 数据路径配置
2. 先执行 `python -m v2 migrate --dry-run` 查看预检结果，确认无误后再执行迁移


## 2026-12-28 确证：OA cube 数据授权根因（headless 失败实锤）

**现象**：headless 全新 context（launch + new_context）走完整 IAM 登录（IMAP 自动取码成功）
+ 点 OA 卡片 SSO，OA 域只有 ecology_JSessionid/JSESSIONID/__randcode__ 3 cookie，
cube 第二层（带 dataKey）恒回空壳（datas=string、total=None），无论：

- 把 IAM 域 x-access-token（iss=Bangcle）跨域桥接到 oa/.bangcle（cookie / Bearer /
  x-access-token 头 三通道全试）——全部 0 行。
- 链式轮询 datas 8 次（pageSize=300）——恒 string。

**结论**：cube `/api/cube/search/getList` 第二层校验的是 **OA 域自己的 OAuth2 JWT**，
不是 IAM JWT，也不是 ecology JSESSIONID。headless 全新会话 + 直跳 cube 的 SSO
（/api/bangclesso/callback 302）只换发 ecology_JSessionid，不触发 OA oauth2 客户端
授权换发 x-access-token（getRefreshTokenCfg 返回 refresh_token_isuse=0、localStorage
loginBySSO=false）。12-25/12-22 成功 = 复用**已建立 OA OAuth2 授权的持久会话**
（BrowserBatch oa-live profile / 真实 Chrome 完整登录态），不是表单登录。

**两个真实 Chrome 通道的环境前置（2026-12-28 实测）**：
1. `collect_contract_ledger_chrome`（osascript）需 Chrome「查看→开发者→允许 Apple 事件中的
   JavaScript」开启；未开则 osascript 报 error 12。
2. 真实 Chrome 需已登录 OA（无 oa/iam 标签、或停在 #/login = 未登录）。

**修复（资产预检）**：`oa_collector` 新增 `_check_real_chrome_gate()`（ledger_chrome 前置
预检）与 `_require_cube_second_layer()`（items 第二层授权诊断，total<=0 时给明确原因并
快速失败），杜绝「刷验证码→半登录→total=0→再刷」无效循环。`collect_contract_ledger_chrome`
与 `collect_contract_items_api` 已接线。


## 2026-12-29 修复完成：customid=233 分项明细 OA 原生导出（持久会话）

**突破**：12-28 结论「headless 全新会话拿不到 OA token」正确，但**修复方向错了**——
不是「预检报错等 owner 配合」，而是复用**已建成的 BrowserBatch oa-live 持久 profile
（CDP 9333）**，在其内完成 IAM 登录（IMAP 自动取码，无需人工）→ **点 OA 卡片跨域 SSO**
→ cube 233 → 点「查询」→ 点「导出」→ 服务端异步导出（进度 n/29745）→ 下载 xlsx。
12-29 实测：IAM token 落盘 → 点卡片后 cube 表格真实渲染（此前直跳 cube 恒空壳的
分水岭就是「是否点 OA 卡片」）→ 导出 1/29745 启动，~44 分钟完成全量。

**新增资产**：`oa_collector.collect_contract_items_export(month)` ——
- 复用 BrowserBatch（引用计数+单飞+持久 profile），登录态失效才登录，不新建 context；
- 完整链路：登录确认 → 点 OA 卡片（跨域 SSO，拿 OA token 的关键）→ cube 233 →
  点查询（12-25 铁律）→ 点导出 → 轮询进度弹窗 → 100% 后点下载链接 → save_as；
- `_parse_items_xlsx()`：inlineStr 非标准 xlsx 流式解析（zipfile+iterparse），
  中文列→OA 原始 schema 映射（合同编号→uf_xsht_xxb_htbh、分项签约总金额（元）→
  d_uf_xsht_fwxm_fxqyjw、产品服务编码→d_uf_xsht_fwxm_cpfwbm、产品服务LIST价格（元）→
  d_cpfwlistjgy、产品服务数量→d_uf_xsht_fwxm_sl、签约金额（元）→uf_xsht_xxb_qyje、
  合同模板类别→uf_xsht_xxb_htlb、数据ID→randomFieldSubKeyd_id 等），输出
  contract_items_<month>_export_raw.json 供 BDMS normalize_items 消费。
- CLI：`python -m delivery_center.v1.collectors.oa_collector 202612 --items-export`

**测试**：`test_parse_items_xlsx_inlineStr`（inlineStr 解析 + 中文列映射）新增，
test_collectors 10 passed。

**验证（12-29 12:09 完成）**：全量导出落盘 `contract_items_20261229.xlsx`（15M，表头+29748 行，比 12-22 的 28155 多 1613 行 = 期间新增归档）→ 归一化 `contract_items_202612_export_raw.json`（87MB）。BDMS 直通验证：28383 真分项（合成 subkey）→ normalize_items 28383 → aggregate_items 27714 键 / 10478 合同，分项金额合计 1,706,659,695.94 元，空合同号 0。

**subkey 合成口径（77bc68f）**：xlsx 的 A 列 `ID` 映射为 `randomFieldId` 但是**合同头 ID**（仅 11842 唯一），不含分项行唯一键；故按「**产品服务编码非空 OR 分项金额非空**」判真分项，合成行级唯一键 `X{head_id or 'H'}-{rowIdx}`。回归：12-22 API raw 中 23 行「有 subkey 无产品编码」（20 行金额非 0，含 612 万大额）仅按编码合成会漏行，现口径全保留；编码+金额全空的占位行不给 subkey，由 BDMS normalize 过滤。测试 `test_parse_items_xlsx_subkey_synthesis`（含 BDMS normalize 端到端）覆盖，test_collectors 11 passed。
