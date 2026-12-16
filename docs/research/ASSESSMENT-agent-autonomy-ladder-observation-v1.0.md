# ASSESSMENT — Agent 自主权阶梯 · 第一阶段「仅观测账本」业界调研 v1.0

> 归属：Operational Ontology P9（P8.0/P8.1 之后）· 2026-12-07 · Jerry 🦞
> 范围：为「**绝不自动放权**前提下先建 observation-only ledger（影子账本）」做业界三路调研
> 方法：官方/框架文档 · 社区工程方法 · GitHub 开源实现，三路交叉，不止本地个例
> 约束延续：零新增第三方依赖；不改 P1–P8 已上线语义；评测/观测**永不参与 allow/deny 自动决策**

---

## 0. 一句话结论

业界对"如何安全地给 agent 放权"高度收敛到同一模式：**分级阶梯（ladder）+ 从 shadow/observation-only 起步 + 用线上真实样本的"假想决策 vs 人类裁决"一致率等指标作为晋升证据 + 晋升是逐动作段（per segment）、带置信区间和回滚闸的人工决定，绝不由系统自动提权**。P9 第一阶段只做"影子账本 + 指标只读报告"，与业界 Stage 1（Shadow）完全对应，且不触碰当前 L0 人审语义。

---

## 1. 三路来源清单（官方 / 社区 / 开源）

### Lane 1 — AI Agent 官方与主流框架文档
| 来源 | 类型 | 要点 |
|---|---|---|
| Anthropic, *Building effective agents*（anthropic.com/research/building-effective-agents） | 官方 | agent 在 checkpoints / 遇阻时 pause 等人类反馈；evaluator-optimizer 需人类可表达反馈；强调 meaningful human oversight |
| Anthropic, *Measuring AI agent autonomy in practice*（2026，anthropic.com/research/measuring-agent-autonomy） | 官方·数据 | 用户随经验从"逐条批准"转向"监控+在关键处介入"：auto-approve 变多但 **interrupt 也变多**；有效监督≠批准每个动作，而是"能在要紧处介入"；软件工程因产物可测、可审、发布前可比对，监督特别有效 |
| LangChain / LangGraph, *Human-in-the-loop*（docs.langchain.com，interrupt / Command(resume)） | 官方框架 | 中间件按可配置策略对每个 tool call 判定是否 interrupt；决策四态 **approve / edit / reject / respond**；状态持久化、可暂停数小时~数天；风险动作必须在执行**前**拦截（intercept BEFORE the risky op, not after） |
| Google ADK, *Human-in-the-Loop in Workflows*（adk-go / ADK samples, LongRunningFunctionTool） | 官方框架 | 暂停是一等控制流（RequestInput + InterruptID 关联 + scheduler 持久化 RunState），不是异常；审批是外部异步过程（pending→approved） |
| Microsoft, *Introducing the Agent Governance Toolkit (AGT)*（2026-04，MIT；github.com/microsoft/agent-governance-toolkit） | 官方·开源 | 策略引擎在每个 action **执行前**确定性 fail-closed 裁决（YAML/OPA Rego/Cedar，<0.1ms p99）；决策落 tamper-evident audit log + Decision Record；含 kill switch、saga、执行环；宣称覆盖 10/10 OWASP Agentic |

