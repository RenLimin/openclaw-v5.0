# DESIGN-DETAIL — business-ontology O4.5：身份适配层（接真实权威库的前置地基）v1.0

- 状态：**待 Rex 评审**（动 O1 身份契约，评审通过后才建设）
- 日期：2026-12-17
- 作者：Jerry 🦞
- 上游：O1（9b0ecd3）注册层 / O2（a20a453）对象化 / O3（41e72c1）link / O4（f276f90）自动提议
- 层级：L2（ai-knowledge-base 身份契约）；首个受益域 L4 product-kb
- 方法基线：BUILD-RULES-asset-construction-v2.0（设计→评审→建设→验证）

---

> **实施结果（2026-12-17，已建成；R1-R4 经 Rex 批准方向 A 后落地）**
> - **migration v18**：`db.init_entity_scoped_identity()` 表重建（保 id、复合键冲突预检、事务回滚、幂等），entity 唯一约束收窄为 `UNIQUE(domain_id, entity_type, code)`；全新库 DDL 直接是复合唯一。
> - **状态映射**：ObjectType 增 `status_map`（解析期校验目标态合法），registry 增 `normalize_status`（命中/原标准态/fail-closed）；product/sku 的真实中文枚举已注册，原值存 `evidence.source_status`。
> - **查询口径**：objectify/linkify/auto_propose 的实体解析统一到 `(domain_id, entity_type, code)`，修复同域 product/sku 共码 fetchone 误判。
> - **适配器**：`ontology/adapters/product_kb_source.py`，源 mode=ro + 前后行数自检；两阶段（对象候选→人确认→link 候选）；派生键 `cat-{line}-{id}` / `product-{id}` + identity_derived 隔离。CLI `adapt product-kb --phase objects|links|both --dry-run`。
> - **真实 pilot（只读真实 product_kb.db，写临时实例）**：632 对象（8 线+37 类+202 品+385 SKU）全部入 staging，零 unmapped/零 skip；46 identity_derived（9 无码产品+37 分类）；确认后产 817 link 候选（belongs_to 624 / categorized_in 193）；状态分布 140 active/10 controlled/40 reported/9 retired/3 third_party 与源一致；源库 sha256 前后不变；真实 product_kb.db、ai-fde.db 零修改。
> - 测试：新增 7 用例，全量 **296 passed** 零回归。


---

## 1. 为什么需要 O4.5（真实数据 spike，2026-12-17 只读实测）

把 O1-O4 接到真实产品库（202 产品 / 385 SKU / 37 分类 / 8 产品线）立刻暴露 4 个合成测试看不见的硬阻断：

| # | 真实事实 | 撞的契约 | 后果 |
|---|---|---|---|
| 1 | **193/385 SKU 的 `sku_code` = 所属产品 `product.code`**（产品与其默认 SKU 共码） | L2 `entity.code` 表级**全局** UNIQUE（db.py:69），O2 却按 `(domain_id,code)` 查 | SKU 导入与 product 唯一约束冲突，385 SKU 进不来 |
| 2 | **9 产品无 code**，9 产品缺 line/category | O1 `identity_keys:[code]` 必填 | 身份孤儿，无法对象化 |
| 3 | **37 分类无 code 列 + 9 组重名**（"增值服务"等跨产品线同名） | 名字不能当全局 key | 同名分类被错误合并 |
| 4 | 产品 status 是中文业务态 `正常销售/受控销售/报备销售/文档归档/第三方产品/服务` | O1 注册 `[active,draft,retired]`，O2 `validate_instance_status` fail-closed | **202 产品全部被拒** |

**根因**：O1 身份模型假设"全局唯一 code + 标准英文枚举"，归纳自干净的合成/PDL 数据；真实权威库用的是**类型作用域内的来源键 + 本地中文业务枚举**。属契约不匹配，不是 bug，**不能改权威数据迁就本体**。

---

## 2. 目标与边界

**目标**：让本体在**零改动 L4 权威数据**的前提下接入真实域。

