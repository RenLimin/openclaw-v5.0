# knowledge-base — 交叉引用网治理 详细设计 (DESIGN-DETAIL: xref-weaving v1.0)

> 组件：knowledge-base (L2)
> 版本：v1.0（追认式：代码/内容先于本文档落地）
> 日期：2026-12-16
> 关联提交：`e8f2d1f`（P0 补 ID）、`828a989`（P1 织网）
> 性质：**批量内容治理**，非新组件/新代码能力。本文档补设计依据与审计链，不改写历史。

## 1. 背景与根因

知识库全貌盘点（2026-12-16）发现交叉引用图（`kb_index.py --xref`）严重碎裂：

- **289 个可入图节点中 227 个是孤岛**（无任何双向关联），占 78.5%。
- 根因一（P0）：**108 篇业务库文档没有语义 frontmatter `id`**，被解析器降级成
  `doc-<hash>` 伪 ID。这些节点即使有引用语义也无法稳定互链——ID 随内容哈希漂移，
  不可作为图的稳定顶点。
- 根因二（P1）：三大业务域内部**完全无互链**——saas 46 篇、FIN 26 篇、PM 31 篇
  各自是独立 md，`related:` 字段普遍缺失；角色四件套（AGENTS/IDENTITY/SOUL/REF）
  之间也无内部链；ADR/EXP 历史决策卡游离在主网外。

结果：知识库是"297 篇文档的堆"，不是"可遍历的网"，多跳检索（某主题→相关决策→角色实践）退化为全文搜索。

## 2. 方案（P0 + P1 两阶段）

### 2.1 P0：稳定顶点（补语义 ID）

为 108 篇无 ID 文档按**域缩写 + 主题**补 frontmatter `id`：

| 域 | 前缀 | 示例 |
|---|---|---|
| SaaS 研发 | `saas-` | `saas-tenant-isolation-models` |
| 合同管理 | `cm-` | `cm-anti-corruption` |
| 跨境电商 | `cbe-` | `cbe-product-selection` |
| 软件研发 | `swd-` | `swd-api-design-system-architecture` |
| 售后 | `as-` | `as-incident-management` |
| 实施 | `impl-` | `impl-data-migration` |
| 个人理财 | `FIN-KB-` / `IN-` | `FIN-KB-001`、`IN-001` |
| 项目管理 | `PM-` / `METHODOLOGY-` | `PM-001` |
| 角色四件套 | `<域>-role-<角色>-<件>` | `cm-role-contract-manager-SOUL` |

原则：ID 一旦给定即视为**稳定契约**（引用方依赖），后续不因标题微调而改。

### 2.2 P1：织边（related 互链）

在 frontmatter 加 `related: [id, ...]`，由 `kb_index.py --xref` 解析为图边。
引用矩阵分批、dry-run 校验通过后才写盘：

1. **saas 同子域环 + 跨子域边**：tenant/billing/iam/sec/ops/cs/pricing/pm 各子域互链，
   高价值依赖边（如 billing-architecture ← proration/invoice/reconciliation）。
2. **PM 链**：PMBOK→agile→risk→stakeholder 生命周期链 + 模板引用。
3. **FIN 主题网**：accounting↔budgeting、insurance 三篇互链、loan↔debt；
   `IN-001~005` 与 `FIN-KB-*` 跨库对应互链。
4. **角色四件套内部成环**：21 个角色的 AGENTS↔IDENTITY↔SOUL↔REF 互连；
   角色 AGENTS → 其领域知识。
5. **历史节点入网**：ADR/EXP 链向强相关业务/技术文档
   （EXP-20261003-001→ops、EXP-20261112-001→impl 等）。
6. **方法论 / KB 层**：METHODOLOGY 五篇成环、KB-L2 设计系统三角。

**度的约束**：每个文档 `related` 控制在 1–3 条**强语义相关**，避免无差别全连
（全连 = 没有图结构）；同子域成环以保证双向可达。

### 2.3 写盘纪律（防批量事故）

遵循 AGENTS.md「批量脚本正则截断红线」：

- **逐行精确锚定** frontmatter 边界（首行 `---` 到第一个闭合 `---`），不用非贪婪跨行正则；
- 只插入/更新 `related:` 一行，**正文零改动**；已有 related 取 union 不覆盖；
- 每文件 +1 行（或原地更新行数不变），写完核对总行数；
- 引用矩阵先 dry-run 校验所有目标 ID 真实存在，杜绝断链；
- 共享文件（INDEX.md）取锁→提交→释放。

## 3. 影响面与红线

- **不改文档正文、不改标题、不改 kb_index.py 解析/校验代码**——纯 frontmatter 内容增量。
- 不产生 schema 漂移（`--validate` 0 漂移）。
- ID 为稳定契约：后续重命名需同步所有引用方，否则产生断链（`--xref` 会立刻暴露）。
- 引用关系是**人工语义判断**，非自动抽取；宁少勿滥，弱相关不连。
- 后续新增文档应自带 `id` 且至少 1 条 related，避免孤岛复增（建议未来加 CI 校验"新文档不得为孤岛"）。

## 4. 验收标准

1. 108 篇无 ID 文档全部获得稳定语义 ID，`doc-<hash>` 伪 ID 清零；
2. `--xref` 孤岛 227 → 0，断链 0；
3. `--validate` 0 错误 0 警告 0 schema 漂移；
4. 仅 frontmatter 增量：P0 `109 files +216`、P1 `203 files +203`，无正文删改；
5. 引用矩阵所有目标 ID 存在（dry-run 校验），无悬空引用。

> 验证证据见 `VERIFICATION-xref-weaving-v1.0.md`。
