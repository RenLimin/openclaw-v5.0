# AI Agent 系统中的 Ontology（本体论）调研报告
### —— 面向企业级业务语义能力：业务对象 · 对象关系 · 业务规则 · 操作动作 · 安全权限

> 调研时间：2026-12-08　调研员：企业级 AI Agent 架构调研员（子代理）
> 调研方法：真实联网检索（官方文档抓取 + 直连 + 索引检索）。当前网络出口对 `platform.openai.com`（Cloudflare 拦截）、`docs.anthropic.com`/`platform.claude.com`（地区限制）、`cloud.google.com`（连接超时）无法直连，这三家改用其**官方 GitHub 规范仓库 / 官方工程博客**取证，逐条注明，避免把无法核验的内容当事实。
> 每条来源给出：【核心概念】【五要素如何建模】【Agent 如何消费本体】【可借鉴点】【出处（标注 官方 / 社区博客 / 开源）】。

---

## 0. 结论速览（TL;DR）

1. **企业级本体最完整、可直接对标五要素的范本是 Palantir Foundry Ontology**：显式拆成 Object Type（对象）/ Property（属性）/ Link Type（关系）/ Action Type（动作）/ Function（规则逻辑）/ Role + Marking + Submission Criteria（权限）/ Interface（多态），并把 Action、Function 自动“提升”为 Agent 可调用的 tool，用同一套行级/列级/标记安全同时约束人和 Agent。
2. **本体（Ontology）≠ 知识图谱（KG）**：本体是 schema/词汇表 + 规则 + 动作 + 权限（类型层 T-Box）；知识图谱是按本体落出的实例事实（数据层 A-Box）。LangChain / LlamaIndex / GraphRAG / Neo4j Builder 主要解决 **A-Box 的自动抽取与检索**；五要素里的“规则 / 动作 / 权限”它们基本不覆盖，需要自建。
3. **三类来源各有侧重**：
   - 商业官方平台（Palantir / Microsoft）→ 五要素**全覆盖、强治理强权限**，但厂商绑定；
   - LLM 厂商（OpenAI / Anthropic）→ 不提供业务本体，只提供**结构化输出（JSON Schema strict）与工具语义（function/tool use）两块地基**；
   - 开源（GraphRAG / Neo4j LLM Graph Builder / LlamaIndex PG / Graphiti / SHACL）→ 提供**图谱抽取、schema 约束校验、时序事实、混合检索**等积木。
4. **落地建议**：最小可行本体（MVBO）用一份 **YAML/JSON 声明式五段式 schema** + **SHACL 风格约束校验** + **把 Action 编译成 function/OpenAPI/MCP tool** + **运行时策略执行点（PEP）做 RBAC/ABAC**。字段级模板见第 6 节。

---

## 1. 评估框架：五要素与统一术语

| 要素 | 含义 | 经典本体/知识工程位置 | Agent 为什么需要 |
|---|---|---|---|
| **业务对象 Object** | 企业真实实体/事件类型（客户、合同、订单、工单）及属性 | Class / Entity Type（T-Box） | 知道“世界里有哪些名词”，结构化读写 |
| **对象关系 Relation/Link** | 对象间语义连接、方向、基数 | OWL 属性 / 图边 / Role | 跨对象导航、多跳推理 |
| **业务规则 Rule** | 约束、校验、派生、计算、状态流转 | SHACL Shapes / OWL axioms / 派生属性 / 函数 | 让 Agent 判断与写入满足业务约束 |
| **操作动作 Action** | 对对象/关系可执行、带副作用的写操作及参数 | Action Type / Function / Tool（“动词”） | 从“会答”升级为“能安全办事” |
| **安全权限 Permission** | 谁（人/Agent）能对哪些对象/属性/动作做什么 | RBAC + ABAC + 行/列级 + 标记/分类 | 多租户、合规、最小权限、防越权提权 |

三个贯穿概念（Palantir 强调，对 Agent 尤其关键）：
- **Interface（接口/多态）**：刻画一类对象共同的“形状 + 能力（可挂动作）”，让 Agent 用统一方式操作异构对象。
- **Logic binding / Function（逻辑绑定）**：把确定性算法、统计模型、业务计算挂到本体，作为 LLM 非确定推理的“确定性工具”。
- **Scenario / Decision lineage（沙箱场景 / 决策血缘）**：Agent 提议先在 scenario 暂存，人审批后再写回业务系统，是企业落地的安全阀。

---

## 2. 第一类：官方文档（商业平台 + LLM 厂商）

### 2.1 Palantir Foundry Ontology / AIP / Ontology SDK　【官方 · 标杆】

#### 2.1.1 Ontology 总体与核心概念
- **核心概念**：Ontology 是“组织的数字孪生（digital twin）”，把数据集与模型映射为一整套语义构件。官方对世界的分类法非常清晰，且明确给出与数据集/关系表的类比：
  - **Object Type（对象类型）**＝数据集/表；**Object（对象）**＝一行；**Property（属性）**＝列；**Property value**＝单元格；**Link Type（链接类型）**＝表之间的 join。
  - **Action Type（动作类型）**＝对对象/属性/链接可做的一组变更（写操作），并可附带提交后的副作用（通知、Webhook、触发构建）。
  - **Function（函数）**＝带输入输出的代码化逻辑，原生与本体集成，可接收对象/对象集、读属性，跨动作与应用复用——这是“规则/计算”的承载体。
  - **Interface（接口）**＝描述对象类型“形状与能力”的本体类型，支持对象多态（polymorphism），并可约束“接口上可挂哪些动作”（interface action type constraints）。
  - **Shared Property（共享属性）/ Struct（结构体）/ Value Type（值类型，带版本、约束、权限）**：跨对象复用、强类型化。
- **五要素如何建模**：
  - 对象：Object Type + Property（含必填、编辑受限、派生属性 derived property、base type）。
  - 关系：**Link Type 双向（two sides）、各自有显示名/API 名，可独立遍历**；同一对对象类型之间可定义多条不同语义的 link；支持自反关系（Employee 的 Manager↔Direct Report）；一对多/一对一用**外键属性**实现，多对多用独立 backing datasource。
  - 规则：两层——① Action 内的 **Rules**（create/modify/delete object、create/delete link、function rule）+ **Submission Criteria（提交条件）**；② 独立 **Functions**（TS/Python/Java）承载复杂业务逻辑与派生。
  - 动作：Action Type = 参数（parameters）+ 规则（rules）+ 副作用（side effects：通知/webhook/触发 schedule build）+ 提交条件 + 权限。
  - 权限：**Roles（本体角色，是核心授权模型）**，可在 Ontology 级或单个资源级授予；叠加行级/列级访问（restricted views、object/property security policies）、**Marking/分类（CBAC）**、purpose-based、读写授权（read/write authorizations）。
