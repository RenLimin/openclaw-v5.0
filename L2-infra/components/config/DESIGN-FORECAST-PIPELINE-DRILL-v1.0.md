# DESIGN-FORECAST-PIPELINE-DRILL-v1.0

> 收入预估 · Pipeline 汇总穿透 + 人工排月/审核闭环
> 上级：DESIGN-FINANCE-WEB-FIX-v1.0（已审阅通过 2026-12-28）
> 日期：2026-12-28 ·  owner 立项：「所有汇总数据的明细都应在 BDMS 可见，含置信度，含人工审核备注列可调整」
> 状态：**待审阅**（先设计后建设，审阅通过才写生产代码）

## 一、业务目标

1. **汇总必可穿透**：页面上每个汇总数（首期：桥接看板「＋已签约未排定 Pipeline 8,411.21 万」）都能点开看到合同级明细行。
2. **明细带置信度**：每行展示自动置信度（high/med/low），人工可覆盖。
3. **明细可人工审核**：每行带「审核备注」列 + 可执行裁决——**排定确收月份 / 留待 Pipeline / 剔除本年**，写库留痕、联动重算。
4. 人工结果**不被 repredict 抹掉**，且底层变化时标 stale 待重核（沿用既有持续规则）。

## 二、现状证据（2026-12-28 生产库 period=202611 实测）

- Pipeline 8,411.21 万 = `forecast_line` 中 `source='report' AND dyn_category='IN_PIPELINE'` **3767 行**，`SUM(dyn_counted)=84,112,097.86`，**3767 行 `dyn_month` 全为 NULL**；obligation_id 3767 个互不重复，可作行键。
- 明细 API `/api/forecast/lines?source=report&category=IN_PIPELINE` 已能拉出全部 3767 行（数据在、可见），但：
  - 看板 `board(...)` **无 onclick**，无入口跳到该明细；
  - 这 3767 行 `confidence/basis` **全为 NULL**；
  - 行内裁决下拉只服务 `ones_adjust`（service 硬编码 `source='ones_adjust'`），report 行无裁决/备注 UI。
- pipeline 数由 `exporter.py` 一条**裸 SQL** 算（`SUM ... source='report' AND dyn_category='IN_PIPELINE'`），**不 JOIN 任何人工表** → 人工剔除/排月对 8,411.21 万当前零影响。
- 五段聚合 `fivepart.py` report 分支只取 `actual_ytd`(①) 与 `locked_year`(②)，IN_PIPELINE 行**不进任一段**，仅作 pipeline 桶单列。
- **关键坑**：`repository.py` repredict 同事务 `DELETE FROM forecast_line WHERE period=? AND source='report'` 再重插 → **人工结果绝不能写进 `forecast_line`**，必须独立叠加表（与 `forecast_verdict` / `forecast_line_note` 同模式）。
- 现成可复用：`forecast_line_note(period,source,obligation_id,note,...)` 通用备注表 + `POST /forecast/notes`（已支持任意 source）；`forecast_verdict` 的 active/stale + `basis_snapshot` 指纹对账机制；`change_log.log_change()` 留痕。

## 三、数据模型（新增 1 张叠加表，不改 forecast_line 结构）

```sql
CREATE TABLE IF NOT EXISTS forecast_pipeline_decision (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  period TEXT NOT NULL,
  source TEXT NOT NULL,            -- 首期 'report'，预留 ones_supplement
  obligation_id TEXT NOT NULL,
  decision TEXT NOT NULL,          -- 'scheduled' | 'keep_pipeline' | 'excluded'
  scheduled_month INTEGER,         -- decision='scheduled' 时 1..12，否则 NULL
  confidence TEXT,                 -- 'high'|'med'|'low'，人工覆盖；NULL=沿用自动置信度
  reviewer TEXT, review_date TEXT, note TEXT,
  verdict_status TEXT DEFAULT 'active',   -- active | stale
  stale_reason TEXT DEFAULT '',
  basis_snapshot TEXT,             -- repredict 后指纹对账，复用持续规则
  created_at TEXT, updated_at TEXT,
  UNIQUE(period, source, obligation_id)
);
```

- 备注列：读时 `LEFT JOIN forecast_line_note`（复用，不另造）；决策行内也可直接写 note 快照，但以 note 表为准。
- 自动置信度（首期规则，写在 service 层纯函数、可单测）：
  - report IN_PIPELINE 财报在册但未排月 → 默认 **med**；
  - 能与 ONES 交付计划匹配到明确交付日期 → **high**；
  - 金额挂起多年 / 文本仅「已提交资料」无后续信号 → **low**；
  - 人工在决策表里给了 confidence 以人工为准。

