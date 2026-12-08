# AI Agent Harness（脚手架 / 运行时编排）调研报告
### 目标：让 Agent 具备完整、可靠的流程执行能力

> 调研日期：2026-12-08　调研方式：真实联网抓取官方文档 / 社区文章 / GitHub 开源仓库（均给可访问 URL）
> 本文的 **Harness（脚手架）** 特指"包裹模型的运行时"：工具调用循环、状态/检查点、错误重试与补偿、人在回路审批、子任务编排、可观测/追踪、权限与沙箱、长事务与中断恢复。模型负责"决策下一步"，Harness 负责"把这一步可靠地执行并记住"。

---

## 0. 核心结论（先读这一段）

1. **可靠性几乎全部来自 Harness，而不是模型。** 各家方案高度收敛到同一个内核：一个 `while` 式工具调用循环 + 持久化状态机 + 可暂停/恢复的中断点 + 结构化追踪。差别只在"状态存哪里、谁来调度重试、审批怎么接"。
2. **"流程执行完整性"= 三件事的乘积：可恢复（durable/checkpoint）、可干预（HITL/permission）、可观测（trace）。** 三者缺一则长任务不可信。
3. **两条技术路线正在合流：**
   - **Agent 框架自带检查点**：LangGraph（checkpointer）、Claude Agent SDK（session + 文件 checkpoint）、OpenAI Agents SDK（RunState 序列化 + 工具审批中断）。
   - **通用 durable execution 引擎托底**：Temporal / DBOS / Restate / Prefect / Azure Durable Task / Airflow。OpenAI Agents SDK 与 PydanticAI 都官方提供这些引擎的集成——把"模型调用/工具调用"包成可重试、可重放、崩溃不丢的 Activity/Workflow。
4. **审批本质是"持久化的中断（durable interrupt）"**，不是一个 `input()`。生产要点：状态保存在服务端、快照要鉴权防重放、有副作用的工具必须带**幂等键**（审批≠恰好一次执行）。
5. **子任务编排（subagents）的首要价值是"上下文隔离 + 屏障汇总"，其次才是并行**。Claude Code 动态工作流、LangGraph subgraph、CrewAI Flow 都印证这一点。
6. **最小可落地形态**：一个显式状态机 + 每个 super-step 落检查点 + 工具侧幂等 + 中断/恢复 API + 结构化 trace + 权限闸门。详见第 5 节清单与第 6 节状态机。

---

# 一、官方文档（Official Docs）

## 1. OpenAI Agents SDK —— Runner 循环 / Handoffs / Guardrails / Tracing / HITL

**核心机制**
- **Agent loop（Runner）**：`Runner.run()` 跑一个确定性循环——调用当前 Agent 的 LLM → 若输出为最终结构化结果则结束；若请求 **handoff** 则切换当前 Agent 与输入并重跑；若产生**工具调用**则执行工具、把结果追加回输入并重跑；超过 `max_turns` 抛 `MaxTurnsExceeded`。判定"最终输出"的规则是"产出符合 `output_type` 的文本且没有工具调用"。
- **Handoffs（交接）**：多 Agent 编排原语，由模型决定把控制权与上下文交给另一个专门 Agent；支持 `input_type`、input filter、交接提示词，实现关注点分离。
- **Guardrails（护栏）**：分 input / output / tool 三类，可配置执行模式；**Tripwires（绊线）**做硬阻断；工具护栏可在审批前（`pre_approval_tool_input_guardrails`）和执行前各跑一次做"时效复验"。
- **Tracing**：默认开启的 trace/span 层级（一次 run、每个 LLM 调用、工具、handoff、护栏都是 span），支持自定义 processor、导出前脱敏（redaction）、长任务 worker 立即导出。

**如何保证可靠 / 完整执行**
- **工具执行与错误策略（RunConfig）**：`tool_not_found_behavior="return_error_to_model"` 让模型调用了不存在的工具时运行**仍可恢复**（把错误作为 function_call_output 回灌再跑），而不是直接崩溃；`tool_error_formatter` 把错误规整后回灌模型形成自愈；`max_function_tool_concurrency` 限制并发。
- **结构化输出重试**：`invalid_final_output` 错误处理器可返回兜底（不再重放工具副作用），`error_max_structured_output_retries` 约束重试上限。
- **人在回路（HITL）= 持久化中断**：工具声明 `needs_approval`，run 在执行前暂停并产生 `interruptions`；通过 `result.to_state()` → 持久化 → `RunState.from_json()` → `state.approve()/reject()` → `Runner.run(agent, state)` 恢复。支持 sticky（always）与 per-call 两种决策。
  - **崩溃恢复 / 幂等**：文档明确警告"审批许可工具执行，但**不保证恰好一次**"——崩溃后从旧快照恢复可能重复执行（例如重复付款）。要求对有副作用的逻辑动作分配**稳定幂等键（idempotency key）**，由下游原子去重。
  - **安全**：序列化的 RunState 不自带鉴权，要求快照只存服务端、审校人身份来自会话中间件、用原子 owner-checked transition 防并发/重放重复恢复。
  - **版本化**：长审批任务要给 Agent/SDK 定义存版本标记，恢复时路由到匹配代码路径。
- **Durable execution 集成**：官方列出与 **Apache Airflow、Dapr(Diagrid)、Temporal、Restate、DBOS** 的集成，用于跨长等待、重试、进程重启的持久编排；Airflow 任务重试时可复用已完成的模型/工具调用结果。

**可借鉴点**
- "把错误回灌给模型"是最廉价的自愈；但对**副作用工具必须幂等键**这一条要直接写进我们的 Harness 规范。
- 审批的"服务端持有快照 + 只给审批人看工具细节 + 防重放"是企业级 HITL 的安全基线。
- Guardrail 在审批前后各跑一次（时效性复验）值得借鉴。

**出处**
- Runner / agent loop / durable 集成：https://openai.github.io/openai-agents-python/running_agents/
- Handoffs：https://openai.github.io/openai-agents-python/handoffs/
- Guardrails：https://openai.github.io/openai-agents-python/guardrails/
- Tracing：https://openai.github.io/openai-agents-python/tracing/
- Human-in-the-loop：https://openai.github.io/openai-agents-python/human_in_the_loop/

