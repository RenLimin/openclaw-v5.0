# DESIGN-DETAIL — 确收分析报告（Revenue Analysis）v1.1（合并终版）

> **版本对齐说明（2026-12-01）**：本文件由 `v1.0`（基体 §0–§15）与 `v1.1`（增量 §0–§16 + 附录）合并为**单一终版**，替代原两文件并存。
> 原 `DESIGN-DETAIL-REVENUE-ANALYSIS-v1.0.md` 已按版本管理规范归档至 `L4-proprietary/components/.deprecated/bdms/`（保留审计链）。
> 两者冲突处**以 v1.1 为准**（v1.1 原文声明）；代码 docstring 引用已同步更新为本文件。
> 结构：**Part I = v1.0 基体原样保留**；**Part II = v1.1 增量原编号保留**。

## 目录（合并终版）

- **Part I — v1.0 基体**
  - 0. 版本记录
  - 1. 模块概述
  - 2. 总体架构
  - 3. 计算列设计（AT-AX）
  - 4. 逐 Sheet 详细定义
  - 5. 预算趋势分析公式（19 行）
  - 6. 双口径计算（锁定/动态）
  - 7. 计算公式字典
  - 8. 数据模型
  - 9. 接口契约
  - 10. Excel 导出样式规范
  - 11. 错误处理
  - 12. 测试策略
  - 13. 风险与限制
  - 14. 复用资产清单
  - 15. 变更历史
- **Part II — v1.1 增量（冲突处以 v1.1 为准）**
  - 0. 版本记录
  - 1. v1.1 增量总览
  - 2. Q1 偏差状态/原因自动归因引擎
  - 3. Q2 预算填报/预算趋势分桶引擎
  - 4. Q3 跨期继承与外部报表依赖
  - 5. Q4 消失金额口径
  - 6. Q5 同比区数据来源
  - 7. Q6/Q7 月度台账时序快照
  - 8. Q8 年度目标维护与预测模型
  - 9. 预算执行表 93 列权威映射（202606）
  - 10. 数据模型增量
  - 11. 接口契约增量
  - 12. 测试与验收增量
  - 13. 风险与限制增量
  - 14. 变更历史
  - 附录 A：黄金基准绝对路径
  - 附录 B：逻辑确认单链接
  - 15. 实证口径回写（2026-11-18，黄金表逐行点数）
  - 16. P6 增量：图例重建 / 概览 / 导出收尾（2026-11-28）

---

## Part I — v1.0 基体（§0–§15 原样保留）

## 0. 版本记录

| 版本 | 日期 | 变更说明 |
|---|---|---|
| v1.0 Detail r1 | 2026-11-09 | 初始版本：整合 202606 基线 10 Sheet + v2.1 既有设计 + 双口径 + 计算列，形成完整详细设计 |

---

## 1. 模块概述

### 1.1 模块定位

确收分析模块（revenue_analysis）负责：
1. 导入手工确收对比表（Excel）→ 校验 → 落盘到统一宽表
2. 从宽表聚合计算 → 生成 10 Sheet 结构化数据
3. 生成计算列（AT-AX）→ 预算趋势分析 19 行交叉表
4. 计算双口径（锁定/动态）→ 差异分析
5. 导出格式化 Excel → 对齐 202606 黄金基准

### 1.2 黄金基准

```
~/Bangcle Workspace/01. Management/2026/2026团队报告/202606/
  2026年计划确收&实际确收对比表202601-06-0724 - 差异分析.xlsx
```

**基线结构**（实测）：

| Sheet | 行数 | 列数 |
|---|---|---|
| 汇总 | 31 | 13 |
| 汇总分析 | 64 | 50 |
| 预算趋势分析 | 19 | 17 |
| 确收差异分析 | 16 | 4 |
| 预算执行表 | 8,988 | 93 |
| 计划确收底稿 | 36,400 | 45 |
| 重拆履约 | 9 | 3 |
| 图例 | 506 | 16 |
| 月度汇总记录 | 266 | 11 |
| 履约汇总记录 | 126 | 6 |

### 1.3 模块依赖

```
┌───────────────────────────────────────────────────────────────┐
│ 确收分析模块（revenue_analysis）                                │
│                                                                 │
│ 依赖（向下）：                                                    │
│   ├── bdms.core.db（统一 SQLite 层）                              │
│   ├── bdms.core.paths（路径解析）                                 │
│   ├── bdms.core.header_mapper（表头探测）                         │
│   ├── bdms.modules.base（BaseEngine/BaseService）                 │
│   ├── 交付月报模块 dr_sheet_row（共享宽表结构）                    │
│   ├── 数据集成模块 weekly_signing（周报产线数据）                  │
│   ├── 合同管理模块 cr_contracts（合同信息）                        │
│   └── 产品/服务知识库 kb_item（标准产品目录）                      │
│                                                                 │
│ 被依赖（向上）：                                                  │
│   ├── 项目利润模块（pf_profit_snapshot 收入数据源）                 │
│   ├── 驾驶舱模块（db_snapshot 引用汇总数据）                       │
│   └── CLI / Web API（generate/export 命令）                       │
└───────────────────────────────────────────────────────────────┘
```

### 1.4 文件结构

```
modules/revenue_analysis/
├── __init__.py
├── engine.py              # RevenueAnalysisEngine — 核心计算
├── service.py             # RevenueAnalysisService — 幂等编排
├── importer.py            # RevenueAnalysisImporter — xlsx → 宽表
├── validator.py           # RevenueAnalysisValidator — 数据校验
├── exporter.py            # RevenueAnalysisExporter — 宽表 → Excel
├── stats_builders.py      # 7 个统计 Sheet 构建器
├── trend_builder.py       # 预算趋势分析构建器（19 行）
├── caliber_builder.py     # 双口径构建器（锁定/动态）
├── trend_columns.py       # 计算列生成器（AT-AX）
└── config.py              # 配置常量（列映射/状态枚举/图例）
```

---

## 2. 总体架构

### 2.1 分层架构

```
┌──────────────────────────────────────────────────────────┐
│ CLI / Web API 层                                          │
│   bdms revenue-analysis import 202609 --source ./报表.xlsx │
│   bdms revenue-analysis generate 202609 --mode auto       │
│   bdms revenue-analysis export 202609 --out report.xlsx   │
├──────────────────────────────────────────────────────────┤
│ Service 层（RevenueAnalysisService）                       │
│   import_source() → generate() → summary() → export()     │
│   幂等三模式：auto / read / regenerate                     │
├──────────────────────────────────────────────────────────┤
│ Engine 层（RevenueAnalysisEngine）                         │
│   compute() → 10 Sheet 结构化数据                         │
│   compute_budget_trend() → 19 行交叉表                    │
│   compute_dual_caliber() → 锁定/动态双口径                │
├──────────────────────────────────────────────────────────┤
│ Builder 层                                                │
│   stats_builders.py → 7 个统计 Sheet                     │
│   trend_builder.py → 预算趋势分析                        │
│   caliber_builder.py → 双口径                            │
├──────────────────────────────────────────────────────────┤
│ Storage 层（bdms.core.db）                                │
│   ra_sheet_row + ra_sheet_meta                            │
│   ra_period + ra_caliber + ra_trend_row + ra_trend_cell   │
└──────────────────────────────────────────────────────────┘
```

### 2.2 数据流转

```
手工 Excel 导入 xlsx
       │
       ▼
┌──────────────────┐
│ RevenueAnalysis  │ ──→ ra_sheet_row (sheet='预算执行表')
│ Importer         │ ──→ ra_sheet_row (sheet='计划确收底稿')
│ .import_all()    │ ──→ ra_sheet_row (sheet='汇总')
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ RevenueAnalysis  │ ──→ 幂等判断（auto/read/regenerate）
│ Service          │ ──→ 调用 Engine.compute()
│ .generate()      │ ──→ 缓存到 ra_period.extra
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ RevenueAnalysis  │ ──→ 读缓存/宽表
│ Exporter         │ ──→ 渲染 10 Sheet 格式化 Excel
│ .export()        │ ──→ 输出到 output/确认收入分析_{period}.xlsx
└──────────────────┘
```

### 2.3 幂等设计

| 模式 | 行为 | 适用场景 |
|---|---|---|
| `auto`（默认） | 有缓存读缓存，无缓存重新计算 | 日常使用 |
| `read` | 只读已有数据，无数据报错 | 快速查询 |
| `regenerate` | 强制重新计算，覆盖缓存 | 数据修正后 |

### 2.4 缓存策略

- **generate 阶段**：`Engine.compute()` 结果写入 `ra_period.extra`（JSON）
- **export 阶段**：只读 `ra_period.extra` 缓存，不实时计算
- **缓存失效**：`regenerate` 模式或 `import_source` 后自动失效

---

## 3. 计算列设计（AT-AX）

> 详见 `DESIGN-DETAIL-REVENUE-FORECAST-v1.0.md` §11

### 3.1 202606 权威公式

| 202606 列 | 公式 | 作用 |
|---|---|---|
| `AV` | `=C{r}&"-"&BQ{r}` | 合同数量统计唯一值（**合同编号** + 预算填报） |
| `AW` | `=IF(COUNTIF(AV$3:AV{r-1},AV{r})>0,"","统计")` | 统计位（按 AV 去重） |
| `BQ` | `=VLOOKUP(J{r},[3]预算执行表!$J:$BQ,60,FALSE)` | 预算填报 |
| `BU` | `=VLOOKUP(J{r},[3]预算执行表!$J:$BU,64,FALSE)` | 预算趋势 |
| `BV` | `=VLOOKUP(BU{r},图例!L:M,2,FALSE)` | 预算趋势类别 |

### 3.2 202609 列映射

202609「预算执行表」原有 45 列（A–AS），新增 5 列（AT–AX）：

| 202609 列 | 对应 202606 | 表头 | 来源/公式 |
|---|---|---|---|
| `AT` (col46) | `AV` | 合同数量统计唯一值 | `=B{r}&"-"&AV{r}`（B=合同编号） |
| `AU` (col47) | `AW` | 统计位 | 按 AT 去重，首现标"统计" |
| `AV` (col48) | `BQ` | 预算填报 | 匹配 202606 → M/O 日期判断 → 留空 |
| `AW` (col49) | `BU` | 预算趋势 | 匹配 202606 → O 日期判断 → 留空 |
| `AX` (col50) | `BV` | 预算趋势类别 | BU → 图例映射 |

### 3.3 Rex 规则（2026-11-09 指令）

| # | 规则 | 实现 |
|---|---|---|
| 1 | **AW 列**按 202606 计算公式自动生成 | `AT = B & "-" & AV(填报)`；`AU` 按 AT 去重首现标"统计" |
| 2 | **BQ 列**下拉列表，按履约ID匹配 202606 自动带入；无法匹配的按「计划开始时间」/「计划完成时间」是否在本年度判断「本年度正常可确收」；剩余留空人工 | 匹配 8855 行；M/O 日期判断 881 行；留空 738 行 |
| 3 | **BV 列**按 202606 计算公式自动生成（依赖 BU 列） | Python 直查图例映射 |
| 4 | **BU 列**下拉列表，按履约ID匹配 202606 自动带入；无法匹配的按「预估交付完成日期（周报）」是否在本年度判断；剩余留空人工 | 匹配 8855 行；O 日期判断 385 行；留空 1234 行 |

### 3.4 图例映射（BU → BV）

| BU（预算趋势） | BV（预算趋势类别） |
|---|---|
| 已归档但未下单 | 异常中 |
| 已下单但无法交付 | 异常中 |
| 已交付但无法确收 | 异常中 |
| 之前年度已确收 | 异常中 |
| 本年度正常可确收 | 本年正常交付 |
| 未来可确收 | 未来交付 |
| 合同消失 | 合同消失 |

---

## 4. 逐 Sheet 详细定义

### 4.1 Sheet 1：预算执行表

**类型**：核心数据（原始明细 + 计算列）
**数据源**：手工 Excel 导入 + 计算列生成
**行数**：~10,477 行（202609 实测）
**列数**：50 列（45 原始 + 5 计算列）

**行结构**：

| 行 | 内容 |
|---|---|
| row 1 | 版本备注行（AB=202608 等期间标记） |
| row 2 | 分组标题行 |
| row 3 | 表头行（50 列） |
| row 4+ | 数据行 |

**列定义（45 原始列，A–AS，202609 实测表头）**：