1. **复合/命名空间身份**：对象唯一身份 = `(domain_id, entity_type, source_key)`；不同类型允许同码（SKU 与 product 共码合法）。
2. **本地枚举→本体标准态映射**：权威库中文状态在 L2 侧可审计映射到标准态，原值保留可溯。
3. **缺身份对象不硬灌**：无 code 的行走**确定性派生键 + 隔离标记/隔离区报告**，fail-closed，不静默合并。
4. **权威源适配器只产 staging 候选**：复用 O2/O3，人确认后才落正式对象/边（与 O4 同一铁律）。

**边界（O4.5 不做）**：不回填/不改 L4 任何值；不做自动 confirm；不接合同域（活库/备份均 0 行，无数据）；不做跨实例联邦；不引入 LLM。

---

## 3. 设计

### 3.1 身份契约：全局 code → 类型作用域复合键（migration v18）

- `entity` 表唯一约束从 `code TEXT UNIQUE`（表级全局）收窄为：
  `UNIQUE(domain_id, entity_type, code)`。
- `code` 列语义改为**类型作用域内的来源键**（保留列名，避免大面积改动）；跨域/跨类型不再互斥。
- **表重建迁移（保 id）**：entity 是 `CREATE TABLE IF NOT EXISTS`，旧库不会因改 DDL 自动变更，故 v18 用标准 12 步重建：
  1. 迁移前**冲突预检**：若现库已存在违反新键模型之外、或迁移无法消解的重复，**中止并报错**（不赌）；
  2. 开事务、建 `entity_new`（新约束）、按列 `INSERT SELECT`（**保留原 id**，kb_relation/doc_asset 等按 id 引用不受影响）、校验行数一致、drop 旧表、rename、重建索引；
  3. 失败整体回滚。
- 同步把 O2 `_find_entity_by_code` / 写键路径、O3 link 端点解析、O4 词典全部统一到 `(domain_id, entity_type, code)` 口径（O2/O3/O4 内部本就携带 type，改动面可控）。
- 幂等：`get_current_migration_version() < 18` 才执行；登记 `kb_migration`。

> 现实 ai-fde 实例本体对象为空（migrations 空），重建零数据风险；但迁移仍按"可能有数据"严格写。

### 3.2 状态枚举映射（schema 扩展，向后兼容）

`ontology_schema.yaml` 的 ObjectType 增加可选 `status_map`（本地枚举→标准态）：

```yaml
- code: product
  statuses: [active, draft, retired, controlled, reported, third_party]
  status_map:                 # 权威库本地值 → 本体标准态
    正常销售: active
    受控销售: controlled
    报备销售: reported
    文档归档: retired
    第三方产品/服务: third_party
  retain_source_status: true  # 原值写入 attrs._source_status 可溯
```

- registry 解析 `status_map`；新增 `normalize_status(type_code, raw) -> canonical`：命中映射返回标准态；raw 本身是标准态则原样；都不命中→`RegistryError`（fail-closed）。
- O2 stage/confirm：写入前 `normalize_status`，`entity.status` 存标准态，原始值存 `attrs._source_status`。
- 为容纳真实中文态，product 的标准态集合**扩到**含 controlled/reported/third_party（不强行压成 active/retired，保留业务语义）。
- 无 `status_map` 的类型行为完全不变（向后兼容；project/contract 等不受影响）。

### 3.3 缺身份对象：确定性派生键 + 隔离，不静默合并

- **分类（无 code、有重名）**：派生键 `cat-{line_code}-{source_id}`（来源 id 保证跨产品线同名不合并），display_name 仍用中文名。
- **9 个无 code 产品**：派生键 `product-{source_id}`，并打 `identity_derived=true` 标记；这类对象进 staging 时**单列隔离区报告**（unidentified），默认仍需人确认，提示"权威库缺码，建议回源补码"。
- 派生键策略写死在适配器、确定性可复算；**绝不**用 name 当 key（重名即合并事故）。

### 3.4 权威源适配器 `ai_kb/ontology/adapters/product_kb_source.py`

只读 L4，产 O2/O3 staging 候选（不直接写 entity/kb_relation）：