- **Agent 如何消费本体**：AIP（Artificial Intelligence Platform）在 Ontology 之上构建 **AIP Logic / AIP Agent Studio（现 Chatbot Studio）/ AIP Evals**。官方“why ontology”把每个运营决策拆成 **Data–Logic–Action–Security** 四要素，明确：**对象/链接是“名词”，动作是“动词”，动作与逻辑资产被自动 surface 为 Agent 可调用的 tools**；Agent 每次工具调用都**依赖其对底层 objects/properties/links 的访问权**，并受运行时 submission criteria 校验；默认动作只能被 AI **staging（暂存）**，交人审批后才闭环写回（可对高可信流程放开自动闭环）。
- **可借鉴点**：
  1. 五要素命名法可直接采用；“名词（对象/关系）+动词（动作）+规则（函数）”的心智模型最适合喂给 LLM。
  2. **Interface 多态 + 接口动作约束**：让 Agent 用一套词汇操作多业务线对象。
  3. **安全与工具同源**：tool invocation 强制走数据/动作授权与运行时校验，杜绝“Agent 直连底层系统绕过权限”。
  4. **Scenario 暂存 + 决策血缘 + 人类审批闸门**：企业级写操作的标准护栏。
  5. **Ontology-as-code（SuperRepo）**：对象/链接/动作与函数、前端在同一仓库声明，OSDK 本地生成、随定义变化重新生成强类型 SDK——值得借鉴的“schema 即代码、SDK 自动生成”工程范式。
- **出处（官方）**：
  - 总览/Core concepts：https://www.palantir.com/docs/foundry/ontology/core-concepts/ ，https://www.palantir.com/docs/foundry/ontology/overview/
  - Why Ontology（Data/Logic/Action/Security）：https://www.palantir.com/docs/foundry/ontology/why-ontology/
  - Link types：https://www.palantir.com/docs/foundry/object-link-types/link-types-overview/
  - Action types / Rules / Permissions：https://www.palantir.com/docs/foundry/action-types/overview/ ，.../action-types/rules/ ，.../action-types/permissions/
  - Ontology SDK（OSDK，含 Palantir MCP）：https://www.palantir.com/docs/foundry/ontology-sdk/overview/
  - AIP：https://www.palantir.com/docs/foundry/aip/overview/

#### 2.1.2 Action 权限与规则的细节（对“规则 + 权限”最有参考价值）
- 能否 apply 一个 action 取决于它所编辑对象/链接的配置：提交者必须能 view 被编辑对象并**通过 submission criteria**；对象类型默认“**只能通过 action 编辑（edits via actions only）**”，此时只需读权限即可经 action 改对象（可创建自己看不见的对象），从源头收敛写权限面。
- **读时强制（read-time enforcement only）**：行/列访问控制在调用时过滤“可读”，但不自动延伸到 action 的写出与下游，需要配合 Marking/CBAC 做传播——这是极易踩的坑。
- Rules 的非法组合（先删后增、先改后增、重复创建）会被后端编译期拒绝；Function rule 一旦存在即独占该 action（代码可覆盖所有规则）。
- 出处：https://www.palantir.com/docs/foundry/action-types/permissions/ ，.../action-types/rules/

> 对五要素映射最强的一句话（官方原文要义）：对象/属性/链接是企业的“名词”，action 是“动词”，function/model 是“逻辑”，roles+markings+submission criteria 是“安全”，四者在运行时动态计算、同时约束人与 Agent。

### 2.2 Microsoft：Purview Unified Catalog + Semantic Kernel + Azure Digital Twins（DTDL）　【官方】

> 重要时效：抓取时 Microsoft 官方文档明确标注 **Purview 的“数据治理/ Unified Catalog（原 Azure Purview）”能力正在退役，数据治理能力向 Microsoft Fabric 收敛**（维护模式至 2027-11-12；Purview 安全合规能力不受影响）。因此 Purview 的**概念模型仍极具参考价值**，但选型应关注 Fabric 侧。

#### 2.2.1 Microsoft Purview Unified Catalog（业务语义/治理域/术语/权限）
- **核心概念**：
  - **Governance Domain（治理域）**：围绕业务（HR、销售、财务、供应链…）划定的边界，统一治理、归属与发现；内置类型有 functional unit / line of business / data domain / regulatory / project。
  - 域内业务概念：**Data Products（数据产品）**、**Glossary Terms（术语）**、**OKR**、**Critical Data Elements（关键数据元素，把 CustID/CID 等物理列映射到统一“客户ID”概念）**。
  - **Glossary Term（术语）**：业务词汇，含同义词、缩写、相关术语、父子层级、自定义属性；术语可携带**访问与数据处理策略**，贴到数据产品上策略自动生效（策略随术语传播）。
- **五要素如何建模**：
  - 对象：偏“数据资产/数据产品/关键数据元素”，业务对象语义主要靠术语 + CDE 表达（**不是可写的操作型对象**，这点弱于 Palantir）。
  - 关系：术语父子层级、同义词/相关词、术语↔数据产品/资产/列/CDE 的关联。
  - 规则：数据质量规则（data quality rules）、术语上的数据处理策略；**无动作执行语义**。
  - 动作：基本没有（治理/目录系统，不承载业务写动作）。
  - 权限：**三层 RBAC**——租户级（Purview Administrator / Data Governance Admin）、Catalog 级（Governance Domain Creator、Global Catalog Reader…）、治理域级（Domain Owner / Data Steward / Data Product Owner / Local Catalog Reader…）；并与底层 Data Map / Azure 的读权限叠加；Local Catalog Reader 可把某域限制给特定人群（满足监管）。
- **Agent 如何消费本体**：作为**目录/语义层**供发现与策略判定（Agent 检索时只能看到有权读的资产；术语可驱动策略自动落地）。它给的是“业务词汇 + 分类分级 + 访问策略”，不是可执行动作层。
- **可借鉴点**：
  1. **治理域（domain）作为本体的顶层分区与授权边界**——非常适合多业务线/多租户切分。
  2. **术语即策略载体（policy propagates via term）**：把“分类分级标签”直接挂到业务概念上，策略一次定义、随标签传播，比逐资源授权可扩展。
  3. **Critical Data Element 思路**：把多系统同义字段归一到一个业务概念，是对象属性层对齐的好范式。
  4. 细粒度角色（Owner/Steward/Reader/Local Reader）值得直接借鉴到本体的权限枚举。