| 列 | 列名 | 字段名 | 类型 | 说明 |
|---|---|---|---|---|
| A | 分类 | category | TEXT | 递延 / 新签 |
| B | 合同编号 | contract_no | TEXT | 索引列 |
| C | 签约主体 | sign_subject | TEXT | |
| D | 合同归档月份 | archive_month | TEXT | YYYYMM |
| E | 履约ID（预算） | perf_id_budget | TEXT | 带 YS 后缀 |
| F | 履约明细(预算） | perf_detail_budget | TEXT | |
| G | 履约ID | perf_id | TEXT | 索引列 |
| H | 收入确认方法 | rev_method | TEXT | 时点法 / 时段法 |
| I | 单项履约义务金额 | perf_amount | NUMERIC | 核心金额 |
| J | 截止20251231已确收金额 | rev_prior | NUMERIC | ⚠️ 202609 全 0（无权威值，见 §4.1.1） |
| K | 2026年及以后计划确收 | rev_future | NUMERIC | ⚠️ 202609 全 0 |
| L | 年初-未立项&项目异常未计划确收 | no_plan | NUMERIC | ⚠️ 202609 全 0 |
| M | 计划开始时间 | plan_start | TEXT | |
| N | 计划结束时间 | plan_end | TEXT | |
| O | 计划完成时间 | plan_done | TEXT | |
| P–AA | 202601 ~ 202612 | m202601~m202612 | NUMERIC | 各月**计划**确收 |
| AB | 2026年预计 | year_est | NUMERIC | SUM(P:AA) |
| AC | 202601-09预计 | h1_plan | NUMERIC | SUM(P:X) |
| AD | 202601-09确收 | h1_actual | NUMERIC | SUM(AG:AO) |
| AE | 202601-09提前完成 | h1_ahead | NUMERIC | |
| AF | 202601-09滞后未完成 | h1_behind | NUMERIC | |
| AG–AO | 202601 ~ 202609 | a202601~a202609 | NUMERIC | 各月**实际**确收 |
| AP | 2026消失金额 | disappear_2026 | NUMERIC | |
| AQ | 2026年及以后消失金额 | disappear_future | NUMERIC | |
| AR | 消失备注 | disappear_note | TEXT | |
| AS | 重拆履约，提前和滞后同增 | restructure | NUMERIC | |

**新增计算列（AT–AX）**：

| 列 | 列名 | 字段名 | 类型 | 说明 |
|---|---|---|---|---|
| AT | 合同数量统计唯一值 | stat_unique | TEXT | `=B{r}&"-"&AV{r}` |
| AU | 统计位 | stat_flag | TEXT | 按 AT 去重首现标"统计" |
| AV | 预算填报 | budget_fill | TEXT | 匹配 202606 → 日期判断 → 留空 |
| AW | 预算趋势 | budget_trend | TEXT | 匹配 202606 → 日期判断 → 留空 |
| AX | 预算趋势类别 | budget_trend_cat | TEXT | AV → 图例映射 |

**恒等式（202609 实测）**：
```
AB「2026年预计」 = Σ(P..AA) ……(E1)
AC「202601-09预计」 = Σ(P..X) ……(E2)
AD「202601-09确收」 = Σ(AG..AO) ……(E3)
```

### 4.1.1 金额列语义阻塞（202609 实测，红线）

202609 的 `J`「截止20251231已确收金额」、`K`「2026年及以后计划确收」、`L`「年初-未立项&项目异常未计划确收」**全部 10,472 行均为 0**；而 202606 对应列（M/N/O）有真实业务值。表头名对应但**数据语义不等价**，禁止直接复刻 202606 公式取数。

处理方式（待 Rex 拍板，当前未确认，不得自行选择）：
- **A**：用 202606 的 M/N/O 按履约ID匹配回填；
- **B**：用 202609 自身 `AB`「2026年预计」替代（仅覆盖计划确收口径，缺已确收/异常）；
- **C**：留空并标注「202609 无此列」。

预算趋势分析/双口径的金额取数在拍板前一律输出 `None` + 标注，不硬摊、不造假。

### 4.2 Sheet 2：计划确收底稿

**类型**：核心数据（原始明细）
**数据源**：手工 Excel 导入
**行数**：~38,052 行（202609 实测 38,055 数据行）
**列数**：52 列（202609 实测 A–AZ）

**列定义（45 列）**：

| 列 | 列名 | 字段名 | 类型 | 说明 |
|---|---|---|---|---|
| A | 年初-填写说明 | note | TEXT | |
| B | 年初-交付预计完成时间 | init_est_date | TEXT | |
| C | 交付预计完成时间 | est_date | TEXT | **动态口径分类主依据** |
| D | 合同编号 | contract_no | TEXT | |
| E | 合同归档月份 | archive_month | TEXT | |
| F | 合同编号 | contract_no2 | TEXT | |
| G | 标准产品服务名称序号 | prod_seq | TEXT | |
| H | 履约ID | perf_id | TEXT | 索引列 |
| I | 对应预算履约ID | budget_perf_id | TEXT | |
| J | 现行部门 | dept | TEXT | |
| K | 合同名称 | contract_name | TEXT | |
| L | 客户名称 | customer | TEXT | |
| M | 最终用户名称 | end_user | TEXT | |
| N | 合同备注 | contract_note | TEXT | |
| O | 合同操作备注 | ops_note | TEXT | |
| P | 产品服务税率 | tax_rate | NUMERIC | |
| Q | 合同签订日期 | sign_date | TEXT | |
| R | 合同起始时间 | contract_start | TEXT | |
| S | 合同结束时间 | contract_end | TEXT | |
| T | 服务期限（月） | service_months | INTEGER | |
| U | 合同类型 | contract_type | TEXT | |
| V | 合同版本类型 | version_type | TEXT | |
| W | 是否赠送项项目 | gift | TEXT | |
| X | 标准产品类别 | prod_category | TEXT | |
| Y | 合同产品服务名称 | prod_name | TEXT | |
| Z | 履约义务明细 | perf_detail | TEXT | |
| AA | 标准产品服务名称 | std_prod_name | TEXT | |
| AB | 收入对应科目 | rev_subject | TEXT | |
| AC | 末级税金科目名称 | tax_subject | TEXT | |
| AD | 价格拆分依据 | price_basis | TEXT | |
| AE | 验收文件类型 | accept_type | TEXT | |
| AF | 合同约定的验收条款 | accept_term | TEXT | |
| AG | 合同约定的收款节奏 | payment_term | TEXT | |
| AH | 收入确认方法 | rev_method | TEXT | |
| AI | 履约不执行原因 | no_exec_reason | TEXT | |
| AJ | 数量单位 | qty_unit | TEXT | |
| AK | 数量 | qty | NUMERIC | |
| AL | 合同金额 | contract_amount | NUMERIC | |
| AM | 确认合同额 | confirm_amount | NUMERIC | |
| AN | 单项履约义务金额 | perf_amount | NUMERIC | |
| AO | 计划履约金额 | plan_perf_amount | NUMERIC | |
| AP | 截止20251231已确收 | rev_before_2025 | NUMERIC | |
| AQ | 2026年及以后计划确收 | rev_2026_future | NUMERIC | **动态金额取此列** |
| AR | 计划-消失金额 | plan_disappear | NUMERIC | |
| AS | 消失原因 | disappear_reason | TEXT | |
| AT | 收入确认时点依据 | rev_time_basis | TEXT | |
| AU | 交付开始时间 | delivery_start | TEXT | |
| AV | 交付结束时间 | delivery_end | TEXT | |
| AW | 交付完成时间 | delivery_done | TEXT | |
| AX | 收入确认开始时间 | rev_start | TEXT | |
| AY | 收入确认结束时间 | rev_end | TEXT | |
| AZ | 收入确认完成时间 | rev_done | TEXT | |

**恒等式（202609 实测）**：
```
AO「计划履约金额」 = AP「截止2025已确收」 + AQ「2026及以后计划确收」   ……(E3)
```

### 4.3 Sheet 3：汇总

**类型**：汇总表（计算 + 缓存）
**数据源**：预算执行表聚合
**行数**：31 行（固定结构）
**列数**：13 列

**列定义（13 列）**：

| 列 | 列名 | 类型 | 公式 |
|---|---|---|---|
| A | （空） | — | — |
| B | 期间 | TEXT | "202601" ~ "202612" |
| C | 新签合同额 | NUMERIC | SUMIF(category="新签", archive_month=B, perf_amount) |
| D | 新签-预计确收合同额 | NUMERIC | SUMIF(category="新签", SUM(m2026xx)) |
| E | 新签-实际确收合同额 | NUMERIC | SUMIF(category="新签", SUM(a2026xx)) |
| F | 新签-完成率 | NUMERIC | E / D |
| G | 递延-预计确收合同额 | NUMERIC | SUMIF(category="递延", SUM(m2026xx)) |
| H | 递延-实际确收合同额 | NUMERIC | SUMIF(category="递延", SUM(a2026xx)) |
| I | 递延-完成率 | NUMERIC | H / G |
| J | 合计-预计确收合同额 | NUMERIC | D + G |
| K | 合计-实际确收合同额 | NUMERIC | E + H |
| L | 合计-完成率 | NUMERIC | K / J |
| M | 校验 | NUMERIC | 恒等式校验 |

**31 行结构**：

| 行号 | B 列 | C-M 列内容 | 说明 |
|---|---|---|---|
| 1 | （空） | （空） | 留空 |
| 2 | 期间 | 新签合同/（合并）/ 递延合同/（合并）/ 合计/（合并） | 分组标题 |
| 3 | （空） | 新签合同额/预计确收合同额/实际确收合同额/完成率 × 3组 | 子表头 |
| 4-15 | 202601~202612 | 各月数据 | 12 月 |
| 16 | 1-6月小计 | SUM(row4:row9) | 上半年小计 |
| 17 | 合计 | SUM(全年) | 全年合计 |
| 18 | 说明1 | 递延说明文本 | |
| 19 | 说明2 | 新签说明文本 | |
| 20 | 履约维度： | | 标题 |
| 21 | 类别/新签/递延/合计 | | 表头 |
| 22 | 预算完成 | 值 | |
| 23 | 实际完成 | 值 | |
| 24 | 预算-实际 | 值 | |
| 25 | 其中：提前完成 | 值 | |
| 26 | 滞后未完成 | 值 | |
| 27 | 消失 | 值 | |
| 28 | 校验 | 值 | 应为 0 |
| 29-31 | （空） | | |

### 4.4 Sheet 4：汇总分析

**类型**：透视表
**数据源**：按团队/产线聚合
**行数**：~64 行
**列数**：50 列

**行结构**：

| 行 | 内容 |
|---|---|
| row 1-3 | 筛选条件行（团队/产线/项目经理） |
| row 4 | 分组标题行 |
| row 5 | 子表头行 |
| row 6-17 | 各月数据（202601 ~ 202612） |
| row 18 | 1-6月小计 |
| row 19 | 合计 |
| row 20-28 | 同比分析区 |
| row 29-64 | 扩展分析区 |

**列定义（50 列）**：

| 列 | 列名 | 分组 | 类型 |
|---|---|---|---|
| A | （空） | — | — |
| B | 期间 | — | TEXT |
| C-F | 新签合同额/预计/实际/完成率 | 新签 | NUMERIC |
| G-I | 递延-预计/实际/完成率 | 递延 | NUMERIC |
| J-L | 合计-预计/实际/完成率 | 新签+递延 | NUMERIC |
| M-N | （空/分隔） | — | — |
| O | 同比分析标题 | 同比 | TEXT |
| P | Y26 1~6 合同类别 | 同比 | TEXT |
| Q | 销售合同额 | 同比 | NUMERIC |
| R | 确收合同额 | 同比 | NUMERIC |
| S | 确收度 | 同比 | NUMERIC |
| T | 比重 | 同比 | NUMERIC |
| U | 预计确收合同额 | 同比 | NUMERIC |
| V-AX | 扩展列（团队/产线展开） | 多维 | MIXED |

### 4.5 Sheet 5：预算趋势分析

**类型**：趋势表
**数据源**：计算列 + 状态分类
**行数**：19 行
**列数**：17 列

> 公式详见 §5

### 4.6 Sheet 6：确收差异分析

**类型**：透视表
**数据源**：项目经理维度差异
**行数**：~16 行
**列数**：4 列

**行结构**：

| 行 | 内容 |
|---|---|
| row 1-4 | 筛选条件行（项目经理/团队/消失备注/重拆履约） |
| row 5 | 空行 |
| row 6 | 透视表标题（"求和项:202601-06滞后未完成"） |
| row 7 | 表头（行标签 / 递延 / 新签 / 总计） |
| row 8-15 | 差异原因类别 |
| row 16 | 总计 |

**列定义（4 列）**：

| 列 | 列名 | 类型 |
|---|---|---|
| A | 行标签（差异原因类别） | TEXT |
| B | 递延 | NUMERIC |
| C | 新签 | NUMERIC |
| D | 总计 | NUMERIC |

**差异原因类别**（202606 实测）：

| 类别 | 递延 | 新签 | 总计 |
|---|---|---|---|
| 交付原因-延期 | 674,266.18 | 176,923.30 | 851,189.48 |
| 客户原因-延期 | 57,625.01 | 287,108.33 | 344,733.34 |
| 客户原因-终止 | 316,379.59 | — | 316,379.59 |
| 综合原因-分项金额调整 | 70,453.97 | 14,371.56 | 84,825.53 |
| 综合原因-核算差异 | 0 | — | 0 |
| 综合原因-考核扣款 | 83,686.90 | — | 83,686.90 |
| 综合原因-项目异常 | 25,000 | — | 25,000 |
| （空白） | 0 | 0 | 0 |
| **总计** | **1,227,411.65** | **478,403.19** | **1,705,814.84** |

### 4.7 Sheet 7：重拆履约

**类型**：透视表
**数据源**：合同 × 提前/滞后
**行数**：~9 行
**列数**：3 列

**行结构**：

| 行 | 内容 |
|---|---|
| row 1 | 空行 |
| row 2 | 表头（合同编号 / 提前完成 / 滞后未完成） |
| row 3-8 | 数据行（有差异的合同） |
| row 9 | 总计 |

**列定义（3 列）**：

| 列 | 列名 | 类型 |
|---|---|---|
| A | 合同编号 | TEXT |
| B | 求和项:202601-06提前完成 | NUMERIC |
| C | 求和项:202601-06滞后未完成 | NUMERIC |

### 4.8 Sheet 8：图例

**类型**：静态表（参考数据）
**数据源**：md_reference 表 + 计划确收底稿
**行数**：~506 行
**列数**：16 列

**列定义（16 列）**：

| 列 | 列名 | 分组 | 类型 | 说明 |
|---|---|---|---|---|
| A | 项目经理 | 项目经理映射 | TEXT | |
| B | 部门 | 项目经理映射 | TEXT | |
| C | 备注 | 项目经理映射 | TEXT | 在职/离职状态 |
| D | （空） | — | — | 分隔 |
| E | 偏差-状态/趋势 | 偏差分类 | TEXT | |
| F | 偏差-原因类别 | 偏差分类 | TEXT | |
| G | 偏差-原因类别说明 | 偏差分类 | TEXT | |
| H | （空） | — | — | 分隔 |
| I | 滞后验收原因 | 验收分类 | TEXT | |
| J | 滞后验收处置措施 | 验收分类 | TEXT | |
| K | （空） | — | — | 分隔 |
| L | 预算执行进度 | 执行进度 | TEXT | |
| M | 预算执行进度类别 | 执行进度 | TEXT | |
| N | （空） | — | — | 分隔 |
| O | 团队 | 团队/产线 | TEXT | |
| P | 产线 | 团队/产线 | TEXT | |

### 4.9 Sheet 9：月度汇总记录

**类型**：汇总表（历史累积）
**数据源**：按月份聚合
**行数**：~266 行（多月份累积）
**列数**：11 列

**行结构**：

| 行 | 内容 |
|---|---|
| row 1 | 分组标题行 |
| row 2 | 表头行 |
| row 3+ | 数据行（统计期间 × 合同期间 交叉） |

**列定义（11 列）**：

| 列 | 列名 | 类型 | 公式 |
|---|---|---|---|
| A | 统计期间 | TEXT | YYYYMM |
| B | 合同期间 | TEXT | YYYYMM（归档月份） |
| C | 新签合同额（万） | NUMERIC | SUM(perf_amount) WHERE category="新签" AND archive_month=B |
| D | 新签-预计确收合同额（万） | NUMERIC | SUM(m2026xx) WHERE category="新签" AND archive_month=B |
| E | 新签-实际确收合同额（万） | NUMERIC | SUM(a2026xx) WHERE category="新签" AND archive_month=B |
| F | 递延-预计确收合同额（万） | NUMERIC | SUM(m2026xx) WHERE category="递延" AND archive_month=B |
| G | 递延-实际确收合同额（万） | NUMERIC | SUM(a2026xx) WHERE category="递延" AND archive_month=B |
| H | 合计-预计确收合同额（万） | NUMERIC | D + F |
| I | 合计-实际确收合同额（万） | NUMERIC | E + G |
| J | 合计校准（预计） | NUMERIC | 校验列（应为 0） |
| K | 合计校准（实际） | NUMERIC | 校验列（应为 0） |

### 4.10 Sheet 10：履约汇总记录

**类型**：汇总表（历史累积）
**数据源**：按履约维度聚合
**行数**：~126 行（多月份累积）
**列数**：6 列

**每月子结构（7 行）**：

| 行 | 类别 | 说明 |
|---|---|---|
| 1 | 预算完成 | 截止到当月的全年累计计划 |
| 2 | 实际完成 | 截止到当月的全年累计实际 |
| 3 | 预算-实际 | 差异（实际 - 预算） |
| 4 | 其中：提前完成 | 不含分项金额调整 |
| 5 | 滞后未完成 | 不含分项金额调整 |
| 6 | 消失 | 消失金额 |

**列定义（6 列）**：

| 列 | 列名 | 类型 |
|---|---|---|
| A | 统计期间 | TEXT |
| B | 类别 | TEXT |
| C | 新签 | NUMERIC |
| D | 递延 | NUMERIC |
| E | 合计 | NUMERIC |
| F | 备注 | TEXT |

---

## 5. 预算趋势分析公式（19 行）

### 5.1 结构

| 行 | 内容 |
|---|---|
| R1-R3 | 表头（3 层合并） |
| R4-R9 | 递延合同（6 种状态） |
| R10 | 递延合计 |
| R11 | 新签表头 |
| R12-R16 | 新签合同（5 种状态） |
| R17 | 新签合计 |
| R18 | 递延+新签共计 |
| R19 | 新签预计确收率 |

### 5.2 列定义（17 列）

| 列 | 含义 |
|---|---|
| A | 期间（递延/新签） |
| B | 类型（状态描述） |
| C-D | 期初-合同数量/涉及金额（万） |
| E-F | 本年正常交付-合同数量/涉及金额（万） |
| G-H | 异常中-合同数量/涉及金额（万） |
| I-J | 合同消失-合同数量/涉及金额（万） |
| K-L | 未来交付-合同数量/涉及金额（万） |
| M-N | 校验-数量/金额 |
| O-P | 异常说明-未立项/已立项 |
| Q | （空） |

### 5.3 金额取数规则（按 BQ 状态分别取权威列）

**筛选条件**：`AU="统计"` + `A=递延/新签` + `AV=状态` + `AX=交付分类`

> **Q 列等价说明**（2026-11-09 实测确认）：202606 的 `Q` 列（截止20251231未确收金额（调整））= `L − M`（单项履约义务金额 − 截止20251231已确收金额），8985 行 0 不匹配，且 Q = P（0 差异）。202609 无独立 Q 列，按 202606 逻辑用 `I − J` 计算等价值（推算值，非权威列）。

**递延合同**（R4–R9）：

| 行 | BQ 状态 | 期初金额列 | 累计金额列 |
|---|---|---|---|
| R4 | 已归档但未下单 | `O` | `O` |
| R5 | 已下单但无法交付 | `O` | `O` |
| R6 | 已交付但无法确收 | `O` | `O` |
| R7 | 本年度正常可确收 | `AG` | `AG` |
| R8 | 未来可确收 | `N`+(N7−AG7) | `N` |
| R9 | 之前年度已确收 | `AG` | `Q`（202609 = `I−J`） |

**新签合同**（R12–R16）：

| 行 | BQ 状态 | 期初金额列 | 累计金额列 |
|---|---|---|---|
| R12 | 已归档但未下单 | `Q`（202609 = `I−J`） | `Q`（202609 = `I−J`） |
| R13 | 已下单但无法交付 | `Q`（202609 = `I−J`） | `Q`（202609 = `I−J`） |
| R14 | 已交付但无法确收 | `Q`（202609 = `I−J`） | `Q`（202609 = `I−J`） |
| R15 | 本年度正常可确收 | `AG` | `AG` |
| R16 | 未来可确收 | `Q`+(Q15−AG15)（202609 = `I−J`） | `Q`（202609 = `I−J`） |

### 5.4 202606 基线值（黄金锚点）

**递延合同**：

| 行 | 状态 | 期初数量 | 期初金额（万） | 正常交付数量 | 正常交付金额（万） | 异常中数量 | 异常中金额（万） | 消失数量 | 消失金额（万） |
|---|---|---|---|---|---|---|---|---|---|
| R4 | 已归档但未下单 | 6 | 99.9886 | 0 | 0 | 6 | 99.9886 | 0 | 0 |
| R5 | 已下单但无法交付 | 53 | 218.0318 | 0 | 0 | 53 | 218.0318 | 0 | 0 |
| R6 | 已交付但无法确收 | 6 | 208.7500 | 0 | 0 | 6 | 208.7500 | 0 | 0 |
| R7 | 本年度正常可确收 | 1248 | 7190.0003 | 1245 | 7179.5403 | 1 | 2.5 | 2 | — |
| R8 | 未来可确收 | 118 | 3681.9536 | 9 | 41.8470 | 0 | 0 | 1 | — |
| R9 | 之前年度已确收 | 6 | 0 | 2 | 3.9724 | 2 | 0.000008 | 2 | — |
| R10 | 合计 | 1437 | 11398.7243 | 1256 | 7225.3597 | 68 | 529.2704 | 5 | — |

**新签合同**：

| 行 | 状态 | 期初数量 | 期初金额（万） | 正常交付数量 | 正常交付金额（万） | 异常中数量 | 异常中金额（万） | 消失数量 | 消失金额（万） |
|---|---|---|---|---|---|---|---|---|---|
| R12 | 已归档但未下单 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| R13 | 已下单但无法交付 | 8 | 170.2820 | 0 | 0 | 8 | 170.2820 | 0 | 0 |
| R14 | 已交付但无法确收 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| R15 | 本年度正常可确收 | 513 | 4718.5301 | 510 | 4685.5135 | 1 | 6.2667 | 0 | 0 |
| R16 | 未来可确收 | 117 | 2835.0329 | 1 | 6.1125 | 0 | 0 | 0 | 0 |
| R17 | 合计 | 638 | 7723.8450 | 511 | 4691.6260 | 9 | 176.5487 | 0 | 0 |

**共计**：

| 行 | 期初数量 | 期初金额（万） | 正常交付数量 | 正常交付金额（万） | 异常中数量 | 异常中金额（万） | 消失数量 |
|---|---|---|---|---|---|---|---|
| R18 | 2075 | 19122.5693 | 1767 | 11916.9857 | 77 | 705.8191 | 5 |

**R19**：新签预计确收率 = 0.607421038492957

### 5.5 微观计数差异复现与解释（2026-11-09 实测）

**问题**：202606「预算执行表」AW="统计" 共 **2078 行**，但「预算趋势分析」递延 1437 + 新签 638 = **2075 个**，差异 **3 行**。

**实测对账**（AW=统计 按 BQ 状态 vs 预算趋势分析 C 列）：

| BQ 状态 | 分类 | AW=统计 行数 | 预算趋势分析 C | 差异 |
|---|---|---|---|---|
| 已归档但未下单 | 递延 | 6 | 6 | 0 |
| 已下单但无法交付 | 递延 | 53 | 53 | 0 |
| 已交付但无法确收 | 递延 | 6 | 6 | 0 |
| 本年度正常可确收 | 递延 | 1248 | 1248 | 0 |
| 未来可确收 | 递延 | 118 | 118 | 0 |
| 之前年度已确收 | 递延 | **4** | **6** | **+2** |
| 合同消失 | 递延 | **5** | **0** | **−5** |
| **递延合计** | | **1440** | **1437** | **−3** |
| 已归档但未下单 | 新签 | 0 | 0 | 0 |
| 已下单但无法交付 | 新签 | 8 | 8 | 0 |
| 已交付但无法确收 | 新签 | 0 | 0 | 0 |
| 本年度正常可确收 | 新签 | 513 | 513 | 0 |
| 未来可确收 | 新签 | 117 | 117 | 0 |
| **新签合计** | | **638** | **638** | **0** |
| **共计** | | **2078** | **2075** | **−3** |

**根因（已实测确认）**：

1. **「合同消失」不独立成行**：AW=统计 中 BQ="合同消失" 的 5 行，在预算趋势分析中**没有独立行**，而是按原 BQ 状态归入对应行的 **I 列「合同消失」**：
   - R7（本年度正常可确收）I 列 = 2
   - R8（未来可确收）I 列 = 1
   - R9（之前年度已确收）I 列 = 2
   - **合计 = 5**，与 AW=统计 的「合同消失」5 行完全一致。

2. **「之前年度已确收」R9 的 6 ≠ AW=统计 的 4**：R9 的 C 列=6，其中 4 行来自 AW=统计 的 BQ="之前年度已确收"，另 **2 行来自其他状态转入**（AW=统计 中 BQ 为其他状态但 BV="异常中" 的行，被归入 R9）。

3. **恒等式成立**：每行 `C（期初数量）= E+G+I+K（正常+异常+消失+未来）`，11 行全部 ✅。

**结论**：
- 预算趋势分析的行口径 = **BQ 状态分组**（递延 6 行 + 新签 5 行）
- 每行内部 = **BV 交付分类拆分**（本年正常交付/异常中/合同消失/未来交付）
- **「合同消失」是 BV 维度，不是 BQ 维度**，故不独立成行
- 2078 vs 2075 的 3 行差异 = 递延「合同消失」5 行（−5）+「之前年度已确收」转入 2 行（+2）

**对 202609 的落地影响**：
- 202609 生成预算趋势分析时，**BQ 状态分组**必须与 202606 一致（递延 6 行 + 新签 5 行）
- **合同消失**不独立成行，按 BV="合同消失" 归入对应 BQ 行的 I 列
- 数量校验：每行 C = E+G+I+K，合计 C = Σ(各行 C)

---

## 6. 双口径计算（锁定/动态）

> 详见 `DESIGN-DETAIL-REVENUE-FORECAST-v1.0.md` §2

### 6.1 锁定口径（Locked）

```
对预算执行表每行：
  locked_year_2026      = AG「2026年预计」 = Σ(U..AF)
  actual_2026_01_09     = Σ(AL..AQ)
  按 A「分类」拆 新签/递延；按 U..AF 拆月
```

**202609 锚点**：

| | 新签 | 递延 | 合计 |
|---|---|---|---|
| 锁定 2026 | 66,520,133.50 | 71,900,003.28 | **138,420,136.78** |
| 实际 1–9 月 | — | — | **94,457,828.53** |

### 6.2 动态口径（Dynamic）

底稿 C「交付预计完成时间」按优先级分类（互斥穷尽），金额取 **AQ「2026年及以后计划确收」**：

| 优先级 | category | 判定 | 计入 | 归月 |
|---|---|---|---|---|
| 1 | DUE_2026 | 日期 year=2026 | ✅ AQ | 按 C 月份 |
| 2 | FUTURE_YEAR | 日期 year≥2027 | ❌ | 跨年清单 |
| 3 | IN_PIPELINE | 文本含「已提交资料」 | ✅ AQ | pipeline 桶 |
| 4 | ALREADY_DONE | 文本含「100%确收」 | ❌ | — |
| 5 | EXCEPTION | 含「异常」 | ❌ | 风险清单 |
| 6 | TERMINATED | 含「终止」 | ❌ | 排除清单 |
| 7 | ADJUSTED | 含「调整」 | ❌ | — |
| 8 | NOT_STARTED | 含「未立项」「未预计」 | ❌ | 风险清单 |
| 9 | ZERO_AMOUNT | 含「金额为0」 | ❌ | 零额清单 |
| 兜底 | MISSING_DATE | 空/不可解析 | ❌ | 风险清单 |

**202609 锚点**：

| 子类 | 新签 | 递延 | 小计 |
|---|---|---|---|
| DUE_2026 | — | — | 86,936,513.95 |
| IN_PIPELINE | — | — | 84,112,097.86 |
| **合计** | **85,065,322.34** | **85,983,289.47** | **171,048,611.81** |

### 6.3 口径差异

```
动态 171,048,611.81 − 锁定 138,420,136.78 = +32,628,475.03
含义：经理把原排在 2027 及以后的部分项目，用"预估交付完成日期"提前到 2026。
```

---

## 7. 计算公式字典

### 7.1 核心公式

| 编号 | 公式名称 | 表达式 | 说明 |
|---|---|---|---|
| F01 | 完成率 | `实际确收 / 预计确收` | 单月/累计完成率 |
| F02 | 新签合同额 | `SUM(perf_amount) WHERE category="新签" AND archive_month = 当前月` | 当月归档的新签合同金额 |
| F03 | 预计确收合同额 | `SUM(m2026xx) WHERE category=指定分类` | 某月计划确收 |
| F04 | 实际确收合同额 | `SUM(a2026xx) WHERE category=指定分类` | 某月实际确收 |
| F05 | 差异 | `实际完成 - 预算完成` | 正=超额，负=未完成 |
| F06 | 提前完成 | `SUM(MAX(actual - plan, 0))` 按合同 | 实际>计划的累计差 |
| F07 | 滞后未完成 | `SUM(MAX(plan - actual, 0))` 按合同 | 计划>实际的累计差 |
| F08 | 校验 | `滞后未完成 - 提前完成 - (预算 - 实际)` | 应≈0 |
| F09 | 合计预计确收 | `新签预计 + 递延预计` | 分组合计 |
| F10 | 合计实际确收 | `新签实际 + 递延实际` | 分组合计 |
| F11 | 合计完成率 | `合计实际 / 合计预计` | 综合完成率 |
| F12 | 1-6月小计 | `SUM(m202601:m202606)` | 上半年累计 |
| F13 | 全年合计 | `SUM(m202601:m202612)` | 全年累计 |
| F14 | 确收度 | `确收合同额 / 销售合同额` | 同比分析用 |
| F15 | 比重 | `单类合同额 / 总合同额` | 结构分析 |

### 7.2 汇总 Sheet 行 18-19 说明文本模板

```
row18: "{递延/新签}合同截止{year}年{month}月实际比预计完成{减少/增加}{abs(diff):.0f}万元。"
```

### 7.3 预算趋势分析公式

| 编号 | 公式 | 说明 |
|---|---|---|
| T01 | 本年正常交付: `disappear_2026 in (None, "", "0") AND rebuild_perf in (None, "", "0")` | 正常履约 |
| T02 | 异常中: `disappear_2026 not in (None, "", "0")` | 有消失金额 |
| T03 | 上年结转: `rev_prior > 0` | 有前期已确收 |
| T04 | 校验: `期初数量 = Σ(各状态数量)` | 恒等校验 |

---

## 8. 数据模型

### 8.1 表清单

```sql
-- 宽表数据
CREATE TABLE IF NOT EXISTS ra_sheet_row (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,              -- YYYYMM
    sheet TEXT NOT NULL,              -- Sheet 名称
    row_index INTEGER NOT NULL,       -- 行序号
    contract_no TEXT,                 -- 索引列：合同编号
    category TEXT,                    -- 索引列：分类（递延/新签）
    archive_month TEXT,               -- 索引列：归档月份
    perf_id TEXT,                     -- 索引列：履约ID
    data TEXT NOT NULL,               -- JSON：完整行数据
    UNIQUE(period, sheet, row_index)
);
CREATE INDEX IF NOT EXISTS idx_ra_sheet ON ra_sheet_row(period, sheet);
CREATE INDEX IF NOT EXISTS idx_ra_contract ON ra_sheet_row(contract_no);
CREATE INDEX IF NOT EXISTS idx_ra_category ON ra_sheet_row(category);
CREATE INDEX IF NOT EXISTS idx_ra_archive ON ra_sheet_row(archive_month);

-- Sheet 元数据
CREATE TABLE IF NOT EXISTS ra_sheet_meta (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    sheet TEXT NOT NULL,
    columns TEXT NOT NULL,            -- JSON 数组：列名列表
    row_count INTEGER DEFAULT 0,
    UNIQUE(period, sheet)
);

-- 账期登记
CREATE TABLE IF NOT EXISTS ra_period (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    source_path TEXT,
    generated_at TEXT,
    row_counts TEXT,                  -- JSON: {sheet: count}
    extra TEXT,                       -- JSON: Engine 计算结果缓存
    UNIQUE(period)
);

-- 双口径快照
CREATE TABLE IF NOT EXISTS ra_caliber (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    caliber TEXT NOT NULL,            -- locked / dynamic
    total REAL NOT NULL,
    by_group TEXT,                    -- JSON: {新签: x, 递延: y}
    by_month TEXT,                    -- JSON: {202601: x, ...}
    created_at TEXT,
    UNIQUE(period, caliber)
);

-- 预算趋势分析行
CREATE TABLE IF NOT EXISTS ra_trend_row (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    row_index INTEGER NOT NULL,       -- 4-19
    category_group TEXT,              -- 递延 / 新签
    status TEXT,                      -- 状态描述
    init_count INTEGER,
    init_amount_wan REAL,
    normal_count INTEGER,
    normal_amount_wan REAL,
    exception_count INTEGER,
    exception_amount_wan REAL,
    disappear_count INTEGER,
    disappear_amount_wan REAL,
    future_count INTEGER,
    future_amount_wan REAL,
    check_count INTEGER,
    check_amount REAL,
    UNIQUE(period, row_index)
);
CREATE INDEX IF NOT EXISTS idx_ra_trend_period ON ra_trend_row(period);

-- 预算趋势分析单元格（R19 等特殊单元格）
CREATE TABLE IF NOT EXISTS ra_trend_cell (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    row_index INTEGER NOT NULL,
    col_index INTEGER NOT NULL,
    value TEXT,
    UNIQUE(period, row_index, col_index)
);
```

### 8.2 索引策略

- 宽表：period + sheet 联合索引（查询主路径）
- 合同/分类/归档月份：单列索引（筛选）
- 趋势行：period 索引

---

## 9. 接口契约

### 9.1 RevenueAnalysisEngine

```python
class RevenueAnalysisEngine(BaseEngine):
    """确收分析引擎。"""

    def __init__(self, db_path: Optional[Path] = None): ...
    def check_sources(self, period: str) -> dict: ...
    def sources_available(self, period: str) -> bool: ...
    def import_source(self, period: str, excel_path: Optional[Path] = None) -> dict: ...
    def compute(self, period: str) -> dict: ...
    def compute_budget_trend(self, period: str) -> list[dict]: ...
    def compute_dual_caliber(self, period: str) -> dict: ...
    def load(self, period: str) -> dict: ...
    def persist(self, period: str, data: dict, overwrite: bool = True) -> dict: ...
    def has_data(self, period: str) -> bool: ...
```

### 9.2 RevenueAnalysisService

```python
class RevenueAnalysisService(BaseService):
    """确收分析服务层。"""
    module_name: str = "revenue_analysis"

    def __init__(self, db_path: Optional[Path] = None): ...
    def generate(self, period: str, mode: str = "auto") -> dict: ...
    def import_source(self, period: str, excel_path: Optional[Path] = None) -> dict: ...
    def summary(self, period: str) -> dict: ...
    def caliber(self, period: str) -> dict: ...
    def trend(self, period: str) -> list[dict]: ...
    def sources_available(self, period: str) -> bool: ...
    def list_periods(self) -> list[str]: ...
```

### 9.3 RevenueAnalysisExporter

```python
class RevenueAnalysisExporter:
    """确收分析 Excel 导出器。"""

    def __init__(self, db_path: Optional[Path] = None): ...
    def export(self, period: str, out_path: Optional[Path] = None) -> Path: ...
```

### 9.4 RevenueAnalysisImporter

```python
class RevenueAnalysisImporter:
    """统一确收分析导入器：xlsx → ra_sheet_row 宽表。"""

    def __init__(self, db_path: Optional[Path] = None): ...
    def import_budget_exec(self, excel_path: Path, period: str) -> dict: ...
    def import_plan_draft(self, excel_path: Path, period: str) -> dict: ...
    def import_summary(self, excel_path: Path, period: str) -> dict: ...
    def import_all(self, excel_path: Path, period: str) -> dict: ...
```

### 9.5 RevenueAnalysisValidator

```python
class RevenueAnalysisValidator:
    """确收分析数据导入有效性/合法性校验器。"""

    def validate_row(self, sheet: str, row: dict, row_index: int) -> list[dict]: ...
    def validate_batch(self, sheet: str, rows: list[dict], period: str) -> dict: ...
    def persist_validation_results(self, period: str, results: dict) -> int: ...
    def list_pending(self, period: str) -> list[dict]: ...
```

### 9.6 CLI

```bash
bdms revenue-analysis import 202609 --source ./202609报表.xlsx
bdms revenue-analysis generate 202609 --mode auto
bdms revenue-analysis export 202609 --out ./output/确认收入分析_202609.xlsx
bdms revenue-analysis caliber 202609
bdms revenue-analysis trend 202609
```

### 9.7 Web API（预留）

| 方法/路径 | 作用 |
|---|---|
| `POST /api/revenue-analysis/upload` | 上传报表，启动异步 job |
| `GET /api/revenue-analysis/progress/{job_id}` | 轮询进度 |
| `GET /api/revenue-analysis/periods` | 账期列表 |
| `GET /api/revenue-analysis/overview?period=` | 双口径汇总 |
| `GET /api/revenue-analysis/trend?period=` | 预算趋势分析 |
| `GET /api/revenue-analysis/export?period=` | 导出 Excel |

---

## 10. Excel 导出样式规范

### 10.1 字体

| 用途 | 字体 | 大小 | 样式 | 颜色 |
|---|---|---|---|---|
| 表头 | 微软雅黑 | 10pt | bold | 白色 (FFFFFFFF) |
| 子表头 | 微软雅黑 | 10pt | bold | 黑色 |
| 数据 | 微软雅黑 | 10pt | normal | 黑色 |
| 小计/合计 | 微软雅黑 | 10pt | bold | 黑色 |

### 10.2 填充色

| 用途 | 前景色 | 背景色 |
|---|---|---|
| 主表头 | FF4472C4（蓝） | solid |
| 子表头/小计 | FFD9E1F2（浅蓝） | solid |
| 数据行 | 无 | 无 |

### 10.3 对齐

| 类型 | 水平 | 垂直 |
|---|---|---|
| 期间列 | center | center |
| 文本列 | left | center |
| 金额列 | right | center |
| 完成率列 | right | center |

### 10.4 边框

所有数据单元格：四边薄线，颜色 FFD9D9D9（浅灰）。

### 10.5 数值格式

| 类型 | 格式代码 |
|---|---|
| 金额 | `#,##0.00` |
| 完成率 | `0.0000` |
| 整数 | `#,##0` |
| 万元金额 | `#,##0.00` |

### 10.6 列宽

| Sheet | 列宽策略 |
|---|---|
| 汇总 | 固定：A=10, B=14, C-K=14/10 交替 |
| 预算执行表 | 自动（采样前 200 行，最大 40） |
| 计划确收底稿 | 自动（采样前 200 行，最大 40） |
| 其他 | 自动（采样前 200 行，最大 40） |

### 10.7 冻结窗格

| Sheet | 冻结位置 |
|---|---|
| 汇总 | B4（冻结前 3 行 + A 列） |
| 预算执行表 | D4（冻结前 3 行 + A-C 列） |
| 计划确收底稿 | D4 |
| 其他 | A2（冻结表头） |

### 10.8 行高

- 表头行：20pt（自动换行）

---

## 11. 错误处理

| 情况 | 行为 |
|---|---|
| 缺 Sheet / 格式错 | job error，保留上版 |
| E1/E2/E3 恒等式不符 | 记差异行入校验报告，不静默 |
| 日期不可解析 | MISSING_DATE 入风险清单 |
| 金额列缺失 | 报错，不推算 |
| 计算列匹配失败 | 留空，标记人工补填 |
| 双口径差异异常 | 记录差异，不阻断 |

---

## 12. 测试策略

### 12.1 单元测试

| 测试项 | 覆盖 |
|---|---|
| importer | 10 Sheet 导入、行数、列名 |
| validator | 12 条校验规则 |
| engine.compute | 10 Sheet 结构、恒等式 |
| trend_builder | 19 行公式、202606 基线值 |
| caliber_builder | 双口径、202609 锚点 |
| trend_columns | 5 列生成、统计位去重 |

### 12.2 黄金基准测试

| 锚点 | 202606 基线 | 202609 实测 |
|---|---|---|
| 预算执行表行数 | 8,988 | 10,477 |
| 计划确收底稿行数 | 36,400 | 38,052 |
| 汇总行数 | 31 | 31 |
| 预算趋势分析行数 | 19 | 19 |
| 递延期初数量 | 1437 | — |
| 新签期初数量 | 638 | — |
| 锁定 2026 | — | 138,420,136.78 |
| 动态 2026 | — | 171,048,611.81 |

### 12.3 幂等测试

- 同输入 3 次，全部数字逐分相等
- 缓存读写一致

### 12.4 回归测试

- 不破坏现有 367 passed
- 新增测试数 ≥ 新增分支数

---

## 13. 风险与限制

| 风险/限制 | 影响 | 缓解 |
|---|---|---|
| 202609 无独立 Q 列 | 新签 R12-R14/R16 口径需推算 | ✅ 已确认：Q = `I − J`（202606 实测 Q=L−M 8985 行 0 不匹配） |
| 202609 无图例 sheet | BV 映射需 Python 直查 | ✅ 已用配置常量（语义一致） |
| 202609 无「预估交付完成日期（周报）」 | BU 日期判断用 O 列替代 | ✅ 已标注口径差异 |
| BQ/BU 留空行 | 需人工补填 | 本版仅留空，不造假 |
| 202606 微观计数差异（2078 vs 2075） | ✅ 已复现解释（见 §5.5） | 合同消失 5 行归入 I 列 + 之前年度已确收转入 2 行 |
| ONES 实时数据 | Part B 未接入 | 后续立项 |

---

## 14. 复用资产清单

| 资产 | 来源 | 复用方式 | 价值 |
|---|---|---|---|
| 确收引擎 | `modules/revenue/engine.py` | 保留，接入 Base | ⭐⭐⭐⭐⭐ |
| 确收服务 | `modules/revenue/service.py` | 保留，接入 BaseService | ⭐⭐⭐⭐⭐ |
| 确收导出 | `modules/revenue/exporter.py` | 保留，接入 BaseExporter | ⭐⭐⭐⭐⭐ |
| 确收导入 | `modules/revenue/importer.py` | 直接复用 | ⭐⭐⭐⭐⭐ |
| 确收统计构建器 | `modules/revenue/stats_builders.py` | 保留，融入 engine | ⭐⭐⭐⭐⭐ |
| 汇总引擎 | `modules/revenue/summary_engine.py` | 保留并扩展 | ⭐⭐⭐⭐⭐ |
| 周数据导入 | `modules/revenue/weekly_importer.py` | 重构为 integration | ⭐⭐⭐⭐ |
| 双口径引擎 | `modules/revenue_forecast/engine.py` | 保留，扩展 | ⭐⭐⭐⭐⭐ |
| 计算列生成 | `modules/revenue_forecast/trend_columns.py` | 新增 | ⭐⭐⭐⭐⭐ |
| Base 层 | `modules/base.py` | 保留并扩展 | ⭐⭐⭐⭐⭐ |
| Core 层 | `core/db.py` / `core/paths.py` | 保留并加固 | ⭐⭐⭐⭐⭐ |
| L2 Office-011 | `L2-infra/components/office-generation/` | Excel 样式模板 | ⭐⭐⭐⭐ |
| L2 Persistence-006 | `L2-infra/components/persistence/` | SQLite + Repository | ⭐⭐⭐⭐ |

---

## 15. 变更历史

- 2026-11-09: v1.0 Detail r1 — 初始版本：整合 202606 基线 10 Sheet + v2.1 既有设计 + 双口径 + 计算列，形成完整详细设计

---

## Part II — v1.1 增量（原编号保留，冲突处以 v1.1 为准）

## 0. 版本记录

| 版本 | 日期 | 变更说明 |
|---|---|---|
| v1.0 Detail r1 | 2026-11-09 | 初始版本：10 Sheet + 双口径 + 计算列 |
| v1.1 | 2026-11-12 | 固化 Rex 8 项逻辑确认（自动归因、分桶、继承、消失、同比、台账、预测）；补齐 93 列权威映射；新增归因/分桶引擎设计 |

> v1.1 是对 v1.0 的**增量覆盖**：v1.0 §1–§15 内容继续有效，本文件只追加/修订被 Rex 确认过的部分。两者冲突处以 v1.1 为准。

---

## 1. v1.1 增量总览

| # | 主题 | Rex 结论（2026-11-11） | v1.1 落点 |
|---|---|---|---|
| Q1 | 偏差状态/原因判定 | 按给定规则**初步自动归因**；无法确认/未明确规则 → **留空 + 系统提示人工校验** | §2 归因引擎 |
| Q2 | 新履约项趋势分桶 | 上期优先 + 7 桶预定义规则自动划分；无法确认留空提示人工 | §3 分桶引擎 |
| Q3 | 跨期继承 | = 按履约 ID 继承上期桶 + 人工改判；月报/上期表每期必需，缺失 fail-closed | §4 |
| Q4 | AR/AS 消失口径 | 财报原始负数，保留即可；AK 按确收预算截至当期核算（摊销致 AK≠\|AR\|）；新签消失按底稿 N 备注预警人工核实 | §5 |
| Q5 | Y25 同比 | 取自「月度汇总记录」（SUMIFS 实证） | §6 |
| Q6 | 台账断档 | 系统保持连续，每期生成后自动补快照 | §7 |
| Q7 | 跨期重述 | 每期重算（对应报表汇总 row2–17）；台账按快照保留不覆盖历史 | §7 |
| Q8 | 预测边界 | 可建独立预测模型；汇总分析=自动化《汇总》+产线分析+同比；年度目标独立功能人工填写 | §8 |

**核心设计原则（Rex 原话转译）**：自动归因/分桶只做**规则可判定部分**；规则覆盖不到或语义模糊的**一律留空**，由系统在导出/Web 界面**提示人工校验**——禁止猜值、禁止硬摊。

---

## 2. Q1 偏差状态/原因自动归因引擎

### 2.1 触发条件（唯一写入门槛）

```
对《预算执行表》每行，仅当以下任一成立时才填写 BK(64)/BL(65)：
  同行「AK 202601-06滞后未完成」> 0
  或同行「AI 202601-06确收」< 0
其余行 BK/BL 一律为空。
```

> 列名随报告月份逐月变更：2026.09 起为「202601-09确收」「202601-09滞后未完成」。实现上列名由账期参数驱动，不写死。
>
> ⚠️ **列键以 §15.1 投影为准**：规范键 `AF(滞后未完成)←源列 AK`、`AD(确收)←源列 AI`；行号 **BK=63 / BL=64**（原文「64/65」为笔误）。

### 2.2 状态（BK「偏差-状态/趋势」）判定

| 状态值 | 自动判定规则 | 未覆盖时 |
|---|---|---|
| 正常确收 | （Rex 未给规则 → 留空） | 人工 |
| 预计确收 | （Rex 未给规则 → 留空） | 人工 |
| 提前确收 | （Rex 未给规则 → 留空） | 人工 |
| 差异确收（当年可消除） | （Rex 未给规则 → 留空） | 人工 |
| 差异确收（当年不可消除） | （Rex 未给规则 → 留空） | 人工 |
| 差异确收（当年可消除，整体未滞后） | （Rex 未给规则 → 留空） | 人工 |
| **差异确收（异常项目）** | **`BF 履约项统计状态（周报）` = "3：交付异常"** | — |

### 2.3 原因（BL「偏差-原因类别」）判定

| 原因类别 | 自动判定规则 | 未覆盖时 |
|---|---|---|
| 交付原因-延期 | （Rex 未给规则 → 留空） | 人工 |
| 客户原因-延期 | （Rex 未给规则 → 留空） | 人工 |
| **客户原因-终止** | **`AT 消失备注` = "合同终止"** | — |
| 客户原因-变更履约项 | （Rex 未给规则 → 留空） | 人工 |
| 产品原因-延期 | （Rex 未给规则 → 留空） | 人工 |
| 综合原因-考核扣款 | （Rex 未给规则 → 留空） | 人工 |
| 综合原因-结算差异 | （Rex 未给规则 → 留空） | 人工 |
| **综合原因-项目异常** | **`BF 履约项统计状态（周报）` = "3：交付异常"** | — |
| 综合原因-贸易业务 | （Rex 未给规则 → 留空） | 人工 |
| 综合原因-核算差异 | （Rex 未给规则 → 留空） | 人工 |
| 综合原因-分项金额调整 | （Rex 未给规则 → 留空） | 人工 |

> **归因规则来源（Rex 2026-11-30 复核）**：上表仅 3 条规则为 owner 明确
> （差异确收（异常项目）/ 客户原因-终止 / 综合原因-项目异常，源自
> `LOGIC-CONFIRMATION-REVENUE-ANALYSIS-20261111.md` Q1「Rex 实现逻辑说明」），
> 其余 11 项按 owner 原话「未明确规则的可以留空并由系统提示人工校验」——
> **不自动产出、不猜值**；§15.4 规则误覆盖按 2026-11-24 D4 拍板处理
> （规则照跑 + `manual_review` 进人工核实清单，`context._audit` 留双方取值）。

### 2.4 202606 实测特征矩阵（归因引擎的辅助提示数据）

触发行实测分组（作为人工校验时的**上下文提示**展示，不自动填写）：

> ⚠️ 本矩阵为早期快照（仅 `AK>0` 子集，105 行）；**完整 109 行（12 组）见 §15.3**，触发口径见 §15.2。

| BK 状态 | BL 原因 | 行数 | AK 滞后合计(元) | 特征（AT/BF/BU） |
|---|---|---|---|---|
| 差异确收（当年可消除） | 交付原因-延期 | 47 | 554,152.16 | AT 全空；BF∈{1正常交付26, #N/A 11, 4正常验收5, 2应交未交3, 5应验未验2}；BU=本年度正常可确收 |
| 差异确收（当年不可消除） | 客户原因-终止 | 25 | 370,335.64 | AT=合同终止 6；BF∈{#N/A 14, 1正常交付8, 4正常验收3}；BU=合同消失 14 / 本年度 11 |
| 差异确收（当年不可消除） | 综合原因-分项金额调整 | 9 | 67,953.98 | AT 全空；BF 全 #N/A；BU=本年度 7 / 之前年度 2 |
| 差异确收（当年不可消除） | 客户原因-延期 | 6 | 283,666.60 | AT 全空；BF∈{7正常服务3, 1正常交付3}；BU=本年度 |
| 差异确收（当年不可消除） | 交付原因-延期 | 5 | 297,037.32 | AT 全空；BF 分散；BU=本年度 |
| 差异确收（当年不可消除） | 综合原因-考核扣款 | 4 | 137,337.07 | AT=合同终止 2；BF 全 #N/A；BU=合同消失 4 |
| 差异确收（异常项目） | 客户原因-延期 | 4 | 61,066.74 | AT 全空；**BF=2：应交未交 4**；BU=已下单但无法交付 4 |
| 差异确收（当年可消除） | 综合原因-分项金额调整 | 2 | 16,038.45 | BF 分散；BU=本年度 |
| 差异确收（当年可消除，整体未滞后） | 综合原因-分项金额调整 | 2 | 833.10 | BF 全 #N/A；BU=本年度 |
| 差异确收（当年不可消除） | 综合原因-结算差异 | 1 | 1,610.00 | AT 全空；AR/AS=−1,610 |

> 202606 实测仅出现 4 种状态 × 7 种原因组合（106 行）。Rex 清单中未出现的组合（如 综合原因-贸易业务）**不设自动规则，留空人工**。

### 2.5 归因引擎行为

1. 遍历触发行 → 应用 §2.2/§2.3 两条硬规则（AT=合同终止 → 客户原因-终止；BF=3：交付异常 → 状态异常项目 + 原因项目异常）
2. 命中 → 自动填写；未命中 → **留空**
3. 汇总「待人工校验清单」：触发行中 BK/BL 为空者，附上下文（合同/履约/AK/AI/AT/BF/BU/BQ/AR/AS）供人工判断
4. 校验：BK 非空 ⇔ BL 非空（成对填写）；违反入校验报告

---

## 3. Q2 预算填报/预算趋势分桶引擎

### 3.1 总体原则

```
1. 所有记录都应有值（不允许空桶）
2. 列「预算填报 BQ」优先按上一个月度报告赋值
3. 上期为空 → 按 7 桶预定义规则自动判定
4. 规则无法判定 → 留空 + 系统提示人工校验
```

### 3.2 预算填报（BQ）分桶规则（上期为空时）

| 桶 | 自动判定规则 |
|---|---|
| **已归档但未下单** | OA 合同台账「合同下单（y/n）」为空或「否」 **且** ONES 履约义务工作项按「销售合同编号」**无法匹配** |
| **已下单但无法交付** | OA 合同台账「合同下单（y/n）」=「是」 **且** ONES 履约义务工作项按「销售合同编号」**无法匹配** |
| **已交付但无法确收** | ONES 履约义务工作项按「销售合同编号」**可以匹配** **且** `BF 履约项统计状态（周报）` = "3：交付异常" |
| **本年度正常可确收** | `计划开始时间` / `计划结束时间` / `计划完成时间` 任一在本年度 |
| **未来可确收** | `计划开始时间` / `计划完成时间` 在本年度（不含）之后 |
| **之前年度已确收** | `计划结束时间` / `计划完成时间` 在本年度（不含）之前 |
| **合同消失** | `AT 消失备注` = "合同终止" |

### 3.3 预算趋势（BU）分桶规则（上期为空时）

| 桶 | 自动判定规则 |
|---|---|
| **已归档但未下单** | 同 §3.2「已归档但未下单」 |
| **已下单但无法交付** | 同 §3.2「已下单但无法交付」 |
| **已交付但无法确收** | 同 §3.2「已交付但无法确收」 |
| **本年度正常可确收** | `预算-预估交付完成日期（周报）BX` 在本年度 |
| **未来可确收** | `预算-预估交付完成日期（周报）BX` 在本年度（不含）之后 |
| **之前年度已确收** | `预算-预估交付完成日期（周报）BX` 在本年度（不含）之前；规则自动产出 + **needs_review=1（须人工审核）**（Rex 2026-11-30 补规则） |
| **合同消失** | `AT 消失备注` = "合同终止" |

### 3.4 分桶优先级（重叠时）

```
合同消失 > 已归档但未下单 > 已下单但无法交付 > 已交付但无法确收 > 未来可确收 > 之前年度已确收 > 本年度正常可确收
```

### 3.5 数据源依赖

| 信号 | 来源 | 现成能力 |
|---|---|---|
| OA 合同下单（y/n） | OA 合同台账（销售） | ✅ `bdms.modules.integration.connectors.oa_connector.OaConnector`（`_map_status` 归一化） |
| ONES 履约义务按销售合同编号匹配 | ONES 履约义务工作项 | ✅ `bdms.modules.integration.connectors.ones_connector.OnesConnector`（`normalize` 输出 `销售合同编号/BI履约ID`） |
| BF 履约项统计状态（周报） | 202606 预算执行表 BF 列（VLOOKUP 自「签约」） | ✅ 报表内嵌 |
| 预算-预估交付完成日期 BX | 202606 预算执行表 BX 列 | ✅ 报表内嵌 |

> **fail-closed 原则**：任一信号源缺失 → 该行分桶留空 + 提示人工校验；**禁止**用其他列推断。

### 3.6 信号装载与落库契约（2026-11-27 补齐）

**背景**：§3.5 声明 OA/ONES 信号「现成」，但实现侧存在三处缺口（实证于 2026-11-27）：

| 缺口 | 现象 |
|---|---|
| `apply_bucket_rules` 硬编码 `judge_bucket("BU", ...)` | **BQ（预算填报）列从未落库** → `ra_bucket.budget_fill` 恒空、API `budget_fill_dist` 恒报「(空)」 |
| `compute()` 调 `apply_bucket_rules(period)` 不传 `oa_ordered`/`ones_matched` | ②③④ 桶永远 fail-closed，`missing_signals` 恒含两键 |
| 无信号装载器 | OA/ONES 数据源与预算执行表之间没有取数桥梁 |

**装载契约**（新增 `load_bucket_signals`，fail-closed）：

```python
def load_bucket_signals(self, period: str) -> dict:
    # 按「合同编号（B 列）」装载 OA/ONES 信号；源缺失 → {"available": False}
    # 返回 {available, oa_ordered:{cid:bool}, ones_matched:{cid:bool},
    #       sources:{oa, ones}, missing_sources:[...], coverage:{...}}
```

- **OA 源**：`oa_contracts` 表（`htbh`=合同编号、`合同下单（y/n）`）。
  实测 2026-11-27：11177 行，`是` 8408 / 空 2404 / `否` 365；按 `htbh` 去重。
- **ONES 源**：`~/.openclaw/data/ones_exports/{month}周报-签约项目统计.csv`
  （回退不带月份前缀的同类文件），按 `销售合同编号` 去重；命中预算表 B 列即 `matched=True`。
  实测 2026-11-27：唯一合同号 2929，与 202606 预算表 B 列交集 1883/1937（97%）。
- **匹配口径**：按合同编号精确匹配（不做模糊/前后缀推断）；同一合同号多行取首个非空值。
- **fail-closed**：OA 或 ONES 任一不可用 → `available=False`，规则引擎整批跳过 ②③④ 并计入
  `missing_signals`；**不得**因单源缺失而用另一源推断。
- **性能**：装载器一次性构建两个字典（O(n)），禁止逐行查库。

**落库契约**（修正）：

- `apply_bucket_rules` 增加 `column: str = "BU"` 参数，`save_bucket_entry` 按列写
  `budget_trend`（BU）或 `budget_fill`（BQ）；同一次生成对 BU/BQ 各跑一遍。
- BQ 继承按 §3.1「优先按上一个月度报告赋值」：`inherit_previous_buckets` 扩展为按履约ID
  继承上期 `budget_fill`，上期无值再进规则（优先级与 BU 一致：人工改判 > 跨期继承 > 规则）。
- `bucket_source` / `budget_fill_source` **按列分开记录**来源
  （`inherit:<prev>` / `rule:<rule>` / `manual`），供审计。
  实证缺陷（2026-11-27）：双列接入前 `bucket_source` 语义即 **BU（`budget_trend`）
  的来源**；切片6 让 BQ 复用同一列后，`compute()` 的落库顺序为
  BU 继承 → BQ 继承 → BU 规则 → BQ 规则，**后写者覆盖先写者**，BU 溯源丢失
  （实测 P1 行最终只剩 `rule:plan_after_year`，`rule:plan_in_year` 被抹掉）。
  修法：新增 `budget_fill_source` 承载 BQ 溯源，BQ 写入**不得**触碰
  `bucket_source`；`save_bucket_entry` 按传入的 `trend`/`fill` 分别写对应来源列。

**验收锚点**：`ra_bucket.budget_fill` 非空率 > 0（当前恒空，缺陷）；真实源 202606 生成后
BQ 分布与设计 §3.2 七桶一致。

---

## 4. Q3 跨期继承与外部报表依赖

### 4.1 继承逻辑（Rex 确认：是）

```
BU(预算趋势) = 按「履约 ID」继承上期差异表对应桶 + 本期人工改判
```

- 202606 实证：8058/8062 行逐行继承上期 202605，4 行人工改判（例：XSZS2605180322 上期「本年度正常可确收」→ 本期「已下单但无法交付」）
- **继承优先级高于重算**：上期有值 → 继承；上期无值 → §3 分桶引擎
- 人工改判覆盖后，本期值成为下一期继承源

### 4.2 外部报表依赖（Rex 确认：必需 + fail-closed）

| 依赖 | 用途 | 缺失时 |
|---|---|---|
| 《交付月报-YYYYMMDD》 | BF/BG/BW/BX 的 VLOOKUP 源（[2]签约） | **报错，不伪造** |
| 《上期差异表》 | BU 继承源（[3]预算执行表!J:BU） | **报错，不伪造** |
| 《销售合同信息查询台账》 | BO 下单标志源（[1]梆梆_销售合同台账） | **报错，不伪造** |

> 与 PRD v1.1 红线一致：Part B 无数据必须显式 `not_configured`，禁止伪造。

**A3（Rex 2026-11-30）——报告生成依赖当月交付月报**：确收偏差分析报告
逻辑上依赖当月交付月报，**先编制交付月报、再完成确收偏差分析报告**。
`RevenueAnalysisService.generate()/generate_with_job()` 入口 fail-closed：
`report_month` 无 `delivery_report` 记录 → `ImportError_`（「交付月报未编制」），
不推断、不伪造；`check_sources()` 新增 `has_delivery_report` /
`delivery_report_generated_at` 字段，`sources_available()` 纳入该依赖。
引擎 `compute()` 为纯计算层，不设此门禁（可被 `_ensure_snapshots` 等内部路径复用）。

**A3-HTTP（2026-12-01 补）**：`GET /api/revenue-analysis/sources/{period}` 除布尔 `available` 外，必须回传 `check_sources()` 的依赖明细——`has_budget`/`has_draft`/`has_delivery_report`/`delivery_report_generated_at`，供前端精确提示「先编制交付月报」，禁止前端只凭 `available=false` 猜测卡点；字段为只读事实，缺失即 `false`/`null`，不伪造。

---

## 5. Q4 消失金额口径

### 5.1 定义（Rex 确认）

| 列 | 定义 |
|---|---|
| `AR 2026消失金额` | 因合同终止等原因，**原计划 2026 年可确收金额**的负数 |
| `AS 2026年及以后消失金额` | 因合同终止等原因，**原计划 2026 年 + 2026 年（不含）之后可确收金额**的负数 |

> 两列为**财报原始数值，保留即可**（不做任何加工/摊销）。

### 5.2 AK 与 |AR| 不等的解释

```
AK（滞后未完成） = 按确收预算（U~AF）截至当期（202606）未完成的确收金额
  行600~602 按 AI（负数确收金额）核算 → 涉及确收摊销 → AK ≠ |AR|
```
> 这些列均为财报原始数据，保留即可，不做平账。

### 5.3 新签消失处理（Rex 确认）

```
XSZS2512301176（−859.75/−45.25）→ 参考《计划确收底稿》N 列备注信息
  为「汇率差引起的合同终止」→ 此处应预警 + 请人工核实
```

**实现**：
1. 新签消失行（分类=新签 且 AR/AS≠0）→ 系统**预警清单**
2. 预警上下文 = 底稿 N 列备注（若含「汇率」等关键词则显著标注）
3. 该金额**不进《履约汇总记录》**（与 202606 黄金一致：新签消失=0）

> ⚠️ 实证口径以 §15.5 为准：2 行合计 AR=-859.75 / AS=-905.00（原文「−859.75/−45.25」为逐列末行值，非合计）。

---

## 6. Q5 同比区数据来源

### 6.1 来源（Rex 确认 + 实证）

```
Y25 同比区（汇总分析 V6:AD6）取自《月度汇总记录》去年同期（202506 等）
```

**202606 实证公式**：

| 单元格 | 公式 | 口径 |
|---|---|---|
| V6 销售合同额 | `=SUMIFS(月度汇总记录!C:C, 月度汇总记录!A:A,"202506")` | Y25 同期新签合同额 |
| W6 确收合同额 | `=SUMIFS(月度汇总记录!E:E, 月度汇总记录!A:A,"202506")` | Y25 同期新签-实际确收 |
| X6 确收度 | `=W6/V6` | |
| Y6 比重 | `=W6/(W6+W7)` | |
| Z6 预计确收合同额 | `=SUMIFS(月度汇总记录!D:D, 月度汇总记录!A:A,"202506")` | Y25 同期新签-预计确收 |
| AA6 预计确收度 | `=Z6/V6` | |
| AB6 销售同比 | `=P6/V6-1` | Y26 当期 / Y25 − 1 |
| AC6 确收同比 | `=Q6/W6-1` | |
| AD6 确收度变化 | `=R6-X6` | |

> 月度新签同比区（AG6:AP19）同理，`AH=月度汇总记录!C` 按合同期间取数；AN/AO/AP 为同比公式。

### 6.2 对系统的要求

- 系统必须有**跨年度历史台账**（月度汇总记录含 202503~202512）才能算同比
- 2025 数据从历史台账取，不依赖外部文件

---

## 7. Q6/Q7 月度台账时序快照

### 7.1 连续性（Q6，Rex 确认）

```
系统应保持连续：每次生成报告后，自动在系统中补充快照信息
（人工统计报告也是这个制作逻辑）
```

**实现**：
- `generate` 完成后自动 upsert 当期快照到台账表
- 快照 = 当期计算出的 月度汇总记录 + 履约汇总记录
- 缺月不静默：若上一统计期非连续（非上月），写警告日志 + Web 提示

### 7.2 跨期重述（Q7，Rex 确认）

```
1. 历史合同金额每期重算（重述）→ 对应每月报表汇总表 row2~17
2. 台账按快照保存、不覆盖历史（持续保留）
3. 重述触发条件 = 按当前人工报表方式即可（每期生成即重算当前期）
```

**202606 实证**（row15 vs row3）：合同期间 202601 的新签额，统计期 202605 = 648.140122 → 统计期 202606 = 648.049622；D/E 两期未变。

**实现**：
- 台账表 `(统计期间, 合同期间)` 唯一，每期 upsert
- 历史统计期的行**不回写**（快照不可变）
- 重述只影响**当期**写入的行

### 7.3 台账快照权威口径（Rex 2026-11-12 明确，Q-20261112-01/02）

```
1. 「月度汇总记录」= 各期人工月报的历史快照，以对应月份人工月报数据为准
2. 每月财报数据一旦确定即不再变更；台账行不从当期明细重算、不回写
3. 历史快照中的部分明细，截至当月可能已发生变更——快照值与当期明细对不上属正常，非 bug
4. 当月明细由 Rex 在本轮任务完成后统一提供并录入，系统不依据残缺明细推断
```

**对系统的硬约束**：

- 台账（`月度汇总记录` / `履约汇总记录`）历史行**直接从对应期人工月报 sheet 原样导入**落库，
  **禁止**用当期预算执行表/底稿明细重算后覆盖。
- 仅**当期**（无历史月报的最新统计期）由 `generate` 计算并写入快照。
- 前期 P0 侦察中「按 U 列 >0 重算实际值」与黄金快照出现的差异
  （如 202601 递延实际差 18.58 万、202602 新签实际差 38.28 万）**不是缺陷**，
  根因是误用了「明细重算」口径；正确口径是直接继承冻结快照。
- 「汇总」表 row2–17 仍按当期口径重述（§7.2 第 1 条），与台账冻结快照是两条独立链路，
  二者不要求逐格相等；差异由各自校验列解释，不静默。
- 底稿列结构同样以 202606 人工月报实测为准（45 列 A–AS），202609 为 52 列，两套并存。

---

## 8. Q8 年度目标维护与预测模型

### 8.1 预测边界（Rex 确认：可建独立预测模型）

```
1. 本期预测 = 双口径（锁定/动态）+ future 桶 + 实际达成 + 差距 + 风险清单
2. 可建立单独的预测模型
3. 《汇总分析》= 通过更自动化的公式完成《汇总》的统计 + 按所属产线分析 + 同比分析
```

### 8.2 年度目标维护（Rex 确认：独立功能人工填写）

```
年度目标（如 2026 = 23,000 万元）是年度经营计划/绩效考核制定的目标，
作为单独功能人工填写，不写死代码。
```

**实现**：
- 新增 `md_reference` / `settings` 表字段：`annual_target(year, amount)`
- Web 页面：目标录入/编辑（人工）
- 导出：汇总分析 C21（年度目标）/ F21 / AI21（右侧同比区）读取该值

### 8.3 预测模型实现契约（2026-11-27 补齐，P7）

**模块**：`src/bdms/modules/revenue_analysis/forecast_engine.py`（新建），
复用 `caliber_builder.CaliberBuilder`（双口径单一事实源）与 `ra_bucket`（分桶结果）。

**口径定义**（全部金额单位：万元；内部不提前舍入）：

| 组成 | 取数 | 说明 |
|---|---|---|
| **锁定口径** | `CaliberBuilder.build_locked` | 预算执行表 AB 按 A 分类求和 |
| **动态口径** | `CaliberBuilder.build_dynamic` | 底稿 AQ 按 C 权威分类（DUE/PIPE） |
| **future 桶** | `ra_bucket.budget_fill = 未来可确收` | 仅统计已落库桶，未落库不计 |
| **实际达成** | 汇总分析「合计实际」（A 块） | 本期累计实际确收 |
| **年度目标** | `ra_annual_target`（DB 优先）→ config 回退 | 人工维护，不写死 |
| **差距** | 目标 −（实际达成 + 锁定口径 + future 桶） | 负值=缺口 |

**风险清单**（fail-closed，只报证据不推断）：
1. `manual_review`：`ra_bucket` 中规则未命中（留空）的履约ID → 需人工定桶；
2. `missing_signals`：信号装载 `available=False` 或 coverage 不足的行；
3. `contract_disappear`：AT=合同终止的消失合同；
4. `caliber_gap`：动态口径与锁定口径差异超阈值（默认 ±1%）。

**接口**：
- 引擎：`forecast(self, period: str) -> dict`
- 服务：`forecast(self, period: str) -> dict`（fail-closed：无数据返回空结构）
- CLI：`bdms revenue-analysis forecast 202609`
- Web：`GET /revenue-analysis/forecast/{period}`

**复用判定（2026-11-27 盘点，AGENTS.md「未盘点不写自实现」）**：
仓库已有独立模块 `src/bdms/modules/revenue_forecast/`（v1.0 设计 + classifier/
report_parser/engine/repository/service/exporter + Web Phase 4 接线），
其输入管线为 ObligationRow（col2/col27/col32..40 物理列解析），
**不消费** `ra_caliber`/`ra_bucket`/`ra_annual_target`，也无 future 桶语义、
年度目标、风险清单。二者输入契约不同、不可直接复用；P7 按 §8.3 在
`revenue_analysis` 内新建 `forecast_engine.py`，仅复用其
`CaliberBuilder`（双口径单一事实源）。若后续要合并两模块，须单独立项并做
接口兼容评审，不在本切片范围内。

**单位红线**：`CaliberBuilder` 输出与 `ra_caliber` 快照均为**元**（202606 实证
locked=119,085,304.74 / dynamic=144,647,603.62），`ra_annual_target` 与
future 桶金额为**万元**。预测引擎对外输出统一**万元**，内部换算在
`forecast()` 边界一次性完成，禁止在聚合过程中混用单位。

**取数细化（避免自造规则）**：
- 实际达成 = `_build_summary_analysis` 的 A 块 r19「合计」实际列（col10，
  即 `actual_all[新签]+actual_all[递延]`，单位元→万元）；为免重复推导，
  预测引擎调用 `engine.compute(period)` 的汇总分析输出取该行，禁止另写聚合。
- future 桶金额 = `ra_bucket.budget_fill='未来可确收'` 的履约ID集合 ×
  预算执行表对应金额列（递延 L / 新签 Q_adj，与 `compute_budget_trend`
  金额路由同源），仅统计已落库行。

**验收锚点**：202606 真实源下锁定/动态口径与 P2 冻结值一致（回归零差异）；
future 桶金额 = 该桶履约ID 的对应金额合计；风险清单条数与 `apply_bucket_rules` 的
unresolved 计数自洽。

---

## 9. 预算执行表 93 列权威映射（202606）

> 202606 黄金表实测 93 列（A–CO）。**v1.0 §4.1 的 45 列映射以 202609 为准**；本节是 202606 完整映射，供导入层 202606 及以后版本统一。

| 列号 | 字母 | 表头 | 语义/来源 |
|---|---|---|---|
| 1 | A | 分类 | 递延/新签 |
| 2 | B | 合同编号 | 索引 |
| 3 | C | 合同编号（校准） | AV 唯一值拼接源 |
| 4 | D | 客户名称 | |
| 5 | E | 最终用户名称 | |
| 6 | F | 签约主体 | |
| 7 | G | 合同归档月份 | |
| 8 | H | 履约ID（预算） | |
| 9 | I | 履约明细(预算） | |
| 10 | J | 履约ID | 索引（BU/BQ/BF/BW 的 VLOOKUP 键） |
| 11 | K | 收入确认方法 | 时点法/时段法 |
| 12 | L | 单项履约义务金额 | 核心金额 |
| 13 | M | 截止20251231已确收金额 | ⚠️ 202609 全 0 |
| 14 | N | 2026年及以后计划确收 | ⚠️ 202609 全 0 |
| 15 | O | 年初-未立项&项目异常未计划确收 | ⚠️ 202609 全 0 |
| 16 | P | 截止20251231未确收金额 | = L − M |
| 17 | Q | 截止20251231未确收金额（调整） | 202609 = I−J 推算 |
| 18 | R | 计划开始时间 | 分桶用 |
| 19 | S | 计划结束时间 | 分桶用 |
| 20 | T | 计划完成时间 | 分桶用 |
| 21–32 | U–AF | 202601~202612 | 各月**计划**确收 |
| 33 | AG | 2026年预计 | = Σ(U:AF) |
| 34 | AH | 202601-06预计 | = Σ(U:Z) |
| 35 | AI | 202601-06确收 | = Σ(AL:AQ) |
| 36 | AJ | 202601-06提前完成 | |
| 37 | AK | 202601-06滞后未完成 | 差异透视取数列 |
| 38–43 | AL–AQ | 202601~202606 | 各月**实际**确收 |
| 44 | AR | 2026消失金额 | 财报原始负数 |
| 45 | AS | 2026年及以后消失金额 | 财报原始负数 |
| 46 | AT | 消失备注 | 分桶/归因用 |
| 47 | AU | 重拆履约，提前和滞后同增 | |
| 48 | AV | 合同数量统计唯一值 | `=C&BQ` |
| 49 | AW | 合同数量统计位 | `=IF(COUNTIF(AV$3:AV{r-1},AV{r})>0,"","统计")` |
| 50 | AX | 确收-财务是否交接（合同编号校验） | |
| 51 | AY | 确收-财务是否交接 | |
| 52 | AZ | 确收-财务反馈 | |
| 53 | BA | 是否正常摊销 | |
| 54 | BB | 是否统计确收？ | |
| 55 | BC | 项目经理 | |
| 56 | BD | PM-周报按合同 | |
| 57 | BE | 项目经理所属团队 | |
| 58 | BF | 履约项统计状态（周报） | `=VLOOKUP(J,[2]签约!$A:$BD,56)` |
| 59 | BG | 项目验收状态（周报） | `=VLOOKUP(C,[2]签约!$AQ:$BO,25)` |
| 60 | BH | 实际服务/授权开始日期（周报） | |
| 61 | BI | 实际服务/授权结束日期（周报） | |
| 62 | BJ | 偏差-备注说明（手工填写） | 人工 |
| 63 | BK | 偏差-状态/趋势 | 归因引擎输出 |
| 64 | BL | 偏差-原因类别 | 归因引擎输出 |
| 65 | BM | 签约金额（元） | |
| 66 | BN | 合同分类 | |
| 67 | BO | 是否完成下单流程 | `=VLOOKUP(C,[1]销售台账!$A:$P,16)` |
| 68 | BP | 关联合同（终止/补充） | |
| 69 | BQ | 预算填报 | `=VLOOKUP(J,[3]预算执行表!$J:$BQ,60)` |
| 70 | BR | 备注 | |
| 71 | BS | 预算填写说明 | |
| 72 | BT | 预算日期（已提交） | |
| 73 | BU | 预算趋势 | `=VLOOKUP(J,[3]预算执行表!$J:$BU,64)` |
| 74 | BV | 预算趋势类别 | `=VLOOKUP(BU,图例!L:M,2)` |
| 75 | BW | 预估交付完成日期（周报） | `=IF(LEN(VLOOKUP(J,[2]签约!$A:$AF,31))=0,"",…)` |
| 76 | BX | 预算-预估交付完成日期（周报） | `=IF(LEN(VLOOKUP(J,[2]签约!$A:$AF,32))=0,"",…)` |
| 77 | BY | 预算提交（校准） | |
| 78 | BZ | 异常项目合同编号 | |
| 79 | CA | 合同归档日期 | |
| 80 | CB | 状态 | |
| 81 | CC | 异常项目-类别 | |
| 82 | CD | 异常项目-处置方案 | |
| 83 | CE | 异常处置方案-影响 | |
| 84 | CF | 异常报备日期 | |
| 85 | CG | 预估异常处置完成日期 | |
| 86 | CH | 异常影响情况 | |
| 87 | CI | 交付中心反馈 | |
| 88 | CJ | 营销中心反馈 | |
| 89 | CK | 异常归档日期 | |
| 90 | CL | 交付说明（异常履约项统计类别） | |
| 91 | CM | 交付说明（履约项交付情况、合同交付条款） | |
| 92 | CN | 项目异常内容 | |
| 93 | CO | 所属产线（周报） | 产线展开取数列 |

> ⚠️ 202609 列名/列数与 202606 有差异（v1.0 §4.1 记录）；导入层用表头探测（`core.header_mapper`）映射，不硬编码列号。本节是 202606 基准参考。


---

## 10. 数据模型增量

### 10.1 新增表

```sql
-- 偏差归因结果（Q1）
CREATE TABLE IF NOT EXISTS ra_attribution (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,              -- YYYYMM
    perf_id TEXT NOT NULL,             -- 履约ID
    trigger_reason TEXT,               -- 触发条件命中说明
    status TEXT,                       -- BK 偏差-状态/趋势（自动判定或留空）
    reason TEXT,                       -- BL 偏差-原因类别（自动判定或留空）
    auto_filled INTEGER DEFAULT 0,     -- 1=自动 / 0=留空待人工
    context TEXT,                      -- JSON: 上下文特征（AT/BF/BU/BQ/AK/AI/AR/AS）
    created_at TEXT,
    UNIQUE(period, perf_id)
);

-- 分桶结果（Q2/Q3）
CREATE TABLE IF NOT EXISTS ra_bucket (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    perf_id TEXT NOT NULL,
    budget_fill TEXT,                  -- BQ 预算填报
    budget_trend TEXT,                 -- BU 预算趋势
    bucket_source TEXT,                -- BU(budget_trend) 来源: inherit/rule/manual
    budget_fill_source TEXT,           -- BQ(budget_fill) 来源: inherit/rule/manual
    matched_oa INTEGER DEFAULT 0,      -- OA 下单标志匹配
    matched_ones INTEGER DEFAULT 0,    -- ONES 履约匹配
    week_status TEXT,                  -- BF 履约项统计状态（周报）
    created_at TEXT,
    UNIQUE(period, perf_id)
);

-- 预警清单（Q4 新签消失等）
CREATE TABLE IF NOT EXISTS ra_alert (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    alert_type TEXT,                   -- new_sign_disappear / trend_unassigned / attribution_pending
    perf_id TEXT,
    contract_no TEXT,
    amount REAL,
    context TEXT,                      -- JSON: 备注/特征
    resolved INTEGER DEFAULT 0,
    created_at TEXT
);

-- 台账快照（Q6/Q7）
CREATE TABLE IF NOT EXISTS ra_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,              -- 统计期间 YYYYMM
    snapshot_type TEXT,                -- monthly / perf
    data TEXT NOT NULL,                -- JSON: 当期完整台账
    created_at TEXT,
    UNIQUE(period, snapshot_type)
);

-- 年度目标（Q8）
CREATE TABLE IF NOT EXISTS ra_annual_target (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    year INTEGER NOT NULL,
    amount_wan REAL NOT NULL,          -- 万元
    updated_at TEXT,
    UNIQUE(year)
);
```

### 10.2 既有表修订

- `ra_period.extra` 增加归因/分桶缓存键
- `ra_sheet_row` 增加索引：`(period, sheet, perf_id)`

---

## 11. 接口契约增量

### 11.1 新增引擎方法

```python
class RevenueAnalysisEngine(BaseEngine):
    def compute_attribution(self, period: str) -> dict:
        """Q1 偏差归因：触发条件 → 硬规则 → 留空清单"""
    def compute_buckets(self, period: str, prev_period: Optional[str] = None) -> dict:
        """Q2/Q3 分桶：继承上期 + 规则分桶 + 人工清单"""
    def compute_yoY(self, period: str) -> dict:
        """Q5 同比区：从月度汇总记录取去年同期"""
    def snapshot(self, period: str) -> dict:
        """Q6/Q7 台账快照：upsert 当期 + 连续性检查"""
    def alerts(self, period: str) -> list[dict]:
        """Q4 预警清单"""
```

### 11.2 新增服务方法

```python
class RevenueAnalysisService(BaseService):
    def attribution(self, period: str) -> dict: ...
    def buckets(self, period: str) -> dict: ...
    def alerts(self, period: str) -> list[dict]: ...
    def set_annual_target(self, year: int, amount_wan: float) -> dict: ...
    def get_annual_target(self, year: int) -> float: ...
```

### 11.3 CLI 增量

```bash
bdms revenue-analysis attribution 202609
bdms revenue-analysis buckets 202609 --prev 202608
bdms revenue-analysis alerts 202609
bdms revenue-analysis target set 2026 23000
bdms revenue-analysis target get 2026
```

---

## 12. 测试与验收增量

### 12.1 归因引擎测试

| 用例 | 期望 |
|---|---|
| 触发条件（AK>0 或 AI<0） | 正确识别 106 行（202606 黄金） |
| AT="合同终止" → 客户原因-终止 | 自动填写 |
| BF="3：交付异常" → 状态异常项目 + 原因项目异常 | 自动填写 |
| 其余触发行 → 留空 + 待人工清单 | 清单含上下文 |
| 非触发行 BK/BL 为空 | 恒真 |

### 12.2 分桶引擎测试

| 用例 | 期望 |
|---|---|
| 上期有值 → 继承 | 8058/8062 行继承 202605 |
| 上期为空 → OA/ONES/BF 规则 | 分桶正确 |
| 规则未覆盖 → 留空 + 提示 | 人工清单 |
| 信号源缺失 | fail-closed 报错 |

### 12.3 台账快照测试

| 用例 | 期望 |
|---|---|
| 连续账期生成 | 每期 upsert 快照，无缺月 |
| 缺月检测 | 写警告 + Web 提示 |
| 重跑幂等 | 行数/金额零变化 |

### 12.4 黄金锚点回归（202606）

| 锚点 | 值 |
|---|---|
| 触发行数 | **109**（§15.2 实证；106 为早期快照子集） |
| 自动归因行 | 依规则（AT=终止 6 行 + BF=异常 相关行） |
| 差异透视总计 | 170.58 万 |
| 重拆履约滞后 | 181.50 万 |
| Y25 同比 | V6=7292.814 / W6=2192.802 等 |
| 台账快照 | 202605/202606 两期逐格对齐 |

---

## 13. 风险与限制增量

| 风险 | 影响 | 缓解 |
|---|---|---|
| Q1 大部分状态/原因无判定规则 | 自动归因覆盖率低（仅 AT=终止、BF=异常 两条硬规则） | ✅ 设计上**允许留空 + 人工校验**，不猜值；上下文特征矩阵辅助人工 |
| OA 下单标志（BO）实测 8971/8985 为「是」 | 分桶「已归档但未下单」几乎不可触发 | ✅ 与 Rex 规则一致，不特殊处理；ONES 匹配是主要区分维度 |
| 跨期列名漂移（202601-06 → 202601-09） | 硬编码列名会断裂 | ✅ 列名由账期参数驱动 |
| 202609 与 202606 列结构差异 | 93 列映射以 202606 为准，202609 不同 | ✅ 表头探测映射，不硬编码列号 |
| 台账快照历史不可变 | 人工改判后历史行不回写 | ✅ 快照不可变 + 重述只影响当期 |

---

## 14. 变更历史

- 2026-11-09: v1.0 Detail r1 — 初始版本：10 Sheet + 双口径 + 计算列
- 2026-11-12: v1.1 增补 §7.3 — Rex 明确台账快照权威口径（历史月报冻结、不从明细重算、历史行原样导入、当期明细后补）；撤销「按 U>0 重算台账实际」的误用口径
- 2026-11-12: v1.1 — 固化 Rex 2026-11-11 确认的 8 项业务逻辑；新增归因/分桶/台账快照/年度目标设计；补齐 202606 93 列权威映射；实测特征矩阵（106 触发行）入文档
- 2026-11-30: v1.1 §16.9 Web 界面契约 — 真实 uvicorn+httpx 人工操作模拟 E2E（22 项断言）发现
  前后端字段错配：归因表 manual_review 埋于 context._audit（界面恒 0）、趋势/归因渲染字段名不符、
  A1 分桶无面板。修复：service 将 manual_review 提升行顶层字段（D4 清单消费方=Web/导出），
  前端四面板字段映射对齐后端实测字段 + 新增分桶面板（A1「之前年度已确收」/needs_review 可见）
- 2026-11-30: v1.1 A1/A2/A3/C4 定案回写 — A1 BU「之前年度已确收」补规则（BX<本年度 + needs_review=1）；
  A2 §2.3 注明归因规则仅 3 条 owner 明确、其余留空人工；A3 generate 入口交付月报 fail-closed 门禁 +
  check_sources/sources_available 依赖字段；C4 D1 15 格差额 needs_review 标记落盘；
  §15.4 误覆盖按 (a) 定案（规则照跑 + manual_review 审计留痕）
- 2026-11-18: v1.1 实证口径回写 §15 — 黄金表逐行点数：Q1 触发 106→**109**、列键投影（AF←AK / AD←AI / AR←AT）、规则1 覆盖缺口（自动 9 vs golden 25）、Q4 合计口径、BQ/BU/BV 投影关系、R9/R18/R19 锚点、202609 legacy 路由、全量回归实证（499 passed / 16 skipped / 2 deselected）

---

## 附录 A：黄金基准绝对路径

```
/Users/bangcle/Bangcle Workspace/01. Management/2026/2026团队报告/202606/2026年计划确收&实际确收对比表202601-06-0724 - 差异分析.xlsx
```

## 附录 B：逻辑确认单链接

```
LOGIC-CONFIRMATION-REVENUE-ANALYSIS-20261111.md
（本设计文档的口径附件，长期保留）
```

---

## 15. 实证口径回写（2026-11-18，黄金表逐行点数）

> 本节为 **v1.1 实证补充**，不改变前文设计意图，只修正经 202606 黄金表逐行点数后确认的**口径与数字**。
> 方法：`openpyxl` 流式读取 `预算执行表`（8985 数据行，排除 B=合计/无 E 的聚合行），落盘 `/tmp/gstats.json`。
> 证据等级：**实测**（非推算）。与既有表述冲突处，**以本节为准**并保留原文审计链。

### 15.1 列键投影（202606 → 规范字母）

engine 导入层按账期把 202606 源列投影为 202609 规范字母（`config.BUDGET_CANONICAL_FROM_202606`），engine/trend/caliber 取数零改动：

| 规范键 | 语义 | 202606 源列 | 黄金表实测表头 |
|---|---|---|---|
| `AF` | 滞后未完成 | `AK` | `202601-06滞后未完成` |
| `AD` | 确收 | `AI` | `202601-06确收` |
| `AR` | 消失备注 | `AT` | `消失备注` |
| `BF` | 履约项统计状态 | `BF` | `履约项统计状态（周报）` |
| `BK` / `BL` | 偏差状态/原因 | `BK` / `BL` | 列号 **63 / 64** |

> ⚠️ 原文 §2.1 写「BK(64)/BL(65)」为**笔误**，实测列号为 63/64（`openpyxl` 列号），已在上文加指针。

### 15.2 Q1 触发口径（106 → 109）

黄金表逐行点数（2026-11-18）：

| 口径 | 行数 |
|---|---|
| 仅 `AK>0`（滞后未完成） | 106 |
| 仅 `AI<0`（负确收） | 27 |
| 两者交集 | 24 |
| **`AK>0` ∪ `AI<0`（现行触发条件）** | **109** |

> 原文 §2.4/§12.4 的「106」= 仅 `AK>0` 子集，为早期快照口径。§2.1 触发条件「AK>0 或 AI<0」在并集下得 **109**，与 `test_q1_trigger_count` 断言一致。

### 15.3 Q1 完整矩阵（109 行，12 组）

触发行按 golden `BK × BL` 分组（AK 合计，元）：

| 行数 | BK | BL | AK 合计 |
|---|---|---|---|
| 47 | 差异确收（当年可消除） | 交付原因-延期 | 554,152.16 |
| 25 | 差异确收（当年不可消除） | 客户原因-终止 | 370,335.64 |
| 9 | 差异确收（当年不可消除） | 综合原因-分项金额调整 | 67,953.98 |
| 6 | 差异确收（当年不可消除） | 客户原因-延期 | 283,666.60 |
| 5 | 差异确收（当年不可消除） | 交付原因-延期 | 297,037.32 |
| 4 | 差异确收（当年不可消除） | 综合原因-考核扣款 | 137,337.07 |
| 4 | 差异确收（异常项目） | 客户原因-延期 | 61,066.74 |
| 3 | 差异确收（当年不可消除） | 综合原因-核算差异 | 0.00 |
| 2 | 差异确收（当年可消除） | 综合原因-分项金额调整 | 16,038.45 |
| 2 | 差异确收（当年可消除，整体未滞后） | 综合原因-分项金额调整 | 833.10 |
| 1 | 差异确收（当年不可消除） | 综合原因-结算差异 | 1,610.00 |
| 1 | 差异确收（异常项目） | 综合原因-项目异常 | 25,000.00 |
| **109** | | | **1,755,022.66** |

### 15.4 规则覆盖缺口（AT=合同终止 → BL=客户原因-终止）

| 口径 | 行数 |
|---|---|
| 触发行中 `AT=合同终止` | 9 |
| 9 行中 `BL=客户原因-终止`（golden 一致） | 6 |
| 9 行中 `BL` 为其他（考核扣款 2 / 结算差异 1） | 3 |
| golden 全表 `BL=客户原因-终止` | 25 |
| 25 行中 `AT` 空白 | 19 |

**结论（需 Rex 拍板）**：
- 自动规则 `AT=合同终止 → 客户原因-终止` 命中 **9 行**，其中 **6 行与 golden 完全一致**；另 3 行 golden 因其他原因（考核扣款/结算差异）判了不同原因。
- golden 另有 **19 行** `BL=客户原因-终止` 但 `AT` 空白 → 规则无法覆盖。
- → 自动覆盖率 **9/25 = 36%**；其余 **100 行**（含 25−6=19 行 golden 终止行）留空入人工清单。
- 当前实现（规则1）会**对 3 行产出与 golden 不同的 BL**（覆盖为「客户原因-终止」）。按 §2.5「规则可判定部分才自动」原则，**这 3 行属规则误覆盖**，需 Rex 定夺：
  - (a) 保持现状（规则优先，3 行偏差入审计）；
  - (b) 规则1 增加约束（仅当 `BL` 空白时才自动填，已填则不动）；
  - (c) 规则1 仅填 BK 不填 BL。

**定案（2026-11-24 D4 拍板 + 2026-11-30 owner 复核）**：按 (a) 执行——规则照跑，
规则结论不被源表人工值改写；规则候选值与源表人工值不一致的行标记 `manual_review`
进人工核实清单（不覆盖、不静默），`context._audit` 留存 `rule_value`/`human_value`
双方取值供审计。实测冲突 3 行（考核扣款 2 / 结算差异 1），`auto_filled=9`/`pending=100` 不变。

### 15.5 Q4 新签消失口径

202606 黄金 `分类=新签` 且 `AR/AS≠0`：

| 合同编号 | AR（元） | AS（元） | AT |
|---|---|---|---|
| XSZS2512301176 | −859.75 | −859.75 | 合同终止 |
| XSZS2512301176 | 0.00 | −45.25 | 合同终止 |
| **合计** | **−859.75** | **−905.00** | |

> 原文 §5.3「−859.75/−45.25」为**逐列末行值**，非合计；正确合计见上表。2 行合计 −1,764.75 元（AR+AS）。

### 15.6 BQ/BU/BV 投影关系（202606）

黄金表实测分布（8985 行）：

| 列 | 分布 |
|---|---|
| `BQ 预算填报` | 无空白（8985 全有值） |
| `BU 预算趋势` | 本年度正常可确收 6381 / 未来可确收 2142 / 已下单但无法交付 386 / 合同消失 53 / 已归档但未下单 13 / 已交付但无法确收 7 / 之前年度已确收 3 |
| `BV 预算趋势类别` | 本年正常交付 6381 / 未来交付 2142 / 异常中 409 / 合同消失 53 |

> `BV` 仅 4 类，是 `BU` 的**类别归并**（「已下单但无法交付」+「已归档但未下单」+「已交付但无法确收」→ 异常中）。BQ/BV **未证实可互推**，实现不得写死；`BU→BV` 映射以 `图例!L:M` 为准（golden 公式 `=VLOOKUP(BU,图例!L:M,2)`）。

### 15.7 趋势锚点（R9/R18/R19）

| 锚点 | 计算值 | golden | 差异原因 |
|---|---|---|---|
| R9 期初计数 | **4** | 6 | R9 为 golden 历史缓存（C3=6 硬编码）；源表当前（AW=统计 且 BQ=之前年度已确收）为 4 → 保留计算值 + `routing_audit` 标注（§7.3 不硬编码） |
| R18 共计金额 | 19,122.569346 万 | 11916.985699 | 差额恰为 R9 已知快照差异 3.972372 万（审计闭环） |
| R18 期初计数 | 2073 | 2075 | golden 2075 − R9 差异 2 |
| R19 金额口径率 | **0.607421038** | F17/D17 | ✅ 一致 |
| R19 数量口径率 | **0.8009404389** | — | 审计值（不与 golden 混淆） |

### 15.8 202609 legacy 路由（§5.5）

- `compute_budget_trend` 对非 202606 账期恢复 202609 legacy 路由：`AV` 为空的行保守归桶（123 行 AV=None）；1 行 AV=合同消失随主合同号归桶，无主行则递延 R9、新签 R15 并审计。
- 修复后 R18 `init_count`=2463、R19 数量口径率=0.5951903807615231。
- 202606 走 golden COUNTIFS/SUMIFS 路径。

### 15.9 测试实证（2026-11-18 全量回归）

| 块 | 结果 |
|---|---|
| contract_management + project_management | 117 passed (10.18s) |
| forecast_core + calibration + e2e_v21 | 96 passed (54.56s) |
| dashboard_v21 + settings + profit_management | 63 passed (4.80s) |
| forecast_repository + delivery_report + web_api_v2 + dashboard | 59 passed, 16 skipped, 1 deselected (6.73s) |
| integration 等 11 文件 | 101 passed (115.61s) |
| revenue_analysis_p0_import_unit | 7 passed (280.57s) |
| revenue_analysis_service | 7 passed (222.65s) |
| revenue_analysis_p1_pivot / p3 / p2 专项 | 10 / 13 / 26 passed |
| **合计** | **499 passed, 16 skipped, 2 deselected = 517**（`--collect-only` 515/517 一致） |

> 落盘日志：`/tmp/p2_reg_c1..c7.log`；每块 < 6min，规避 stale 误杀（见 `AGENTS.md` FB-20261118-01）。

---

## 16. P6 增量：图例重建 / 概览 / 导出收尾（2026-11-28）

### 16.1 事实核查（动手前实测，修正计划前提）

| 计划文本声称 | 实测结论 |
|---|---|
| `_build_legend` 硬编码 PM 名册 | 属实：`engine.py` 内置 `PM_ROWS` 34 行 + 本地 `DEV_STATUSES`/`DEV_REASONS`/`LAG_REASONS` |
| 「图例重建唯一数据源 = md_reference」 | **前提偏差**：canonical 库 `md_reference` 仅 11 类交付月报字典（`project_manager` 33 / `sales_team` 18 / `assessment_rule` 20 / …），**不含** RA 专属枚举（偏差状态/原因、滞后验收、预算执行进度、团队、产线） |
| `_build_summary` R20–R28 履约维度缺口 | **已实现且与 golden 一致**（ledger_perf 冻结优先，缺失走明细降级），非缺口 |
| exporter 10 Sheet 单位/样式缺口 | **已实现**（Sheet 顺序、`#,##0.00`、`0.0000`、微软雅黑、布局收尾齐备），非缺口 |
| service 无 `overview()` | 属实，F9 真实缺口 |
| 长任务进度点 25/55/75/95/100 | 现状 read=`20→85`、generate=`20→40→75`、export=`5→95`，**不符** |
| 无 P6 专项测试 | 属实 |

### 16.2 数据源裁决（F8）

| 图例段 | 唯一事实源 | 依据 |
|---|---|---|
| PM 名册（A/B/C 列） | `md_reference.data_type='project_manager'`（`enabled=1`，按 `sort_order`）+ 合成哨兵行 `("*","全部","全部")` | 实测 33 行可**逐格复现** golden PM 段（`dept`/`person_status` 在 `extra` JSON） |
| 偏差状态 / 原因 / 滞后验收 | `config.RA_LEGEND_DEV_STATUS` / `RA_LEGEND_DEV_REASON` / `RA_LEGEND_LAG_REASON` | 不在 `md_reference`；集中到 config 单一真源，禁止 engine 内留副本 |
| 预算执行进度 / 类别（L/M） | `config.RA_LEGEND_PROGRESS`（与 `TREND_STATUS`/`TREND_CATEGORY_MAP` 同源） | BU→BV 映射必须与趋势引擎同源，禁止另立映射（§15.6 红线） |
| 团队 / 产线（N/O） | `config.RA_TEAM_VALUES` / `RA_PRODUCT_LINES` | 产线字典与 pivot 产线聚合同源 |

**规则**：`_build_legend` 只做组装；engine 内不得保留任何名册/枚举副本。
**降级口径（2026-11-28 修正，实测后定稿）**：`md_reference.project_manager` 为空 →
回退 `config.RA_LEGEND_PM_SEED`（内容与 golden 逐格一致的 33 人种子），
并由 `_pm_roster()` 返回 `source ∈ {"md_reference","config_seed"}` 供审计。
不采用「硬失败」：空库下 ~40 个既有 RA 用例会全量回归失败，且种子内容与
md_reference 播种值逐格相同（实测 0 差异）。这是**可审计降级**而非静默伪造——
生产库（已播种 33 行，updated_at=2026-11-02）恒走 md_reference 分支。

### 16.3 结构契约（golden 202606 实测）

`out` = 1 表头行 + 34 数据行（33 PM + `*`），列宽 16。各字典段行位：

| 列 | 段 | 项数 | golden body 非空 |
|---|---|---|---|
| E(4) | 偏差-状态/趋势 | 7 | 7 |
| F(5)/G(6) | 偏差-原因类别/说明 | 11 | 11 / 3（仅 3 条有说明） |
| I(8)/J(9) | 滞后验收原因/处置 | 5 | 5 / 5 |
| L(11)/M(12) | 预算执行进度/类别 | 7 | 7 / 7 |
| N(14) | 团队 | 5 | 5 |
| O(15) | 产线 | 10 | 10 |

### 16.4 F9 概览契约（新增）

`RevenueAnalysisService.overview(period)` →

```
{period, unit:"万元",
 summary:{locked,dynamic,difference}, caliber:{...},
 buckets:{...}|{available:false,reason},
 forecast:{...}|{available:false,reason},
 alerts:[...], alerts_count:int, attribution:{...},
 has_ledger_snapshot:bool, perf_block:{...}}
```

- **fail-closed**：`summary`（双口径）缺失 → `ValueError`（HTTP 400），不伪造。
- 增量模块（buckets/forecast/attribution）不可用 → `available:false` + `reason`，不阻断概览。
- 路由 `GET /api/revenue-analysis/overview/{period}`；CLI `revenue-analysis overview <period>`。

### 16.5 A11 进度点契约

| 路径 | 序列（终态恒 100） |
|---|---|
| `generate_with_job` read | 25 → 95 → 100 |
| `generate_with_job` auto/regenerate | 25 → 55 → 75 → 95 → 100 |
| `export_with_job` | 25 → 95 → 100 |

### 16.6 A12 依赖契约

P6 不新增第三方依赖：`engine/service/exporter/forecast_engine` 仅用标准库 + `bdms` 内部模块 + 既有 `openpyxl`。由 P6 测试静态扫描 import 把关。

### 16.7 验收增量

- **A10**：`_build_legend()` PM 段 33 行与 golden 逐格一致；各枚举列项数与 §16.3 表一致（差 ≤2）。
- **A11**：真实 uvicorn HTTP 端到端；job 终态 `progress==100`；单测断言 `_progress` 精确序列。
- **A12**：无数据 fail-closed（overview/summary → 400）；import 扫描零新增第三方依赖。

### 16.8 参考

DESIGN-DETAIL-REVENUE-ANALYSIS-v1.1 §7（10 Sheet 契约）、§9.3（样式规范）、§15.4/§15.6（规则覆盖与 BQ/BU/BV 投影）；IMPLEMENTATION-PLAN-REVENUE-ANALYSIS-v1.1 §P6。
工程实践参照：OpenClaw `AGENTS.md`「禁止跳过设计直接写代码」「规则必须转为机器门禁，而非靠自觉」「禁止硬编码枚举（BU→BV 必须以图例 VLOOKUP 为准）」。

### 16.9 Web 界面契约（前端字段映射，2026-11-30 定案）

> 来源：真实 uvicorn + httpx 人工操作模拟 E2E 发现前后端字段错配，
> 逐面板实测后端返回字段后定案。**单一事实源在后端**，前端只做字段映射渲染，禁止前端自造口径。

| 面板 | 后端字段（service/API 实测） | 前端渲染字段（修订） |
|---|---|---|
| 双口径汇总 | `locked.total`/`dynamic.total`/`difference` | 同左（已正确） |
| 预算趋势 19 行 | `row_index`/`category_group`/`status`/`note`/`init_amount_wan`（=合计，期初+正常+异常+未来+消失守恒）/`normal_amount_wan`/`exception_amount_wan`/`future_amount_wan`/`disappear_amount_wan`/`needs_review` | 分类=`category_group`、标签=`status`(+note)、合计=`init_amount_wan`；`needs_review=1` 行渲染 ⚠️ 人工审核徽标 |
| 偏差归因 | 行：`perf_id`/`status`/`reason`/`auto_filled`/`context._audit.manual_review`；汇总：`triggered`/`auto_filled`/`pending` | 状态=`status`、原因=`reason`、来源=`auto_filled`；**`manual_review` 由 service 提升为行顶层字段**（D4 拍板「标记进人工核实清单」的清单消费方 = Web/导出，顶层字段为必要契约）；冲突行渲染 ⚠️ 规则/人工冲突 |
| Q4 预警 | `perf_id`/`alert_type`/`amount`/`contract_no`/`resolved`/`context.note` | 说明=`context.note`（无则 `amount`），类型=`alert_type` |
| 分桶分布（新增面板） | `buckets.total`/`needs_review`/`budget_trend_dist`（含「之前年度已确收」）/`budget_fill_dist` | 渲染各桶计数 + needs_review 计数；「之前年度已确收」桶标注须人工审核（A1） |

**验收**：真实 uvicorn + httpx 逐面板断言渲染字段非空、冲突行/需人工审核标记可见（§16.7 A11 扩展）。

**模板渲染安全约束（2026-11-30 真浏览器 E2E 发现）**：
共享 macro `stat_card(value=...)` 内部以 `{{ value }}` 输出并启用 Jinja autoescape——
**禁止**把 `<span id=...>` 等 HTML 作为 `value` 传入（会被转义成文本，
DOM 无该元素 → `getElementById().textContent=` 对 null 赋值抛错，被 try/catch 吞掉，
导致汇总卡空白 + 归因 render 不执行；API 仍 200，仅真浏览器可现）。
需要 JS 回填的 KPI 卡：在模板内**字面书写** `<div class="stat-card">…<span id="…">`，
不得经 macro 形参传 HTML（也不得对共享 macro 关闭转义，以免影响纯文本调用方的 XSS 防护）。
验收：真浏览器断言 `document.getElementById('ra-stat-locked')` 存在且汇总/归因渲染非空。

**前端金额单位映射（2026-11-30 真浏览器 E2E 发现，财务红线）**：
后端字段单位不一致，前端禁止用单个 fmt 函数混用——
- `summary.locked/dynamic/difference.total` 与 `ra_caliber` 快照为**元** → 界面须 `/10000` 显示万元（202606 锁定 119,085,304.74 元 = 11,908.53 万元）；
- 趋势行 `*_amount_wan`、future 桶金额字段名已含 `_wan`，**本就是万元**，直接渲染、不得再除（golden R7=7190.00 万元，再除成 0.72 即错）。
验收：真浏览器断言锁定卡显示「11,908.53 万」量级（非「119,085,304.74 万」），趋势 R7 仍为 7190.00 万量级。
