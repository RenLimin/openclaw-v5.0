# 调研：FDE 专家式 AI 能力建设方法论（Spec-Driven Development）

> 调研日期：2026-12-08 · 版本 v1.0（落盘版）
> 调研方式：子代理真实联网抓取，Anthropic / OpenAI / GitHub / AWS Kiro / Palantir 官方文档 + GitHub 开源项目一手 README/方法论文档。
> 说明：调研期 web_search 供应商（tavily）与本机代理 127.0.0.1:7897 不可用；全部来源改用 web_fetch 直连官方站与 GitHub raw/API，OpenAI PDF 用 curl 直连下载后 PyMuPDF 解析，URL 均返回 200 且为一手资料。
> 背景：原报告由子代理于会话中完整交付（其沙箱 `/workspace` 只读未能写盘）；本文件据其交付内容落盘，14 个来源 URL、结论、对比表、五阶段模板均为原文要点，保证可追溯。
> 整合去向：核心结论已全部进入 `docs/architecture/BUILD-RULES-asset-construction-v2.0.md` §一 FDE 支柱。

---

## 0. 结论速览（TL;DR）

1. **业界已有高度收敛的方法论，名字就叫 Spec-Driven Development（规格驱动开发，SDD）**：规格（spec）是一等公民和唯一事实源，代码是规格的「生成产物」。代表：GitHub 官方 **Spec Kit**（实测约 154k★）、AWS **Kiro Specs**、社区 **OpenSpec**（约 77k★）、**BMad Method**（约 56k★）、**Superpowers**（约 334k★）。
2. **「先访谈用户、再写规格」是官方明确写出的动作**：Anthropic Claude Code 最佳实践原话范式 "**Interview me until you could write the spec, then write it to SPEC.md**"，且写好后**开新会话建设**；Superpowers 的核心机制是「不急着写代码，先追问真实意图，spec 分段给你签字」；BMad 用专职「业务分析师 Mary」做访谈、brief、商业案例。
3. **评审与验证被工程化为「门禁（gate）」**：Spec Kit/Kiro 设阶段批准门、`[NEEDS CLARIFICATION]` 强制澄清、宪法 Phase Gate；Anthropic 用「全新上下文子代理对照 SPEC.md 评审 + skip style」+ Stop hook / `/goal` / `/verify`；SPARC 把阶段门用**代码状态机**强制，无 verifier 证据不得 Completion。
4. **三家权威共识**：先建 eval 基线再优化（OpenAI）；ontology 作为业务语义单一事实源、变更走「分支→提案→评审」（Palantir）；约 20 条真实用例立即开评 + LLM-as-judge rubric + 人工兜底 + 可观测性（Anthropic）。
5. **最小落地建议**：固化 5 阶段门禁流水线 **调研 DISCOVERY → 设计 DESIGN → 评审 REVIEW → 建设 BUILD → 验证 VERIFY**，每阶段强制交付物 + 机器/人工门禁，上一门不过不得进入下一阶段。

---

## 1. 官方/权威来源

### 1.1 Anthropic — Claude Code Best Practices
- URL：https://code.claude.com/docs/en/best-practices
- 方法论四主线：① 告诉模型它看不到的信息（CLAUDE.md/skills/MCP）；② 给一个**能返回 pass/fail 的检查**让其自我闭环；③ 「零例外规则」下沉到 hooks/deny/managed settings（确定性强制），区分「模型自觉（非确定）」与「harness 强制（确定）」；④ 必要时改默认值。
- 业务调研（访谈范式原话）："Interview me until you could write the spec, then write it to SPEC.md." Agent 用多选题追问未拍板点，直到答案足以成 spec。纪律：SPEC.md 写好后**开全新会话再开工**。
- 评审：用**没参与建设对话的全新子代理**对照 SPEC.md 逐条核对，"review the diff against SPEC.md, check every requirement is implemented and the listed edge cases have tests, report gaps… **skip style**"。
- 验证强度四级：提示 → `/goal`（独立模型每轮校验）→ **Stop hook**（exit 2 阻止结束）→ 他人评审；`/verify` 真构建真运行；**"all tests pass" 不算证据**，必须给命令 + 输出/截图。

