# 05 · L3 通用业务层（v8.0）

> **定位**：继承 v7.3 §3.4。
> **继承来源**：`docs/architecture/00-system-architecture.md §3.4`
> **迁移状态**：W1 骨架 + 三源对账（2027-01-01，见 `research/07`）；W2 拆入全文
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
| 合同 | contract-approval · contract-management |
| 财务 | finance-engine（权威，kebab-case） |
| 交付 | delivery-management-framework |
| 健康 | personal-health-engine · personal-health-management |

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