---

## 2. Anthropic Claude Agent SDK / Claude Code —— Agent loop / Subagents / Sessions / 文件 Checkpoint / Hooks / 权限

> 注：Anthropic 文档已迁移到 `code.claude.com/docs`，页面提供干净的 Markdown（`.md` 后缀可取原文）。Agent SDK 把 Claude Code 的能力（内置工具、permissions、sessions、hooks、subagents、MCP）作为库暴露（Python/TS），本质是运行 Claude Code 二进制。

**核心机制**
- **Agent loop**：一个 turn = 模型产出 → 若含工具调用，SDK 执行并把结果自动回灌，无需把控制权交还你的代码；直到模型产出无工具调用的最终文本才结束。可用 `max_turns` / `max_budget_usd` 封顶（防止失控）。
- **消息流类型化**：system / assistant / user(tool result) / result 等；`ResultMessage.subtype` 明确终止态：`success`、`error_max_turns`、`error_during_execution`、`error_max_structured_output_retries`，并携带 `total_cost_usd / usage / num_turns / session_id`，**出错也能 resume**。
- **Subagents**：为副任务派生独立上下文窗口的专门 Agent，只把最终结论回传主 Agent（主上下文只增长一段摘要而非整段 transcript）；只读工具并行、写工具（Edit/Write/Bash）串行以避免冲突。
- **Hooks（生命周期回调）**：`PreToolUse`（可拦截危险操作、短路循环并把拒绝原因喂回模型）、`PostToolUse`（审计/触发副作用）、`PreCompact`（压缩前归档完整 transcript）等；hook 跑在应用进程、不占模型上下文。
- **Permissions**：声明哪些工具自动跑、哪些需审批（permission mode）。

**如何保证可靠 / 完整执行**
- **Sessions（对话级检查点）**：SDK 自动把"提示 + 每次工具调用 + 每次工具结果 + 每次响应"写盘；支持 **continue（接最近会话）/ resume（指定 session_id，重启进程后恢复）/ fork（分叉试验，原会话不变）**。
- **File checkpointing（文件系统级回滚）**：开启后在每次 Write/Edit/NotebookEdit 前备份文件，**每个开启一个 turn 的 prompt 都是一个 checkpoint（其 user message UUID 即恢复点）**；`rewind_files(checkpoint_id)` 把磁盘恢复到任意先前状态（删除新建文件、还原被改文件），而对话历史保持不变。注意：不回滚 `sed -i` 等裸 Bash 改动，也不追踪 subagent 编辑。
- **自动上下文压缩（compaction）**：长会话自动摘要，可在 `PreCompact` hook 归档；建议用 subagent 保持主上下文精简。
- **结构化输出重试上限**：`error_max_structured_output_retries` 显式表达"反复校验失败"。

**可借鉴点**
- **"对话状态"与"文件/外部世界状态"是两套检查点**——这是很多自研 Harness 忽略的关键区分（resume 对话不等于撤销副作用）。
- 每个 turn 一个 checkpoint、用消息 UUID 当恢复点，简单且可时间旅行。
- Hook 是把"权限/审计/补偿"挂进循环又不污染模型上下文的干净接缝。
- 终止态用显式枚举 + 始终携带 session_id，使"失败后恢复"成为一等公民。

**出处**
- Agent SDK 总览（能力矩阵）：https://code.claude.com/docs/en/agent-sdk/overview
- Agent loop：https://code.claude.com/docs/en/agent-sdk/agent-loop
- Sessions（continue/resume/fork）：https://code.claude.com/docs/en/agent-sdk/sessions
- 文件 checkpoint：https://code.claude.com/docs/en/agent-sdk/file-checkpointing
- Hooks：https://code.claude.com/docs/en/agent-sdk/hooks
- Subagents（Claude Code）：https://code.claude.com/docs/en/sub-agents

---

## 3. Google ADK（Agent Development Kit）—— Session/State/Memory + Runtime 事件循环 + Graph 重试/超时/人工输入

**核心机制**
- **三层上下文**：**Session**（当前对话线程，含有序 Events）、**State**（`session.state`，仅当前会话的临时数据，按 key 读写）、**Memory**（跨会话、可检索的长期知识，由 MemoryService 从已完成 Session 摄取）。
- **SessionService / MemoryService 可插拔存储后端**：本地内存会随重启丢失，生产用数据库/云后端持久化。
- **Runtime 事件循环（Event Loop）**：Runner 消费 Event、驱动 Agent、调用工具、产出新 Event；支持 **Resume Agents**、**Cancel Agent Runs**、RunConfig。
- **多 Agent 工作流**：Sequential / Loop / Parallel 模板 + Agent routing；ADK TS 2.0 新增 **Graph Workflows**（显式图、路由、数据处理、human-input、retries/timeouts、dynamic workflows）。

**如何保证可靠 / 完整执行**
- **节点级 RetryConfig + timeout**：`@node(retry_config=RetryConfig(max_attempts=3, initial_delay=1.0, retryable_error_filter=...), timeout=10.0)`——指数退避、**只重试可能成功的错误**（连接错误/超时），其余立即失败；节点失败先在节点内耗尽重试才上浮到工作流。
- **Graph human-input**：图中显式人工输入节点；事件以追加方式持久化到 Session，崩溃后可 resume。
- 服务注册（Service registration）把有状态工具与运行时解耦。

**可借鉴点**
- 把"重试策略（次数/初始延迟/可重试错误谓词）+ 超时"做成**每个节点的一等配置**，而不是全局隐式重试。
- Session（事件流）/ State（键值）/ Memory（长期检索）三分法清晰，可直接映射到我们的存储设计。

**出处**
- 会话上下文（Session/State/Memory）：https://adk.dev/sessions/
- Runtime 事件循环：https://adk.dev/runtime/event-loop/
- Resume：https://adk.dev/runtime/resume/　Cancel：https://adk.dev/runtime/cancel/
- Graph 重试与超时：https://adk.dev/graphs/retry/
- Graph 人工输入：https://adk.dev/graphs/human-input/

