# DESIGN-OUTLINE — 业务本体沉淀（business-ontology v1.0）：从可检索档案到可操作对象

- 状态：**待 Rex 评审**（本文档只对账与提议，不动任何内容/代码文件）
- 日期：2026-12-17
- 作者：Jerry 🦞
- 层级：L2（knowledge 引擎域）× L3/L4（业务域）
- 上游：[ADR-202612-039](./adr/ADR-202612-039-knowledge-system-reconciliation.md)（知识体系分层与引擎边界）
- 方法基线：BUILD-RULES-asset-construction-v2.0（FDE：先对账→设计→评审→建设→验证）

---

## 1. 目标与一句话结论

Rex 的最终目标：**通过对 AI 知识库的深度使用，以本体论方法沉淀业务能力**——
让系统不仅能"检索到文档"，还能"认识业务对象、理解它们的关系、并在授权下对它们采取动作"。

一句话结论：**档案检索（RAG）已成品；业务本体的零件齐备但只在产品、合同两个域手工组装过。
缺的不是引擎，是「对象模型注册 + 跨域 link + ingest 对象化 + 动作门禁复用」四件事的统一编排。**
建议按 Palantir Ontology 范式做增量收敛，不重写引擎、不引入 Neo4j 等重型栈。

---

## 2. 本体能力对账（实测，2026-12-17）

本体论三要素：**对象（Object/类型化属性）→ 关系（Link/类型化边）→ 动作（Action/受治理写）**。

### 2.1 各层实测

| 资产 | 对象 | 类型化关系 | 受治理动作 | 实测水位 |
|---|---|---|---|---|
| L4 product-kb | ✅ product_line 8 / category 37 / product 202 / sku 385；含 status/type/version | ✅ kb_relation 1869 条（belongs_to/categorized_in，5 种固定类型） | ❌ 只读 + OA 拉取 | **最强领域本体**；另有 product_identity/product_alias 身份治理 |
| L4 合同域（bangcle-contract + bdms cr_*） | ✅ cr_contracts/clauses/templates/clause_library/relations | ✅ cr_contract_relations | ✅ **唯一有 Action 的域**：ontology_bridge 真写回 OA，走 Proposal Gate 两阶段提交（human 令牌才 commit）+ Saga | 最接近 Palantir Action 范式 |
| L4 交付域（bdms pm_* / as_*） | ⚠️ pm_projects / pm_delivery_reports / as_warranty_contracts 是数据表 | ❌ 无类型化边 | ⚠️ 有业务操作，未接 Action 门禁 | "有对象表、无本体" |
| L4 收入（revenue.db） | ⚠️ budget_exec/weekly_signing 等纯数据表 | ❌ | ❌ | 数据仓库 |
| L3 PDL/CDI（在途/在役） | ⚠️ project-delivery-ledger、customer-delivery-intelligence（cdi.db）各自建表 | ❌ 跨域 link | ❌ | 客户/项目两类对象正在补，但仍是孤岛 |
| **L2 ai-kb 通用引擎** | ⚠️ 有 entity/collection/entity_attr 通用表 | ⚠️ 有 kb_relation 泛化表（subject_type/id, relation_type, object_type/id） | ⚠️ 有 ai_kb/ontology/（proposal/actions/identity/markings/decision）治理管线 | **空转**：在役 ai-fde 实例 collection=0、entity_attr=0、kb_relation=0；15 个 entity 全部 entity_type=document（标题 slug），无业务对象 |

### 2.2 引擎零件的真实接线状态（读码确认）

- `ingestion.py`：ingest 时只建一个 `entity_type="document"` 的实体挂接文档块；
  **从不调用** knowledge_extractor，不产出业务实体/关系。
- `knowledge_extractor.py`：有规则 + stanza NLP 双路实体/关系抽取（ExtractedEntity/ExtractedRelation/add_to_knowledge_graph），
  **全仓库无任何调用方**（死代码，能力未接线）。
- `graphrag.py`：GraphRAG 类有 add_relation/expand_related_entities/graph_enhanced_search，
  被 api.py 挂载，查询参数 `use_graph` 默认 **False**；因 kb_relation 为空，开启也无图可走。
- `ai_kb/ontology/`：是**写动作治理框架**（Proposal/Action/Identity Token/Markings ABAC/Decision/Saga），
  目前只有合同域（L4 ontology_bridge）消费；它不含业务对象 schema，是"动词与门禁"，不是"名词表"。

