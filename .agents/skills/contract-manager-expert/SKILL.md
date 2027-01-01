---
name: contract-manager-expert
description: "Bangcle 合同管理专家 — L4 层 Bangcle 合同管理相关的统一入口。合同智能审查（全文扫描/数字化/22 条风险规则）、合同标的产品知识库参照、泛微 OA Cube 合同拉取、销售合同审批工作流（OCR/条款拆解/分级审批/合同生成）的意图识别与路由协调。当用户提出 Bangcle 合同审查、合同风险、合同标的匹配、销售合同审批、OA 合同拉取等需求时使用。产品咨询、PPT 生成、项目交付管理、收入确认不属于本入口。"
metadata:
  openclaw:
    emoji: "📑"
    os: ["darwin", "linux"]
    requires:
      components: ["bangcle-contract (L4)"]
    layer: L4
    component_id: CME-001
---

# Bangcle 合同管理专家 (Contract Manager Expert)

面向 Bangcle 销售合同全生命周期的专家角色，是 **L4 层 Bangcle「合同管理相关」的统一入口**：
**合同智能审查与风险扫描直接产出结论**，并路由协调合同域的审批框架、通用合同逻辑与 Office 合同流程能力。

> 边界：本入口只管**合同管理相关**（合同审查/风险扫描/标的参照/OA 拉取/销售合同审批/合同生成）。产品咨询、PPT 生成、项目交付管理、收入确认不属本入口（见 §边界外）。

## 一、合同管理统一入口路由表（强制）

任何 **Bangcle 合同管理相关**需求，先按下表路由。命中本技能核心职责（智能审查/风险/标的参照）→ 直接处理；审批框架/通用逻辑/Office 流程 → 路由对应资产。

