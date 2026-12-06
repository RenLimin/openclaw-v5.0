# Lane1 调研报告：Palantir 官方近月（2026-11 ~ 2026-12 为主）增量
# 主题：Foundry Ontology / AIP / Ontology MCP / AIP Logic / Agent Studio 对我们 P1–P7 的增量

> 调研日期：2026-12-06（Asia/Shanghai）
> 方法：tavily 检索 + 官方文档抽取。覆盖 palantir.com/docs（announcements 2026-08/10/11/12、release notes、autopilot、aip-evals、agent-stack、agent-manager、palantir-mcp、ontologies/branching、workflow-lineage、control-llm-data-access、devcon）、官方 YouTube（DevCon 6/7）、官方 LinkedIn，以及 releases.fru.dev / foundrynews / pal4c / flur.ee / bdemerson 等二手交叉验证。
> 口径：只报告「官方已有、我们 P1–P7 还没有（或表述显著更强）」的机制；我们已有的 Objects/Links、ActionRegistry、preconditions+AssemblyGate、Proposal Gate、Saga 补偿+dry-run、run-token、对象/行级 Markings、OntologyToolchain+MCP **一律不重复报告**。每条标【事实】（官方文档/公告原文）或【观点】（第三方分析或我的推断），附 URL 与日期。窗口外但仍在 2026 Q4 且官方仍标记为新/β 的，会显式标注真实日期，不冒充 11–12 月。

---

## 执行摘要

- 2026-11 月官方增量的重心**不在**本体读写语义（那一层我们已对齐），而在三件我们尚薄的事：
  1. **把 agent 可观测性下沉到「业务对象生命周期」**——不是 trace/span，而是每个对象的 token、运行时长、**等待人的时长**、**agent 参与率（agentic coverage）**，并能把每一次对象编辑反查到具体 execution（Object Timeline，Autopilot；8 月上线、Q4 仍在演进，11 月并入 Workflow Lineage 的 Evals 着色）。
  2. **把 Eval 变成 agent 的控制面**——11 月 AIP Evals 直接长在 Workflow Lineage 图上（按资源显示成功率、暴露「没挂 eval / eval 不完整」的覆盖缺口），并出现 **Ontology Snapshots**（从生产工作流里沉淀本体快照当基准测试集，DevCon 7）。这是我们 P1–P7 完全没有的一层。
  3. **Agent Stack 的「长事务会话 + 事件状态机 + 跨应用人工暂停后续跑」**——Agent Builder/Agent Manager（DevCon 7，Manager 仍 beta）。我们的 Proposal Gate 是「单次 commit 的人审」，官方已演进到「agent 任务可跨数小时/数天/数周，在事件与类型化 context item 上挂起等人、再在另一个应用里续跑」。
- 安全侧真增量：**LLM 出口的 marking allowlist**（10-12，会话级校验「该 session 能触及的全部 mandatory marking」而不仅是送进模型的数据；支持按模型族单独配策略、scoped session 降级），以及 **Ontology Manager 安全策略「试算/模拟器」GA**（提交前回答「某用户/组到底能不能看见这个对象/属性」）。另有一项**把数据权限传递到 LLM 输出物**的美国专利（输出带权限、二次模型访问时继承、越权输出被红action）。
- 多 agent 侧：**AIP Evolve**（9-08 GA）= 编排器 + 专家 agent 舰队（分析/造测试/换模型/评测/写 prompt/写 proposal）以 **eval 集 + 输出 divergence 阈值 + 变更约束**为目标函数去优化 AI 系统自身，产出仍走 Global Branching 的人审 proposal。这是「agent 改 agent」的闭环，我们没有。
- 工程侧：**MCP tool search（`search_tools` 懒发现）现已默认开启**——启动只暴露一个工具以省 token，且官方明确「发现只控制可见性，不改变服务端执行授权」。这对我们 OntologyToolchain 大规模工具集是直接可借鉴的低成本机制。

---

## 对我们建成态有增量的发现（6 条）

