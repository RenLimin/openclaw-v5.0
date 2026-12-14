# BDMS v2.2 设计大纲变更（确收口径分层 + 主链路修正 + 数据现状对齐）

> Bangcle Delivery Management System — 大纲变更指针
> 版本：v2.2（2026-12-14）
> 层级：L4 专有业务层
> 基线：`DESIGN-OUTLINE-v2.1.md`（r2，2026-09-22）
> 状态：待 Rex 审核
> 性质：**增补/勘误，不回改 v2.1 正文**；与 v2.1 冲突处以本文件为准。

---

## 0. 本次变更的由来

Rex（2026-12-14）核对实际业务链路后指出 v2.1 大纲两处落后于现役代码：

1. v2.1 只设一个 `revenue` 模块，未区分**财务口径确认收入**与**交付口径确收分析**；
2. v2.1 主链路终点写成"项目利润 profit"，而真实交付口径主链路终点是**确收预测 forecast（待建）**。

经库内实证（`data/bdms.db`，2026-12-14）核实后，以本文件对齐设计与现役实现。

---

## 1. 确收业务的两层口径（核心修正）

| 维度 | ① 财务口径 · 确认收入 | ② 交付口径 · 确收分析 |
|---|---|---|
| 模块 | `revenue` | `revenue_analysis`（独立模块，v2.1 未单列） |
| 业务含义 | 财务账期的"计划确收 & 实际确收"对比（财报数） | 交付侧确收偏差分析 / 趋势 / 归因 / 桶分析 |
| 数据源 | **本机财报 Excel 导入**（按月快照） | 上游 `rr_sheet_row`（财报）**+ 强制依赖当月交付月报** |
| 数据表 | `rr_sheet_row` / `rr_sheet_meta`（+ 语义库 `revenue.db`） | `ra_period` / `ra_caliber` / `ra_trend_row/cell` / `ra_attribution` / `ra_bucket` / `ra_alert` / `ra_snapshot` / `ra_annual_target` |
| 生成门控 | 无（导入即可查） | **A3 红线（2026-11-30）：当月无交付月报则拒绝生成**（`service._require_delivery_report`） |
| 现役数据 | ✅ 26 个账期真实财报（见 §3） | ⬜ 结果表当前全空（清测试数据后，待按真实月报重算） |

> 结论：v2.1 大纲"模块 4 确收分析"应理解为**两个模块**——
> **`revenue`（财务确认收入）** 与 **`revenue_analysis`（交付确收分析）**。

---

## 2. 主链路修正

### 2.1 Rex 拍板的真实业务链路（交付口径为主轴）

```
交付月报(delivery_report)
      │  A3：交付口径数据源 + 生成门控
      ▼
财务口径确认收入(revenue)
      │  财报 rr_sheet_row 为确收分析数据主体
      ▼
交付口径确收分析(revenue_analysis)
      │
      ▼
交付口径确收预测(revenue_forecast)   ← v1.0 已建成（Part A）；rr 刷新入口建设中
```

- **交付口径交付月报 → 财务口径确认收入 → 交付口径确收分析 → 交付口径确收预测**
- 代码实证：`revenue_analysis/exporter.py`「数据全部来自 rr_sheet_row / ra_trend_*，不重算、不读财报之外」；
  `revenue_analysis/service.py::_require_delivery_report` 强制当月交付月报前置。
- **forecast 数据源双入口**（2026-12-14 勘误）：Part A 财报输入支持①页面上传 Excel（既有）；②从已入库 `rr_sheet_row` 宽表一键「刷新」（RR-Adapter，手动触发、无定时任务）。两者均走同一 `parse_report→engine→落库` 主链，`source` 取 `report|rr`。

### 2.2 与 v2.1 的差异

- v2.1 把 **profit_management（项目利润）** 放在 `revenue` 下游作为主轴终点；
- v2.2：交付口径主轴终点改为 **`revenue_forecast`（确收预测）**；
  **profit 仍保留**，但定位为另一条"收入→成本→利润"的**财务分析支线**，不在交付确收主链上。

### 2.3 模块清单（v2.2：由 7 → 8 个业务模块）