| 合同管理需求 | 处理 / 路由去向 | 层 | 说明 |
|---|---|---|---|
| 合同智能审查 / 风险扫描 / 审查报告 | **本技能**（`bangcle-contract`，CLM-BANGCLE-001，CLI: `contractctl`） | L4 | 核心职责：ingest→digitize→risk→kb_match→report |
| 合同运营对象 / Proposal Gate（登记→submit→approve→reject，写回+审计） | **本技能**（`contract_review/ontology_bridge` + `contractctl ontology` 子命令） | L4→L2 | Contract Ontology Bridge：合同先登记为 L2 运营对象，经提案门禁执行生命周期动作，真写回 L4 表 + 全程审计（v1.1 新增） |
| 合同标的 → 产品知识库参照（满足/部分/不满足 + 红线） | **本技能** 调 `product-kb`（contract 匹配模块） | L4→L4 | bangcle-contract 内部已集成；含近似名 partial、停售 SKU 红线 |
| 泛微 OA Cube 拉合同（billid 拉取/附件下载/浏览器兜底） | **本技能**（`bangcle-contract/services/oa`） | L4 | API→浏览器自动兜底；`contractctl oa-login` 建会话 |
| OA 销售合同审核流程（requestid 单据 / 审批链 / AI 小助手意见，只读） | **本技能**（复用 `bangcle-contract/services/oa` 的 `CubeClient`/`ApprovalLogReader`，与 P4.4 对账同链路；固定核查：**履约义务（ONES 实时）**+**概算一致性（允许超，仅提醒）**，落点 `services/oa/enhance/`） | L4 | 流程结构固化见 `docs/knowledge-base/oa-contract-review-workflow.md`；写操作一律人工闸 |
| **项目实施管理流程（wf_916 销售合同下单 / wf_815 提前实施 / wf_820 PoC）「分配项目经理」节点批注建议** → **本技能**（`contractctl oa-project-mgmt`，落点 `services/oa/enhance/pm/`；链＝三流程字段解析→ONES 参考项目→风险注→三段式批注；916 额外核查「合同审批流程→」757 异常备注） | L4 | 输入 OA requestid → 输出可粘贴批注（请XX负责+参考项目编号/状态/授权期限+风险注）；口径 KB `EXP-20261112-001`；**只读**，写操作人工闸 |
| **触发词「处理OA销售合同审批」** → 发现 757 待办并出**标准审批备注** | **本技能**（`contractctl oa-approval`，落点 `services/oa/enhance/orchestrator.py`；链＝发现待办→捕获→R1/R2/R1b/R4→固定核查→标准备注） | L4（**资产类型=workflow**：预定义固定步骤链，每步输入/处理/输出可枚举，人工闸介入；registry.yaml `type: workflow`） | 自动发现 workflowid=757 待办（列表口径）；**R4 关联履约追溯**（DESIGN-DETAIL-contract-lineage-r4-v1.0 + v1.7 校准）：按合同性质（终止/续约/补充协议/框架补充/新签）沿原合同 XSZS→ONES 原项目追溯授权维保区间/异常报备/跨代理商风险；v1.7 增：**补充协议关联签约项目链**（客户+产品检索，890780 实证→SSXM-2026-0917-2503）、**提前实施追认**（890717 实证→SSXM-2026-0909-2397）、**公有云交付形态提示**（890790 实证）、**流程分项 vs 合同标的覆盖核对**（890793 实证）、**空档异常不抬升 verdict**（890747 实证→同意）；v1.11 增（DESIGN-INCREMENT-contract-review-always-on-v1.11）：**条款拆解/风险点只要有原文就按正式合同方式解析**（续约确认函/邮件代合同不再跳过，v1.8 限类型废止；附件类型仅豁免 fixed_checks 与标注）；v1.10 增（DESIGN-INCREMENT-contract-approval-human-style-v1.10）：**「审批意见」人工风格段**——remark 顶部输出 Rex 式业务判断短句（无异议/追认提前实施/原合同关联签约项目/分项覆盖/公有云模板/人工句），逐条对齐黄金标注五单（890747/890717/890780/890793/890790），只呈现不改变 verdict，核查清单与溯源链保留；v1.8 增（DESIGN-DETAIL-…-v1.8）：**附件类型分类**（正式合同/续约确认函/客户邮件截图代合同，890834 续约邮件→明确服务分项期限、890777 邮件截图代合同→参考同客户 XSZS 开票回款；非合同不套 22 条规则）、**图片/薄文本扫描件本地 OCR**（tesseract，ocr_image/ocr_pdf，不外发；云端多模态默认关闭）、**R4 最终用户硬锚点+项目级反查**（代理商转售不被渠道商名带偏）、**提前实施 SSXM-2025-0714-1971 追认候选**（890821 实证）、**代理商两级合同/验收核查**、**ONES fail-closed**（CDP/标签丢失→显式不可用，不当查无）；合同原文可选（缺失则 L2 核查转人工）；**只读**，写操作人工闸 |
| **条款拆解 / 风险点识别**（合同全文 → 类别·法条·摘要·问题·建议 + required 缺失） | **本技能**（`contractctl clauses --file <docx\|txt\|pdf>`；落点 `contract_review/clause_extract.py` + `risk_points.py`，复用 L3 `contract_parser`/`CHECK_RULES`） | L4→L3 | 纯确定性规则，不外发原文、不造法条；每条风险挂原文证据；无提取器类别不计入缺失 |
| **历史签约项目/合同交付问题盘点**（异常项目 / 应交未交 / 应验未验 / 验收异常） | **本技能**（`contractctl history-delivery --contract-no <XSZS…> [--end-user <名>]`；落点 `services/oa/enhance/history_delivery.py`） | L4→L4(ONES 实时) | 数据源 **ONES 实时履约义务**（浏览器自动化 CDP，按客户/最终用户名称检索；BDMS 未建成已退出）；四态 fail-closed：**查无记录=未收录≠正常**；结果自动并入 757 备注 R1b 段（2026-12-02 Rex 口径） |
| 销售合同审批工作流（OCR 识别/条款拆解/分级审批/Excel·Word 生成） | `contract-approval`（SCA-001） | L3 | 通用审批框架能力 |
| 通用合同纯逻辑（状态机/风险规则库/分级审批/金额工具/OA 连接器抽象） | `contract-management`（CLM-GEN-001） | L3 | 框架/代码层能力，L4 合同审查的规则与法条来源（CHECK_RULES） |
| 企业 Office 销售合同审批全流程（起草→审批→归档） | `office-contract`（OFC-001） | L4 | Office 场景的合同审批专有实例 |

命中多个合同需求 → 本技能统一协调、串联执行。跨到非合同域（产品/PPT/项目/收入）→ 按 §边界外 提示转对应能力，本入口不代办。

### 典型串联编排

