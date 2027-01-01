# 调研 4 · 系统架构文档方法论

> 任务：task-20270101-001 DISCOVERY 第 4 路调研
> 主题：如何写一份「总纲先行、结构清晰、支持系统完整复制与演进」的架构文档
> 日期：2027-01-01 ｜ 调研员：subagent（架构方法论路）
> 现版样例（只读）：`docs/architecture/00-system-architecture.md` v7.3，1568 行单文件
> 本地三查：见同目录 `00-local-three-checks.md`（官方 backup/restore/migrate 能力 + 本系统已有 10 类可移植资产 + 7 项缺口）

---

## 0. 摘要（TL;DR）

1. **1568 行单文件在方法论上就是反模式**。ADR 发明人 Michael Nygard 的原话：「大文档永远不会被更新……也没人读；小的、模块化的文档至少还有被维护的机会」。业界成熟答案是 **arc42（规定文档写什么的 12 区模板）+ C4（规定结构怎么画的 4 级视图）+ ADR（决策单独成文）** 三件套，且 arc42 本身就是「总纲先行、逐级细化」的模板——其 Building Block View 要求 Level-1 白盒总纲必读，Level-2/3 只钻取「重要/意外/高风险/易变」的盒子。
2. **「总纲」应是一份 300–500 行的薄文档 + 4 张从机器可读模型生成的图**，而不是现在的「原则 + 逐层职责 + 操作手册模板 + 资产覆盖率表 + 变更历史」大杂烩。职责说明、资产台账、操作模板、规范制度是四类不同关切（ISO 42010：不同干系人的不同关切要分视图），必须拆成文档集，总纲只放指针。
3. **「文档支持复制一个系统」的业界范式是：声明式应然态（manifest）+ 不可变制品 + lockfile 钉版本 + Git 式对账纠漂移 + 可执行验收**。12-Factor、Terraform 模块、GitOps、golden image、SBOM 全部围绕这五点。2025–2026 的 agent 新实践（OpenAI Agents SDK 的 sandbox manifest/snapshot/rehydrate、Nix 社区的 yuki-code「agent 环境 lockfile」、MCP 配置项目级入库）证明：**模型路由、提示词、工具/MCP、技能、记忆、护栏、评估集、凭据边界**都要像依赖一样被声明和锁定。
4. 本系统已有大量半成品原料（capability_registry 177 条实测 entry、system-assets.yaml、deployment-map.yaml、config.sh 脱敏快照、scheduler-guard、pre-commit 门禁、41 篇 ADR）。**v8.0 的主要成本不是新建，而是：①定 schema 把这些串成一张「系统应然态 manifest」②写总纲与复制 runbook ③给文档加机器守卫**。
5. 最大的选择题（需 owner 拍板）：**可移植性的目标形态是「git 仓 + state 备份 + 人工 runbook」还是「一键 bootstrap + 定期 restore 演练」**——前者文档描述清楚即可，后者要求 manifest 真正可执行、可漂移对账，成本差 3–5 倍。

---

## 1. 调研覆盖

### 1.1 Web 查询（19 条，全量联网）

| # | 查询主题 | 域 |
|---|---|---|
| 1 | arc42 template 12 sections | 标准 |
| 2 | C4 model + Structurizr DSL diagrams as code | 标准 |
| 3 | MADR markdown ADR template | 标准 |
| 4 | Nygard documenting architecture decisions 原版 | 标准 |
| 5 | ISO/IEC/IEEE 42010 views/viewpoints/stakeholders | 标准 |
| 6 | docs-as-code 实践原则 | 标准 |
| 7 | twelve-factor app portability | 可移植 |
| 8 | golden image / golden config / manifest / lockfile | 可移植 |
| 9 | GitOps declarative pull-based drift | 可移植 |
| 10 | SBOM SPDX CycloneDX（含 AI profile） | 可移植 |
| 11 | Terraform 模块化可复用 IaC | 可移植 |
| 12 | ATAM quality attribute scenarios / utility tree | 总纲方法 |
| 13 | Diátaxis 四分文档 | 总纲方法 |
| 14 | documentation pyramid | 总纲方法 |
| 15 | Living documentation | 总纲方法 |
| 16 | Backstage software catalog descriptor | 结构可见 |
| 17 | architecture fitness functions 自动治理 | 结构可见 |
| 18 | documentation drift guard CI 一致性 | 结构可见 |
| 19 | Anthropic / OpenAI / Google agent architecture 2025–2026；agent 环境可移植（Nix/MCP config） | AI 新形态 |

### 1.2 深读来源（≥15，全文/长文抽取）

arc42 官方 overview 与 §5 Building Block View 官方文档；C4 官网；MADR 官网（4.0.0）；Nygard 2011 原文（Cognitect 全文）；12factor.net 官网；Diátaxis 官网；Anthropic《Building Effective Agents》全文；OpenAI Agents SDK 官方文档（含 sandbox/manifest/snapshot API 目录）；Backstage catalog descriptor format 官方文档；ISO 42010 解读（togafarchitects / iso-architecture.org）；ATAM 方法（dataknobs、dmccreary 教程）；docs-as-co.de；SBOM SPDX vs CycloneDX（Endor Labs / graphnodesoftware）；fitness functions（concepts.dsebastien 等）；doc-drift-guard（GitHub 两个实现）；GitOps pull 模型（ArgoCD 参考架构）；golden image 三学派（bigiron）；Terraform 模块最佳实践；Google AI Agents Challenge 工程模式（Google Developers Blog）；yuki-code（Nix agent harness）；MCP 跨 agent 配置可移植（platform.uno、Claude Code Handbook）；arxiv 2411.13768《Evaluation-Driven Development of LLM Agents》参考架构。

---

## 2. 方法论发现（按主题，含出处与对本系统的含义）

### 2.1 架构文档标准族：三份文档各管一件事，不要互相替代

#### 2.1.1 arc42：回答「架构文档到底写什么」

