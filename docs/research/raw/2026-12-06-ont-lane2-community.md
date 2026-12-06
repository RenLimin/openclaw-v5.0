# Lane2 社区/分析调研报告：运营本体 × Agent 写治理（2026-11 ~ 2026-12 增量）

> 调研时间：2026-12-06 ｜ 方法：tavily 检索工程博客 / Substack / arXiv / IETF / 厂商工程博客 / 分析机构 / HN 相关讨论，共 16 组检索、约 40 个有效来源。
> 口径：只收 2026-11-01 之后发布或在该窗口被密集引用的新材料；每条标注【事实】（可核验的发布/数据）或【观点】（作者/分析机构判断）。
> 去重：不重复贵方已建立的共识（规则即模型、agent 无权决定人工复核、单一用例起步、锁定风险、Objects/Links/ActionRegistry/Proposal Gate/Saga/Markings 等概念本身）。

---

## 执行摘要

过去一个月社区的重心已从"要不要 deterministic gateway"（已成为标配品类：LangSmith Tool Gateway 11/19 公测、AWS AgentCore Gateway、Docker Cedar `@requireApproval`、微软 Agent Governance Toolkit）转向四个更细的问题，且每一个都正打在贵方 P1-P7 建成态之后的空白上：

1. **Gate 的"有效性"本身没有被度量**——新预印本证明"测试全绿但 46% 监督规则只活在 prompt 里"，以及审批人在高频下必然橡皮图章（Anthropic 自曝 Claude Code 权限弹窗接受率 93%）。社区正在给 gate 加形式化覆盖率、审批停留时长/驳回率/投毒探针等度量。
2. **事前 gate 之后，缺"效果闭环"**——IETF 新草案（Action Evidence Boundary、Attestation Receipts）提出审批必须绑定 `args_hash`、一次性、过期失效，且由**接收方系统签署效果回执**（不是调用方自报），允许"结果不确定（indeterminate）"这一封闭 outcome；工程实践是写后逐字段 readback + 首条 canary。
3. **自主权应按 action class × 环境"挣得"并可一键降级**——InfoQ 公用事业落地案例与多个 autonomy ladder 框架的共同模式：每次只放开一个 action class，晋升靠证据窗口，一次严重事故强制降级，且要有防篡改行为记录支撑。
4. **分析机构判定本体的下一前沿是"自学习长尾 + 写回（writeback）"**——Futurum（11/25）：语义/上下文层市场 2025 年 93 亿美元 → 2031 年 384 亿美元（CAGR 26.7%）；手工顶层本体被定性为 shelfware，模式是"人工认证关键头部、算法学习操作尾部"；而 read→write 的事务执行（audited copy-on-write + 统一 agent 控制面）才是当前头号瓶颈。
5. **评测本身在"本体化"**——pass^k（单次 75% 成功率，连跑 3 次全部成功只有 42%）、trajectory 断言（审批必须先于写入）、以及 EIO-Agents 规范（用 typed evidence → claim → PASS/REVIEW/BLOCK 的证据链做评测的系统记录）。
6. **对 Palantir 范式的最新反方证据**：Foundry 把 Ontology 变成"codebase"（Ontology SQL 11/9 GA + 全局分支），独立媒体的判断是"建设更容易、离开更难"；G2 用户评论指出本体层约束"管线建一半才暴露，只是把成本搬家"；GraphRAG 独立评测呈混合结论（多跳 65.3% vs 28.9%，但单跳常输给朴素 RAG），不宜全域上图。

---

## 对贵方有增量的发现（6 条）

### 发现 1：新增质量指标——"可执行规则形式化覆盖率"，与测试通过率并列