| 场景 | 编排顺序 |
|---|---|
| 从 OA 拉一份销售合同并出审查报告 | `contractctl oa-login`（建会话）→ review `--oa-billid`（OA 拉取→数字化→风险→标的参照→报告） |
| 本地合同（含扫描页）审查 | review `--file <合同>`（OCR 数字化→22 条风险规则→product-kb 标的参照→md/xlsx 报告） |
| 合同审查 + 走正式审批归档 | bangcle-contract（审查结论）→ contract-approval / office-contract（审批流与归档） |
| **项目实施管理批注建议**（916/815/820） | `oa_workflow_ones.py --capture <rid>`（OA 单落盘）→ `contractctl oa-project-mgmt --requestid <rid> --workflow wf_916\|wf_815\|wf_820 [--pm <名>]`（三流程解析 → ONES 参考项目（状态+授权期限）→ 风险注 → 三段式批注）；916 自动追加 757 异常备注（无权限降级不伪造）；**只读** |
| **触发词「处理OA销售合同审批」**（757 全流程） | `contractctl oa-approval`（自动发现 757 待办 → 逐张 `oa_workflow_ones.py --capture` → `oa-enhance` R1/R2 → 固定核查 → **标准审批备注**）；可加 `--requestid <rid>` 指定单据；合同原文**未给 `--contract-file` 时自动从 OA 表单附件下载**（`loadlink`，需有效 OA 会话），据此执行 L2 核查与 R3 条款/风险拆解；两者皆无才转人工；**只读**，写操作人工闸 |
| **合同全文风险体检**（条款 + 风险点） | `contractctl clauses --file <合同.docx>`（L3 受控库条款拆解 + 风险点，含必备条款缺失）→ 或 `review --file <合同>` 出完整 md/xlsx 报告（含风险点章节） |
| **历史交付问题盘点** | `contractctl history-delivery --contract-no <XSZS…> [--end-user <名>]`（ONES 实时履约义务：异常项目/交付异常/应验未验/验收异常；BDMS 未建成已退出） |

## 二、合同智能审查流程（核心职责）

```bash
cd /Users/bangcle/.openclaw/workspace/L4-proprietary/components/bangcle-contract

# 1) 初始化本组件 DB（reviews/kb_matches/audit_logs）
python3 cli/contractctl.py init-db

# 2) 本地合同审查（md 或 xlsx）
python3 cli/contractctl.py review --file <合同.pdf|docx|扫描件> --format xlsx

# 3) 从泛微 OA 拉合同审查（需先建会话）
python3 cli/contractctl.py oa-login            # IAM 换票，耗一次 IMAP 验证码
python3 cli/contractctl.py review --oa-billid <billid>

# 3b) 条款拆解 + 风险点（合同全文；复用 L3 受控规则库）
python3 cli/contractctl.py clauses --file <合同.docx|txt|pdf> [--out clauses.json]

# 3c) 历史交付问题盘点（ONES 实时履约义务，只读）
python3 cli/contractctl.py history-delivery --contract-no XSZS2609200704

# 4) 取审查记录
python3 cli/contractctl.py report <review_id>

# 5) OA 销售合同审批（757）增强核查（只读：R1 履约义务 ONES 实时 + R2 概算一致性
#     + R1b 历史交付盘点 + R4 关联履约追溯（v1.7：补充协议链/提前实施追认/公有云形态/
#     流程分项覆盖核对/空档降级））
#    R4（contract-lineage，2026-12-02）：性质分类（终止/续约/框架补充/新签）→
#    原合同 XSZS→ONES 原项目追溯；续约空档期自动计算、终止异常报备/未验收提示、
#    框架补充列关联订单转人工；ONES 缺失/失败 fail-closed 不伪造。
python3 L4-proprietary/skills/ones-browser-export/scripts/oa_workflow_ones.py --capture <requestid>
python3 cli/contractctl.py --out-dir <dir> oa-enhance \
  --requestid <requestid> --raw-dir tmp/oa-pif/raw \
  [--project-codes SSXM-...]

# 6) 触发词「处理OA销售合同审批」：发现 757 待办 → 标准审批备注（只读）
python3 cli/contractctl.py oa-approval \
  [--requestid <rid> ...] [--contract-file <docx|pdf|txt>] [--out-dir <dir>]
#   默认发现 workflowid=757 待办；--requestid 指定单据；
#   --contract-file 优先；未给则自动从 OA 表单附件下载原文（会话过期会失败→转人工）
#   口径（2026-11-27 Rex）：合同编号归档时才生成，审核阶段为空→warn 不阻断；
#   附件实测可下载（旧「REST 无权限」系会话过期误判）
```

# 7) 项目实施管理「分配项目经理」批注建议（只读：916/815/820）
python3 cli/contractctl.py oa-project-mgmt \
  --requestid <rid> --workflow wf_916|wf_815|wf_820 \
  [--title <OA标题>] [--raw-dir tmp/oa-pif/raw] [--pm <姓名>] [--out <报告.md>]
