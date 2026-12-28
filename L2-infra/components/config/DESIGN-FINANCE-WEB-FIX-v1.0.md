# DESIGN — finance-engine Web 断链根治 + BDMS 收入预估页收尾 v1.0

> 状态：**待 owner 审核**（红线：设计未审不建设）
> 层级：L3 `finance-engine`（断链根治）+ L4 `bdms`（收入预估页优化）
> 日期：2026-12-28 · 作者：Jerry · 触发：`DESIGN-UI-GOVERNANCE-v1.0` §8 登记的遗留项 + owner 2026-12-28 人工审核建议

---

## 1. 背景（实证，非推测）

### 1.1 finance-engine Web 断链

2026-09-08 提交 `5ce9869`（"complete finance engine split"）按 `ADR-202609-030` 做 L3/L4 拆分，但**把一整套 L4 层代码误留在了 L3**：

| L3 侧错位文件 | 依赖（全部不存在） | L4 fin-l4 对应物 |
|---|---|---|
| `web/__init__.py`、`web/main.py` | `finance_engine.core.web.main` | `fin_l4.web.main`（实测可起，路由齐全） |
| `run_web.py` | `core.db.init_db`、`core.config.get_settings` | `fin_l4/run_web.py` |
| `cli.py` | `core.db.init_db`、`core.services.*_svc`（7 个） | `fin_l4/cli.py`（738 行 vs L3 566 行） |
| `config.py` | `core.config.get_settings` | `fin_l4/config.py`（差 4 行） |
| `load_demo_data.py` | `core.services.*_svc` | `fin_l4/load_demo_data.py` |
| `services/*`（12 个） | 真实存在，但属 L4 业务层 | `fin_l4/services/*`（`report_svc` L4 是 L3 的 2.1 倍） |

实测（2026-12-28）：

```
import finance_engine.web   → ModuleNotFoundError: No module named 'finance_engine.core.web'
run_web.py 导入             → ImportError: cannot import name 'init_db' from 'finance_engine.core.db'
```

**关键判据**：`ADR-202609-030` 目录结构明确写 `web/ run_web.py cli.py config.py integration/ load_demo_data.py` **归属 L4 fin-l4**，L3 只留 `core/ fin001~006`。且 L4 版本更新（`report_svc` 434 vs 204 行、`cli` 738 vs 566、`web/api` 差异 393 行、模板多 `rules.html`）。
→ L3 侧这套是**旧副本**，不是"待修复的 L3 能力"。

### 1.2 BDMS「重新预测后上次预测日期不变」

**根因实证**（`modules/revenue_forecast/service.py::repredict`）：

- 前端读 `GET /api/forecast/periods` → `periods[].created_at` 渲染「上次预测日期」（`forecast.html:230-233`）。
- `created_at` **只在 `save_result`（上传财报）时写入**（`repository.py:230`，UPSERT 保留 created_at）。
- `repredict()` 只重写 `ones_supplement` / `ones_adjust` 两层（刻意不碰 report），**全程不更新 `forecast_period` 任何时间戳**。

**结论**：预测**确实重算了**（返回 supplement_count / adjust_count 且落盘），但那个字段名不副实——它显示的是「账期载入时间」（实测 202611 = `2026-12-15 11:17:12`），不是「预测时间」。界面不变是**字段语义错位**，不是预测没跑。

### 1.3 五段卡 + 全口径卡分离

`forecast.html` 两张卡：第 2 张「截止统计当天·预计确收全口径」只有 3 行，其**首行（五段合计）＝第 1 张卡 tfoot（①+②+③+④+⑤）**，信息重复且割裂；「数据来源 / 逻辑」列文字过长撑宽表格。

---

## 2. 方案

### 2.1 finance-engine：移除 L3 错位 L4 副本（不重建）