- 12 个有明确目的的分区：①引言与目标 ②约束 ③上下文与边界 ④解决方案策略 ⑤构件视图（Building Block，**通常是全文最大的一章**）⑥运行时视图 ⑦部署视图 ⑧横切概念 ⑨架构决策 ⑩质量需求 ⑪风险与技术债 ⑫术语表。开源免费，2005 年至今实践验证。https://arc42.org/overview/
- **§5 本身就是「总纲先行、逐级细化」的标准做法**：Level-1 = 整个系统的白盒（一张总图 + 每个内部构件的黑盒描述：职责/接口/位置）；Level-2 只对 Level-1 中「重要、意外、高风险、复杂、易变」的构件钻白盒；Level-3 同理。官方明确建议 *「prefer relevance over completeness」「Level-1 is your friend」「Hide the inner workings of blackboxes」*，黑盒推荐用 `名称 | 职责 | 接口 | 代码位置` 表格。https://docs.arc42.org/section-5/
- arc42 还提供 **arc42 canvas**：一页装下整个系统，给「一眼看全」用。https://arc42.org/canvas/
- arc42 支持每区一个 Markdown 文件（00 主文档 + 01–12 分文件）的官方组织方式——文档集是模板原生形态，不是妥协。
- **对本系统含义**：v7.3 的 14 章与 arc42 大致能对上（§2 分层≈构件视图、§4 横切、§5 契约边界≈上下文、§8 决策、§11 术语），但**缺三个独立视图**：运行时关键场景（只有文字原则，没有「一次用户请求如何穿过 L0–L4」的场景图）、部署视图（workspace/state/launchd/凭据落在机器哪里——这恰恰是复制系统最需要的）、质量需求（「可移植」从未被写成可测场景）；且把非架构内容（资产覆盖率台账、操作手册模板）塞进了架构文档。

#### 2.1.2 C4：回答「结构怎么画」，且必须图表即代码

- 四级抽象：System Context → Container → Component → Code；另有 Dynamic（运行时）、Deployment（部署）两张补充图。notation/tool 中立。https://c4model.com/
- 官方参考实现 Structurizr 是 **「models as code」**：一份 DSL 文本模型进 git，渲染出多张一致的图；Simon Brown 本人称其 AI-friendly。https://www.structurizr.com/ ｜ https://github.com/structurizr/structurizr
- 关键纪律：**一个模型 → 多张图**，避免 PPT/画图工具里多张图互相漂移；图随 PR 评审。
- **对本系统含义**：我们不需要引入 Structurizr/Java 工具链（成本不划算），但应吸收两条：①图分四级且总纲只放 Context + L0–L4 容器级全景 ②**图用文本（Mermaid/D2，本系统 D2 技能已具备）从 registry 数据生成**，禁止手工维护静态图。v7.3 §2.1「全景图」是 ASCII 手画的，已与实际层数/组件数脱节，这是漂移的活标本。

#### 2.1.3 ADR：决策必须短、小、独立成文，大文档里嵌决策表只配做索引

- Nygard 2011 原版五段式（Title/Context/Decision/Status/Consequences），**每篇 1–2 页**，顺序编号不复用，被推翻只标 superseded 不删除。原文对本任务最致命的一句：*「Large documents are never kept up to date… Nobody ever reads large documents, either. Bite sized pieces are easier for all stakeholders to consume.」* https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions
- MADR 4.0（2024-09）提供 bare/minimal/full 三档模板，支持 YAML frontmatter、status、deciders、options 的利弊表、validation（如 ArchUnit 验证）、ADR 间链接、分类；附带 lint 与初始化工具。https://adr.github.io/madr/
- **对本系统含义**：我们已有 41 篇 ADR + 权威目录（ADR-202601-040），**实践已达标**。v8.0 只需：①总纲 §决策只保留「关键决策索引表」（一行一个 + 指针），删掉内嵌的长表；②可考虑把现有 ADR 模板对齐 MADR minimal（不必回溯改存量）；③决策索引也应由 adr 目录扫描生成，而非手抄 40 行（v7.3 元信息里的计数已多次过时）。

#### 2.1.4 ISO/IEC/IEEE 42010：从「人」出发，每个关切至少有一个视图

- 核心模型：先识别干系人及其关切（concern），为每个关切选一个视点（viewpoint，规定画法），每个视点出一个视图（view），并记录**不同视图间元素的对应关系（correspondence）与检查规则**。没有对应关切的图应拒绝。http://www.iso-architecture.org/ieee-1471/pr-42010-2011-12.html ｜ https://togafarchitects.com/architecture-description-iso-42010
- 实用 checklist：列干系人→选覆盖全部关切的最小视点集→一视点一视图→对应关系与决策理由随视图放，不要另开文档。
- **对本系统含义**：v7.3 基本只有「架构师/建设者」一个视角。可移植性目标下至少要显式服务三个读者：**复制者**（新机重建系统，要部署视图+manifest+runbook）、**演进者/AI agent**（改系统，要构件视图+契约+ADR）、**审计者/owner**（要资产视图+风险视图）。这直接决定文档集的切分。

#### 2.1.5 Docs-as-Code：文档与代码同仓、同评审、同构建

- 纯文本（Markdown/AsciiDoc）+ 文本图（PlantUML/Mermaid）+ git + PR 评审 + CI 构建；推荐「proven structure: arc42, C4」；DRY（自动生成的内容只链接不复制）；linter/模板强制；文档变更走与代码相同的 review。https://docs-as-co.de/
- 反模式清单（jcallico 文档标准）：**「One Big Document——拆成有逻辑的章节」**、无 owner、与代码断链、无维护计划。https://jcallico.github.io/Solution-Architecture-Practice/docs/frameworks/documentation-standards.html
- **对本系统含义**：docs 已在 workspace git 仓、已有 pre-commit 门禁体系——docs-as-code 的管道我们天然具备，缺的是 lint/生成/对账这几个具体检查器（见 §3.6）。

### 2.2 可移植性架构：五个业界范式到 AI agent 系统的映射