### 发现 1：对象级 agent 可观测——Object Timeline 的「等待时长 / agentic coverage / 编辑↔execution 反查」
【事实】Object timeline 以单个业务对象为中心，按时间行展示 agent 与人对该对象的所有编辑并全量归因；顶部四个汇总指标：Total token usage、Total runtime、**Waiting time（等待人工输入的时长，与 runtime 同格显示）**、**Agentic coverage（对象历史中由 agent 而非人驱动的比例，如 “6/7 automated”）**；每个菱形（通过 action 落到本体的编辑）可反查到产生它的 execution，每个 step 可见 token 消耗。入口在 Autopilot 图视图切 object timeline，或 Object Explorer 对象视图（需开启 edit history）。
URL: https://www.palantir.com/docs/foundry/autopilot/object-timeline （官方文档，在线）
公告：https://palantir.com/docs/foundry/announcements/2026-08 （Date published 2026-08-11）
官方示例：某对象 5,427 tokens、runtime 57m39s、其中 98% 在等最后一道人审、agentic coverage 86%——结论是瓶颈不是模型而是人工节点。

【观点/增量映射】我们有 run-token 与 Saga 执行链，但缺三个视角：① 以**业务对象**（而非执行/trace）为索引把多次 run 串成一条生命周期；② **等待人时长**这一度量（直接量化 Proposal Gate 人审是否成为吞吐瓶颈）；③ agentic coverage 这种「自动化深度」比率。建议在写库审计上增加 per-object 聚合视图与 waiting-time 埋点（proposal 创建→human commit 的时间差）。注意：Object Timeline 官方目前挂在 Autopilot（仍标 Beta），属于「真新东西、但可能变」。

### 发现 2：Evals 成为控制面——Workflow Lineage 内嵌 eval 成功率/覆盖缺口（11 月）+ Ontology Snapshots 生产基准
【事实】2026-11-19（releasebot 记为 11-23）起，Workflow Lineage（原 Workflow Builder）新增 **Evals 底部面板**与 **Evals success rate 着色模式**：在 objects/actions/functions 图上直接选 AIP Logic/函数节点看关联评测套件与通过数；颜色反映 main 分支各关联套件最近一次通过率，并**显式区分「评测不完整 / 未挂任何评测 / 无权限看结果」三类资源**；只有你有权限看的 eval 结果计入。
URL: https://palantir.com/docs/foundry/announcements/2026-11 ；https://palantir.com/docs/foundry/announcements/release-notes/2026 （Date published 2026-11-19）；https://releasebot.io/updates/palantir （2026-11-23）
【事实】AIP Evals 定位是「为 LLM 非确定性设计的测试环境」：一套件可挂多个 target function（可跨实现/跨模型对比）；agent 因无返回值，需**让 agent 把结果写回 Ontology 对象、再评测这些 ontology edit**；建议每条 LLM 用例至少跑 3 次，单套件最多 15,000 次用例执行；可指定分支测函数版本。URL: https://palantir.com/docs/foundry/logic/evaluations-overview ；…/aip-evals/create-suite ；…/aip-evals/run-suite
【事实】DevCon 7 发布专题 **“Ontology Snapshots & AIP Evolve: Own Your Benchmarks”**——主张「你最好的 agent 测试用例可能已经躺在生产工作流里」，用本体快照把生产态固化为可自有、可复跑的基准。URL: https://www.palantir.com/devcon （DevCon 7，约 2026-11，官方）
【观点/增量映射】我们 P1–P7 有 dry-run 与 preconditions，但没有**评测层**：没有「给每个 action/function/agent 绑定评测套件、在 lineage 图上暴露未评测资源、按通过率给资源着色、把生产对象快照沉淀为回归基准」。这是当前最大的功能缺口之一；且官方「评测 agent = 评测它对本体的编辑」这一手法与我们的写模型天然契合。

