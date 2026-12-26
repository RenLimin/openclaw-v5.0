# VERIFICATION — 收入预测四点深核改造 v1.0

- 日期：2026-12-26
- 对应设计：DESIGN-FORECAST-FOURPOINT-CALIBRATION-v1.0.md
- 账期：202611　forecast_year：2026
- 口径基准：金额一律「元」，展示折万/亿

## 1. 改造落点

| 点 | 落点 | 结果 |
|---|---|---|
| 1 去重 | summary_expect 剩余义务法（既有）+ 新增回归断言 | 已全确行 net=0，249 行/566.90 万不重复计入 |
| 2a 年内不能交付调减 | ones_adjust 年内重排 / 跨年移出（既有） | 生效 |
| 2b **调增** | ones_adjust `adjust_early`（新增）+ fivepart 聚合（新增） | 175 行 / **691.96 万** |
| 2c 终止调减 | ones_adjust `adjust_cancel`（既有）+ 财报 AR ③ | 生效 |
| 3 缺交付日期 | ones_supplement `missing_deliver_date`（新增） | 420 行标记（350 确认 70.52 万 + 70 占位） |
| 4 全口径 | service `bridge`（新增）+ forecast.html 桥接卡（新增） | 全口径本年 2.33 亿 |

## 2. 关键数字（repredict 后，202611）

| 项 | 金额 |
|---|---:|
| ① 财报已确收 | 12,987.25 万 |
| ② 财报预计确收（净） | 2,071.14 万 |
| ③ 已确收调整（AR） | −54.79 万 |
| ④ 预计确收调整 | **−575.32 万**（＝−1267.29 跨年移出 +691.96 调增 +0 重排净） |
| ⑤ ONES 新增 | 467.50 万 |
| **五段合计（本年确认口径）** | **14,895.77 万** |
| ＋ 已签约未排期 Pipeline | 8,411.21 万 |
| **全口径本年预计确收** | **23,306.98 万（2.33 亿）** |
| 备注：跨年移出 | 1,267.29 万 |
| 备注：原排次年 | 6,484.91 万（其中提前调入 691.96 万已含④） |
| 缺「预估交付完成日期」 | 420 行 |

## 3. 回归（全绿）

- 核心 134 passed：test_ones_adjust / test_ones_supplement / test_fivepart_aggregation / test_fivepart_api / test_forecast_core / test_supplement_repository / test_adjust_repository / test_summary_expect
- 扩展 88 passed（1 deselected）：test_forecast_api / test_forecast_repository / test_forecast_core / test_summary_period_isolation / test_forecast_e2e / test_revenue_analysis_p7_forecast
- 慢测试：test_forecast_export 3 passed（73.7s）；test_revenue_analysis_p3_inherit_golden 5 passed（62.0s）
- 新增用例：adjust_early 6 例、fivepart 调增/对称 2 例、missing_deliver_date 3 例、去重 net=0 1 例

## 4. 真实 HTTP 验收

| 端点 | 结果 |
|---|---|
| GET /forecast | 200 / 52,100B（桥接卡渲染无 pageerror） |
| GET /api/forecast/fivepart | 200 / 1,926B |
| GET /api/forecast/expect-detail | 200 / 1,144,431B（净 2071.14 万 / 2711 行） |
| GET /api/forecast/actual-adj-detail | 200 / 8,770B（−54.79 万 / 30 行） |
| GET /api/forecast/monthly | 200 / 358B |
| GET /api/forecast/periods | 200 / 661B |
| GET /api/forecast/export | 200 / 3,419,957B |
| POST /api/forecast/repredict | 幂等：两次同值（supplement 716 / adjust 1578） |

注：`/api/forecast/expect-adj-detail` 返回 404 —— **既有缺口**（④段穿透走 supplement-lines 按 source=ones_adjust 过滤，无独立端点）。本次未新增，保持范围。

## 5. 浏览器实测（headless Chromium）

- 桥接卡渲染：五段 1.49 亿 ＋ Pipeline 0.84 亿 ＝ 全口径 2.33 亿；备注与 420 行缺日期提示正确。
- 五段行、④穿透（supplement-lines source=ones_adjust，total=1578，含 early 175）正常。
- console/pageerror：无。

## 6. 交付边界与遗留

- 未改 report 行、未改④移出逻辑、未改财报导入。
- **既存缺口（非本次引入，建议补提交）**：`ones_adjust.py`、`fivepart.py`、`summary_expect.py`、`combined_exporter.py` 四个模块为运行中核心代码但 **git 未跟踪**（`git ls-files` 计数 0、无入库提交）。它们被 service.py/测试实际 import 使用。属仓库债务，需单独决策是否入库。