## 四、计算口径变更（exporter / monthly）

把裸 SQL 改为「行 LEFT JOIN 决策表」后的分桶：

- `excluded`：decision='excluded'（active）→ 移出全口径，全口径总额减少；记 `manual_pipeline_excluded_amount`。
- `scheduled`：decision='scheduled'（active）→ 从未排定 pipeline 桶移出，按 `scheduled_month` 计入**人工排定逐月**（进 dynamic 月度分布/月度图），仍属本年全口径。
- `keep_pipeline` / 无决策：留在未排定 pipeline 桶。
- 看板三块调整为：**五段合计 ＋ 未排定 Pipeline（＝全口径预计确收）**；新增可展开的「其中已人工排定 X 万 / 已剔除 Y 万」备忘（ⓘ 承载公式，不增常驻文字）。
- 全口径守恒：`全口径 = 五段合计 + 未排定 + 已排定`（= 五段 + 全部非剔除 pipeline），剔除多少全口径减多少。月度图新增「人工排定」叠加序列。
- monthly：新增 BASIS `manual_scheduled`（或在 combined-monthly 并入），复用 `forecast_monthly` 视图实时聚合，不新增持久化月表。

## 五、API（写接口仅本机 loopback，沿用 403 门）

- `GET /forecast/pipeline-detail?period=&page=&page_size=&kw=&confidence=&decision=`
  返回行：合同号/义务ID/客户/产品/金额(元)/自动置信度/人工置信度/决策/排定月/备注/审核人/日期/stale。
- `POST /forecast/pipeline-decision`：`{period,source,obligation_id,decision,scheduled_month?,confidence?,reviewer,review_date,note}`，校验枚举/月域，写决策表 + `log_change('pipeline_decision',...)`，重算返回受影响金额。
- 备注继续走 `POST /forecast/notes`（前端给 report pipeline 行开放编辑）。
- repredict 后：复用 `reconcile_verdicts_after_repredict` 同款指纹对账 → 决策行底层金额/分类变化置 `stale`，页面置顶标红待重核，**绝不静默沿用**。

## 六、前端（复用 web-common Modal / CSS 变量 / data-tip，不引裸 hex）

- 看板 Pipeline 块加 `cursor:pointer` + onclick + ⓘ「点击查看 3767 行明细」。
- 明细 Modal：分页表，列＝合同号｜义务ID｜客户｜产品｜金额(元,`fmtYuan`)｜置信度(徽标 高/中/低)｜审核备注｜决策(下拉：留待Pipeline/排定__月/剔除)｜审核人/日期｜状态。
- 行内保存 → POST → 局部重算看板与月度图；stale 行置顶标红 + 顶部 stale 计数条（沿用现有样式）。
- 置信度徽标、决策下拉、备注输入复用现有 `.tip-i`/Modal/表格类，不手写遮罩。
- 破缓存：`base.html` CSS/JS 版本号递进（v5.1 → v5.2）。

## 七、非目标（本期不做）

- 不改五段①~⑤既有口径；不动 ones_adjust/ones_supplement 现有裁决流。
- 不做批量 Excel 导入决策（预留 API，后续迭代）。
- 不做跨账期复制决策。
- 不改 L3 finance-engine（纯引擎，Web/服务在 L4，遵 ADR-202609-030）。

## 八、验收标准（真机，禁 TestClient）

1. 点看板 8,411.21 万 → Modal 列出 3767 行，金额合计 = 84,112,097.86 元（守恒断言）。
2. 每行有置信度徽标（无 NULL 展示）与可编辑备注；备注刷新后仍在。
3. 对一行「排定 11 月」：未排定桶减、11 月动态月度增等额、全口径不变；「剔除」：全口径减等额；守恒式成立。
4. 决策写 `forecast_pipeline_decision` + `schema_change_log/change_log` 留痕；重跑 repredict 后决策仍在，底层变化行变 stale。
5. 写接口非 loopback 返回 403。
6. 真实 Playwright 浏览器验证上述路径，零 console error；视觉 golden 重生成（mask 区外文字变化需更新）；bdms 聚焦 pytest + Release Gate L0 全过。

## 九、任务分解（g 门）

- g1 数据层：建表迁移 + repository CRUD/指纹/stale 对账（含单测）
- g2 口径层：exporter/monthly 接决策分桶 + 守恒（含单测）
- g3 API：pipeline-detail / pipeline-decision + loopback 门 + 留痕（真实 HTTP 测）
- g4 前端：看板穿透 + Modal 明细（置信度/备注/决策）+ 联动重算 + v5.2
- g5 回归：真机 playwright + golden + 聚焦 pytest + Release Gate L0

