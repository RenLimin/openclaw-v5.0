# 06 · L4 专有业务层（v8.0）

> **定位**：继承 v7.3 §3.5。
> **继承来源**：`docs/architecture/00-system-architecture.md §3.5`（内容拆分继承，非重写）
> **迁移状态**：W1 骨架 + 三源对账补登（2027-01-01）；W2 拆入 v7.3 全文
> **计数口径**：以 registry + 磁盘对账为准（见 `research/07`），本篇不固化总数。

---

## 1. 层契约

- 继承 L3 通用能力 + 叠加 Bangcle 专有规则（**复用优先**，不在 L4 重造通用能力）。
- 组件编码 `<DOMAIN>-BANGCLE-<NNN>`；目录 `L4-proprietary/components/<name>`；`bangcle-` 前缀（专家 skill 入口例外）。
- 专家统一入口 skill（`*-manager-expert`）位于 `L4-proprietary/skills/`。

## 2. 组件全景（registry/磁盘对账 2027-01-01）

> 粗体 = 本轮三源对账**补登**（已在 registry、v7.3 正文漏提）。

| 域 | 组件 |
|---|---|
| **BDMS / 数据** | bdms |
| **合同** | bangcle-contract · office-contract |
| **财务/收入** | fin-l4 · revenue-recognition |
| **交付/客户** | delivery-center · customer-delivery-intelligence · **customer-project-register**（客户项目登记，有完整 PRD/SPEC/REVIEW/ACCEPTANCE） |
| **办公/知识** | bangcle-ppt · product-kb |
| **培训** | cissp-trainer |

> `L4-proprietary/components/` 下原有未跟踪残留 `contracts.db*`（52K + wal/shm，非 git 跟踪，活库为 `L3-business/contracts.db`）——**owner 2027-01-01 22:36 确认后已移入可恢复回收站**（`~/.Trash/l4-contracts-db-residue-20270101_223700/`），原位置已清空，git 无变化（被 .gitignore 覆盖）。

## 3. 三源对账补登记录

| 组件 | 补登原因 |
|---|---|
| customer-project-register | 已 registry，具备完整交付物，架构正文漏提 |

---

## W2 迁移对照（继承率可测）

| 源（v7.3） | 必带内容 | 验收判据 |
|---|---|---|
| §3.5 | §3.5 L4 组件 + 专家入口 skill + bangcle- 前缀规则 | L4 组件无删除；customer-project-register 在册 |

## 迁移说明

- **继承**：v7.3 §3.5 全文（W2 拆入）
- **新增**：customer-project-register 补登
- **不改**：已锁定契约与 ADR 编号