### 1.2 Anthropic — Building Effective Agents
- URL：https://www.anthropic.com/research/building-effective-agents
- 最简单方案优先；5 模式：prompt chaining（带 gate）、routing、parallelization、orchestrator-workers、**evaluator-optimizer（生成-评估-反馈循环）**。
- Agent 从与人交互讨论开始、清晰后才独立；每步从环境取 ground truth；检查点/遇阻暂停等人；最大迭代数；沙盒测试 + guardrails。三原则：简单、规划透明、精心打磨 ACI。

### 1.3 Anthropic — How we built our multi-agent research system
- URL：https://www.anthropic.com/research/multi-agent-research-system
- orchestrator-worker 架构（lead 规划 → 并行派 subagent → 综合，CitationAgent 保证结论可溯源）。
- **立即用小样本开评**：约 20 条真实查询即可识别 30%→80% 的变化，不等攒大 eval；**LLM-as-judge 按 rubric**（事实/引用准确性、完整性、来源质量、工具效率，出 0–1 + pass/fail）；**人工评测抓自动化盲区**；快速迭代 = observability + 测试用例。

### 1.4 OpenAI — A Practical Guide to Building Agents（34 页 PDF）
- URL：https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf
- Agent = Model + Tools + Instructions；单 agent 起步、必要时多 agent manager。指令直接**复用现有 SOP**。
- 选型三步第 1 步即 "**Set up evals to establish a performance baseline**"；模型选型先强后弱；**分层 guardrails**（输入/工具/PII/越狱，SDK 一等公民）；**人工介入两触发**：超失败阈值、高风险不可逆动作；"Start small, validate with real users, grow over time"。

### 1.5 GitHub Spec Kit — Spec-Driven Development（最完整工业对应物，约 154k★）
- URL：https://github.com/github/spec-kit ｜方法论：https://github.com/github/spec-kit/blob/main/spec-driven.md ｜文档站：https://github.github.io/spec-kit/
- **权力反转（Power Inversion）**：规格不再服务代码，**代码服务规格**；PRD 是生成实施的源头；维护软件 = 演进规格。
- 三条流程：
  1. **SDD**：`constitution → specify → plan → tasks → implement → converge`，重复 implement/converge 直到报告 Converged；
  2. **Bug fixing**：`bug-assess → bug-fix → bug-test`，终局判定 verified/partial/failed，只有 verified 算修好；
  3. **Idea Assessment（最贴近专家咨询/可研）**：`assess-intake → research → define → shape → decide`，产出证据支撑的 **go / needs-clarification / kill** 决策。**「带书面理由 kill」也是有价值的产出。**
- 模板强制质量：spec 只写 WHAT/WHY、禁止 HOW（不写技术栈/API）；强制 `[NEEDS CLARIFICATION: …]` 标记，**不许猜**；完整性 checklist 当「规格的单元测试」。
- **Phase -1 预实施门禁**：Simplicity Gate（≤3 个项目？无未来式过度设计？）、Anti-Abstraction Gate（直接用框架？单一模型表示？）。
- tasks 从 contracts/实体/场景派生，独立任务标 `[P]` 并行；**测试先行的文件创建顺序**：contracts → 契约测试 → 集成 → e2e → 单元 → 源码。

### 1.6 GitHub — Copilot Workspace（计划先审后建）
- URL：https://github.blog/news-insights/product-news/github-copilot-workspace/ ｜https://githubnext.com/projects/copilot-workspace
- 从 Issue 出发，AI 先生成完整 step-by-step 计划，计划与代码全程可编辑，人确认后再运行、再提 PR；自动化验证与人工 code review 在 PR 处合流。

### 1.7 AWS Kiro — Specs（requirements/design/tasks 三工件 + 阶段批准门 + EARS）
- URL：https://kiro.dev/blog/introducing-kiro/ ｜https://kiro.dev/docs/specs/ ｜https://kiro.dev/docs/specs/feature-specs/
- 三文件：`requirements.md`（用户故事 + 验收标准，**EARS 句式** `WHEN [触发] THE SYSTEM SHALL [行为]`）、`design.md`（架构/时序/数据流/错误/测试策略）、`tasks.md`（可跟踪、可按依赖图分 wave）。
- **Analyze Requirements**：进入设计前独立静态检查逻辑矛盾、歧义、冲突约束、缺口。
- 每阶段之间有 **approval gate**；Quick Spec 对「完全理解、信任输出」的低风险特性取消门禁——门禁按风险分级。
- hooks 在保存/提交时自动补测试、刷 README、扫密钥（spec-code 双向同步防腐化）。

