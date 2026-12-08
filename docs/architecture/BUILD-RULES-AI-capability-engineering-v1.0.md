# AI 能力建设规则体系 — Ontology × Harness × FDE 三支柱整合

> Jerry 🦞 · 2026-12-08 · v1.0
> 定位：本系统**新增/演进 AI 能力**的统一建设规则（「如何把能力造出来并可靠运转」）。
> 依据：三份独立联网调研（官方文档 / 社区方案 / GitHub 开源三路交叉，URL 实测）：
> - `docs/research/RESEARCH-ontology-enterprise-semantics-v1.0.md`（Ontology 本体论，74 URL）
> - `docs/research/RESEARCH-harness-reliable-execution-v1.0.md`（Harness 可靠执行，官方6+社区6+开源10+）
> - FDE 专家式建设调研（Anthropic/OpenAI/GitHub Spec Kit/AWS Kiro/BMad/Superpowers/OpenSpec/SPARC，14 一手源）
> 与本系统既有机制对齐：capability-registry、memory-promotion-gate、scheduler-guard、pre-commit 门禁、DESIGN-OUTLINE→DESIGN-DETAIL→VERIFICATION 文档链、四层架构（L1-L4）。

---

## 0. 一句话总纲

> **Ontology 让系统「懂业务」，Harness 让系统「可靠执行」，FDE 让系统「正确地长出能力」——三者构成 AI 能力建设的完整闭环：先按专家咨询把业务语义问清楚（FDE 调研），把语义固化为可执行的本体（Ontology 五要素），再放进可靠的执行容器里运行（Harness），每一步都有门禁与证据。**

三条支柱各自回答一个核心问题：
| 支柱 | 回答的问题 | 一句话本质 |
|---|---|---|
| **Ontology** | 系统凭什么「理解」业务？ | 给概率性 LLM 配确定性符号骨架：对象/关系/规则/动作/权限五要素，让 AI 从「生成文本」进化为「在受约束世界里可靠运营」 |
| **Harness** | 系统凭什么「可靠地执行」？ | 可靠性几乎全部来自运行时而非模型：工具循环 + 持久化状态机 + 检查点 + 审批中断 + 可观测，模型只在检查点后决定下一步 |
| **FDE** | 系统凭什么「正确地长出新能力」？ | 先咨询后设计再建设：访谈至可写 spec → 设计 + 验收标准 → 独立评审 → 建设（新上下文+TDD）→ 证据化验证，阶段门禁强制 |

---

## 一、Ontology 支柱：企业级业务语义能力

### 1.1 五要素（业界收敛的统一词汇，直接对标 Palantir Foundry Ontology）

| 要素 | 语义 | 工程对应 | Agent 如何消费 |
|---|---|---|---|
| **业务对象** Object | 企业真实事物（客户/合同/订单/资产…） | Object Type ≈ 表；Property ≈ 列；强类型 Value Type | AIP/Agent 检索、过滤、展示的对象模型 |
| **对象关系** Relation | 对象间语义联系（属于/依赖/包含…） | Link Type：双向 two-sides、基数、可带属性、自反 | 图遍历/沿关系发现（合同→付款条款→审批人） |
| **业务规则** Rule | 不变式/约束/状态机/派生逻辑 | Action 内 Rules + Submission Criteria + 确定性 Function；SHACL/Pydantic 硬校验 | **写入前硬校验闸门**：违规回喂自纠，而非靠模型自觉 |
| **操作动作** Action | 改变世界的「动词」 | Action Type：参数 schema + 前置条件 + 副作用 + 审计；自动 surface 为 tool | 只提议不提交：propose→review→commit；写操作隔离 |
| **安全权限** Security | 谁能看/谁能动 | Roles(RBAC) + 行列级(ABAC) + Marking(CBAC) + default:deny | 人与 Agent **同一套**权限；read-time enforcement；Agent 默认 stage-only |

### 1.2 铁律（来自调研 + 本系统既有事故）