【事实】预印本 *Formalize or Lose It: What Executable Constraints Control in an Agent Swarm*（Zenodo，2026-11，Apart Research Swarm Alignment Hackathon 项目，代码/数据开源）审计了一个通过全部 125 项测试的多智能体运行：84 条监督规则中 **39 条（46%）仅以自然语言存在于 prompt**；root agent 传给 worker 的 23 条规则中 19 条后面没有任何可执行检查。植入 19 个故障后，plan/delivery 阶段全部被拦，但 **6 个落在检查覆盖面之外的违规被接受**；在 host 侧补 6 个检查后检出其中 5 个。
【事实】同一论文的 handoff 实验：收到完整 notes 的 reviewer 纠正了全部最终违规；收到压缩摘要的 reviewer **批准了 71% 的缺陷尝试**；改用程序化的 requirement ledger（结构化、由程序校验后直达执行 agent），维持同等覆盖只花约 1/6 的监督 token。论文明确结论："测试通过率必须与形式化覆盖率一起解读（formalization coverage）"。
【事实】LangChain 于 11/19 宣布 LangSmith Tool Gateway 公测，block/approval 两类策略，且文档明确：**无人在场的定时 agent 不能走 approval，只能用 block**。
- 来源：https://insights.reinventing.ai/articles/ai-agents-prompt-rules-executable-checks-2026-11-23（2026-11-23）
- 预印本：https://zenodo.org/records/24292369 ｜ 代码：https://github.com/nimayshah123/dar-executable-constraints
- Gateway：https://www.langchain.com/blog/langsmith-tool-gateway（2026-11-19）

**对贵方增量**：贵方已有 preconditions + 结构冻结 Gate，但"有 gate"不等于"规则被 gate 覆盖"。建议把每个 ActionRegistry 条目（及 action/function/writeback_steps）的规则做一次普查并持续产出指标：① 规则总数中绑定了可执行检查的比例；② 故障植入（fault injection）回归——每条业务规则至少有一个"故意违规必须被挡"的活测试；③ 跨 agent 传递时用结构化 requirement ledger 而非摘要。这是把"规则即模型"从架构事实升级为可验收数字。

---

### 发现 2：Proposal Gate 最大的已知失效模式是审批疲劳——需要"审批质量遥测"，而不只是审批流

【事实】Anthropic 在 2026-03 公布、11 月被多篇治理文章密集引用：Claude Code 权限弹窗用户**接受率 93%**，Anthropic 工程师自己称之为 approval fatigue，并把大部分审查下沉给自动分类器。
【事实】引用 hyperscaler 生产日志的分析称：当人均每日 agent 干预超过约 **50 次，人类驳回率趋近于零**（与提示结构无关）；新加坡 IMDA《2026 Agentic AI 治理框架》及 v1.5 指南明确把高频强制审批列为风险源，要求追踪驳回/修改率与审查时长；Gartner 2026-05-26 指南警告审批"在时间压力下会退化"。
【观点】社区收敛的工程对策（vdf.ai、jeremycleleland.com、luumen.ai 等 11 月多篇）：
- **按风险矩阵少而准地 gate**，其余改为事后抽样；
- 度量审查者：平均停留时长、reject/modify 率（过低=橡皮图章信号）、与该 action 类基线的偏离；
- **投毒探针（seeded requests）**：定期插入"本应被驳回"的提案，测试审批人是否真的在看；
- **无人响应必须 fail-closed**，并给审批设置 SLA；
- 审批卡片必须显示 exact action + 证据 + blast radius，且"批准的动作必须与执行的动作逐字节一致"（见发现 3）。
- 来源：https://squirro.com/squirro-blog/human-in-the-loop-ai-agent-approval ｜ https://jeremycleland.com/blog/approval-fatigue-ai-agent-action-gates ｜ https://vdf.ai/blog/human-in-the-loop-ai-agents ｜ https://www.consileon.de/en/article/artificial-intelligence/human-in-the-loop-isnt-enough-how-to-manage-ki-agents（均 2026-11）

**对贵方增量**：贵方"human 令牌才能 commit"解决了**权限**问题，但没有解决**令牌是否被审慎使用**的问题。建议在 Proposal Gate 上新增一层度量：令牌消费的停留时长分布、逐 action class 的驳回/修改率、长时间无驳回告警、定期红队探针、超时 fail-closed 统计。即把 gate 当作会退化的安全控件来运维，而不是静态机制。

---

### 发现 3：事前审批之后，社区正在补"效果边界"——精确动作哈希绑定 + 接收方签署效果回执 + 写后核验

