# DESIGN-DETAIL — forecast Part B：ONES 实时动态口径（手动触发）v1.0

> Bangcle Delivery Management System — 设计文档
> 模块：revenue_forecast（增量，基于 DESIGN-DETAIL-REVENUE-FORECAST-v1.0 §6 Part B 占位）
> 版本：v1.0（2026-12-14）
> 作者：Jerry | 状态：**阶段B 已关闭（Rex 2026-12-14 决策）；阶段A 待审核**
> 性质：实现 v1.0 §6 的 Part B 占位；**手动触发、不设定时任务**（Rex 2026-12-14 指示）。

---

## 0. 关键事实（2026-12-14 库内实证，决定设计边界）

- **ONES 快照现状**：`ones_impl_task_snapshot` 185,693 行 / `ones_ticket_snapshot` 94,016 行，
  `extra_json` 仅含 `plan` / `customer_grade` —— **没有任何"确收金额/确收日期"字段**。
- forecast 动态口径所需 = 计划确收底稿的**确收计划金额 + 确收日期**（v1.0 §2.2 动态口径），
  现役唯一可靠来源是**财报底稿（rr_sheet_row）**，ONES 无此数据。
- **结论**：ONES 原生实时链（fetch ONES API 取确收字段）**本期不可实现**——ONES 侧无确收数据可拉。

> **★ Rex 决策（2026-12-14 13:22）**：ONES **无法提供"实际确收金额/确收日期"**，
> 该类数据须**通过 BI 履约ID 匹配财报明细获取**。
> 因此：**阶段 B（ONES 原生实时确收链）关闭**——ONES 不是确收金额/日期的数据源；
> 「实时动态口径（手动触发）」唯一落点是**阶段 A：以财报 rr_sheet_row 为动态源**。
> ONES 仅提供任务进度/工单类信息，不参与确收金额口径。

## 1. 分期方案

### 阶段 A（本期可落地）：动态口径 = rr_ 动态源 + 手动触发
- 由 ② rr_ adapter（RRProvider）提供"最新财报底稿的动态口径"，**BDMS 页面手动按钮触发刷新**。
- 达到 Rex 要的效果："实时动态口径，手动从 BDMS 触发，无定时任务"。
- 交付物 = `DESIGN-DETAIL-FORECAST-RR-ADAPTER-v1.0.md` 的实现。

### 阶段 B（❌ 已关闭 2026-12-14）：ONES 原生实时链
- 关闭原因：Rex 已确认 ONES 不提供实际确收金额/日期，确收数据须经 BI 履约ID 匹配财报明细。
- 实现：`providers/ones_provider.py` 实现 `ForecastProvider`（get_status 读凭据/连通性；fetch 拉 ONES 确收字段）。
- 凭据：从 secrets 读（v1.0 §8：Part B 仅从 secrets 读，不落盘明文）。
- 触发：**同样手动**（BDMS 页面按钮），不设定时任务；ONES 数据到位后点击拉取最新。

## 2. API 契约（阶段 A + B 共用）

| 方法/路径 | 语义 |
|---|---|
| `POST /forecast/refresh` `{period, source: "rr"|"ones"}` | 手动触发重建 forecast 快照；job 异步 |
| `GET /forecast/provider-status` | `{rr:{ready}, ones:{not_configured|ready|error}}` |
| `GET /forecast/progress/{job_id}` | 进度（复用 v1.0） |

- 前端「确收预测」页：加「刷新（已入库财报）」「刷新（ONES 实时）」两按钮；
  后者在 ones=not_configured 时禁用并显示原因。

## 3. 手动触发保障（无定时任务的红线）

- **不引入任何 cron/launchd/scheduler**；触发只能来自 BDMS 页面按钮（用户操作）。
- job 机制复用 v1.0：单 job 队列，失败保留上版 current，不静默。
- 手动触发需要**显式确认**（页面二次确认，防误触）。

## 4. 验收标准

1. 阶段 A：`refresh {source:"rr", period:202611}` → done；overview 动态口径 = rr 202611 底稿聚合；
2. 阶段 B 前置未满足时：`provider-status` ones=not_configured，页面按钮禁用，fetch 抛 NotImplemented（fail-closed）；
3. 手动触发二次确认生效；无定时任务（grep 无 cron/launchd 注册）；
4. 全部真实 HTTP 验收；不破坏 forecast 86 测试 + 全仓。

## 5. 决策记录（Rex 2026-12-14）

1. **ONES 不提供实际确收金额/日期** → 阶段 B 关闭；确收权威源=财报，经 BI 履约ID 匹配明细。
2. 「实时动态口径」= 阶段 A（rr_sheet_row 动态源 + BDMS 手动按钮刷新，无定时任务）。
3. 待 Rex 进一步确认：阶段 A 首个刷新目标账期（建议 202611，已在生产落库）与前端按钮位置。

## 6. 变更记录

| 日期 | 版本 | 内容 |
|---|---|---|
| 2026-12-14 | v1.0 | 初稿，待审核 |
