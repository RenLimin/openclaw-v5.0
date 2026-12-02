# DESIGN-DETAIL：R4 合同性质驱动的关联履约追溯（contract-lineage）v1.0

- 日期：2026-12-02
- 资产：bangcle-contract / services/oa/enhance/lineage.py（新增）
- 触发：Rex 提供 5 张 757 单据**手工审批意见**（黄金标注），指出现有 R1/R2/R3/R1b
  未覆盖其真实关注点——全部集中在「这份合同是什么性质 → 要追溯哪份原合同/哪个原项目」。
- 关联：DESIGN-DETAIL-oa-project-management-asset-v1.0（R1 ONES 实时）、
  VERIFICATION-contract-approval-calibration-v1.2（审批校准）。

## 1. 差距分析（手工意见 vs 自动备注，证据=OA 真实审批链 approval_log）

| rid | 性质（body/合同名信号） | Rex 手工关注点 | 改造前备注 |
|---|---|---|---|
| 888141 | 终止协议（field10441「该流程为合同编号XSZS2412241148合同的终止协议」） | 原项目已交付未验收(代理商原因)、异常报备、如何证明终止服务期、跨代理商同类终止风险 | 仅查条款缺邮箱，退回理由跑偏 |
| 890406 | 续约（body「老客户续约/产品续签」+原合同 XSZS2511180917） | 原授权至 26.12.04 vs 新合同 27.01.01 起=空档期、甲方邮箱 | 未识别续约，未查新旧断档 |
| 889554 | 框架补充（合同名「…框架协议的补充合同」+XSZS2508250616+log_remark 扩容说明） | 原框架支付条款位置、补报价清单、服务期改回与原框架一致 | 未识别补充协议，未追溯原框架 |
| 889424/890403 | 新签 | 无异议 | 结论一致（无需 R4） |

结论：缺一个**合同性质分类 + 原合同/原项目追溯**的核查项（编号 R4），
其证据主轴在 ONES（已有 CDP 实时通道 + license_period + 异常报备任务），
而非合同文本或 BDMS。

## 2. 数据源（全部 2026-12-02 实测，不臆造）

- 性质/原合同编号：`xhrs.json` field10441.value（「…合同编号XSZS…的终止协议」）、
  field10459.value（合同名）、`log_remarkHtml`（框架扩容说明）；body.txt
  「老客户续约/产品续签/终止协议」关键词；`checks.parse_body_fields` 服务开始/结束日期。
- 原合同→原项目：`ones_client.search_obligations(XSZS编号)`（实测
  XSZS2412241148→1 条异常报备任务、XSZS2511180917→2 条、XSZS2508250616→多订单）。
- 原项目授权/维保区间：`ones_client.license_period(project_tasks(uuid))`
  （实测 3656=2025-12-05~2026-12-04 证据任务 340104，与 Rex 手写一致；
  4144 维保任务无日期→返回空，不伪造）。
- 异常报备：原项目任务名含「异常报备」或状态∈异常态（交付处置中/实施未开始等），
  descriptionText 带无法验收原因与客户联系人（323461 实测）。
- 跨代理商：同一最终用户名称检索命中的其它项目（R1 名称检索通道已具备两轮+锚点过滤）。

## 3. 方案

新增纯编排模块 `lineage.py`，函数 `check_lineage(*, body_text, form) -> LineageResult`。
**只读 ONES，失败 fail-closed 为「未知」并留证，绝不伪造日期/项目。**

### 3.1 性质分类（classify_nature）
优先级（结构化句 > 合同名 > 关键词）：
1. field10441/body 命中「…的终止协议」→ `termination`，并抽其中 XSZS 为原合同；
2. 合同名/body 含「补充协议/补充合同」且含「框架」→ `framework_amendment`；
3. body 含「续约/续签/老客户续约」→ `renewal`；
4. 其余 → `new`（新签不出 R4 风险，仅记录性质）。
原合同编号：优先分类句内 XSZS，其次 body 全量 XSZS（去本单编号）。

### 3.2 追溯判定（findings，对齐手工口径）
- renewal：原项目 license_period 结束日 `old_end` vs 新合同服务开始日 `new_start`
  （parse_body_fields）。`old_end < new_start` → 关注级 finding
  「原授权/维保至 old_end，新合同 new_start 起，空档期 N 天（空档期不提供 POC），
  请确认甲方空档期无加固需求」；old_end/new_start 任一缺失 → 转人工 finding（不硬算）。
- termination：原项目存在「异常报备」任务或异常/未验收态 → 关注
  「原合同 XSZS→SSXM 存在<状态>，终止前须核实实际交付/确收/验收」（附任务号+描述摘要）；
  授权/维保至仅在 license_period 非空时给出，缺失不写、转人工核服务期证明。
