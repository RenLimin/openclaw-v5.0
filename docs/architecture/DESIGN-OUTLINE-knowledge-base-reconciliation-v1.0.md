# DESIGN-OUTLINE — 知识库体系架构对账与边界收敛（kb-reconciliation v1.0）

- 状态：**已实施（2026-12-16，B1→B4 全部落地）**
- 日期：2026-12-16

> **实施结果（2026-12-16）**：P1=A / P2 / P3 / P4 / P5 全确认；B1→B4 完成。
> ADR 实际编号 **ADR-202612-039**（文中 D3 草拟的 037 编号被同批占用，落库为 039）。
> 提交链：957e668（ADR/B1）→ 9fff12b（B2）→ f8390cb（B3 type）→ d671813（B4）→ f01b697（B3 退役）。
> 验收记录：[ACCEPTANCE-knowledge-base-reconciliation-v1.0.md](./ACCEPTANCE-knowledge-base-reconciliation-v1.0.md)。
> 备份：`~/.openclaw/backups/kb-reconciliation-b3-20261216/`。
- 作者：Jerry 🦞
- 层级：L2（knowledge 域）+ L4（product 域）边界
- 方法基线：BUILD-RULES-asset-construction-v2.0（FDE：先对账→设计→评审→建设→验证）

---

## 1. 背景与结论

2026-12-16 对系统全部知识类资产做实测盘点（注册表 `capability-registry/registry.yaml`
domain=knowledge/product 共 4 条在册资产 + memory 检索层）。

**总结论：知识库不需要按架构重做。内容层健康，问题全部出在架构边界与治理口径上。**

- 内容层实测：Markdown KB 297 篇，`kb_index.py --validate` **0 阻断 / 0 警告 / 0 schema 漂移**，
  `--xref` **0 孤岛（0/289）/ 0 断链**。
- 架构层实测：4 处实质漂移（§2），均为"设计未追认 / 边界未裁决 / 口径不一致"，
  搬动文件无法解决，必须先做架构决策。

### 在册知识资产（实测口径）

| registry id | 层 | domain / authority | 实测规模 |
|---|---|---|---|
| `knowledge-base` | L2 | knowledge / overlap | 297 篇 Markdown（磁盘 319 .md 含模板/索引） |
| `ai-knowledge-base` | L2 | knowledge / **authoritative** | RAG 引擎，3 实例：bangcle-products(870 文档/10009 切片/983 实体)、ai-fde(15/400/15)、fix-smoke(1/1/1) |
| `product-kb` | L4 | product / **authoritative** | 8 产品线/37 分类/202 产品/385 SKU/1052 文档/6874 切片/1869 关系，OA 增量同步 |
| `memory-embedding` | L2 | knowledge / overlap | MEMORY.md + memory/（239 项），本地 GGUF embedding |

---

## 2. 漂移清单（全部带实测证据）

### D1 ★ 双产品库双写同一语料（最实质）

- `ai-knowledge-base/instances/bangcle-products`（870 doc_asset）与
  L4 `product-kb`（1052 doc_asset）**md5 交集 776**——ai-kb 侧 99% 语料重复。
- ai-kb 语料来源：`ai-knowledge-base/agents/bangcle-product-expert/knowledge/` 的导入副本；
  product-kb 语料来源：`~/Bangcle Workspace/07. Bangcle Prod/` 原件 + OA 同步管线。
- 两套切片/FTS5/向量索引/导入脚本各自维护；registry 的 authority 仲裁**按 domain 隔离**
  （knowledge vs product），重叠对治理不可见。
- 附带：实例 `fix-smoke` 仅 1 文档，config 描述 `"tmp"`，2026-12-04 建后即冒烟残留。

### D2 三维矩阵只有一维半在执行

- 297 篇中 **221 篇（74%）无 layer、157 篇（53%）无 stage**，且 232 篇集中在
  `by-category/business/`（业务库）。
