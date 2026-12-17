# DESIGN-DETAIL — business-ontology O3：跨域类型化 Link 落库 + 图增强检索 v1.0

- 状态：**待 Rex 评审**（设计先行，评审通过后才建设）
- 日期：2026-12-17
- 作者：Jerry 🦞
- 上游：`DESIGN-OUTLINE-business-ontology-v1.0.md` §O3；O1（9b0ecd3）注册层、O2（a20a453）对象化
- 层级：L2（ai-knowledge-base graph/检索域）
- 方法基线：BUILD-RULES-asset-construction-v2.0（设计→评审→建设→验证）

---

> **实施结果（2026-12-17，已建成）**：R1-R4 经 Rex 确认后落地。
> - db: 新增 `link_candidate` 表（独立 `init_link_candidate_tables()`，migration v17，并入 `init_ontology_tables()` bootstrap，幂等链 v8→v17）。
> - 新增 `ai_kb/ontology/linkify.py`（stage/confirm/reject/list，stage+confirm 双跑 O1 fail-closed 校验：端点 pair/evidence_fields/端点必须是 O2 confirmed 正式对象；写入层按 (subject_id,relation_type,object_id) 幂等去重）。
> - graphrag 新增 `graph_enhanced_search_cross_domain`（扩展实体 id 集合按 doc_asset.entity_id 取 chunk，绕开单 domain 过滤，权限/expired 语义保持）；api.query 加 `cross_domain` 默认 False 开关（默认行为不变）。
> - CLI 新增 `linkify` 命令组；query 命令加 `--use-graph/--start-entity/--cross-domain`。
> - 测试：新增 15 用例，全量 **276 passed** 零回归；CLI 端到端（两域对象→link stage/confirm→跨域检索对比）实测通过，真实 ai-fde 库未触碰。


---

## 1. 目标与边界

把 O2 沉淀的孤立对象**连成类型化的网**，并让这张网真正改善检索：

1. 带门禁、人确认的 **link 写入**（复用 O1 注册的 link_types + 端点 pairs + evidence_fields）；
2. 写入**幂等去重**（kb_relation 现状无任何唯一约束）；
3. 修复**跨域图检索**：contract→product 等跨域 link 扩展后，对端档案能被检出。

首条试点 link：`references`（contract→product，带 evidence_doc_id + chunk_span）。

**O3 不做**：LLM 自动抽 link（O4）；Action 推广（O5）；不改 O1/O2 已落库语义。

---

## 2. 现状实证（2026-12-17 读码）

- `kb_relation` 表**无唯一约束、无索引**（db.py:132）→ 裸 `graphrag.add_relation()` 重复调用会产生重复边。O3 写入层必须应用层去重。
- `GraphRAG` 已有：`get_relations` / `expand_related_entities`（**双向 BFS**，不区分 domain）/ `graph_enhanced_search`。
- **断点**：`graph_enhanced_search` 用 `expand_related_entities` 拿到的实体 id 集合本身跨域，但随后用 `HybridSearch(kb, domain_id)` 检 chunk，**chunk 检索被单一 domain_id 过滤** → 跨域对端（如 product）的档案永远检不出来。跨域 link 落库也白落。
- `api.py query(use_graph=True, start_entity=...)` 已暴露图检索，但 service 构造时绑定单 domain_code。
- O1 `ObjectRegistry.validate_relation()` 已能校验端点 pair 合法性，`validate_relation_metadata()` 已能强制 evidence_fields（references 必填 evidence_doc_id/chunk_span）。O3 直接复用，不重造。

---

## 3. 设计

### 3.1 link 候选暂存（migration v17，独立 init，幂等）

新增 `link_candidate` 表（与 obj_candidate 同范式、同家族，入 init_ontology_tables bootstrap）：

```sql
CREATE TABLE IF NOT EXISTS link_candidate (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  subject_domain_id INTEGER NOT NULL,
  subject_type TEXT NOT NULL,
  subject_key TEXT NOT NULL,        -- 主体对象 code
  relation_type TEXT NOT NULL,
  object_domain_id INTEGER NOT NULL,
  object_type TEXT NOT NULL,
  object_key TEXT NOT NULL,         -- 客体对象 code
  evidence_json TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',  -- pending/confirmed/rejected
  proposer TEXT,
  created_at DATETIME NOT NULL,
  confirmed_at DATETIME, confirmed_by TEXT, reject_reason TEXT,
  UNIQUE(subject_domain_id, subject_type, subject_key,
         relation_type, object_domain_id, object_type, object_key)
);
```

### 3.2 linkify 管线（新增 `ai_kb/ontology/linkify.py`）

