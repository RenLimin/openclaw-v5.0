# DESIGN-DETAIL — business-ontology O4：自动提议（机器提议 → staging → 人确认）v1.0

- 状态：**待 Rex 评审**（设计先行，评审通过后才建设）
- 日期：2026-12-17
- 作者：Jerry 🦞
- 上游：`DESIGN-OUTLINE-business-ontology-v1.0.md` §O4；O1（9b0ecd3）注册层、O2（a20a453）对象化、O3（41e72c1）跨域 link
- 层级：L2（ai-knowledge-base 自动抽取/提议域）
- 方法基线：BUILD-RULES-asset-construction-v2.0（设计→评审→建设→验证）

---

> **实施结果（2026-12-17，已建成）**：R1-R4 经 Rex 确认后落地。
> - 新增 `ai_kb/ontology/auto_propose.py`：`link_mentions`（confirmed 对象词典实体链接，词界+最长匹配+别名）、`propose_links_from_text`（同窗口共现 → 类型组合反查唯一 active pair 才提议，零/歧义 skip）、`propose_objects_from_text`（编号正则提新对象）、`propose_from_doc`（逐 chunk 批处理，只读档案+只写 staging）。
> - 关系方向由注册 pair 自动定向（product→contract 共现也能正确定向为 contract→product references）。
> - CLI 新增 `autopropose links/objects`；提议后由现有 linkify/objectify confirm 人拍板。
> - 死代码 `knowledge_extractor.add_to_knowledge_graph` 仅 docstring 标 .. deprecated:: O4，不删不接线。
> - 测试：新增 13 用例，全量 **289 passed** 零回归；CLI 端到端（共现提议→幂等重扫→objects提议→人confirm落边）实测通过，真实 ai-fde 库未触碰。


---

## 1. 目标与边界

把"文档 → 业务对象/关系"的提议**自动化**，但**机器只提候选，人拍板**：

1. 从档案文本自动**识别已确认对象的提及**（对象链接 / entity linking）；
2. 在同一证据窗口内共现、且类型组合恰好命中 O1 注册 pair 的两个对象 → 自动提议一条 **link 候选**（pending）；
3. 文本中出现但尚未对象化的实体 → 自动提议 **object 候选**（pending，人工补全）；
4. 全部走 O2/O3 既有 staging 通道，**复用全部 fail-closed 校验，绝不自动落正式对象/边**。

**核心取向：确定性优先，LLM 可插拔。** 默认用"已确认对象词典 + 注册 pair 反查"做确定性提议——零外部依赖、可解释、可回归测试；LLM 仅作为可插拔的高召回后端（O4 内不默认启用）。

**O4 不做**：不自动 confirm（永远需要人）；不引入 stanza/LLM 为硬依赖；不修复也不接线死代码 `add_to_knowledge_graph`（仅标注弃用）；不做跨实例联邦抽取。

---

## 2. 现状实证（2026-12-17 读码）

- `knowledge_extractor.py`：
  - `extract_entities` = 正则 pattern + 词典精确匹配（**确定性、可靠**），输出带字符位置的 `ExtractedEntity`。
  - `extract_relations` = 同句共现即硬编码 `related_to`（粗，且 `related_to` **未在 O1 注册**，进不了 O3）。
  - `add_to_knowledge_graph` 是**死代码**：零调用，且调用 `kb.add_relation(confidence=...)` 与 `kb.get_or_create_entity(...)`——**这两个方法在 AIKB 上不存在**，真跑必崩。O4 不接线它（避免在坏地基上盖楼），仅加 Deprecation 说明。
- `graphrag.extract_entities_and_relations` 是 LLM placeholder，需外部注入 client，无落地。
- O2 `objectify.stage_candidate` / O3 `linkify.stage_link` 已是干净的提议入口，带完整 fail-closed 校验与 pending 保护。**O4 只是新增"自动生产者"喂这两个入口。**
- entity 表有 `name` + `aliases`(TEXT)，可作对象链接词典；doc_chunk 带 doc_id/text，doc_asset 带 entity_id。

---

## 3. 设计

### 3.1 新模块 `ai_kb/ontology/auto_propose.py`（纯函数 + 复用 staging）

**A. 对象链接（mention 检测）**

```
link_mentions(db, registry, *, domain_id, text, window=None)
  → 拉该域全部 confirmed 对象（name + 解析 aliases JSON）
  → 对 text 做大小写不敏感的边界匹配（\\b 词界；中文用直接包含 + 最长匹配）
  → 返回 [{object_type, object_key, name, start, end}]，去重、去重叠（长名优先）
```

**B. link 自动提议（核心价值）**

```
propose_links_from_text(db, registry, *, subject_domain_id, text,
                        source_doc_id, chunk_span, proposer="auto",
                        evidence_grade="C")
  mentions = link_mentions(...)                      # 同一证据窗口内的对象提及
  for (a, b) in mentions 两两组合（同窗口共现）:
      lt = registry.find_link_type_for_pair(a.type, b.type)   # 由 O1 注册表反查
      if lt 唯一且 active:
          evidence = {source, grade, evidence_doc_id=source_doc_id, chunk_span}
          linkify.stage_link(subject=a(domain,type,key), relation_type=lt.code,
                             object=b(domain,type,key), evidence=..., proposer="auto")
  → 返回 {staged:[candidate_id...], skipped:[原因...]}
```