- **出处（官方）**：
  - 治理域：https://learn.microsoft.com/en-us/purview/unified-catalog-governance-domains
  - 术语：https://learn.microsoft.com/en-us/purview/unified-catalog-glossary-terms-create-manage
  - 角色与权限：https://learn.microsoft.com/en-us/purview/data-governance-roles-permissions
  - Fabric 治理域（数据治理收敛方向）：https://learn.microsoft.com/en-us/fabric/governance/domains
  - 退役公告入口：https://aka.ms/DG-Deprecation

#### 2.2.2 Azure Digital Twins / DTDL（对象-关系建模的工业级范式）
- **核心概念**：用基于 **JSON-LD 的 DTDL（Digital Twin Definition Language）** 让用户用业务自定义词汇构建 twin graph。模型＝面向对象里的“类”，字段固定为 **Interface / Property / Relationship / Component**；`@id` 用 **DTMI（`dtmi:<domain>:<name>;<version>`）** 全局唯一标识与版本化。
- **五要素如何建模**：
  - 对象：`Interface` + `Property`（支持 primitive/Object/Map/Enum/Array，v3 还能带语义类型/单位）。
  - 关系：`Relationship`，可有/无 `target`（限定可连对象类型）、可**自带属性**、方向可在 v2/v3 模型间双向；`Component` 表示无独立身份的组成部分。
  - 规则/动作：DTDL 有 Commands/Telemetry，但 Azure Digital Twins **不强制 writable / multiplicity**，Commands 不支持——即**约束/动作要在外层系统实现**。
  - 权限：走 Azure RBAC/IoT 侧，本体语言本身不含业务权限。
- **Agent 如何消费本体**：DTDL 模型是机器可读 JSON-LD，可作为 Agent 的“环境词汇表/数字孪生事实源”；配合事件（SendTelemetry）触发下游动作。
- **可借鉴点**：**JSON-LD + 全局可版本化 ID（DTMI）+ Interface/Property/Relationship/Component 四件套**，是“对象-关系”schema 设计的轻量工业范式；关系可带属性、可有/无 target 的设计可直接抄。
- **出处（官方）**：https://learn.microsoft.com/en-us/azure/digital-twins/concepts-models ；DTDL v3 规范：https://github.com/Azure/opendigitaltwins-dtdl

#### 2.2.3 Semantic Kernel（动作/工具语义层）
- **核心概念**：Kernel 把带 `[KernelFunction]`/`@kernel_function` 标注的函数**自动序列化为 JSON Schema** 发给模型，自动完成“模型选择函数→抽取参数→调用→回传结果→循环直到结束”的 function calling 闭环；只有显式标注的函数才暴露给模型（helper 不外泄）。
- **五要素如何建模**：它不建业务对象模型，但提供“**动作＝Plugin/Function（名称+描述+JSON Schema 参数+required+enum/default）**”的标准实现，并保留 `kernel/arguments` 等注入位（可在此注入用户身份/上下文做授权）。
- **Agent 如何消费本体**：把本体里的 Action 实现为 kernel plugin/function，即成为 Agent 可调用工具；函数描述与参数 schema 就是 Agent 的“动作说明书（ACI）”。
- **可借鉴点**：**动作的描述、参数 JSON Schema、required/enum、默认值要当成“给初级工程师的 docstring”来精写**；用注解显式区分“对模型可见的动作”与“内部函数”。
- **出处（官方）**：https://learn.microsoft.com/en-us/semantic-kernel/concepts/ai-services/chat-completion/function-calling/

### 2.3 OpenAI：Structured Outputs 与 tool/function 语义　【官方规范取证（官网被 Cloudflare 拦截，改用官方 OpenAPI 仓库）】

> 取证说明：`platform.openai.com` 在当前出口被 Cloudflare 拦截（HTTP 403）。改用 OpenAI **官方维护的机器可读 OpenAPI 3.1 规范仓库**（自动从上游同步），其中明确写出 Structured Outputs 语义，属于一手官方资料。

- **核心概念**：
  - **Structured Outputs**：在 Chat/Responses 等接口设置 `response_format = {"type":"json_schema","json_schema":{...}}`，模型输出被**保证匹配**所给 JSON Schema；支持 **`"strict": true`** 强约束模式（规范中多处出现 `strict: true` 配置）。
  - **Tool/Function calling**：工具以 `{"type":"function","function":{"name","description","parameters"(JSON Schema)}}` 声明，模型返回工具调用，由宿主执行后回灌。
- **五要素如何建模**：OpenAI **不提供业务本体**，它提供两块“地基”：
  - 对象/规则 → 用 **JSON Schema（strict）** 表达“对象类型、属性、枚举、必填、嵌套结构”，以及“动作的输入/输出结构、合法取值（业务约束的一部分）”。
  - 动作 → 用 **function/tool 声明**表达“可执行动作 + 参数 schema + 描述”。
  - 关系/权限 → 模型层不管；关系需在你的 schema 里用引用/外键字段表达，权限必须在**你的执行层**做（绝不能依赖模型自觉）。
- **Agent 如何消费本体**：把本体的**对象/动作编译成 JSON Schema 与 tools**喂给模型；用 strict 模式保证抽取/填表/动作参数合法；宿主侧据 schema 校验后再执行。
- **可借鉴点**：
  1. **本体 schema 应能“一键导出”为 OpenAI strict JSON Schema（对象 DTO + 动作参数）**，这是 Agent 可靠读写的前提。
  2. strict 模式对 schema 有约束（如 `additionalProperties:false`、所有字段要进 required 等）——工程上要做一个“本体 schema → strict JSON Schema”的编译器。
  3. 官方 OpenAPI 3.1 规范本身可作为“动作目录”的描述格式（与 OpenAPI/MCP 生态对齐）。
- **出处（官方）**：
  - OpenAPI 3.1 规范仓库：https://github.com/openai/openai-openapi （`json_schema`/`strict` 见 openapi.yaml，描述指向 Structured Outputs 指南 https://developers.openai.com/api/docs/guides/structured-outputs ）
  - 人读文档（当前网络不可直连，URL 真实）：https://platform.openai.com/docs/guides/structured-outputs

### 2.4 Anthropic：Tool use 语义与 Agent 工程模式　【官方工程博客取证（文档站地区限制）】

> 取证说明：`docs.anthropic.com` / `platform.claude.com` 在当前出口返回“该地区不可用”。改用 Anthropic **官方工程博客《Building effective agents》**（anthropic.com 可直连）取证其工具语义与 Agent 架构主张。

- **核心概念**：
  - 区分 **Workflow（预定义代码路径编排 LLM 与工具）** 与 **Agent（LLM 自主决定流程与工具使用）**；主张从最简单方案起步，仅在确有收益时增加复杂度。
  - Agent 的本质＝**LLM 在循环中基于环境反馈（工具结果/代码执行）使用 tools**；给出五种工作流模式：prompt chaining、routing、parallelization、orchestrator-workers、evaluator-optimizer。
  - 力推 **MCP（Model Context Protocol）** 作为接入第三方工具/数据的标准客户端实现。