### Lane 2 — 社区工程方法 / 标准讨论
| 来源 | 类型 | 要点 |
|---|---|---|
| *Agent Rollout: From Shadow Mode to Full Autonomy*（fintekcafe.com） | 社区·方法 | 五阶段 **shadow → suggest → act-with-approval → sampled-review → autonomy-within-hard-limits**；每阶段有"线上工作测得的退出标准"（一致率/override 率/错误成本/量）、按 segment 而非随机百分比放量的 canary、无需开会即触发的回滚；权限只在 stage gate 扩大。**证据门槛是算术不是感觉**：要以 95% 置信证明错误率<1%，需约 300 个已裁决样本 |
| Sobalabs, *AI Agent Autonomy Levels: 5 Levels From Operator to Observer*（引 arXiv:2506.12469, Feng/McDonald/Zhang 2025） | 社区·学术 | 五级按"人扮演的角色"划分；自主度是**风险商业决策**，与模型多聪明无关；"先与人并行跑 shadow，按工作段测一致率，只在一致率支持的段升级；每段设最小先例数，不准从极少样本外推" |
| metacto, *When AI Agents Should Act Autonomously* | 社区·方法 | Shadow（决定但不执行，比对人类）→ Supervised（执行+通知，全量回看）→ Sampled review（10–20% 抽检）→ Exception-based（仅异常回看） |
| makeyouragent.ai, *Agent Rollout Strategy*（引 Microsoft 受控测试） | 社区·方法 | 五级 offline-replay→shadow→suggestions→approval-gated→bounded-autonomy；**高批准率不是晋升证据**（衡量的是审批人习惯/点击疲劳）；晋升后要对"已批准动作"做事后抽检，统计认真审批人本会拒绝的比例；bounded autonomy 只在低风险信封内取消逐条批准 |
| NeuralTrust / Squirro / towardsai，HITL 2026 指南（引 Anthropic 2026-03 数据） | 社区·数据 | **Claude Code 用户 93% 的权限提示被批准 = approval fatigue（橡皮图章）**；结论：按后果与可撤销性分级、在模型之外用硬限制、给审批人看确切调用与触发规则、**沉默绝不是同意（unanswered → wait/refuse）**；要衡量"审查是否还真实" |
| im.version, *Shadow Mode Deployment* | 社区·方法 | shadow 分歧要打标：acceptable difference / harmful error / better-than-human / missing-context / policy mismatch；**分歧本身不是失败**（agent 有时更优）；每个 shadow 决策与 gate 检查写 immutable audit；部署权限与审查职责分离 |
| MindStudio, *Progressive Autonomy* | 社区·方法 | 每个动作映射风险级；样本常用 **100–500 实例/级**、错误率与误升级率低于阈值才考虑扩权；**门槛必须在部署前定死，不能跑完再定** |
| BetterClaw guardrails 校准 | 社区·经验值 | 三级审批（auto/queue/block）；校准三指标：override 率（<2% 可考虑 auto、>20% 说明 agent 错误太多）、误报/橡皮图章率（>15% 收紧）、审批延迟 |

### Lane 3 — GitHub / 开源实现
| 仓库 / 项目 | License | 如何分级 / 如何做"仅观测" |
|---|---|---|
| **microsoft/agent-governance-toolkit** | MIT | 执行前确定性 gate（YAML/OPA/Cedar），每个裁决写 tamper-evident Decision Record + audit；7 包可选装配；hook 主流框架不改业务码 |
| **Verax**（见 agentrust-io/awesome-ai-governance） | Apache-2.0 | MCP server 置于 agent 与工具之间：调用先过 policy gate、**执行前**写 signed decision record 到本地 ledger，执行后 effect 行与之对账；策略拿不准的 hold 给同机 operator；`verax verify` 离线只读回放 |
| **Penholder** | — | 预防性"写边界"：拦截对 system-of-record 的写，作为 durable PENDING proposal 持有，**人类批准后才 commit**；冲突 fail-closed；append-only、hash-chained、tamper-evident provenance log |
| **Oathline** | Python 无依赖 | 把人的"yes"精确绑定到当时展示的内容、单次执行、hash chain 检测编辑；需链尾锚定在日志之外 |
| **imranmali/human-in-the-loop-approval-agent** | 无第三方依赖 | 动作前不确定性检测→暂停→quorum/角色/escalation/过期→恢复；全程 SHA-256 hash-chain JSONL 审计；354 确定性测试（ManualClock 无网） |
| **systempromptio/awesome-ai-agent-governance / agentrust-io/awesome-ai-governance** | 策展清单 | Governed Autonomy Doctrine（五个治理面、29 条可测一致性准则，映射 NIST AI RMF / OWASP Agentic / IETF）；汇总 HumanLayer、toolmoat、Execlave、Proofpane、Praesidia、WitnessOS、Mandare 等——共性=**策略前置 + 签名/哈希链决策记录 + 效果事后对账 + kill switch** |
| agent-ros-bridge（机器人安全网关示例） | 开源 | Shadow Mode 记录 AI 提议 vs 人类决策；强制 200+ shadow 小时、>95% 一致率才分级 0→100% 放量；emergency stop 常可用（领域不同，方法可参考，门槛数字不照搬） |