关键设计：
- **关系类型不靠猜、不靠 LLM**——由"两端 object_type 组合"反查 O1 注册表。例：合同档案 chunk 里 `contract` 与 `product` 共现 → 命中唯一注册 pair `references(contract→product)`。方向由注册 pair 的 subject/object 决定。
- 一个类型组合若对应**零个或多个** link_type（歧义），不提议、记入 skipped（fail-closed：不确定不提议）。
- evidence 用 `source_doc_id + chunk_span`，天然满足 references 的 evidence_fields。
- stage_link 的端点 pair / evidence / 悬空对象校验**原样生效**；已 confirmed/已 pending 的 link 走幂等，不重复刷屏（同一证据多次扫描安全）。

**C. object 自动提议（辅助，低置信）**

```
propose_objects_from_text(db, registry, *, domain_id, object_type, text,
                          pattern=None, proposer="auto")
  → 用注册类型 + 可选正则，从文本抽"疑似新对象"（如 项目编号 P-\d{4}-\d+）
  → 仅当该 key 当前既无 confirmed entity 也无 pending 候选时才 stage
  → stage 为 pending、attrs 尽量预填，人工补全后 confirm
```
默认保守：只对在 schema 声明了可识别 identity 模式的类型启用，避免噪音（O4 首版可只实现机制 + project 编号一个示例 pattern）。

### 3.2 批处理入口

```
propose_from_doc(db, registry, *, doc_id, subject_domain_id,
                 propose_object=False) -> 汇总报告
  → 取该 doc 的 chunk，逐 chunk 调 propose_links_from_text（chunk_span=chunk_index）
  → 汇总 staged / skipped / duplicate 计数
```
**只读档案 + 只写 staging 表**；不碰正式 entity/kb_relation。

### 3.3 CLI

新增 `autopropose` 命令组：
- `autopropose links --db-path --doc-id --subject-domain` → 扫描档案提议 link；
- `autopropose objects --db-path --domain --type --doc-id [--pattern]` → 提议对象；
- 输出 JSON 报告（staged/skipped/duplicate）。提议后仍由现有 `linkify confirm` / `objectify confirm` 人工拍板。

### 3.4 LLM 后端（可插拔，O4 默认不开）

定义 `ProposerBackend` 协议（`propose(text, registered_objects) -> [raw proposition]`）；
确定性实现为默认 `DictionaryPairBackend`；预留 `LLMBackend` 注入位，但 O4 不提供具体 LLM 接入、不设为依赖。LLM 产出同样必须过 stage_link/stage_candidate 的 fail-closed，**无任何旁路**。

---

## 4. 兼容性

- 只**新增** auto_propose 模块 + CLI 组 + 测试；不改 O1/O2/O3 已落库语义、不改检索默认行为。
- 不改 ingestion 主流程（不自动触发提议，避免每次入库刷候选）；提议是独立显式命令。
- 死代码 `add_to_knowledge_graph` 仅在 docstring 标注 `.. deprecated::`，不删（避免影响潜在外部引用）、不接线。

---

## 5. 验收标准

1. link 提议：合同档案 chunk 内 contract+product 共现 → 自动产生 1 条 **pending** references 候选，evidence 含 doc_id/chunk_span；**不产生 kb_relation 边**（须人 confirm）。
2. fail-closed：类型组合无注册 pair（如 product+product 共现）→ 不提议、记 skipped；歧义（多 link_type）→ 不提议。
3. 幂等：同一 doc 重复扫描，不产生重复候选（staging 唯一约束 + 已确认保护）。
4. 悬空/未确认对象不会成为提议端点（词典只含 confirmed 对象）。
5. object 提议：命中编号模式且库中不存在 → pending；已存在/已有候选 → 不重复。
6. 提议出的候选能用现有 linkify/objectify confirm 正常落库（端到端串通）。
7. 新增单测覆盖上述；既有 276 测试零回归；真实 ai-fde 库不触碰。

---

## 6. 风险与对策

| 风险 | 对策 |
|---|---|
| 共现≠真有关系，机器误报 | 只入 pending，人确认；grade 默认 C（低）；skipped/报告透明 |
| 自动提议刷爆候选队列 | 幂等去重 + 显式命令触发（非入库即扫）+ 仅唯一 pair 才提议 |
| 类型组合歧义乱挂关系 | 零或多个 link_type 都不提议，fail-closed |
| 词典匹配误命中（子串/重名） | 词界匹配 + 最长匹配优先 + 跨域按 (domain,code) 解析 |
| LLM 幻觉 | LLM 默认关闭；任何产出仍过同一 fail-closed，无旁路 |

---

## 7. Out of scope

- 自动 confirm（永不）；真实 LLM/stanza 接入；跨实例抽取；ingestion 自动触发；死代码修复（仅标弃用）。

---

## 8. 评审拍板点

- **R1**：O4 取向 = **确定性提议优先**（已确认对象词典 + O1 注册 pair 反查），LLM 仅留可插拔注入位、默认不启用。认可？
- **R2**：机器只产 **pending 候选**，绝不自动落正式对象/边，人用现有 confirm 拍板。认可？
- **R3**：关系类型由"两端类型组合"反查注册表，**零或歧义都不提议**（fail-closed），不靠共现瞎定 related_to。认可？
- **R4**：提议是**独立显式 CLI/批处理命令**，不挂 ingestion 自动触发（防刷候选）；死代码 add_to_knowledge_graph 只标弃用不接线。认可？