- **五要素如何建模**：与 OpenAI 类似，不建业务本体；**动作＝tool（明确结构与定义），对象＝工具的输入/输出结构**。文章用整段附录讲“**Prompt engineering your tools / Agent-Computer Interface（ACI）**”。
- **Agent 如何消费本体**：本体中的动作以“文档精良的 tool”暴露；Anthropic 强调工具定义要给**示例、边界、输入格式、与相邻工具的区分**，并用 **poka-yoke（防呆）** 改造参数（例如强制绝对路径），实测花在优化工具上的时间超过优化提示词。
- **可借鉴点**：
  1. **把本体 Action 的 description 当 ACI 来打磨**：好的动作说明书直接决定 Agent 能否正确选工具、填参数。
  2. **能用确定性 workflow 就别用全自动 Agent**；企业写操作优先“编排 + 审批闸门”，把自主度收敛在可信边界。
  3. 工具层用 **MCP** 对齐，便于多模型/多客户端复用同一套“本体动作”。
- **出处（官方工程博客）**：https://www.anthropic.com/engineering/building-effective-agents （现重定向到 /research/building-effective-agents）；MCP：https://modelcontextprotocol.io/ ；Tool use 文档（当前地区受限，URL 真实）：https://docs.anthropic.com/en/docs/agents-and-tools/tool-use/overview

### 2.5 Google：Knowledge Graph / Enterprise Knowledge Graph / Vertex　【官方（当前网络无法直连，给出可访问 URL 与能力口径）】

> 取证说明：`cloud.google.com`、`developers.google.com` 在本次出口**持续连接超时**（多通道、多次重试均失败），无法当场抓取正文。为不把未核验内容当事实，以下仅列出**真实官方入口 URL** 与**稳定的产品能力口径**，并明确标注“正文未能在本次网络条件下核验”。

- **相关官方产品（URL 真实，正文本次未核验）**：
  - Cloud Knowledge Graph / Enterprise Knowledge Graph（EKG）：https://cloud.google.com/enterprise-knowledge-graph/docs/overview
    - 已知能力口径：**实体归一（entity reconciliation）**、从 BigQuery/结构化数据构建企业知识图谱、类型与关系建模、与 BigQuery/Verdant/Vertex AI 集成，供检索与 Agent 消费。
  - Knowledge Graph Search API（通用 Google 知识图谱，`@type/Entity`）：https://developers.google.com/knowledge-graph
  - Vertex AI 上的 function calling / structured output / Grounding / Agents：https://cloud.google.com/vertex-ai/docs （工具语义同样是 JSON Schema 风格的 function declarations + response schema）。
- **可借鉴点（按稳定能力，不展开未核验细节）**：企业图谱强调“**实体归一/消歧 + 类型化关系 + 与数据仓库打通**”，对应五要素中的对象与关系；动作/权限仍需在外层（Vertex function calling + IAM）自建。
- 建议复核：在可访问 Google 的网络中，优先核验 EKG 的 entity type/relation 建模与 IAM 结合点。

---

## 3. 第二类：社区方案（框架 + 知识图谱/属性图 + 本体驱动实践）

### 3.1 LangChain / LangChain-neo4j：GraphCypher 与知识图谱集成　【社区/官方框架文档 + 开源仓库】

> 时效：LangChain 文档站已重构到 `docs.langchain.com`，老的 `python.langchain.com/docs/use_cases/graph` 与 `integrations/graphs/neo4j_cypher` 路径已重定向；Neo4j 图能力拆到独立包 **`langchain-neo4j`**。
- **核心概念**：LangChain 提供 **Graph QA chain / `GraphCypherQAChain`**（自然语言→Cypher→在图数据库执行→把结果交给 LLM 组织答案），以及 graph transformer（从文本抽取三元组写入图库）。LangGraph 则提供状态化、可持久化（checkpointer/store）的 Agent 编排（注意：LangGraph 的“graph”指**执行图/状态机**，不是业务知识图谱，二者不要混淆）。
- **五要素如何建模**：
  - 对象/关系：落在 Neo4j 的节点标签 + 关系类型（label/relationship），由 LLM 抽取或由图库现有 schema 提供。
  - 规则：靠图库约束（唯一约束、存在约束）与 Cypher；**框架本身不管业务规则**。
  - 动作：图查询是“读动作”；写动作要自己包成 tool 并加授权。
  - 权限：默认**没有**业务级权限，需要在外层按用户过滤 Cypher/结果（高危：Text2Cypher 若不加限制可能越权读全库）。
- **Agent 如何消费本体**：把图库 schema（节点标签、关系、属性）注入提示，让 Agent 生成 Cypher；图遍历结果作为 grounding。
- **可借鉴点 / 风险**：
  1. **Text2Cypher 必须只读账号 + schema 白名单 + 查询超时/行数上限**，并在结果层再做一次权限过滤。
  2. 用 LangGraph 的 store/checkpointer 可承载“Agent 记忆”，但记忆本体（对象/关系）仍要自定义。
- **出处**：
  - langchain-neo4j 仓库（开源）：https://github.com/langchain-ai/langchain-neo4j
  - 新文档入口（社区/官方框架）：https://docs.langchain.com/ （RAG/Deep Agents：https://docs.langchain.com/oss/python/deepagents/rag ）
  - Neo4j 官方 LangChain 集成（厂商文档）：https://neo4j.com/docs/genai-ai-integrations/langchain/current/

### 3.2 LlamaIndex Property Graph（LPG）：最贴近“本体约束抽取”的社区实现　【官方框架文档（开源）】

- **核心概念**：`PropertyGraphIndex` 编排“构图 + 查询”。属性图＝**带标签的节点（实体类别）+ 属性（元数据）+ relationship 组成的结构化路径**。构图靠一组 `kg_extractors` 对每个 chunk 抽取三元组。
- **抽取器（直接对应“本体约束”的成熟做法）**：
  - `SimpleLLMPathExtractor`：抽 `(entity1, relation, entity2)` 单跳三元组（默认）。
  - `DynamicLLMPathExtractor`：可给 `allowed_entity_types` / `allowed_relation_types`，**引导但不强制**。
  - **`SchemaLLMPathExtractor`：按严格 schema 抽取**——`possible_entities`、`possible_relations`（如 `Literal["PART_OF","HAS","IS_A"]`）、`validation_kwargs`，`strict=True` 时禁止 schema 外三元组。这是社区里把“本体 T-Box”约束 LLM 抽取的关键范式。
