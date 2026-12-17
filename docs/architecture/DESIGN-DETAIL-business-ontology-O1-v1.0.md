# DESIGN-DETAIL — business-ontology O1：对象模型注册（Object/Link Type Registry）v1.0

- 状态：**待 Rex 评审**（本文档只设计，不写代码；评审通过后才建设）
- 日期：2026-12-17
- 作者：Jerry 🦞
- 上游：`DESIGN-OUTLINE-business-ontology-v1.0.md`（已获 Rex "按建议推进"）；`ADR-202612-039`（D1 引擎与内容分离）
- 层级：L2（ai-knowledge-base 引擎域）
- 方法基线：BUILD-RULES-asset-construction-v2.0（FDE：设计→评审→建设→验证，禁止跳过设计直接写码）

---

## 1. 目标（O1 边界）

在 L2 `ai-knowledge-base` 增加**受控的对象模型注册层**（Object Type / Link Type Registry），
让"业务对象长什么样、可以连什么边、写什么动作"有**唯一的、fail-closed 的 schema 权威源**。

O1 **不做**：不改 ingest 管线、不接抽取器、不动既有表数据、不引入新服务。
O1 产出：schema 文件 + 校验器 + 注册命令 + 将现有 Product/Contract 两域**反向登记**为基线实例。

---

## 2. 现状实证（2026-12-17 读码确认）

### 2.1 数据模型现状

`ai_kb/db.py` 已有通用对象承载表（无需改表结构）：
- `entity`：`entity_type`（自由文本）、`family`、`name`、`code`(UNIQUE)、`status`、`metadata`(JSON)
- `entity_attr`：通用键值对（attr_key/attr_value/attr_type）
- `kb_relation`：`subject_type/subject_id/relation_type/object_type/object_id`（**两端类型都是自由文本**）
- `doc_asset` / `doc_chunk`：文档溯源
- `ont_identity` / `ont_proposal` / `ont_action_type` / `ont_marking` 等治理表已建

**缺口**：`entity_type`/`relation_type` 无受控枚举——任何调用方可以写任意字符串，
没有"类型必须先注册"的强制。这正是本体"名词表受控"与"放任生长"的分水岭。

### 2.2 在役实例现状

ai-kb 在役实例（`ai-fde`，路径待查）实测：collection=0、entity_attr=0、kb_relation=0；
15 个 entity 全为 `entity_type="document"`（标题 slug）。即**目前没有任何业务对象入图**，
注册层落地不会与存量冲突。

### 2.3 治理零件现状

- `ai_kb/ontology/proposal.py` `ProposalService`：propose→validate→review→preflight→commit，
  人审令牌才 commit（合同域已验证）。
- `ai_kb/ontology/actions.py` `ActionRegistry`：action_type/function/writeback_steps 注册 + 校验。
- `ai_kb/ontology/identity.py` / `markings.py`：Identity Token / ABAC markings。

O1 的对象注册**与** ActionRegistry **并列但更基础**：Action 是对对象实例的写动作，
对象类型注册是"这个类型存在"的先决声明。二者互补，不重复。

---

## 3. 设计

### 3.1 新增模块（L2 `ai-knowledge-base/ai_kb/ontology/`）

```
ontology/
  schema.py         # ObjectType/LinkType 数据模型 + YAML 加载 + 校验（纯函数，零副作用）
  registry.py       # Registry：注册/查询/枚举/反注册(deprecate)；fail-closed 校验
  cli.py            # ontology-schema 子命令（注册/校验/列表/导出）
  tests/
    test_schema.py
    test_registry.py
```

### 3.2 受控类型文件（schema 唯一事实源）

位置：`L2-infra/components/ai-knowledge-base/ontology_schema.yaml`

