# 知识库索引

> 按主题/标签组织的快速检索入口。AI agent 和人类均可读。

## 1. 快速链接

| 类别 | 路径 | 用途 |
|---|---|---|
| 系统架构 | `../architecture/00-system-architecture.md` | 分层架构、契约、演进路线 |
| 经验模型 | `./by-category/project-experience/README.md` | 经验沉淀规则 |
| 模板 | `./templates/` | 知识文章/卡片/ADR 模板 |
| 横切关注点 | tag 检索（无物理目录）：`kb_index.py --query tag=security` | 安全/可观测/合规/成本/协作/知识管理，见 §2.3 |

## 2. 按主题分类

### 2.1 OpenClaw 相关
- 系统层契约：`../architecture/00-system-architecture.md#4-openclaw-契约边界`
- 官方文档：https://docs.openclaw.ai

### 2.2 按三维检索（推荐）

手维分类已被工具取代。用 `L2-infra/components/knowledge-base/kb_index.py`：

```bash
python3 L2-infra/components/knowledge-base/kb_index.py --query layer=L2 stage=manage
python3 L2-infra/components/knowledge-base/kb_index.py --query tag=cron
python3 L2-infra/components/knowledge-base/kb_index.py --tags      # tag 聚合
python3 L2-infra/components/knowledge-base/kb_index.py --xref      # 交叉引用 + 孤岛/断链
python3 L2-infra/components/knowledge-base/kb_index.py --stats     # 三维分布
python3 L2-infra/components/knowledge-base/kb_index.py --validate  # schema 校验（pre-commit 已集成）
```

全量条目、标签云、三维分布见下方 **§5 自动生成区**。

### 2.3 横切关注点（tag 维，不设物理目录）

横切主题由 frontmatter `tags` 承载，用索引器查询（2026-12-13 校对）：

- 安全：`python3 L2-infra/components/knowledge-base/kb_index.py --query tag=security`
- 可观测：`--query tag=observability`（logging/tracing/monitoring 同义 tag 可并用）
- 合规：`--query tag=compliance`（gdpr/soc2/dengbao 等细分 tag）
- 成本：`--query tag=cost`
- 协作：`--query tag=collaboration`
- 知识管理：`--query tag=knowledge-base`（knowledge-management 体系文档）

## 3. 标签云

见 §5 自动生成区（由 `kb_index.py --emit-index` 维护，不再手写）。

## 4. 最近更新

| 日期 | 文档 | 变更 |
|---|---|---|
| 2026-08-21 | 知识库初始化 | 创建三维模型骨架 |
| 2026-08-21 | 架构文档 v0.2 | 4 层架构 + L1~L4 内部细节 |
| 2026-08-21 | [EXP-20260821-001] Tavily 显式工具解锁 | tools.alsoAllow 配置法 |
| 2026-08-21 | [ADR-202608-001] 4 层架构决策 | accepted |
| 2026-08-21 | [ADR-202608-002] 知识库三维模型 | accepted |
| 2026-08-21 | [ADR-202608-003] 知识库承载形式路径 | accepted |
| 2026-08-21 | [ADR-202608-004] 可观测性适配 | accepted + 实现 (agent_observer.py) |
| 2026-08-21 | [EXP-20260821-002] GitHub 凭据配置 | file-based credential helper |
| 2026-08-21 | [ADR-202608-005] 凭据管理通用化 | accepted + 实现 (credentials.sh) |
| 2026-08-21 | 持久化适配 | ADR-006 accepted + 实现 (connection/migration/repository) |
| 2026-08-21 | [EXP-20260821-003] compaction 死锁与上下文管理 | 跨模型切换溢出修复（§3.3 数值已被 EXP-004 修正）|
| 2026-08-22 | [EXP-20260822-004] contextWindow 实测法 | 二分探边界；glm-5.3=1M / minimax-m3=1M / ark-code-latest=224k |
| 2026-08-22 | [约定] commit 与配置变更 | Conventional Commits + 配置快照防丢失 |
| 2026-08-22 | [EXP-20260822-005] cron delivery 污染 job 状态 | 无 channel 环境须 delivery.mode=none；每日观测摘要已转 ok |
| 2026-08-22 | [ADR-202608-007] L2 配置管理 | accepted + 实现 (config.sh: audit/snapshot/diff/apply/probe) |
| 2026-08-22 | 架构文档 v0.4 | 配置管理组件从“复用 L1”→“已建设”；ctx 改为实测值 |
| 2026-08-22 | [ADR-202608-008] L2 工具策略治理 | accepted；三态模型（denied / allowed-but-broken / allowed-and-working）+ 六项审计 |
| 2026-08-22 | 架构文档 v0.5 | §5.4 回答原预留问题；ADR 清单补至 008；**L2 核心组件建设完成** |
| 2026-08-22 | [ADR-202608-009] L2 记忆语义检索 | accepted + 实测；本地 GGUF embedding 修复 memory_search 静默降级 |
| 2026-08-22 | 架构文档 v0.6 | 新增记忆语义检索组件 |
| 2026-08-22 | [EXP-20260822-006] WeCom aibot 无法主动推送 | 实测 errcode 93006；README 误读警示；快照脱敏漏列表元素同期修复 |
| 2026-08-23 | [EXP-20260823-007] 插件声明兼容却 import 缺失 SDK 入口 | openclaw-weixin 加载失败；peerDependencies 不校验子路径；降级无效（4 版本同问题）|
| 2026-08-23 | [工具] `kb_index.py` 知识库索引器 | ADR-003 阶段 2；schema 校验/三维查询/交叉引用/INDEX 自动生成；首跑修正 34 处问题 |
| 2026-08-23 | [EXP-20260823-008] 阶段 3 启动评估 | 0/7 触发条件，**自建暂缓**；定性条件 2/3/4 已用工具实测 |

## 5. 自动生成区

> 标记之间的内容由 `L2-infra/components/knowledge-base/kb_index.py --emit-index` 维护，标记之外手写保留。

<!-- kb_index:auto:start -->

> 以下内容由 `scripts/kb_index.py --emit-index` 自动生成，请勿手工编辑。
> 来源：297 篇 Markdown（ADR-003 §4.3 — Markdown 是唯一来源）。

### 全部条目