---

## 4. Microsoft AutoGen / Semantic Kernel（现状：演进为 Microsoft Agent Framework）

> 重要事实核对：截至调研时，**AutoGen 主仓库已归档（archived），官方不再维护**，新用户被引导到继任者 **Microsoft Agent Framework（MAF，AutoGen + Semantic Kernel 的合体，生产可用/长期支持）**。引用时应以 MAF 为准，AutoGen 仅作历史参考。

**AutoGen（已归档，仍可借鉴其状态模型）**
- **save_state() / load_state()**：Agent 级返回 `AssistantAgentState`（含 `llm_messages`）；Team 级 `save_state()` 返回 `TeamState`，内含每个成员 Agent 的状态、manager 的 `message_thread / current_turn / next_speaker_index`、`team_id` 等；状态是可序列化 dict，可落盘/入库后在新进程 `load_state()` 恢复。
- **Core 基于 actor model**：Agent 间异步消息传递，天然适合并发与分布式编排。

**Semantic Kernel / Microsoft AgentFramework 的企业向能力（应重点参考继任者）**
- **Workflow / 编排、人在回路、可观测（OpenTelemetry）、函数/插件模型、失败处理**是其企业卖点。
- 迁移指南：https://learn.microsoft.com/en-us/agent-framework/migration-guide/from-autogen/

**可借鉴点**
- TeamState 把"**当前轮到谁（next_speaker_index/current_turn）**"显式持久化——多 Agent 调度光存消息不够，还要存调度游标。
- 选型警示：不要在新项目里押注已归档框架；但"可序列化、带版本号（`version: 1.0.0`）的状态对象"是好实践。

**出处**
- AutoGen 状态管理：https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/tutorial/state.html
- 继任者：https://github.com/microsoft/agent-framework

---

## 5. AWS Bedrock Agents —— 托管编排循环 / Rationale-Action-Observation / Trace / 会话存储

> 现状：Bedrock Agents（Classic）已进入 maintenance mode，新代码定义 Agent 走 **Strands Agents SDK + Amazon Bedrock AgentCore**。其托管运行时模型仍具参考价值。

**核心机制（运行时三步）**
1. **Pre-processing**：分类/校验输入；
2. **Orchestration（ReAct 式循环）**：模型生成 **rationale（推理依据）**→ 预测要调用的 action group（OpenAPI/函数 schema）或查询知识库 → 参数不足则向用户 reprompt 或检索补全 → 调用 Lambda/返回控制（return of control）→ 生成 **observation** 回灌 → 循环直至给用户最终答复或继续追问；
3. **Post-processing**：格式化最终回复（默认关闭）。
- 组件：Foundation model + Instructions + Action groups（OpenAPI schema + Lambda）+ Knowledge bases + 四段可定制 prompt 模板（pre/orchestration/KB/post），`prepare` 打包成可运行版本。

**如何保证可靠 / 完整执行**
- **会话存储（sessions store）+ prompt store**：跨 `InvokeAgent` 保留对话历史并持续增强编排提示。
- **Trace（可观测）**：运行时开启 trace 可逐步追踪 rationale / action / query / observation，含每步完整 prompt 与 FM 输出、API 响应、KB 结果——用于审计与定位。
- **Return of control**：高风险动作可把执行权交还给宿主应用（相当于托管版 HITL 闸门）。

**可借鉴点**
- 强制模型先输出 **rationale 再选动作**，并全程 trace，是"可审计决策链"的范式。
- action 以 **OpenAPI schema** 声明参数（含需向用户澄清的参数），把"参数不全→追问"做成运行时原生能力。

**出处**
- 工作原理：https://docs.aws.amazon.com/bedrock/latest/userguide/agents-how.html
- Trace 事件：https://docs.aws.amazon.com/bedrock/latest/userguide/trace-events.html
- AgentCore / Strands：https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agentcore-get-started-cli.html

---

## 6. LangGraph Platform —— Checkpointer / Interrupts / Durable execution / Store（最完整的"流程可靠性"参照）

**核心机制**
- LangGraph 是"**低层、长运行、有状态 Agent/工作流**编排框架"，执行模型是图 + **super-step（超级步）**。

**如何保证可靠 / 完整执行（这是六家里最体系化的）**
- **Checkpointer（检查点）**：在**每个 super-step 末**保存图状态快照，按 **thread（线程）** 组织，必须用 `thread_id` 作为持久游标。
  - **容错**：某 super-step 的节点失败，可从上一个成功 super-step 重启（`invoke(None, config)` 加载最新检查点并重试未完成工作）。
  - **pending writes（写前暂存）**：同一 super-step 内还会持久化各节点已完成的写入（task），并行兄弟节点失败时，成功节点的写入**无需重算**。
  - **时间旅行**：`get_state_history()` 取历史快照重放；每个 checkpoint 含 `values/config(thread_id, checkpoint_ns, checkpoint_id)/metadata(source, writes, step)/created_at/parent_config`；子图用 checkpoint namespace 隔离。
  - 生产用 `PostgresSaver`（`InMemorySaver` 重启即丢），并建议对旧检查点做保留期清理。
- **Interrupts（动态中断 = HITL）**：在节点任意位置调用 `interrupt(payload)`（可带 `response_schema` 做恢复值校验），图**无限期等待**，检查点写入精确状态（即使处于 error 态也能恢复）；恢复时 `graph.invoke(Command(resume=value), config)`，该值成为 `interrupt()` 的返回值，被中断节点从头重放。区别于静态 breakpoint，interrupt 是动态、可条件化的。
- **Store**：跨 thread 的长期键值记忆（区别于 thread 内短期 checkpoint）。
- **Durable execution**：官方把"跨失败持久、可运行很久、从恰好中断处自动恢复"列为头号能力。
- **LangSmith**：可视化执行路径、状态迁移、运行时指标。
- Agent Server / LangGraph Platform 自动托管 checkpointer/store、任务队列与长运行部署。

