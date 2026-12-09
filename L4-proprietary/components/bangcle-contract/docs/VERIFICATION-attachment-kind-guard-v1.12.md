# VERIFICATION — 附件分类器强结构保护 v1.12

> 驱动：最新一批人工审批单 891426（泰康基金正式采购合同）被误判续约确认函，
> 引擎漏报人工 4 个实质问题、错给「无异议/同意」。
> 上游：DESIGN-INCREMENT-attachment-kind-guard-v1.12.md。

## 修复验证

| 场景 | 修复前 | 修复后 |
|---|---|---|
| 891426 正式采购合同（48k 字，9 强结构，含邮箱+「顺延」） | renewal_confirmation（三项豁免）→ 同意/无异议 | **contract**（全量核查）→ **退回补充** |
| 890834 续约确认邮件 | renewal_confirmation | renewal_confirmation（保持） |
| 890777 报价邮件代合同 | email_as_contract | email_as_contract（保持） |
| 合同正文孤立邮箱 | is_email=True | is_email=False |
| 普通正式合同 | contract | contract（保持） |

- 新增测试：tests/unit/test_attachment_kind_guard_v112.py（5 用例）
- 全量：532 passed / 2 既有环境失败（企微在线断言，非本改动）；v1.8 分类既有用例全保持
- 真实三单重跑：891419 同意 / 891426 退回补充（修正）/ 891074 退回补充待人工，方向与人工一致
- 对比落盘：data/reports/comparison-20261209-latest-batch.md

## 环境限制
本次 ONES CDP 未连接，R1/R1b/R4 显式降级；人工批注依赖 ONES 的 SSXM 追溯未产出（非逻辑缺陷）。