- **检索（Agent 消费）**：`LLMSynonymRetriever`（同义词/关键词扩写）、`VectorContextRetriever`（向量）、**`TextToCypherRetriever`（依据图 store 的 schema 让 LLM 生成并执行 Cypher）**、`CypherTemplateRetriever`（模板 + LLM 推断参数，更安全）；可组合、可设 path_depth。
- **五要素如何建模**：对象＝节点标签/类型；关系＝关系类型三元组；**规则＝SchemaLLMPathExtractor 的允许实体/关系/连接合法性 + strict**；动作＝Text2Cypher（读）为主；权限＝需自建。
- **可借鉴点**：
  1. **“possible_entities / possible_relations / strict”三件套**就是轻量本体对抽取的约束接口，可直接映射到我们 schema 的 objects/relations/enums。
  2. 生产检索优先 **CypherTemplateRetriever（参数化模板）** 而非自由 Text2Cypher，降低注入与越权风险。
- **出处（官方框架文档，开源）**：
  - Property Graph Index 指南：https://developers.llamaindex.ai/python/framework/module_guides/indexing/lpg_index_guide/
  - 基础示例：https://developers.llamaindex.ai/python/examples/property_graph/property_graph_basic/

### 3.3 社区“本体驱动 Agent / 企业知识图谱 + Agent”共识（综合官方工程博客与开源项目 README，属业界共识而非单篇博客）
- **静态 KG 不够，Agent 需要“时序/可演化事实 + 溯源”**：Graphiti（见 4.4）把这一点产品化。
- **GraphRAG 适合“私有语料的全局摘要/多跳问答”，但不是操作型业务本体**：它产出的是实体社区与社区摘要，偏分析洞察。
- **本体的最大价值在“动作 + 权限”而非仅“检索”**：Palantir 与 Anthropic 都强调 tool/action 与运行时授权；纯 RAG/KG 项目普遍缺这两层，是企业落地最常见的“最后一公里”缺口。
- **Schema 先行 vs 抽取先行**：LlamaIndex 与 Graphiti 都支持“规定式（prescribed，先定义类型）+ 学习式（learned，从数据涌现）”，实践建议**核心对象/动作/权限先规定、长尾实体允许学习并归并**。

---

## 4. 第三类：GitHub 开源项目

### 4.1 Microsoft GraphRAG　【开源 · MIT · 约 37k★】
- **是什么**：模块化的、基于图的 RAG 数据管道/转换套件，用 LLM 从非结构化文本抽取有结构的数据；索引产出实体、关系、**实体社区（community）与社区摘要**，支持 **global / local / DRIFT** 多种搜索。
- **现状（重要）**：README 明确项目**基本进入维护模式（largely in maintenance mode）**，不再收新 PR/新功能（前沿模型能力变化所致）；并警告索引成本高、它是研究演示而非官方支持产品。
- **五要素**：对象/关系＝自动抽取的实体与关系（**无固定业务 schema、自定义实体类型能力弱**）；规则/动作/权限＝**均不覆盖**。
- **Agent 消费**：作为“私有语料全局理解/问答”的检索层（global search 汇总社区摘要），不给 Agent 提供受控写动作。
- **可借鉴点**：**社区发现 + 层级摘要**对“跨文档全局问题”很有效，可作为对象/关系实例层（A-Box）的构建方法之一；但不要把它当操作型本体。
- **出处**：https://github.com/microsoft/graphrag ；文档 https://microsoft.github.io/graphrag/ ；论文 https://arxiv.org/pdf/2404.16130

### 4.2 Neo4j LLM Graph Builder　【开源 · Apache-2.0 · neo4j-labs（实验性）· 约 5.3k★】
- **是什么**：把 PDF/DOC/TXT/YouTube/网页等非结构化数据，用 LLM + LangChain 转成存入 Neo4j 的知识图谱；支持多 LLM（OpenAI/Gemini/Anthropic/Bedrock/Ollama 等）与多嵌入模型，带前端可视化与“Chat with Data”。
- **五要素**：
  - 对象/关系：抽取**节点、关系及其属性**；关键特性 **Schema Support——可用自定义 schema（节点与关系标签）或已有 schema 约束抽取**。
  - 检索/动作：多种 chat 模式——`vector / graph_vector / graph / fulltext / graph_vector_fulltext / entity_vector / global_vector`（图+向量+全文混合）。
  - 规则：靠自定义 schema 与图库约束；动作/权限：不覆盖（需自研）。
- **Agent 消费**：提供“与图谱对话”的检索接口与来源元数据；后端 FastAPI 可被 Agent 调用。
- **可借鉴点**：**“上传→schema 约束抽取→混合检索→带溯源回答”是可直接复用的 A-Box 流水线**；schema（节点/关系标签）作为可配置项，正好对接我们的本体 T-Box。
- **出处**：https://github.com/neo4j-labs/llm-graph-builder

### 4.3 W3C OWL / RDF / SHACL 与 pySHACL　【国际标准 + 开源校验器】
- **SHACL（Shapes Constraint Language，W3C 推荐标准）**：用“**shapes graph（形状图）**”校验“**data graph（数据图）**”是否满足条件；核心是 **NodeShape / PropertyShape**，针对 `targetClass` 等目标施加基数、数据类型、取值范围、必填、跨属性等约束，并产出**验证报告（conforms/违规明细）**；还支持 SHACL-SPARQL 高级约束、SHACL Rules（可派生/推理）。除校验外可用于 UI 生成、代码生成、数据集成。
- **OWL（Web Ontology Language）**：表达类层次、等价、不相交、属性特征（传递/对称/逆）、基数、推理等强公理（T-Box）；RDF 是三元组数据模型（A-Box）。
- **Agent 如何消费**：SHACL 可作为本体实例写入前的**“硬校验闸门”**（Agent 想创建/修改对象时，先过 shapes 校验，违规即拒绝并把错误回喂模型自纠）；OWL 推理可派生隐含关系。
- **可借鉴点**：
  1. 不必整体上 OWL 重推理，但**应引入 SHACL 风格的“形状约束 + 验证报告”思想**（字段级、可读错误、可阻断）。
  2. `pySHACL`（Apache-2.0，基于 rdflib，支持 RDFS/OWL2RL 预推理、SHACL Rules、CLI/HTTP/Python）是可直接用的开源引擎。
- **出处**：
  - SHACL 标准：https://www.w3.org/TR/shacl/ （本次直连 403 的是 OWL 页，SHACL 正文已成功抓取其定义段）
  - OWL2 概览（URL 真实，本次 403）：https://www.w3.org/TR/owl2-overview/
  - pySHACL：https://github.com/RDFLib/pySHACL
  - DTDL（JSON-LD 工业范式）：https://github.com/Azure/opendigitaltwins-dtdl