**可借鉴点**
- **super-step + 检查点 + pending writes + thread 游标**是自研"可靠状态机"最值得照搬的模型（既支持并行节点的部分完成复用，又支持时间旅行）。
- HITL 用"函数内 `interrupt()` + 恢复时注入返回值 + schema 校验"，比回调式审批更易测试、可重放。

**出处**
- Persistence：https://docs.langchain.com/oss/python/langgraph/persistence
- Checkpointers：https://docs.langchain.com/oss/python/langgraph/checkpointers
- Interrupts(HITL)：https://docs.langchain.com/oss/python/langgraph/interrupts
- 仓库 README（durable execution/HITL 能力宣言）：https://github.com/langchain-ai/langgraph

---

# 二、社区方案（Community）

## 7. Anthropic《Building Effective Agents》—— workflow vs agent 的工程边界

- **核心机制**：明确区分 **Workflows（LLM 与工具沿预定义代码路径编排）** 与 **Agents（模型自主决定路径）**。给出可组合积木：augmented LLM、prompt chaining、routing、parallelization（sectioning/voting）、**orchestrator-workers**、evaluator-optimizer。
- **可靠性观点**：好 Agent 在每个步骤都从环境拿 **ground truth**（工具结果/代码执行）来评估进展；在**检查点**或遇阻时暂停等人；任务可在完成时终止，但应设置**停止条件（如最大迭代数）**保持控制；能用单次调用/固定 workflow 解决就别上自主 agent（可预测性）。
- **可借鉴点**：可靠性设计先问"这步能否用确定性 workflow 固定"，把模型自由度限制在真正需要动态决策的节点；orchestrator-workers + evaluator-optimizer 是子任务编排与质量闸门的基础范式。
- 出处：https://www.anthropic.com/research/building-effective-agents

## 8. SWE-agent 与 ACI（Agent-Computer Interface）—— 接口设计决定可靠性

- **核心机制**：论文提出 LM Agent 是"新型终端用户"，需要专门设计的 **Agent-Computer Interface**，而非裸用人类工具。SWE-agent 为代码编辑/仓库导航/执行测试定制了带反馈的命令接口，在 SWE-bench 上把表现从非交互 LM 大幅拉高（论文报告 12.5% pass@1，历史背景值）。
- **可靠性观点**：**工具的语法、输出格式、错误反馈、约束（如窗口化查看、lint 反馈）直接决定 Agent 犯错率**——Harness 的工具层要"为模型设计"，而不是直接暴露原始 shell/API。
- **可借鉴点**：每个工具都应返回结构化、可被模型消化的成功/失败反馈；限制输出长度、给明确错误提示、把危险操作显式化（这与"错误回灌模型自愈"互补）。
- 出处：https://arxiv.org/abs/2405.15793　项目：https://swe-agent.com

## 9. Claude Code《A harness for every task: dynamic workflows》—— Harness 即"动态生成的多 Agent 工作流"

- **核心机制**：Claude Code 能**动态编写并编排自己的多 Agent harness**，三原语 `agent()`（派生单 subagent）、`parallel()`、`pipeline()`；可为每个 subagent 选模型、在独立 **worktree** 隔离运行；**工作流被中断（用户操作/退出终端）后，resume 会话可从断点续跑**。
- **为何需要**：单一上下文窗口长跑会出现上下文污染/自我偏好等失效；独立、聚焦、隔离目标的 subagent 更可靠。
- **六大可复用模式**：classify-and-act、**fan-out-and-synthesize（fan-out + 屏障 barrier 汇总）**、**adversarial verification（每个产出配一个对抗式校验 agent）**、generate-and-filter、tournament（两两比较，比较判断比绝对打分可靠）、**loop-until-done（满足停止条件而非固定遍数）**；以及 deep verification（每条事实声明一个核查 agent）、rule-by-rule review（每条规则一个干净上下文的 verifier + 一个 skeptic 降误报）。
- **可借鉴点**：把"对抗式校验 / 屏障汇总 / 条件式循环"做成 Harness 的内置编排算子；worktree 级隔离是并行副作用的稳妥手段；注意动态工作流更耗 token，适合复杂高价值任务。
- 出处：https://claude.dev/blog/a-harness-for-every-task-dynamic-workflows-in-claude-code/

## 10. Cognition《Don't Build Multi-Agents》—— 上下文工程的反向警示

- **核心论点（上下文工程原则）**："Share context（共享上下文）/ Actions carry implicit decisions（动作隐含决策）"。反对在**共享、可写、依赖紧密的环境**（如同改一个代码库）里盲目拆多 Agent——上下文在子 Agent 间割裂会丢决策依据、冲突难收敛。
- **可靠性观点**：并行拆分最适合**只读、可清晰分区、上下文不需要大量共享**的子任务；对强耦合任务，单 Agent + 好工具往往更可靠。
- **可借鉴点**：Harness 的子任务编排要先判断"**子任务间是否共享可写状态**"；强耦合并行要用 worktree/分支隔离 + 明确合并/校验屏障，而非放任多个 agent 直接写同一状态。
- 出处：https://cognition.com/blog/dont-build-multi-agents

## 11. 12-Factor Agents（HumanLayer）—— "可靠 Agent 大多是确定性软件"

- **核心主张**：真正可靠的"Agent"大多是确定性代码，只在恰当时机 sprinkle LLM；核心循环 = LLM 选下一步（结构化 tool call）→ **确定性代码执行** → 结果追加进上下文 → 直到"done"。
- **与流程执行直接相关的因子**：
  - **Factor 5 统一执行状态与业务状态（Unify execution state and business state）**；
  - **Factor 6 用简单 API 实现 Launch / Pause / Resume**；
  - **Factor 7 用工具调用来联系人类（Contact humans with tool calls）**——把"找人"也建模成一次可持久化的工具调用；
  - **Factor 8 拥有你自己的控制流（Own your control flow）**——别被框架黑盒锁死；
  - **Factor 9 把错误压缩进上下文窗口（Compact Errors into Context Window）**；
  - **Factor 12 让 Agent 成为无状态 reducer（stateless reducer）**：`(state, event) -> new state`，从而可重放、可恢复、可测试。