**结论**：引擎同时具备「实体关系 schema」「抽取器」「图检索」「动作门禁」四套零件，
但 ingest 管线只接通了"文档切块→FTS/向量"，对象化与图谱化整条链路断点在 ingestion。

### 2.3 与 ADR-202612-039 的关系（不冲突，是下一阶段）

ADR-039 刚把 RAG 语料定性为"可检索档案"（非知识、不做 Markdown↔RAG 双向同步）。
本提案不推翻它，而是补上档案→知识之间缺失的那一层：

```
外部原始材料（docx/合同/OA）
   │  ingest（现状：只切块检索）
   ▼
可检索档案（RAG substrate）  ← ADR-039 已定性，保持
   │  对象化抽取 + 人工确认（本提案新增）
   ▼
业务对象与关系（Ontology：客户/项目/产品/合同/义务 + typed link）
   │  受治理 Action（复用 proposal gate）
   ▼
可操作的业务能力（问答可溯源到对象、写动作可审计）
```

档案仍是档案；本体是**在档案之上经抽取+确认沉淀出的、可被 agent 安全操作的业务模型**。

---

## 3. 业界范式（三路，2026-12 查证）

### 3.1 Palantir Foundry Ontology（官方文档，对象范式权威）

- 三要素：**Object types**（属性/标题类型/状态/可见性）、**Link types**（对象间类型化边）、
  **Action types**（参数/规则/副作用/权限/一致性/审计/可撤销）；另有 Interfaces（跨对象类型抽象）。
- 治理：Ontology 走**分支 + proposal review**（改本体要评审），写动作有 read/write 授权、
  两阶段/一致性保证、action log、undo——与我们 proposal gate 的 human-commit 同构。
- AI 侧：semantic search / **Ontology Augmented Generation**——LLM 生成绑定到对象与链接，而非裸文本。
- 启示：**本体是被治理的软件制品（schema 受控变更），不是自动抽取后放任生长的图。**

### 3.2 开源 LLM→图谱（GitHub 现状）

- **Microsoft GraphRAG**：README 明示自 2024.07 后前沿模型能力变化，项目** largely maintenance mode**，
  不再加新功能；且官方警告索引昂贵、需 prompt tuning。→ 不宜作为新栈基座。
- **LightRAG（HKUDS，活跃）**：LLM 自动抽实体关系入 KV/向量/图存储，支持 Neo4j/PG/MongoDB、
  角色分离 LLM（EXTRACT/QUERY/…）、reranker、文档删除后 KG 重生成、RAGAS 评估、citation。
  → 自动抽取工程范式可借鉴，但其"自动生长的图"缺业务 schema 约束，**不能直接当成本体**。
- 共识：LLM 自动抽取解决"召回上下文"，**业务本体仍需受控 schema + 人工确认**，两者分层。

### 3.3 对本系统的结论

不引入 Neo4j/新服务（YAGNI，SQLite 泛化表 + FTS 已够当前规模）；
不接 maintenance 的 GraphRAG；自动抽取只作为**候选生成器**，产出进 proposal 队列由人确认，
对象 schema 走注册制——即"LightRAG 式抽取 + Palantir 式治理"，且复用我们已有的 proposal gate。

---

## 4. 目标架构（增量，复用四套现成零件）

### 4.1 分层

```
L4 业务域（权威事实）         产品 / 合同 / 客户·项目·交付 / 收入
   │  各自权威表不动；注册为对象类型，声明跨域 link
   ▼
L3 对象模型注册（新增，纯逻辑）  object_types / link_types / action_types 清单（YAML 受控）
   │  schema 唯一事实源；校验 link 两端类型；变更走评审
   ▼
L2 引擎（复用，接线补断点）
   ├─ ingestion 增加"对象化"可选阶段：extractor 出候选 → 不入正式图，先进 staging
   ├─ entity/entity_attr/kb_relation 承载已确认对象（按注册的 object_type 约束）
   ├─ graphrag：confirmed 对象参与图增强检索（use_graph 对业务域开启）
   └─ ontology/(proposal/identity/markings)：对象写动作复用既有门禁，不新造
```

### 4.2 关键设计原则

1. **权威在 L4，引擎不复制权威表**（吸取 ADR-039 双写教训）：
   L2 只存「对象指针 + 溯源（source doc/chunk）+ link」，字段真值回源 L4 库；
   L2 本体是**索引与关系层**，不是第二份业务库。跨库对账用已建的 corpus_overlap 探针思路防双写。