- framework_amendment：列原框架 XSZS 反查到的订单 SSXM 清单（数量+编码）；
  finding 转人工「补充协议的支付条款/服务期/上限金额须与原框架 XSZS 核对一致」
  （原框架合同本体 ONES 不含，不自动判服务期）。
- 跨代理商同名异常（termination 附加）：最终用户名称检索命中的其它项目若带异常报备，
  列「同最终用户其它签约项目 <SSXM> 存在<状态>，评估同类终止风险」。

### 3.3 verdict 四态（与 R1b 一致，fail-closed）
异常（存在终止/续约硬冲突，如空档期/未验收异常报备）＞关注（需核实项）＞
正常（追溯无异常）＞未收录（原合同 ONES 反查无项目）＞未知（数据源失败）。
新签（new）默认不出 R4 段或出「新签，无原合同追溯项」。

## 4. 接线
runner.run_enhance 在 R1b 后追加 R4；remark 渲染 R4 段（建议+findings，前 3 条）；
orchestrator ApprovalResult 增 lineage；degraded 命中 未知/未收录 时标 R4；
证据脚注追加 R4 ONES 溯源 + 时间戳（满足 check_answer_contract 门禁）。

## 5. 验收标准（先于代码）
1. 单测（不触网，注入 fake ones_client）：
   - renewal：old_end=2026-12-04,new_start=2027-01-01 → verdict=异常且消息含「27 天」
  （12-05 结束→12-31 为最后服务日，空档 12-05~12-31=27 天；实测对齐手工意见）；
   - renewal 缺日期 → 转人工 finding，verdict≠正常；
   - termination：注入异常报备任务 → finding 含 SSXM+任务状态；
   - termination 无维保日期 → 消息不含伪造日期、含转人工；
   - framework_amendment：列出反查到的订单 SSXM，结论转人工；
   - new：不出阻断；ONES 抛错 → verdict=未知 + degraded。
2. 真实 E2E（CDP ONES，5 张已捕获 raw）：
   - 890406 R4 自动给出 27 天空档期（对齐手工「维保至 26.12.04、新合同 27.01.01 起」）；
   - 888141 R4 给出 SSXM-2024-1225-4144 异常报备（交付处置中）+服务期转人工；
   - 889554 R4 列出原框架关联订单 + 条款一致性转人工；
   - 889424/890403 新签不出阻断；
   - 5 份备注 check_answer_contract.py 全 PASS；既有 403 单测不回归。

## 6. 取舍 / 不做
- 不重复财务批注（标准价/折扣/毛利由 OA 既有系统自动挂）。
- 不从合同正文 NLP 推性质（body/xhrs 结构化信号已足够且可审计）。
- 维保日期 ONES 缺失一律转人工，不用本单服务期反推（口径不同，会造假）。
- 跨代理商风险只做「同名+异常报备」提示，不自动判定法律连带关系。

---

## 附：续约漏填原合同号 → 客户名反查候选原项目（v1.1，2026-12-02）

**触发**：真实单 890495（智马达加固续约，82496 元）单据 body/xhrs 均**未填原合同 XSZS**，
v1.0 直接断链「未知转人工」。实测按客户名 ONES 反查可定位直接前序项目，故补 fallback。

**口径**：
- 仅 `renewal` 性质、且单据确实无 XSZS 时触发；复用 R1 `locate_projects_by_name`
  （两轮检索+锚点校验），项目级全量拉任务取授权区间；排除 POC/提前实施/售前占位项目。
- 候选选择**确定性**：全量收集（不在排序前截断）→ 仅留前序（授权结束日 ≤ 新合同起算日）
  → 主键＝**空档最小**（结束日距新起算日最近＝直接前序年框），产品词命中/回收合同号
  新旧仅作次序，code 兜底。修掉两版 bug：① 排序前 `[:15]` 截断致结果随 ONES 返回顺序漂移；
  ② 以「产品词命中」为主键（智马达项目个个含「加固」无区分度）误选一年前变更协议。
- 从子任务名回收原合同号（`XSZS…`，如 890495 回收 XSZS2511190934）。
- **fail-closed**：名称匹配的原合同归属未经证实，无论空档长短一律
  「关注·候选需人工确认」，空档标「参考…须以原合同约定为准」，**绝不据此判异常**；
  remark 侧 `renewal_origin_name_fallback` kind 强制把「同意」抬升为「退回补充（待人工复核）」。
- 零候选/反查失败 → 回落 v1.0「未解析原合同→未知转人工」。