### 4.4 Graphiti（getzep）：面向 AI Agent 的时序知识图谱　【开源 · Apache-2.0 · 约 33.4k★】
- **是什么**：为 AI Agent 构建/查询**时序上下文图（temporal context graph）**。持续把用户交互、结构化与非结构化企业数据、外部信息增量并入可查询图，**无需全量重建**。
- **核心模型（四件，非常贴近“可演化本体”）**：
  - **Entities（节点）**：人/产品/政策/概念，summary 随时间演化；
  - **Facts/Relationships（边）**：三元组，带**有效期窗口（validity window）**——事实变更时**作废旧事实而非删除**，可查“现在为真/历史某时为真”（双时态）；
  - **Episodes（溯源/provenance）**：原始数据“真相流”，每条派生事实都可回溯；
  - **Custom Types（本体）**：用 **Pydantic 模型**预定义实体/边类型（prescribed），也允许从数据学习（learned）。
- **检索**：语义向量 + BM25 关键词 + 图遍历的**混合检索**，亚秒级、不依赖 LLM 摘要。
- **五要素**：对象/关系强（含时序与溯源）；规则靠 Pydantic 类型 + 失效逻辑；动作＝图的增改/检索（无业务动作编排）；权限＝**自研**（README 明确 ingestion/tenancy/access control 要使用方自建；其商业版 Zep 才提供治理）。要求 LLM 支持 **Structured Output**（OpenAI/Anthropic/Gemini）。
- **可借鉴点**：
  1. **给关系/事实加有效期（valid_from/valid_to）+ 溯源（source episode）+ “作废不删除”**，是企业里处理“合同条款变更、客户状态变化”的关键能力。
  2. **用 Pydantic 定义实体/边类型**，天然导出 JSON Schema、天然校验——是“轻量本体 + 结构化输出”的优雅结合。
- **出处**：https://github.com/getzep/graphiti ；文档 https://help.getzep.com/graphiti ；论文 https://arxiv.org/abs/2501.13956

---

## 5. 横向对比：五要素覆盖度与 Agent 消费方式

| 来源 | 类型 | 对象 | 关系 | 规则 | 动作 | 权限 | Agent 消费方式 | 绑定/成本 |
|---|---|---|---|---|---|---|---|---|
| **Palantir Foundry Ontology/AIP** | 商业官方 | ✅ Object Type | ✅ Link Type（双向/基数） | ✅ Rules+Functions+Submission Criteria | ✅ Action Type（自动成 tool） | ✅ Roles+Marking+行列级+读写授权 | Action/Function 自动成 tool，运行时授权，scenario 审批 | 厂商强绑定、商业 |
| **MS Purview Unified Catalog** | 商业官方 | ◑ 数据产品/CDE/术语 | ◑ 术语层级/关联 | ◑ 数据质量/处理策略 | ✗ | ✅ 三层 RBAC + Local Reader | 目录发现、术语驱动策略 | **治理能力退役中→Fabric** |
| **Azure Digital Twins DTDL** | 商业官方标准 | ✅ Interface/Property | ✅ Relationship（带属性/target） | ◑（语言弱、平台不强制） | ✗（Commands 不支持） | ◑ Azure IAM | JSON-LD 机器可读模型 + 事件 | Azure 绑定 |
| **Semantic Kernel** | 官方框架 | ◑（函数 DTO） | ✗ | ◑（函数内代码） | ✅ KernelFunction→JSON Schema | ◑（可在注入层做） | 自动 function calling | 微软生态 |
| **OpenAI Structured Outputs/Tools** | LLM 官方 | ◑ JSON Schema strict | ◑（引用字段） | ◑ schema 约束 | ✅ function tool | ✗（执行层自建） | strict JSON + tools | 通用、按量 |
| **Anthropic Tool use/MCP** | LLM 官方 | ◑ 工具 I/O | ✗ | ◑（防呆参数） | ✅ tool/MCP | ✗（执行层自建） | tool use 循环、ACI 打磨 | 通用、按量 |
| **Google EKG/Vertex** | 商业官方 | ✅（实体类型，本次未核验正文） | ✅（类型化关系） | ◑ | ◑ Vertex function | ✅ IAM（外层） | 图谱检索 + Vertex grounding | GCP 绑定 |
| **LangChain/langchain-neo4j** | 开源/社区 | ✅ 图节点 | ✅ 图关系 | ◑ 图库约束 | ◑ 只读 Cypher | ✗（高危，需自建） | GraphCypherQAChain | 自托管 |
| **LlamaIndex Property Graph** | 开源框架 | ✅ 节点标签 | ✅ 关系三元组 | ✅ **SchemaLLMExtractor strict** | ◑ Text2Cypher 读 | ✗ | Synonym/Vector/Text2Cypher/Template | 自托管 |
| **MS GraphRAG** | 开源（维护中） | ✅ 抽取实体 | ✅ 抽取关系+社区 | ✗ | ✗ | ✗ | global/local/DRIFT 检索 | 索引成本高 |
| **Neo4j LLM Graph Builder** | 开源（实验） | ✅ 节点 | ✅ 关系+属性 | ◑ 自定义 schema | ◑ 混合检索 chat | ✗ | 抽取→混合检索（带溯源） | 自托管 Neo4j |
| **OWL/RDF + SHACL/pySHACL** | 标准+开源 | ✅ Class | ✅ 属性/公理 | ✅✅ **形状约束+推理规则** | ✗ | ◑（可表达策略，执行需引擎） | 写入前硬校验、错误回喂自纠 | 学习曲线陡 |
| **Graphiti** | 开源 | ✅ Pydantic 类型 | ✅ 三元组+**有效期/溯源** | ◑ Pydantic+失效逻辑 | ◑ 图增改/检索 | ✗（需自建，Zep 商业版有） | 混合检索、双时态查询 | 自托管图库 |

图例：✅ 原生强支持　◑ 部分/需组合　✗ 不覆盖。

**一句话洞察**：商业平台里只有 Palantir 把“规则+动作+权限”做成一等公民；开源/LLM 阵营普遍把“对象+关系+抽取+检索”做得很好，却把“规则（除 SHACL/schema 约束外）、动作写回、权限”留给了你——这正是自研企业本体平台要补的三块。

---

## 6. 工程化落地：最小可行本体 Schema（MVBO，字段级 YAML/JSON）