2. **schema 注册制**：object_type/link_type 必须先在 L3 注册才能写，未注册类型 fail-closed。
3. **抽取≠确认**：LLM 抽取结果落 `staging_*`，经人（或规则高置信）确认才进正式表；
   每次确认保留 evidence（doc_asset_id/chunk span），可溯源、可撤销。
4. **动作复用合同域已验证的 Proposal Gate**：agent 只能 propose，commit 由 human 令牌；
   不重新发明写治理。
5. **按域渐进**：一次只把一个域对象化，不搞大爆炸式全局本体。

### 4.3 第一批对象类型（建议，供评审）

- 跨域骨干：**Customer（客户）、Project（项目）、Product（产品，已存在）、Contract（合同，已存在）**
- 第一批高价值 link：
  `Contract --references--> Product`（合同标的，部分已在 kb_match）、
  `Project --belongs_to--> Customer`、
  `Contract --governs--> Project`、
  `Project --delivers--> Product/Service`、
  `Project --has--> Obligation`（义务/维保到期，接 bangcle-obligation-summary）。
- 这些正好把在途的 PDL（项目台账）、CPR（客户登记）、CDI（客户交付情报）、
  产品库、合同库串成一张图，而不是第五个孤岛。

---

## 5. 分阶段建议（每阶段独立可验收，评审通过后才建设）

| 阶段 | 内容 | 风险 | 价值 |
|---|---|---|---|
| **O1 对象模型注册（L3）** | object_type/link_type YAML schema + 校验器 + registry；先把 Product/Contract 两个已存在域反向登记 | 低（纯声明 + 校验） | 本体有受控"名词表"，是后续一切的地基 |
| **O2 单域对象化试点** | 选一个域（建议 Project，借 PDL 在途）打通：ingestion 对象化阶段 + staging + 人工确认 + evidence 落 kb_relation；不开自动抽取，先手工/规则 | 中 | 跑通"档案→对象→可溯源"全链路样板 |
| **O3 跨域 link** | Contract↔Product、Project↔Customer 等骨干 link 落库 + 图增强检索对该域开启（use_graph） | 中 | 问答能跨对象推理（这客户买了什么、哪些义务快到期） |
| **O4 LLM 抽取候选化** | 把 knowledge_extractor 接线为"候选生成器"（staging，不直接入图）；可借 LightRAG 思路，不引新栈 | 中高（抽取质量/成本） | 降低对象化人力；确认门禁保证不污染本体 |
| **O5 Action 推广** | 把合同域 Proposal Gate 模式推广到 Project/Obligation 的写动作 | 高（外向写） | 从"能问答"到"能在授权下办事" |

每个 O 阶段都先出 DESIGN-DETAIL + 验收标准再写代码；O4/O5 另行专项评审。

---

## 6. 验收标准（本 OUTLINE 通过后的总体判据，细节随各阶段 DETAIL）

1. 对象/关系 schema 在 L3 有唯一注册源，未注册类型写入 fail-closed。
2. 至少一个域跑通「档案→staging 候选→人工确认→带 evidence 的对象/关系→图增强问答」全链路。
3. 业务对象问答答案可下钻到源文档 chunk（强引用，复用现有来源引用机制）。
4. L2 不产生权威表双写（探针类对账覆盖对象指针层）。
5. 任何对象写动作都经 Proposal Gate（agent 不可自行 commit），有 action log、可撤销。

---

## 7. Out of scope（本期不做）

- 不引入 Neo4j/图数据库/新常驻服务（SQLite 规模足够，后续按量再议）。
- 不接 Microsoft GraphRAG（maintenance）或整体移植 LightRAG。
- 不做收入域对象化（O1-O3 不含 revenue.db）。
- 不让 LLM 抽取结果直接写正式本体（永远过确认）。
- 不改 ADR-039 对 RAG 档案的定性。

---

## 8. 拍板点（请 Rex 逐条裁决）

- **Q1 范式**：确认采用「Palantir 式受控对象本体 + LLM 仅做候选抽取」，而非自动生长的知识图谱？
- **Q2 基座**：确认复用 ai-kb 现成 entity/kb_relation + proposal gate，不引 Neo4j/新栈？
- **Q3 起点**：O1 先做对象模型注册（纯地基），还是直接 O1+O2（含 Project 单域试点）？
- **Q4 试点域**：首域选 **Project（借 PDL 在途，推荐）** 还是 Customer（借 CDI/CPR）？
- **Q5 执行**：本 OUTLINE 通过后，是否即出 O1（或 O1+O2）的 DESIGN-DETAIL？