| 范式 | 核心机制 | 出处 | 映射到本系统 |
|---|---|---|---|
| **12-Factor** | 声明式自动化；与 OS 干净契约→环境间最大可移植；显式声明依赖；config 与代码分离；backing service 当可挂载资源；build/release/run 严格分离；dev/prod parity | https://12factor.net/ | I 代码库=workspace git 仓（已具备）；II 依赖声明=brew/npm/pip/CLI 清单（**缺**）；III config=openclaw.json + config.sh 快照（半具备）；IV backing services=LLM 提供商、MCP server、embedding、OA/企微 API 当可替换资源（**架构里未这样描述**）；V build/release/run=L0 installer 是 build、restore 是 release、gateway 启动是 run（三阶段未文档化）；X dev/prod parity≈「新机=本机」的复制目标 |
| **Golden image / golden config** | 经过验证、版本化、可重建的基线制品；配方/IaC 在 git；CI 构建+测试+签名+SBOM；**不可变部署替代漂移修补**；三学派警告：手工烤的镜像「运行时不可变但构建时不可复现」=假可移植 | https://www.bigiron.cc/guides/declarative-vs-immutable-vs-golden-image-server-reproducibility ｜ https://www.cloudopsnow.in/golden-image | AI 助手没有机器镜像可烤，但存在对应物：**golden workspace 仓（git）+ golden config（openclaw.json 脱敏快照）+ 插件/技能/MCP 清单**。关键教训：必须能从声明**重新生成**，而不是复制一份被手改过的 ~/.openclaw 目录 |
| **GitOps** | 应然态（desired state）放 git；agent 拉取并持续对账实然态；**漂移检测**（人工改动被标记/纠正）；git 即审计日志，回滚=revert | https://ayedo.de/en/posts/argocd-die-referenz-architektur-fur-deklaratives-gitops-auf-kubernetes | 我们已有 scheduler-guard 对 launchd 的「manifest↔实然」对账，这就是单机版 GitOps 控制器。v8.0 应把这一模式上升为系统级：**system-manifest.yaml = 应然态，registry/config.sh/launchctl 实测 = 实然态，定期 reconcile 出漂移报告** |
| **IaC 模块（Terraform）** | 单一职责、简单输入接口、环境无关（模块不该知道自己在 dev 还是 prod，由调用方传参）、语义化版本、每模块 README+可复制示例 | https://resources.cloudcops.com/blogs/infrastructure-as-code-best-practices | 我们的「组件」就是 IaC 模块的同构物：5 件套文档≈模块 README，capability_registry entry≈模块声明。差距：组件**没有显式 inputs/依赖声明/版本锁定**，system-assets.yaml 偏登记而非可消费的模块清单 |
| **SBOM（SPDX/CycloneDX）** | 机器可读的成分清单：组件名/版本/供应商/许可证/校验和/依赖关系图；SPDX 3.0 有 **AI profile**；CycloneDX 原生支持 ML/SaaSBOM | https://www.endorlabs.com/learn/what-is-a-software-bill-of-materials-a-practical-guide | 本系统需要的不是合规模块，而是 **ABOM（Agent Bill of Materials）思想**：模型（路由+版本）、提示词集（P0–P3 + skills）、工具/MCP server、插件、凭据槽位、launchd 任务、外部服务——逐项有名称/版本/来源/位置/健康探针。capability_registry 已是雏形，缺的是「声明应然 + 钉版本」 |

**AI agent 形态的专属证据（2025–2026）：**

- **Anthropic（2024-12，至今仍是官方基础文献）**：成功的 agent 系统用**简单、可组合模式**而非复杂框架；明确给出组合式架构（composition pattern）——**提示词放集中配置文件/库；工具是离散可复用模块；agent 按需只装配完成任务所需的工具与资源**；模块化让新能力加入时不用系统级重构。https://www.anthropic.com/engineering/building-effective-agents
- **OpenAI Agents SDK**：生产级基元只有 Agents / Tools / Guardrails / Handoffs + tracing + eval；其 sandbox 子系统提供 **Manifest（声明文件/命令/权限/能力）、SnapshotSpec（快照与 rehydrate——agent 从检查点在新容器里恢复）**。https://openai.github.io/openai-agents-python/ （见 ref/sandbox/manifest、sandbox/snapshot 目录）——这是大厂把「可复制、可恢复」做成 manifest 的直接范例。
- **Google（AI Agents Challenge 复盘）**：最强提交的 4 个工程模式——双向 MCP、异步编排、结构化 agent 间通信、**把 agent 当服务（契约优先，编排者只需知道接口）**。https://developers.googleblog.com/4-engineering-patterns-behind-the-strongest-ai-agents-challenge-submissions
- **学术界参考架构（arXiv 2411.13768, 2025-03）**：LLM agent 是 **compound AI system**——除模型外还有 context engine、planning、memory、guardrails、tools、KB、其他 agent；系统级评估必须覆盖整条 pipeline 与全部制品，评估要结构性地嵌进架构。https://arxiv.org/pdf/2411.13768v2
- **Agent 环境 lockfile 的社区实践**：
  - yuki-code：用 Nix 声明 agent 该有的工具/权限/环境/MCP server，`配置 → nix build → /nix/store/<hash>`，hash 编码一切（工具版本、系统提示词内容、MCP 二进制、沙箱配置、环境变量）；明确口号「agent 运行环境以前没有 lock file」。https://github.com/Spirizeon/yuki-code
  - MCP 配置可移植：同一 MCP server 对所有 agent 通用，只有配置语法不同；**项目级配置入库**（`.mcp.json` 等），clone 即获得同样能力；Claude Code Handbook 总结「instructions/skills/MCP 已有共享格式，各保持一份源；hooks/权限等每 agent 不同的东西放进 CI/git hooks 保证」。https://platform.uno/blog/mcp-configuration-across-ai-agents ｜ https://joeyyu23.github.io/claude-code-handbook/en/book3-architect/11-portability
- **对本系统含义（关键结论）**：AI 系统架构描述的一等公民比传统系统多 7 类——**模型路由与版本、提示词/规则集、技能库、工具与 MCP server、记忆/知识库、护栏与评估集、凭据槽位**——每一类都必须在总纲里有位置、在 manifest 里有声明、在复制 runbook 里有重放步骤。v7.3 只有「技能台账」和「模型选型表」，其余 5 类散落在各处或缺失。

