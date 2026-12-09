---
title: OA 销售合同审批工作流 —— 资产能力详情（单表版）
layer: L4
domain: contract
asset_id: bangcle-contract
asset_type: workflow
version: v1.11
updated: 2026-12-09
---
# OA 销售合同审批能力详情（v1.11）

**资产**：`bangcle-contract` · **类型**：`workflow`（工作流；预定义固定步骤链，非自主 agent） · **层**：L4 专有业务 / contract · **权威**：overlap
**调用**：`python3 cli/contractctl.py oa-approval [--requestid <rid>] [--contract-file <f>] [--out-dir <d>]`（触发词「处理OA销售合同审批」经 contract-manager-expert 技能路由）
**前置**：OA 会话有效 · ONES CDP 实时可访问（R1/R1b/R4 fail-closed）· 原文可缺（缺则转人工）· 本机直连 `NO_PROXY=*`
**输出**：`data/reports/` 下 `remark-<rid>.md`（可贴 OA，含人工风格审批意见）+ `contract-review-<rid>.md` + `clauses-<rid>.json` + `approval-summary.json`
**边界**：OA 全程只读（不审批/不退回/不转发，写操作人工闸）；数据源不可用=显式 degraded，不伪装无风险

## 执行子步骤（输入 → 处理 → 输出，全链同表）

| 步骤 | 名称 | 输入 | 处理 | 输出 | 调用其他资产 |
|---|---|---|---|---|---|
| 0 | 入口 | CLI 参数（requestid/contract-file/out-dir）+ OA storage_state | 解析参数、校验会话、调 `run_approval()` | 进入主链、输出目录就绪 | — |
| 1 | 发现待办 | workflowid=757 + 有效会话 | `todo.discover_todos()` 读待办列表 XHR（指定 requestid 则跳过） | TodoItem[]（requestid/标题/时间） | 🔗泛微 OA |
| 2 | 捕获单据 | requestid | `oa_workflow_ones.py --capture`（raw 已存则幂等跳过） | raw/<rid>/{xhrs.json, body.txt} | 🔗泛微 OA（CubeClient，API→浏览器兜底） |
| 3 | 解析订单表单 | raw 目录（body+xhrs） | `oa_form.parse_order_form()` 抽合同名/金额/甲方/最终用户/服务期/概算 billid/分项 | OrderForm（单张失败不中断整批） | — |
| 4-R1 | 履约义务核查 | OrderForm | ONES 实时四态核对（fail-closed：查无=未收录≠正常） | r1{verdict, obligations, missing} | 🔗ONES（CDP GraphQL） |
| 4-R2 | 概算一致性 | 概算 billid + 金额 | 按 billid 对账（允许超，仅提醒） | r2{verdict, total_actual, diff} | 🔗泛微 OA 概算卡片 |
| 4-R1b | 历史交付盘点 | 合同 / 最终用户 | 查异常/应交未交/应验未验/验收异常 | history_delivery | 🔗BDMS dr_sheet_row 快照 |
| 4-R4 | 关联履约追溯 | 合同名 / body | 判性质（终止/续约/补充/框架/新签）→沿原合同 XSZS→ONES 项目追溯授权维保/空档/追认候选/跨代理商两级验收 | lineage{nature, adv_*}；硬异常抬升 verdict | 🔗ONES |
| — | 降级处理 | 任一数据源不可用 | 记 degraded[]，不伪装无风险 | degraded 列表 | — |
| 5 | 原文获取与分类 | `--contract-file` 或 OA 附件元信息 | 下载→`classify_attachment_kind`（正式合同/续约确认函/邮件代合同/其他）→扫描件本地 OCR | ctext + attachment_kind（失败降级 other，不外发） | 🔗泛微 OA 附件、🔗本地 tesseract OCR |
| 6 | 固定核查 L1/L2 | OrderForm + body + ctext + non_contract_kind | `checks.run_fixed_checks()` 确定性规则（合同编号/服务期/授权邮箱/最终用户表/版本一致/分项覆盖/负向冲减/验收…）；非正式合同豁免授权邮箱/最终用户表/版本一致三项 | CheckResult{check_id, level∈block\|warn\|manual, message, evidence, source}[] | — |
| 7 ⭐ | 条款拆解与风险点（v1.11：**有原文即解析，不限附件类型**；无原文才转人工） | 任意类型原文（正式合同/续约确认函/邮件代合同/其他）；补充协议走 amendment 模式 | `_build_contract_review()`：受控库 22 条风险扫描 + 条款拆解（类别·法条·摘要·问题·建议）+ 必备条款缺失判定（confirmed_absence/extractor_missed）+ 标的参照；每条挂法条+原文证据，禁外造 | clauses + risk_points → contract-review-<rid>.md、clauses-<rid>.json | 🔗L3 contract-management（CHECK_RULES 受控库）、🔗product-kb |
| 8 | 结论推导与备注渲染 | form + checks + R1/R2/R1b/R4 + clauses/risk_points + lineage + degraded | `derive_verdict()` fail-closed（block→退回补充；无 block 有 manual→待原文/待人工复核；否则同意）→ `human_opinion()`（v1.10 人工风格业务判断短句）→ `render_remark()` | ⭐remark-<rid>.md（审批意见+核查清单+条款风险段，有原文即显示） | — |
| 9 | 整批汇总与门禁 | 各单结果 | 统计 block/warn/manual/风险分布 → 过应答契约门禁（不过不交付） | approval-summary.json + 终端简报 | 🔗L2 check_answer_contract.py |

## 版本演进

- v1.10：remark 顶部新增人工风格「审批意见」段（黄金 5 单拟合 5/5）
- v1.11：步骤 7 条款拆解/风险点「有原文即解析」，续约确认函/邮件代合同不再跳过（v1.8 限类型废止）
- registry：`type: workflow`（2026-12-09，提交 3af5c27）