- **Don't let the LLM guess the rules** —— 规则封装为确定性 Function/校验器，LLM 调用而非推理（本系统写治理已立）。
- **语义必须配动力学**（Palantir 原话 "semantics must be paired with kinetics"）：只有对象没有动作的系统是死的。
- **本体（T-Box）≠ 知识图谱（A-Box）**：GraphRAG/Neo4j Builder 做实例抽取与检索，规则/动作/权限基本要自建——别把「图数据库」当「本体」。
- **权限不靠模型自觉**：Text2Cypher 不直连生产；读时过滤 ≠ 写/下游安全；Agent 写默认 staging + 人审。
- **关键事实双时态**：事实作废不删除，带 valid_from/to + provenance（Graphiti 模式），保审计链。
- **核心对象/动作/权限 prescribed 先行**（人定义），长尾实体 learned 归并——不一上完整 OWL，从 YAML 五段式起步。

### 1.3 最小可行本体（MVBO）落地模板

```yaml
ontology:
  id: contract-ops
  version: 1
  domains: [合同履约, 客户, 财务]
object_types:
  - id: contract
    key: contract_no
    properties:
      - {name: amount, type: decimal, required: true, pii: false}
      - {name: sign_date, type: date, required: true}
    security: {markings: [internal], row_policy: tenant_id}
relation_types:
  - {from: contract, role: belongs_to, to: customer, cardinality: "1:1"}
  - {from: contract, role: has_clause, to: clause, cardinality: "1:N", temporal: true}
rules:
  - {kind: constraint, on: contract, expr: "amount >= 0", severity: error}
  - {kind: state_machine, on: contract, transitions: [草稿→审批中→已生效→已归档]}
action_types:
  - id: approve_contract
    on: contract
    parameters: {approver: user, decision: enum[approve,reject]}
    preconditions: [状态=审批中, 金额<=审批人权限]
    requires_human_approval: true
    audit: true
security:
  roles: [owner, approver, viewer]
  agent_principals:
    - id: jerry
      allowed_actions: [approve_contract]
      write_mode: stage_only
  decision: {enforce_points: [object_read, object_write, action_apply, tool_invoke], default: deny}
```

**多目标编译**：Action → strict JSON Schema（OpenAI Structured Outputs）/ OpenAPI·MCP tool（发现+ACI）/ Pydantic 校验 / SHACL / 图 DDL / 权限策略。
**运行时链**：`参数 schema 校验 → rules/SHACL/Pydantic 校验 → PEP 授权(RBAC+ABAC+marking) → (人审? scenario) → 写对象(带有效期+溯源) → side effects → 审计血缘`。

### 1.4 本系统现状与差距

已有：`docs/research/RESEARCH-palantir-oncology-v1.1.md`、`ANALYSIS-ontology-methodology-v1.0.md`、合同本体桥（DESIGN/IMPLEMENTATION/VERIFICATION-contract-ontology-bridge）、写治理（propose→commit 闸门设计）、自治阶梯（shadow ledger P9）。
差距：五要素尚未固化为**单一本体文件**（现状散在多个设计文档）；动作/权限未进 registry 级可执行 schema；无 SHACL/Pydantic 硬校验闸门。
建议演进：合同履约域做第一个 MVBO 试点（对象已齐：客户/合同/条款/审批人），编译出 JSON Schema + MCP tool + 校验器。

---

## 二、Harness 支柱：完整可靠的流程执行能力

### 2.1 业界收敛内核（调研结论）

可靠性几乎全部来自 Harness：`while` 式工具调用循环 + 持久化状态机 + 可暂停/恢复中断点 + 结构化追踪。
**流程完整性 = 可恢复（durable/checkpoint）× 可干预（HITL/permission）× 可观测（trace）**，缺一长任务不可信。

| 能力 | 业界最佳实践 | 出处 |
|---|---|---|
| 执行循环 | Runner 确定性循环；tool_not_found→错误回灌模型自愈（最廉价自愈） | OpenAI Agents SDK |
| 检查点 | **每 super-step 落盘**；thread 游标；pending writes（并行兄弟失败不重算）；time-travel 重放 | LangGraph |
| 对话 vs 外部状态 | **两套检查点**：resume 对话 ≠ 撤销副作用；每 turn 一个 checkpoint，消息 UUID 当恢复点 | Claude Code |
| 审批 | = **持久化中断**（非 input()）：状态存服务端、快照鉴权防重放、副作用工具带**幂等键** | OpenAI/Anthropic |
| 重试 | 节点级一等配置：指数退避、只重试可能成功的错误、单次超时 | Google ADK |
| 补偿 | Saga：不可逆动作登记 compensate()；文件类用 checkpoint rewind | LangGraph/Temporal |
| 编排 | 子任务首要价值是**上下文隔离+屏障汇总**；强耦合共享可写状态勿盲目拆多 agent | Anthropic/Cognition |
| 持久化 | 执行状态与业务状态落同一处；无状态 reducer (state,event)->new_state 可重放 | 12-Factor Agents |
| 可观测 | rationale→action→observation 全程 trace；审计 = 决策链可回放 | AWS Bedrock/OpenAI |