### 2.3 总纲先行 / 逐级细化的工程方法

- **ATAM（质量属性驱动）**：把「高可用/可移植」这类空话转成**质量属性场景**——六要素：刺激源、刺激、环境、制品、响应、响应度量（例：「一台全新 macOS 机器（刺激/环境），操作者按 runbook（制品），在 X 分钟内（响应度量）完成系统复制且全部健康探针变绿」）。效用树（utility tree）按业务重要性×实现难度排优先级。https://www.dataknobs.com/blog/architecture/atam ｜ https://dmccreary.github.io/atam/chapters/06-quality-attribute-scenarios
  → **可移植性在 v8.0 里必须落成 3–5 条这种可测场景，作为复制 runbook 的验收标准**，否则「随时/简单/完整复制」无法证明。
- **Documentation Pyramid（2025，AI 时代被重新提起）**：底层=稳定的基础框架（怎么看世界）→ 制品层（PRD/详细设计等小件）→ 战略层（现状/未来态视图）→ 顶层=受众定制简报；作者明确说与 C4 同构：像给软件分层一样给文档分层，小件复用组装。https://thomaslbohn.com/blog/the-pyramid-approach-to-technical-writing-decomposition-reuse-and-ai-grounding
  → 正好解释我们的文档集应该怎么长：**ADR/规范/模板是稳定底座，组件 5 件套是制品层，架构总纲是战略层，给 owner 的一页纸/canvas 是顶层**。v7.3 把四层压在一个文件里。
- **Diátaxis 的适用边界要诚实**：教程/操作指南/参考/解释四分是面向**系统使用者**的文档信息架构（Django/Cloudflare/Gatsby 验证），它解决「内容混类」（教程里掺解释、参考里给建议）。https://diataxis.fr/
  → **架构总纲本身不套 Diátaxis**；但「复制一个系统」的操作文档应严格按 **How-to guide** 写（目标导向、编号命令步骤、不教学不讲为什么、选项留给参考文档），架构总纲承担 Explanation，manifest/台账承担 Reference。这恰好给文档集三分法提供了用户心智模型。
- **Living Documentation**：架构即代码（YAML 模型进 git，图由它生成）；开发者加服务时在同一个 PR 里加几行模型；CI 同步发布；图永远新因为永远重新生成。https://www.archyl.com/blog/living-architecture-documentation
  → 对我们 = registry 是模型，架构图/资产清单/决策索引都是渲染产物（01-asset-inventory.md 已是这条路，扩大到全景图与计数即可）。
- **README-first / docs-first**：设计先写总纲 OUTLINE 再建设（本系统 FDE 门禁已是此纪律，v8.0 是把它应用到文档自身的重构：先冻结总纲骨架，owner 签字，再搬迁内容）。

### 2.4 「系统结构清晰可见」的业界做法

- **Backstage Software Catalog**：每个软件组件一个 `catalog-info.yaml`（信封式：apiVersion/kind/metadata/spec），kind ∈ Component/API/Resource/System/Domain/Template；spec 关键字段 **type / lifecycle（experimental→production→deprecated）/ owner / system / dependsOn / dependencyOf**；支持 `$text/$json/$yaml` 引用外部文件（单一事实、引用不复制）。https://backstage.io/docs/features/software-catalog/descriptor-format/ ｜ https://backstage.spotify.com/backstage-101
  → **不必部署 Backstage（那是给几百个团队的）**，借 schema 思想：我们的 registry entry 补 `lifecycle/owner/dependsOn/docSet` 字段，就得到一份人和机器都能查的系统目录；总纲的构件表直接由它渲染。
- **自动依赖图/架构图**：Structurizr 之外，社区共识是「图由代码/模型生成、CI 渲染、PR 内变更」（见 2.1.2 / Living docs）。
- **Architecture Fitness Functions（演进式架构，Ford/Parsons/Kua）**：把架构期望编码成**可执行检查**进 CI：自动化、客观、每次变更运行；例子是 ArchUnit 校验「domain 包不得依赖外部」、dependency-cruiser 校验依赖方向；遗留系统用 baseline ratchet（基线只许收紧不许变差）。https://concepts.dsebastien.net/concept/architectural-fitness-functions ｜ https://tinycto.tv/learn/architectural-fitness-functions-automated-governance
  → 与我们的 pre-commit 门禁文化完全同构。文档侧可加的 fitness function：禁止跨层引用（文档链接也要守 L0→L4 方向）、总纲禁止内嵌台账（只允许指针 + 生成标记）、每个 registry entry 必须能解析到文档路径。
- **Documentation drift guard（已有开源工具形态可抄）**：
  - nulone/doc-drift-guard：解析 Markdown 里的代码引用，AST 校验符号真实存在；pre-commit/CI 退出码。https://github.com/nulone/doc-drift-guard
  - melonusers/doc-drift-guard：git-aware 只扫变更文件；确定性检测（引用对照仓库事实）+ 可选 AI 语义比对；出 JSON/markdown 报告，漂移即 fail。https://github.com/melonusers/doc-drift-guard
  - 还有 staleness score（代码比文档新→告警）、断链/锚点检查、发布门禁。
  → v7.3 的漂移（28 份 ADR、13 个组件、2027-Q1 时间点等旧计数）全部是这类工具能消灭的：**凡是数字/路径/编号/状态，一律生成不手写；手写的只允许是「为什么」**。

### 2.5 对现版 v7.3 的诊断（方法论对照）