- **可借鉴点**：把 Agent 运行时实现成**事件溯源（event-sourced）的纯 reducer**，执行状态与业务状态落同一处，暂停/恢复就是简单的读写 API——这与 LangGraph checkpointer、Temporal replay 在哲学上完全一致。
- 出处：https://github.com/humanlayer/12-factor-agents

## 12. Durable execution 用于 Agent：Temporal（及 DBOS / Restate / Prefect / Hatchet / Azure Durable Task / Airflow）

- **核心机制（以 Temporal 为例）**：把 **Agent 编排循环（loop/工具选择/handoff）放在 Workflow（确定性、可重放）**，把**模型调用与所有 I/O 工具放在 Activity（非确定、可重试）**。Temporal 官方 OpenAI Agents 集成用插件把每次模型调用重定向为 Activity——**模型调用被持久重试，且在 Workflow 重放时不会重复执行**；Worker 重启后 Agent 存活，可运行很长时间。
- **如何保证可靠/完整执行**：
  - **Event sourcing + replay**：Workflow 历史持久化，崩溃后用历史重放重建状态；Activity 结果已记录则不重复调用（避免重复扣款等）。
  - **可配置 `retry_policy`、各类 timeout（start_to_close / schedule_to_start / heartbeat）**、cancellation、版本化（versioning intent）。
  - **HITL**：用 Signal/Update 把人工决策送进长事务；Timer 支持长等待（人可以几小时后审批）。
  - 工具边界清晰：确定性 `@function_tool` 跑在 Workflow；任何 I/O 必须 `activity_as_tool()` / Nexus Operation。
- **行业证据**：OpenAI Agents SDK 与 PydanticAI 都把 Temporal/DBOS/Restate/Prefect/Hatchet/Azure Durable Task/Airflow 列为官方 durable 后端（PydanticAI 称"Agent 可在崩溃/重启后存活"，并标注**每 Agent 一个 durable 引擎**、活动为 at-least-once 投递故仍需幂等）。
- **可借鉴点**：长事务/跨天审批/需 exactly-once 语义的副作用，优先接成熟 durable 引擎而不是自研"重试+存盘"；严格区分"确定性编排"与"非确定副作用"，非确定部分必须可重放去重。
- 出处：
  - Temporal × OpenAI Agents（Python）：https://docs.temporal.io/develop/python/integrations/openai-agents
  - Temporal 集成（OpenAI SDK 仓库内）：https://github.com/temporalio/sdk-python/tree/main/temporalio/contrib/openai_agents
  - PydanticAI Durable Execution：https://pydantic.dev/docs/ai/capabilities/durable_execution/overview/
  - DBOS × OpenAI Agents：https://docs.dbos.dev/integrations/openai-agents
  - Restate durable agents：https://docs.restate.dev/ai

---

# 三、GitHub 开源（Open Source）

> 说明：调研环境中 GitHub star 计数接口不可直连，故下表不杜撰具体数字，只给可访问仓库 URL 与**可靠性机制**（以官方文档/README 实证为准）。AutoGen 与 ControlFlow 已归档，选型需谨慎。

## 13. openai/openai-agents-python
- **机制 / 可靠性**：轻量、provider 无关（Responses + Chat Completions + 100+ LLM）；核心 Agent/Tools/Handoffs/Guardrails；**Sandbox agents**（容器内长时间工作，含 manifest/permissions/snapshot/capabilities/filesystem/shell/memory）；Tracing；RunState 持久化审批中断；与 Temporal/Airflow/DBOS/Restate/Dapr 的 durable 集成。
- **可借鉴点**：把"沙箱能力（fs/shell/快照）"和"运行循环"做成可声明的 capability；错误回灌 + 审批中断 + durable 后端三层防线。
- URL：https://github.com/openai/openai-agents-python

## 14. anthropics/claude-agent-sdk-python（及 -typescript）
- **机制 / 可靠性**：以库运行 Claude Code 的 agent loop；sessions 自动落盘、resume/fork；`enable_file_checkpointing` 文件回滚；hooks（PreToolUse 拦截/PostToolUse 审计/PreCompact 归档）；permission mode；`max_turns`/`max_budget_usd`；类型化终止态；subagents 上下文隔离。
- **可借鉴点**：对话检查点与文件检查点分离；hook 作为权限/审计/补偿接缝；预算+轮数双封顶。
- URL：https://github.com/anthropics/claude-agent-sdk-python

## 15. langchain-ai/langgraph（+ LangGraph Platform）
- **机制 / 可靠性**：图 + super-step；**checkpointer 每步落盘（Postgres/SQLite）**、pending writes、thread 游标、time-travel；动态 `interrupt()` + `Command(resume=)` HITL；store 长期记忆；LangSmith 追踪；Platform 托管持久化与长运行。
- **可借鉴点**：最完整的"检查点 + 中断 + 容错重放"开源参照实现。
- URL：https://github.com/langchain-ai/langgraph

## 16. microsoft/autogen（已归档 → 迁移到 microsoft/agent-framework）
- **机制 / 可靠性**：actor-model 异步消息；`save_state/load_state`（Agent/Team 两级，含 manager 调度游标 next_speaker_index/current_turn、team_id、版本号）。
- **可借鉴点**：多 Agent 要持久化"调度游标"；新项目用 MAF，勿新押注 AutoGen。
- URL：https://github.com/microsoft/autogen　继任：https://github.com/microsoft/agent-framework

## 17. crewAIInc/crewAI
- **机制 / 可靠性**：双范式——**Crews**（自主协作）+ **Flows**（事件驱动、精确控制：`@start/@listen/@router`、结构化 Pydantic state、branching/routing、`or_/and_` 条件组合）；任务支持 `human review`、`output_pydantic/output_json` 结构化输出、guardrails、memory；企业版 tracing/observability、统一控制面；README 明确"随系统长大加入 deterministic steps、human input、structured outputs、**checkpointing**"。
- **可借鉴点**："自主 Crew + 确定性 Flow"混搭：把需要确定性/审批/检查点的关键路径放在 Flow，把开放式子目标交给 Crew。
- URL：https://github.com/crewAIInc/crewAI

