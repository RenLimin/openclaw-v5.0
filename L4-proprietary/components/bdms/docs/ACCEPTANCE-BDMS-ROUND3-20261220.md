# BDMS 第三轮人工验收测试文档

> 日期：2026-12-20 ｜ 验收端口：**http://127.0.0.1:8000** ｜ 服务：`com.bdms.server`（launchd）
> 设计：`DESIGN-DETAIL-ACCEPTANCE-ROUND3-v1.0.md`
> **本轮验收范围（owner 2026-12-20 定稿，仅 3 项功能）**：
> 1. 收入管理（改名）：财报数据展示 + 导入（唯一入口，留存系统）
> 2. 收入管理：对比分析（财报数据本身环比/同比）
> 3. 收入管理：收入预测（数据源1=财报；数据源2=ONES 动态，增量/全量同步）
> 其余功能（驾驶舱/确收分析/基础数据/系统设定）放后续人工验收轮次。
> **自测状态：全部测试点已由助理自测通过（2026-12-20）**

---

## 0. 验收前准备

| 项 | 值 |
|---|---|
| 服务地址 | http://127.0.0.1:8000 |
| 健康检查 | `GET /api/health` → `{"status":"ok","component":"bdms-web"}` |
| 确收账期数 | **28**（202611 … 202402） |
| ONES 数据源 | 签约项目统计缓存（ones_exports）→ provider-status `ready` |

---

## 1. 功能一：收入管理（财报数据展示 + 导入）

### 1.1 改名验收
- [ ] 侧边栏组名 = **收入管理**（非「确认收入管理」）
- [ ] 页面标题 = **财报数据展示**（非「确收汇总」）
- [ ] 全仓无「确认收入管理」残留（grep 验证）

### 1.2 财报数据展示
- [ ] 月份下拉有 **28** 个账期（202611 … 202402）
- [ ] 明细表有数据、金额右对齐
- [ ] 导出按钮可用（`GET /api/revenue/export/{month}`）

### 1.3 导入（唯一入口，留存系统）
- [ ] 导入按钮可用（`POST /api/revenue/import`）
- [ ] 导入后数据落盘 `budget_exec*`/`plan_draft*`/`monthly_summary`/`performance_summary`
- [ ] 按 period 幂等覆盖（同账期重导不重复）
- **契约**：财报数据**仅在本页导入并留存系统**；对比分析/收入预测/确收分析均引用落盘数据，**不重复建设导入**。

---

## 2. 功能二：对比分析（环比 / 同比）

### 2.1 环比（MoM）
- [ ] `/revenue/compare` 页有「环比 / 同比（财报数据本身）」卡片
- [ ] 选 202611 → 环比基准 202610，显示递延/新签/合计的计划/实际 Δ + 变化率
- [ ] 数值抽查（2026-12-20 实测）：合计计划 Δ -261505（-1.9%）、实际 Δ +23515589

### 2.2 同比（YoY）
- [ ] 选 202611 → 同比基准 202511，显示递延/新签/合计的计划/实际 Δ + 变化率
- [ ] 数值抽查（实测）：合计实际 Δ +6115190（+35.1%）

### 2.3 双源核验（保留为临时功能）
- [ ] 原「对比设置 / 对比结论 / 逐项明细」仍在（程序 vs 手工报表核验）
- [ ] 注：owner 拍板此功能为**临时**，BDMS 功能完善后可清理

---

## 3. 功能三：收入预测（数据源1 + 数据源2）

### 3.1 数据源1（财报最新一期 + 预算计划）
- [ ] `/forecast` 页 overview：锁定（预算计划）、动态、实际、gap 正常渲染
- [ ] 锁定口径 = 财报预算执行表；动态口径 = 财报底稿（金额权威=财报）
- [ ] 2026-12-20 实测：锁定 146,336,387、动态 171,715,503、实际 129,872,458、gap +25,379,116

### 3.2 数据源2（ONES 动态获取）
- [ ] `GET /api/forecast/provider-status` → `{"part_b":{"name":"ones","status":"ready"}}`
- [ ] 点击刷新（`POST /api/forecast/refresh {"period":"202611"}`）→ ONES 日期重算动态口径
- [ ] 实测：matched/updated = 20749 行，source='ones'；DUE_2026 13076 行 114.7M、IN_PIPELINE 7673 行 57.0M

### 3.3 增量 / 全量同步策略
- [ ] **源1 无变更**（forecast_period.source_file 不变）→ 再次 refresh 只做**增量**（行数不变 20749，字段更新）
- [ ] **源1 变更**（新财报上传）→ upload 全量重建（save_result DELETE+重插），ONES 日期随后重算覆盖
- [ ] ONES 不可用时 fail-closed（provider-status not_configured，页面提示），不静默降级

---

## 4. 接口矩阵

```bash
B=http://127.0.0.1:8000
# 应 200
for a in /api/health /api/revenue/months /api/revenue/compare-trend/202611 \
         /api/forecast/provider-status /api/forecast/overview; do
  echo "$(curl -s -o /dev/null -w '%{http_code}' $B$a)  $a"
done
# 应 400/500（无期/无数据）
curl -s -X POST $B/api/forecast/refresh -d '{"period":"202601"}'
```

| 端点 | 期望 | 实测 |
|---|---|---|
| `/api/revenue/compare-trend/202611` | 200，mom/yoy 结构 | ✅ 200 |
| `/api/forecast/provider-status` | 200，ones=ready | ✅ |
| `/api/forecast/refresh` POST | 200 `{ok:true, matched, updated}` | ✅ 20749 |
| `/api/revenue/months` | 200，28 期 | ✅ |

---

## 5. 回归证据

| 项 | 结果 |
|---|---|
| 新增测试（trend_compare + ones_provider + ones_reroute + forecast_ones_refresh） | **9 passed** |
| 年度路由 + find_revenue_source + summary 隔离 | **22 passed** |
| forecast 全量测试 | **89 passed** |
| 资产统一门禁 | PASS |
| 服务重启 + 全 API 实测 | ✅ |

---

## 6. 验收结论

- [ ] 第 1~4 节全部通过
- [ ] 无「确认收入管理」残留
- [ ] 无死链、无 JS 报错、无 4xx/5xx 接口调用

验收人：______________　日期：______________

---

## 7. 补充说明

- **ONES 映射**（Rex 2026-12-14 裁决不变）：ONES 不提供确收金额，金额权威=财报 col42；
  ONES 提供合同级预估验收/交付/实际结项日期（签约项目统计，覆盖率 79~83%），
  重算动态口径的月份归类（DUE_2026 vs IN_PIPELINE）。
- **未匹配合同**：多为财报侧拆分义务（合同号带 `-N`/`&虚拟N` 后缀，ONES 仅登记母合同）或 ONES 未登记；
  未匹配行保持原财报口径（source='report'）。
- **备份**：`data/backups/bdms_before_ones_refresh_20261220.db`