> 说明：star 精确数未逐一核验（子代理超时，本轮由主会话直接检索）；AGT 据多源为 MIT、数千 star 量级。采用时以仓库实时元数据为准。

---

## 2. 自主权阶梯通用分级模型（综合多家，推荐 6 级）

| 级 | 名称 | agent 能做什么 | 人的位置 | 本系统映射 |
|---|---|---|---|---|
| **L0** | **Observe / Shadow（仅观测）** | 产出提案 + 确定性策略产出"假想裁决"；**不执行** | 人做所有真实裁决，系统记录假想 vs 实际 | **P9 第一阶段就建这个；当前写路径实际仍人审** |
| **L1** | Suggest（建议） | 起草动作/参数 | 人编辑并执行（agent 不触写） | 现有 propose 已具雏形 |
| **L2** | Approval-gated（逐次批准） | 命名人类每次批准后执行 | 逐次在环（in-the-loop） | **当前 OA 等外部写即此级（人类令牌 commit）** |
| **L3** | Sampled review（抽检） | 在已界定低风险信封内自动执行 | 事后按比例抽检（10–20%） | 远期，仅可撤销/内部动作 |
| **L4** | Bounded autonomy（硬限内自主） | 硬限额/速率/blast-radius 内自动 | on-the-loop 监控 + 随时 kill switch | 很远；不可撤销/外部/财务动作**永不**进入 |
| — | Full autonomy | — | — | **显式排除**：不可撤销外部写（如 OA 提交、付款、删除）永不自动 |

关键：分级是**按动作风险/可撤销性逐段（per action segment）独立晋升**，不是给整个 agent 一个总级别。

## 3. Observation-only 账本该记什么 + 晋升判定指标

### 3.1 每条影子记录字段（最小集）
- 绑定：`proposal_id`、`action_type`、`domain_id`、**risk_tier**、P8.1 的 `content_hash`（精确到"展示给人的那版内容"）。
- **假想侧（hypothetical）**：确定性策略在 validate 时的裁决 `allow / deny / escalate`、所依据 violations、`policy_version`。
- **实际侧（actual）**：人类最终 `approved / rejected / abstained(timeout·未审)`、actor_kind、令牌指纹（只存指纹不存令牌）。
- **对账**：`concordant`、`discord_kind`（见 3.2）、解析时间；关联 P8.1 `ont_writeback_effect.outcome`（confirmed/indeterminate/failed）作为后续质量信号。
- 元属性：`ladder_level='L0'`（本阶段恒定）、`observed_at/resolved_at`。

### 3.2 分歧分类（业界强调"分歧≠agent 错"，必须分类）
- `agree`：策略 pass 且人批准 / 策略 deny 且人拒绝。
- `human_blocked_when_agent_would_allow`：**最危险方向（假阴性/漏拦）**——guard 放行但人拦下；这是未来绝不能自动放权的硬信号。
- `agent_blocked_when_human_allowed`：过度拦截（业务摩擦，提示策略过严）。
- `human_edited`：人改了参数才批准（本系统当前 review 不支持改参，先预留，靠 content_hash 比对发现）。
- `abstained`：超时/无人审——**按"沉默≠同意"排除出一致率分母**，单列统计。