```
ProductKBSource(read_only_path)
  .load_objects()  → product_line / product_category / product / sku
  to_candidates():
     - 键：line/category/product/sku 各自类型作用域键（3.1/3.3）
     - 状态：normalize_status（3.2）
     - 经 objectify.stage_candidate 入 pending（人确认）
  to_link_candidates():
     - sku      ─belongs_to→ product
     - product  ─belongs_to→ product_line
     - product  ─categorized_in→ product_category
     - category ─belongs_to→ product_line
     经 linkify.stage_link 入 pending（人确认）
  report(): {staged, identity_derived, skipped, status_unmapped}
```

- 源库以 `mode=ro` 打开，物理只读。
- 跨实例：适配器从外部 L4 db **读**，候选写入当前 ai-kb 实例；对象 `authoritative_source` 指针回指 L4 表与来源 id（权威仍在 L4）。
- 幂等：重复适配不产生重复候选（O2/O3 唯一约束 + confirmed 保护）。

### 3.5 CLI

- `kb adapt product-kb --source-db <L4 path> --db-path <实例>` → 跑适配器，输出 JSON 报告（staged / identity_derived 隔离清单 / status_unmapped / skipped）。
- 适配后仍由现有 objectify/linkify confirm 人拍板；提供 `--dry-run` 只出报告不写 staging。

---

## 4. 验收标准

1. 迁移 v18：在含"SKU 与 product 共码"的样本库上，entity 重建成功且 **id 不变**、行数一致、kb_relation 引用不断；新约束允许同 `(domain,type)` 外跨类型同码。
2. 全量 202 产品 / 385 SKU / 37 分类 / 8 产品线能进 staging：385 SKU 不再与 product 撞唯一约束。
3. 中文状态全部映射成功（无 status_unmapped）；`entity.status` 为标准态，`attrs._source_status` 留原值。
4. 9 个重名分类按 `(line,id)` 各自成对象、不合并；9 个无 code 产品进 identity_derived 隔离报告。
5. 适配只写 staging、**不写** entity/kb_relation；人 confirm 后才落库；重复适配幂等。
6. 适配全程 L4 源库 `mode=ro`，校验源库 mtime/行数前后不变。
7. 新单测覆盖迁移/映射/派生键/适配器；既有 289 测试零回归；真实 product_kb.db 与 ai-fde.db 零修改。

---

## 5. 风险与对策

| 风险 | 对策 |
|---|---|
| 改 entity 唯一约束影响存量 | v18 表重建保 id + 冲突预检 + 事务回滚；现实例无本体对象，风险低但按有数据严格写 |
| 状态映射错挂业务语义 | 映射表在 schema 显式声明、可评审；原值 `_source_status` 留存，可回溯纠正 |
| 派生键不稳定/冲突 | 键含来源表 id，确定性可复算；identity_derived 单独隔离，不与正式码对象混淆 |
| 跨实例读到脏快照 | 源 mode=ro + 前后 mtime/行数自检；权威指针回指 L4 |
| 适配刷爆候选 | 幂等去重 + dry-run + 默认人确认 |

---

## 6. Out of scope

回填 L4 缺码/统一枚举（属数据治理，只在报告里建议）；自动 confirm；合同/收入域适配；跨实例联邦写入；LLM。

---

## 7. 评审拍板点

- **R1**：entity 身份从「全局唯一 code」改为「`UNIQUE(domain_id, entity_type, code)`」，经 **v18 表重建迁移（保 id、冲突预检、事务回滚）**。认可？
- **R2**：状态用 schema `status_map` 做「权威本地枚举→本体标准态」映射，原值存 `attrs._source_status`；product 标准态扩到含 controlled/reported/third_party（保留业务语义，不强压 active/retired）。认可？
- **R3**：无 code 对象用「来源 id 确定性派生键」+ identity_derived 隔离报告，**不用 name 当 key**、不静默合并。认可？
- **R4**：新增 product-kb 适配器**只读 L4、只产 staging 候选**，人 confirm 后落库；提供 `--dry-run`。认可？
