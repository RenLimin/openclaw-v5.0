# BDMS 确收分析 — 操作手册（v2.2）

> 2026-12-01 更新：确收导入链路已合并（宽表单一摄取 + 语义表投影，见 DESIGN-DETAIL-IMPORTER-MERGE-v1.0）；`adj_plan/adj_actual` 与 Excel 一致（公式缓存值）。
> 验收入口：`http://127.0.0.1:8100/revenue-analysis`（专用验收服务，最新代码；8000/8800 为旧服务勿混用）。

## 1. 页面布局（自上而下）

| 区块 | 内容 | 数据来源 API |
|---|---|---|
| 账期操作 | 账期下拉 / 模式（auto·read·regenerate）/ 生成按钮 / 导出按钮 / 源文件就绪标志 | `/api/revenue-analysis/periods`、`sources/{period}`、`generate`、`export` |
| 实时进度条 | 分步 + 百分比（响应 >10s 自动展示） | `/api/revenue-analysis/progress/{job_id}` |
| KPI 卡片 ×6 | 锁定合计 / 动态合计 / 差异（元 → 万元）/ 自动归因行数 / 待人工行数 / 规则·人工冲突行数 | `summary/{period}`、`attribution/{period}` |
| 双口径汇总 | 锁定预算 / 动态预估 / 差异表 | `summary/{period}` |
| 预算趋势分析 | 分类 / 标签 / 合计（已是万元直渲染）/ 人工审核标记 | `trend/{period}` |
| 偏差归因 | 全部触发行 / 仅待人工 / 仅冲突（下拉过滤） | `attribution/{period}` |
| 分桶分布 | 预算填报/趋势分桶 + 来源分布 | `buckets/{period}` |
| Q4 预警清单 | 预警行 | `alerts/{period}` |

## 2. 标准验收步骤（逐一核对）

1. 打开 `http://127.0.0.1:8100/revenue-analysis`，确认「源文件就绪 ✅」标志（缺失显示「⚠️ 源文件缺失（将 fail-closed）」）。
2. 账期默认取最新（倒序第一个）。**验收 202609**（真实验收期次，保持默认）。
3. 模式选 `auto`，点「生成 / 读取」→ 观察进度条走完 → 状态显示「✅ 数据就绪」。
4. 核对 6 张 KPI 卡：锁定合计 / 动态合计 / 差异数值与双口径汇总表一致；金额单位均为「万」。
5. 「预算趋势分析」核对 19 行模板口径（模板标题 vs 实际行数为已知遗留口径问题，见 §5）。
6. 「偏差归因」下拉切「全部 / 仅待人工 / 仅规则·人工冲突」三态渲染正常。
7. 「分桶分布」有数据；「Q4 预警清单」有行。
8. 点「导出 Excel」→ 进度条完成 → 点「下载报告」链接，文件正常下载打开。
9. 切账期到 **202606**（合并链路投影数据：budget 8985 / plan 36397 / monthly 264 / performance 125；adj_plan/adj_actual 为 Excel 缓存值），同样执行生成与核对——验证新链路数据可用。
10. 任一步异常：记下编号回报，勿继续操作（勿点 regenerate 覆盖 202609 数据）。

## 3. 模式说明

- `auto`：有数据则读，无则生成（幂等，默认）
- `read`：只读，无数据直接报错
- `regenerate`：强制重算（**对 202609 慎用**，会覆盖现有人工核实结果）

## 4. 数据血缘（2026-12-01 合并后）

```
源 xlsx → 宽表 rr_sheet_row（单一解析，data_only 读公式缓存值）
        → RevenueSemanticProjector 投影 4 表（budget_exec/plan_draft/monthly_summary/performance_summary）
        → revenue.db（旧消费端零改动；旧 v1 双解析仅作显式后备）
```

## 5. 已知遗留（待 owner 裁定）

- 趋势「模板标题 19 行 vs 实际 15 行」口径问题（涉及模板/config/service/exporter，另案处理，不阻塞本手册验收）
- 202609 早期测试集与历史 job 清理待授权；`ra_bucket` 202606 regenerate 填充待操作

## 6. 变更历史

| 版本 | 日期 | 变更 |
|---|---|---|
| v2.2 | 2026-12-01 | 新增确收分析验收步骤；记录合并链路血缘与 adj Excel 口径 |
| v2.1 r1 | 2026-09-28 | 初版（安装/启动/5 场景/故障排查/FAQ） |
