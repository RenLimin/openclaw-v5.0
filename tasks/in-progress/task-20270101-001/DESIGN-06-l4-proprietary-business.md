# 06 · L4 专有业务层（v8.0）

> **定位**：继承 v7.3 §3.5。
> **继承来源**：`docs/architecture/00-system-architecture.md §3.5`（v7.3 内容拆分继承，非重写）
> **迁移状态**：W2 待拆入全文（本文件为 W1 骨架 + 内容摘要）

---

## 内容摘要

- 7 个 Bangcle 专有组件（BDMS / 合同审批 / FIN-L4 / OCR / PPT / 交付中心 / 收入确认…）
- 继承 L3 通用能力 + 叠加专有规则（复用优先）
- 组件编码 `<DOMAIN>-BANGCLE-<NNN>`；`bangcle-` 前缀（专家 skill 入口例外）
- 专家统一入口 skill（`*-manager-expert`）位于 `L4-proprietary/skills/`

---

## 迁移说明

- **继承**：v7.3 对应章节全文（W2 拆入）
- **新增**：见各篇标注的「v8.0 增补」
- **不改**：已锁定的契约与 ADR 编号

> 数字不手写：资产计数由 registry 生成，本篇不固化易过时数字。