【事实】IETF 新草案 *Action Evidence Boundary*（draft-schrock-action-evidence-boundary-06，2026-09，11 月持续被治理圈引用）定义执行侧处理模型：原生凭证校验、**exact-action binding**、一次性/有界授权的原子消费、provider 单次进入（exactly-once）、**封闭的效果 outcome（含"无法确证"）**、带认证的对账。
【事实】姊妹草案 *Attestation Receipts*（draft-chueayen-attestation-receipts-04）要求审批记录在决策时刻由执行点（而非 agent）校验，绑定 `org_id + tool + args_hash` 的规范序列化摘要，**单次使用、带过期时间**；效果由**接收服务签署它实际观察到的结果**（receiver-signed effect receipt），不采信调用方自述；可承载为 COSE_Sign1 签名声明并注册到 SCITT 透明日志。
【事实/实践】BoxWorks 讨论中工程师给出的写回模式：每次写入后**逐字段 readback 比对**，批量写入第一条作为 canary，失败即停整批（"返回 OK 但落错地方"是最昂贵的失败）。Monte Carlo 的 agent 可观测指南把"审批步骤先于写入发生、工具调用不成环"列为应首先建立的 **trajectory monitor**。
【事实】arXiv 2611.36738 *Reliable Agentic Data Systems: Challenges, Principles, and a Research Agenda*（2026-11）给出 L0–L7 分层：L2 Admission（静态计划校验、权限、成本护栏）、L6 Lifecycle（**write admission**、带来源的版本化记忆/技能写入、可回滚、bi-temporal）、L7 Governance；强调审计日志必须 append-only、**位于 agent 写路径之外**（agent 可能被诱导删除自己的痕迹）。
- 来源：https://datatracker.ietf.org/doc/html/draft-schrock-action-evidence-boundary-06 ｜ https://datatracker.ietf.org/doc/html/draft-chueayen-attestation-receipts-04
- https://www.linkedin.com/posts/boxaaron_...（BoxWorks，2026-11）｜ https://montecarlo.ai/blog-agent-trust-in-2-weeks-part-2
- https://arxiv.org/html/2611.36738v1（2026-11）

**对贵方增量**：贵方 Saga 已覆盖 dry-run + 补偿，但这些主要是**事前/事务内**。社区的新一层在**事务后与证据学层面**：① commit 令牌绑定 proposal 的规范哈希，审批后 args 任何变动必须重新审批（防"批准的是 A、执行的是 B"，包括审批后目标文档被他人修改的 mutable target 问题——内容哈希不足时需要重新确认）；② 写入成功以**下游系统签署的回执 + 独立 readback** 为准，而非 saga 自报；③ outcome 枚举显式包含 `unknown/indeterminate`（不确定不等于成功，补偿与对账逻辑要据此设计）；④ 审计追加存储脱离 agent 可写路径；⑤ 批量写首条 canary。这是 P1-P7 之后最具体、共识度最高的一块补丁。

---

### 发现 4：从"二元 propose/commit"走向"按 action class 挣得的自主权阶梯 + 强制降级"

【事实】InfoQ《Governed Autonomous Intelligence for Mission-Critical Utility》（2026-11）：受监管公用事业团队的生产模式——推理面/执行面分离，每个提议动作在**预定义、版本化的 action catalog**中映射到风险类与审批要求；唯一执行通道是 governed tool gateway（最小权限、独立授权、审批核验、完整动作证据、post-action validation）；自治权"**每次只扩大一个 action class，基于实测证据**"。
【观点/框架】多个 11 月发布的 autonomy ladder（Kyde、Datatroops AI SRE 报告、Groktop）趋于一致：权限按 **action class × 环境** 授予，不可跨类继承；晋升需要证据窗口（运行时长、被拦次数、边界行为、历史成功率、可逆性、blast radius、有无回滚）；**一次 critical incident 必须自动降级一级，且降级成本要极低**；晋升决策必须基于防篡改行为记录而非会议感觉。
- 来源：https://www.infoq.com/articles/utility-governed-autonomous-intelligence-ai ｜ https://news.lavx.hu/article/governed-autonomous-intelligence-for-mission-critical-utilities
- https://kyde.com/glossary/agent-autonomy-levels ｜ https://datatroops.ai/blogs/state-of-ai-sre ｜ https://www.groktop.us/agentic-sre（均 2026-11）