## 18. PrefectHQ/ControlFlow（已归档 → 并入 Marvin）
- **机制 / 可靠性**：task-centric——离散、可观测的 **Task** + 专门 **Agent** + 组合成 **Flow**；类型安全的结构化结果；可调"控制 vs 自主"平衡；**原生 Prefect 3.0 可观测**（继承 Prefect 的持久任务/重试/调度基因）。
- **可借鉴点**：把工作显式建模成"可观测任务清单"而非一次黑盒循环（仓库已归档，思想可借，依赖慎选）。
- URL：https://github.com/PrefectHQ/ControlFlow　去向：https://github.com/prefecthq/marvin

## 19. pydantic/pydantic-ai
- **机制 / 可靠性**：类型化、可扩展的 agent loop；**model fallback（一个 provider 失败切另一个）**；端到端类型/结构化输出；**Durable Execution 抽象**：同一 Agent 可跑在 Temporal/DBOS/Prefect/Restate/Hatchet/AWS Lambda/Azure Durable Task/Airflow 上；`durable=False` 把确定性工具留在 workflow、I/O 走 durable unit；明确活动 **at-least-once** 故副作用要幂等；基于 Logfire 的可观测；GitHub Actions harness。
- **可借鉴点**：用一个 `Durability` 能力接口屏蔽底层 durable 引擎差异；确定性编排/非确定活动显式分离 + 幂等纪律。
- URL：https://github.com/pydantic/pydantic-ai

## 20. All-Hands-AI/OpenHands
- **机制 / 可靠性（现状）**：项目已演化为 **Agent Canvas——自托管的"编码 Agent 控制中心"**，可在本地/远程/云后端上运行 OpenHands、Claude Code、Codex、Gemini 等 **ACP 兼容** Agent；预构建 automations、自托管、跨后端编排。
- **可借鉴点**：Harness 正在"平台化/标准化（ACP）"——值得跟踪其运行时隔离、后端抽象与自动化（重试/审批）机制；作为多运行时统一控制面的参考。
- URL：https://github.com/All-Hands-AI/OpenHands

## 21.（补充）princeton-nlp / SWE-agent 与 temporalio/sdk-python
- **SWE-agent**：ACI 工具接口 + agent 循环的开源实现，可靠性来自"为模型定制的工具反馈 + 受控环境"。https://github.com/princeton-nlp/SWE-agent
- **Temporal Python SDK**：内含 `temporalio/contrib/openai_agents` 官方集成（模型调用即 Activity、重放不重复）。https://github.com/temporalio/sdk-python

---

# 四、横向对比速查表（按"可靠完整执行"维度）

| 方案 | 工具调用循环 | 状态/检查点 | 重试/补偿 | 人在回路审批 | 子任务编排 | 可观测 | 权限/沙箱 | 长事务/中断恢复 |
|---|---|---|---|---|---|---|---|---|
| OpenAI Agents SDK | ✅ Runner loop | ✅ RunState 序列化 + sessions | ✅ 错误回灌/错误处理器；durable 引擎托底 | ✅ 工具审批中断（持久/防重放/幂等键） | ✅ Handoffs / agent-as-tool | ✅ Tracing spans | ✅ Sandbox agents/manifest/permissions | ✅ Temporal/DBOS/Restate/Airflow/Dapr |
| Claude Agent SDK | ✅ turn loop | ✅ sessions 写盘 + 文件 checkpoint | ✅ 结构化重试上限/错误终止态 | ✅ permission mode + hooks | ✅ subagents 隔离 | ✅ hooks/result 元数据 | ✅ permissions + 沙箱 | ✅ resume/fork + rewind_files |
| Google ADK | ✅ Event Loop | ✅ Session/State/Memory + 可插拔后端 | ✅ 节点级 RetryConfig+timeout | ✅ Graph human-input | ✅ Sequential/Loop/Parallel/Graph | ✅ events | ✅ service/工具隔离 | ✅ resume/cancel run |
| MS AutoGen→MAF | ✅ actor 消息 | ✅ save/load TeamState（含调度游标） | ⚠️ 主要靠自研/MAF | ✅（MAF 强化） | ✅ GroupChat/team | ✅（MAF/OTel） | ⚠️ 依赖宿主 | ⚠️ 状态可序列化恢复 |
| AWS Bedrock | ✅ 托管 rationale-action-observation | ✅ sessions/prompt store（托管） | ✅ 托管重放/return control | ✅ return of control/reprompt | ✅ action groups | ✅ 逐步 trace | ✅ Lambda/权限边界 | ✅ 托管（AgentCore/Strands 新栈） |
| LangGraph | ✅ 图 super-step | ✅✅ checkpointer 每步 + pending writes | ✅ 从上一 super-step 重启 | ✅✅ 动态 interrupt+Command(resume) | ✅ subgraph/分支/并行 | ✅ LangSmith | ⚠️ 自建（Platform 补强） | ✅✅ durable execution/time-travel |
| CrewAI | ✅ Crew/Flow | ✅ Flow 结构化 state/checkpoint | ⚠️→✅（Flow/平台增强） | ✅ task human review | ✅ Crews + Flow 路由 | ✅ tracing/控制面 | ⚠️ 自建 | ✅ Flow + checkpoint |
| PydanticAI | ✅ typed loop | ✅（durable 后端） | ✅ model fallback + 引擎重试 | ✅（通过 durable/harness） | ⚠️ 组合 | ✅ Logfire | ⚠️ capability | ✅✅ Temporal/DBOS/Restate 等 |
| Temporal 托底 | ✅（承载上面 loop） | ✅✅ event history replay | ✅✅ retry policy + timeout | ✅ Signal/Update + Timer | ✅ workflow/child workflow | ✅ 历史/可视化 | ✅ Activity 边界 | ✅✅ 崩溃不丢、可跨天 |

图例：✅✅ 该维度最强/最体系化；✅ 原生支持；⚠️ 需自建或依赖外部/已归档。

---

# 五、可靠流程执行 Harness 的最小能力清单（Minimum Capability Checklist）

