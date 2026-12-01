# DESIGN-DETAIL-IMPORTER-MERGE-v1.0 — 确收导入器合并（宽表单一摄取 + 语义表投影回填）

> 状态: DRAFT（待 owner 审核，设计未审不建设）
> 日期: 2026-12-01
> 关联: DESIGN-DETAIL-REVENUE-ANALYSIS-v1.1（宽表 rr_sheet_row）/ DESIGN-DETAIL-INTEGRATION-v2.1

## 1. 问题陈述（重复建设）

同一份源 xlsx「预算执行表 / 计划确收底稿」存在**两套独立解析实现**：

| 实现 | 位置 | 输出 | 消费端 |
|---|---|---|---|
| 旧 `AdaptiveImporter` | `modules/revenue/importer.py` | `data/revenue.db` 语义表（budget_exec / plan_draft） | dashboard 引擎（3 处）、确收页 `/api/revenue/*`、summary_engine、stats_builders、engine |
| 新 `RevenueAnalysisImporter` | `modules/revenue_analysis/importer.py` | `data/bdms.db` 宽表 `rr_sheet_row`（A–CO 原始列 + 规范投影） | 确收分析 P1–P7 |

两套都做「表头探测 + 行解析 + 数值转换」，映射口径漂移风险、双倍维护成本。

## 2. 业界调研（AGENTS.md 要求覆盖 4 类来源）

- **AI Agent 官方/社区**：GitHub Copilot 技能集 `sql-server-table-reconciliation`（数据对账：PK+列级比对、分块比对策略）→ 本项目投影验收采用**行号对齐 + 逐列断言**，量级 9k 行直接全量比对不切片。
- **GitHub 开源 ETL**：`DECTEN0/csv-postgres-etl`（staging 表 + bulk load + 日志）→ staging 宽表作为**唯一原始摄取层**，下游消费端不直连源文件。
- **业界通用 ETL 实践**（etl-tools.com 数据去重/导入指南）：**不在目标表直接做转换，先落 staging**；生产表只接收 staging 投递；重复导入用 staging 幂等覆盖。
- **Clawhub/本地能力注册表**：`capability_registry --query importer / ETL` 均未命中 → 无既有可复用能力，本次为新建。

**采纳结论**：新宽表 `rr_sheet_row` 即 staging 层；语义表 `budget_exec`/`plan_draft` 是目标表。二者之间的桥 = 投影器（宽表 → 语义表），取代旧 `AdaptiveImporter` 的解析逻辑（退役），但**语义表与全部旧消费端原样保留**。

## 3. 数据血缘（取证 2026-12-01）

| 事实 | 数值 | 来源 |
|---|---|---|
| 宽表 202606「预算执行表」行数 | 8985 | bdms.db rr_sheet_row |
| 旧表 budget_exec 行数 | 8985 | revenue.db |
| 宽表 202606「计划确收底稿」行数 | 36397 | bdms.db rr_sheet_row |
| 旧表 plan_draft 行数 | 36397 | revenue.db |
| 宽表 data 键 | A–CO 原始列字母（202606 93 列）/ 规范投影 | rr_sheet_row.data JSON |
| 现役 revenue.db 数据来源 | **非 AdaptiveImporter**，是临时脚本 `tmp/import_202609_budget.py`（硬编码列号）灌入 | 实证 |

## 4. 可行性验证（黄金对账，2026-12-01）

宽表 202606「预算执行表」→ budget_exec schema 投影，8985 行 × 55 字段逐列比对：

- **49/55 字段零 mismatch（100% 匹配）**
- 6 个差异字段结论：
  - `a202610/11/12`：旧表 schema 无此列全 NULL → **虚警，投影不写**（与旧一致）
  - `comparison_source`：旧库全 NULL（脚本漏灌）→ **投影补 `period`，优于旧值**
  - `forecast_category`：旧值 = `合同号-类别` 复合标签，源列=宽表 BQ（预算填报），**抽样 5/5 验证** `fc == f"{B}-{BQ}"`
  - `unrev_prior`：旧库全 NULL（202609 无源列），宽表 P 列有 2634 行有值 → **投影补全，优于旧值**