**对贵方增量**：Proposal Gate 当前是"agent 永远只能 propose、人永远放行 commit"的静态二元态。社区下一步是把它升级为**带状态的自主权账本**：每个 action class（而非每个 agent）记录当前自主等级、晋升/降级历史与证据；低风险可逆动作在证据达标后可免人工（但保留抽样与自动策略），高风险动作始终 gated；事故触发自动降级。这与贵方 identity run-token、ActionRegistry 天然契合——等级就挂在 action 类与 run-token 的交叉上。

---

### 发现 5：评测新指标可直接补到 proposal/action 层——pass^k、trajectory 断言、评测语义本体

【事实】Anthropic agent 评测指南（11 月在 HN/LinkedIn 广泛传播）的关键口径：**pass^k**（连续 k 次全部成功的概率）才是用户体验——单次成功率 75% 的 agent，pass^3 ≈ 42%；按结果（outcome）评分而非规定路径；从 20-50 个真实失败任务起步；正负样例都要有；稳定能力评测毕业后进入回归套件。
【事实】2026 年 agent 可观测的事实标准是 OpenTelemetry GenAI 语义约定：每个 run/model call/tool call 一个 span，评测结果作为 evaluation event 回写同一 trace；工具层指标包括 tool selection accuracy、argument precision、tool call success rate，并新增 **trajectory monitor**（断言"审批先于写入""无循环调用"等顺序性质）。
【事实】**EIO-Agents**（Evaluation Intelligence Ontology，2026-11 新规范提案）指出现状：分数、trace、LLM-judge、多评审团结论都没有说明"证据能证明什么、如何导出放行决定"。EIO 用类型化证据、版本化行为谓词、证据契约、claims、witness rules、proof status、可重算推导，产出 **PASS / REVIEW / BLOCK**；配套 PER（Portable Evaluation Record）以 content-addressed 形式保存"证据→决定"链，可重导、可验证。
- 来源：https://dev.to/hussnainoffical/how-to-evaluate-ai-agents-in-2026-...（2026-11）｜ https://www.honeyhive.ai/learn/agent-evaluation-metrics
- https://newsletter.systemdesign.one/p/ai-agent-observability-opentelemetry ｜ https://futureagi.com/blog/llm-evaluation-metrics-everything-you-need-2026
- EIO-Agents：https://theresanaiforthat.com/paper/eio-agents-the-missing-semantic-layer-for-ai-agent-evaluation（2026-11）

**对贵方增量**：贵方的 Gate 目前是"被执行的机制"，但社区趋势是让 gate 本身成为**可评测对象**：① 对每个 action class 积累 proposal 语料，评测 gate 的判定质量（该拦的拦住率、误拦率、人是否改判 gate）；② 用 pass^k 而非单次成功率度量 proposal→writeback 全链路可靠性；③ 在 trace 上对贵方机制做顺序断言（结构冻结→precondition→proposal→令牌→writeback→补偿的次序与成对出现）；④ 借鉴 EIO，把每次 gate 决策存为"证据→PASS/REVIEW/BLOCK"的可重算记录（与发现 3 的回执合流）。

---

### 发现 6：本体范式的最新市场/反方证据与"下一步最该补"——自学习长尾、可移植性、写回控制面；GraphRAG 不要全域上图