```
stage_link(db, registry, *, subject=(domain,type,key), relation_type,
           object=(domain,type,key), evidence, proposer)
  → registry.validate_relation(subject_type, relation_type, object_type)  # 端点 pair fail-closed
  → registry.validate_relation_metadata(relation_type, evidence)          # references 必填溯源
  → 两端对象必须已是 confirmed 正式 entity（按 (domain_id, code) 解析），否则拒（不得连悬空对象）
  → upsert link_candidate(pending)；confirmed 的 link 受保护

confirm_link(db, registry, *, candidate_id, confirmed_by)
  → 重跑上述全部校验（防 schema/对象漂移）
  → 解析两端 entity id
  → 应用层幂等去重：若 (subject_id, relation_type, object_id) 已存在 → 复用，不重复插
  → graphrag.add_relation(..., metadata=json{evidence, confirmed_by, candidate_id})
  → candidate.status=confirmed

reject_link / list_links  ：同 O2 范式
```

**关键**：
- 不绕过 O1 注册层——非法端点 pair、缺溯源、连未确认对象，全拒。
- 去重在写入层做（表无唯一约束），用 `(subject_id,relation_type,object_id)` 精确匹配。
- link 可跨 domain（subject_domain_id 与 object_domain_id 允许不同），这是与 O2 对象的本质区别。

### 3.3 跨域图检索修复（产生查询价值的关键）

新增"跨域子图检索"，不动既有单域行为：

- `GraphRAG.expand_related_entities` 已跨域，保留。
- 新增 `graph_enhanced_search_cross_domain(...)`：扩展得到实体 id 集合后，**按实体各自的 domain 分组取 chunk**（新增一个不绑定单 domain、按 entity_id IN(...) 取 doc_chunk 的查询），而非用单 domain HybridSearch 过滤。
- 权限过滤仍生效（permissions 字段）；expired 默认仍排除。
- `api.query` 增加 `cross_domain=False` 开关，默认 False（行为不变）；True 时走跨域路径。**向后兼容，不改变现有调用**。

### 3.4 CLI

新增 `linkify stage/list/confirm/reject` 子命令组；query 命令加 `--cross-domain` 旗标。

### 3.5 试点验收路径（合成数据，临时库）

1. O2 通道确认两个对象：contract `C-001`（contract 域）+ product `P-001`（product 域）；
2. stage_link references，验证：错误端点 pair 拒、缺 chunk_span 拒、连悬空对象拒；
3. confirm → kb_relation 落 1 条；重复 confirm/重复 stage 不产生第二条边；
4. 给 product 挂一份档案 chunk，`query(use_graph=True, start_entity='C-001', cross_domain=True)`
   能检出 product 的档案；`cross_domain=False` 检不出（证明跨域修复有效且默认不破坏旧行为）。

---

## 4. 兼容性

- 只**新增** link_candidate 表 / linkify 模块 / CLI 组 / 一个跨域检索方法 + 一个默认关闭的开关。
- 不改 kb_relation schema、不改 O1/O2 已落库语义、不改默认检索行为。
- migration v17 走独立 init + bootstrap，幂等链 v8→v17。

---

## 5. 验收标准

1. migration v17 幂等；二次 bootstrap 无重复登记；既有库零破坏。
2. 非法端点 pair / 缺 evidence_fields / 端点对象未确认 → stage 或 confirm 被拒（实测）。
3. confirm 合法 link → kb_relation 恰好 1 条，metadata 含 evidence；重复操作幂等不增边。
4. reject 不落边；confirmed link 不可被重新 stage 覆盖。
5. 跨域检索：`cross_domain=True` 检出对端域档案，`False` 检不出；权限/expired 语义保持。
6. 新增单测覆盖上述；既有 261 测试零回归。

---

## 6. 风险与对策

| 风险 | 对策 |
|---|---|
| 跨域检索放宽 domain 过滤 → 越权读到他域档案 | 跨域路径仍逐条过 permissions 过滤；默认关闭，显式开启 |
| kb_relation 无约束致重复边 | 写入层 (subject_id,rel,object_id) 精确去重 + 单测断言计数 |
| 连到悬空/已删对象 | confirm 前强制两端为 confirmed entity，解析失败即拒 |
| 跨域实体 code 在不同 domain 撞码 | 解析用 (domain_id, code) 复合，绝不用全局 code 猜 |

---

## 7. Out of scope

- O4 LLM 自动抽 link（重写 knowledge_extractor 并接 staging）；O5 Action。
- 真实 L4 contract/product 双向同步（仍只存指针，权威在 L4）。

---

## 8. 评审拍板点

- **R1**：O3 范围 = 带门禁 link 写入（staging/人确认/幂等去重）+ 跨域图检索修复，首条 references。认可？
- **R2**：新增独立 `link_candidate` 表（不与 obj_candidate 混用），migration v17。认可？
- **R3**：跨域检索用新增方法 + `cross_domain` 默认关闭开关，**不改默认行为**。认可？
- **R4**：link 端点必须已是 O2 confirmed 正式对象，禁止连悬空对象。认可？