| 方法论判据 | v7.3 现状 | 判定 |
|---|---|---|
| 模块化小文档（Nygard/docs-as-code） | 1568 行单文件，14 章 | ❌ |
| 视图-关切对应（ISO 42010） | 基本只有建设者视角；复制者/审计者视角缺 | ⚠️ |
| arc42 六视图齐备 | 有构件/横切/决策/术语；**缺运行时场景、部署、质量需求**三视图 | ⚠️ |
| Level-1 白盒精简、逐级钻取（arc42 §5） | L2 一层 500+ 行、组件职责与台账混排，同一层内多次「新增补全」段 | ❌ |
| 图从模型生成（C4/Structurizr/Living docs） | ASCII 手画全景图，已与现状脱节 | ❌ |
| ADR 短而独立 | 41 篇 ADR 独立目录 ✅，但总纲内嵌 40 行手抄决策表 | ✅/⚠️ |
| 可移植性可测场景（ATAM/12-Factor X） | 无可测的复制验收场景 | ❌ |
| 应然态 manifest + lockfile（GitOps/IaC/SBOM/ABOM） | 有登记型 yaml，无「应然→对账」闭环、无版本锁定 | ❌ |
| 文档防漂移机器守卫（fitness function/doc-drift） | 有资产类门禁，无文档-事实对账；元信息计数反复过时 | ❌ |
| 总纲即系统入口、可一眼看全 | 打开是 1568 行；无一页 canvas/导航 | ❌ |

---

## 3. 对 v8.0 架构文档集的具体形态建议

> 每条标注 **依据** 与 **成本**（S=1–2 人日，M=3–8 人日，L>8 人日；并注明可复用的现有资产）。

### 3.1 五条总原则（建议写进 v8.0 总纲页首）

1. **薄总纲 + 文档集（modular monolith）**：总纲回答「系统是什么、为什么这样、怎么复制、去哪钻细节」，细节全部外移；单文件只保留一页 canvas。（依据：Nygard、arc42 §5 Tip 5-3、docs-as-code 反模式、codemyspec「单文件 manifest 超不过中型系统」https://codemyspec.com/blog/agentic-architecture.md）
2. **数字不手写，手写不数字**：一切计数/路径/状态/版本由 registry/manifest 生成；人只写「为什么、取舍、边界」。（依据：Living Documentation、doc-drift-guard）
3. **复制优先（portability-first）的描述口径**：每个架构构件都要能回答「在新机上它从哪来、怎么装、怎么验证」。（依据：12-Factor、golden config、OpenAI sandbox manifest、yuki-code）
4. **总纲先冻结再细化**：先出总纲 OUTLINE 走签字，再搬迁/生成附件；向下钻取按相关性而非完整性。（依据：arc42 §5「relevance over completeness」、FDE 门禁、Pyramid）
5. **文档集自身被机器守卫**：断链、跨层引用、计数漂移、台账内嵌、stale 文档全部 pre-commit/CI 可见。（依据：fitness functions + doc-drift-guard）

### 3.2 建议的文档集目录结构

```
docs/architecture/
├── README.md                     # 【总纲入口】≤100 行：系统一句话 + canvas 图 + 读者导航 + 文档地图
├── 00-system-overview.md         # 【薄总纲】目标 300–500 行，arc42 精选 8 区（骨架见 3.3）
├── views/                        # 视图（文本图源 + 生成产物，git 都存）
│   ├── c1-context.d2|mmd         #   系统上下文：owner/通道/外部服务（OA/企微/LLM/MCP）
│   ├── c2-containers.d2          #   L0–L4 + state + workspace 容器级
│   ├── c3-components.d2          #   生成自 capability_registry（按层折叠）
│   ├── runtime/                  #   关键运行时场景（每次 2–6 步序列图）
│   │   ├── scenario-user-request.md      一次请求如何穿过 L1→L4
│   │   ├── scenario-scheduled-job.md     launchd→脚本→gateway
│   │   └── scenario-replication.md       ★新机复制端到端流程（也是 runbook 的图）
│   └── deployment/
│       ├── deployment-macos.md           ★部署视图：workspace/state/launchd/keychain/brew 落点
│       └── deployment-map.yaml           # 机器可读（升级现有 L0 manifest/deployment-map.yaml）
├── layers/                       # 逐级细化（arc42 Level-2/3，构件黑盒表 + 指针）
│   ├── L0-installation.md
│   ├── L1-runtime-abstraction.md
│   ├── L2-infrastructure.md             # 只写层职责/契约/组件索引表；组件细节→5 件套
│   ├── L3-generic-business.md
│   └── L4-proprietary-business.md
├── decisions/
│   ├── adr-index.md              # 生成自 adr/ 目录（取代现 §8 手抄表）
│   └── adr/                      # 现有 41 篇（权威目录不动，可选对齐 MADR minimal）
├── manifests/                    # ★「复制一个系统」的机器可读核心（详见 3.5）
│   ├── system-manifest.yaml      # 应然态总声明
│   ├── system.lockfile           # 版本/来源/校验和（生成）
│   ├── credentials-manifest.yaml # 凭据槽位清单（只有槽位名/来源/重放指引，无值）
│   └── abom.template.yaml        # ABOM 模板（模型/提示词/技能/工具/MCP/插件/护栏/eval）
├── replication/
│   ├── replication-runbook.md    # ★新机复制 How-to（Diátaxis how-to 体例）
│   ├── replication-checklist.md  # ★验收清单（ATAM 场景的逐条判定）
│   └── restore-drill-log/        # 历次 restore 演练记录
├── quality/
│   ├── quality-model.md          # 质量属性效用树（可移植/可恢复/可观测/安全…）
│   └── risks-techdebt.md         # arc42 §11（接管现 DEFECT-LEDGER / 演进风险）
├── governance/                   # 横切与规范（从总纲迁出）
│   ├── crosscutting.md           # 现 §4 横切关注点
│   ├── asset-construction-rules.md  # 现 §7 资产开发规范（指针到 BUILD-RULES 正文）
│   └── release-management.md     # 现 §10
├── inventory/
│   └── 01-asset-inventory.md     # 维持自动生成（registry 渲染）
└── glossary.md                   # 现 §11 术语表（独立）
```

- 成本：目录创建 + 文件搬迁 = **M**（机械工作，但必须配链接重写脚本与断链检查；历史上有正则截断事故，建议逐文件 `git mv` + 链接批量改 + 全库 link-check，不用正则切正文）。
- 现 `docs/architecture/` 下大量 PRD/DESIGN/SPEC/VERIFICATION 文件维持原位或归入组件目录，**本波不动**（控制爆炸半径）。