- plan_draft 行数全等（36397），映射列见 §6 表

**结论：投影可做到 ≥ 现役库的完整度，且修复 2 个历史漏灌缺陷。**

## 5. 目标架构

```
源 xlsx ──> RevenueAnalysisImporter（唯一解析，宽表 rr_sheet_row）──> 下游分析 P1–P7
               │
               └─> 新增 RevenueSemanticProjector（宽表 → 语义投影）──> budget_exec / plan_draft（revenue.db）
                                                                         │
                                                                         └─> dashboard / /api/revenue/* / summary / stats（原样）
```

- **单一摄取**：任何导入只经 `revenue_analysis/importer.py`；旧 `revenue/importer.py` 解析逻辑退役（保留表结构建表函数）。
- **投影器只读宽表、只写语义表**；投影是纯函数（宽表行 → 语义行），无源文件依赖。
- **幂等**：投影按 `period` 覆盖写（DELETE period + INSERT），与现役 importer 的 delete+insert 语义一致。

## 6. 投影映射表（字母 → budget_exec / plan_draft 字段）

### 6.1 预算执行表（宽表 202606 字母 → budget_exec 列）

| budget_exec 列 | 宽表键 | 备注 |
|---|---|---|
| category / contract_no / sign_subject / archive_month / perf_id_budget / perf_detail_budget / perf_id / rev_method | A / B / C / D / E / F / G / H | 规范字母直接对应（BUDGET_COLUMNS_202606 已验证 91/93） |
| perf_amount / rev_prior / rev_future / no_plan | I / J / K / L | 同上 |
| plan_start / plan_end / plan_done | M / N / O | 同上 |
| m202601–m202612 | P–AA | 12 个月计划 |
| year_est / h1_plan / h1_actual / h1_ahead / h1_behind | AB / AC / AD / AE / AF | h1_* 202606 布局 = 01-06，202609 = 01-09（见 §7 差异） |
| a202601–a202609 | AG–AO | 9 个月实际（202606 布局 AL-AQ 为 01-06 实际） |
| contract_no_cal | C_calib（BUDGET_EXTRA C 键） | 202606 校准合同号 |
| customer / end_user | customer / end_user（EXTRA D/E） | 规范键被占用 → 语义键 |
| unrev_prior | P | 202606 源列「截止未确收金额」 |
| unrev_adj | Q_adj（EXTRA Q 键） | 调整列 |
| disappear_2026 / disappear_future / disappear_note / rebuild_perf | AR / AS / AT / AU（202606 规范位） | |
| forecast_category | **派生**：`f"{B}-{BQ}"`（B=合同编号，BQ=预算填报） | 5/5 验证 |
| comparison_source | period 常量 | 补全旧漏灌 |

> 注：202606 与 202609 布局字母差异（AC/AI、AD/AJ…）由 `config.py` 的 `BUDGET_COLUMNS_202606` / `BUDGET_COLUMNS` 双表驱动；投影器必须按**已探测 layout** 选映射，禁止混用。

### 6.2 计划确收底稿（DRAFT_COLUMNS A–AZ → plan_draft 列）

| plan_draft 列 | 宽表键 | 备注 |
|---|---|---|
| note / init_est_date / est_date / contract_no / archive_month / contract_no2 / prod_seq / perf_id / budget_perf_id / dept | A / B / C / D / E / F / G / H / I / J | DRAFT_COLUMNS 202609 规范位 |
| contract_name / customer / end_user / contract_note / ops_note / tax_rate / sign_date / contract_start / contract_end / service_months | K / L / M / N / O / P / Q / R / S / T | |
| contract_type / version_type / gift / prod_category / prod_name / perf_detail / std_prod_name / rev_subject / tax_subject / price_basis | U / V / W / X / Y / Z / AA / AB / AC / AD | |
| accept_type / accept_term / payment_term / rev_method / no_exec_reason / qty_unit / qty | AE / AF / AG / AH / AI / AJ / AK | |
| contract_amount / confirm_amount / perf_amount / plan_perf_amount / rev_before_2025 / rev_2026_future / plan_disappear / disappear_reason | AL / AM / AN / AO / AP / AQ / AR / AS | |
| comparison_source | period 常量 | 补全 |