### 1.8 Palantir Foundry — Ontology-Driven Development
- URL：https://www.palantir.com/docs/foundry/ontology/overview/ ｜https://www.palantir.com/docs/foundry/ontology/why-ontology/
- Ontology 是组织业务的数字孪生与单一语义事实源（object types / link types / action types / functions / interfaces）。
- **治理流程最值得借鉴**：本体变更走**分支（branching）→ 提案（proposal）→ 评审（review）→ 合并**，像代码 PR 一样治理业务语义。
- Action 有 Test run + submission criteria；Functions 有版本管理、单元测试、监控发布；Scenario 支持 what-if 验证；官方提供 anti-patterns / validation 清单。

---

## 2. 社区方法论

### 2.1 BMad Method v7（约 56k★）— 专家角色团 + 四活动
- URL：https://github.com/bmad-code-org/BMAD-METHOD ｜https://docs.bmad-method.org/start/how-bmad-works/
- 四活动：**Clarify**（为什么建、值不值得）→ **Plan**（做什么、怎么做、什么顺序）→ **Build and verify**（经评审、经测试、已提交、由人标记 done）→ **Learn and adjust**（复盘关闭，中途变更回流 Plan）。活动非强制顺序，按规模 × 风险（stakes）裁剪仪式。
- 专家角色：Mary 业务分析师（访谈/调研/brief/business case/PRFAQ）、John PM、Sofia PO（编号需求/约束/完成定义/out-of-scope）、Sally UX、Winston 架构师、Amelia 开发。
- **"The Ticket Is the Spec"**：initiative/epic ticket 是该层级唯一事实源。
- build session 尺寸上限约 **500 非测试变更行/少数文件，且从全新聊天开始**；story 是「人可端到端验证」的最小单位。

### 2.2 Superpowers（obra，约 334k★）— 访谈出规格 → 签字 → 计划 → 子代理 TDD
- URL：https://github.com/obra/superpowers
- Agent 看到你要建东西时 "does not just jump into writing code"，而是访谈、把 spec **切成短到你真会读的小块逐段确认（incremental sign-off）**；签字后产出「初级工程师也能照做」的低歧义计划；go 后进入 **subagent-driven-development**：派子代理执行每个工程任务、主代理 inspect/review；真正的 red/green TDD、YAGNI、DRY。

### 2.3 OpenSpec（Fission-AI，约 77k★）— 棕地友好 SDD
- URL：https://github.com/Fission-AI/OpenSpec
- 哲学：fluid not rigid、iterative not waterfall、**brownfield not just greenfield**。
- 流程：`explore`（探查代码库、给最简路径与 scope）→ `propose`（proposal.md + specs/ + design.md + tasks.md）→ `apply`（逐任务实施）→ `archive`（归档沉淀为新规格基线，解决「改完不更新规格」的腐化）。纯 Markdown：`### Requirement: … SHALL …` + `#### Scenario: … WHEN … THEN …`。

### 2.4 ruflo 与 SPARC — 代码强制的阶段门
- ruflo（原 claude-flow，约 83k★）：https://github.com/ruvnet/ruflo —— swarm 做「评审整仓→找最高危模块→写测试→汇报」，强调结果可核查（选了哪个模块、加了什么测试、命令与结果）。
- SPARC：https://github.com/ruvnet/sparc —— **S**pecification → **P**seudocode → **A**rchitecture → **R**efinement → **C**ompletion，**由代码而非提示强制**阶段顺序；每个 acceptance test 必须有 **verifier 背书的通过证据**或经授权的书面例外，否则不得 Completion；制品/证据/纠偏只追加且版本化（tamper-evident receipt）。

### 2.5 ADR — Architecture Decision Record
- URL：https://github.com/joelparkerhenderson/architecture-decision-record
- 捕获重要决策 + context + consequences，轻量、编号、不可变（新决策新增 ADR 而非改旧的）；保证每个技术选择可回溯到需求。

---

## 3. 横向对比：业界共同骨架

