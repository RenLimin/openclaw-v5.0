# 04 · L2 基础设施层（v8.0）

> **定位**：继承 v7.3 §3.3（含 2026-09-07 / 09-11 补全段）。
> **继承来源**：`docs/architecture/00-system-architecture.md §3.3`（v7.3 内容拆分继承，非重写）
> **迁移状态**：W2 待拆入全文（本文件为 W1 骨架 + 内容摘要）

---

## 内容摘要

- 19 个基础设施组件（registry / knowledge-base / backup / config / scheduler-guard / …）
- 只依赖 L1 抽象契约，不绑定具体运行时（ADR-012）
- 组件编码 `INFRA-<DOMAIN>-<NNN>`；目录 `L2-infra/components/<name>`
- 健康探针 + 调度声明 + registry 生命周期（四同步）
- **v8.0 增补**：manifest 生成视图（`capability_registry.py --emit-manifest`）

---

## 迁移说明

- **继承**：v7.3 对应章节全文（W2 拆入）
- **新增**：见各篇标注的「v8.0 增补」
- **不改**：已锁定的契约与 ADR 编号

> 数字不手写：资产计数由 registry 生成，本篇不固化易过时数字。