设计原则（综合上述来源）：
1. **五段式**：`objects / relations / rules / actions / permissions`，再加 `interfaces`（多态）与 `domains`（治理域/授权边界）。
2. **Schema 即代码、可版本化**（学 Palantir SuperRepo / DTDL DTMI）；每个类型有全局唯一 `id` + `version`。
3. **一份 schema，多处编译**：→ strict JSON Schema（喂 LLM 结构化输出）、→ OpenAPI/MCP tool（动作）、→ SHACL/Pydantic 形状（写校验）、→ 图 DDL（节点/关系/约束）、→ 权限策略（PEP）。
4. **写操作必经闸门**：参数 schema 校验 → SHACL/Pydantic 业务约束 → 权限 PEP（RBAC+ABAC+行列级）→ （可选）scenario 暂存/人审 → 执行 → 记审计血缘。
5. **关系/事实可时序、可溯源**（学 Graphiti）；**权限默认拒绝、最小授权**（学 Palantir/Purview）。

### 6.1 YAML 字段级模板（含注释，可直接作为起点）

```yaml
# ============ 元信息 ============
ontology:
  id: urn:onto:acme:core            # 全局唯一（可仿 DTMI: dtmi:acme:core;1）
  version: 1.0.0
  domain: enterprise               # 所属治理域
  default_deny: true               # 权限默认拒绝
  owners: [data-governance@acme.com]

# ============ ① 治理域（授权/分区边界，学 Purview） ============
domains:
  - id: sales
    name: 销售域
    owner_roles: [domain_owner]
    reader_roles: [global_reader]   # 可用 local_reader 限制仅特定人可见（监管）
  - id: finance
    name: 财务域
    owner_roles: [domain_owner]
    reader_roles: [finance_reader]

# ============ ② 业务对象（Object Types） ============
object_types:
  - id: customer
    name: 客户
    domain: sales
    interface: [party]             # 实现的接口（多态）
    key: customer_id               # 主键
    properties:
      - { name: customer_id, type: string, required: true, unique: true }
      - { name: name,        type: string, required: true, pii: true }
      - { name: tier,        type: enum, values: [S,A,B,C], default: C }
      - { name: credit_limit, type: decimal, constraints: { min: 0 } }
      - { name: status,      type: enum, values: [active, frozen, closed] }
      - { name: created_at,  type: datetime }
    security:
      markings: [pii]              # 分类标记（学 Palantir marking，随数据传播）
      row_policy: "tenant_id = ctx.tenant_id"   # 行级 ABAC（多租户隔离）
      property_policies:                          # 列级
        - { property: credit_limit, allow_roles: [finance_reader, sales_owner] }

  - id: contract
    name: 合同
    domain: sales
    key: contract_id
    properties:
      - { name: contract_id, type: string, required: true, unique: true }
      - { name: customer_ref, type: ref:customer, required: true }  # 外键=一对多关系
      - { name: amount, type: decimal, constraints: { min: 0 } }
      - { name: payment_terms_days, type: integer, constraints: { min: 0, max: 365 } }
      - { name: state, type: enum, values: [draft, review, active, expired, terminated] }
      - { name: valid_from, type: date }
      - { name: valid_to,   type: date }
    security: { markings: [commercial_confidential] }

# ============ ③ 对象关系（Link Types，学 Palantir 双向/基数 + Graphiti 时序） ============
relation_types:
  - id: customer_has_contract
    name: 客户-拥有-合同
    from: { object: customer, role: customer, cardinality: one }     # 一侧
    to:   { object: contract, role: contracts, cardinality: many }    # 多侧
    # 一对多也可直接用 contract.customer_ref 外键表达（Palantir 同款做法）
    temporal: true                  # 关系带有效期（作废不删除）
    provenance: true               # 需溯源到来源（document/episode）
  - id: employee_reports_to
    name: 汇报关系（自反）
    from: { object: employee, role: manager, cardinality: one }
    to:   { object: employee, role: direct_reports, cardinality: many }

# ============ ④ 接口（Interfaces，多态：统一“形状 + 可挂动作”） ============
interfaces:
  - id: party
    required_properties: [name, status]
    allowed_actions: [freeze, activate]   # 约束“实现该接口的对象可挂哪些动作”

# ============ ⑤ 业务规则（Rules：约束/派生/状态机；落为 Pydantic/SHACL/函数） ============
rules:
  - id: contract_amount_positive
    target: contract
    kind: constraint                          # 写前硬校验（编译为 SHACL/Pydantic）
    expr: "amount >= 0"
    severity: violation                        # violation 阻断；warning 仅提示
    message: 合同金额不能为负
  - id: payment_terms_within_limit
    target: contract
    kind: constraint
    expr: "0 <= payment_terms_days <= 365"
  - id: contract_state_transition
    target: contract
    kind: state_machine
    property: state
    transitions:
      - { from: draft, to: review }
      - { from: review, to: active }
      - { from: active, to: expired }
      - { from: active, to: terminated }
  - id: customer_total_exposure
    target: customer
    kind: derived                             # 派生属性/函数（学 Palantir Function/derived）
    expr: "sum(contracts.active.amount)"
    implementation: function:calc_exposure    # 绑定确定性逻辑

# ============ ⑥ 操作动作（Action Types：参数+规则+副作用+权限；编译为 tool） ============
action_types:
  - id: submit_contract_for_review
    name: 提交合同评审
    on: contract
    parameters:
      - { name: contract_id, type: string, required: true, ref: contract.contract_id }
      - { name: reviewer,     type: string, required: true }
    rules:                                   # 该动作触发的本体变更（学 Palantir rules）
      - modify_object: contract
        set: { state: review }
      - require: contract_state_transition   # 必须满足状态机
    preconditions:                           # 提交条件（submission criteria，运行时求值）
      - "ctx.user in object.owners or has_role(ctx.user, sales_owner)"
    side_effects:
      - notify: { to: ["${reviewer}"], template: contract_review_requested }
    requires_human_approval: false
    expose_as_tool: true                     # 编译成 OpenAI function / MCP tool
    audit: true

  - id: activate_contract
    name: 生效合同
    on: contract
    parameters:
      - { name: contract_id, type: string, required: true }
    rules:
      - modify_object: { set: { state: active, valid_from: "ctx.now" } }
      - require: contract_state_transition
      - require: contract_amount_positive
    preconditions:
      - "has_role(ctx.user, contract_approver)"
    side_effects:
      - webhook: { url: "${secrets.ERP_WEBHOOK}", when: after_commit }  # 写回业务系统
    requires_human_approval: true            # 默认 AI 仅 staging，人审后闭环（学 Palantir scenario）
    stage_as_scenario: true
    expose_as_tool: true
    audit: true

# ============ ⑦ 安全权限（Permissions：RBAC + ABAC + 行列级 + 标记） ============
security:
  roles: [global_reader, domain_owner, sales_owner, contract_approver, finance_reader, local_reader, agent_service]
  agent_principals:                          # Agent 是独立主体，给独立、最小授权
    - id: contract_bot
      roles: [agent_service]
      allowed_actions: [submit_contract_for_review]   # 默认不允许 activate
      max_scope: { domain: sales }
      write_mode: stage_only                 # 只允许暂存，禁止自动闭环
  policies:
    - id: tenant_isolation
      effect: allow
      abac: "object.tenant_id == ctx.tenant_id"
    - id: pii_masking
      effect: mask
      when: "markings contains pii and not has_role(ctx.user, sales_owner)"
      properties: [name]
    - id: finance_only_fields
      effect: deny
      properties: [credit_limit]
      unless: "has_any_role(ctx.user, [finance_reader, sales_owner])"
  decision:                                  # PEP/PDP：每次读/写/工具调用动态求值
    enforce_points: [object_read, object_write, action_apply, tool_invoke]
    default: deny
  propagation: markings                      # 标记随派生/下游传播（学 Palantir CBAC）
```