> DRAFT_COLUMNS_202606（45 列布局）与 DRAFT_COLUMNS（52 列）同样双表驱动；`_detect_layout` 已按表头命中率选择。

## 7. 布局差异与边界（红线）

- **月份口径**：202606 布局 h1_* 与 a2026* 覆盖 01–06；202609 覆盖 01–09（`PLAN_MONTHS` 12 个月不变，`ACTUAL_MONTHS` 9 个月）。**投影必须按 layout 决定实际列集合**，旧表 schema 固定 12/12/9 列，越界置 NULL（与现役一致）。
- **不碰**：`report_month` 的 `delivery_report/202606`、`md_reference`、宽表本身、所有分析表。
- **不动旧消费端**：dashboard/确收页/summary/stats 代码零改动；语义表 schema 零改动。
- **禁猜值**：任何字母→字段映射若不在 config 双表内，投影器 fail-closed 报错，禁止静默置空。

## 8. 落地范围

1. 新增 `src/bdms/modules/revenue/projector.py`（`RevenueSemanticProjector`：`project_budget(period)` / `project_draft(period)` / `project_all(period)`）
2. `revenue/importer.py`：`AdaptiveImporter.import_budget_exec/import_plan_draft` 改为**委托投影器**（或标记 deprecated 并在 revenue/service 导入路径切到投影器）——二选一，待 owner 定
3. 测试：`tests/test_revenue_projector.py`（黄金对账：宽表→语义表逐列断言 8985×55 + 36397×46；含 `forecast_category` 拼接、`comparison_source` 补全、a202610-12 置 NULL）
4. 文档：本设计合并进 OPERATIONS/DESIGN 索引（README 资产表）

## 9. 验收标准（先定标）

- [ ] 投影器在 **tmp 库**跑通（BDMS_DB 指向 tmp，不污染 canonical）
- [ ] 黄金对账测试全绿：8985×55 预算 + 36397×46 底稿，0 mismatch（除 §4 虚警列）
- [ ] 现有 `tests/test_revenue.py` / `test_dashboard.py` / `test_revenue_analysis_*.py` 全绿（消费端零破坏）
- [ ] `pytest` 全量回归无新增失败
- [ ] 8100 页确收分析 + 驾驶舱 KPI 手工抽查一致（Web 验收，禁 TestClient）

## 10. 风险与回滚

- 投影器写 `revenue.db` 前**备份**（`data/revenue.db.backup-pre-merge-<ts>`）
- 回滚：还原备份 + 恢复 importer 原逻辑（本次不改旧解析代码本体，只加投影路径，回滚=切换开关）
- 并行会话共享 index 风险：全程隔离提交（`safe_commit.py --paths`）

## 附：证据索引（2026-12-01 取证）

- 宽表行数/键：`bdms.db rr_sheet_row`（8985 / 36397，data A–CO）
- 旧表行数/非空画像：`revenue.db`（§3 表）
- 黄金对账：49/55 零 mismatch；forecast_category 5/5；P 列 2634 行
- 旧 importer 映射：`revenue/importer.py` BUDGET_FIELDS/PLAN_FIELDS/NUMERIC_FIELDS
- config 双表：`revenue_analysis/config.py` BUDGET_COLUMNS(_202606)/DRAFT_COLUMNS(_202606)/BUDGET_EXTRA_FROM_202606

---

## 11. 变更落点修正（v1.1，2026-12-01 建设期实测）

> 初版（§1）基于「bdms 内 AdaptiveImporter 是重复实现」的假设设计委托。建设期全链路实证推翻该假设，落点必须修正：

### 11.1 真实重复链路（v1.1 裁定）

| 事实 | 证据 |
|---|---|
| bdms 内 `AdaptiveImporter`/`UnifiedRevenueImporter` 是**死代码** | 全仓 grep：除 `__init__.py` 导出外零调用（含测试） |
| 真实导入链路 = Web/CLI → `RevenueService` → `RevenueEngineAdapter.import_source` | `service.py:135` / `engine.py:75` / `api.py:530` |
| 该链路解析 = 外部组件 `revenue-recognition/v1/importer.py`（4 函数直灌语义表） | `engine.py:1-40` sys.path 注入 `parents[5]/revenue-recognition/src` |
| 重复解析 = 外部 v1（语义表） vs `revenue_analysis/importer.py`（宽表） | 同源 xlsx 两套实现 |