- 但 `--validate` 全绿：校验器实际不强制 layer/stage；而 `knowledge-base/README.md` §3.1
  仍写"每篇必须明确层级/阶段"。规则、文档、统计三者打架。
- 另有 46 篇 saas-development 文章把 `category` 写成层级路径
  （`business/saas-development/01-product-management`），污染 category 维度统计。

### D3 架构文档挂"待 ADR 锁定"4 个月，内容已全部建成

- `docs/architecture/03-knowledge-base-architecture.md`（2026-08-25）状态
  `design / 待 ADR 锁定`，至今无对应 ADR；其规划的 216 篇业务知识、21 个角色四件套已落地。
- 该文档只提 memory_search，**完全没有 ai-knowledge-base（RAG）与 product-kb 的位置**——
  现行双引擎现实不在任何已锁架构里。属先建设后补设计、决策从未追认。

### D4 知识角色库与在役 skill 是两套无接线体系

- KB 内 21 个角色四件套（IDENTITY/SOUL/AGENTS/references）与实际在役 skill
  （L3-business/skills 7 个、L4-proprietary/skills 11 个）命名与定位均不一致，
  无实例化/引用关系。"角色是知识文章还是 agent 模板"架构未定义。

### D5（小项）注册表字段缺口

- 4 个知识资产均未填 registry v1.2 的 `type`（service/tool/library…）；
  `ai-knowledge-base` 标 `scheduling: scheduled`，但其 plist 实际承载什么任务需在验收时实测确认。

---

## 3. 目标架构（建议）

### 3.1 引擎与内容分离

```
L2  ai-knowledge-base = 通用 RAG 引擎（解析/切片/混合检索/引用/ABAC/审计）
                        不含任何专有语料的"归属权"，只提供 instance 承载能力
L4  product-kb        = Bangcle 产品知识的唯一权威（领域模型 + 原始语料 + OA 同步管线）
```

- 产品语料的 authoritative 收敛到 **product-kb**（它有 SKU/产品线/价格/文档锚点领域模型，
  且 OA 增量同步是活管线）。
- ai-kb 的 `bangcle-products` 实例二选一（拍板点 P1）：
  - **方案 A（推荐）退役实例**：引擎留 L2，产品问答一律走 product-kb CLI/skill；
    消除 776 篇双写。若将来需要产品语料的向量召回，由 product-kb 复用 L2 引擎能力（库依赖），
    而不是在 L2 再养一份内容。
  - 方案 B 收编：实例保留但明确为"product-kb 的 L2 承载副本"，建单向同步（product-kb→ai-kb），
    registry 加 `mirror_of: product-kb` 语义，禁止独立导入。
- `fix-smoke`：清理（删实例或归档为 tests/fixtures）。

### 3.2 三维口径按库分治（D2）

业务知识库（`by-category/business/`）本就是"业务维度 × 角色 × 知识类型"模型（03 号文档 §1.1），
不应套用 L1–L4 技术层维：

- 正式豁免业务库的 layer/stage 必填要求；validate 规则按路径/显式 `kb_model: business` 区分两套口径；
- stats 分别展示（技术库三维 / 业务库三维），不再制造"221 篇欠债"假象；
- 修正 saas 46 篇 `category` 层级路径误用（category 回受控枚举，路径信息由 dimension/sub_area 承载）；
- README §3.1 同步改写。技术库（by-layer + project-experience）维持 layer/stage 必填。

### 3.3 追认架构（D3）

- 新增 **ADR-202612-037 知识体系分层与引擎边界**，把本对账结论锁为 accepted：
  四个知识资产定位、引擎/内容分离、业务库三维口径、Markdown↔RAG 流向。
- 03 号架构文档状态更新（架构决策入 ADR；文档保留历史描述，按既有红线不改写历史正文，
  以头部指针指向 ADR）。

