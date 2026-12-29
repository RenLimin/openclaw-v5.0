# 确认收入预算 · 预测页 UI 清理与明细视图合并（v3.4）

> 提出人：Limin（2026-12-29，截图 4 点反馈中的 #1/#2/#3 当场拍板）｜拟稿：Jerry
> 状态：**owner 已批准方案并要求直接执行 + 自测通过**
> 前置：v3.3 已上线（五段式 + ②净额 + 单位元基准 + AI）。本版为**纯前端增量**，不回改 v3.3 历史正文。
> 范围：收入预估模块 `/forecast` 单模板 `src/bdms/web/templates/forecast.html`；**后端 API、数据库零改动**。
> #4（重新预测是否实时拉 ONES 重算）owner 决定**人工执行验证后再裁定**，不在本版范围。

## 0. owner 决策（2026-12-29）

| 项 | owner 反馈 | 决策 |
|---|---|---|
| #1 | 所有说明性文字应收入 Information Icon（ⓘ），不直接展示 | 已核实：服务端当前版本（`e8083fe`）已将副标题/单位/口径对照/穿透引导收进 `.tip-i`；owner 截图为 12-28 17:04 旧版（`bc1ee27`）浏览器缓存。本版同步更新 ⓘ 文案（穿透目标由「Tab」改为「页面下方卡」）。 |
| #2 | 「上次预测日期」与「最近预估生成」信息重复，仅显示一次 | 经核实二者同值（均为 `last_predicted_at`：顶部取 periods API，五段卡取 fivepart API 的 `generated_at`，而 `generated_at` 后端即取 `last_predicted_at`）。删除五段卡「最近预估生成」，仅保留顶部「上次预测日期」。 |
| #3 | 「穿透明细」与「履约明细」逻辑关系？是否只留其一 | owner 批准 Jerry 提议：**合并成一个明细视图**。 |

## 1. #3 合并方案（关键：合并不是删除，行内操作全部保留）

合并前页面有两个同构明细入口：
- 主页面「履约明细」卡（`loadLines()`：分页 + 来源/类别/是否计划筛选，**无行内裁决**）；
- 独立「穿透明细」Tab（`fc-drill`）+ dock 卡 `#fc-dock-card`：②③④段走专用 API + 专用列，**④段独有行内四档裁决保存、Pipeline 人工排月、确收公式对账**。

合并后：
1. **删除「穿透明细」Tab**（`data-tab="fc-drill"` 及其 panel），页内仅保留「预测总览」单 Tab（`fc-overview`，e2e 断言依赖，保留）。
2. **dock 卡 `#fc-dock-card` 移入主页面**，置于「履约明细」卡之后；页面初始不拉长（dock body 为空，仅点段/卡片后填充）。
3. 点击五段任一段金额或 Pipeline 卡片 → dock 卡**就地展开**合同级明细（`drillFivepart` / `openPipelineDrill` 路径不变），`activateDrillTab()` 改为 `scrollIntoView` 平滑滚动定位，不再切 Tab。
4. 「∑ 确收公式对账」按钮由原 drill Tab 工具条移到 **dock 卡头部**（与「收起 ✕」同行）。
5. 「收起 ✕」（`closeDrillDock`）仅清空 dock body，不再切 Tab。

**保留不变（防退化红线）**：
- ④段 dock 行内裁决 `saveVerdict()`（POST `/api/forecast/verdicts`，source=`ones_adjust`，四档 verdict + review_date + reviewer）；
- Pipeline 人工排月 `savePipelineDecision()`（守恒写库）；
- 确收公式对账 `openRecognitionRules()`（`/api/forecast/recognition-rules`，时点法/时段法）；
- ②③④段专用明细 API 与专用列；履约明细的分页/筛选。

## 2. 受影响文件

- `src/bdms/web/templates/forecast.html`：#2 删 `#fc-fivepart-meta` 及赋值；#3 删 drill Tab/panel、dock 卡移入 overview、改 `activateDrillTab/closeDrillDock`、公式对账按钮移位；#1 ⓘ 文案。
- `tests/test_pipeline_decision_api.py`：**修复与本次功能无关、但阻断全量回归的既有 harness bug**——subprocess 起 uvicorn 未传 `PYTHONPATH=src`/`cwd`（致 `ModuleNotFoundError: bdms`），且健康检查误打 `/health`（404，正确为 `/api/health`）。对齐同仓 `test_forecast_e2e.py` 正确范式。该文件自 `90df0ba` 引入起在任何环境均失败。
- 后端、数据库、API、ONES/OA 采集：**零改动**。

## 3. 验收标准

- 页面无重复预测时间：仅顶部「上次预测日期」一处；五段卡无「最近预估生成」。
- 页内只有「预测总览」一个 Tab，无「穿透明细」Tab。
- 点五段金额/Pipeline 卡片 → 同页下方 dock 卡展开明细并滚动定位；④段行内裁决、Pipeline 排月、公式对账三能力可用且可写库（本机 loopback）。
- 说明性长句全部在 ⓘ 悬停中，页面无裸露口径说明（R5 静态门 PASS）。
- 真实服务 HTTP 200；`forecast` E2E + 前端规范门 + **bdms 全量回归全绿**（实测 607 passed, 1 deselected）。

## 4. 变更历史

| 版本 | 日期 | 变更 | 作者 |
|---|---|---|---|
| v1.0~v3.3 | 2026-11-08 ~ 2026-12-28 | 见各版本文档，不回改 | Jerry |
| v3.4 | 2026-12-29 | 预测页 UI 清理：#1 说明收 ⓘ、#2 去重预测时间、#3 穿透/履约合并单视图；附带修复 pipeline_decision_api 测试 harness | Jerry |