**结论**：合并落点改为 `RevenueEngineAdapter.import_source`，旧 v1 链路保留为**显式后备**（backend=fallback_legacy，绝不静默回退）。bdms 内死代码 AdaptiveImporter 不并入（无调用者，删除属独立清理项，不在本任务）。

### 11.2 合并链路（v1.1 实施）

```
xlsx → RevenueAnalysisImporter（rr_sheet_row 宽表，单一解析；import_budget_exec/import_plan_draft/import_ledgers）
     → RevenueSemanticProjector（投影 4 语义表：budget_exec/plan_draft/monthly_summary/performance_summary）
     → revenue.db（旧消费端 dashboard//api/revenue/*/summary_engine 零改动）
```

### 11.3 v1.1 新增决策

1. **台账两表投影**（月度汇总记录/履约汇总记录）：纯位置映射（键 `'0'..'10'` / `'0'..'5'`），行判定**内容驱动**（A 列规范化为数字 YYYYMM 期间），不依赖物理 row_index（两种宽表布局 row_index 语义不同：canonical 含标题行、重摄取重编）。
2. **adj_plan/adj_actual 公式列口径中性**：源 xlsx 这两列是公式（`J==D+F-H`）；现役 v1 importer 不带 data_only 读到公式串→恒 NULL；宽表 data_only 读到缓存 0。**合并复刻现役 NULL**（行为零变更）；0 为 Excel 真值，口径修正单独报 owner 拍板。
3. **schema 自愈**：`_ensure_table` + `_ensure_columns` 缺列即 `ALTER TABLE ADD COLUMN`（幂等）。生产 plan_draft 47 列（无 comparison_source）、旧 budget_exec 仅 a202601-a202606——投影 INSERT 前自动补列，新旧库行为一致。
4. **init_db 移入 fallback**：合并链路不初始化 v1 schema，只有回退才 init（避免污染语义库表结构）。
5. `import_source(month, excel_path, wide_db_path=None)`：wide_db_path 供测试注入 tmp 库，生产默认 canonical bdms.db。

### 11.4 v1.1 验收证据（实测）

- 端到端（源 xlsx → 重摄取宽表 → 投影）：4 表行数 8985/36397/264/125，对生产库行列集合差 0、cell mismatch 0
- 旧 schema 库自愈：生产 revenue.db 副本投影后 plan_draft 47→48 列，4 表 parity
- `tests/test_revenue_projector.py` 9 passed；`tests/test_revenue_engine_merge.py` 2 passed（真实 xlsx 全链路）
- 消费端 `test_revenue.py`+`test_dashboard.py` 零破坏（22 passed 汇总）
- fail-closed 红线：映射缺字段即 KeyError 阻断，禁静默置空

### 11.5 待 owner 拍板（v1.1 遗留）

- [x] adj_plan/adj_actual 口径：owner 2026-12-01 拍板与 Excel 一致，投影公式缓存值（见 §12）
- [x] bdms 内死代码 AdaptiveImporter/UnifiedRevenueImporter 已独立清理（见 §12）

---

## 12. owner 决策落地（v1.2，2026-12-01 17:48）

1. **adj_plan/adj_actual 口径 = 与 Excel 一致**：投影器使用宽表摄取阶段 `openpyxl(data_only=True)` 保存的公式缓存值，不再复刻旧 v1 importer 读公式串导致的 NULL。202606 实测 264 行均有缓存值，数值为 0 或 ±1e-12 浮点残差。
2. **清理死代码**：删除 bdms 内 `src/bdms/modules/revenue/importer.py`（`AdaptiveImporter` / `UnifiedRevenueImporter`），并移除 `src/bdms/modules/revenue/__init__.py` 导出。全仓引用核查：生产/测试代码零调用，仅历史文档与包导出引用；真实链路保持 `RevenueEngineAdapter.import_source` → 宽表摄取 → 投影器，外部 revenue-recognition v1 仅作显式后备。