### 6.2 一份动作如何“一键多编译”（运行链路）

```
action_types.submit_contract_for_review
   ├─(编译)→ strict JSON Schema  → 喂给 OpenAI/Anthropic/Vertex 结构化输出，保证参数合法
   ├─(编译)→ OpenAPI 3.1 / MCP tool → 供任意 Agent/Copilot 发现与调用（含 description/ACI）
   ├─(编译)→ 强类型 SDK（TS/Python）→ 学 OSDK/SuperRepo，编辑器内可见对象/动作
   └─(运行)→ [参数schema校验] → [rules/SHACL/Pydantic 业务约束]
            → [PEP 权限:RBAC+ABAC+行列级+marking]
            → (requires_human_approval? 先 scenario 暂存 → 人审)
            → 写对象/关系(带 valid_from/valid_to + provenance) → side_effects → 审计血缘
```

### 6.3 分阶段落地路线（最小可行 → 演进）
1. **MVP（2–4 周）**：YAML 五段式 schema；只做 `customer/contract` 等 2–3 个核心对象；动作编译为 MCP/function tool；权限先做 RBAC + 租户行级；所有写动作人审。
2. **增强**：加 SHACL/Pydantic 写校验与错误回喂自纠；关系加有效期/溯源（可引 Graphiti 思路）；接口多态；术语/标记驱动的列级脱敏。
3. **规模化**：Ontology-as-code 仓 + CI 校验（schema 变更过测试）+ 自动生成 SDK；A-Box 用 LlamaIndex SchemaLLMExtractor / Neo4j Builder 从文档受控抽取；全局问答接 GraphRAG 风格社区摘要；审计/决策血缘与 scenario 沙箱。
4. **避免的坑**：① 不要让 Text2Cypher 直连生产库（只读账号+模板+行数上限+结果再鉴权）；② 不要把权限寄托给模型自觉；③ 不要一开始就上完整 OWL 推理；④ 读时过滤≠写时/下游安全，敏感数据用标记传播；⑤ 静态 KG 满足不了“状态会变”的业务，关键事实要双时态。

---

## 7. 来源清单（按类别，含可访问性与性质标注）

### 官方（商业平台 / LLM 厂商 / 标准）
- Palantir Foundry Ontology：core-concepts https://www.palantir.com/docs/foundry/ontology/core-concepts/ ；why-ontology https://www.palantir.com/docs/foundry/ontology/why-ontology/ ；link-types https://www.palantir.com/docs/foundry/object-link-types/link-types-overview/ ；action rules https://www.palantir.com/docs/foundry/action-types/rules/ ；action permissions https://www.palantir.com/docs/foundry/action-types/permissions/ ；OSDK https://www.palantir.com/docs/foundry/ontology-sdk/overview/ ；AIP https://www.palantir.com/docs/foundry/aip/overview/ （均已成功抓取正文）
- Microsoft：Purview 治理域 https://learn.microsoft.com/en-us/purview/unified-catalog-governance-domains ；术语 https://learn.microsoft.com/en-us/purview/unified-catalog-glossary-terms-create-manage ；角色权限 https://learn.microsoft.com/en-us/purview/data-governance-roles-permissions ；Fabric domains https://learn.microsoft.com/en-us/fabric/governance/domains ；DTDL https://learn.microsoft.com/en-us/azure/digital-twins/concepts-models ；Semantic Kernel function calling https://learn.microsoft.com/en-us/semantic-kernel/concepts/ai-services/chat-completion/function-calling/ （均已抓取正文；含 Purview 治理退役提示）
- OpenAI（官网被拦截，用官方仓库取证）：https://github.com/openai/openai-openapi ；指南真实 URL https://developers.openai.com/api/docs/guides/structured-outputs
- Anthropic（文档站地区限制，用官方工程博客取证）：https://www.anthropic.com/engineering/building-effective-agents ；MCP https://modelcontextprotocol.io/
- Google（本次网络超时，URL 真实、正文未核验）：EKG https://cloud.google.com/enterprise-knowledge-graph/docs/overview ；KG Search https://developers.google.com/knowledge-graph ；Vertex https://cloud.google.com/vertex-ai/docs
- W3C：SHACL https://www.w3.org/TR/shacl/ （已抓取定义）；OWL2 https://www.w3.org/TR/owl2-overview/ （403，URL 真实）

### 社区 / 框架官方文档
- LangChain 新文档 https://docs.langchain.com/ ；Deep Agents RAG https://docs.langchain.com/oss/python/deepagents/rag
- LlamaIndex Property Graph https://developers.llamaindex.ai/python/framework/module_guides/indexing/lpg_index_guide/
- Neo4j × LangChain 集成 https://neo4j.com/docs/genai-ai-integrations/langchain/current/

### GitHub 开源
- microsoft/graphrag（MIT，~37k★，维护模式）https://github.com/microsoft/graphrag
- neo4j-labs/llm-graph-builder（Apache-2.0，实验性，~5.3k★）https://github.com/neo4j-labs/llm-graph-builder
- langchain-ai/langchain-neo4j（MIT）https://github.com/langchain-ai/langchain-neo4j
- RDFLib/pySHACL（Apache-2.0）https://github.com/RDFLib/pySHACL
- getzep/graphiti（Apache-2.0，~33.4k★）https://github.com/getzep/graphiti
- Azure/opendigitaltwins-dtdl https://github.com/Azure/opendigitaltwins-dtdl

> 网络与取证透明度：本次检索通道中内置 web_search/tavily 因本地代理 `127.0.0.1:7897` 拒绝连接而不可用，改用 web_fetch 直连与 curl 直连完成；Palantir/Microsoft/W3C/GitHub/Anthropic 工程博客/LlamaIndex/LangChain 均为**当场成功抓取正文**后引用；OpenAI 以其官方 OpenAPI 仓库取证；Google 与 OWL 页面因出口受限仅给真实 URL 并明确未核验，未据此下细节结论。
