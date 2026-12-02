# VERIFICATION：R4 合同性质驱动的关联履约追溯（contract-lineage）v1.0

- 验收日期：2026-12-02
- 对应设计：DESIGN-DETAIL-contract-lineage-r4-v1.0
- 触发：Rex 手工处理 5 张 757 单后的黄金标注（OA 真实审批链）

## 验收结论：✅ 通过（对照 DESIGN §5 验收标准逐项）

| 验收项 | 结果 | 证据 |
|---|---|---|
| 单测：renewal 空档 27 天 | ✅ | `test_renewal_gap_27_days`：verdict=异常、消息含「27 天」 |
| 单测：renewal 缺新日期转人工 | ✅ | `test_renewal_missing_new_start_manual`：人工 finding、verdict≠正常 |
| 单测：termination 异常报备 | ✅ | `test_termination_abnormal_report`：含 SSXM+交付处置中 |
| 单测：termination 无维保日期不伪造 | ✅ | `test_termination_no_license_date_manual`：消息不含伪造日期 |
| 单测：framework 列订单 | ✅ | `test_framework_amendment_lists_orders`：含 SSXM 订单、verdict=关注 |
| 单测：new 不阻断 / ONES 失败 fail-closed / cross_agent 排除 POC | ✅ | 14 项单测全过（0.02s，不触网） |
| 全量回归 | ✅ | 417 passed, 2 skipped（原 403 + R4 14，无回归） |
| E2E 890406 空档 27 天 | ✅ | remark 实出「原授权/维保至 2026-12-04，新合同 2027-01-01 起，中间空档 27 天」 |
| E2E 888141 异常报备 | ✅ | remark 实出「XSZS2412241148→SSXM-2024-1225-4144 存在【异常报备】…（交付处置中）」 |
| E2E 889554 框架关联订单 | ✅ | remark 实出「关联 8 个订单项目（SSXM-2025-1127-3642…）」 |
| E2E 889424/890403 新签不阻断 | ✅ | 无 R4 段，审批建议不变 |
| 5 份备注机器校验 | ✅ | check_answer_contract.py 全 PASS（时间戳+溯源链门禁） |

## 与 Rex 手工意见对齐核对（黄金标注复盘）

- 888141 终止：R4 命中「异常报备·交付处置中」→ 与手工「已交付未验收（代理商原因）」一致；
  服务期限 ONES 无数据 → 转人工（手工依据原合同，正确未伪造）；跨代理商 → 人工提示
  （奇安信项目名不含最终用户全称，名称检索天然漏，已注明）。
- 890406 续约：R4 空档 27 天 = 手工「维保至 26.12.04 vs 27.01.01 起」自动复现。
- 889554 框架补充：R4 列 8 个关联订单 + 条款一致性转人工 = 手工「支付条款位置/报价清单/服务期核对」。

## 遗留 / 不做（DESIGN §6）

- 财务批注（标准价/折扣/毛利）由 OA 既有系统自动挂，R4 不重复。
- 维保日期 ONES 缺失一律转人工，不用本单服务期反推。
- 跨代理商只做「已交付未验收/异常报备」提示（排除 POC），不判定法律连带。

## v1.1 续约名称反查 fallback（2026-12-02，真实单 890495）

| 验收项 | 结果 | 证据 |
|---|---|---|
| 单测：漏填原合同号→名称反查命中+回收 XSZS+空档 | ✅ | test_renewal_missing_contract_no_name_fallback（3712 / XSZS2511190934 / 1 天 / 关注 / 人工确认） |
| 单测：仅召回 POC→回落人工 | ✅ | test_renewal_fallback_excludes_poc：无 fallback finding、verdict=未知 |
| 单测：零命中→回落人工不伪造 | ✅ | test_renewal_fallback_no_hit_manual：verdict=未知 |
| 确定性 | ✅ | 真实 890495 连跑 2 次结果一致；选定 SSXM-2025-1203-3712（非误选一年前 1825） |
| 全量回归 | ✅ | 420 passed, 2 skipped |
| E2E 890495 | ✅ | 结论「退回补充（待人工复核）」，R4=关注，候选 3712+次优 2 个；机器校验 PASS |
