# 设计增量 · 合同审批 12-24 差距修复 v1.25

- 日期：2026-12-24
- 基线：
  - `services/oa/enhance/oa_form.py`（OrderForm 解析）
  - `services/oa/enhance/checks.py`（固定核查：party_a_email / acceptance_email_reachability）
  - `services/oa/enhance/orchestrator.py` / `runner.py`（编排链）
  - `services/oa/enhance/remark.py`（remark.md 生成）
  - `L4-proprietary/skills/ones-browser-export/scripts/oa_workflow_ones.py`（ONES 采集/CDP）
- 金标准：`data/reports/human-review-gap-20261224.md`（3 单人工裁决 vs AI 建议，H1–H5）+ `human-review-gap-20261214.md`（G1–G7）
- 目标：把 12-24 批人工 vs AI 的 5 类差距修复为可重复能力（含字段映射纠错）
- 数据基准：2026-12-24（OA capture/审批链/ONES 实时读取时点）

## 0. 溯源链（设计依据，均为实测）

- 人工意见：OA workflowid=757 单据 894564/894543/894589 流转意见（ApprovalLogReader 2026-12-24 13:10），落盘 `tmp/oa-approval-20261224-b/human-opinions.json`。
- OA 表单字段语义：`tmp/oa-pif/raw/<rid>/xhrs.json` loadForm maindata + 字段定义表（fieldid↔fieldlabel）实测：
  - `field10430` 合同甲方（文本）= **空**（三单皆空）
  - `field10873` **合同甲方（浏览框）** ← 代码当前注释/用途误标为"最终用户浏览框"
  - `field10433` 最终用户名称（文本）= 客户名（与合同最终用户一致）
  - `field28137` 最终用户名称（浏览）
  - `field27999` 甲方类型（0=直签/2=代理商）
- 合同原文主体：L3 `clause_extract` party_a（894564=上海网腾信息科技有限公司，894543/894589 见 clauses-*.json）。
- ONES：9333 专用实例（`ensure_chrome.py`，profile `~/.openclaw/data/chrome-profiles/oa-live`），恢复后三客户名称检索实测命中。

## 1. 问题（实测取证）

### P1 · H1 流程甲方 vs 合同签约甲方一致性缺失（894564 人工首要退回点）
- 人工：张火平「合同甲方是上海网腾信息科技有限公司…请务必修改流程甲方为：上海网腾信息科技有限公司」；王仙仙据此退回。
- AI：R3 正确抽合同甲方=上海网腾；但流程侧无"甲方"来源可比对（`field10430` 空、`field10873` 被误当最终用户），无一致性检查。
- 关键语义（实测）：流程「合同甲方（浏览框）」(field10873) 是**浏览器选择的"客户名称"**，894564 填成了最终用户「兴业经济研究咨询」；合同签约方是「上海网腾信息科技」。二者不同 → 开票/回款/验收主体错位。

### P2 · H2 验收邮箱占位符误判（894543 假阳性 block）
- 事实（docx XML 直读）：附件二「向甲方 **@qiyuan-robot.com** 邮箱（官方邮箱）发送…」+ 首部「shiyiwen@qiyuan-robot.com」——域名与前缀都在合同里。
- AI：`party_a_email` 判 block「未见甲方官方邮箱」，把 894543 裁退回；人工两节点均无异议放行。
- 根因：`_external_emails` 只认完整 `x@domain`，无裸域名归并、无同域前缀复核。

### P3 · H3 提前实施追认未进 remark（894543）
- 人工：任立民「无异议。注：已通过提前实施项目 SSXM-2026-1028-2892 交付。」
- AI：ONES 恢复后 R1 已能列出 2892（进行中，licence 授权已完成），但淹没在项目列表，remark 无"追认提前实施"结论句。

### P4 · H4 编排不自动拉起 ONES 9333 → R1/R1b/R4 静默降级（本批 3 单）
- 实测：9333 connection refused；`oa-approval` 链路无 `ensure_chrome` 前置；ones_client 探针失败即 fail-closed 降级。
- 恢复后：profile 登录态仍有效，三单 ONES 全部命中。

### P5 · H5 验收时点/验收凭证形式未纳入检查（894589 人工唯一关注点）
- 人工：任立民「请明确验收时点，以及验收方式（如，是否提供签字+盖章版验收文件等）。」
- AI：退回点（税率/邮箱等）人工未提；人工提的验收时点/凭证形式 AI 无此维度。

### P0 · 字段映射纠错（贯穿 P1）
- `field10873` 语义=「合同甲方（浏览框）」（非最终用户浏览框）；当前 `F_END_USER_OBJ` 用它、注释亦错 → R4 转售结构判定输入失真（894589 曾输出"合同名义方非最终用户：兴业…"式误述）。

## 2. 方案