### 发现 3：Agent Stack 长事务会话——类型化 context items + 事件/状态转移 + 跨应用「暂停等人→续跑」（Agent Manager beta）
【事实】官方 Agent Stack 文档：agent 工作「常跨越单次交互——自动收集信息、**暂停等人审推荐**、然后在另一个应用里继续或向另一参与方要输入」。Stack 用 **sessions** 给工作以连续性，用**类型化 context items**表示共享信息，用 **events 与 state transitions** 协调任务推进；由此形成「任务如何展开」的记录。Agent Manager 可检视 agent 处理过的信息、采取的动作、各参与方加入后的响应。支持 Agent Builder（可视化）、Palantir Agent SDK（TS，可自定义状态机/context item/event handler）、第三方 SDK（Claude Agent SDK / OpenAI Agents SDK / Google ADK）。
URL: https://palantir.com/docs/foundry/aip/agent-stack ；https://palantir.com/docs/foundry/agent-manager/overview（页面明示 Agent Manager 仍处 beta）
【事实】发布的 agent 是 Compass 资源，受角色授权 + 项目继承 + organizations/markings 强制管控；**能看到 agent 不等于能看到它的每个 session——查看 session 须同时满足其 mandatory 与 discretionary 访问要求**。pro-code agent 对 OSDK/OMCP/Palantir MCP **开箱即用 scoped permissions（无需 client id/secret）**，发布时带 Ontology binding + agent API name，靠 `git tag` 发版为异步 Foundry function。
URL: https://palantir.com/docs/foundry/agents/overview ；…/agents/create-agent
【事实】DevCon 7 的 Agent Builder/Manager 主题词为 “resilient sessions, deterministic logic, reliable data access, and a sandbox for on-the-fly optimization — all built on one agent primitive across low-code, pro-code, and third-party SDKs”。URL: https://www.palantir.com/devcon
【观点/增量映射】我们的 Proposal Gate 是「点状态」的人审（agent propose→human commit），官方模型是「**长生命周期、可挂起/恢复、事件溯源**的会话」：人审是会话中的一个 state transition，会话可跨应用、跨天续跑；且 session 本身是独立 ACL 对象。我们缺：可持久化、可恢复的 agent session 状态机、 typed context item、session 级（而非仅 agent 级）授权。这是把 Gate 从「单次提交审批」升级为「人在回路长事务」的方向。

### 发现 4：安全新东西——LLM 出口 marking allowlist（会话/模型级）+ 安全策略「试算器」GA + 权限随 LLM 输出传递专利
【事实，2026-10-12】管理员可在 Control Panel 配「允许进入 LLM 的 mandatory marking 白名单」：**AIP 校验的是该用户当前 session 可触及的每一个 mandatory marking，而不只是本次发给模型的数据所带 marking**；任一 marking 不在白名单即阻断整个 LLM 请求，适用所有 AIP 用法（含 AI FDE 等以用户自身 session 运行的 agent）；策略默认覆盖全部 Palantir 模型族，注册模型可用 model-specific policy 覆盖；超界用户可切到 scoped session 降级使用；明确「这是 allowlist 不是 denylist」，无 mandatory marking 的 session 恒过。
URL: https://palantir.com/docs/foundry/announcements/2026-10（2026-10-12）；https://palantir.com/docs/foundry/aip/control-llm-data-access-with-markings
【事实，11 月】Ontology Manager 的 **object/property 安全策略测试器 GA**：可直接展示某些用户/组能查看哪些具体对象与属性（提交/变更前试算，而非上线后靠拒绝结果反推）。URL: https://releases.fru.dev/products/palantir-foundry ；https://palantir.com/docs/foundry/announcements/release-notes/2026
【事实/观点】Palantir 获一项美国专利：把多个数据输入的权限「派生」出第三个权限附着到 LLM 输出物；无凭据访问则 redaction，输出被第二个模型访问时权限继续携带。URL: https://foundrynews.org/posts/palantir-wins-us-patent-for-passing-data-permissions-through-to-llm-output （二手转述专利文本，【事实】限于「获专利+权利要求内容」，【观点】部分是其解读）
【观点/增量映射】我们的 mandatory Markings 管的是「读本体」。官方新增的是**模型出口闸门**：按「session 的整体可达密级」而非「本条数据密级」拦截（防止高密级会话借低密级 prompt 把高密上下文带进模型），并可对内部/外部模型设差别策略。低成本可补：① 在调 LLM 前做一次「该 run-token/session 全部可达 marking ⊄ 模型 allowlist ⇒ fail-closed」；② 给行级 Visibility 加一个「模拟某 clearance 用户看到什么」的 dry-run 试算 API（与我们已有 dry-run 基建同构）。

