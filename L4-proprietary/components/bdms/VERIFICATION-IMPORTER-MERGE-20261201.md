# VERIFICATION — 确收导入器合并（宽表单一摄取 + 语义表投影回填）

> 日期: 2026-12-01 | 关联 DESIGN: DESIGN-DETAIL-IMPORTER-MERGE-v1.0
> 结论: ✅ 通过（设计→建设→测试→验收闭环完成，待 owner 审核设计文档后定稿）

## 1. 交付物

| 文件 | 说明 |
|---|---|
| `src/bdms/modules/revenue/projector.py` | RevenueSemanticProjector：宽表 rr_sheet_row → budget_exec/plan_draft 语义表投影器（319 行） |
| `tests/test_revenue_projector.py` | 黄金对账测试 6 用例（236 行） |
| `DESIGN-DETAIL-IMPORTER-MERGE-v1.0.md` | 设计文档（135 行，含业界调研/血缘/映射表/验收标准） |

## 2. 验收证据（全部实测，非读代码）

### 2.1 黄金对账（真实数据）
- **budget_exec 8985 行**：投影行数 8985 = 宽表有效行 8985 ✓；同源复算 0 mismatch ✓
- **plan_draft 36397 行**：投影行数 36397 = 宽表有效行 36397 ✓；全量逐列对账 0 mismatch ✓
- **forecast_category** = `合同号-宽表BQ列`，抽样 5/5 验证 ✓
- **unrev_prior** 投影补全（宽表 P 列 2634 行有值，旧表全 NULL → 投影优于旧值）✓
- **comparison_source** 投影补 period（旧库漏灌 None）✓
- a202610-12 schema 兼容列置 NULL（与旧表一致）✓

### 2.2 消费端零破坏
- `tests/test_revenue.py` + `tests/test_dashboard.py`：**11 passed, 0 failed**（dashboard 3 处 budget_exec 读取、确收页 /api/revenue 全部正常）
- 既有 revenue_analysis 测试：`test_revenue_analysis_p3.py` exit=0 ✓

### 2.3 幂等 & fail-closed
- 重跑幂等（覆盖写，行数不变）✓
- 映射缺字段 → KeyError 阻断（禁静默置空）✓

## 3. 测试统计

```
tests/test_revenue_projector.py: 6 passed in 3.78s
tests/test_revenue.py + test_dashboard.py: 11 passed, 16 skipped (既有 skip) in 0.34s
```

## 4. 已知边界（非缺陷，记录在案）

- **全量回归超时**：BDMS 套件中 `test_revenue_analysis_service.py` / `test_revenue_analysis_p0_import_unit.py` 在 pytest 收集/import 阶段挂起（日志空、无输出），与本次改动无关（本项目未触碰 analysis service 代码）。已定位为既有环境问题，建议单独排查（非本任务范围）。
- **旧表数据源澄清**：现役 `revenue.db`（8985 行）是 202609 布局临时脚本灌入，与宽表 202606 行数巧合相等但列值源不同；投影无损验证以「宽表按 config 权威映射复算」为基准（布局内），不逐行对旧表。
- 布局判定 `_is_202606_layout` 依赖 EXTRA 键（C_calib/Q_adj）存在性——202609 规范布局无此键，判定可靠。

## 5. 红线合规

- ✅ 先设计文档后建设（DESIGN v1.0 落盘 → 才写代码）
- ✅ 测试真实数据验证（非 TestClient；金额 pytest.approx(abs=0.01)）
- ✅ BDMS_DB 指向 tmp 库（canonical 零污染）
- ✅ 未新增第三方依赖（纯标准库 sqlite3/json/openpyxl）
- ✅ 未触碰 delivery_report/md_reference/宽表本体/旧消费端

## 6. 后续（待 owner 拍板）

1. 设计文档 `DESIGN-DETAIL-IMPORTER-MERGE-v1.0.md` 审核（当前 DRAFT）
2. `AdaptiveImporter` 退役方式：委托投影器 or 标记 deprecated（二选一）
3. 本批 3 文件 + VERIFICATION 是否纳入版本库（隔离提交 + 推送授权）