### 2.1 oa_form.py 字段映射纠错（P0）
- `F_CONTRACT_PARTY_A_BROWSE = "field10873"`（合同甲方浏览框）新增；
- `F_END_USER_OBJ` 由 field10873 改为 `field28137`（最终用户名称-浏览）；
- `OrderForm` 增字段 `contract_party_a_browse`（浏览框显示名，取自 specialobj[].name）；
- `end_user` 保持 field10433 文本（与最终用户一致，兼容）；
- 值解析 `_value` 对浏览框补 specialobj[].name 提取。

### 2.2 H1 一致性检查 `check_party_a_consistency`（checks.py 新增，纯函数）
输入：`contract_party_a_browse`（流程甲方浏览框显示名）、`contract_party_a_text`（field10430）、`party_b`（合同乙方，应为北京梆梆）、`contract_party_a`（合同原文抽取的签约甲方）、`party_type`、`end_user`。
判定（归一：去括号/空格/全称简称）：
- 若合同原文有签约甲方，且流程甲方浏览框非空且**不等于**合同签约甲方：
  - `block`「流程甲方（浏览框）= X，合同签约甲方= Y，二者不一致；开票/回款/验收主体须统一（请修改流程甲方或合同）」——仅当 X≠Y 且二者非同一集团简称时；
- 若流程甲方浏览框 == 最终用户（同一客户名）且 party_type=2（代理商）：降为 `warn`「流程甲方填的是最终用户；代理商单请确认流程甲方应填签约主体（代理商）」；
- 一致 → `pass`。
- 证据：合同原文 party_a + 流程字段值（就近溯源）。

### 2.3 H2 验收邮箱归并（checks.py `_external_emails` 增强）
- 新增裸域名识别：`@domain`（前缀空）→ 记 domain；
- 全文（含首部/联系信息）出现同域完整邮箱 → 合并该前缀，判 `warn`「验收邮箱前缀占位（@域名），请补全为完整邮箱」；
- 仅当**全文无任何同域前缀**时才 `block`；
- 与既有 `_PUBLIC_MAIL_DOMAINS` 免费域提示合并输出（保留 G1）。

### 2.4 H3 提前实施追认（remark.py / orchestrator）
- R1 命中项目中筛「名称含"提前实施"」且状态为进行中/近 90 天（复用 lineage `_ADVANCE_TAG`）；
- 在 remark 人工意见区输出短句：「本单对应最终用户已有提前实施项目 <SSXM>（<名称>，状态：进行中）；请确认交付内容是否追认计入本单。」；
- 不抬升 verdict（对齐 Rex 口径：空档/追认信息只提示不阻断）。

### 2.5 H4 编排前置 ONES 通道（runner.py / orchestrator.py）
- 在 `run_enhance` 的 ONES 核查前调 `ensure_chrome.py ensure`（幂等；绝对路径；失败区分语义）；
- 返回结构加 `ones_channel`：`ok` / `started` / `failed:<原因>`（区分"未启动"与"登录态失效"）；
- 拉起后探针恢复 → 正常跑 R1/R1b/R4；仍失败 → 维持 fail-closed 降级 + 汇总行注明通道状态。

### 2.6 H5 验收时点/凭证形式（checks.py 新增 `check_acceptance_terms`）
- 验收条款文本检查两维：①验收时点（交付后 N 日/里程碑/书面通知/客户确认）；②验收凭证形式（签字/盖章验收单/验收确认书）；
- 缺任一项 → `warn`「未明确验收时点/验收凭证形式（签字+盖章验收文件），请补充」；
- 代理商单与 R4 两级结构提示联动（两级各自验收凭证）。

## 3. 安全边界
- **零写回**：只读 OA/ONES，产出备注；不改 OA/ONES。
- 纯函数新增检查（H1/H2/H5），黄金夹具可离线重放；H4 走既有 ensure_chrome 资产（不新造启动器）。
- fail-closed 不降级：字段缺失/ONES 不可用 → 显式 missing/降级，不伪造。
- 字段语义纠错（P0）需回归既有 R1/R4 结论（防误报翻转）。

## 4. 验收标准
1. 三单回归：894564 应输出 H1 block（流程甲方=兴业 ≠ 合同甲方=网腾）；894543 邮箱由 block→warn（同域前缀复核）且 R1 提前实施 2892 进 remark；894589 R4 转售判定不再误述。
2. 既有测试不回归（尤其 R1/R4 相关）。
3. H4：停 9333 后跑 oa-approval 能自动拉起并出 R1 结论（或明确通道 failed 语义）。
4. 交付闸门：改动报告/回归结论过 `check_answer_contract.py` PASS。

## 5. 质量信号

- 本文全部字段语义/取值/人工意见均【已验证 2026-12-24｜OA xhrs.json + ApprovalLogReader + ONES GraphQL】；无推断项。
- 局限：H1 语义按本批 3 单实测（894564 唯一呈现该形态）；其余历史单未逐一复核流程甲方浏览框填写口径，回归时以夹具覆盖。