### 2.2 铁律

- **把 Agent 写成无状态 reducer**：每步落检查点，副作用带幂等键放进可重放 Activity，人是一次持久化的中断，决策与动作进同一条 trace。
- **审批 ≠ 恰好一次**：崩溃恢复可能重复执行（如重复付款），副作用动作必须分配稳定幂等键由下游原子去重。
- **HITL 拦截在动作执行前**（intercept BEFORE the risky op），LangChain 四态 approve/edit/reject/respond；沉默绝不是同意（unanswered → wait/refuse）。
- **先问「这步能否用确定性 workflow 固定」**：把模型自由度限制在真正需动态决策的节点（Anthropic）。
- **为模型设计工具（ACI）**：工具语法/输出格式/错误反馈/约束直接决定犯错率；优化工具的时间超过优化提示词。
- **状态对象带版本号**；多 agent 光存消息不够，要持久化「调度游标（轮到谁）」。
- **避免在共享可写环境盲目拆多 agent**；并行拆分适合只读、可分区、低共享上下文。

### 2.3 最小可靠执行状态机（落地模板）

```
Run 级（每次长任务）:
  PLANNED → CHECKPOINTED(每 super-step) → WAITING_HUMAN(持久态,进程可死)
           → RESUMABLE(重放确定性步骤,幂等键去重) → DONE / FAILED→COMPENSATED
Step/Tool 级:
  PLANNED → GUARDRAIL_CHECK(pre) ─fail→ BLOCKED
          └pass→ NEEDS_APPROVAL ─reject→ REJECTED
                           └approve→ GUARDRAIL_REVALIDATE → SCHEDULED → RUNNING(带 idempotency_key)
  RUNNING ─ok→ SUCCEEDED(写 observation)
          ─transient→ RETRYING(backoff)→RUNNING
          ─fatal→ FAILED → COMPENSATING → COMPENSATED
```

最小持久化模型：`runs / checkpoints / events(追加不可变) / interrupts / tool_invocations(含幂等键) / compensations / traces`。

### 2.4 本系统现状与差距

已有：会话隔离/恢复组件、scheduler-guard（调度接线门禁）、session-boundary-guard、可靠性自愈（DESIGN-DETAIL-reliability-auto-recovery）、model-scheduling（路由/限流/cap，刚上 v1.3）、wecom-ax-collector 只读守卫、写治理 propose 闸门设计。
差距：尚无**统一执行状态机**（各组件各自为战）；无检查点/中断恢复 API 的一等实现；无幂等键约定；审计分散。建议演进：为「跨系统长流程」建统一 run/checkpoint/event 骨架（可先只做 L3/L4 关键写路径），把现有 gate/propose 概念纳入状态机。

---

## 三、FDE 支柱：专家式建设能力（先调研→设计→评审→建设→验证）

### 3.1 业界收敛（调研结论）

业界高度收敛到 **Spec-Driven Development**：spec 是一等公民和唯一事实源，代码是 spec 的生成产物。
「先访谈用户再写 spec」是官方明确动作：Anthropic 范式 *"Interview me until you could write the spec, then write it to SPEC.md"*，且**写好后开新会话建设**。
评审与验证工程化为**门禁**：Spec Kit/Kiro 阶段批准门、`[NEEDS CLARIFICATION]` 强制澄清、SPARC 用代码状态机强制、无 verifier 证据不得 Completion。

### 3.2 五阶段流程（每阶段三件套：交付物 + 门禁 + 责任方）

