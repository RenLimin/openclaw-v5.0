# DESIGN-DETAIL — 第三轮人工验收功能改造 v1.0

> Bangcle Delivery Management System — 设计文档
> 模块：收入管理（改名）/ 对比分析 / 收入预测（ONES 接入）
> 版本：v1.0（2026-12-20）｜ 作者：Jerry ｜ 状态：**待审核**
> 性质：第三轮人工验收（owner 2026-12-20 拍板：仅验收 3 项功能，其余后续轮次）

---

## 0. 验收范围（owner 2026-12-20 定稿）

| # | 功能 | 验收点 |
|---|---|---|
| 1 | **收入管理**（确认收入管理 → 改名） | 财报数据展示 + 导入；**仅此处导入并留存系统**，其他功能只引用落盘财报，不重复建设 |
| 2 | **收入管理：对比分析** | 财报数据本身对比：**环比、同比** |
| 3 | **收入管理：收入预测** | 数据源1=财报最新一期 + 预算计划；数据源2=**ONES 动态获取**，源1 无变更→ONES 增量同步，源1 变更→全量覆盖 |
| — | 其余功能（驾驶舱/确收分析/基础数据/系统设定） | **放后续人工验收轮次**，本轮不动 |

## 1. 现状核查（2026-12-20 实证）

### 1.1 名称与页面
- 侧边栏组名 `确认收入管理`（web/main.py:92）→ 改名 **收入管理**
- 页面：`/revenue` 确收汇总、`/revenue/compare` 对比分析、`/forecast` 收入预估、`/revenue-analysis` 确收分析

### 1.2 功能 1（财报展示+导入）现状 ✅ 基本满足
- `/revenue` 已具备：28 账期展示（`/api/revenue/months`）+ 导入（`POST /api/revenue/import`）+ 导出
- 数据落盘：`budget_exec*`/`plan_draft*`/`monthly_summary`/`performance_summary`（bdms.db / revenue.db）
- **gap**：无「数据源唯一性」契约文档；本轮在验收文档中固化「财报仅在此导入」

### 1.3 功能 2（对比分析）现状 ❌ 需改造
- 现有 `/revenue/compare` = **同月双源校验**（程序 vs 财务手工差异分析表），非跨期对比
- `engine.compute()` 调 `compute_yoy_comparison` 但**实现来自已移除的外部 v1 引擎**（本仓无定义，dead code）
- **结论**：环比/同比需在 BDMS 内**新建**，基于 `SummaryEngine.compute_summary` 结果跨期计算

### 1.4 功能 3（收入预测 ONES）现状 ⚠ 部分满足
- 数据源1 ✅：`/forecast` 已实现（report_parser 读财报底稿 → forecast() 双口径 → repository 落盘）
  - 锁定口径=预算执行表 col27；动态口径=底稿 col42（DUE_2026 各月 / IN_PIPELINE）
- 数据源2 ❌：`providers/` 仅 null_provider 占位；`DESIGN-DETAIL-FORECAST-PARTB-ONES-v1.0` 曾关闭阶段 B（Rex 2026-12-14：ONES 无确收金额）
- **本轮新实证（2026-12-20）**：ONES「签约项目统计」导出（ones_exports 缓存，24MB/期）含
  `销售合同编号`（对 forecast_line.contract_no，覆盖率 **82.6%** 1799/2178）、
  `预估交付完成日期`/`预算-预估交付完成日期`/`预估验收完成日期`/`实际结项日期`/`状态`
  → **ONES 提供动态口径的"时间维度"（月份归类 DUE_2026 vs PIPELINE），金额仍以财报为权威**（Rex 裁决不变）

## 2. 设计方案

### 2.1 功能 1：改名 + 契约固化
- `确认收入管理` → `收入管理`（main.py 侧边栏组名 + 页面标题）
- 验收文档固化：**财报数据唯一导入入口 = 收入管理页**；其他模块（对比/预测/分析）只读落盘数据