> 按"没有它就无法保证完整可靠执行"的优先级排列。**P0 是必做底线，P1 是生产级要求，P2 是增强项。**

### A. 执行内核
- [P0] **确定性工具调用循环**：`模型决策 → 结构化 tool call → 确定性执行 → 结果/错误回灌 → 再决策`，直到"完成"或终止条件。
- [P0] **显式终止态枚举**：success / max_turns / max_budget / error_during_execution / invalid_output / interrupted，且任何终止态都带可用于恢复的 run/session id。
- [P0] **轮数 + 预算 + 超时三重封顶**（防失控与成本失控）。

### B. 状态与恢复（完整性的核心）
- [P0] **每个 super-step 落检查点**（状态快照 + 步骤号 + 父检查点），持久化到进程外（Postgres/Redis 等，而非内存）。
- [P0] **稳定的 run/thread 游标**：同一 id 恢复同一进度；新 id 开新线程。
- [P0] **副作用幂等键（idempotency key）**：所有对外写操作（付款/发消息/改单）必须带稳定去重键——审批/检查点都不保证恰好一次。
- [P1] **pending writes / 写前暂存**：并行节点部分失败时，已完成节点的结果不重算。
- [P1] **双状态分离**：对话/执行状态（可 resume）与外部世界状态（文件/第三方，需 checkpoint/补偿）分开管理；裸 shell 副作用要可追踪或隔离。
- [P1] **time-travel / 重放**：可从任意历史检查点重放（调试 + 恢复）；编排逻辑必须确定性可重放。
- [P2] 检查点保留期清理、状态 schema 版本化（长任务代码升级后能路由到匹配版本）。

### C. 错误、重试与补偿
- [P0] **错误回灌模型自愈**（工具不存在/参数错/瞬时失败转成结构化 observation）。
- [P0] **节点/工具级重试策略**：max_attempts、初始/最大退避、可重试错误谓词（只重试可能成功的错误）、单次超时。
- [P0] **模型/Provider fallback**（一个模型失败切备用模型）。
- [P1] **补偿/回滚（saga）**：对不可逆副作用登记补偿动作；文件类改动提供 rewind 到 checkpoint。
- [P1] **结构化输出校验 + 有界重试**，失败走兜底而非无限循环。

### D. 人在回路（HITL）
- [P0] **durable interrupt**：可在任意步骤暂停并持久化，无限期等待；恢复时注入决策值并支持 schema 校验（LangGraph interrupt / OpenAI RunState interruption）。
- [P0] **权限闸门**：危险工具默认需审批（allowlist / ask / deny），审批可 sticky 或 per-call。
- [P1] **服务端持有快照 + 审批人身份来自鉴权中间件 + 原子 owner-check 防并发与重放**；客户端只拿待批细节与不透明 id。
- [P1] 审批前后各跑一次护栏（时效性复验）；支持部分批准、批量中断。
- [P2] 升级/转派（escalation）、超时默认策略、审批人视图（只显示其有权看到的字段）。

### E. 子任务编排
- [P0] **subagent 上下文隔离**：子任务独立上下文，仅回传结构化结论（屏障 barrier 汇总）。
- [P1] **fan-out/synthesize、条件路由、loop-until-done（停止条件而非固定遍数）**。
- [P1] **副作用隔离**：并行写操作走 worktree/分支/命名空间，合并前对抗式校验（强耦合共享可写状态不盲目并行）。
- [P2] **对抗式验证 / generate-filter / tournament** 等质量算子。

### F. 可观测 / 追踪
- [P0] **结构化 trace/span**：一次 run、每次模型调用、工具、handoff、审批、护栏都成 span；记录 rationale/入参/结果/耗时/token/成本。
- [P0] 失败现场可回放（输入、工具输出、错误栈）。
- [P1] 导出前敏感信息脱敏；指标（成功率/重试率/审批率/时延/成本）与告警。
- [P2] 可视化执行图与状态迁移（LangSmith / Temporal Web 式）。

### G. 权限 / 沙箱 / 安全
- [P0] **最小权限工具清单** + 文件系统/Shell/网络的 capability 声明与默认拒绝。
- [P0] 不可信工具输出按数据处理（防提示注入驱动越权工具）。
- [P1] 容器/沙箱执行（manifest、快照、资源限额）；密钥不下发到序列化状态。
- [P2] 每工具审计日志、数据驻留与隔离。

### H. 长事务 / 调度
- [P1] 跨分钟/小时/天的任务由 **durable 引擎（Temporal/DBOS/Restate/Prefect/Azure Durable Task/Airflow）** 或等效 event-sourcing 运行时承载，崩溃/重启/worker 漂移后自动续跑。
- [P1] 确定性编排 vs 非确定 Activity 严格分层；Signal/Update/Timer 接长等待审批。
- [P2] 任务队列、优先级、取消/暂停的持久传播。

---

# 六、建议的状态机（Reference State Machine）

把一次 Agent 运行建模为**持久化状态机 + 事件溯源 reducer**（`new_state = reduce(old_state, event)`）。状态在每次转移时原子落检查点。

### 6.1 Run 级状态（粗粒度）

```
                    ┌──────────────┐
   create/launch ──▶│   PENDING    │
                    └──────┬───────┘
                           │ start worker
                           ▼
                    ┌──────────────┐   turn 产出最终结构化结果      ┌──────────────┐
                    │   RUNNING    │──────────────(validate)──────▶│  SUCCEEDED   │
                    │ (agent loop) │                                └──────────────┘
                    └──┬───┬───┬───┘
   需要工具审批/补输入    │   │   │ 命中护栏/权限拒绝
   持久化中断            │   │   ├──────────────────────────────┐
        ┌───────────────┘   │                                  ▼
        ▼                    │ 瞬时错误且可重试               ┌──────────────┐
 ┌───────────────┐          │   ┌──────────────┐             │   REJECTED   │
 │ WAITING_HUMAN │          ├──▶│  RETRYING    │ (退避/有界)   │ (guardrail/  │
 │(durable       │  resume  │   └──────┬───────┘              │  permission) │
 │ interrupt)    │◀─────────┤          │ 重试耗尽/不可恢复       └──────────────┘
 └──────┬────────┘          │          ▼
        │ approve/reject    │   ┌──────────────┐ 可恢复错误   ┌──────────────┐
        └──────────────────▶├──▶│   FAILED     │────────────▶│ SUSPENDED /  │
                             │   └──────────────┘             │  RESUMABLE   │◀─ 崩溃/重启
        超 max_turns/budget  │                                └──────┬───────┘   从最后检查点
                             ▼                                       │ resume     自动加载
                    ┌──────────────┐                                 └───────────▶ RUNNING
                    │  CANCELLED   │（持久取消传播到正在执行的工具/子任务）
                    └──────────────┘
```