```
INTAKE(go/clarify/kill) → ①DISCOVERY(0未决项/可测/业务方签字)
 → ②DESIGN(spec+design+ADR+验收标准; 双向追溯/简单性/sign-off)
 → ③REVIEW(独立上下文对照规格; 需求逐条met/会签)
 → ④BUILD(新会话+tasks+TDD; CI/hook全绿+危险操作人工)
 → ⑤VERIFY(真跑+证据+收敛+复盘; 证据背书+owner确认→入册)
 →(事件/复盘)回流 ①/②
```

| 阶段 | 做法 | 交付物 | 准出门禁 |
|---|---|---|---|
| **0 INTAKE**（可选） | 业务问题/角色/痛点/可观测结果/价值成本 | intake.md | 🧑 owner：go / needs-clarification / kill（带理由 kill 也合法） |
| **1 调研 DISCOVERY** | Agent 以顾问身份做**多轮选择题式访谈**直到能写规格；必要外部/代码库调研；显式 out-of-scope | discovery.md（目标/干系人/现状/用户故事）+ 0 个未决项 | 🖥️ 无遗留 `[NEEDS CLARIFICATION]`、每故事可测、成功标准可度量；🧑 业务方签字 |
| **2 设计 DESIGN** | 基于已批准需求做技术设计；**先定验收标准/eval rubric 再写实现**（20 条真实用例起步） | spec.md（EARS/SHALL，禁 HOW）、design.md（架构/时序/数据流/错误/测试策略）、contracts/、ADR、acceptance.md | 🖥️ 需求↔设计双向追溯、简单性/反过度设计门；🧑 设计评审 sign-off。**未过审禁止开工，禁止先开发后补设计** |
| **3 评审 REVIEW** | **未参与建设的独立上下文**对照 spec+acceptance 逐条核对 | review.md（每条 met/gap/N/A 回链，skip style） | 🖥️ 遗留 0 或书面接受；🧑 评审人+（必要时）安全会签 |
| **4 建设 BUILD** | 干净会话按 tasks.md（契约/场景派生、标依赖、回链需求）逐任务实施；TDD：contract→integration→e2e→unit→source；单会话 ≤约500 非测试行 | tasks.md 逐任务完成 + 测试 | 🖥️ Stop hook/CI 全套（typecheck/lint/单测/pre-commit 含 tracked-artifact、调度接线）；🖥️ 每任务独立 inspect；🧑 危险/不可逆/生产写人工批准 |
| **5 验证 VERIFY** | 真实运行验收（安全/网络用**真实 HTTP**、模拟人工 E2E）；按 rubric 跑 eval，converge | verification.md（**命令+输出+截图**证据；LLM-judge 0-1/pass-fail + 人工抽检）；registry 入册 + capability_index 指纹 + 资产清单四同步；retro.md | 🖥️ 每条验收有 verifier 证据或书面例外；🖥️ 需自动运行的能力有可持续触发（launchd/cron + manifest + 真实 kickstart）；🧑 owner 按 DoD 确认 done 才准入册 |

### 3.3 铁律（与既有 AGENTS.md 红线对齐）

- **规则必须转成机器门禁**：能机器判的一律做成 hook/CI/状态机，禁止只停留在文档（本系统既有：pre-commit step 5-10、scheduler-guard orphan/intent 检测、tracked-artifact）。
- **先定验收标准再写测试再写代码**（本系统既有红线：禁止跳过设计直接写代码；追认制仅限紧急修复）。
- **证据不是「all tests pass」**：必须给命令+输出/截图，可复核（Anthropic /verify；本系统 VERIFICATION 惯例）。
- **评审用独立上下文**（未参与建设的子代理对照 spec 逐条核对），防自我确认偏误。
- **建设开新会话**（干净上下文），避免旧会话污染；改动过大先拆（BMad ≤500 行/会话）。
- **流程可裁剪但门禁不可省**：低风险小改允许 ①② 合并、③轻量，但 ④⑤ 机器门禁必须全；高风险/跨系统/受监管走全套+会签。

### 3.4 本系统现状与差距

