# ADR 已迁移 · 指针索引（此目录不再存放 ADR 正文）

> **归并决策**：自 2027-01-01 起，架构决策记录（ADR）唯一权威目录为
> [`docs/architecture/adr/`](../../../../architecture/adr/)；知识库（KB）定位为**经验积累**，
> 不再承载系统规则类 ADR。依据：`ADR-202601-040`（ADR 权威目录归并）。

> **审计链**：本次为 `git mv` 物理归位（保 rename 历史），ADR 完整序列号**一律未改**；
> 旧路径（本目录）的历史引用可通过下表按编号定位新址。tasks/done 与 memory 等历史快照不回改。

> 迁移后 ADR 总数：**41 篇**（原 KB 32 + architecture 8 篇独有，去重 035 后 40，+ 迁移决策 ADR-202601-040 = 41）。

## 编号 → 新址映射

| 编号 / 文件 | 标题 | 新位置 |
|---|---|---|
| ADR-202608-001-four-layer-architecture.md | 综合开放平台采用 4 层分层架构 (L1 系统层 / L2 基础设施层 / L3 通用业务层 / L4 专有业务层) | [`architecture/adr/ADR-202608-001-four-layer-architecture.md`](../../../../architecture/adr/ADR-202608-001-four-layer-architecture.md) |
| ADR-202608-002-knowledge-base-three-dimensions.md | 知识库采用 3 维矩阵组织 (层级 × 阶段 × 类别) | [`architecture/adr/ADR-202608-002-knowledge-base-three-dimensions.md`](../../../../architecture/adr/ADR-202608-002-knowledge-base-three-dimensions.md) |
| ADR-202608-003-knowledge-base-evolution-path.md | 知识库承载形式采用 "Markdown + 元数据先行, 自建系统演进" 路径 | [`architecture/adr/ADR-202608-003-knowledge-base-evolution-path.md`](../../../../architecture/adr/ADR-202608-003-knowledge-base-evolution-path.md) |
| ADR-202608-004-observability-adapter.md | L2 可观测性适配组件设计决策 — 本地结构化日志优先, 渐进式演进 | [`architecture/adr/ADR-202608-004-observability-adapter.md`](../../../../architecture/adr/ADR-202608-004-observability-adapter.md) |
| ADR-202608-005-credential-management.md | L2 凭据管理通用化 — 文件存储 + SecretRef 引用 + 标准生命周期 | [`architecture/adr/ADR-202608-005-credential-management.md`](../../../../architecture/adr/ADR-202608-005-credential-management.md) |
| ADR-202608-006-persistence-adapter.md | L2 持久化适配组件设计决策 — SQLite + Repository 模式 + 版本化迁移 | [`architecture/adr/ADR-202608-006-persistence-adapter.md`](../../../../architecture/adr/ADR-202608-006-persistence-adapter.md) |
| ADR-202608-007-config-management.md | L2 配置管理组件设计决策 — 治理封装而非重新实现 | [`architecture/adr/ADR-202608-007-config-management.md`](../../../../architecture/adr/ADR-202608-007-config-management.md) |
| ADR-202608-008-tool-policy-governance.md | L2 工具策略治理 — 「允许」与「可用」分离审计 | [`architecture/adr/ADR-202608-008-tool-policy-governance.md`](../../../../architecture/adr/ADR-202608-008-tool-policy-governance.md) |
| ADR-202608-009-memory-embedding-provider.md | L2 记忆语义检索 — 本地 GGUF embedding 为主 provider | [`architecture/adr/ADR-202608-009-memory-embedding-provider.md`](../../../../architecture/adr/ADR-202608-009-memory-embedding-provider.md) |
| ADR-202608-010-knowledge-base-tooling.md | L2 知识库工具链组件 — Markdown 解析/索引/三维查询/schema 治理 | [`architecture/adr/ADR-202608-010-knowledge-base-tooling.md`](../../../../architecture/adr/ADR-202608-010-knowledge-base-tooling.md) |
| ADR-202608-011-unified-error-contract.md | 统一错误契约 (Unified Error Contract) | [`architecture/adr/ADR-202608-011-unified-error-contract.md`](../../../../architecture/adr/ADR-202608-011-unified-error-contract.md) |
| ADR-202608-012-agent-runtime-as-variable.md | Agent 运行时作为可变因素 — 架构范式转换 | [`architecture/adr/ADR-202608-012-agent-runtime-as-variable.md`](../../../../architecture/adr/ADR-202608-012-agent-runtime-as-variable.md) |
| ADR-202608-013-session-lifecycle-management.md | L2 会话生命周期管理 | [`architecture/adr/ADR-202608-013-session-lifecycle-management.md`](../../../../architecture/adr/ADR-202608-013-session-lifecycle-management.md) |
| ADR-202608-014-error-auto-handling.md | L2 错误自动处理(检测→分级→自愈闭环) | [`architecture/adr/ADR-202608-014-error-auto-handling.md`](../../../../architecture/adr/ADR-202608-014-error-auto-handling.md) |
| ADR-202608-015-dynamic-compaction-model-routing.md | 上下文压缩模型动态路由 —— 解耦 compaction 与静态配置 | [`architecture/adr/ADR-202608-015-dynamic-compaction-model-routing.md`](../../../../architecture/adr/ADR-202608-015-dynamic-compaction-model-routing.md) |
| ADR-202608-016-office-document-generation.md | L2 Office 文档生成能力 — Word/Excel/PPT 多库工具链 | [`architecture/adr/ADR-202608-016-office-document-generation.md`](../../../../architecture/adr/ADR-202608-016-office-document-generation.md) |
| ADR-202608-017-bangcle-ppt-template.md | 将 Bangcle 官方 PPT 模板注册为 L4 专有业务层组件 | [`architecture/adr/ADR-202608-017-bangcle-ppt-template.md`](../../../../architecture/adr/ADR-202608-017-bangcle-ppt-template.md) |
| ADR-202608-018-context-management.md | L2 上下文管理 — 两层压缩防线 + 生命周期治理 | [`architecture/adr/ADR-202608-018-context-management.md`](../../../../architecture/adr/ADR-202608-018-context-management.md) |
| ADR-202608-019-sandbox-isolation.md | L2 沙箱隔离 — Docker 后端 + 加固基线 | [`architecture/adr/ADR-202608-019-sandbox-isolation.md`](../../../../architecture/adr/ADR-202608-019-sandbox-isolation.md) |
| ADR-202608-020-model-scheduling.md | L2 模型调度 — 智能模型路由 + 多级 fallback | [`architecture/adr/ADR-202608-020-model-scheduling.md`](../../../../architecture/adr/ADR-202608-020-model-scheduling.md) |
| ADR-202608-021-system-backup.md | L2 系统备份 — 每日自动 Git 备份 + 手动备份 | [`architecture/adr/ADR-202608-021-system-backup.md`](../../../../architecture/adr/ADR-202608-021-system-backup.md) |
| ADR-202608-022-bdms-delivery-center.md | L4 BDMS 交付中心运营引擎 — 数据采集 + 业务引擎 + 报告生成 | [`architecture/adr/ADR-202608-022-bdms-delivery-center.md`](../../../../architecture/adr/ADR-202608-022-bdms-delivery-center.md) |
| ADR-202609-018-sales-contract-approval.md | 销售合同审批模块（SCA-001）建设与层级归属 | [`architecture/adr/ADR-202609-018-sales-contract-approval.md`](../../../../architecture/adr/ADR-202609-018-sales-contract-approval.md) |
| ADR-202609-023-ocr-digitalization.md | L2 OCR 文档数字化组件（OCR-001）建设 | [`architecture/adr/ADR-202609-023-ocr-digitalization.md`](../../../../architecture/adr/ADR-202609-023-ocr-digitalization.md) |
| ADR-202609-024-session-isolation-sharing.md | L2 会话隔离与共享 — 跨会话状态协作机制 | [`architecture/adr/ADR-202609-024-session-isolation-sharing.md`](../../../../architecture/adr/ADR-202609-024-session-isolation-sharing.md) |
| ADR-202609-025-delivery-management-framework.md | L3 通用交付管理框架设计（DMS-Framework） | [`architecture/adr/ADR-202609-025-delivery-management-framework.md`](../../../../architecture/adr/ADR-202609-025-delivery-management-framework.md) |
| ADR-202609-026-personal-finance-framework-L3.md | L3 家庭及个人理财通用框架（FIN）建设与层级归属 | [`architecture/adr/ADR-202609-026-personal-finance-framework-L3.md`](../../../../architecture/adr/ADR-202609-026-personal-finance-framework-L3.md) |
| ADR-202609-027-fin-l4-system-design.md | "FIN-L4 家庭理财管理系统 — 架构决策" | [`architecture/adr/ADR-202609-027-fin-l4-system-design.md`](../../../../architecture/adr/ADR-202609-027-fin-l4-system-design.md) |
| ADR-202609-028-l0-installation-layer.md | L0 系统安装层设计 | [`architecture/adr/ADR-202609-028-l0-installation-layer.md`](../../../../architecture/adr/ADR-202609-028-l0-installation-layer.md) |
| ADR-202609-029-l3-office-business-dimension.md | L3 Office 业务维度设计 — 通用知识 + 模板 + 角色 | [`architecture/adr/ADR-202609-029-l3-office-business-dimension.md`](../../../../architecture/adr/ADR-202609-029-l3-office-business-dimension.md) |
| ADR-202609-030-fin-l4-split-l3-l4.md | ADR-202609-030: 个人理财引擎 L3/L4 分层拆分方案 | [`architecture/adr/ADR-202609-030-fin-l4-split-l3-l4.md`](../../../../architecture/adr/ADR-202609-030-fin-l4-split-l3-l4.md) |
| ADR-202609-031-contract-approval-l3-l4-boundary.md | 合同审批模块 L3/L4 职责边界梳理与重构 | [`architecture/adr/ADR-202609-031-contract-approval-l3-l4-boundary.md`](../../../../architecture/adr/ADR-202609-031-contract-approval-l3-l4-boundary.md) |
| ADR-202610-032-context-overflow-auto-recovery.md | ADR-202610-032：上下文溢出自动恢复 — 四层防护体系 | [`architecture/adr/ADR-202610-032-context-overflow-auto-recovery.md`](../../../../architecture/adr/ADR-202610-032-context-overflow-auto-recovery.md) |
| ADR-202610-033-web-ui-design-system.md | ADR-202610-033：Web UI 设计开发能力体系建设 | [`architecture/adr/ADR-202610-033-web-ui-design-system.md`](../../../../architecture/adr/ADR-202610-033-web-ui-design-system.md) |
| ADR-202610-034-workspace-temp-cleanup.md | ADR-202610-034：Workspace 临时资产标记与系统级定期清理 | [`architecture/adr/ADR-202610-034-workspace-temp-cleanup.md`](../../../../architecture/adr/ADR-202610-034-workspace-temp-cleanup.md) |
| ADR-202610-035-prompt-rule-system.md | Agent Prompt 规则体系（P0-P3 纵切层）与应答契约治理 | [`architecture/adr/ADR-202610-035-prompt-rule-system.md`](../../../../architecture/adr/ADR-202610-035-prompt-rule-system.md) |
| ADR-202611-036-session-boundary-guard.md | 会话边界护栏 — 跨会话工具调用的机制性拦截 | [`architecture/adr/ADR-202611-036-session-boundary-guard.md`](../../../../architecture/adr/ADR-202611-036-session-boundary-guard.md) |
| ADR-202611-037-capability-routing-orchestration-layer.md | ADR-202611-037：能力路由与编排层（Capability Routing & Orchestration Layer） | [`architecture/adr/ADR-202611-037-capability-routing-orchestration-layer.md`](../../../../architecture/adr/ADR-202611-037-capability-routing-orchestration-layer.md) |
| ADR-202612-038-pdl-cpr-l3-l4-split.md | ADR-202612-038：客户项目汇总能力的 L3/L4 拆分与继承（PDL × CPR） | [`architecture/adr/ADR-202612-038-pdl-cpr-l3-l4-split.md`](../../../../architecture/adr/ADR-202612-038-pdl-cpr-l3-l4-split.md) |
| ADR-202612-039-knowledge-system-reconciliation.md | ADR-202612-039：知识体系分层与引擎边界（知识库架构对账） | [`architecture/adr/ADR-202612-039-knowledge-system-reconciliation.md`](../../../../architecture/adr/ADR-202612-039-knowledge-system-reconciliation.md) |
