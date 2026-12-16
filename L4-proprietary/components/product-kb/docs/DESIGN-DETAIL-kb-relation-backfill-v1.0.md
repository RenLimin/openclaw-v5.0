# DESIGN-DETAIL：kb_relation 派生关系回填（kb-relation-backfill v1.0）

日期：2026-12-16
组件：PKB-001 product-kb
提交：`cd00a2c`（db.py +28 行）
性质：**追认式设计**——回填代码先于本文档落地。本文档补齐根因、方案、红线与验收口径，保审计链；不改写历史，仅以 v1.0 定格已交付实现。

## 1. 现状与根因

知识库织网治理（2026-12-16，docs/knowledge-base 孤岛 227→0）核查 product-kb 时发现：

`kb_relation` 表（GraphRAG 实体—关系图的承载表，schema 见 db.py `init_db`）**建表后从未填充——0 行**。

而表结构早在库中存在，字段为 `(subject_type, subject_id, relation_type, object_type, object_id, metadata, created_at)`。

根因是**关系数据只隐式存在于各表外键列，从未物化成图边**：

| 真实关系 | 隐式来源（外键列） | kb_relation 是否物化 |
|---|---|---|
| doc_asset → product | `doc_asset.product_id` | ❌ |
| sku → product | `sku.product_id` | ❌ |
| product → product_category | `product.category_id` | ❌ |
| product → product_line | `product.line_id` | ❌ |
| product_category → product_line | `product_category.line_id` | ❌ |
| product_category → parent category | `product_category.parent_id` | ❌ |

对照 L2 `ai-knowledge-base/instances/bangcle-products`，其 kb_relation 已有 entity→doc_asset 边；
product-kb 作为 L4 专有业务库，本应提供「产品线—类目—产品—SKU—文档资产」五层可遍历图，
实际为空 → GraphRAG 的多跳关系查询（某产品线下所有产品的白皮书、某文档所属产品定价）退化为多次手拼 JOIN。

**第二类根因（可持续性）**：即使一次性回填，DB 是 gitignored 本地产物，重建即丢。
若回填只存在于一次性脚本，等于再造一个「写好但从不接线」的哑资产（AGENTS.md 定时任务红线同类根因）。
因此回填必须固化进初始化路径。

## 2. 方案

### 2.1 五类派生边物化

新增 `ProductKBDB.backfill_relations()`（db.py:160），从外键列**全量派生** kb_relation：

| subject | relation_type | object | 来源 SQL |
|---|---|---|---|
| doc_asset | `belongs_to` | product | `SELECT id, product_id FROM doc_asset` |
| sku | `belongs_to` | product | `SELECT id, product_id FROM sku` |
| product | `categorized_in` | product_category | `SELECT id, category_id FROM product` |
| product | `belongs_to` | product_line | `SELECT id, line_id FROM product` |
| product_category | `belongs_to` | product_line | `SELECT id, line_id FROM product_category` |
| product_category | `parent_of` | product_category | `SELECT id, parent_id FROM product_category WHERE parent_id IS NOT NULL` |

约定：
- relation_type 用小写蛇形动词短语，方向统一为「子 → 父 / 成员 → 容器」。
- `parent_id` 当前无任何非空行（类目是单层），该类边为 0，但逻辑保留以兼容未来多级类目。
- `subject_id`/`object_id` 任一为 NULL 的行过滤掉，不产生悬空边。

### 2.2 幂等重建（DELETE + INSERT）

`backfill_relations` 采用 `DELETE FROM kb_relation` 后 `executemany` 全量重灌，而非增量 upsert：

- kb_relation 是**纯派生数据**，唯一事实源是各表外键列；全量重建保证「外键改了/产品删了」后旧边不残留；
- 无手工写入的关系会被误删（该表当前无其他写入方）；
- 可任意重复调用，行数与图结构收敛确定。

### 2.3 固化进初始化路径（关键）

`init_db()` 末尾（FTS 建表、commit 之后）调用 `self.backfill_relations()`（db.py:157）。

→ **任何重建/新建 DB 的路径都会自动回填**，不依赖人工记得跑脚本，消除「哑资产」根因。
回填只读外键、只写 kb_relation，对建表幂等性无副作用；空库执行得到 0 行（正常）。

## 3. 影响面与红线

- **不改任何外键列、不改 product/sku/doc_asset/category/line 表结构与数据**——只新增对 kb_relation 的写。
- **不触碰价格表导入（importer）与合同匹配（contract.py）**：定价红线逻辑零影响。
- kb_relation 当前无其他写入方；若未来引入手工/抽取的关系边，全量 DELETE 策略需改为「只重建派生边」（建议届时加 `metadata.kind='derived'` 标记后按 kind 删除），本文档记录此扩展约束。
- DB 文件 gitignored，运行时数据变更不产生 git diff；**入库的是 db.py 回填逻辑（SSOT）**，重建可复现 1869 条边。
- 同 cursor 迭代查询 + 插入会互相干扰（首次实现因此只写入 5 条）：实现必须先 `fetchall()` 物化列表，再 `executemany`，禁止边迭代边插入。

## 4. 验收标准

1. `pytest tests/` 全绿（实现时 30 passed）；
2. 真实库回填 1869 条边，分布：doc_asset→product 1052、sku→product 385、
   product→line 202、product→category 193、category→line 37、parent_of 0；
3. doc_asset 1052/1052 100% 有 belongs_to product 边，无未链资产、无悬空 object；
4. 幂等：连续两次 `backfill_relations()` 行数恒为 1869，不重复累积；
5. 可持续：对空库执行 `init_db()` 后 kb_relation 表已建且回填逻辑已运行（0 行，无报错）；
6. GraphRAG 可遍历：能查出「产品 163 的文档资产」「产品线下产品数」「SKU→产品定价」多跳链路。

> 验证证据见 `VERIFICATION-kb-relation-backfill-v1.0.md`。