| 动作 | 对象 |
|---|---|
| 删除（git rm） | `L3-business/components/finance-engine/` 下 `web/`、`run_web.py`、`cli.py`、`config.py`、`load_demo_data.py`、`services/`、`integration/`、`tests/test_config.py`、`tests/test_debug.py` |
| 保留（L3 本职） | `fin001~fin006`、`core/`（db 仓储/external/security）、`requirements.txt`、其余 11 个测试 |
| 更新 | `DESIGN-v1.0.md`（目录树去掉 Web/CLI/服务层）、`VERIFICATION-v1.0.md`（测试数 145→实际）、`README.md` |
| 契约 | 补 `L3-business/components/finance-engine/release-gate.yaml`；`registry.yaml` 移除 `release_gate_exempt`，改指该契约 |
| 文档 | `DESIGN-UI-GOVERNANCE-v1.0` §8 的"遗留：finance-engine Web 修复"改注：**已由 L4 fin-l4 承接，L3 错位副本已移除** |

**验收**：① `python3 -c "import finance_engine; print('OK')"` 通过；② L3 全量 pytest 全绿；③ 仓库内不存在 `finance_engine.core.web` / `finance_engine.core.services` 引用；④ `release_gate` L0 对 finance-engine 可跑。

### 2.2 BDMS：新增 `last_predicted_at`（区分"账期载入"与"预测"）

| 层 | 改动 |
|---|---|
| DDL 迁移 | `forecast_period` 加 `last_predicted_at TEXT`（幂等 `ALTER TABLE`，并入 `ensure_schema` 迁移块，与既有 `_SUPPLEMENT_COLS` 同风格） |
| 写入 | `repredict()` 成功后 `UPDATE forecast_period SET last_predicted_at=datetime('now','localtime') WHERE period=?`；`save_result` 首次载入也写 |
| 读模型 | `list_periods()` 返回 `last_predicted_at`；`get_period` 带该字段 |
| 端点 | `/api/forecast/periods` 与 `/api/forecast/fivepart` 均返回该字段 |
| 前端 | 「上次预测日期」改读 `last_predicted_at`，**回退兜底** `created_at`（老库迁移前为空）；`repredict()` 成功提示语带时间戳 |

**验收**：① 新库/老库（迁移）均 `ensure_schema` 通过；② repredict 后 `last_predicted_at` 变、`created_at` 不变；③ 前端刷新后「上次预测日期」等于 repredict 时刻；④ 单测覆盖（迁移幂等 + 写入 + 读模型）。

### 2.3 BDMS：两卡合并 + 数据来源图标化

- **合并**：删 `fc-bridge-card`，把桥接表并入 `fc-fivepart-card` 底部（五段 tfoot 之后）。首行「①+②+③+④+⑤ 五段合计」由五段 tfoot 承担，桥接表从「＋ Pipeline」起。
- **数据来源图标化**：第 6 列的 `source_name｜logic` 长文 → 单元格只留 **`source_name` + ⓘ 图标**；`logic` 与「原始单位」说明移入 `data-tip` / `title` 悬停提示（复用既有 `data-tip` 机制）。
- **验收**：① 模板 JS `node --check` 通过（release gate L0）；② 真机 `/forecast` 两卡合一、ⓘ 悬停显示完整口径、点击五段仍穿透明细。

---

## 3. 非目标

- 不重写 L3 纯函数引擎（fin001~006 不动）。
- 不在 L3 重建 Web（L4 fin-l4 已是唯一实现）。
- 不改 repredict 的口径/幂等语义（只加时间戳写入）。
- 不做 BDMS 其他页面视觉重构。

---

## 4. 风险与回滚

| 风险 | 缓解 |
|---|---|
| 删除 L3 文件破坏 L4 复用 | L4 自带完整副本（实测可起）；git 留痕可 `git revert` 回滚 |
| 老库无 `last_predicted_at` | 幂等 ALTER + 前端兜底 `created_at` |
| 合并卡片破坏穿透明细 | 只移动 DOM 容器，不动 `drillFivepart` 逻辑 |
