# BDMS 第二轮精简 · 人工验收测试文档

> 日期：2026-12-18 ｜ 验收端口：**http://127.0.0.1:8000** ｜ 服务：`com.bdms.server`（launchd）
> 提交链：`566bc00`（POB 截止日修复）→ `1266583`（第一轮组件精简）→ `7b426b7`（第二轮精简）
> 库：40 张表 / 1,781,170,176 字节 ｜ 全库无 E2E 测试数据
> **自测状态：全部测试点已由助理自测通过（25/25，2026-12-18 20:30）**

---

## 0. 验收前准备

| 项 | 值 |
|---|---|
| 服务地址 | http://127.0.0.1:8000 |
| 健康检查 | `GET /api/health` → `{"status":"ok","component":"bdms-web"}` |
| 驾驶舱截止日 | `2026-12-18`（当天，非冻结的 2026-10-23） |
| POB 总义务数 | 15283 |
| 确收账期数 | 22（202611 … 202402） |

---

## 1. 页面矩阵（必验）

| 页面 | 期望 | 实测 | 自测 |
|---|---|---|
| `/` 经营驾驶舱 ✅ | 200 | ✅ 200 |
| `/revenue` 确收汇总 ✅ | 200 | ✅ 200 |
| `/revenue/compare` 对比分析 ✅ | 200 | ✅ 200 |
| `/forecast` 收入预估 ✅ | 200 | ✅ 200 |
| `/revenue-analysis` 确收分析 ✅ | 200 | ✅ 200 |
| `/master-data` 交付基础数据 ✅ | 200 | ✅ 200 |
| `/settings` 系统设定 ✅ | 200 | ✅ 200 |
| `/cockpit` ✅ | 302 → `/` | ✅ 302 |
| `/overview` ✅ | 404（已下线） | ✅ 404 |
| `/report` ✅ | 404（已下线） | ✅ 404 |
| `/dashboard` ✅ | 404（已下线） | ✅ 404 |

**人工操作**：浏览器逐一点开 7 个保留页，确认都能打开且标题正确；
再手动输入 `/overview` `/report` `/dashboard`，确认显示 404（而非空白页/报错页残留）。

---

## 2. 侧边栏导航（只保留真正有用内容）

期望结构（4 组 7 项，实测一致）：

```
概览            → 经营驾驶舱（/）
确认收入管理    → 确收汇总（/revenue）· 对比分析（/revenue/compare）
                收入预估（/forecast）· 确收分析（/revenue-analysis）
基础数据管理    → 交付基础数据（/master-data）
系统            → 系统设定（/settings）
```

**验收点**：
- [ ] 侧边栏**无**「系统概览」「交付月报」「统计看板」入口
- [ ] 侧边栏无死链（点击每项都能打开）
- [ ] 点击各项，内容区标题与导航一致

---

## 3. 各页面功能验收

### 3.1 经营驾驶舱（`/`）
- [ ] 顶部标题「经营驾驶舱」
- [ ] 5 张总览卡 + KPI 15 行正常渲染
- [ ] 截止日显示 `2026-12-18`（**关键回归点**：此前冻结在 2026-10-23）

### 3.2 确收汇总（`/revenue`）
- [ ] 月份下拉有 22 个账期（202611 起）
- [ ] 明细表有数据、金额右对齐
- [ ] 导入/导出按钮可用

### 3.3 对比分析（`/revenue/compare`）
- [ ] 月份下拉正常加载（**本轮修复**：原指向已删 `/api/report/months`）
- [ ] 选 202611 能出对比数据

### 3.4 收入预估（`/forecast`）
- [ ] 账期切换正常
- [ ] KPI / 明细渲染无 JS 报错

### 3.5 确收分析（`/revenue-analysis`）
- [ ] **无**「生成交付月报」引导块/按钮（已删）
- [ ] **无**任何「交付月报」字样
- [ ] 有「生成 / 读取」按钮，能触发任务
- [ ] 无账期时显示引导提示（非静默失败）
- [ ] 控制台无 JS 错误

### 3.6 交付基础数据（`/master-data`）
- [ ] 枚举表渲染正常

### 3.7 系统设定（`/settings`）
- [ ] 「确收账期」卡片显示 22 个账期（**本轮修复**：原指向已删 `/api/report/months`）
- [ ] 卡片标题为「确收账期」（非「可用月份」）

---

## 4. 接口矩阵（可用 curl 复验）

```bash
B=http://127.0.0.1:8000
# 应 200
for a in /api/health /api/revenue/months /api/revenue-analysis/periods \
         /api/revenue-analysis/sources/202611 /api/revenue-analysis/summary/202611 \
         /api/forecast/overview /api/revenue/compare/202611 \
         /cockpit/api/overview /cockpit/api/health; do
  echo "$(curl -s -o /dev/null -w '%{http_code}' $B$a)  $a"
done
# 应 404（已删端点）
for a in /api/report/months /api/dashboard/overview; do
  echo "$(curl -s -o /dev/null -w '%{http_code}' $B$a)  $a"
done
```

| 端点 | 期望 | 实测 | 自测 |
|---|---|---|
| `/api/revenue-analysis/sources/202611` ✅ | 200，仅含 `has_budget/has_draft` | ✅ `{"available":true,"has_budget":true,"has_draft":true}` |
| `/api/revenue/months` ✅ | 200，22 个月 | ✅ |
| `/api/report/months` ✅ | 404 | ✅ |
| `/api/dashboard/overview` ✅ | 404 | ✅ |

**验收点**：`/sources` 响应里**不得**再出现 `has_delivery_report`、`delivery_report_generated_at`。

---

## 5. 本轮契约变更（需确认）

**A3 门移除**：确收分析（ra）不再要求「先编制交付月报」。
- 背景：交付月报模块已于 `1266583` 下线，原 A3 门（2026-11-30 设立）会永久失败。
- 现状：ra 仍对**预算执行表 / 计划确收底稿缺失** fail-closed（缺数据明确报错，不伪造可生成状态）。
- 可回滚：变更集中在 `engine.py` / `service.py` / `web/api.py`，注释标明原因。

**验收点**：
- [ ] 用 202611 生成确收分析能成功（有预算表 + 底稿）
- [ ] 缺宽表数据的账期（如 202609 空库）报错明确：`202609 宽表数据缺失: 预算执行表=0 底稿=0`

---

## 6. 回归证据（已自动验证）

| 项 | 结果 |
|---|---|
| 浏览器回归（Playwright 真实 Chromium） | **20/20 通过** |
| 全功能验收自测（本次，25 点） | **25/25 通过** |
| 定向测试 cockpit+a3_gate+settings+integration+weekly_importer | **131 passed** |
| 定向测试 revenue+forecast+master_data+validator | **58 passed** |
| 全量 pytest（排除 2 个既有失败） | 既有失败非本轮引入（改动前代码同样失败） |
| 资产统一门禁 | PASS（清单自动重生成入提交） |

**已知既有失败（非本轮引入，供参考）**：
- `tests/test_revenue_analysis_service.py::test_trend_rows_19` — 缺 `tmp/202609_with_trend_cols.xlsx` 预处理件
- `tests/test_revenue_engine_merge.py::test_import_source_wide_merge` — 缺 `revenue_recognition` 模块

---

## 7. 验收结论

- [ ] 第 1~5 节全部通过
- [ ] 无残留已下线页面 / 菜单 / 路由 / 按钮
- [ ] 无死链、无 JS 报错、无 4xx/5xx 接口调用

验收人：______________　日期：______________
