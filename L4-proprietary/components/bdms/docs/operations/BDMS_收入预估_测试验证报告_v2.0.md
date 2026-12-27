# BDMS 收入预估 · 测试验证报告（v2.0）

> 验证时间：2026-12-24 13:20（生产服务重启后）｜验证方式：真实 HTTP + 文件读回

## 1. 测试范围与结论

| 类别 | 用例数 | 结果 |
|---|---|---|
| ones_adjust 纯函数（匹配/取消/跨年/重排/未来约束） | 14 | ✅ 全绿 |
| adjust 仓库层（source 隔离/幂等/逐月/overview） | 6 | ✅ 全绿 |
| supplement 仓库层 | — | ✅ |
| 合并导出（4-sheet/调整列/双口径） | 1+ | ✅ |
| forecast 仓库/核心/API/E2E/导出 | — | ✅ |
| **合计（本次回归）** | **98 passed, 1 deselected** | ✅ |

## 2. 生产环境真实 HTTP 验证（127.0.0.1:8000）

| 端点 | 期望 | 实测 |
|---|---|---|
| `/api/forecast/combined-overview?period=202611` | adjust 839 行 | ✅ line_count=839，DUE 21,050,063 |
| 同上 | combined_adjusted DUE | ✅ 105,890,761 |
| `/api/forecast/combined-monthly?period=202611` | adjusted 逐月字段 | ✅ adjusted_due_total=105,890,760.71，pipeline=85,826,351.2 |
| 同上 | 11月/12月 | ✅ 13,681,529 / 29,533,931 |
| `/api/forecast/supplement-lines?source=ones_adjust` | 调整明细 | ✅ total=839 |
| `/api/forecast/combined-export?period=202611` | 下载 Excel | ✅ HTTP 200，37,222 bytes |
| `/forecast` 页面 | 四口径按钮+下载按钮 | ✅ fc-basis-adjusted、下载按钮文案均存在 |

## 3. 下载 Excel 文件读回验证

| Sheet | 检查项 | 实测 |
|---|---|---|
| 汇总 | 表头 | ✅ 财报/ONES补充/ONES调整/合并/调整后合并 |
| 汇总 | 调整后合并 DUE | ✅ 105,890,760.71 |
| 动态逐月合并 | 表头 | ✅ 合并/调整后 双列 |
| 动态逐月合并 | 合计 | ✅ 191,717,111.91（合并=调整后，守恒） |
| ONES补充明细 | 行数 | ✅ 524 |
| 人工与红冲清单 | 非 DUE 项 | ✅ 跨年/占位/红冲 |

## 4. 关键守恒校验

```
合并 DUE 107,595,606.05 + pipeline 84,121,505.86 = 191,717,111.91
调整后 DUE 105,890,760.71 + pipeline 85,826,351.20 = 191,717,111.91 ✅ 守恒
差额 = 跨年移出 1,704,845.34（DUE→pipeline），无净增净减
```

## 5. 财报不可变性验证

| 检查项 | 实测 |
|---|---|
| report 行数（202611） | 39,544（调整前后一致） |
| report DUE 金额 | 102,950,765.06（未变） |
| adjust 行 source | 全部 `ones_adjust`（独立覆盖层） |
| 重跑幂等 | 删除 0→写入 0（dry-run）/ 839 行重跑一致 |

## 6. 数据现状说明

- ONES 全量 109,153 行，BI-履约ID 非空 15,600；命中财报 14,866（37.6%）+ 合同号兜底 4,597 → 49.2%。
- 命中行中「预估交付完成日期」非空 14,239、「异常/变更备注」非空 559。
- 历史交付（< 账期月）不回填重排（未来约束），故仅 839 行产生调整。
- **注意**：ONEXS 数据刷新后需重跑 `persist_ones_supplement.py` + `persist_ones_adjust.py`（见操作手册 §8）。

## 7. 环境

- 生产服务：launchd com.bdms.server @ 127.0.0.1:8000（PID 32087，重启于 13:20）
- 数据库：`data/bdms.db`（备份 `data/bdms.db.bak.20261224_1145`）
- 回归：`pytest tests/test_ones_adjust.py tests/test_adjust_repository.py tests/test_supplement_repository.py tests/test_forecast_repository.py tests/test_combined_exporter.py tests/test_forecast_api.py tests/test_forecast_core.py tests/test_forecast_e2e.py tests/test_forecast_export.py`