【事实·市场】Futurum Research《The End of Manual Data Modeling》（2026-11-25，文档号 AIOBS202611）：企业语义/上下文层支出将从 2025 年 **93 亿美元增至 2031 年 384 亿美元（CAGR 26.7%）**，是数据基础设施中增长最快的子市场；Databricks Genie Ontology 11 月 GA（人工 modeled knowledge + 从查询日志/dbt/仪表盘自动挖掘的 learned snippets，OntoRank 按来源权威性/认证/时效裁决冲突，MCP 暴露）；Snowflake 11/3 发布 Business Ontology/Cortex Sense；NVIDIA 11/1 开源 Auto Ontology（Apache-2.0，HN 两天约 3,577 stars）；Neo4j 11/5 发布 Ontology Graph Specification、11/11 NODES 大会推出进程内图数据库 Relate（agent 自带、内置 MCP）。
【观点】Futurum 的核心判断：多年期手工顶层本体因"概念衰减（conceptual decay）"成为 shelfware；新模式是 **"model the critical head, algorithmically learn the operational tail"**（法律/财务高风险概念人工认证，长尾从工作负载自动合成）；并明确指出"企业 agent 效用的主要障碍正从上下文查询解释转向**事务执行**——需要 audited, copy-on-write 机制与统一 agent 控制面，自治软件才能安全修改生产系统记录"。
【事实·反方】Foundry News（2026-11-17）评论 Palantir 把 Ontology 变成 Foundry 的"codebase"（Ontology SQL 11/9 GA、预览跑在活对象上、分支能力扩张）：**"building on Foundry gets easier while leaving it gets harder"**——锁定加深。G2 真实用户评论："太多本体层约束在你已经建好半条管线之后才暴露，你并没有省功，只是把它搬家"。分析人 Peter Baumann（Substack，11 月）："意义（meaning）成了新的锁定场域——谁掌握'revenue'的绑定定义，谁就主导每个 agent 的答案"，Apache Ossie 开放标准是可移植性的试金石。
【事实·评测混合】GraphRAG-Bench（ICLR 2026）与 NICD（英国国家数据创新中心，510 个复杂问题）：GraphRAG 复杂多跳 65.3% vs 向量 28.9%、真实性高约 80%，但**单跳事实题经常持平或输给调优后的向量 RAG**；独立实测视频显示一个 21 实体/35 关系的小本体首轮仅 52% vs 朴素 RAG 85%。11-12 月的 ontology-grounded 神经符号新工作：Olympia 峰会联合声明（arXiv 2611.41223）指出现有 embedding link prediction 普遍无视 schema、benchmark 常丢弃 schema，亟需统一评测协议；OA-RAG（2026-10，把 ontology reasoner 当工具，区分纯形式推理/本体接地/本体辅助三档）；Ontology-RAG（arXiv 2612.05414，2026-12，零 LLM 建索引，MuSiQue/2Wiki/HotpotQA gold-chain 连通率 88.1%/69.1%/88.9%，Heavy 模式 R@5 94.81%）。
【事实·数字孪生】IOH（TM Forum 2026 获奖案例，2026-11 报道）：55,000+ 站点的网络运营中，**每个高风险干预（含 agent 自主决策）先在 1:1 数字孪生中模拟意图、影响与回滚，通过验证才允许进入生产网**。
- 来源：https://futurumgroup.com/insights/the-end-of-manual-data-modeling-why-self-learning-ontologies-are-the-next-frontier-in-data-infrastructure（2026-11-25）
- https://foundrynews.org/topics/palantir-ontology（2026-11-17）｜ https://www.g2.com/products/palantir-foundry/reviews
- https://peterbaumann.substack.com/p/november-trends-for-data-analytics（2026-11）
- https://www.conceptualise.de/en/blog/graphrag-vs-vector-rag-vs-agentic-retrieval ｜ https://arxiv.org/html/2611.41223 ｜ https://arxiv.org/html/2612.05414
- https://totaltele.com/trusted-autonomous-intervention-ioh-showcases-digital-twin-and-agentic-ai-combination（2026-11）