| ID | 标题 | layers | stage | status |
|---|---|---|---|---|
| [ADR-202608-001](./by-category/project-experience/adr/ADR-202608-001-four-layer-architecture.md) | 综合开放平台采用 4 层分层架构 (L1 系统层 / L2 基础设施层 / L3 通用业务层 / L4 专有业务层) | L1,L2,L3,L4 | design | accepted |
| [ADR-202608-002](./by-category/project-experience/adr/ADR-202608-002-knowledge-base-three-dimensions.md) | 知识库采用 3 维矩阵组织 (层级 × 阶段 × 类别) | L1,L2,L3,L4 | design | accepted |
| [ADR-202608-003](./by-category/project-experience/adr/ADR-202608-003-knowledge-base-evolution-path.md) | 知识库承载形式采用 "Markdown + 元数据先行, 自建系统演进" 路径 | L2,L3 | design | accepted |
| [ADR-202608-004](./by-category/project-experience/adr/ADR-202608-004-observability-adapter.md) | L2 可观测性适配组件设计决策 — 本地结构化日志优先, 渐进式演进 | L1,L2 | design | accepted |
| [ADR-202608-005](./by-category/project-experience/adr/ADR-202608-005-credential-management.md) | L2 凭据管理通用化 — 文件存储 + SecretRef 引用 + 标准生命周期 | L1,L2 | design | accepted |
| [ADR-202608-006](./by-category/project-experience/adr/ADR-202608-006-persistence-adapter.md) | L2 持久化适配组件设计决策 — SQLite + Repository 模式 + 版本化迁移 | L2,L3,L4 | design | accepted |
| [ADR-202608-007](./by-category/project-experience/adr/ADR-202608-007-config-management.md) | L2 配置管理组件设计决策 — 治理封装而非重新实现 | L1,L2 | manage | accepted |
| [ADR-202608-008](./by-category/project-experience/adr/ADR-202608-008-tool-policy-governance.md) | L2 工具策略治理 — 「允许」与「可用」分离审计 | L1,L2 | manage | accepted |
| [ADR-202608-009](./by-category/project-experience/adr/ADR-202608-009-memory-embedding-provider.md) | L2 记忆语义检索 — 本地 GGUF embedding 为主 provider | L1,L2 | design | accepted |
| [ADR-202608-010](./by-category/project-experience/adr/ADR-202608-010-knowledge-base-tooling.md) | L2 知识库工具链组件 — Markdown 解析/索引/三维查询/schema 治理 | L2 | develop | accepted |
| [ADR-202608-011](./by-category/project-experience/adr/ADR-202608-011-unified-error-contract.md) | 统一错误契约 (Unified Error Contract) | L1,L2,L3,L4 | develop | accepted |
| [ADR-202608-012](./by-category/project-experience/adr/ADR-202608-012-agent-runtime-as-variable.md) | Agent 运行时作为可变因素 — 架构范式转换 | L1,L2 | design | accepted |
| [ADR-202608-013](./by-category/project-experience/adr/ADR-202608-013-session-lifecycle-management.md) | L2 会话生命周期管理 | L2 | develop | accepted |
| [ADR-202608-014](./by-category/project-experience/adr/ADR-202608-014-error-auto-handling.md) | L2 错误自动处理(检测→分级→自愈闭环) | L2 | develop | accepted |
| [ADR-202608-015](./by-category/project-experience/adr/ADR-202608-015-dynamic-compaction-model-routing.md) | 上下文压缩模型动态路由 —— 解耦 compaction 与静态配置 | L2 | design | accepted |
| [ADR-202608-016](./by-category/project-experience/adr/ADR-202608-016-office-document-generation.md) | L2 Office 文档生成能力 — Word/Excel/PPT 多库工具链 | L2 | develop | accepted |
| [ADR-202608-017](./by-category/project-experience/adr/ADR-202608-017-bangcle-ppt-template.md) | 将 Bangcle 官方 PPT 模板注册为 L4 专有业务层组件 | L4 | manage | accepted |
| [ADR-202608-018](./by-category/project-experience/adr/ADR-202608-018-context-management.md) | L2 上下文管理 — 两层压缩防线 + 生命周期治理 | L2 | manage | accepted |
| [ADR-202608-019](./by-category/project-experience/adr/ADR-202608-019-sandbox-isolation.md) | L2 沙箱隔离 — Docker 后端 + 加固基线 | L2 | manage | accepted |
| [ADR-202608-020](./by-category/project-experience/adr/ADR-202608-020-model-scheduling.md) | L2 模型调度 — 智能模型路由 + 多级 fallback | L2 | manage | accepted |
| [ADR-202608-021](./by-category/project-experience/adr/ADR-202608-021-system-backup.md) | L2 系统备份 — 每日自动 Git 备份 + 手动备份 | L2 | manage | accepted |
| [ADR-202608-022](./by-category/project-experience/adr/ADR-202608-022-bdms-delivery-center.md) | L4 BDMS 交付中心运营引擎 — 数据采集 + 业务引擎 + 报告生成 | L4 | manage | accepted |
| [ADR-202609-018](./by-category/project-experience/adr/ADR-202609-018-sales-contract-approval.md) | 销售合同审批模块（SCA-001）建设与层级归属 | L4 | manage | accepted |
| [ADR-202609-023](./by-category/project-experience/adr/ADR-202609-023-ocr-digitalization.md) | L2 OCR 文档数字化组件（OCR-001）建设 | L2 | manage | accepted |
| [ADR-202609-024](./by-category/project-experience/adr/ADR-202609-024-session-isolation-sharing.md) | L2 会话隔离与共享 — 跨会话状态协作机制 | L2 | design | accepted |
| [ADR-202609-025](./by-category/project-experience/adr/ADR-202609-025-delivery-management-framework.md) | L3 通用交付管理框架设计（DMS-Framework） | L3,L4 | manage | accepted |
| [ADR-202609-026](./by-category/project-experience/adr/ADR-202609-026-personal-finance-framework-L3.md) | L3 家庭及个人理财通用框架（FIN）建设与层级归属 | L3,L4 | manage | accepted |
| [ADR-202609-027](./by-category/project-experience/adr/ADR-202609-027-fin-l4-system-design.md) | FIN-L4 家庭理财管理系统 — 架构决策 | L4 | design | accepted |
| [ADR-202609-028](./by-category/project-experience/adr/ADR-202609-028-l0-installation-layer.md) | L0 系统安装层设计 | L0 | manage | accepted |
| [ADR-202609-029](./by-category/project-experience/adr/ADR-202609-029-l3-office-business-dimension.md) | L3 Office 业务维度设计 — 通用知识 + 模板 + 角色 | L3 | develop | accepted |
| [ADR-202610-035](./by-category/project-experience/adr/ADR-202610-035-prompt-rule-system.md) | Agent Prompt 规则体系（P0-P3 纵切层）与应答契约治理 | L0,L1,L2,L3,L4 | develop | accepted |
| [ADR-202611-036](./by-category/project-experience/adr/ADR-202611-036-session-boundary-guard.md) | 会话边界护栏 — 跨会话工具调用的机制性拦截 | L2 | design | accepted |
| [EXP-20260821-001](./by-category/project-experience/correct/EXP-20260821-001-tavily-tools-also-allow.md) | Tavily plugin 显式工具通过 tools.alsoAllow 解锁（绕过 tools.profile=coding 的 deny） | L1,L2 | develop | active |
| [EXP-20260821-002](./by-category/project-experience/correct/EXP-20260821-002-github-file-credential-helper.md) | GitHub token 用 file-based credential helper 配置（避免明文入 git config） | L2 | develop | active |
| [EXP-20260821-003](./by-category/project-experience/correct/EXP-20260821-003-compaction-model-delegation.md) | 跨模型会话溢出死锁 — 用 compaction.model 委托大 ctx 模型解压 | L1 | manage | superseded |
| [EXP-20260822-004](./by-category/project-experience/correct/EXP-20260822-004-context-window-empirical-probe.md) | contextWindow 实测法 — 二分探边界定官方声明的真实上限 | L1 | manage | active |
| [EXP-20260822-005](./by-category/project-experience/correct/EXP-20260822-005-cron-delivery-pollutes-status.md) | cron delivery 失败会污染 job 状态 — 无 channel 环境须设 delivery.mode=none | L1,L2 | manage | active |
| [EXP-20260822-006](./by-category/project-experience/correct/EXP-20260822-006-wecom-aibot-cannot-push-proactively.md) | WeCom aibot 单聊只能应答不能主动推送（93006） | L1,L2 | manage | active |
| [EXP-20260823-007](./by-category/project-experience/correct/EXP-20260823-007-plugin-declares-compat-but-imports-missing-sdk-subpath.md) | 第三方 channel 插件声明兼容却 import 不存在的 SDK 入口 | L1,L2 | manage | active |
| [EXP-20260823-008](./by-category/project-experience/correct/EXP-20260823-008-kb-phase3-evaluation.md) | 知识库阶段 3 启动评估 — 用工具链实测替代主观判断，结论为暂缓自建 | L2 | design | active |
| [EXP-20260823-009](./by-category/project-experience/correct/EXP-20260823-009-review-selective-citation-and-drift-taxonomy.md) | 建设期全盘 review — 选择性引用官方文档导致 ADR 核心论证错误 | L1,L2 | manage | active |
| [EXP-20260823-010](./by-category/project-experience/correct/EXP-20260823-010-heuristics-instead-of-evidence.md) | 用启发式代替证据 — 记录造假、dry-run 幻觉、局部检查三种同源错误 | L1,L2 | manage | active |
| [EXP-20260824-011](./by-category/project-experience/correct/EXP-20260824-011-catalog-is-not-entitlement.md) | 平台目录 ≠ 当前套餐权限 — 邻近信息源代替权威源的第三次同源错误 | L1,L2 | manage | active |
| [EXP-20260824-012](./by-category/project-experience/correct/EXP-20260824-012-kb-phase3-readiness.md) | 知识库阶段 3 就绪度 — 补齐六项子能力，但拒绝人为凑触发条件 | L2 | design | active |
| [EXP-20260901-018](./by-category/project-experience/correct/EXP-20260901-018-ppt-capability-deep-research.md) | PPT 生成能力深度调研 — pptxgenjs 高级能力边界 + 业界对比 | L4 | manage | active |
| [EXP-20260902-001](./by-category/project-experience/correct/EXP-20260902-001-contract-approval-skill.md) | Subagent 输出截断问题的规避方案 | L2 | manage | — |
| [EXP-20260903-001](./by-category/project-experience/correct/EXP-20260903-001-ocr-coordinate-system.md) | OCR 坐标系统一陷阱：DPI 不一致导致 bbox 偏移 | L3 | develop | active |
| [EXP-20260903-002](./by-category/project-experience/correct/EXP-20260903-002-audit-scope-filter.md) | 合同审核 scope 防误报：给审核规则加上"位置意识" | L4 | develop | active |
| [EXP-20260903-006](./by-category/project-experience/correct/EXP-20260903-006-dms-framework-phase1.md) | DMS 框架 Phase 1 核心引擎建设经验 | L3 | manage | — |
| [EXP-20260903-007](./by-category/project-experience/correct/EXP-20260903-007-dms-framework-phase2.md) | DMS 框架 Phase 2 通用模块建设经验 | L3 | manage | — |
| [EXP-20260903-008](./by-category/project-experience/correct/EXP-20260903-008-dms-framework-phase3.md) | DMS 框架 Phase 3 知识库建设经验 | L3 | manage | — |
| [EXP-20260903-009](./by-category/project-experience/correct/EXP-20260903-009-dms-framework-phase4.md) | DMS 框架 Phase 4 端到端验证经验 | L3 | manage | — |
| [EXP-20260903-010](./by-category/project-experience/correct/EXP-20260903-010-dms-framework-l3-complete.md) | DMS Framework L3 Complete | L3 | manage | — |
| [EXP-20260915-013](./by-category/project-experience/correct/EXP-20260915-013-double-entry-bookkeeping-for-family.md) | 借贷记账法在家庭理财中的落地实践 | L4 | manage | active |
| [EXP-20260915-014](./by-category/project-experience/correct/EXP-20260915-014-decimal-precision-finance.md) | 财务系统的浮点精度陷阱 — Decimal 全链路实践 | L4 | manage | active |
| [EXP-20260915-015](./by-category/project-experience/correct/EXP-20260915-015-bank-statement-import-4-formats.md) | 银行流水导入的 4 格式适配实战（招行/工行/支付宝/微信） | L4 | manage | active |
| [EXP-20260915-016](./by-category/project-experience/correct/EXP-20260915-016-web-ui-component-library.md) | L2+L4 分层 Web UI 组件库的构建经验 | L2,L4 | manage | active |
| [EXP-20260915-020](./by-category/project-experience/correct/EXP-20260915-020-dms-module-registry-capability.md) | DMS 能力卡片：模块注册引擎 (ModuleRegistry) | L3 | manage | — |
| [EXP-20260915-021](./by-category/project-experience/correct/EXP-20260915-021-dms-state-machine-capability.md) | DMS 能力卡片：状态机引擎 (StateMachineEngine) | L3 | manage | — |
| [EXP-20260915-022](./by-category/project-experience/correct/EXP-20260915-022-dms-raci-capability.md) | DMS 能力卡片：RACI 职责矩阵引擎 (RACIEngine) | L3 | manage | — |
| [EXP-20260915-023](./by-category/project-experience/correct/EXP-20260915-023-dms-event-bus-capability.md) | DMS 能力卡片：事件总线 (EventBus) | L3 | manage | — |
| [EXP-20260915-024](./by-category/project-experience/correct/EXP-20260915-024-dms-cli-usage-guide.md) | DMS CLI 使用指南 | L3 | manage | — |
| [EXP-20260915-025](./by-category/project-experience/correct/EXP-20260915-025-dms-best-practices.md) | DMS 框架最佳实践与扩展指南 | L3 | manage | — |
| [EXP-20261003-001](./by-category/project-experience/correct/EXP-20261003-001-48h-ops-retrospective.md) | 48小时运维复盘 — 僵尸任务/Cron污染/DB损坏/凭据丢失 | L1,L2 | manage | active |
| [EXP-20261112-001](./oa-project-implementation-workflows.md) | Bangcle OA 项目实施管理流程 —— 三类流程结构固化 | L4 | manage | — |
| [EXP-20261118-001](./oa-contract-review-workflow.md) | Bangcle OA 销售合同审核流程 —— 流程结构固化 | L4 | manage | — |
| [FIN-000](./by-category/business/finance/README.md) | 家庭理财维度索引 | — | manage | — |
| [FIN-KB-001](./by-category/business/finance/knowledge/estate-planning/will-trust.md) | 遗嘱与信托 | — | manage | — |
| [FIN-KB-002](./by-category/business/finance/knowledge/investment/portfolio-allocation.md) | 资产配置策略 | — | manage | — |
| [FIN-KB-003](./by-category/business/finance/knowledge/investment/retirement-planning.md) | 退休规划 | — | manage | — |
| [FIN-KB-004](./by-category/business/finance/knowledge/investment/risk-management.md) | 投资风险管理 | — | manage | — |
| [FIN-KB-005](./by-category/business/finance/knowledge/tax-planning/individual-income-tax.md) | 个人所得税筹划 | — | manage | — |
| [FIN-KB-006](./by-category/business/finance/knowledge/tax-planning/enterprise-tax.md) | 企业税务筹划 | — | manage | — |
| [FIN-KB-007](./by-category/business/finance/knowledge/insurance/life-insurance.md) | 人寿保险配置 | — | manage | — |
| [FIN-KB-008](./by-category/business/finance/knowledge/insurance/health-insurance.md) | 健康保险配置 | — | manage | — |
| [FIN-KB-009](./by-category/business/finance/knowledge/accounting/account-system.md) | 家庭账户体系与记账方法 | — | manage | — |
| [FIN-KB-010](./by-category/business/finance/knowledge/budgeting/budget-management.md) | 家庭预算管理 | — | manage | — |
| [FIN-KB-011](./by-category/business/finance/knowledge/loan/loan-accounting.md) | 贷款核算与还款方式 | — | manage | — |
| [FIN-KB-012](./by-category/business/finance/knowledge/interest-rate/interest-rate-service.md) | 利率服务与实时利率获取 | — | manage | — |
| [FIN-KB-013](./by-category/business/finance/knowledge/debt-optimization/debt-optimization.md) | 家庭债务优化策略 | — | manage | — |
| [FIN-KB-014](./by-category/business/finance/knowledge/financial-health/family-financial-health.md) | 家庭财务健康诊断 | — | manage | — |
| [FIN-R01-AGENTS](./by-category/business/finance/roles/financial-advisor/AGENTS.md) | 理财顾问业务能力 | — | manage | — |
| [FIN-R01-IDENTITY](./by-category/business/finance/roles/financial-advisor/IDENTITY.md) | 理财顾问简介 | — | manage | — |
| [FIN-R01-REF](./by-category/business/finance/roles/financial-advisor/references/README.md) | 理财顾问 — 参考知识索引 | — | manage | — |
| [FIN-R01-SOUL](./by-category/business/finance/roles/financial-advisor/SOUL.md) | 理财顾问人设 | — | manage | — |
| [FIN-R02-AGENTS](./by-category/business/finance/roles/financial-planner/AGENTS.md) | 财务规划师 — 业务能力 | — | manage | — |
| [FIN-R02-IDENTITY](./by-category/business/finance/roles/financial-planner/IDENTITY.md) | 财务规划师 — 简介 | — | manage | — |
| [FIN-R02-REF](./by-category/business/finance/roles/financial-planner/references/README.md) | 财务规划师 — 参考知识索引 | — | manage | — |
| [FIN-R02-SOUL](./by-category/business/finance/roles/financial-planner/SOUL.md) | 财务规划师 — 身份人设 | — | manage | — |
| [FIN-R03-AGENTS](./by-category/business/finance/roles/insurance-advisor/AGENTS.md) | 保险顾问 — 业务能力 | — | manage | — |
| [FIN-R03-IDENTITY](./by-category/business/finance/roles/insurance-advisor/IDENTITY.md) | 保险顾问 — 简介 | — | manage | — |
| [FIN-R03-REF](./by-category/business/finance/roles/insurance-advisor/references/README.md) | 保险顾问 — 参考知识索引 | — | manage | — |
| [FIN-R03-SOUL](./by-category/business/finance/roles/insurance-advisor/SOUL.md) | 保险顾问 — 身份人设 | — | manage | — |
| [IN-001-复式记账与理财](./by-category/industry/personal-finance/IN-001-复式记账与理财.md) | 复式记账法在个人理财中的应用 | L3 | develop | active |
| [IN-002-贷款类型与还款方式](./by-category/industry/personal-finance/IN-002-贷款类型与还款方式.md) | 贷款类型与还款方式全解析 | L3 | develop | active |
| [IN-003-家庭保险配置方法论](./by-category/industry/personal-finance/IN-003-家庭保险配置方法论.md) | 家庭保险配置方法论 | L3 | develop | active |
| [IN-004-资产配置与投资组合](./by-category/industry/personal-finance/IN-004-资产配置与投资组合.md) | 资产配置与投资组合管理 | L3 | develop | active |
| [IN-005-家庭理财规划框架](./by-category/industry/personal-finance/IN-005-家庭理财规划框架.md) | 家庭理财规划完整框架 | L4 | develop | active |
| [KB-L2-001](./by-layer/L2-infrastructure/knowledge/KB-001-css-design-system.md) | CSS 设计系统 | L2 | design | — |
| [KB-L2-002](./by-layer/L2-infrastructure/knowledge/KB-002-dashboard-ui-patterns.md) | 仪表盘数据可视化 UI 模式 | L2 | design | — |
| [KB-L2-003](./by-layer/L2-infrastructure/knowledge/KB-003-micro-interactions.md) | 微交互设计模式 | L2 | design | — |
| [KB-L3-001](./by-layer/L3-generic-business/knowledge/KB-001-finance-dashboard-design.md) | 个人/家庭财务仪表盘设计 | L3 | design | — |
| [KB-L4-001](./by-layer/L4-proprietary-business/knowledge/KB-001-fin-l4-web-ui-implementation.md) | FIN-L4 Web UI 美化实现记录 | L4 | develop | — |
| [METHODOLOGY-000](./by-category/business/methodology/README.md) | L3 建设方法论 | — | manage | — |
| [METHODOLOGY-001](./by-category/business/methodology/dimension-design.md) | 业务维度设计方法 | — | manage | — |
| [METHODOLOGY-002](./by-category/business/methodology/quality-standard.md) | 质量标准与验证 | — | manage | — |
| [METHODOLOGY-003](./by-category/business/methodology/lessons-learned.md) | 建设经验沉淀 | — | manage | — |
| [METHODOLOGY-004](./by-category/business/methodology/role-definition.md) | 角色定义规范 | — | manage | — |
| [METHODOLOGY-005](./by-category/business/methodology/knowledge-authoring.md) | 知识文档编写指南 | — | manage | — |
| [PM-000](./by-category/business/project-management/README.md) | 项目管理维度索引 | — | manage | — |
| [PM-001](./by-category/business/project-management/knowledge/pmbok-8th/principles.md) | PMBOK 8th：6 条项目管理原则 | — | manage | — |
| [PM-002](./by-category/business/project-management/knowledge/pmbok-8th/processes.md) | PMBOK 8th：40 个过程概览 | — | manage | — |
| [PM-003](./by-category/business/project-management/knowledge/pmbok-8th/performance-domains.md) | PMBOK 8th：7 个绩效域 | — | manage | — |
| [PM-004](./by-category/business/project-management/knowledge/pmbok-8th/tailoring.md) | PMBOK 8th：方法裁剪指南 | — | manage | — |
| [PM-005](./by-category/business/project-management/knowledge/agile/user-stories.md) | 用户故事编写指南 | — | manage | — |
| [PM-006](./by-category/business/project-management/knowledge/risk-management/qualitative-analysis.md) | 风险定性分析 | — | manage | — |
| [PM-007](./by-category/business/project-management/knowledge/risk-management/response-strategies.md) | 风险应对策略与实施 | — | manage | — |
| [PM-008](./by-category/business/project-management/knowledge/stakeholder-management/engagement-plan.md) | 干系人参与计划 | — | manage | — |
| [PM-009](./by-category/business/project-management/knowledge/stakeholder-management/communication-plan.md) | 项目沟通管理计划 | — | manage | — |
| [PM-010](./by-category/business/project-management/knowledge/agile/scrum-guide.md) | Scrum 指南要点 | — | manage | — |
| [PM-011](./by-category/business/project-management/knowledge/agile/kanban.md) | 看板方法（Kanban） | — | manage | — |
| [PM-012](./by-category/business/project-management/knowledge/agile/hybrid.md) | 混合项目管理方法 | — | manage | — |
| [PM-013](./by-category/business/project-management/knowledge/risk-management/risk-register.md) | 风险管理：风险登记册 | — | manage | — |
| [PM-014](./by-category/business/project-management/knowledge/stakeholder-management/identification.md) | 干系人识别与参与 | — | manage | — |
| [PM-R01-AGENTS](./by-category/business/project-management/roles/project-manager/AGENTS.md) | 项目经理 — 业务能力 | — | manage | — |
| [PM-R01-IDENTITY](./by-category/business/project-management/roles/project-manager/IDENTITY.md) | 项目经理 — 简介 | — | manage | — |
| [PM-R01-REF](./by-category/business/project-management/roles/project-manager/references/README.md) | 项目经理 — 参考知识索引 | — | manage | — |
| [PM-R01-SOUL](./by-category/business/project-management/roles/project-manager/SOUL.md) | 项目经理 — 身份人设 | — | manage | — |
| [PM-R02-AGENTS](./by-category/business/project-management/roles/scrum-master/AGENTS.md) | Scrum Master — 业务能力 | — | manage | — |
| [PM-R02-IDENTITY](./by-category/business/project-management/roles/scrum-master/IDENTITY.md) | Scrum Master — 简介 | — | manage | — |
| [PM-R02-REF](./by-category/business/project-management/roles/scrum-master/references/README.md) | Scrum Master — 参考知识索引 | — | manage | — |
| [PM-R02-SOUL](./by-category/business/project-management/roles/scrum-master/SOUL.md) | Scrum Master — 身份人设 | — | manage | — |
| [PM-R03-AGENTS](./by-category/business/project-management/roles/product-owner/AGENTS.md) | 产品负责人 — 业务能力 | — | manage | — |
| [PM-R03-IDENTITY](./by-category/business/project-management/roles/product-owner/IDENTITY.md) | 产品负责人 — 简介 | — | manage | — |
| [PM-R03-REF](./by-category/business/project-management/roles/product-owner/references/README.md) | 产品负责人 — 参考知识索引 | — | manage | — |
| [PM-R03-SOUL](./by-category/business/project-management/roles/product-owner/SOUL.md) | 产品负责人 — 身份人设 | — | manage | — |
| [PM-R04-AGENTS](./by-category/business/project-management/roles/project-sponsor/AGENTS.md) | 项目发起人 — 业务能力 | — | manage | — |
| [PM-R04-IDENTITY](./by-category/business/project-management/roles/project-sponsor/IDENTITY.md) | 项目发起人 — 简介 | — | manage | — |
| [PM-R04-REF](./by-category/business/project-management/roles/project-sponsor/references/README.md) | 项目发起人 — 参考知识索引 | — | manage | — |
| [PM-R04-SOUL](./by-category/business/project-management/roles/project-sponsor/SOUL.md) | 项目发起人 — 身份人设 | — | manage | — |
| [as-customer-success](./by-category/business/after-sales/knowledge/customer-success.md) | 客户成功 | — | — | — |
| [as-incident-management](./by-category/business/after-sales/knowledge/incident-management.md) | 事件管理 | — | — | — |
| [as-itil4-service-management](./by-category/business/after-sales/knowledge/itil4-service-management.md) | ITIL 4 服务管理 | — | — | — |
| [as-role-customer-support-engineer-AGENTS](./by-category/business/after-sales/roles/customer-support-engineer/AGENTS.md) | 客户支持工程师业务能力 | — | — | — |
| [as-role-customer-support-engineer-IDENTITY](./by-category/business/after-sales/roles/customer-support-engineer/IDENTITY.md) | 客户支持工程师简介 | — | — | — |
| [as-role-customer-support-engineer-SOUL](./by-category/business/after-sales/roles/customer-support-engineer/SOUL.md) | 客户支持工程师人设 | — | — | — |
| [as-sla-management](./by-category/business/after-sales/knowledge/sla-management.md) | SLA 管理 | — | — | — |
| [cbe-brand-globalization](./by-category/business/cross-border-ecommerce/knowledge/brand-globalization.md) | 品牌出海与 DTC 独立站 | — | — | — |
| [cbe-cross-border-compliance](./by-category/business/cross-border-ecommerce/knowledge/cross-border-compliance.md) | 跨境合规与税务 | — | — | — |
| [cbe-international-logistics](./by-category/business/cross-border-ecommerce/knowledge/international-logistics.md) | 国际物流与海外仓 | — | — | — |
| [cbe-multi-platform-operations](./by-category/business/cross-border-ecommerce/knowledge/multi-platform-operations.md) | 多平台运营策略 | — | — | — |
| [cbe-product-selection](./by-category/business/cross-border-ecommerce/knowledge/product-selection.md) | 选品策略与市场调研 | — | — | — |
| [cbe-role-cross-border-ecommerce-operator-AGENTS](./by-category/business/cross-border-ecommerce/roles/cross-border-ecommerce-operator/AGENTS.md) | 跨境电商运营专家业务能力 | — | — | — |
| [cbe-role-cross-border-ecommerce-operator-IDENTITY](./by-category/business/cross-border-ecommerce/roles/cross-border-ecommerce-operator/IDENTITY.md) | 跨境电商运营专家简介 | — | — | — |
| [cbe-role-cross-border-ecommerce-operator-SOUL](./by-category/business/cross-border-ecommerce/roles/cross-border-ecommerce-operator/SOUL.md) | 跨境电商运营专家人设 | — | — | — |
| [cm-amendment](./by-category/business/contract-management/knowledge/clm-lifecycle/06-amendment.md) | 合同变更与补充协议 | — | — | — |
| [cm-anti-corruption](./by-category/business/contract-management/knowledge/compliance/anti-corruption.md) | 反腐败与商业合规 | — | — | — |
| [cm-approval](./by-category/business/contract-management/knowledge/clm-lifecycle/04-approval.md) | 合同审批与签署 | — | — | — |
| [cm-chinese-contract-law](./by-category/business/contract-management/knowledge/legal-framework/chinese-contract-law.md) | 中国合同法基础 | — | — | — |
| [cm-closure](./by-category/business/contract-management/knowledge/clm-lifecycle/07-closure.md) | 合同终止与归档 | — | — | — |
| [cm-data-privacy](./by-category/business/contract-management/knowledge/compliance/data-privacy.md) | 数据隐私与合同 | — | — | — |
| [cm-dispute-resolution](./by-category/business/contract-management/knowledge/compliance/dispute-resolution.md) | 争议解决条款 | — | — | — |
| [cm-drafting](./by-category/business/contract-management/knowledge/clm-lifecycle/02-drafting.md) | 合同起草与模板管理 | — | — | — |
| [cm-execution](./by-category/business/contract-management/knowledge/clm-lifecycle/05-execution.md) | 合同履行与监控 | — | — | — |
| [cm-intake-request](./by-category/business/contract-management/knowledge/clm-lifecycle/01-intake-request.md) | CLM 阶段 1：需求受理与分类 | — | — | — |
| [cm-intellectual-property](./by-category/business/contract-management/knowledge/legal-framework/intellectual-property.md) | 知识产权与合同 | — | — | — |
| [cm-international-contract-law](./by-category/business/contract-management/knowledge/legal-framework/international-contract-law.md) | 国际合同法基础 | — | — | — |
| [cm-negotiation](./by-category/business/contract-management/knowledge/clm-lifecycle/03-negotiation.md) | 合同谈判与修订 | — | — | — |
| [cm-role-contract-manager-AGENTS](./by-category/business/contract-management/roles/contract-manager/AGENTS.md) | 合同经理 — 业务能力 | — | — | — |
| [cm-role-contract-manager-IDENTITY](./by-category/business/contract-management/roles/contract-manager/IDENTITY.md) | 合同经理 — 简介 | — | — | — |
| [cm-role-contract-manager-SOUL](./by-category/business/contract-management/roles/contract-manager/SOUL.md) | 合同经理 — 身份人设 | — | — | — |
| [cm-role-legal-reviewer-AGENTS](./by-category/business/contract-management/roles/legal-reviewer/AGENTS.md) | 法务审查员 — 业务能力 | — | — | — |
| [cm-role-legal-reviewer-IDENTITY](./by-category/business/contract-management/roles/legal-reviewer/IDENTITY.md) | 法务审查员 — 简介 | — | — | — |
| [cm-role-legal-reviewer-SOUL](./by-category/business/contract-management/roles/legal-reviewer/SOUL.md) | 法务审查员 — 身份人设 | — | — | — |
| [impl-change-management](./by-category/business/implementation/knowledge/change-management.md) | 变革管理 | — | — | — |
| [impl-data-migration](./by-category/business/implementation/knowledge/data-migration.md) | 数据迁移 | — | — | — |
| [impl-deployment-methodology](./by-category/business/implementation/knowledge/deployment-methodology.md) | 实施方法论与部署策略 | — | — | — |
| [impl-ones-system-overview](./by-category/business/implementation/knowledge/ones-system-overview.md) | ONES 研发管理系统总览 | — | — | — |
| [impl-role-implementation-engineer-AGENTS](./by-category/business/implementation/roles/implementation-engineer/AGENTS.md) | 实施工程师业务能力 | — | — | — |
| [impl-role-implementation-engineer-IDENTITY](./by-category/business/implementation/roles/implementation-engineer/IDENTITY.md) | 实施工程师简介 | — | — | — |
| [impl-role-implementation-engineer-SOUL](./by-category/business/implementation/roles/implementation-engineer/SOUL.md) | 实施工程师人设 | — | — | — |
| [impl-user-training](./by-category/business/implementation/knowledge/user-training.md) | 用户培训 | — | — | — |
| [l2-role-frontend-engineer-AGENTS](./by-layer/L2-infrastructure/roles/frontend-engineer/AGENTS.md) | 前端工程师业务能力 | — | — | — |
| [l2-role-frontend-engineer-IDENTITY](./by-layer/L2-infrastructure/roles/frontend-engineer/IDENTITY.md) | 前端工程师简介 | — | — | — |
| [l2-role-frontend-engineer-SOUL](./by-layer/L2-infrastructure/roles/frontend-engineer/SOUL.md) | 前端工程师人设 | — | — | — |
| [saas-api-ecosystem](./by-category/business/saas-development/06-integration-marketplace/saas-api-ecosystem.md) | Open API 生态与开发者平台 SOP | — | — | active |
| [saas-billing-architecture](./by-category/business/saas-development/03-billing-subscription/saas-billing-architecture.md) | 订阅计费引擎架构设计 SOP | — | — | active |
| [saas-billing-dunning-collection](./by-category/business/saas-development/03-billing-subscription/saas-billing-dunning-collection.md) | 催收与逾期账款管理 SOP | — | — | active |
| [saas-billing-invoice-tax](./by-category/business/saas-development/03-billing-subscription/saas-billing-invoice-tax.md) | 发票管理与税务计算 SOP | — | — | active |
| [saas-billing-proration-upgrade-downgrade](./by-category/business/saas-development/03-billing-subscription/saas-billing-proration-upgrade-downgrade.md) | 按比例计费与升降级 SOP | — | — | active |
| [saas-billing-reconciliation](./by-category/business/saas-development/03-billing-subscription/saas-billing-reconciliation.md) | 财务对账与收入确认 SOP | — | — | active |
| [saas-cs-churn-prediction](./by-category/business/saas-development/08-customer-success/saas-cs-churn-prediction.md) | 客户流失预警与挽留 SOP | — | — | active |
| [saas-cs-health-score](./by-category/business/saas-development/08-customer-success/saas-cs-health-score.md) | 客户健康分体系 SOP | — | — | active |
| [saas-cs-onboarding-playbook](./by-category/business/saas-development/08-customer-success/saas-cs-onboarding-playbook.md) | 客户 Onboarding 与首周体验 SOP | — | — | active |
| [saas-cs-renewal-expansion](./by-category/business/saas-development/08-customer-success/saas-cs-renewal-expansion.md) | 续约管理与增购扩展 SOP | — | — | active |
| [saas-data-backup-recovery](./by-category/business/saas-development/04-multi-tenant-data/saas-data-backup-recovery.md) | 多租户数据备份与恢复 SOP | — | — | active |
| [saas-data-export-import](./by-category/business/saas-development/04-multi-tenant-data/saas-data-export-import.md) | 租户数据导入导出 SOP | — | — | active |
| [saas-data-isolation-audit](./by-category/business/saas-development/04-multi-tenant-data/saas-data-isolation-audit.md) | 多租户数据隔离审计 SOP | — | — | active |
| [saas-data-sharding-strategy](./by-category/business/saas-development/04-multi-tenant-data/saas-data-sharding-strategy.md) | 多租户数据分片策略 SOP | — | — | active |
| [saas-iam-audit-logging](./by-category/business/saas-development/05-identity-access/saas-iam-audit-logging.md) | 身份与访问审计日志 SOP | — | — | active |
| [saas-iam-mfa-passwordless](./by-category/business/saas-development/05-identity-access/saas-iam-mfa-passwordless.md) | 多因素认证与无密码登录 SOP | — | — | active |
| [saas-iam-rbac-abac](./by-category/business/saas-development/05-identity-access/saas-iam-rbac-abac.md) | RBAC 与 ABAC 权限模型设计 SOP | — | — | active |
| [saas-iam-scim-provisioning](./by-category/business/saas-development/05-identity-access/saas-iam-scim-provisioning.md) | SCIM 用户自动配置 SOP | — | — | active |
| [saas-iam-sso-saml-oidc](./by-category/business/saas-development/05-identity-access/saas-iam-sso-saml-oidc.md) | 企业 SSO 集成 SOP（SAML / OIDC） | — | — | active |
| [saas-integration-zapier-make](./by-category/business/saas-development/06-integration-marketplace/saas-integration-zapier-make.md) | 无代码集成平台对接 SOP（Zapier / Make 等） | — | — | active |
| [saas-marketplace-listing](./by-category/business/saas-development/06-integration-marketplace/saas-marketplace-listing.md) | 应用市场上架与合作伙伴 SOP | — | — | active |
| [saas-ops-capacity-planning](./by-category/business/saas-development/07-operations-reliability/saas-ops-capacity-planning.md) | 容量规划与弹性伸缩 SOP | — | — | active |
| [saas-ops-incident-response](./by-category/business/saas-development/07-operations-reliability/saas-ops-incident-response.md) | 故障响应与应急处理 SOP | — | — | active |
| [saas-ops-monitoring-alerting](./by-category/business/saas-development/07-operations-reliability/saas-ops-monitoring-alerting.md) | 监控告警体系建设 SOP | — | — | active |
| [saas-ops-sla-management](./by-category/business/saas-development/07-operations-reliability/saas-ops-sla-management.md) | SLA 管理与可用性保障 SOP | — | — | active |
| [saas-ops-status-page](./by-category/business/saas-development/07-operations-reliability/saas-ops-status-page.md) | Status Page 运维与客户沟通 SOP | — | — | active |
| [saas-pm-feature-launch-plg](./by-category/business/saas-development/01-product-management/saas-pm-feature-launch-plg.md) | PLG 功能启动与增长实验 SOP | — | — | active |
| [saas-pm-metrics-dashboard](./by-category/business/saas-development/01-product-management/saas-pm-metrics-dashboard.md) | SaaS 产品指标体系与数据看板 SOP | — | — | active |
| [saas-pm-prd-template](./by-category/business/saas-development/01-product-management/saas-pm-prd-template.md) | SaaS 产品需求文档（PRD）模板与编写规范 | — | — | active |
| [saas-pm-release-management](./by-category/business/saas-development/01-product-management/saas-pm-release-management.md) | SaaS 版本发布管理 SOP | — | — | active |
| [saas-pm-requirement-triage](./by-category/business/saas-development/01-product-management/saas-pm-requirement-triage.md) | SaaS 需求收集与分级处理 SOP | — | — | active |
| [saas-pm-roadmap-framework](./by-category/business/saas-development/01-product-management/saas-pm-roadmap-framework.md) | SaaS 产品路线图制定框架 | — | — | active |
| [saas-pricing-enterprise-negotiation](./by-category/business/saas-development/10-pricing-packaging/saas-pricing-enterprise-negotiation.md) | 企业客户定价与谈判 SOP | — | — | active |
| [saas-pricing-experimentation](./by-category/business/saas-development/10-pricing-packaging/saas-pricing-experimentation.md) | 定价实验与迭代优化 SOP | — | — | active |
| [saas-pricing-packaging-design](./by-category/business/saas-development/10-pricing-packaging/saas-pricing-packaging-design.md) | 定价与套餐设计 SOP | — | — | active |
| [saas-pricing-value-metrics](./by-category/business/saas-development/10-pricing-packaging/saas-pricing-value-metrics.md) | 价值度量与 PLG 转化 SOP | — | — | active |
| [saas-sec-data-privacy](./by-category/business/saas-development/09-security-compliance/saas-sec-data-privacy.md) | 数据安全与隐私保护 SOP | — | — | active |
| [saas-sec-pentest-vuln-mgmt](./by-category/business/saas-development/09-security-compliance/saas-sec-pentest-vuln-mgmt.md) | 渗透测试与漏洞管理 SOP | — | — | active |
| [saas-sec-sdlc](./by-category/business/saas-development/09-security-compliance/saas-sec-sdlc.md) | 安全开发生命周期（SDL）SOP | — | — | active |
| [saas-sec-soc2-gdpr-dengbao](./by-category/business/saas-development/09-security-compliance/saas-sec-soc2-gdpr-dengbao.md) | 安全合规框架总览（SOC 2 / GDPR / 等保） | — | — | active |
| [saas-tenant-isolation-models](./by-category/business/saas-development/02-tenant-architecture/saas-tenant-isolation-models.md) | 多租户隔离模型选型与设计 SOP | — | — | active |
| [saas-tenant-lifecycle](./by-category/business/saas-development/02-tenant-architecture/saas-tenant-lifecycle.md) | 租户生命周期管理 SOP | — | — | active |
| [saas-tenant-migration](./by-category/business/saas-development/02-tenant-architecture/saas-tenant-migration.md) | 租户跨环境迁移与升级 SOP | — | — | active |
| [saas-tenant-noisy-neighbor](./by-category/business/saas-development/02-tenant-architecture/saas-tenant-noisy-neighbor.md) | 多租户性能噪声（Noisy Neighbor）治理 SOP | — | — | active |
| [saas-tenant-onboarding-architecture](./by-category/business/saas-development/02-tenant-architecture/saas-tenant-onboarding-architecture.md) | 租户自动化开通与初始化架构 SOP | — | — | active |
| [saas-webhook-integration](./by-category/business/saas-development/06-integration-marketplace/saas-webhook-integration.md) | Webhook 事件通知 SOP | — | — | active |
| [swd-api-design-backend-dev](./by-category/business/software-development/knowledge/backend-dev/api-design.md) | API 设计 | — | — | — |
| [swd-api-design-system-architecture](./by-category/business/software-development/knowledge/system-architecture/api-design.md) | API 设计 | — | — | — |
| [swd-api-testing](./by-category/business/software-development/knowledge/testing/api-testing.md) | API 测试 | — | — | — |
| [swd-architectural-patterns](./by-category/business/software-development/knowledge/system-architecture/architectural-patterns.md) | 架构模式 | — | — | — |
| [swd-automation-testing](./by-category/business/software-development/knowledge/testing/automation-testing.md) | 自动化测试 | — | — | — |
| [swd-backend-security](./by-category/business/software-development/knowledge/backend-dev/backend-security.md) | 后端安全 | — | — | — |
| [swd-backend-testing](./by-category/business/software-development/knowledge/backend-dev/backend-testing.md) | 后端测试 | — | — | — |
| [swd-bi-analytics](./by-category/business/software-development/knowledge/data-engineering/bi-analytics.md) | BI 分析与指标体系 | — | — | — |
| [swd-cicd-pipelines](./by-category/business/software-development/knowledge/devops-sre/cicd-pipelines.md) | CI/CD 流水线 | — | — | — |
| [swd-compliance](./by-category/business/software-development/knowledge/security-engineering/compliance.md) | 合规体系 | — | — | — |
| [swd-containerization](./by-category/business/software-development/knowledge/devops-sre/containerization.md) | 容器化与编排 | — | — | — |
| [swd-data-security](./by-category/business/software-development/knowledge/security-engineering/data-security.md) | 数据安全 | — | — | — |
| [swd-data-warehousing](./by-category/business/software-development/knowledge/data-engineering/data-warehousing.md) | 数据仓库与数据建模 | — | — | — |
| [swd-database-design](./by-category/business/software-development/knowledge/backend-dev/database-design.md) | 数据库设计 | — | — | — |
| [swd-ddd](./by-category/business/software-development/knowledge/system-architecture/ddd.md) | 领域驱动设计（DDD） | — | — | — |
| [swd-etl-pipelines](./by-category/business/software-development/knowledge/data-engineering/etl-pipelines.md) | ETL/ELT 数据管线 | — | — | — |
| [swd-frontend-engineering](./by-category/business/software-development/knowledge/frontend-dev/frontend-engineering.md) | 前端工程化 | — | — | — |
| [swd-frontend-performance](./by-category/business/software-development/knowledge/frontend-dev/frontend-performance.md) | 前端性能优化 | — | — | — |
| [swd-infrastructure-as-code](./by-category/business/software-development/knowledge/devops-sre/infrastructure-as-code.md) | 基础设施即代码（IaC） | — | — | — |
| [swd-microservices-backend-dev](./by-category/business/software-development/knowledge/backend-dev/microservices.md) | 微服务架构 | — | — | — |
| [swd-microservices-system-architecture](./by-category/business/software-development/knowledge/system-architecture/microservices.md) | 微服务设计 | — | — | — |
| [swd-monitoring-observability](./by-category/business/software-development/knowledge/devops-sre/monitoring-observability.md) | 监控与可观测性 | — | — | — |
| [swd-owasp-top10](./by-category/business/software-development/knowledge/security-engineering/owasp-top10.md) | OWASP Top 10 威胁与防护 | — | — | — |
| [swd-performance-testing](./by-category/business/software-development/knowledge/testing/performance-testing.md) | 性能测试 | — | — | — |
| [swd-prd](./by-category/business/software-development/knowledge/product-design/prd.md) | 产品需求文档（PRD） | — | — | — |
| [swd-product-strategy](./by-category/business/software-development/knowledge/product-design/product-strategy.md) | 产品策略 | — | — | — |
| [swd-react-ecosystem](./by-category/business/software-development/knowledge/frontend-dev/react-ecosystem.md) | React 生态体系 | — | — | — |
| [swd-requirement-analysis](./by-category/business/software-development/knowledge/product-design/requirement-analysis.md) | 需求分析 | — | — | — |
| [swd-role-backend-engineer-AGENTS](./by-category/business/software-development/roles/backend-engineer/AGENTS.md) | 后端工程师业务能力 | — | — | — |
| [swd-role-backend-engineer-IDENTITY](./by-category/business/software-development/roles/backend-engineer/IDENTITY.md) | 后端工程师简介 | — | — | — |
| [swd-role-backend-engineer-SOUL](./by-category/business/software-development/roles/backend-engineer/SOUL.md) | 后端工程师人设 | — | — | — |
| [swd-role-data-engineer-AGENTS](./by-category/business/software-development/roles/data-engineer/AGENTS.md) | 数据工程师业务能力 | — | — | — |
| [swd-role-data-engineer-IDENTITY](./by-category/business/software-development/roles/data-engineer/IDENTITY.md) | 数据工程师简介 | — | — | — |
| [swd-role-data-engineer-SOUL](./by-category/business/software-development/roles/data-engineer/SOUL.md) | 数据工程师人设 | — | — | — |
| [swd-role-devops-engineer-AGENTS](./by-category/business/software-development/roles/devops-engineer/AGENTS.md) | DevOps 工程师业务能力 | — | — | — |
| [swd-role-devops-engineer-IDENTITY](./by-category/business/software-development/roles/devops-engineer/IDENTITY.md) | DevOps 工程师简介 | — | — | — |
| [swd-role-devops-engineer-SOUL](./by-category/business/software-development/roles/devops-engineer/SOUL.md) | DevOps 工程师人设 | — | — | — |
| [swd-role-frontend-engineer-AGENTS](./by-category/business/software-development/roles/frontend-engineer/AGENTS.md) | 前端工程师业务能力 | — | — | — |
| [swd-role-frontend-engineer-IDENTITY](./by-category/business/software-development/roles/frontend-engineer/IDENTITY.md) | 前端工程师简介 | — | — | — |
| [swd-role-frontend-engineer-SOUL](./by-category/business/software-development/roles/frontend-engineer/SOUL.md) | 前端工程师人设 | — | — | — |
| [swd-role-product-manager-AGENTS](./by-category/business/software-development/roles/product-manager/AGENTS.md) | 产品经理业务能力 | — | — | — |
| [swd-role-product-manager-IDENTITY](./by-category/business/software-development/roles/product-manager/IDENTITY.md) | 产品经理简介 | — | — | — |
| [swd-role-product-manager-SOUL](./by-category/business/software-development/roles/product-manager/SOUL.md) | 产品经理人设 | — | — | — |
| [swd-role-qa-engineer-AGENTS](./by-category/business/software-development/roles/qa-engineer/AGENTS.md) | QA 工程师业务能力 | — | — | — |
| [swd-role-qa-engineer-IDENTITY](./by-category/business/software-development/roles/qa-engineer/IDENTITY.md) | QA 工程师简介 | — | — | — |
| [swd-role-qa-engineer-SOUL](./by-category/business/software-development/roles/qa-engineer/SOUL.md) | QA 工程师人设 | — | — | — |
| [swd-role-security-engineer-AGENTS](./by-category/business/software-development/roles/security-engineer/AGENTS.md) | 安全工程师业务能力 | — | — | — |
| [swd-role-security-engineer-IDENTITY](./by-category/business/software-development/roles/security-engineer/IDENTITY.md) | 安全工程师简介 | — | — | — |
| [swd-role-security-engineer-SOUL](./by-category/business/software-development/roles/security-engineer/SOUL.md) | 安全工程师人设 | — | — | — |
| [swd-role-software-architect-AGENTS](./by-category/business/software-development/roles/software-architect/AGENTS.md) | 软件架构师业务能力 | — | — | — |
| [swd-role-software-architect-IDENTITY](./by-category/business/software-development/roles/software-architect/IDENTITY.md) | 软件架构师简介 | — | — | — |
| [swd-role-software-architect-SOUL](./by-category/business/software-development/roles/software-architect/SOUL.md) | 软件架构师人设 | — | — | — |
| [swd-stream-processing](./by-category/business/software-development/knowledge/data-engineering/stream-processing.md) | 实时流处理 | — | — | — |
| [swd-test-strategy](./by-category/business/software-development/knowledge/testing/test-strategy.md) | 测试策略 | — | — | — |
| [swd-user-research](./by-category/business/software-development/knowledge/product-design/user-research.md) | 用户研究方法论 | — | — | — |
| [swd-vue-ecosystem](./by-category/business/software-development/knowledge/frontend-dev/vue-ecosystem.md) | Vue 生态体系 | — | — | — |
| [swd-web-accessibility](./by-category/business/software-development/knowledge/frontend-dev/web-accessibility.md) | Web 可访问性（Accessibility） | — | — | — |
| [swd-zero-trust](./by-category/business/software-development/knowledge/security-engineering/zero-trust.md) | 零信任架构 | — | — | — |