| # | 模块 | 前缀 | 状态（2026-12-14） |
|---|---|---|---|
| 1 | contract_management 合同审核 | `cr_` | 已建，表空（合同走 OA，待导入） |
| 2 | project_management 项目管理 | `pm_`/`as_`/`rk_` | 部分（pm_projects 1 / phases 7；售后/风险表空） |
| 3 | delivery_report 交付月报 | `dr_` | 逻辑建成；**测试数据已清空（0 行）** |
| 4a | **revenue 财务确认收入** | `rr_` | ✅ 26 账期真实财报 762,842 行 |
| 4b | **revenue_analysis 交付确收分析** | `ra_` | 逻辑建成；结果表空，待真实月报驱动重算 |
| 4c | **revenue_forecast 确收预测** | `forecast_` | ✅ **v1.0 已建成**（Part A：上传解析+双口径+快照；202609/202611 两期已落库，202611 current）；rr 刷新入口建设中 |
| 5 | profit_management 项目利润（财务支线） | `pf_`/`ct_` | 已建，表空（成本数据待导入） |
| 6 | dashboard / cockpit 驾驶舱 | `db_`/`cockpit_` | ✅ 已上线（cockpit 即首页，见 DESIGN-COCKPIT-AS-HOME-v1.0） |
| 7 | integration 数据集成 | `int_`/`ones_` | ONES 快照已落地（impl 185,693 / ticket 94,016）；调度暂存表空（人工触发模式） |

---

## 3. 真实业务数据现状（清理后，2026-12-14 实证）

### 3.1 财务口径确认收入（`rr_sheet_row`，保留不动）

- 总量：**762,842 行**；预算执行表 297,956 + 计划确收底稿 464,497 + 月度/履约汇总 389。
- 账期（按月滚动快照，非连续 36 月；缺口为源 Excel 无独立件，已由 Rex 确认）：
  - **2024**：11 期（202402–202412，无 1 月独立件）
  - **2025**：9 期（202504–202512）
  - **2026**：6 期（202605–202611，最新 **202611**）
- 权威对账（已过黄金测试）：
  - 2024 全年实际合计 21,214.23 万；2025 新签实际 10,545.57 万；
  - 2025 递延较权威汇总差 212.40 万 = 财务备注口径差（非缺陷）；
  - 202611 实际合计 12,987.25 万。
- 语义库 `revenue.db`：budget_exec / plan_draft 及 2024/2025 年度语义表（含更早历史，属早期数据）。

### 3.2 交付月报 / 确收分析（测试数据已清空）

| 表 | 清理前 | 清理后 |
|---|---|---|
| dr_sheet_row | 40,616（仅 202606） | **0** |
| dr_sheet_meta | 7 | **0** |
| dr_review_status | 1（validating 卡单） | **0** |
| dr_import_validation | 18 | **0** |
| report_month(dr/202606) | 1 | **0** |
| ra_*（9 表） | 0（本就空） | **0** |
| job | 删 5 条（dr/202606×2、脏期 203012×2、ra 失败 202611×1） | 保留 9 条财报正常 done 日志 |

- 磁盘：`output/` 下 9 个历史测试报表导出（交付月报/差异分析/收入预估/确认收入分析）**移入**
  `backups/purged_exports_20261214/`（97 MB，只移不删，可回滚）；`cockpit-visual`/`probe`/`wecom` 未动。
- 整库备份：`backups/bdms_pre_purge_20261214_120238.db`（1.7 GB，清理前完整快照）。

### 3.3 清理后行为验证

- `POST /api/revenue-analysis/generate {period:202611}` → 被 A3 门控正确拦截：
  「202611 交付月报未编制……请先完成交付月报生成」✅
- `/api/revenue/months` → 22 个唯一账期正常返回（财报数据完好）✅
- `/api/report/months` → 空（月报已清空，符合预期）✅

---

## 4. 待办（下一阶段）

1. **确收预测 `revenue_forecast`**：Part A（财报双口径预测）v1.0 **已建成并落库 202609/202611**；当前在建 = RR-Adapter（从 `rr_sheet_row` 宽表手动刷新，免重复上传，见 `docs/DESIGN-DETAIL-FORECAST-RR-ADAPTER-v1.1.md`）。Part B（ONES 原生动态链）已确认 ONES 不提供确收金额/日期，关闭。
2. **真实交付月报重灌**：用正式 ONES 数据生成某月交付月报 → 解锁确收分析按真实数据重算（替代被清的 202606 测试件）。
3. **合同审核 / 项目利润**：表结构就绪，待 OA 合同、工时/差旅成本数据导入。
4. 本文件经 Rex 审核后，如需合并，可在下一次大纲整版（v2.3）时并入正文；v2.1 维持历史原貌不改写。

---

## 5. 变更记录

| 日期 | 版本 | 内容 | 依据 |
|---|---|---|---|
| 2026-12-14 | v2.2 | 确收口径分两层（revenue / revenue_analysis）；主链路终点改 forecast；profit 降为财务支线；对齐清理后真实数据 | Rex 2026-12-14 核对 + 库内实证 |
| 2026-12-14 | v2.2-r2 | 勘误 forecast 状态：Part A v1.0 已建成（非"待建/4表全空"），202609/202611 已落库；补数据源双入口（上传 + rr 刷新）；Part B ONES 链关闭 | 库内实证 + Rex 决策 |