### 2.2 功能 2：对比分析（环比/同比）—— 新建
- **保留**现有双源校验为「人工报表核验」（owner 拍板：临时功能，系统完善后清理）
- **新增**跨期对比视图（同页 Tab 或新区块）：
  - 数据源：`SummaryEngine.compute_summary(month)` 结果（28 期落盘财报）
  - 环比（MoM）：本期 vs 上期（预算/实际/确收，递延/新签/合计）
  - 同比（YoY）：本期 vs 去年同期（2026-XX vs 2025-XX）
  - 新 API：`GET /api/revenue/compare-trend/{month}?dim=mom|yoy`（或合并返回）
  - 前端 `/revenue/compare` 加 Tab：`双源核验`（现有）| `环比同比`（新增）
- 实现位置：`src/bdms/modules/revenue/trend_compare.py`（新模块，纯计算，复用 summary_engine）

### 2.3 功能 3：ONES 接入（数据源2）—— 实现预留 Provider
- **映射**（Rex 2026-12-14 裁决不变：金额=财报）：
  ```
  forecast_line.contract_no  ←ONES 签约项目统计.销售合同编号（覆盖率 82.6%，变体后缀-4/&虚拟1 归一化）
  dyn_category/dyn_month     ←ONES 预估验收完成日期/实际结项日期/状态 重算：
                              状态=已结项/验收完成 → 计入实际完成月
                              预估验收日期 in 2026   → DUE_2026 对应月
                              无日期/跨 2027        → IN_PIPELINE
  dyn_counted                ←财报 col42（金额权威，不变）
  source                    = 'ones'（新增行标记，保留 'report' 行供对比）
  ```
- **同步策略**（owner 拍板）：
  - 源1 无变更（`forecast_period.source_file` 与最新导入一致）→ **ONES 增量同步**（仅更新日期/状态字段，不重算金额）
  - 源1 变更（新财报导入）→ **全量覆盖**（重跑 report_parser + ONES 日期重算）
- **实现**：`providers/ones_provider.py` 实现 `ForecastProvider`：
  - `get_status()`：读 ones_exports 缓存/连通性 → ready | not_configured | error
  - `fetch(obligation_ids, year)`：读「签约项目统计」CSV → 按 contract_no 归一化匹配 → 返回 {contract_no: {est_accept_date, actual_close, status}}
- **API**：
  - `POST /forecast/refresh {period, source:"rr"|"ones"}`（复用 PARTB v1.0 契约）
  - `GET /forecast/provider-status` → `{rr:{...}, ones:{...}}`
- **红线**：无定时任务（手动触发）；ONES 不可用 fail-closed（页面禁用+提示），不静默降级

### 2.4 验收文档重构
- 新文档 `docs/ACCEPTANCE-BDMS-ROUND3-20261220.md`：仅含 3 项功能验收
  - 功能1：28 期展示 + 导入幂等 + 唯一入口
  - 功能2：环比/同比数值抽验（选 202611 vs 202610 / 202511）
  - 功能3：源1 展示；源2 ONES 状态 + 增量/全量策略验证
- 原 `ACCEPTANCE-BDMS-SECOND-SLIMDOWN-20261218.md` 保留为历史

## 3. 验收标准（如何算"做成"）

1. 侧边栏/页面标题 =「收入管理」，无「确认收入管理」残留
2. `/revenue/compare` 环比同比 Tab：202611 vs 202610（MoM）、202611 vs 202511（YoY）数值正确
3. `/forecast`：`provider-status` ones=ready（有缓存）；refresh source=ones 后 forecast_line 出现 source='ones' 行；
   `source_file` 无变更时二次 refresh 只做增量（行数不变，字段更新）
4. 全部真实 HTTP 验收；回归 27 passed 不破坏；资产门禁 PASS
5. 无定时任务（grep 无 cron/launchd/scheduler 注册）

## 4. 决策记录

| 日期 | 决策 |
|---|---|
| 2026-12-20 | owner：对比分析改造同意，现有双源校验保留为临时功能（完善后可清理） |
| 2026-12-20 | owner：ONES Provider 本轮接入（数据源2） |
| 2026-12-20 | owner：文档按方案立即执行，第三轮仅验收 3 项功能 |

## 5. 变更记录

| 日期 | 版本 | 内容 |
|---|---|---|
| 2026-12-20 | v1.0 | 初稿，待审核 |