```yaml
version: 1
object_types:
  - code: product
    description: 产品（权威在 L4 product-kb）
    authoritative_layer: L4
    authoritative_source: product-kb:product
    properties:            # 允许的 entity_attr 键（fail-closed：未列出的键禁止写）
      - sku
      - price
      - product_line
      - category
      - status
    identity_keys: [code]  # 幂等：同一 code 视为同一对象
    statuses: [active, retired, draft]
  - code: contract
    description: 合同（权威在 L4 bdms cr_contracts）
    authoritative_layer: L4
    authoritative_source: bdms:cr_contracts
    properties:
      - contract_no
      - amount
      - status
      - counterparty
    identity_keys: [code]
    statuses: [active, expired, terminated, draft]
link_types:
  - code: references
    description: 合同引用产品（标的）
    subject_types: [contract]
    object_types: [product]
    cardinality: many-to-many
    metadata_fields: [evidence_doc_id, chunk_span]   # 溯源必填字段
  - code: categorized_in
    description: 产品归属产品线
    subject_types: [product]
    object_types: [product_line]   # product_line 将作为 object_type 注册（来自 product-kb）
    cardinality: many-to-one
```

> 设计要点：**权威在 L4，L2 只存指针与 link**（贯彻 ADR-039 D1 引擎与内容分离）。
> object_type 的 `authoritative_source` 是 L4 库表引用，L2 不复制业务字段真值，
> 属性值通过 identity_keys 与 L4 对账（复用 corpus_overlap 探针思路，防止第二份业务库）。

### 3.3 Registry 行为契约

| 方法 | 行为 | fail-closed 语义 |
|---|---|---|
| `register_object_type(ot)` | YAML 校验通过后登记；重复 code 拒绝 | code 非空/唯一；properties 键合法 |
| `register_link_type(lt)` | 校验两端类型已注册 | subject/object types 必须已注册 |
| `is_valid_entity_type(code)` | 查询 | 未注册类型 → False（写入前必须调用） |
| `validate_entity_attrs(type_code, attrs)` | 校验属性键 ⊆ 注册 properties | 未列键 → 拒绝 |
| `validate_relation(subject_type, rel, object_type)` | 校验 link 两端 + relation_type | 未注册 link 或类型不匹配 → 拒绝 |
| `deprecate_type(code)` | 标记 retired，不再接受新写入，存量只读 | — |

**写路径强制**：O1 提供校验器，**接入点（强制调用）在 O2 的 ingest 对象化阶段实现**；
O1 本身只保证"注册层存在且被 CLI/测试覆盖"，不擅自改动 ingest（守 O1 边界）。

### 3.4 反向登记基线（存量域先行）

O1 交付时用 CLI 将现有域登记为基线：
- `product` / `product_line` / `category`（来源 product-kb，实体类型已在用）
- `contract`（来源 bdms cr_contracts）
- 首批 link：`references`（contract→product）、`categorized_in`（product→product_line/category）

反向登记**只写 registry 的 schema 文件 + 校验通过证明**，不写 ai-kb 实例库——
实例库的 entity/kb_relation 数据由 O2 以后的对象化流程负责。

### 3.5 CLI

```
ai_kb ontology-schema validate                 # 校验 schema 文件自洽（类型互引、幂等键、枚举）
ai_kb ontology-schema register --file schema.yaml   # 登记（幂等，重复 code 报错）
ai_kb ontology-schema list [--type object|link]     # 列出已注册类型
ai_kb ontology-schema export --format yaml|json     # 导出当前注册表（供审计）
```

---

## 4. 兼容性与影响面

- **不动** `db.py` 表结构（entity/kb_relation 已够用，只加约束不迁移）。
- **不动** `ingestion.py` / `knowledge_extractor.py` / `graphrag.py`（O2 才接线）。
- **不动** product-kb / bdms / 合同域既有代码。
- registry 与 `ActionRegistry`（actions.py）**互不覆盖**：前者管"名词"（对象/链接类型），
  后者管"动词"（写动作）；O1 不注册 Action，Action 推广是 O5。

---

## 5. 验收标准（评审通过后按此验证）

1. `ontology_schema.yaml` 通过 `validate`：类型互引无悬空、identity_keys 合法、properties 枚举合法。
2. `registry` 单元测试覆盖：注册/重复拒绝/未注册类型校验失败/属性越界拒绝/link 两端类型不匹配拒绝/反注册。
3. 基线登记完成：product/product_line/category/contract 4 类型 + references/categorized_in 2 link，
   `list` 输出与 schema 文件一致。