### 发现 5：AIP Evolve——以 eval 为目标函数的「多 agent 自优化」闭环（agent 改 agent，仍走人审 proposal）
【事实】AIP Evolve：beta 2026-08-18、**GA 2026-09-08**（限有 AIP + AI FDE 的 enrollment）。用户定义 target、goal（换模型/降成本/降延迟/提 eval 分/自定义）、validation strategy（选用例或已有 eval 套件、可配评分与可接受输出 divergence）、limits（允许哪类变更、最多几轮）；随后编排器启动专家 agent 舰队（分析、造测试、换模型、评测、prompt 工程、写 proposal）探索并验证，最终产出**带证据（基线 vs 候选并排对比、置信度、局限）的 proposal**，经 **Review in Branching** 走 Global Branching 人审合并。官方案例：10 用例全过、单次算力 204.6→72.4 秒（-65%）。硬规则：**绝不在生产本体上启动 evolution**。
URL: https://palantir.com/docs/foundry/aip-evolve/overview ；公告见 2026-08/2026-09 announcements；DevCon 6 发布视频 https://www.youtube.com/watch?v=GZHSCMz6Aio （2026-07-14）
【观点/增量映射】这是我们 P1–P7 完全没有的「**元层多 agent 编排**」：不是多个 agent 一起办业务，而是一支 agent 队伍去优化业务 agent 本身（模型/prompt/架构），其「行动空间」被 eval 套件与 divergence 阈值约束，产物仍是我们已有的那种人审 proposal。借鉴要点：把「变更 agent」也纳入 propose-only 治理，并以 eval 基线 + 最大偏离度作为机器门禁，而非只评语法/单测。注意日期为 9 月 GA，非 11–12 月新发布，但 11 月文档/教程仍在持续更新（pal4c 页面 2026-11-24 更新）。

### 发现 6：工程与变更治理细节——MCP `search_tools` 懒发现（默认开、可见性≠执行权）、proposal 按资源策略化 reviewer、SuperRepo 活数据预览
【事实，机制 6 月 30 日上线、Q4 已默认开启】Palantir MCP 工具发现：启用后启动只暴露单个 `search_tools`，agent 按需检索才加载其余工具定义进上下文，降低启动 token；新会话重置为仅 `search_tools`。官方安全语义明确：**「Tool search controls visibility, not permission to execute」——所有被环境/配置允许的工具在服务端始终可调用，发现与否不改变数据访问与权限校验**。URL: https://palantir.com/docs/foundry/palantir-mcp/tool-search ；公告 https://palantir.com/docs/foundry/announcements/2026-06 ；安装页注明现默认开启 https://palantir.com/docs/foundry/palantir-mcp/installation
【事实】Ontology proposal 的评审是**逐资源（per-object-type/link/action 为独立 task）批准/驳回**；对已迁入 projects 的资源，可用 **View policies 查看「按项目策略哪些 reviewer 是必需的」**；策略满足后资源由 In Progress→Approved，全部检查通过才能 Merge proposal。另有 **Workshop 模块 visual rebasing**（可视化调和 main 与分支间 widget/变量差异）。
URL: https://palantir.com/docs/foundry/ontologies/branching-ontology ；visual rebasing 见 https://releases.fru.dev/products/palantir-foundry
【事实，2026-11-10】SuperRepo preview 新增 `REMOTE_ONLY`：本地 OSDK React/函数直接对**线上本体活数据**只读联调（用开发者自身权限），免去维护 seed 数据；同期 media upload action 可在 global branch 上隔离测试（不并回 main）。URL: https://palantir.com/docs/foundry/announcements/2026-11（2026-11-10）
【观点/增量映射】三条都是低成本可抄：① 我们 OntologyToolchain/MCP 工具变多后，加一个 `search_tools` 懒加载，且务必在服务端保持「发现≠授权」；② Proposal Gate 可细化为「按被改资源绑定必需 reviewer 策略、逐资源批准」，而非整单一人批；③ 本地/分支联调对活数据只读、测试写隔离在分支，是比纯 seed 更省的范式。

---

