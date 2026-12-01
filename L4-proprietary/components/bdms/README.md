# BDMS — Bangcle 交付管理系统

> 组件路径：`L4-proprietary/components/bdms/`
> 架构文档：`docs/architecture/00-system-architecture.md` §L4
> 文档体系：`PRD-v2.1` / `DESIGN-OUTLINE-v2.1` / 7 份 `DESIGN-DETAIL-v2.1` / `OPERATIONS-v2.1` / `VERIFICATION-v2.1`

## 模块地图

| 模块 | 目录 | 说明 |
|---|---|---|
| 交付月报 | `src/bdms/modules/delivery_report/` | 交付月报生成（核心业务） |
| 确收管理 | `src/bdms/modules/revenue/` | 确收报表（既有） |
| **确收预算预测** | `src/bdms/modules/revenue_forecast/` | **v1.0 新增**：基于上一账期财报的实时/动态确认收入预估（Part A）+ ONES 动态占位（Part B） |
| 看板 | `src/bdms/modules/dashboard/` | 概览看板 |
| 基础数据 | `src/bdms/modules/master_data/` | 主数据维护 |
| 合同管理 | `src/bdms/modules/contract_management/` | 合同台账 |
| 利润管理 | `src/bdms/modules/profit_management/` | 利润分析 |
| 项目管理 | `src/bdms/modules/project_management/` | 项目台账 |
| 集成 | `src/bdms/modules/integration/` | 外部系统对接 |
| 设置 | `src/bdms/modules/settings/` | 系统设置 |

## 确收预算预测（revenue_forecast v1.0）

基于**已提供的上一账期财报**（`2026年计划确收&实际确收对比表*.xlsx`）生成双口径预估：

- **锁定口径**：仅按交付预计完成时间（col3）落在 2026 年的到期项 → **1.38 亿**
- **动态口径**：到期 + 流程中待确收（IN_PIPELINE）→ **1.71 亿**
- 输出：锁定/动态/实际/差异四套数字 + 按月分布 + 明细下钻 + 风险/排除/跨年清单 + Excel 导出（5 sheets）
- **Part B（ONES 实时动态）v1.0 仅占位**：`NotConfiguredProvider` 恒 `not_configured`，fetch fail-closed

设计/验收文档（v1.0）：`PRD` / `DESIGN-OUTLINE` / `DESIGN-DETAIL` / `IMPLEMENTATION-PLAN` / `OPERATIONS` / `VERIFICATION`（均带 `-REVENUE-FORECAST-v1.0` 后缀）。

### 快速验证

```bash
cd L4-proprietary/components/bdms
PYTHONPATH=src python3 -m pytest tests/test_forecast_core.py \
  tests/test_forecast_repository.py tests/test_forecast_api.py \
  tests/test_forecast_export.py -q        # 69 passed
```

### 启动

```bash
python3 -m uvicorn bdms.web.main:app --host 127.0.0.1 --port 8000
# 打开 http://127.0.0.1:8000/forecast
```

## 资产 → 唯一文档索引（2026-12-01 版本对齐）

> 按版本管理规范：每个资产族只保留**一个最终版**；旧版归档 `L4-proprietary/components/.deprecated/bdms/`（保留审计链），
> 历史流程件归 `docs/archive/`。冲突处一律以索引列出的唯一版为准。

| 资产族 | 唯一权威文档（最终版） | 说明 |
|---|---|---|
| revenue_analysis（确收分析） | `DESIGN-DETAIL-REVENUE-ANALYSIS-v1.1.md` | v1.0 基体 + v1.1 增量已**合并为单一终版**（Part I=基体 / Part II=增量，冲突以 v1.1 为准）；旧 v1.0 已归档 `.deprecated/bdms/` |
| revenue_analysis 操作 | `OPERATIONS-REVENUE-ANALYSIS-WEB-v1.1.md` | 现行 Web 逐点验收操作单（2026-12-01）；旧 CLI 版 `OPERATIONS-REVENUE-ANALYSIS-v1.0` 已归档 |
| revenue_analysis 需求 | `PRD-REVENUE-ANALYSIS-v1.1.md` + `GAP-ANALYSIS-REVENUE-ANALYSIS-v1.1.md` + `LOGIC-CONFIRMATION-REVENUE-ANALYSIS-20261111.md` | 口径附件长期保留 |
| revenue_analysis 其它 | `DESIGN-OUTLINE-REVENUE-ANALYSIS-v1.0.md` / `IMPLEMENTATION-PLAN-REVENUE-ANALYSIS-v1.1.md` / `VERIFICATION-REVENUE-ANALYSIS-v1.0.md` | 单一版本，保留 |
| revenue_forecast（动态预估） | `PRD/OUTLINE/DETAIL/IMPL/OPERATIONS/VERIFICATION-REVENUE-FORECAST-v1.0` 六件套 | 单一版本，保留 |
| revenue（旧确收汇总，活模块） | v2.1 套件：`PRD-v2.1` / `DESIGN-OUTLINE-v2.1` / `DESIGN-DETAIL-REVENUE-v2.1` | 与 revenue_analysis 是**两个不同活模块**，均保留 |
| 交付月报 / 合同 / 项目 / 利润 / 驾驶舱 / 集成 / 基础数据 | `DESIGN-DETAIL-*-v2.1`（7 份） | 单一版本，保留 |
| 手动校准（calibration） | `docs/` 下 `*-MANUAL-CALIBRATION-v1.0` 六件套 | 单一版本，保留 |
| 历史流程件 | `docs/archive/`（TASK-STATE×2、ACCEPTANCE-CHECKLIST、BDMS-REBUILD、DEVELOPMENT-TRACKING、INTEGRATION-DEVELOPMENT-TRACKING、BROWSER-AUTOMATION-TECH-SELECTION） | 非资产规格，归档保留 |

**已知技术债（登记不合并）**：`revenue` 与 `revenue_analysis` 各有一套同源 Excel 摄取器（`import_budget_exec/import_plan_draft/import_all`），
吃同一份「预算执行表 + 计划确收底稿」但落库模型不同（旧表 vs 新宽表 `rr_sheet_row`）——确属重复建设，合并已立项待评审。

## 测试

```bash
cd L4-proprietary/components/bdms
PYTHONPATH=src python3 -m pytest -q --ignore=tests/test_e2e_v21.py
# 全量非 e2e 回归：409 passed / 16 skipped / 0 failed
```

- `pytest.ini`：`addopts = -m "not slow"`（e2e 单独跑）
- E2E（需真实浏览器 + 在线服务）：`tests/test_e2e_v21.py`
- 视觉回归：统一在 L2 `web-common/tests/visual/`（组件内不再重复维护，见 D-13/E-06 治理）
