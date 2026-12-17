# DESIGN-DETAIL — business-ontology O2：对象化管线（档案→候选→确认→对象）v1.0

- 状态：**待 Rex 评审**（设计先行，评审通过后才建设）
- 日期：2026-12-17
- 作者：Jerry 🦞
- 上游：`DESIGN-OUTLINE-business-ontology-v1.0.md` §O2；`DESIGN-DETAIL-business-ontology-O1-v1.0.md`（已建成 9b0ecd3）
- 层级：L2（ai-knowledge-base ingest 域）
- 方法基线：BUILD-RULES-asset-construction-v2.0（设计→评审→建设→验证）

---

> **实施结果（2026-12-17，已建成）**：R1-R4 经 Rex 确认后落地。
> - schema 追加 `project` 对象类型（7 object types）；新增 `obj_candidate` staging 表（独立 `init_object_candidate_tables()`，migration v16，并入 `init_ontology_tables()` bootstrap，幂等链 v8→v16）。
> - 新增 `ai_kb/ontology/objectify.py`（stage/confirm/reject/list，stage+confirm 双跑 O1 fail-closed 校验）；CLI 新增 `objectify` 命令组。
> - 工程收敛：档案溯源落 `entity.metadata.ontology`（source_doc_id+evidence），业务对象间 kb_relation 边归 O3（避免 document/doc_asset 口径混淆）。
> - 测试：新增 14 用例，全量 **261 passed** 零回归；CLI 端到端 stage→confirm/reject 实测通过，真实 ai-fde 库未触碰。


---

## 1. 目标与边界

把 L2 从"只切块检索档案"升级为"能沉淀业务对象"：**从已入库文档/结构化源抽取候选对象 → 人工确认 → 带 evidence 写入 kb_relation/entity**。

O2 首域：**Project**（借在途 PDL 的领域模型）。O2 之后 Project 对象进入本体，为 O3 跨域 link 打底。

**O2 不做**：不改 O1 注册层；不启用 LLM 自动抽取（O4）；不批量跨域 link（O3）；不推广 Action（O5）。

---

## 2. 现状实证（2026-12-17 读码）

- `ingest_single_file()`（ingestion.py）只建 `entity_type="document"`，**从不**调用 knowledge_extractor → 对象化断点在此。
- `knowledge_extractor.py` 是死代码，且 `add_to_knowledge_graph()` 调的 `get_or_create_entity`/`add_relation(confidence=)` **与 db.py 实际签名不符**（db.py 无 confidence 参数、无 get_or_create_entity），已腐烂，不能复用。
- `kb_relation` 写入口只有 `graphrag.add_relation()`（**无 fail-closed 校验**）。
- migration 最高 v15，`init_ontology_tables()` 幂等引导可复用。
- PDL 的 `Project`/`CustomerEntity`/`Contract`/`PerformanceObligation` 模型**自带 evidence**（grade/source/observed_at/note），与"带溯源落对象"天然契合。

---

## 3. 设计

### 3.1 新增 staging 表（migration v16，幂等）

```sql
CREATE TABLE IF NOT EXISTS obj_candidate (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain_id INTEGER NOT NULL,
    object_type TEXT NOT NULL,          -- 须为已注册类型
    object_key TEXT NOT NULL,           -- identity_key 值（如 project_no）
    display_name TEXT NOT NULL,
    attrs_json TEXT,                    -- 候选属性（须 ⊆ 注册 properties）
    evidence_json TEXT NOT NULL,        -- source/grade/observed_at/note/chunk span
    source_doc_id INTEGER,              -- 溯源 doc_asset
    status TEXT NOT NULL DEFAULT 'pending',  -- pending/confirmed/rejected
    proposer TEXT,                      -- 候选提出者（agent id）
    created_at DATETIME NOT NULL,
    confirmed_at DATETIME,
    confirmed_by TEXT,
    UNIQUE(domain_id, object_type, object_key)
);
```

### 3.2 对象化管线（新增 `ai_kb/ontology/objectify.py`）