已有：DESIGN-OUTLINE→DESIGN-DETAIL→VERIFICATION 文档链 + pre-commit 设计门禁（`--lifecycle --require-design`）+ capability-registry 生命周期声明（scheduling 意图）+ 资产清单四同步 + 大量「调研先行」实践（本任务即是）。
差距：无**显式访谈阶段**（FDE 的「咨询 USER」目前靠会话内追问，未结构化成交付物）；无 spec 与代码双向追溯的机器校验；评审依赖人工而非独立上下文子代理。建议演进：把「调研交付物 + 访谈记录」纳入 DESIGN-OUTLINE 前置步骤；把「独立评审」做成标准流程（可借鉴本系统 multi-agent 已有实践）。

---

## 四、三支柱协同：一次 AI 能力建设的完整流程

```
                     ┌─────────────────────────────────────────────┐
                     │  FDE 支柱（怎么造）                          │
                     │  ①DISCOVERY：访谈用户→业务对象/规则/动作问清 │
                     │  ②DESIGN：设计五要素本体 + 验收标准          │
                     │  ③REVIEW：独立评审                           │
                     │  ④BUILD：TDD 建设                            │
                     │  ⑤VERIFY：证据化验证 → registry 入册         │
                     └───────────────┬─────────────────────────────┘
                                     ▼ 产出
                     ┌─────────────────────────────────────────────┐
                     │  Ontology 支柱（懂什么）                     │
                     │  MVBO：objects/relations/rules/actions/sec   │
                     │  → 编译 JSON Schema / MCP tool / 校验器       │
                     │  → capability-registry 登记（含 scheduling）  │
                     └───────────────┬─────────────────────────────┘
                                     ▼ 运行
                     ┌─────────────────────────────────────────────┐
                     │  Harness 支柱（怎么可靠跑）                  │
                     │  状态机 + 检查点 + 幂等 + 审批中断 + trace   │
                     │  scheduler-guard 接线 + 可观测 + 审计血缘     │
                     └─────────────────────────────────────────────┘
```

**闭环校验**：能力入册时，本体对象/动作与 registry 条目一一对应；Harness 接线由 scheduler-guard 对账；VERIFICATION 证据由 pre-commit 门禁背书。任何新能力建设**必须**按此三支柱走：FDE 保证「造得对」，Ontology 保证「懂业务」，Harness 保证「跑得稳」。

---

## 五、落地路线（建议）

| 阶段 | 动作 | 产出 |
|---|---|---|
| P0（已具备） | 固化本文档为体系规则；三份调研入 docs/research/ | BUILD-RULES v1.0 |
| P1 | 合同履约域建第一个 MVBO（复用合同本体桥成果），编译 JSON Schema+MCP tool+校验器 | contract-ops.yaml + 编译产物 |
| P2 | 为 L3/L4 关键写路径建统一 run/checkpoint/event 骨架（幂等键 + 审批中断 + trace） | Harness 最小实现 |
| P3 | FDE 访谈阶段结构化：DISCOVERY 交付物模板 + 独立评审子代理流程 | 流程工具化 |
| P4 | 三支柱进 pre-commit：新增资产强制声明本体对象/动作 + Harness 接线 + 验收证据 | 机器门禁 |

---

## 附：调研源文件与关键出处

- `docs/research/RESEARCH-ontology-enterprise-semantics-v1.0.md` — 74 URL；标杆 Palantir Foundry Ontology；开源 GraphRAG/Neo4j Builder/pySHACL/Graphiti/LlamaIndex PG
- `docs/research/RESEARCH-harness-reliable-execution-v1.0.md` — OpenAI Agents SDK / Claude Agent SDK / Google ADK / AutoGen→MAF / AWS Bedrock / LangGraph / Temporal 等
- FDE 调研（在会话记录）：Anthropic best-practices / building-effective-agents / multi-agent-research-system、OpenAI building-agents PDF、GitHub Spec Kit / Copilot Workspace、AWS Kiro、Palantir ontology-driven dev、BMad / Superpowers / OpenSpec / ruflo / SPARC / ADR
- 本系统既有：`docs/research/RESEARCH-palantir-oncology-v1.1.md`、`ANALYSIS-ontology-methodology-v1.0.md`、`ASSESSMENT-agent-autonomy-ladder-observation-v1.0.md`、`ANALYSIS-agent-write-governance-v1.0.md`、capability-registry、memory-promotion-gate、scheduler-guard
