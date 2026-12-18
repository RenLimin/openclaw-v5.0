# DESIGN — BDMS 组件精简下线 v1.0

- 日期：2026-12-18
- 作者：Jerry
- 状态：已批准待执行
- 关联：AGENTS.md「不要放过多的组件」；owner 2026-12-18 指示

## 1. 背景与目标

现状 BDMS 有 13 个模块、101 张表、1.9GB 数据，但大量模块**从未投产**：
- 5 个模块（delivery_report / project_management / contract_management /
  profit_management / dashboard）无任何 launchd 调度、无页面流量、无保留代码读取；
- 66 张表为空占位；
- 仅存测试数据若干。

目标：只保留**确收（revenue recognition）全链路**所需的组件与数据，
下线无数据、无调度、无消费方的死组件，清理测试数据。

## 2. 保留范围（确收全链路）

| 模块 | 作用 |
|---|---|
| `cockpit` | 驾驶舱首页（POB 九级态 / 风险 / KPI），home `/` |
| `revenue` | 确收汇总 / 计划确收底稿（`rr_sheet_*`） |
| `revenue_analysis` | 确收分析（`ra_*`） |
| `revenue_forecast` | 收入预估（`forecast_*`） |
| `master_data` | 基础数据（`md_reference`） |
| `settings` | 系统设定（`sys_settings`） |
| `integration` | 数据集成框架 + ONES/OA 采集适配器（`int_*` 结构表、`ones_*_snapshot`） |

保留页面路由：`/`、`/overview`、`/revenue`、`/revenue/compare`、`/forecast`、
`/revenue-analysis`、`/master-data`、`/settings`。

## 3. 下线范围（死组件）

| 模块 | 处置 | 证据（无调度/无消费） |
|---|---|---|
| `delivery_report` | 删模块 + 表 + 路由 + 页 | 无 launchd；`db_snapshot`/`dr_*` 无保留侧读取 |
| `project_management` | 删模块 + 表 + 路由 | 无 launchd；仅 api_v2 引用 |
| `contract_management` | 删模块 + 表 | 无 launchd；空表；validator R5 随 dr 一并下线 |
| `profit_management` | 删模块 + 表 | 无 launchd；仅 timesheet_connector 指向 |
| `dashboard` | 删模块 + 表 | 无 launchd；`db_snapshot`/`db_view_config` 无保留侧读取 |

## 4. 表级处置

**DROP（54 张）**：
- 合同：`cr_contracts` `cr_contract_documents` `cr_contract_clauses`
  `cr_risk_scan_results` `cr_approval_log` `cr_audit_trail` `cr_templates`
  `cr_clause_library` `cr_contract_relations` `cr_import_validation`
- 项目/成本/利润：`pm_projects` `pm_phases` `pm_team_members` `pm_milestones`
  `pm_delivery_reports` `ct_timesheets` `ct_staff_rates` `ct_device_usage`
  `ct_travel_costs` `pf_timesheet` `pf_device_usage` `pf_travel_cost`
  `pf_staff_rate` `pf_cost_item` `pf_profit_snapshot` `pf_budget_alert`
  `pf_cash_flow` `pf_cost_overhead`
- 风险/售后/变更/知识库：`rk_risks` `rk_risk_history` `rk_risk_actions`
  `as_tickets` `as_ticket_history` `as_warranty_contracts` `as_sla_snapshots`
  `ch_change_requests` `kb_item` `kb_version` `kb_tag` `kb_item_tag`
  `kb_item_embedding` `kb_review_log` `kb_relation` `kb_fts`
  `kb_fts_data` `kb_fts_config` `kb_fts_content` `kb_fts_docsize` `kb_fts_idx`
- 看板：`db_snapshot` `db_view_config` `dash_snapshot` `dash_user_config`
  `dashboard_data_source`
- 交付月报：`dr_sheet_row` `dr_sheet_meta` `dr_import_validation`
  `dr_review_status` `dr_calibration` `dr_calibration_history`

**DELETE（测试数据）**：`job` / `report_month` / `ra_period` 中 delivery_report
记录；`ra_bucket` `needs_review=1` 复核桶。

**TRUNCATE（非确收缓存/日志）**：`job` `import_log` `sys_import_errors`
`outbox_events` `int_staging` `int_sync_log` `int_dead_letter` `int_field_mapping`。

**保留**：`rr_sheet_*` `forecast_*` `ra_*`(period/caliber/trend/attribution/alert)
`md_reference` `sys_settings` `cockpit_*`(含 `cockpit_import_batch`)
`ones_*_snapshot` `int_frequency_config` `cockpit_kpi_registry`。

## 5. 代码处置

- 删除 5 个模块目录。
- `web/main.py`：删 `/report` `/dashboard` 路由与侧边栏项；精简顶部品牌描述。
- `web/api.py`：删 `/report/*`（45–487）、`/dashboard/*`（639–668）端点段。
- `web/api_v2.py`：删 project/profit/dashboard 段，保留 integration 段。
- `cli/main.py`：删 `report`/`dashboard` 子命令。
- `core/db.py` `init_db` + `_migrate_columns`：移除死模块 schema 装载。
- `core/schemas.py`：删 `DR_SCHEMA` `DASHBOARD_SCHEMA`。
- `core/schemas_v21.py`：删 `CR/PM/CT/PF/RK/AS/CH/INT/DASH_V2/KB/DR_EXT/DR_CALIBRATION`
  常量（保留 `RR_EXT` `RA` `OUTBOX` `IMPORT_ERRORS`）。
- `core/verify_schema.py` `EXPECTED_TABLES`：移除死表定义。
- `core/migrate_v1_to_v2.py`：保留（历史迁移，记录已删表不执行）。
- `integration/connectors.py`（v1 死码，写 cr/pm/dr）：删除。
- `integration/__init__.py`：改导入 `connectors/` 包。
- `integration/connectors/`：删 `oa_connector`（→cr）、`ones_connector`（→dr）、
  `timesheet_connector`（→pf）；保留 `wecom_doc_connector`、`local_import_connector`。
- 测试：删 `test_delivery_report.py` `test_calibration*.py` `test_contract_management.py`
  `test_project_management.py` `test_profit_management.py` `test_dashboard*.py`
  `test_e2e_v21.py` `test_e2e_calibration.py` `e2e_calibration.py`
  `test_ones_export_guard.py`（v1）；保留确收/预测/驾驶舱/主数据/设置/集成测试。

## 6. 影响与风险

- 图中驾驶舱（`/`）走 `/cockpit/api/*` + `ones_*_snapshot`，**不受影响**。
- 确收汇总/预测/分析走 `rr_sheet_*` + `forecast_*` + `ra_*`，**不受影响**。
- 每日 `bclass_daily` 走 `integration/adapters/ones_graphql`，**不受影响**。
- 已删除组件无外部消费者，回归风险低；删前备份
  `backups/bdms_pre_cleanup_20261218_164434.db`（1.9GB）。

## 7. 验收标准

1. `init_db` 只建保留表；`python -c "import bdms.web.main"` 无 ImportError。
2. 8000 重启后 `/`、`/revenue`、`/forecast`、`/revenue-analysis`、`/master-data`、
   `/settings` 全 200；`/report`、`/dashboard` 不再提供。
3. 驾驶舱截止日仍 `2026-12-18`、九级分布与风险清单不变。
4. 保留测试全绿；全库无测试数据（`E2E` `e2e_user` 等）。
5. 库体积显著下降。