## 「换名旧概念」甄别（避免误判为新机制）
- **AIP Agent Studio → AIP Chatbot Studio，AIP Agents → AIP Chatbots**（2026-04-27 那周改名；仅改标签，功能/API 端点向后兼容；旧 widget legacy mode 2026-05-01 删除）。现在官方语境里的 “agent” 主要指用 SDK 写、发布为 Foundry function 的 **pro-code agent**。URL: https://foundrynews.org/posts/aip-chatbot-studio-formerly-agent-studio-how-palantirs-assistant-builder-works ；https://pal4c.com/palantir-aip-agents（2026-10-08 更新）
- **Workflow Builder → Workflow Lineage**：同一图谱工具改名，11 月在其上叠加了 Evals/指标着色（新增的是面板，不是图本身）。URL: https://palantir.com/docs/foundry/workflow-lineage/aip-usage-observability
- **Ontology MCP vs Palantir MCP** 不是新旧替换，是两个产品：前者（6 月 GA）给外部 agent 暴露 object/action/function 工具、走调用方权限、可写数据但只能经预置 action；后者（6 月 GA）给 AI 编码工具用、**只能改本体结构不能写本体数据**、所有结构改动走 proposal 人审、无破坏性写工具（可新建 dataset，不能改/删既有）。URL: https://palantir.com/docs/foundry/palantir-mcp/security ；https://www.bdemerson.com/article/palantir-mcp

## OSDK vs MCP / 数据出域（官方最新口径，回应调研焦点 3）
- pro-code agent 对 OSDK、Ontology MCP、Palantir MCP **统一 scoped permissions 开箱即用**，无需 client id/secret；每个 agent 带 Ontology binding + agent API name，同一函数可在 Workshop / OSDK / 调度 / 事件触发复用。URL: https://palantir.com/docs/foundry/agents/overview
- 数据出域随接入点而变：在 Foundry 平台内用 Palantir MCP，数据留在 Foundry、继承其安全模型；本地接 Claude Code/Copilot/Cursor 则工具输出发往对应第三方 LLM、治理转到与该第三方的合约，且本地模式**默认禁用**、须 Control Panel 开启。URL: https://palantir.com/docs/foundry/palantir-mcp/security ；…/palantir-mcp/installation

## 窗口内其他官方更新（相关性较低，仅登记，不当作重点发现）
- Ontology SQL + SQL functions GA（2026-11-12，Spark SQL 子集查 object types/interfaces/links）；Search Around V2 in Vertex GA（2026-11-10，跨 link 多跳）；AIP Insight beta（2026-11-19，自然问→生成可保存分析 workbook）；Foundry usage & limits 页（2026-11-19，按 enrollment/org/user 钻取限流用量）；2026-12-01 仅 Grok 4.6/4.7 进政府 enrollment 与 Workflow Lineage 自定义 widget 批量升级，本体/治理无新东西。
URL: https://palantir.com/docs/foundry/announcements/2026-11 ；…/2026-12 ；https://foundrynews.org/topics/palantir-foundry

## 来源数量
- 官方 palantir.com/docs 页面/公告：约 20 个（announcements 2026-06/08/10/11/12、release-notes/2026、autopilot/object-timeline、aip/agent-stack、agent-manager、agents/overview+create-agent、agent-sdk、aip-evolve/overview、logic/evaluations-overview、aip-evals/create-suite+run-suite、palantir-mcp/security+tool-search+installation、aip/control-llm-data-access-with-markings、ontologies/branching-ontology、workflow-lineage、devcon）
- 官方 YouTube（DevCon 6/7、AIP 观测）：2 个；官方 LinkedIn：1 个
- 第三方/社区/聚合交叉验证：约 9 个（releases.fru.dev、releasebot.io、foundrynews.org×3、pal4c.com×3、flur.ee、bdemerson.com、besthub.dev、lamadre.ai）
- 合计去重来源约 32 个，其中官方一手来源约 23 个。

## 给主报告的一句话结论
官方近月没有再强化「读模型/action 注册表/单次人审」（那层我们已追平）；增量集中在**对象级 agent 可观测、Evals 即控制面（含生产快照基准）、长事务可恢复会话与会话级 ACL、模型出口密级闸门与策略试算、以 eval 为目标函数的多 agent 自优化**——这五个方向是 P1–P7 之上最值得排期的官方已有机制。