### 标签云

`project-management`(33) · `role`(31) · `identity`(27) · `contract-management`(20) · `workflow`(18) · `family-finance`(17) · `capabilities`(13) · `security`(13) · `multi-tenant`(12) · `architecture`(12) · `dms`(11) · `clm`(10) · `agents`(9) · `soul`(9) · `l3`(8) · `compliance`(8) · `methodology`(8) · `framework`(8) · `finance`(8) · `reference`(7) · `L4`(7) · `customer-success`(6) · `product-management`(6) · `frontend-engineer`(6) · `openclaw`(6) · `knowledge-base`(6) · `monitoring`(5) · `stakeholder`(5) · `pmbok`(5) · `agile`(5) · `governance`(5) · `isolation`(5) · `migration`(5) · `billing`(5) · `operations`(5) · `observability`(5) · `个人理财`(5) · `adr`(5) · `index`(4) · `approval`(4) · `financial-advisor`(4) · `financial-planner`(4) · `insurance-advisor`(4) · `delivery`(4) · `risk`(4) · `product-owner`(4) · `project-sponsor`(4) · `scrum-master`(4) · `dashboard`(4) · `automation`(4) · `database`(4) · `integration`(4) · `event-driven`(4) · `pricing`(4) · `sales`(4) · `testing`(4) · `microservices`(4) · `cicd`(4) · `frontend`(4) · `web-development`(4) · `secretref`(4) · `personal-finance`(4) · `capability`(4) · `retention`(3) · `metrics`(3) · `customer-support`(3) · `lifecycle`(3) · `template`(3) · `privacy`(3) · `legal`(3) · `legal-reviewer`(3) · `multi-platform`(3) · `cross-border-ecommerce`(3) · `accounting`(3) · `loan`(3) · `tax`(3) · `data-migration`(3) · `etl`(3) · `validation`(3) · `deployment`(3) · `implementation-engineer`(3) · `implementation`(3) · `pm`(3) · `analytics`(3) · `requirements`(3) · `strategy`(3) · `onboarding`(3) · `backup`(3) · `reliability`(3) · `owasp`(3) · `e2e`(3) · `data-pipeline`(3) · `infrastructure`(3) · `react`(3) · `vue`(3) · `backend-engineer`(3) · `data-engineer`(3) · `devops-engineer`(3) · `product-manager`(3) · `qa-engineer`(3) · `security-engineer`(3) · `software-architect`(3) · `session`(3) · `compaction`(3) · `oa`(3) · `cron`(3) · `channel`(3) · `css`(3) · `ui`(3) · `health-score`(2) · `itil4`(2) · `sla`(2) · `triage`(2) · `negotiation`(2) · `gdpr`(2) · `intellectual-property`(2) · `localization`(2) · `amazon`(2) · `shopee`(2) · `lazada`(2) · `budget`(2) · `insurance`(2) · `investment`(2) · `double-entry`(2) · `DTI`(2) · `LPR`(2) · `CFP`(2) · `adkar`(2) · `ones`(2) · `poc`(2) · `business-dimension`(2) · `lessons-learned`(2) · `hybrid`(2) · `tailoring`(2) · `scrum`(2) · `user-stories`(2) · `backlog`(2) · `communication`(2) · `PLG`(2) · `PRD`(2) · `roadmap`(2) · `upgrade`(2) · `performance`(2) · `provisioning`(2) · `churn`(2) · `recovery`(2) · `scalability`(2) · `authentication`(2) · `API`(2) · `ecosystem`(2) · `data-protection`(2) · `GDPR`(2) · `vulnerability`(2) · `optimization`(2) · `api-design`(2) · `contract-test`(2) · `indexing`(2) · `saga`(2) · `service-mesh`(2) · `bi`(2) · `docker`(2) · `hooks`(2) · `specification`(2) · `zero-trust`(2) · `test-strategy`(2) · `api-development`(2) · `component-development`(2) · `product-ownership`(2) · `cross-cutting`(2) · `credentials`(2) · `sqlite`(2) · `memory-search`(2) · `embedding`(2) · `tooling`(2) · `markdown`(2) · `error-handling`(2) · `contract`(2) · `office`(2) · `pptxgenjs`(2) · `design-system`(2) · `ppt`(2) · `git`(2) · `wecom`(2) · `ocr`(2) · `L2`(2) · `module-registry`(2) · `raci`(2) · `state-machine`(2) · `plugin`(2) · `context-window`(2) · `volcengine`(2) · `adr-003`(2) · `review`(2) · `evidence`(2) · `false-positive`(2) · `subagent`(2) · `modules`(2) · `data-model`(2) · `data-viz`(2) · `bangcle`(2) · `business-knowledge`(1) · `nps`(1) · `incident-management`(1) · `escalation`(1) · `post-mortem`(1) · `on-call`(1) · `service-management`(1) · `svs`(1) · `value-chain`(1) · `ola`(1) · `uc`(1) · `service-level`(1) · `after-sales`(1) · `intake`(1) · `classification`(1) · `drafting`(1) · `revision`(1) · `signature`(1) · `execution`(1) · `amendment`(1) · `change`(1) · `closure`(1) · `archive`(1) · `anti-corruption`(1) · `fcpa`(1) · `pipl`(1) · `dispute`(1) · `arbitration`(1) · `litigation`(1) · `china`(1) · `civil-code`(1) · `ip`(1) · `international`(1) · `cisg`(1) · `dtc`(1) · `brand`(1) · `shopify`(1) · `social-media`(1) · `vat`(1) · `gst`(1) · `product-certification`(1) · `logistics`(1) · `fba`(1) · `overseas-warehouse`(1) · `fbm`(1) · `supply-chain`(1) · `temu`(1) · `tiktok-shop`(1) · `product-selection`(1) · `market-research`(1) · `jungle-scout`(1) · `international-trade`(1) · `bookkeeping`(1) · `net-worth`(1) · `50-30-20`(1) · `cash-flow`(1) · `standard-poor`(1) · `debt`(1) · `snowball`(1) · `avalanche`(1) · `refinance`(1) · `will`(1) · `trust`(1) · `estate-planning`(1) · `inheritance`(1) · `family-trust`(1) · `financial-health`(1) · `savings-rate`(1) · `liquidity`(1) · `emergency-fund`(1) · `health-insurance`(1) · `medical-insurance`(1) · `critical-illness`(1) · `long-term-care`(1) · `life-insurance`(1) · `term-life`(1) · `whole-life`(1) · `increasing-life`(1) · `protection`(1) · `interest-rate`(1) · `api`(1) · `central-bank`(1) · `portfolio`(1) · `asset-allocation`(1) · `MPT`(1) · `strategic-allocation`(1) · `tactical-allocation`(1) · `retirement`(1) · `4-percent-rule`(1) · `annuity`(1) · `pension`(1) · `social-security`(1) · `risk-management`(1) · `VaR`(1) · `drawdown`(1) · `sharpe-ratio`(1) · `hedging`(1) · `mortgage`(1) · `PMT`(1) · `amortization`(1) · `enterprise-tax`(1) · `corporate-income-tax`(1) · `VAT`(1) · `SME-preferences`(1) · `individual-income-tax`(1) · `special-deduction`(1) · `annual-bonus`(1) · `change-management`(1) · `resistance`(1) · `rollback`(1) · `zero-downtime`(1) · `blue-green`(1) · `canary`(1) · `rollout`(1) · `acceptance`(1) · `签约项目`(1) · `异常处置`(1) · `user-training`(1) · `training-system`(1) · `kirkpatrick`(1) · `certification`(1) · `training`(1) · `guide`(1) · `dimension-design`(1) · `knowledge-authoring`(1) · `authoring-guide`(1) · `experience`(1) · `quality-standard`(1) · `role-definition`(1) · `kanban`(1) · `flow`(1) · `performance-domains`(1) · `principles`(1) · `values`(1) · `processes`(1) · `practices`(1) · `method-selection`(1) · `qualitative-analysis`(1) · `prioritization`(1) · `response-strategies`(1) · `contingency`(1) · `assessment`(1) · `mitigation`(1) · `communication-plan`(1) · `information`(1) · `engagement-plan`(1) · `participation`(1) · `engagement`(1) · `project-manager`(1) · `agile-coach`(1) · `feature-launch`(1) · `growth`(1) · `release`(1) · `silo`(1) · `pool`(1) · `offboarding`(1) · `noisy-neighbor`(1) · `rate-limiting`(1) · `subscription`(1) · `recurring-revenue`(1) · `dunning`(1) · `collection`(1) · `invoice`(1) · `proration`(1) · `downgrade`(1) · `reconciliation`(1) · `revenue-recognition`(1) · `disaster-recovery`(1) · `data-export`(1) · `data-import`(1) · `audit`(1) · `data-sharding`(1) · `audit-log`(1) · `MFA`(1) · `passwordless`(1) · `RBAC`(1) · `ABAC`(1) · `authorization`(1) · `permissions`(1) · `SCIM`(1) · `user-management`(1) · `SSO`(1) · `SAML`(1) · `OIDC`(1) · `developer-platform`(1) · `zapier`(1) · `make`(1) · `nocode`(1) · `marketplace`(1) · `partnership`(1) · `webhook`(1) · `notification`(1) · `capacity-planning`(1) · `auto-scaling`(1) · `incident-response`(1) · `outage`(1) · `emergency`(1) · `alerting`(1) · `SLA`(1) · `availability`(1) · `status-page`(1) · `transparency`(1) · `save-play`(1) · `churn-prediction`(1) · `activation`(1) · `first-experience`(1) · `renewal`(1) · `expansion`(1) · `upsell`(1) · `cross-sell`(1) · `data-privacy`(1) · `penetration-testing`(1) · `bug-bounty`(1) · `SDLC`(1) · `secure-coding`(1) · `devsecops`(1) · `SOC2`(1) · `dengbao`(1) · `enterprise`(1) · `experimentation`(1) · `A-B-testing`(1) · `packaging`(1) · `monetization`(1) · `value-metrics`(1) · `conversion`(1) · `software-development`(1) · `sdlc`(1) · `full-stack`(1) · `rest`(1) · `graphql`(1) · `grpc`(1) · `openapi`(1) · `jwt`(1) · `oauth2`(1) · `rbac`(1) · `unit-test`(1) · `integration-test`(1) · `postgresql`(1) · `mysql`(1) · `mongodb`(1) · `cqrs`(1) · `kpi`(1) · `data-warehouse`(1) · `dimensional-modeling`(1) · `data-vault`(1) · `star-schema`(1) · `elt`(1) · `airflow`(1) · `dbt`(1) · `stream-processing`(1) · `flink`(1) · `kafka`(1) · `real-time`(1) · `github-actions`(1) · `gitlab-ci`(1) · `argocd`(1) · `kubernetes`(1) · `helm`(1) · `containers`(1) · `orchestration`(1) · `iac`(1) · `terraform`(1) · `pulumi`(1) · `ansible`(1) · `prometheus`(1) · `grafana`(1) · `slo`(1) · `incident`(1) · `frontend-engineering`(1) · `vite`(1) · `ci-cd`(1) · `monorepo`(1) · `core-web-vitals`(1) · `lighthouse`(1) · `nextjs`(1) · `state-management`(1) · `pinia`(1) · `nuxt`(1) · `composition-api`(1) · `accessibility`(1) · `a11y`(1) · `wcag`(1) · `aria`(1) · `inclusive-design`(1) · `product-requirements`(1) · `product-strategy`(1) · `business-model`(1) · `competition-analysis`(1) · `use-case`(1) · `user-research`(1) · `persona`(1) · `journey-map`(1) · `usability-testing`(1) · `soc2`(1) · `pci-dss`(1) · `data-security`(1) · `encryption`(1) · `desensitization`(1) · `web-security`(1) · `beyondcorp`(1) · `micro-segmentation`(1) · `REST`(1) · `GraphQL`(1) · `gRPC`(1) · `OpenAPI`(1) · `CQRS`(1) · `hexagonal`(1) · `DDD`(1) · `domain-modeling`(1) · `aggregate`(1) · `entity`(1) · `value-object`(1) · `domain-event`(1) · `service-decomposition`(1) · `circuit-breaker`(1) · `api-testing`(1) · `postman`(1) · `pact`(1) · `mock`(1) · `automation-testing`(1) · `playwright`(1) · `vitest`(1) · `cypress`(1) · `performance-testing`(1) · `k6`(1) · `jmeter`(1) · `load-test`(1) · `benchmark`(1) · `test-pyramid`(1) · `shift-left`(1) · `coverage`(1) · `backend`(1) · `data-modeling`(1) · `sre`(1) · `product-discovery`(1) · `PM`(1) · `quality-assurance`(1) · `tdd`(1) · `ADR`(1) · `technical-leadership`(1) · `复式记账`(1) · `会计原理`(1) · `贷款`(1) · `房贷`(1) · `等额本息`(1) · `等额本金`(1) · `保险`(1) · `重疾险`(1) · `寿险`(1) · `医疗险`(1) · `意外险`(1) · `投资`(1) · `资产配置`(1) · `再平衡`(1) · `风险`(1) · `财务规划`(1) · `财务自由`(1) · `家庭理财`(1) · `layering`(1) · `foundation`(1) · `taxonomy`(1) · `organization`(1) · `self-hosted`(1) · `logging`(1) · `tracing`(1) · `secrets`(1) · `persistence`(1) · `repository`(1) · `config`(1) · `snapshot`(1) · `drift-detection`(1) · `secret-redaction`(1) · `tools`(1) · `policy`(1) · `least-privilege`(1) · `silent-degradation`(1) · `memory`(1) · `semantic-search`(1) · `local-model`(1) · `fail-closed`(1) · `cross-layer`(1) · `runtime`(1) · `abstraction`(1) · `plug-and-play`(1) · `paradigm-shift`(1) · `cleanup`(1) · `maintenance`(1) · `auto-heal`(1) · `self-recovery`(1) · `resilience`(1) · `model-scheduling`(1) · `document-generation`(1) · `python-docx`(1) · `openpyxl`(1) · `xlsxwriter`(1) · `docxtpl`(1) · `bangcle-vi`(1) · `context`(1) · `overflow`(1) · `safeguard`(1) · `sandbox`(1) · `model`(1) · `routing`(1) · `fallback`(1) · `token-compression`(1) · `bdms`(1) · `data-collection`(1) · `report`(1) · `workhour`(1) · `skill`(1) · `document-digitalization`(1) · `rapidocr`(1) · `paddleocr`(1) · `sharing`(1) · `task-protocol`(1) · `state-protocol`(1) · `event-protocol`(1) · `delivery-management`(1) · `L3`(1) · `l0`(1) · `installation`(1) · `setup`(1) · `environment`(1) · `document`(1) · `knowledge`(1) · `prompt`(1) · `answer-spec`(1) · `guard`(1) · `tool-policy`(1) · `before_tool_call`(1) · `cross-session`(1) · `FB-20261103-03`(1) · `tavily`(1) · `tools-profile`(1) · `web-search`(1) · `github`(1) · `model-switch`(1) · `ark-code-latest`(1) · `longcat`(1) · `ark`(1) · `glm`(1) · `minimax`(1) · `probe`(1) · `empirical`(1) · `automations`(1) · `proactive-messaging`(1) · `platform-limit`(1) · `compatibility`(1) · `peer-dependency`(1) · `weixin`(1) · `third-party`(1) · `evaluation`(1) · `yagni`(1) · `documentation-drift`(1) · `confirmation-bias`(1) · `plugins-allow`(1) · `self-learning`(1) · `verification`(1) · `dry-run`(1) · `entitlement`(1) · `false-memory`(1) · `readiness`(1) · `export`(1) · `render`(1) · `portability`(1) · `goodhart`(1) · `capability-research`(1) · `flowchart`(1) · `table`(1) · `chart`(1) · `shapes`(1) · `truncation`(1) · `display-cap`(1) · `pdf`(1) · `image-processing`(1) · `dpi`(1) · `coordinate-system`(1) · `signature-detection`(1) · `contract-audit`(1) · `keyword-matching`(1) · `scope-filter`(1) · `rule-engine`(1) · `phase1`(1) · `core-engine`(1) · `phase2`(1) · `phase3`(1) · `documentation`(1) · `phase4`(1) · `complete`(1) · `decimal`(1) · `precision`(1) · `import`(1) · `bank-statement`(1) · `csv`(1) · `excel`(1) · `web-ui`(1) · `component-library`(1) · `jinja2`(1) · `responsive`(1) · `hot-plug`(1) · `dependency-resolution`(1) · `guards`(1) · `responsibility`(1) · `role-template`(1) · `event-bus`(1) · `pub-sub`(1) · `decoupling`(1) · `cli`(1) · `usage-guide`(1) · `command-line`(1) · `module-registration`(1) · `best-practice`(1) · `extension`(1) · `troubleshooting`(1) · `gateway`(1) · `design-token`(1) · `spacing`(1) · `color`(1) · `typography`(1) · `pattern`(1) · `cards`(1) · `tables`(1) · `grid`(1) · `micro-interactions`(1) · `animation`(1) · `transition`(1) · `ux`(1) · `feedback`(1) · `fin-l4`(1)

### 三维分布 (layer × stage)

| layer | design | develop | manage |
|---|---|---|---|
| L0 | 0 | 1 | 1 |
| L1 | 6 | 3 | 11 |
| L2 | 16 | 8 | 16 |
| L3 | 5 | 8 | 13 |
| L4 | 4 | 5 | 12 |

<!-- kb_index:auto:end -->