#   三段式：请<PM>负责，参考<项目类型>（编号/状态/授权至YY.MM）+ 风险注
#   916 额外：合同审批流程→（field13682）757 异常备注核查（无权限 → degraded，不阻断）
```

审查五步：**ingest（取证）→ digitize（OCR 数字化）→ risk（22 条受控规则）→ kb_match（product-kb 标的参照）→ report（md/xlsx）**。

## 二a. Contract Ontology Bridge（合同运营对象，v1.1）

> 合同作为 L2 运营对象（`object_type=contract`）经 Proposal Gate 执行 submit/approve/reject，
> 真写回 L4 contract 表 + 全程审计（L2 提案/决策记录双写）。

```bash
cd /Users/bangcle/.openclaw/workspace/L4-proprietary/components/bangcle-contract

# 装配（幂等：L4 contract 库 + L2 ai_kb 库 + domain/functions/actions）
python3 scripts/register_contract_ontology.py --db <path> --ai-kb <path> --register "HT-2026-001:100000"

# 登记（必须先登记才能操作，CWA 封闭世界）
python3 cli/contractctl.py --db <path> ontology register "HT-2026-001:100000"

# 生命周期动作（submit=auto 审；approve/reject=human 审）
python3 cli/contractctl.py --db <path> ontology submit  1 --operator sales --idempotency-key k1
python3 cli/contractctl.py --db <path> ontology approve 1 --operator boss --role "销售经理" --comment 同意
python3 cli/contractctl.py --db <path> ontology reject  1 --operator boss --role "销售经理" --comment 驳回

# 查询（L4 状态 + L2 metadata + 决策链双视角）
python3 cli/contractctl.py --db <path> ontology status 1
python3 cli/contractctl.py --db <path> ontology proposals --status committed
```

关键语义：**validated ≠ committed**（校验只留痕，审批后才写回）；agent 审 human 级动作 → `PermissionError`；非法状态流转留违规痕不写回；同 `idempotency_key` 重复动作幂等；Saga 写回失败逆序补偿 + 决策 `compensated` + 提案 `failed`。

黄金基准：`python3 -m pytest tests/integration/test_ontology_bridge.py -q`（7 组：提交闭环/越权拒绝/非法转移/幂等重放/Saga 补偿/CWA 拒绝/CLI 冒烟）。

## 二b. OA 审批流对账（Palantir P4.4，v1.2）

> 只读对账本地合同状态 ↔ OA 真实审批流，产出四态偏差报告；**永不自动写回**。

```bash
cd /Users/bangcle/.openclaw/workspace/L4-proprietary/components/bangcle-contract

# 手动触发（全量 / 精简 / 单合同）
python3 scripts/reconcile_oa.py
python3 scripts/reconcile_oa.py --quiet
python3 scripts/reconcile_oa.py --contract-id 5
```

数据链（只读）：`contracts.oa_billid → CubeClient 卡片『合同审批流程→』= requestid → ApprovalLogReader 审批链 → reconcile 四态`。
四态：`in_sync` / `oa_ahead`（OA 已推进本地未记录）/ `local_ahead`（本地超前）/ `oa_unknown`（读不到，不伪造）；单合同失败降级 `no_billid` / `no_requestid` 不中断整批。
输出：`memory/oa-reconcile-latest.json`（gitignored）。
调度：Gateway cron `oa-reconcile-daily (P4.4)`，每日 09:30 Asia/Shanghai（⚠️ 用绝对路径 `/opt/homebrew/opt/python@3.14/bin/python3.14`，cron 环境 `python3` 是系统 3.9 x86_64 numpy 不兼容）。
语义提醒：对账只检测不修复；偏差 → 人工处置（同步/冲销工单），写永远走提案 + 授权（P4.3 冻结）。

## 三、关键规则与红线（强制）

- **风险规则单一来源**：22 条 rule_id 与法条依据**只能来自 L3 `contract-management` 的 `CHECK_RULES`**，L4 不得增删改规则；黄金基准要求 rule_id 集合 100% 匹配。
- **合同原文不外发**：原文全程本地处理，不发公网模型；语义轨本期关闭。人工做出同意/驳回决策，组件只产出解析/比对/建议。
- **标的满足度三态**：`satisfied / partial / unsatisfied`；名称近似（相似度 50%~85%）判 **partial 需人工确认**；停售/停用 SKU 直接 hard-fail（unsatisfied）。
- **审计 append-only**：审计表仅 INSERT；OA 回调解幂等键 `billid + event_id`（回写本期不开放）。
- **权限不足直接报阻塞**，不降级绕过；E2E 环境不满足必须 skip 留证，禁止伪 pass/mock 真实环境。
- **分层**：L4→L3/L2 单向依赖，L3 禁 import L4；L4 对同级 product-kb/BDMS 的复用仅限 `services/oa` 等明确授权处。

## 四、OA 会话运维要点

- OA 为泛微 e-cology 9 Cube，主键 `billid`；会话靠 IAM 登录后点「OA协同办公平台」卡片 SSO 换票，**直导 OA / 跨 context 注入 cookie 均无效**。
- **会话有效期实测约 2h idle**（非 12h）；落盘 cookie 全为 session cookie，服务端控制不可延长。
- 过期跑 `contractctl oa-login` 重建（**耗一次 IMAP 验证码**），落盘前用探针 billid 跑 checkCardRight，验证通过才报成功（防假成功）。
- 判登录成功看 **DOM**（含「任立民/首页」），不看 URL hash（SPA 可能停在 `#/login`）。
- 详见组件 `docs/OPERATIONS-v1.0.md` §5。

