---
type: adr
id: ADR-202612-039
status: accepted
date: 2026-12-16
deciders: [Rex]
layers: [L2, L4]
stage: manage
tags: [knowledge-base, rag, architecture-boundary, reconciliation, adr]
---
# ADR-202612-039：知识体系分层与引擎边界（知识库架构对账）

> 状态：**accepted**（2026-12-16 17:56 Rex 逐条裁决：P1=方案A、P2/P3/P4 确认、P5=B1→B4 全做）
> 提案人：Jerry 🦞 · 关联设计：`../DESIGN-OUTLINE-knowledge-base-reconciliation-v1.0.md`

## 背景
2026-12-16 全量实测发现知识体系 4 处架构漂移（内容层 297 篇 Markdown 校验全绿：
0 阻断 / 0 schema 漂移 / 0 孤岛 / 0 断链）：

1. **双产品库双写**：L2 `ai-knowledge-base` 实例 `bangcle-products`（870 文档）与 L4
   `product-kb`（1052 文档）md5 交集 776；两套切片/索引/导入脚本，registry 按 domain
   隔离仲裁（knowledge vs product），重叠隐身。
2. **三维口径失效**：297 篇中 221 篇无 layer、157 篇无 stage（232 篇集中在业务库），
   validate 实际放行而 README 写"必填"；另 46 篇 saas 文章 category 误填层级路径。
3. **架构未追认**：`docs/architecture/03-knowledge-base-architecture.md`（2026-08-25）
   挂"待 ADR 锁定"至今，且未涵盖已建成的 ai-knowledge-base 与 product-kb。
4. **角色库无接线**：KB 内 21 个角色四件套与在役 skill（L3×7、L4×11）无映射关系。

## 决策（一组关联决策，对应拍板点 P1–P4）

- **D1 引擎与内容分离，产品知识唯一权威归 L4 product-kb（P1=A）**：
  L2 `ai-knowledge-base` 定位为通用 RAG 引擎（解析/切片/混合检索/引用/ABAC/审计），
  不拥有专有语料；退役 `bangcle-products` 实例（先备份），产品问答一律走 product-kb。
  将来若需向量召回，由 product-kb 以库依赖复用 L2 引擎，禁止在 L2 再养内容副本。
  清理冒烟残留实例 `fix-smoke`（备份后删除）。
- **D2 三维口径按库分治（P2）**：业务知识库（`by-category/business/`）采用
  "业务维度 × 角色 × 知识类型"模型，豁免 layer/stage；validate 规则按路径/显式
  `kb_model: business` 分两套口径，stats 分开展示；saas 46 篇 category 回归受控枚举
  （层级路径信息由 dimension/sub_area 承载）；技术库维持 layer/stage 必填。
- **D3 Markdown 与 RAG 分工，不建双向同步（P3）**：Markdown 是组织知识与决策的
  唯一可审来源；RAG 语料定性为"可检索档案"（外部原始材料：产品文档/合同/OA 资料），
  不要求回写 Markdown；沉淀结论经人工流程晋升为 Markdown/EXP 卡片。
- **D4 角色库为参考知识（P4）**：KB 角色四件套定位为角色能力参考，不自动等于
  可运行 agent；以 frontmatter `runtime_skill` 映射在役 skill，无映射标
  `reference-only`；不做改名（保审计链）。
- **D5 治理补强**：4 个知识资产在 registry 补 `type`（knowledge-base=tool，
  ai-knowledge-base/product-kb/memory-embedding=service）；capability-registry 增加
  跨 domain 语料重叠探针（md5/路径对账），纳入 coverage 审计。

## 备选与拒绝
- **P1 方案 B（镜像化收编 + 单向同步）**：拒绝——仍需维护两套索引与同步水位，
  776 篇双写的运维成本不减；product-kb 已具备领域模型与活的 OA 管线，无理由保留副本。
- **全量按三维矩阵重整 297 篇**：拒绝——内容层零校验错误，搬动文件不解决架构漂移，
  且违反"不重写历史、保审计链"红线。
- **Markdown↔RAG 自动双向同步**：拒绝（YAGNI）——两者是"知识"与"档案"两种材质，
  自动同步会把未经治理的原始材料反向污染可审来源。

## 影响
- 新增/修改：本 ADR；03 号架构文档加头部指针（不改历史正文）；kb_index.py 分治规则；
  saas 46 篇 frontmatter；registry 4 条目 type + 重叠探针；角色 runtime_skill 映射。
- 删除（备份后）：ai-kb `bangcle-products`、`fix-smoke` 实例数据。
- 不变：297 篇 Markdown 物理目录与正文；引擎代码；memory 治理体系。
- 验收见 DESIGN-OUTLINE §5（交集归零 / 探针可报构造重复 / Markdown 正文零删除）。

## 后果复核
执行完成后回填 VERIFICATION 链接；若产品问答出现召回回退，从备份恢复实例并重新评估。
