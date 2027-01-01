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

## 4. 组件明细（继承 v7.3 §3.5，2027-01-01 实测）

| 组件 | ADR | 目录 | 说明 | 状态 |
|---|---|---|---|---|
| Bangcle PPT 模板系统 | ADR-017 | `L4-proprietary/components/bangcle-ppt/` | Bangcle 官方 VI 规范 + PPT 生成模板 | ✅ 已上线 |
| 销售合同审批模块 | ADR-018 | `L3-business/components/contract-approval/`（组件）+ `L3-business/skills/contract-approval/`（技能） | 销售合同审批工作流 + OCR 识别 | ✅ 已上线 |
| BDMS 交付中心 | ADR-022 | `L4-proprietary/components/delivery-center/`（+v2） | 交付中心运营引擎 | ✅ 已上线 |
| CISSP 训练系统 | — | `L4-proprietary/components/cissp-trainer/` | 智能刷题 + 学习路径 + 模拟考试 + 知识图谱 + Web | ✅ 已上线 |
| Office 合同审批 | — | `L4-proprietary/components/office-contract/` | 企业 Office 场景销售合同审批全流程（起草→归档） | ✅ 已上线 |
| 家庭理财实例引擎 | ADR-027 | `L4-proprietary/components/fin-l4/` | FIN-L4 专有实例：Rex 家庭理财系统（CLI + Web UI + 测试数据） | ✅ 已上线 |
| 收入确认引擎 | — | `L4-proprietary/components/revenue-recognition/` | ASC 606 / IFRS 15 收入确认：合同识别→履约义务→价格分配→时点/时段确认→报表（v1 + v2 双版本） | ✅ 已上线 |
| Bangcle 产品知识库 | — | `L4-proprietary/components/product-kb/` | 产品信息查询、合同标的匹配、文档知识检索，PKB-001 | ✅ 已上线 |
| Bangcle 合同管理专家 | — | `L4-proprietary/components/bangcle-contract/` | 合同智能审查五步闭环 + 泛微 OA Cube 集成，CLM-BANGCLE-001 | ✅ 已上线 |
| 客户项目登记 | — | `L4-proprietary/components/customer-project-register/` | 客户项目登记（PRD/SPEC/REVIEW/ACCEPTANCE 全套） | ✅ 已上线 |

**已废弃组件**：CISSP 学习系统(v1) `L4-proprietary/components/.deprecated/cissp-learning/` → 已被 cissp-trainer(v2) 替代 🗑️

## 5. L4 层技能（继承 v7.3 §3.5，`L4-proprietary/skills/`，实测 11 个）

| 技能 | 目录 | 职责 | 状态 |
|---|---|---|---|
| bangcle-project-manager-expert | `L4-proprietary/skills/bangcle-project-manager-expert/` | 项目管理统一入口：意图识别+路由协调 L3 四技能 + delivery-center + ones-browser-export（PJME-001） | ✅ 已上线 |
| product-manager-expert | `L4-proprietary/skills/product-manager-expert/` | 产品统一入口：产品咨询、跨产品组合方案、知识库检准与维护（PME-001） | ✅ 已上线 |
| contract-manager-expert | `L4-proprietary/skills/contract-manager-expert/` | 合同统一入口：合同审查/风险扫描/标的参照，路由协调 contract-approval/contract-management/office-contract（CME-001） | ✅ 已上线 |
| product-kb | `L4-proprietary/skills/product-kb/` | Bangcle 产品知识库：产品信息查询、合同标的匹配、文档知识检索（PKB-001） | ✅ 已上线 |
| bangcle-ppt | `L4-proprietary/skills/bangcle-ppt/` | Bangcle PPT 模板系统：官方 VI 规范的 PPT 生成（CPT-012） | ✅ 已上线 |
| ones-browser-export | `L4-proprietary/skills/ones-browser-export/` | ONES 浏览器自动化数据导出（osascript 控制 Chrome 导出 CSV） | ✅ 已上线 |
| bdms-web-ui-design | `L4-proprietary/skills/bdms-web-ui-design/` | BDMS 交付中心 Web UI 设计规范 | ✅ 已上线 |
| fin-l4 | `L4-proprietary/skills/fin-l4/` | 家庭及个人理财技能层（FIN-L4）：记账/预算/投资/债务/保险/税务 6 大模块 | ✅ 已上线 |
| bdms-revenue-forecast | `L4-proprietary/skills/bdms-revenue-forecast/` | BDMS 收入预测 | ✅ 已上线 |
| customer-delivery-intelligence | `L4-proprietary/skills/customer-delivery-intelligence/` | 客户交付智能 | ✅ 已上线 |
| wecomcli-contact | `L4-proprietary/skills/wecomcli-contact/` | 企业微信通讯录技能 | ✅ 已上线 |

---

## W2 迁移对照（继承率可测）

| 源（v7.3） | 必带内容 | 验收判据 |
|---|---|---|
| §3.5 | §3.5 L4 组件 + 专家入口 skill + bangcle- 前缀规则 | L4 组件无删除；customer-project-register 在册 |

## 迁移说明

- **继承**：v7.3 §3.5 全文（W2 拆入）
- **新增**：customer-project-register 补登
- **不改**：已锁定契约与 ADR 编号