### 3.3 薄总纲 `00-system-overview.md` 章节骨架（arc42 映射 + v7.3 内容去向）

| 总纲章节 | arc42 对应 | 内容（控制篇幅） | v7.3 来源/去向 |
|---|---|---|---|
| 0. 元信息与文档地图 | — | 版本/状态/owner/各附件指针；**删除千字版本注记**，版本叙事放 CHANGELOG | 现 §0 瘦身 |
| 1. 系统目标与干系人 | §1+42010 | 系统一句话使命；三类读者（复制者/演进者/审计者）与其关切；**可移植性目标的 3–5 条 ATAM 可测场景** | 新增（现无质量场景） |
| 2. 约束 | §2 | 单机 macOS、OpenClaw 运行时契约边界、安全/凭据红线、不可控外部服务 | 现 §5.1/5.2/§9 提炼 |
| 3. 上下文与边界（C1 图） | §3 | 外部参与者/系统/通道，接口表 | 现 §5 扩图 |
| 4. 解决方案策略与分层原则（C2 图） | §4+§5 L1 | L0–L4 白盒总图（生成图）+ 每层一句职责 + 关键原则（分层自治/运行时抽象/原生优先）；**FDE/Ontology 定位压到半页** | 现 §1+§2 压缩 |
| 5. 构件索引（L1 黑盒表） | §5 | 一张表：层 | 构件 | 职责一句话 | 版本/状态 | 文档指针（**渲染自 registry**）；细节→layers/ | 现 §3 全部（600+ 行）外迁 |
| 6. 关键运行时场景 | §6 | 3 张序列图 + 简述（用户请求 / 定时任务 / 复制恢复） | 现无，新增（M，复用已有调用关系文字） |
| 7. 部署与复制视图 | §7 | 一张部署图（workspace/state/launchd/keychain/brew 落点）+ 指向 replication/runbook 与 manifests | 现无，新增（**最高价值**） |
| 8. 横切概念（索引式） | §8 | 安全/可观测/成本/错误契约/会话护栏：每个 3–5 行 + 指针到 governance/ | 现 §4/§5.3–5.7 迁出 |
| 9. 关键决策索引 | §9 | 10–15 条塑造系统的决策一行表（渲染自 adr/，其余靠目录） | 现 §8 改为生成 |
| 10. 质量模型与风险 | §10+§11 | 效用树摘要 + Top 风险/技术债表（指针） | 现演进路线的风险部分改写 |
| 11. 演进路线（现状看板） | — | 只保留**当前阶段 + 触发条件 + 最后评估日期**；历史路线进 CHANGELOG/backlog；明确「本页日期戳，计数以 registry 为准」 | 现 §6 彻底瘦身（S） |
| 12. 术语 | §12 | 指针到 glossary.md | 现 §11 外迁 |

- 「操作手册模板、资产 5 件套规范、8 步流程、覆盖率表」**全部不再属于架构总纲**，迁 governance/ 与 inventory/。
- 成本：总纲撰写 = **M**（内容 80% 是搬迁+压缩，新写的是 §1 质量场景、§6 场景、§7 部署视图）。

### 3.4 总纲与细化文档的关系（钻取规则）

采用 arc42 黑白盒 + Pyramid，定 5 条硬规则：

1. **只向下钻**：总纲 → layers/Lx → 组件 5 件套（PRD/OUTLINE/DETAIL/OPERATIONS/VERIFICATION）→ 代码；每层只描述本层白盒 + 下层黑盒一句话。
2. **一处事实、其余指针**：组件的版本/状态/路径只在 registry 存在；文档里只出现链接与渲染片段（Backstage 的 `$text/$json` 引用思想）。
3. **钻取按相关性不按完整性**：稳定、标准的组件（如 backup）只占黑盒表一行；高风险/易变/复杂的（运行时适配、治理、复制编排）才配 Level-2 白盒页。
4. **总纲对 AI 友好**：每个附件首块写 `职责/输入/输出/依赖/验证方式`，便于 agent 按边界装载（与 codemyspec「分层架构上下文匹配领域边界」一致）。
5. **变更联动规则**：改架构（结构/契约/依赖）= 同 PR 改总纲/视图/registry + 必要时新 ADR；改实现不触碰总纲。
- 成本：规则成文 = S；靠 3.6 的检查器兜底（M）。

### 3.5 文档如何真正支持「复制一个系统」：需要的 manifest / checklist / 映射表

这是 owner 诉求①的核心交付。建议产出 6 件套（对标 12-Factor 声明式 + GitOps 应然态 + SBOM/ABOM + OpenAI manifest/snapshot + Diátaxis runbook）：

| # | 制品 | 形态 | 回答的问题 | 现有基础 | 成本 |
|---|---|---|---|---|---|
| 1 | **system-manifest.yaml**（应然态） | 手写+评审，schema 校验 | 系统「应该」由什么组成：layers/components 引用 registry id；模型路由；插件；skills 集；MCP server；launchd 任务；brew/npm/pip 依赖；外部服务；开关量 | system-assets.yaml、deployment-map.yaml、openclaw.json、registry | M |
| 2 | **system.lockfile**（锁定态，生成） | 工具生成：版本/来源/校验和/绝对路径 | 「此刻能工作」的精确成分是什么；恢复时钉住版本 | config.sh 快照、registry 路径实测 | M |
| 3 | **credentials-manifest.yaml**（槽位清单） | 只登记：槽位名/用途/存储位置（keychain/SQLite secret/文件）/获取方式/重放步骤，**绝不存值** | 新机上哪些秘密必须人工重放、怎么做 | 散落在 AGENTS/事故文档的约定 | S（收集为主） |
| 4 | **deployment-map（升级）** | 部署视图 yaml：逻辑构件→物理落点（workspace git / state dir / LaunchAgents / keychain / 本地服务端口） | 每个东西在机器哪、归属哪个世界（git 世界 vs state 世界） | L0 manifest/deployment-map.yaml（扩 schema） | S–M |
| 5 | **replication-runbook.md**（复制手册） | Diátaxis How-to：前提→编号命令步骤→每步预期→故障分支；起点=空 macOS，终点=全探针绿；附官方 backup/restore/migrate 的编排顺序与人工激活步骤 | 任何人/AI 照做能否复制 | 官方 migrating.md + L0 installer + backup 组件（本地三查已盘点） | M（且必须经一次真机演练才算完成） |
| 6 | **replication-checklist.md**（验收清单） | ATAM 场景逐条可判定：如「空机 → ≤90 分钟 → doctor 0 error → 5 个 LaunchAgent PID 在册 → registry 全探针绿 → 抽检 3 个业务技能跑通」 | 怎么证明复制成功；可移植性的 fitness function | VERIFICATION 文化可复用 | S |