| 维度 | 收敛做法 | 代表来源 |
|---|---|---|
| 先访谈/咨询 | "Interview me until you could write the spec"；分析师角色 + go/clarify/kill | Anthropic、BMad、Spec Kit |
| 需求结构化 | 用户故事 + 验收标准；EARS `WHEN…SHALL…`；`[NEEDS CLARIFICATION]` 禁猜 | Kiro、Spec Kit、OpenSpec |
| WHAT/WHY 与 HOW 分离 | spec 禁技术栈；plan/design 才做技术翻译 | Spec Kit、Kiro |
| 设计留痕 | design.md、ADR、ontology 模型 | Kiro、ADR、Palantir |
| 评审 | 阶段批准门；独立上下文对照规格；Analyze Requirements；ontology 提案评审 | Kiro、Spec Kit、Anthropic、Palantir |
| 任务化 | tasks 从契约/场景派生、标依赖、可并行、回链需求 | Spec Kit、Kiro |
| 建设 | 全新上下文、逐任务、子代理执行 + 主代理检查、单会话尺寸上限 | Anthropic、Superpowers、BMad |
| 验证 | 测试先行；eval 基线 + LLM-judge + 人工；Stop hook/`/verify`；converge；证据背书 | OpenAI、Anthropic、Spec Kit、SPARC、Kiro |
| 规则强制 | 提示（非确定）→ hook/状态机（确定）两层；零例外必须机器执行 | Anthropic、SPARC、ruflo |
| 闭环复盘 | learn/adjust、retrospective、事件回流为新规格；spec-code 同步 | BMad、Spec Kit、Kiro |
| 流程裁剪 | 规模 × 风险分级：小改直建，高风险/受监管走全套 | BMad、Kiro、Anthropic |

---

## 4. 落地：五阶段门禁模板（已整合进 BUILD-RULES v2.0）

```
INTAKE(go/clarify/kill)
   └─▶ ① DISCOVERY 访谈+调研 ──门禁: 0未决项/可测/业务方签字
          └─▶ ② DESIGN spec+design+ADR+验收标准 ──门禁: 双向追溯/简单性/设计sign-off
                 └─▶ ③ REVIEW 独立上下文对照规格 ──门禁: 需求逐条met/会签
                        └─▶ ④ BUILD 新会话+tasks+TDD ──门禁: CI/hook全绿+危险操作人工
                               └─▶ ⑤ VERIFY 真跑+证据+收敛+复盘 ──门禁: 证据背书+owner确认→入册
                                     └─(生产事件/复盘)─回流─▶ ①/②
```

每阶段三件套：**交付物 + 准出门禁（🖥️ 机器判定 / 🧑 人工 sign-off）+ 责任方**。上一门不过禁止进入下一阶段。

裁剪规则：
- 低风险、需求清晰的小改 → ①②合并、③轻量，但 ④⑤ 机器门禁不可省；
- 高风险/多干系人/受监管/跨系统契约 → 全部门禁 + 人工会签（BMad "stakes 决定深度"）；
- **任何阶段禁止把规则只写在文档里**——能机器判的一律做成 hook/CI/状态机门禁。

---

## 5. 来源清单（14 个，调研时实测返回 200）

**官方/权威**
1. Anthropic, Best practices for Claude Code — https://code.claude.com/docs/en/best-practices
2. Anthropic, Building effective agents — https://www.anthropic.com/research/building-effective-agents
3. Anthropic, Multi-agent research system — https://www.anthropic.com/research/multi-agent-research-system
4. OpenAI, A Practical Guide to Building Agents (PDF) — https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf
5. GitHub Spec Kit — https://github.com/github/spec-kit ｜https://github.com/github/spec-kit/blob/main/spec-driven.md
6. GitHub Blog, Copilot Workspace — https://github.blog/news-insights/product-news/github-copilot-workspace/
7. AWS Kiro — https://kiro.dev/blog/introducing-kiro/ ｜https://kiro.dev/docs/specs/ ｜https://kiro.dev/docs/specs/feature-specs/
8. Palantir Foundry Ontology — https://www.palantir.com/docs/foundry/ontology/overview/ ｜/why-ontology/

**社区/开源（星标为 2026-12-08 实测取值）**
9. BMad Method v7（约 56k★）— https://github.com/bmad-code-org/BMAD-METHOD ｜https://docs.bmad-method.org/start/how-bmad-works/
10. Superpowers / obra（约 334k★）— https://github.com/obra/superpowers
11. OpenSpec / Fission-AI（约 77k★）— https://github.com/Fission-AI/OpenSpec
12. ruflo（原 claude-flow，约 83k★）— https://github.com/ruvnet/ruflo
13. SPARC / ruvnet — https://github.com/ruvnet/sparc
14. Architecture Decision Records — https://github.com/joelparkerhenderson/architecture-decision-record
