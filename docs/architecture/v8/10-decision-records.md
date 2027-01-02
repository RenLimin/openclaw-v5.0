# 10 · 决策记录（v8.0）

> **定位**：继承 v7.3 §8 + `docs/architecture/adr/`。
> **继承来源**：`docs/architecture/00-system-architecture.md §8；docs/architecture/adr/`（v7.3 内容拆分继承，非重写）
> **迁移状态**：已迁移（W2 完成，v7.3 §8 内容拆入）
> **计数口径**：ADR 数量以 `docs/architecture/adr/` 目录为准（实测 43 文件 / 41 编号）。

---

## 1. 权威与编号规则

- **唯一权威目录**：`docs/architecture/adr/`（ADR-202601-040）。
- **编号不可变身份**：撞号/镜像用 `canonical` / `copy_of` 声明；`ADR-202609-023` 权威稿 + 组件副本双份。
- **旧式 ADR**：`ADR-202609-030` 无 frontmatter、正文标注 Accepted（保留历史形态）。

## 2. ADR 索引（实测 43 篇，2027-01-02）

> 权威清单以目录为准；本表为生成视图快照，W2 起由 `kb_index.py --adr-audit` 生成维护。

| 编号 | 标题 | 文件 |
|---|---|---|
| 040 | v8.0 架构总纲 | ADR-202701-040-architecture-v8-0.md |
| 041 | W7-C 跨层运行时适配例外与分层修正 | ADR-202701-041-w7c-layering-exceptions.md |
| 040 | ADR 权威目录归并 | ADR-202601-040-adr-canonical-location.md |
| 001 | 综合开放平台四层分层架构（L1~L4） | ADR-202608-001-four-layer-architecture.md |
| 002 | 知识库 3 维矩阵（层级×阶段×类别） | ADR-202608-002-knowledge-base-three-dimensions.md |
| 003 | 知识库 Markdown + 元数据先行，自建系统演进 | ADR-202608-003-knowledge-base-evolution-path.md |
| 004 | 可观测性适配组件（本地结构化日志优先） | ADR-202608-004-observability-adapter.md |
| 005 | 凭据管理通用化（文件存储 + SecretRef） | ADR-202608-005-credential-management.md |
| 006 | 持久化适配（SQLite + Repository + 迁移） | ADR-202608-006-persistence-adapter.md |
| 007 | 配置管理（治理封装而非重实现） | ADR-202608-007-config-management.md |
| 008 | 工具策略治理（允许/可用分离审计） | ADR-202608-008-tool-policy-governance.md |
| 009 | 记忆语义检索（本地 GGUF embedding） | ADR-202608-009-memory-embedding-provider.md |
| 010 | 知识库工具链（解析/索引/三维查询/schema） | ADR-202608-010-knowledge-base-tooling.md |
| 011 | 统一错误契约 | ADR-202608-011-unified-error-contract.md |
| 012 | Agent 运行时作为可变因素（架构范式转换） | ADR-202608-012-agent-runtime-as-variable.md |
| 013 | 会话生命周期管理 | ADR-202608-013-session-lifecycle-management.md |
| 014 | 错误自动处理（检测→分级→自愈） | ADR-202608-014-error-auto-handling.md |
| 015 | 上下文压缩模型动态路由 | ADR-202608-015-dynamic-compaction-model-routing.md |
| 016 | Office 文档生成（Word/Excel/PPT） | ADR-202608-016-office-document-generation.md |
| 017 | Bangcle 官方 PPT 模板注册为 L4 | ADR-202608-017-bangcle-ppt-template.md |
| 018 | 上下文管理（两层压缩防线 + 生命周期） | ADR-202608-018-context-management.md |
| 019 | 沙箱隔离（Docker + 加固基线） | ADR-202608-019-sandbox-isolation.md |
| 020 | 模型调度（智能路由 + 多级 fallback） | ADR-202608-020-model-scheduling.md |
| 021 | 系统备份（每日 Git + 手动） | ADR-202608-021-system-backup.md |
| 022 | BDMS 交付中心运营引擎 | ADR-202608-022-bdms-delivery-center.md |
| 018 | 销售合同审批模块（SCA-001） | ADR-202609-018-sales-contract-approval.md |
| 023 | OCR 文档数字化组件（OCR-001） | ADR-202609-023-ocr-digitalization.md |
| 024 | 会话隔离与共享（跨会话状态协作） | ADR-202609-024-session-isolation-sharing.md |
| 025 | L3 通用交付管理框架 | ADR-202609-025-delivery-management-framework.md |
| 026 | L3 家庭及个人理财通用框架 | ADR-202609-026-personal-finance-framework-L3.md |
| 027 | FIN-L4 家庭理财管理系统 | ADR-202609-027-fin-l4-system-design.md |
| 028 | L0 系统安装层 | ADR-202609-028-l0-installation-layer.md |
| 029 | L3 Office 业务维度 | ADR-202609-029-l3-office-business-dimension.md |
| 030 | 个人理财引擎 L3/L4 拆分 | ADR-202609-030-fin-l4-split-l3-l4.md |
| 031 | 合同审批 L3/L4 职责边界 | ADR-202609-031-contract-approval-l3-l4-boundary.md |
| 032 | 上下文溢出自动恢复（四层防护） | ADR-202610-032-context-overflow-auto-recovery.md |
| 033 | Web UI 设计开发能力体系 | ADR-202610-033-web-ui-design-system.md |
| 034 | Workspace 临时资产标记与定期清理 | ADR-202610-034-workspace-temp-cleanup.md |
| 035 | Agent Prompt 规则体系（P0-P3 纵切层） | ADR-202610-035-prompt-rule-system.md |
| 036 | 会话边界护栏 | ADR-202611-036-session-boundary-guard.md |
| 037 | 能力路由与编排层 | ADR-202611-037-capability-routing-orchestration-layer.md |
| 038 | 客户项目汇总 L3/L4 拆分与继承 | ADR-202612-038-pdl-cpr-l3-l4-split.md |
| 039 | 知识体系分层与引擎边界 | ADR-202612-039-knowledge-system-reconciliation.md |

> 注：编号 202608-018 与 202609-018 同号段不同年，属历史编号，按「编号不可变」保留。
> 注：编号 202601-040 与 202701-040 同尾号跨月复用（kb_index --adr-audit W1 警告），按「编号不可变」保留，引用写全序列号。

## 3. 机器守卫

- `kb_index.py --adr-audit`（pre-commit，已有）：撞号/双份/断链普查。
- ADR 变更属 L3（08 §4.8 架构家族自适用）→ owner sign-off + 迁移指引。

---

## W2 迁移对照（继承率可测）

| 源（v7.3） | 必带内容 | 验收判据 |
|---|---|---|
| §8 + adr/ | §8 决策记录 + 41 篇 ADR 索引表（id/标题/文件名） | 索引表 41 行与 adr/ 目录一致；编号不可变 |