补充映射表（建议进 runbook 附录）：**「12-Factor/ABOM 条目 → 本系统对应物 → manifest 字段 → 验证命令」四列对照表**，确保每条可移植原则在系统里有落点、可检查。

两个成熟度档位（对应未决问题 Q1）：
- **档位 A「描述清楚 + 人工执行」**：1/3/4/5/6 做好，lockfile 半手工。成本合计约 **M–L**，但复制仍是人跟着 runbook 做。
- **档位 B「可执行编排 + 定期演练」**：增加 `system doctor --replication` 式的应然/实然 reconcile（GitOps 控制器模式，复用 scheduler-guard 与 registry 探针）、bootstrap 一键入口、**每季度 restore drill 并留痕**。成本再增约 **L**，但「随时/简单/完整复制」才被持续证明（golden image 学派的教训：没演练过的备份等于没有；本地三查也确认 fresh-machine test 从未实测）。

### 3.6 如何用机器守卫文档不漂移（具体检查器清单）

全部挂现有 pre-commit 体系（历史已证明「规则必须转门禁」），建议新增/扩展：

| 检查器（建议 step） | 检查内容 | 对标 | 成本 |
|---|---|---|---|
| `doc_link_check` | 架构文档集内相对链接、ADR 指针、文件路径全部可解析（防搬迁后断链） | doc-drift-guard 的引用校验 | S |
| `doc_generated_sections` | 标记 `<!-- generated -->…<!-- /generated -->` 区段只能由生成器写入；手改即 fail；计数（ADR 数/组件数/任务数）禁止裸写 | Living docs / nulone AST 校验 | S–M（registry 已有生成器，扩 render 目标） |
| `doc_layering` | layers 文档链接方向只许向下；总纲不得链入代码实现细节 | fitness function / ArchUnit 思想 | S |
| `doc_staleness` | 每篇文档 frontmatter 带 owner/last-reviewed/TTL；引用的 registry entry 版本变更时提示复审；release 时聚合 staleness score | doc-drift staleness、Backstage lifecycle | M |
| `manifest_reconcile`（可不入 pre-commit，定日跑） | system-manifest 应然 ↔ registry/config.sh/launchctl 实测实然对账，出漂移报告（缺失/多余/版本不符/路径硬编码机器特征） | GitOps drift detection、scheduler-guard 模式扩展 | M–L |
| `portability_hygiene` | 扫描入库脚本/配置中的硬编码 `/Users/bangcle`、主机名、绝对用户路径（白名单豁免） | 12-Factor config 分离 | S |
| `canvas_sync` | README 一页 canvas 的构件名集合 = registry 顶层构件集合 | 42010 correspondence 检查 | S |

原则：**检查器全部确定性优先（路径/AST/计数），AI 语义比对只做可选 advisory**（melonusers 也是分层：确定性检测先行，AI 语义在后），避免门禁不稳定。

### 3.7 从 v7.3 到 v8.0 的建议波次（总纲先行的自我应用）

- **Wave 0（S，1–2 日）**：冻结总纲骨架（3.3）+ 目录结构（3.2），owner 签字；同时写 §1 的可移植性 ATAM 场景。
- **Wave 1（M）**：建新目录、`git mv` 搬迁、链接重写 + link-check；总纲瘦身到目标行数；ADR 索引/构件表改生成。**不写新事实，只搬+生成**。
- **Wave 2（M）**：补三缺视图（运行时场景 ×3、部署视图）、manifest/credentials/deployment-map 三件套、复制 runbook v1 + checklist。
- **Wave 3（M–L，决策点）**：按 owner 选的档位（Q1）决定是否做 reconcile 控制器与首次真机 restore drill。
- **Wave 4（S–M）**：上 §3.6 检查器；旧 1568 行文件留一版 `00-system-architecture.archived-v7.3.md` 指针后删除主体（ADR-记录这次文档架构决策）。

---

## 4. 未决问题（请 owner 拍板的选择题）

- **Q1｜可移植性目标档位**：A=文档+runbook 描述清楚、人工执行（成本 M–L）；B=可执行 manifest 对账 + 一键 bootstrap + 季度 restore drill（成本 L+，复制能力被持续证明）。**倾向 B 的最小子集：先 A，上线后 30 天内做一次真机演练再决定是否做 reconcile 控制器**（避免建设未经演练的「纸面可移植」）。
- **Q2｜总纲形态**：（a）薄总纲 300–500 行 + 文档集【推荐】；（b）保留单文件但强分节折叠；（c）arc42 全量 12 区单文件。倾向 (a)，另保留一页 canvas 满足「一眼看全」。
- **Q3｜图表工具链**：（a）Mermaid（GitHub 原生渲染、零工具）；（b）D2（本系统已有 d2 技能、版面更可控，需 CLI 渲染提交 SVG）；（c）上 Structurizr DSL（最正统但引 Java 工具链）。倾向 **(a)+(b) 组合：C1/C2 用 Mermaid 保证可看，复杂 C3 由 registry→D2 生成**；不上 Structurizr。
- **Q4｜manifest 的权威源放哪**：（a）扩 capability_registry（177 条已实测）为唯一模型，system-manifest 是它的视图【倾向】；（b）另起 system-manifest.yaml 为权威、registry 降级为探针；（c）L0 的 system-assets.yaml 升正。这决定 Wave 2 的改造面。
- **Q5｜state 世界怎么纳入复制**：官方无 A→B 对等 migrate，只有 backup/restore + 人工激活。（a）完全遵循官方原语 + 我们做编排层【倾向，最少自建】；（b）自建 state 同步器（风险高、随上游版本易碎）。
- **Q6｜凭据策略**：credentials-manifest 只做槽位清单+重放指引（人工重放，安全）【倾向】；还是要支持加密包随备份恢复（复用 backup 组件 AES 方案，但换机密钥分发又是新问题）？
- **Q7｜文档集治理位置**：新检查器全部进现有 pre-commit step 12 之后【倾向】；manifest_reconcile 这种日级巡检是否进 scheduler-guard manifest 登记（按既有「定时任务必须可被调度审计」红线，若定日跑就必须登记）。
- **Q8｜迁移期双写窗口多长**：v7.3 与 v8.0 文档集是否允许并存一个迭代（指针互跳），还是一次性切换（配合 safe_commit 单波完成）。考虑到有并行会话引用旧路径，倾向**并存一个迭代 + 旧文件头部加迁移指针**，Wave 4 再删。