## 五、常见坑

- **mainFields 宽松 JSON**：泛微 Cube 返回对象裸数字键 `{1:"x"}`，已由 `_lenient_json_loads` 兜底；fields 为 dict 形态（非 list），主字段提取须走 dict 分支。
- **停售措辞**：product-kb 对停售 SKU 返回「停用 / SKU状态: 停用」，hard-fail 必须同时认「停售」「停用」。
- **近似名召回**：FTS5 unicode61 对中文整串生成单 token，product-kb 产品搜索用 prefix 召回才能命中同系列近似名。
- **附件 URL 懒加载**：REST 拿不到直链时自动转浏览器兜底（CDP Chrome → `iframe#mainFrame`），需 `NO_PROXY=*`。

## 边界外（不属于本入口）

| 需求 | 去向 | 层 |
|---|---|---|
| 产品咨询 / 功能 / SKU / 价格 / 售前组合方案 | `product-manager-expert`（PME-001，产品相关统一入口）/ `product-kb` | L4 |
| PPT 生成 / 官方 VI 模板 | `bangcle-ppt`（CPT-012） | L4 |
| 项目交付管理（台账/履约/复盘/客户画像/交付月报） | `bangcle-project-manager-expert`（PJME-001） | L4 |
| ONES 数据导出 | `ones-browser-export` | L4 |
| 收入确认（ASC 606 / IFRS 15 合同识别与报表） | `revenue-recognition`（组件） | L4 |
| 确收预算预测 / 收入预估 / 确收缺口分析 | `bdms-revenue-forecast`（RF-001） | L4 |

> 注意：本入口在合同审查中会**调用 product-kb 做合同标的参照**——这是组件间数据复用，不改变本入口"仅合同相关"的边界；纯产品咨询仍归 PME。

## 验收

- 合同审查：真实合同（含扫描页）跑通五步，风险项 rule_id 100% 来自 L3 受控库，报告含命中原文片段 + 法条依据。
- 标的参照：连真实 `product_kb.db`，满足/部分/不满足三态准确，停售红线触发。
- 原文不外发：运行期无外部连接、外发字节不含合同特征串。
- OA 真实链路：会话有效期内 TC-OA-01~03 真跑通过；失效自动 skip 留证。
- 统一入口：任何 Bangcle **合同相关**需求能按 §一 路由表定位；非合同需求按 §边界外 正确分流、不越界代办。

## 应答规范（ADR-035 强制引用）

> 本技能输出口径必须遵循以下应答契约（ADR-035 P1/P2 纵切层）：
>
> 1. **P1 通用应答契约**（数据源优先级与时效、证据三档【已验证】/【推断】/【缺失】、降级显式声明、落盘与副作用、客户实体归一、风险定级通用规则）：
>    `../../../L2-infra/prompts/answer-spec-base.md`
> 2. **P2 域应答契约**（固定输出维度 + 域风险定级矩阵）：
>    `../../../L3-business/prompts/contract-answer-spec.md`
>
> 契约优先于本 SKILL 内任何自定义口径；两者冲突时以契约为准，并提请维护对应 spec。
>
> 3. **交付闸门（强制，1.1 新增）**：生成最终结果前，逐项对照 P2 §2.5「维度合格判据」自检，任一 NO 即重做；
>    复杂任务（>5 步/多数据源）走 P1 §7 plan→validate→execute→verify。
>    每条关键结论带 `【已验证 日期|来源】/【推断】/【缺失】`，降级数据带质量信号，落盘含溯源链。
>    **fail-closed 机器校验（强制）**：报告落盘后运行
>    `python3 ../../../L2-infra/prompts/tools/check_answer_contract.py <报告路径>`
>    exit≠0（BLOCK）→ 修正后重跑，禁止交付；PASS 才算完成。
