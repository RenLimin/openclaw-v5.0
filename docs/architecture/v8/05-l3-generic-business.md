# 05 · L3 通用业务层（v8.0）

> **定位**：继承 v7.3 §3.4。
> **继承来源**：`docs/architecture/00-system-architecture.md §3.4`
> **迁移状态**：已迁移（W2 完成，v7.3 §3.4 内容拆入）
> **计数口径**：以 registry + 磁盘对账为准，本篇不固化总数。

---

## 1. 层契约

- 跨场景通用业务能力；**运行时无关**（只依赖 L1/L2，不绑定具体 AI 系统）。
- 组件编码 `<DOMAIN>-GEN-<NNN>`；目录 `L3-business/components/<name>`。
- 5 件套文档（继承 v7.3 §7）。

## 2. 组件全景（registry/磁盘对账 2027-01-01）

| 域 | 组件 |
|---|---|
| 文档/办公 | dms-framework · office-business |
| web-common | 通用 Web UI 组件库（macros+static+主题），原 L2 上收 | project |
| 合同 | contract-approval · contract-management |
| 财务 | finance-engine（权威，kebab-case） |
| 交付 | delivery-management-framework |
| 健康 | personal-health-engine · personal-health-management |

## 3. 组件明细（继承 v7.3 §3.4，2027-01-01 实测）

| 组件 | ADR | 目录 | 说明 | 状态 |
|---|---|---|---|---|
| 交付管理框架(DMS) | ADR-025 | `L3-business/components/delivery-management-framework/` | 通用交付运营框架 | ✅ 已上线 |
| 个人理财通用框架 | ADR-026/027 | `docs/architecture/components/personal-finance/`（仅 DESIGN.md） | 个人理财引擎基类/规范（设计态） | 📐 设计态 |
| DMS 核心框架 | — | `L3-business/components/dms-framework/` | DMS 底层引擎：工作流/状态机/事件总线/RACI/数据库迁移/WebUI | ✅ 已上线 |
| 健康引擎 | — | `L3-business/components/personal-health-engine/` | 6 大健康评分引擎（骨架阶段） | 📐 设计态 |
| 健康管理系统 | — | `L3-business/components/personal-health-management/` | 体检/健康计划/用药/指标/风险评估/档案管理 | ✅ 已上线 |
| 办公业务组件 | ADR-029 | `L3-business/components/office-business/` | 合同/方案/报告/演示模板 + 角色定义 + 变量系统 | ✅ 已上线 |
| 家庭理财引擎 | ADR-026/027 | `L3-business/components/finance-engine/` | 账户/贷款/保险/投资/利率/建议 6 大引擎 + Web UI | ✅ 已上线 |
| 通用合同管理专家 | — | `L3-business/components/contract-management/` | 通用合同管理纯逻辑核心（状态机/风险规则/分级审批/金额工具/OA 连接器抽象），CLM-GEN-001；**C7（2027-01-02）**：新增 `ontology_runtime` 运行时端口（L3→L2 运营本体路径注入 + 符号 re-export，ADR-041 类别1 消除） | ✅ 已上线 |

> **命名对齐**：`finance_engine` 是 `finance-engine` 的 symlink，两者等价。

## 4. L3 层技能（继承 v7.3 §3.4，`L3-business/skills/`，实测 8 个）

| 技能 | 目录 | 职责 | 状态 |
|---|---|---|---|
| bangcle-project-summary | `L3-business/skills/bangcle-project-summary/` | 项目信息汇总：汇总项目交付实施情况，输出结构化交付台账 | ✅ 已上线 |
| bangcle-obligation-summary | `L3-business/skills/bangcle-obligation-summary/` | 项目履约义务汇总：参考历史项目交付，汇总履约义务/子任务/授权维保到期 | ✅ 已上线 |
| bangcle-project-retrospective | `L3-business/skills/bangcle-project-retrospective/` | 项目复盘建议：项目/项目集复盘，优化后续交付方案与计划 | ✅ 已上线 |
| bangcle-customer-profile | `L3-business/skills/bangcle-customer-profile/` | 客户画像分析：环境/要求/定制/安全等级/安全需求 | ✅ 已上线 |
| contract-approval | `L3-business/skills/contract-approval/` | 销售合同审批工作流（L3 纯逻辑技能，L4 实例见 bangcle-contract） | ✅ 已上线 |
| bangcle-project-report | `L3-business/skills/bangcle-project-report/` | 项目报告生成 | ✅ 已上线 |
| customer-rectification-report | `L3-business/skills/customer-rectification-report/` | 客户整改报告 | ✅ 已上线 |
| project-delivery-ledger | `L3-business/skills/project-delivery-ledger/` | 项目交付台账（PDL，ADR-202612-038） | ✅ 已上线 |

> L3 项目管理四技能（summary/obligation/retrospective/customer-profile）统一由 L4 入口 `bangcle-project-manager-expert`（PJME-001）路由协调。

> **现存 symlink（不可删）**：`finance_engine` 是被 git 跟踪的**符号链接 → finance-engine**（目录 kebab-case 命名 + Python `import finance_engine` 需 snake_case 的兼容手段，registry 测试命令依赖它）。
> **可移植性隐患（W3 处理）**：symlink 在 Windows（`core.symlinks=false`）检出会断，与 03 §8.3/14「禁 symlink」原则冲突；迁移期改为 import 适配/包目录，**当前不得删除**（删了 `from finance_engine import *` 即断）。

---

## W2 迁移对照（继承率可测）

| 源（v7.3） | 必带内容 | 验收判据 |
|---|---|---|
| §3.4 | §3.4 L3 组件 + 5 件套 + 编码规范 | L3 组件无删除；finance symlink 说明保留 |

## 迁移说明

- **继承**：v7.3 §3.4 全文（W2 拆入）
- **新增**：三源对账去重说明（finance_engine 残留）
- **不改**：已锁定契约与 ADR 编号