要点：
- **WAITING_HUMAN 是持久态**：状态与待批项落库，进程可死；恢复靠 run/thread id + 检查点。
- **SUSPENDED/RESUMABLE**：任何崩溃都落到"最后一个成功 super-step"，恢复时重放确定性步骤、跳过已完成副作用（靠幂等键/活动结果去重）。
- **RETRYING 有界**：次数/退避/可重试谓词明确；耗尽 → FAILED（可人工介入转 RESUMABLE）。
- 取消必须持久化并向子任务/外部活动传播（避免孤儿执行）。

### 6.2 Step / Tool 级状态（细粒度，配合 saga 补偿）

```
PLANNED
  └─▶ GUARDRAIL_CHECK(pre / approval 前)
        ├─ fail ─▶ BLOCKED
        └─ pass  ─▶ NEEDS_APPROVAL ─(approve)─▶ GUARDRAIL_REVALIDATE ─▶ SCHEDULED
                       │(reject)                                 │
                       ▼                                         ▼
                   REJECTED                                  RUNNING (执行活动, 带 idempotency_key)
                                                                 ├─ ok ─▶ SUCCEEDED ─▶(写 observation)
                                                                 ├─ transient err ─▶ RETRYING(backoff) ─▶ RUNNING
                                                                 └─ fatal ─▶ FAILED ─▶ COMPENSATING ─▶ COMPENSATED
```

- 每次转移追加一条 **event**（event sourcing），检查点 = 该步骤的 reducer 结果。
- 并行节点：每个节点独立上述状态机，父节点在 **barrier** 等待；用 pending writes 复用已成功者。
- 不可逆动作登记 `compensate()`（COMPENSATING→COMPENSATED），文件类可用 checkpoint rewind。

### 6.3 最小持久化数据模型（建议）

- `runs(run_id, thread_id, state, current_step, version, created_at, updated_at, owner)`
- `checkpoints(checkpoint_id, run_id, parent_checkpoint_id, step, state_snapshot, metadata, created_at)`
- `events(event_id, run_id, seq, type, payload, created_at)`（追加不可变，用于重放/审计）
- `interrupts(interrupt_id, run_id, checkpoint_id, kind, payload, response_schema, status, assignee, expires_at)`
- `tool_invocations(id, run_id, tool, args_hash, idempotency_key, status, attempts, result_ref, created_at)`
- `compensations(action_id, run_id, compensate_action, status)`、`traces/spans`（可走 OTel/LangSmith 后端）。

### 6.4 一句话工程原则
> **把 Agent 写成一个无状态 reducer（12-Factor #12）：状态在每步落检查点（LangGraph 式），副作用一律带幂等键、放进可重放的 Activity（Temporal 式），人是一次持久化的工具调用式中断（12-Factor #7），所有决策与动作进同一条 trace（OpenAI/Bedrock 式）。** 这样"完整可靠执行"由运行时保证，模型只负责在每个检查点之后决定下一步。

---

# 附录：本次调研引用的可访问 URL 汇总

官方文档
- OpenAI Agents SDK：running_agents / handoffs / guardrails / tracing / human_in_the_loop（https://openai.github.io/openai-agents-python/）
- Claude Agent SDK：overview / agent-loop / sessions / file-checkpointing / hooks（https://code.claude.com/docs/en/agent-sdk/overview）
- Google ADK：sessions / runtime/event-loop / runtime/resume / graphs/retry / graphs/human-input（https://adk.dev/）
- AWS Bedrock Agents：agents-how / trace-events（https://docs.aws.amazon.com/bedrock/latest/userguide/agents-how.html）
- LangGraph：persistence / checkpointers / interrupts（https://docs.langchain.com/oss/python/langgraph/persistence）
- AutoGen state：https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/tutorial/state.html ；MAF：https://github.com/microsoft/agent-framework

社区
- Anthropic Building Effective Agents：https://www.anthropic.com/research/building-effective-agents
- SWE-agent / ACI：https://arxiv.org/abs/2405.15793 ；https://swe-agent.com
- Claude dynamic workflows：https://claude.dev/blog/a-harness-for-every-task-dynamic-workflows-in-claude-code/
- Cognition Don't Build Multi-Agents：https://cognition.com/blog/dont-build-multi-agents
- 12-Factor Agents：https://github.com/humanlayer/12-factor-agents
- Temporal × Agents：https://docs.temporal.io/develop/python/integrations/openai-agents ；PydanticAI durable：https://pydantic.dev/docs/ai/capabilities/durable_execution/overview/

开源
- openai/openai-agents-python ・ anthropics/claude-agent-sdk-python ・ langchain-ai/langgraph ・ microsoft/autogen（→ microsoft/agent-framework）・ crewAIInc/crewAI ・ PrefectHQ/ControlFlow（→ prefecthq/marvin）・ pydantic/pydantic-ai ・ All-Hands-AI/OpenHands ・ princeton-nlp/SWE-agent ・ temporalio/sdk-python

> 注：调研期间环境的 web 搜索后端（本地代理 127.0.0.1:7897）连接失败，故改用直接抓取各官方文档/仓库的稳定 URL 完成取证；所有 URL 均在本次实际请求中返回 200 或被其官方重定向到现址。AutoGen、ControlFlow 已归档，AWS Bedrock Agents（Classic）已转维护模式并被 AgentCore/Strands 取代，选型与引用时已按现状标注。
