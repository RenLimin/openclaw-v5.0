# VERIFICATION — 步骤7 条款拆解/风险点「有原文即解析」v1.11

> 元信息：Jerry 2026-12-09；驱动：Rex 明令「步骤7 重新声明：也需要按照正式合同解析的方式，
> 进行拆解和风险点分析」。
> 上游：`DESIGN-INCREMENT-contract-review-always-on-v1.11.md`、`OUTPUT-SPEC-contract-outputs-v1.0.md`。
> 结论：**6/6 单测通过；全量 527 passed 无回归；v1.8 附件豁免不变；verdict 不变；fail-closed 门禁不受影响。**

## 1. 改动点（两处条件放宽）

| 位置 | 旧（v1.8） | 新（v1.11） |
|---|---|---|
| `orchestrator.py` 4c | `if ctext and _kind.is_contract:` | `if ctext:`（有原文即拆解） |
| `remark.py` render_remark 参数 | `contract_text=bool(ctext) and kind==contract` | `contract_text=bool(ctext)` |

附件类型分类（`classify_attachment_kind`）**保留**，仍用于：
- fixed_checks 对非正式合同的豁免（授权邮箱/最终用户表/版本一致 → pass 非缺失）
- 备注里的附件类型标注

## 2. 验收对照（DESIGN §3）

| 验收项 | 结果 |
|---|---|
| 1. 续约确认函有原文 → 拆解+风险点产出 | ✅ `test_v111_renewal_confirmation_still_reviews`（890834 文本样例 → clauses/risk_points 非空） |
| 2. 邮件代合同有原文 → 拆解+风险点产出 | ✅ `test_v111_email_as_contract_still_reviews`（890777 文本样例） |
| 3. fixed_checks 豁免不变 | ✅ `test_v111_non_contract_fixed_checks_exempt`（三项 pass） |
| 4. verdict 不因附件类型改变 | ✅ `test_v111_kind_does_not_change_verdict`（待原文/待人工复核 语义不变） |
| 5a. 正式合同拆解仍工作 | ✅ `test_v111_normal_contract_review` |
| 5b. 无原文 → 无拆解（转人工不变） | ✅ `test_v111_no_text_no_review` |
| 6. 全量回归 | ✅ 527 passed / 2 既有环境失败（企微在线断言反向，stash 验证非本改动）；v1.9+v1.10 22 passed |

## 3. 与 v1.8 的边界关系

v1.8 限「仅正式合同」的初衷（890834 续约邮件/890777 邮件代合同不被刷假 high、
避免误判「原文缺失」）由 fixed_checks 豁免承接，**不受影响**；条款拆解与风险点
拆的是原文事实，与附件形态无关——本次放宽正是把「拆解」与「形态豁免」解耦。

## 4. 交付物
- 代码：`services/oa/enhance/orchestrator.py`（4c 条件 + remark 参数）
- 测试：`tests/unit/test_contract_review_always_on_v111.py`（6 用例）
- 文档：DESIGN-INCREMENT-v1.11 / VERIFICATION-v1.11 / OUTPUT-SPEC 增补 / SKILL 路由表

## 5. 边界
- 全程只读；附件类型仍写进备注（标注形态不阻断拆解）
- 非正式合同拆解结果正常展示，由人工按附件形态解读（不自动改 verdict）