### 3.3 晋升判定指标（只产出报告，绝不自动提权）
按 `(action_type, risk_tier)` 分段：
- 已裁决样本数 `n_adjudicated`（不含 abstained）。
- 一致率，及其 **Wilson/置信区间下界**（不用裸比率；小样本不下结论）。
- **危险方向漏拦率 = human_blocked_when_agent_would_allow / n**（最关键，要求趋零并给置信上界）。
- 过拦率、edit 率、abstain/超时率。
- 事后质量：关联 confirmed/indeterminate/failed、回滚/补救率（滞后指标）。
- 橡皮图章检测：人"几乎不看就批"的比例（审批延迟过短 + 零编辑），提示该段人类 ground truth 不可信、不能作为晋升依据。

### 3.4 业界可参考的"毕业门槛"（标注证据强度）
- **≥300 个已裁决样本/段** 才谈统计结论（fintekcafe 明确给出 95% 置信证错误率<1% 的样本量级）；MindStudio 给 100–500 的经验区间。**【业界有数据，具体数 owner 定】**
- override 率 <2% 才考虑向自动档迁移、>20% 说明 agent 需先改进（BetterClaw 经验值，**工程经验非硬标准**）。
- 门槛**部署前定死**，不能跑完再挑（MindStudio）。
- 按段放量 canary + 无需开会的回滚触发 + 永久 kill switch（多家一致）。
- 不可撤销 / 外部 / 财务 / 法律影响动作：**永久保留人审，不参与晋升**（NeuralTrust/MindStudio/OWASP Excessive Agency）。

## 4. 对本系统 P9 第一阶段的具体启示

**最小可行（建）**：
1. 一张 append-only 影子表 `ont_autonomy_observation`（migration v16，纯新增、幂等、不碰热表）。
2. 一个纯函数、带版本的 `AutonomyPolicy.hypothetical(proposal) -> allow/deny/escalate`；**L0 阶段 allow 集合为空**（guard 过→escalate，guard 不过→deny，fail-closed），先把"人替 escalation 做的真实裁决"沉淀成数据。
3. 在治理路径内写入（validate 落假想、review 落实际并对账），**无任何 MCP/query 插入接口**，agent 不可写；可复用 P8.1 hash-chain/审计思路保 tamper-evident。
4. 只读指标查询/报告：分段一致率（带置信下界）、危险方向漏拦数、过拦/edit/abstain、outcome 关联。报告仅供 owner 决策。

**明确不做（第一阶段红线）**：
- 不新增任何自动执行/自动提权路径；不改 propose→validate→human-review→commit 契约。
- 指标/评测**不接入** allow/deny 决策（延续 P8 红线）。
- 不做自动晋升开关、不做"L3 抽检自动跑"；晋升永远是 owner 看完证据后的人工 stage-gate。
- 不引入第三方依赖（统计区间用标准库实现 Wilson）。
- 不把"高批准率"当安全；abstained 不算同意。

## 5. 风险与反模式
1. **橡皮图章 ground truth**：93% 批准率意味着人批可能不含信息——需审批延迟/编辑行为来甄别，否则用脏标签训练/晋升。
2. **小样本外推**：几十个样本就放权是主因事故之一；必须置信区间 + 每段最小样本。
3. **沉默即同意**：超时未审必须 fail-closed 为 abstain，绝不能当放行。
4. **分歧即失败**：会误杀"agent 更优"的情况；分歧要分类、人审。
5. **不可撤销动作自动化**：OA 提交/付款/删除类永不进入自动梯级（本系统 P4 冻结语义不可被 P9 数据动摇）。
6. **账本被 agent 触达**：写入点只在 ProposalService/治理路径，append-only + 哈希链；无 agent 写 API。
7. **事后改门槛**：晋升标准须先定；账本只如实呈现，不反向调参凑达标。
