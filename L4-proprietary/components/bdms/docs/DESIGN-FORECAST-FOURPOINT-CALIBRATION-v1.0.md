# DESIGN — 收入预测四点深核改造 v1.0

- 日期：2026-12-26
- 提出：Limin（2026-12-26 11:xx 四点要求）
- 范围：revenue_forecast 模块（调整层 / 补充层 / 五段展示），**不改财报层 report 行**
- 账期：202611，forecast_year=2026
- 前置口径：④「推迟到 2027+ 移出」维持现状（Limin 暂行拍板），本次仅**新增对称的调增规则**，不改既有移出

## 0. 实测事实（改造前基线，单位万元）

| 项 | 现状值 | 来源/算法 |
|---|---:|---|
| ① 已确收 | 12,987.25 | report `actual_ytd`（预算执行表 AD 列 1-11 月确收），权威缩放 |
| ② 预计确收（净） | 2,071.14 | 剩余义务法 `min(12月预计AA, max(0,I−J−AD))`；毛 2,649.85 − 已提前抵扣 578.71 |
| ③ 已确收调整 | −54.79 | 预算执行表 AR「2026消失金额」，符号负 |
| ④ 预计确收调整 | −1,267.29 | adjust_cross_year 移出 105 行 + adjust_month |
| ⑤ ONES 新增 | 467.50 | ones_supplement 716 行 |
| 五段合计 | 14,203.81 | |
| IN_PIPELINE（未入合计） | 8,411.21 | report dyn_counted |
| FUTURE_YEAR amount_future（未入合计） | 6,484.91 | report amount_future，原排 2027+ |

**去重核查结论（Limin 第 1 点）**：已确收完（AD≥I−J）但 12 月预计仍列 AA 的 249 行 / 毛 566.90 万，
被剩余义务法 cap 为 net=0，**当前不重复计入**。②无需新增去重代码；本次将该校核固化为回归断言。

## 1. 改造点

### 点1（财报层去重）—— 固化校核，不改算法
- 结论：剩余义务法天然去重；新增测试断言「AD≥I−J 的行 net 必为 0」。
- 新增页面桥接说明（见点4）：展示 全年预算 → 已确收 → 剩余预计 的桥，消除②偏小的观感。

### 点2（调整层三规则）
| 规则 | human_review 标记 | 净效应（④段） |
|---|---|---|
| 2a 年内到期 ONES 显示本年不能交付 | `adjust_month:M`（年内重排，已实现）；跨年走 `adjust_cross_year` | 重排/移出，已实现 |
| 2b **原排年度后，ONES 显示本年可交付 → 调增** | `adjust_early:YYYY-MM-DD`（**新增**） | **+amount_future**（移入 2026） |
| 2c 年内到期遇终止协议 | `adjust_cancel:*`（已实现）+ 财报 AR③ | −amount_future，已实现 |

**2b 精确触发口径**（防误把历史日期当调增）：
- report.dyn_category == `FUTURE_YEAR`（财报判定原排 forecast_year+1 及以后）；
- report.amount_future > 0（有金额载体）；
- 匹配到 ONES（BI-履约ID 精确优先，合同号+标题兜底）；
- ONES 有效交付日 = `est_deliver`（空则 `est_accept`），满足
  `账期月末 < 交付日 ≤ forecast_year-12-31`（202611 → 2026-12-01..31）；
- 无取消/终止备注。
- 产出 AdjustLine：dyn_category=`DUE_2026`，dyn_month=交付月，**amount=amount_future**，
  original_amount=0.0（原在 2026 口径为 0），confidence=`med`。
- 五段聚合：`adjust_early:*` → ④ 段净效应 = `dyn_counted − amount_future = amount_future − 0 = +amount_future`。
- 实测候选：**167 行 / 682.08 万**（XSZS2508040552 等）。

### 点3（补充层缺失交付日期）
- 在 `supplement_lines` 占位分支新增判别：有方法、非 fail-closed、非 multi_sub_split，
  但 `recognize_revenue` 返回空且**无 est_deliver 且无服务期(end)** →
  human_review=`missing_deliver_date`（独立标记，区别于 future_period）。
- 落 IN_PIPELINE 占位行（金额 0，键不静默消失），basis 注明「需补预估交付完成日期」。
- 页面人工清单对该标记显示醒目提示「⚠ 需补预估交付完成日期」。

### 点4（BDMS 全口径总览）
- 五段主表下方新增「截止统计当天·预计确收全口径」桥接条：
  - 五段合计（本年确认口径） 14,203.81
  - ＋ IN_PIPELINE（已签约未排定，本年） 8,411.21
  - （列示但不计入本年）跨年移出 1,267.29 / FUTURE_YEAR 原排次年 6,484.91
  - **本年预计确收总额** = 五段合计 + 本年 IN_PIPELINE
  - ② 桥接：全年预算 14,633.64 → 已确收 12,987.25 → 剩余预计 2,071.14（②③④⑤调整）
- 新增后端接口字段（复用 fivepart + 既有 combined 聚合，不新建口径表）。

## 2. 守恒与回归
- 金额一律元，展示折万元。
- 调增/调减在④段对称，金额守恒可审计；调增不触碰 report。
- repredict 幂等：DELETE+INSERT 仅 ones_adjust / ones_supplement。
- 新增/更新测试：ones_adjust（adjust_early 正/反/历史日期/取消排除）、
  fivepart（adjust_early 聚合符号）、supplement（missing_deliver_date）、
  summary_expect（去重 net=0 断言）。
- 验收：核心 pytest 全绿 + 真实 HTTP（fivepart / expect-detail / export / 页面 200）+ repredict 重跑。

## 3. 不做
- 不改④移出逻辑、不改 report 行、不改财报导入。
- 不把 IN_PIPELINE 并入五段（五段仍=本年确认口径），仅在全口径桥接条单列。