### 3.4 Markdown 与 RAG 的流向（补 ADR-003 未覆盖部分）

现状两条不汇合的河：297 篇治理过的 Markdown（人机可读/git 可审）vs RAG 内导入的
docx/pptx 原始语料。ADR-003"Markdown 是唯一来源"在 RAG 侧未落地。

- 明确分工：**Markdown = 组织知识与决策的唯一可审来源；RAG = 对外部原始材料（产品文档/合同/
  OA 资料）的检索 substrate**。RAG 语料不是"知识"，是"可检索档案"，不要求回写 Markdown。
- 不建双向同步（YAGNI）；只对"经沉淀的产品结论"走人工/流程晋升为 Markdown/EXP 卡片。

### 3.5 角色库定位（D4）

- KB 角色四件套定位为**角色能力参考知识**（行业方法论承载），不自动等于可运行 agent。
- 在每个角色 README/frontmatter 加 `runtime_skill:` 字段映射到在役 skill；无映射的显式标
  `reference-only`。不做大规模改名（保审计链）。

### 3.6 registry 补字段（D5）

- `knowledge-base` = tool（索引器）；`ai-knowledge-base` = service；
  `product-kb` = service；`memory-embedding` = service。
- capability-registry 增加**跨 domain 语料重叠探针**（按 md5/路径对账实例库，纳入 coverage 审计），
  根治"authority 按域隔离导致重叠隐身"。

---

## 4. 变更范围与顺序（评审通过后）

| 阶段 | 内容 | 风险 | 可逆性 |
|---|---|---|---|
| B1 决策追认 | ADR-037 + 03 号文档头部指针 | 无（只加文档） | 高 |
| B2 口径治理 | validate 规则分治 + saas category 46 篇修正 + README/stats 改写 | 低（批量脚本，先 dry-run + 行数校验，遵循 frontmatter 红线：逐行锚定） | 高 |
| B3 引擎收敛 | 按 P1 执行实例退役或镜像化；fix-smoke 清理；registry 改条目 + type 字段 | 中（删 DB，先备份） | 中（备份可恢复） |
| B4 防复发 | registry 跨 domain 重叠探针 + pre-commit/coverage 接入；角色 runtime_skill 映射 | 低 | 高 |

每阶段独立提交；B3 前必须出备份与回滚命令清单，owner 二次确认后才执行删除。

## 5. 验收标准

1. ADR-037 accepted 且被 03 号文档/资产清单引用。
2. `kb_index.py --validate` 在分治规则下全绿；stats 不再出现业务库 layer/stage"未标注"混算；
   saas 46 篇 category 回归受控枚举。
3. P1 执行后：两库 md5 交集为 0（退役）或存在可验证的单向同步水位（镜像化）；
   fix-smoke 从实例清单消失且备份留存；registry 4 条资产 type 齐备。
4. 重叠探针在 coverage 审计中真实跑过并能报出本对账人为构造的重复样本。
5. 297 篇 Markdown 正文零删除（git diff 仅 frontmatter/头部指针类改动）。

## 6. Out of scope

- 不重写 ai-knowledge-base / product-kb 引擎代码。
- 不搬迁 297 篇 Markdown 的物理目录。
- 不做 Markdown→RAG 的自动双向同步。
- 不处理 memory/ 目录内容（由 memory-promotion-gate 治理）。

---

## 7. 拍板点（请 Rex 逐条裁决）

- **P1** ai-kb `bangcle-products` 实例：**A 退役（推荐）** / B 镜像化收编？
- **P2** 业务库三维口径：确认"业务维度×角色×类型"分治、豁免 layer/stage？
- **P3** RAG 语料定位：确认"可检索档案"而非"知识"，不建双向同步？
- **P4** 角色库：确认 reference 定位 + runtime_skill 映射，不改名？
- **P5** 执行顺序：B1→B4 全做，还是只先做 B1+B3（最小止血）？