---

## 5. 来源清单

**标准与模板**
- arc42 官方概览（12 区）：https://arc42.org/overview/
- arc42 §5 Building Block View（层级黑白盒、Level-1 is your friend）：https://docs.arc42.org/section-5/
- C4 model 官网：https://c4model.com/
- Structurizr（models as code 参考实现）：https://www.structurizr.com/ ｜ https://github.com/structurizr/structurizr
- MADR 官网（4.0.0，bare/minimal/full 模板、lint）：https://adr.github.io/madr/
- Michael Nygard《Documenting Architecture Decisions》(2011)：https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions
- ISO/IEC/IEEE 42010 发布说明：http://www.iso-architecture.org/ieee-1471/pr-42010-2011-12.html
- 42010 干系人-关切-视图实务：https://togafarchitects.com/architecture-description-iso-42010
- Docs-as-Code 实践站（arc42+C4 proven structure）：https://docs-as-co.de/
- 文档标准与反模式（One Big Document）：https://jcallico.github.io/Solution-Architecture-Practice/docs/frameworks/documentation-standards.html

**可移植性 / 基础设施工程**
- The Twelve-Factor App：https://12factor.net/
- 三学派服务器可复现性（golden image 局限）：https://www.bigiron.cc/guides/declarative-vs-immutable-vs-golden-image-server-reproducibility
- Golden image 2026 指南（配方在 git、CI、SBOM、不可变）：https://www.cloudopsnow.in/golden-image
- ArgoCD/GitOps pull 参考架构（漂移对账）：https://ayedo.de/en/posts/argocd-die-referenz-architektur-fur-deklaratives-gitops-auf-kubernetes
- IaC 十大实践（模块单一职责/版本/README）：https://resources.cloudcops.com/blogs/infrastructure-as-code-best-practices
- SBOM SPDX vs CycloneDX（AI/ML profile）：https://www.endorlabs.com/learn/what-is-a-software-bill-of-materials-a-practical-guide
- CRA 2026 SBOM 机器可读要求：https://www.sota.io/blog/cra-sbom-software-bill-of-materials-eu-compliance-2026

**总纲/文档工程方法**
- ATAM 方法与步骤：https://www.dataknobs.com/blog/architecture/atam
- 质量属性场景六要素：https://dmccreary.github.io/atam/chapters/06-quality-attribute-scenarios
- Diátaxis 官网：https://diataxis.fr/
- Documentation Pyramid（2025，类比 C4）：https://thomaslbohn.com/blog/the-pyramid-approach-to-technical-writing-decomposition-reuse-and-ai-grounding
- Living Architecture Documentation（YAML 模型→生成图）：https://www.archyl.com/blog/living-architecture-documentation

**结构可见 / 漂移守卫**
- Backstage Software Catalog 101：https://backstage.spotify.com/backstage-101
- Backstage Descriptor Format（catalog-info.yaml schema）：https://backstage.io/docs/features/software-catalog/descriptor-format/
- Architectural Fitness Functions 概念：https://concepts.dsebastien.net/concept/architectural-fitness-functions
- Fitness functions 落地（ArchUnit/baseline ratchet）：https://tinycto.tv/learn/architectural-fitness-functions-automated-governance
- doc-drift-guard（AST 引用校验、pre-commit）：https://github.com/nulone/doc-drift-guard
- doc-drift-guard（git-aware、确定性+AI 分层、CI fail）：https://github.com/melonusers/doc-drift-guard

**AI/LLM agent 架构与可移植新实践**
- Anthropic《Building Effective Agents》：https://www.anthropic.com/engineering/building-effective-agents
- Anthropic 官方 agent 模式（组合式、提示词集中配置、工具模块化）：https://claude.com/resources/guides/building-effective-ai-agents/common-architecture-patterns
- OpenAI Agents SDK 文档（Agents/Tools/Guardrails/Handoffs；sandbox manifest/snapshot）：https://openai.github.io/openai-agents-python/
- Google Developers Blog：AI Agents Challenge 四大工程模式（双向 MCP、agents as services）：https://developers.googleblog.com/4-engineering-patterns-behind-the-strongest-ai-agents-challenge-submissions
- arXiv 2411.13768《Evaluation-Driven Development of LLM Agents》compound system 参考架构：https://arxiv.org/pdf/2411.13768v2
- yuki-code（Nix agent 环境 lockfile）：https://github.com/Spirizeon/yuki-code
- MCP 配置跨 agent 可移植（项目级入库）：https://platform.uno/blog/mcp-configuration-across-ai-agents
- Claude Code Handbook · Portability（instructions/skills/MCP 单一源，环境相关项入 CI）：https://joeyyu23.github.io/claude-code-handbook/en/book3-architect/11-portability
- 模块化单体 vs 单文件 agent 上下文：https://codemyspec.com/blog/agentic-architecture.md