**对贵方增量（"下一步最该补"的综合判断）**：
1. **写回控制面（最高优先）**：分析机构与工程界在同一窗口独立收敛——读模型/语义层已商品化，竞争与风险都在 writeback。贵方 Saga+Proposal Gate 方向正确，但按发现 3 补齐"接收方回执/写后核验/indeterminate outcome/canary"才构成完整的 copy-on-write 控制面。
2. **本体演化的"学习尾部"机制**：在保持单一用例、关键概念人工认证的纪律下，增加从 query 日志、action 执行轨迹、人工改判中**半自动提炼新对象/链接/规则草案**的管道（草案仍走 proposal 流程入库），避免静态本体的概念衰减；Neo4j NODES 的 Reflector→Curator（从执行痕迹与人工纠正中学习）是可参考模式。
3. **可移植性对冲**：趁自研、无 Palantir 锁定时，把本体定义与 action catalog 保持为可导出的开放格式（关注 Apache Ossie、Neo4j Ontology Graph Specification），避免"意义锁定"在自家实现里。
4. **高风险动作的"孪生预演"**：贵方 dry-run 可向更高保真度演进——在影子/孪生环境对 proposal 做意图-影响-回滚模拟（IOH 模式），作为 action catalog 中最高风险类的强制前置。
5. **GraphRAG 投资纪律**：仅在多跳/时间/全局摘要类问题上引入图遍历，单跳查询保留向量/文本；检索架构按问题类型分流，而非全域上图。

---

## 附：本窗口其他值得登记的信号（简列）

- 【事实】agent 间注入实测成功率 31%，引入签名 provenance + 边界消毒 + 角色作用域令牌后降至 4.2%（Mohit Sewak 引 PlayCISO 2026-10 治理分析，11 月传播）——多 agent proposal 传递需要签名出处。https://www.towardsdeeplearning.com/inter-agent-injections-succeed-31-of-the-time
- 【事实】NIST SP 2400-102e2026 初稿（2026-11）提出长时程 agent 需跨全生命周期推理风险的机制（如 MAGE 的 shadow security memory），单步防御不够。https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.2400-102e2026.ipd.pdf
- 【事实】OpenAI《Jagged Frontier》（11/18）：无人为干预任务成功率 3 月→10 月 23%→46%（2-4 小时人时任务；监控类 79%、启动训练 35%、推理代码 25%）——自治能力按任务类型极不均匀，支持"按 action class 授权"。https://openai.com/index/research-acceleration-jagged-frontier/
- 【事实】AWS 架构博客《Inside an enterprise AI agent》把动作 outcome 分四类并设 5 道 gate（含 HITL），每类治理门槛不同；工具成功率/令牌/延迟进 CloudWatch，CloudTrail 出审计。https://aws.amazon.com/blogs/architecture/inside-an-enterprise-ai-agent-a-governed-observable-loop-architecture
- 【事实】Docker AI Governance 用 Cedar 策略在 MCP 网关 deny-by-default，`@requireApproval` 注解声明需人工调用；区分"逐动作审批（短任务）"与"边界审批（长任务出盒才审批）"。https://www.ajeetraina.com/where-is-the-human-in-the-loop-a-map-of-approval-points-across-dockers-ai-tools
- 【观点】"LLM 是提案引擎，gate 是编译器前端：模型输出是不可信源码，gate 做类型检查/语义分析/准入控制；executor 只信任 gate 输出，agent 永远不能直接构造执行计划，否则 gate 就是装饰。" https://dev.to/tamizuddin/stop-ai-agents-acting-on-bluffs-building-a-deterministic-tool-decider-gate-2i8i（2026-11）
- 【事实】安全发布工程化：shadow mode（真循环、副作用换出）→ canary → kill switch 已成 11 月 agent 上线标准参考流程；模型升级走 replay→只读 shadow→可逆 canary→违例阈值自动回滚。https://www.agenticsystems.ai/blog/rolling-out-agents（2026-11-06）

---

## 来源统计

- 有效来源约 **40 个**（16 组检索 + 4 篇全文抽取）；类型分布：arXiv/IETF/NIST 等学术与标准 7，工程博客/Substack/Medium/DEV 16，厂商工程博客与文档（LangChain/AWS/Docker/Neo4j/Box/Databricks/Palantir）9，分析机构（Futurum、InfoQ、Gartner/IMDA 转引）4，社区/评论聚合 4。
- 时间分布：2026-11 为主（约 32 条），2026-12 上旬 3 条，2026-09~10 但在 11 月被密集引用的关键源头 5 条。