```
stage_candidate(db, registry, domain_id, object_type, object_key,
                display_name, attrs, evidence, source_doc_id, proposer)
    → 校验：ObjectRegistry.require_object_type(object_type)   # fail-closed
            ObjectRegistry.validate_entity_attrs(object_type, attrs)
    → 写 obj_candidate (status=pending)；重复 key 幂等更新

confirm_candidate(db, registry, domain_id, candidate_id, confirmed_by)
    → 校验 candidate 存在且 pending
    → 校验 attrs/type（重跑，防 schema 漂移）
    → 幂等写正式对象：
        entity 行（entity_type=object_type, code=object_key, status=active）
        entity_attr 行（每个属性）
        kb_relation：subject=source entity(doc_asset) --documents--> object
                       metadata 含 evidence_json + chunk span（溯源）
    → candidate.status='confirmed' + confirmed_by/at

reject_candidate(candidate_id, by, reason)  → status='rejected'
list_candidates(domain_id, status)          → 管理/确认队列
```

**关键设计**：
- **不启用自动抽取**——O2 的候选来源是**显式结构化源**（PDL 台账导入等），由调用方 stage_candidate 提出，人确认后落正式对象。LLM 抽取留 O4。
- 确认写正式对象时**重跑校验**（防 schema 变更导致脏写）。
- evidence 必带：`source_doc_id`（文档溯源）+ `evidence_json`（grade/source/observed_at/chunk span），落 kb_relation.metadata。
- 复用 O1 registry 的 fail-closed 校验；**graphrag.add_relation 的裸写不用于对象化路径**。

### 3.3 接线点

- 新增 `cli/objectify.py` 子命令：`objectify stage/confirm/reject/list`（对 ai-fde 实例操作）。
- **不侵入** `ingest_single_file`（保持档案管线稳定）；对象化是独立显式通道。
- PDL 导入器（L3）→ 调用 stage_candidate → 人确认 → 对象入本体。

### 3.4 首域 Project 试点

- 对象类型 `project` 需先**追加注册**到 O1 schema（domain=project, authoritative_source=pdl, identity_keys=[project_no], properties=[name, ptype, status, year]）。
- 用 PDL 的 `Project` dataclass 作为结构化源，stage 一批真实项目 → 确认 → 验证落库。

---

## 4. 兼容性

- **不动** db.py 既有表/ingest/graphrag/extractor；新增 obj_candidate 表 + objectify 模块 + CLI 子命令。
- O1 registry/schema 不变（仅 YAML 追加 project 类型）。
- ai-fde 实例：新增表由 init_db 幂等引导，存量数据不动。

---

## 5. 验收标准

1. `obj_candidate` 表经 migration v16 创建；既有库零破坏。
2. stage 未注册类型 → 被 ObjectRegistry 拒绝（fail-closed 实测）。
3. stage 合法候选 → pending；confirm → entity+attrs+kb_relation 落库，metadata 含 evidence；
   `entity_type='project'` 可被 `is_registered_object_type('project')` 校验通过。
4. 重复 key 幂等；reject 不落正式对象；confirm 后不能重复 confirm。
5. 新增单测覆盖上述；既有 236 测试零回归。
6. CLI 全流程：stage→list→confirm→（查询验证）可跑通。

---

## 6. 风险与对策

| 风险 | 对策 |
|---|---|
| schema 漂移（注册层改后旧候选失效） | confirm 时重跑校验，失败转 rejected 并留因 |
| 与 PDL 在途线耦合（其代码未入库） | objectify 只依赖 PDL 的 dataclass 形状（已读码），不依赖其模块导入 |
| 对象化与档案双写 | 对象只存指针+attrs 快照，evidence 指向 doc_asset；不复制档案全文 |
| 确认队列无人处理 | CLI list + 后续 skill 化，O2 阶段人工确认 |

---

## 7. Out of scope（后续阶段）

- O3 跨域 link 批量落库 + 图增强检索（use_graph）
- O4 LLM 候选抽取（knowledge_extractor 重写接线）
- O5 Action 推广
- 均需另行 DESIGN-DETAIL 评审。

---

## 8. 评审拍板点

- **R1**：确认 O2 范围（staging 对象化 + 首域 Project，不启 LLM 抽取）？
- **R2**：对象化做成**独立显式通道**（CLI/Python API），不侵入 ingest_single_file——认可？
- **R3**：Project 类型追加注册到 O1 schema（domain=project, src=pdl, identity_keys=[project_no]）——认可？
- **R4**：候选来源先用**结构化 PDL 导入**（人确认），不接自动抽取——认可？
