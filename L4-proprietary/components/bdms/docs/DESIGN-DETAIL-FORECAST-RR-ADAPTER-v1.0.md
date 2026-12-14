# DESIGN-DETAIL — forecast rr_ 数据源适配器（免手动上传）v1.0

> Bangcle Delivery Management System — 设计文档
> 模块：revenue_forecast（增量，基于 DESIGN-DETAIL-REVENUE-FORECAST-v1.0）
> 版本：v1.0（2026-12-14）
> 作者：Jerry | 状态：**待 Rex 审核**
> 性质：**增量设计，不改 v1.0 已有行为**；与 v1.0 冲突处以本文为准。

---

## 0. 背景与问题

- forecast v1.0 Part A 已建成（86 测试全绿，2026-12-14 已用 202609 真实落库成功，黄金锚点全中）。
- Part A 输入是**手动上传财报 Excel**（含「预算执行表」「计划确收底稿」两 sheet）。
- 但 BDMS 已把 26 期财报**导入 `rr_sheet_row` 宽表**（9 列：period/sheet/row_index/contract_no/category/archive_month/perf_id/data）。
- 痛点：每期 forecast 都要手动上传一次 Excel，重复且易漏；且 202611 源 Excel 未留存，手动上传不可行。

## 1. 方案：rr_ 整表重建源（复用 exporter，不新增 provider）

**架构修正（2026-12-14 冲突核查后）**：RR 不是外部动态 provider，而是「内部整表重建源」。
`ForecastProvider.fetch(obligation_ids, year)` 契约是给 ONES 按履约 ID 增量拉取设计的；
RR 的语义是「从 rr_sheet_row 宽表整表重建两 Sheet」，二者不同，**不实现 fetch、不动 provider 插槽**（留给 ONES）。

实现路径：
```
rr_sheet_row 宽表（period=202611）
   → 复用 revenue_analysis/exporter.py::_write_sheet_rows（把宽表写为 Sheet，数据全部来自宽表、不重算）
   → 重建 workbook（含「预算执行表」「计划确收底稿」两 Sheet）
   → 既有 parse_report(workbook) → engine → 落 forecast 4 表（source='rr'）
```

- **不改 report_parser/engine/service 的既有上传路径**；仅新增 `refresh` 入口（见 §3）。
- `source` 数据位：repository `DEFAULT_SOURCE='report'` 预留 `report|ones`，本方案加入第三取值 `rr`，
  与 PRD Part B `source` 数据位设计一致，不冲突。

## 2. 数据映射（rr_sheet_row.data JSON 字母列 ↔ parser 期望列）

已实测 202611 data JSON 字母列（A..AX），与 parser 期望的列号（0-based）对应：

| parser 列（0-based） | rr data 字母 | 语义 | 来源 sheet |
|---|---|---|---|
| 预算执行表关联键 | F（col6） | 履约ID（E=合同编号、G=履约义务） | 预算执行表 |
| 底稿关联键 | H（col7）→ 预算执行表 F | 履约ID | 计划确收底稿 |
| 底稿兜底键 | I（col8）→ 预算执行表 D | 预算键 | 计划确收底稿 |
| 锁定口径金额 | 预算执行表 col15..26 / col27 / col32..40 | 月度计划/实际 | 预算执行表 |
| 动态口径金额 | 底稿 col2 / col42 | 确收计划/实际 | 计划确收底稿 |

> 精确列号以 v1.0 §1（财报结构与权威恒等式）为准；本 adapter 复用 report_parser 的列配置常量，
> **不重造列号映射**，只做「宽表行 → 两 sheet 行」的还原。

## 3. 手动触发（无定时任务）

- 新增 API：`POST /api/forecast/refresh`（body `{period: "202611", source: "rr"}`）。
- 语义：**BDMS 页面按钮手动触发**，拉最新 period 的 rr_sheet_row → 重建 forecast 快照。
- **不设定时任务**（Rex 2026-12-14 指示：Part B 手动触发，无 cron）。
- 幂等：同 period 重复触发 → 覆盖重建，保留 `created_at` 为最新，不产生重复版本。

## 4. 落库与展示

- 复用 v1.0 四表（forecast_period/line/monthly/totals），`source_file` 记为 `rr://{period}`，
  `forecast_line.source='rr'`（第三取值，与预留 `report|ones` 并列）。
- 前端「确收预测」页新增「刷新（从已入库财报）」按钮；`/forecast/overview` 展示不变。

## 5. 边界

| 情况 | 行为 |
|---|---|
| 指定 period 无 rr 数据 | 400「该期财报未导入」 |
| 底稿/预算表缺 sheet 行 | 记差异行入校验报告，不静默（同 v1.0 §8） |
| 恒等式不符（E1/E2/col40） | 记差异行，不静默，不切换 current |
| 并行触发 | 单 job 队列，后触发等待或拒绝（复用 v1.0 job 机制） |
| Part A 手动上传 | **保留**（两条源并存，source 字段区分） |

## 6. 验收标准

1. `POST /forecast/refresh {period:202611}` → job done，forecast_period 出现 `source_file='rr://202611'`；
2. 黄金锚点：202611 锁定/动态/实际/gap 与 rr_sheet_row 202611 直接聚合一致（±0.01 元）；
3. 幂等：连续触发 2 次，行数不变、created_at 更新；
4. 缺期触发 → 400；恒等式坏 → job failed 保留上版；
5. API 用真实 HTTP 验收（禁 TestClient）；不破坏既有 forecast 86 测试 + 全仓测试。

## 7. 不做的事（本期明确不做）

- 不接 ONES 实时链（见 Part B 设计，依赖 ONES 有确收字段，本期无）。
- 不改 v1.0 上传/导出/查询既有契约。
- 不引入定时任务/调度。

## 8. 变更记录

| 日期 | 版本 | 内容 |
|---|---|---|
| 2026-12-14 | v1.0 | 初稿，待审核 |
| 2026-12-14 | v1.0-r2 | 冲突核查修正：RR 改为整表重建源（复用 exporter._write_sheet_rows），不新增 provider、不实现 fetch；source 加第三取值 `rr` |