4. 既有测试全绿（ai-knowledge-base `pytest` 不回归）。
5. **未引入任何新依赖、新服务、新表**；纯 stdlib（yaml 解析用已有 PyYAML 或内置）。

---

## 6. 风险与对策

| 风险 | 对策 |
|---|---|
| 类型枚举过早冻结，后续域（project/customer）需要扩 | schema 设计成**增量追加**：新域登记走同样 CLI，无需改代码 |
| YAML 手写易漂移 | `validate` 为 CI 门禁（O1 建设时接入 pre-commit step） |
| 与合同域既有 ontology 动作表耦合误伤 | registry 只读 `ont_action_type` 做对照，不写 |
| 权威对账缺失造成 L2 第二份业务库 | identity_keys + authoritative_source 字段强制声明来源，O3 前不做跨库同步 |

---

## 7. Out of scope（O2 及以后）

- O2：ingest 对象化阶段（staging 候选 → 人工确认 → 带 evidence 落 kb_relation）+ Project 单域试点
- O3：跨域 link 批量落库 + 图增强检索对业务域开启（use_graph）
- O4：knowledge_extractor 接线为候选生成器
- O5：Action 推广（Proposal Gate 到 Project/Obligation 写动作）
- 以上均另出 DESIGN-DETAIL 并经评审，不并入本 O1。

---

## 8. 评审拍板点

- **R1**：确认 O1 只做注册层（不改 ingest/抽取/图检索），范围如上 §1/§7？
- **R2**：schema 文件位置 `L2-infra/components/ai-knowledge-base/ontology_schema.yaml`，是否认可？
- **R3**：基线反向登记对象含 `product_line`/`category`（作为对象类型）是否合适？
  还是基线只含 product/contract 两个纯业务对象，产品线/分类留到 O3？
- **R4**：registry 的强制校验接入点确认放在 O2（不在 O1 改 ingest）——认可否？

---

## 9. 实施结果（2026-12-17，O1 已建成，待 Rex 验收）

按 Rex「全部按推荐方案执行，先看第一版」落地，**未改任何表结构/ingest/抽取器**，纯新增：

| 文件 | 说明 |
|---|---|
| `ontology_schema.yaml` | 唯一事实源：6 object types（product_line/product_category/product/sku/contract/doc_asset）+ 3 link types（belongs_to/categorized_in/references）；belongs_to 用显式 pairs 承载多态端点 |
| `ai_kb/ontology/object_schema.py` | 纯数据模型 + YAML 加载/自洽校验（ObjectType/LinkType/OntologySchema） |
| `ai_kb/ontology/object_registry.py` | fail-closed 写入门禁（ObjectRegistry）；派生 IdentityService 白名单 |
| `ai_kb/ontology/__init__.py` | 导出（纯新增 21 行，0 删除） |
| `cli/main.py` | `ontology-schema validate/list/whitelist/export` 子命令（纯新增 79 行） |
| `tests/test_ontology_object_schema.py` | 19 用例，覆盖注册/重复/越界/端点不匹配/溯源必填/retired 阻断/CWA |

**实测**：
- `pytest tests/test_ontology_object_schema.py` → **19 passed**
- 全量 `pytest tests`（非 integration）→ **236 passed**，既有 ontology/CLI 套件零回归
- fail-closed 端到端演示：未注册 `customer`、越界属性、端点接反、缺溯源、非法状态全部被拒；合法合同→产品引用放行
- **关键联动验证**：注册表派生的白名单注入既有 `IdentityService` 后，注册 `contract` 身份成功、注册未注册的 `customer` 被封闭世界（CWA）拦截——O1 不是孤立零件，已驱动既有身份治理

**与既有零件的关系（建设中核实）**：`identity.py` 已有内存注入式扁平白名单 `is_operational_object_type`，
但无 properties/link/权威源/持久事实源，且全仓库无任何装配点。O1 的 YAML 注册表成为其**持久权威上游**，
通过 `operational_whitelist()` 派生喂给它，未重复造轮子。

**下一步（O2，需另行评审 DESIGN-DETAIL）**：把 ObjectRegistry 接进 ingest 对象化阶段，
staging 候选→人工确认→带 evidence 落 kb_relation，首域 Project（借在途 PDL）。
