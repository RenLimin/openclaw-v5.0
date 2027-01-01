# 02 · L0 系统安装层（v8.0）

> **定位**：继承 v7.3 §3.1（安装层）。
> **继承来源**：`docs/architecture/00-system-architecture.md §3.1`（v7.3 内容拆分继承，非重写）
> **迁移状态**：已迁移（W2 完成，见 W2 迁移对照表）（已落位 v8 文档集，W2 迁移完成）

---

## 内容摘要

- 安装六步流水线：env_probe → select → install → init_adapter → verify → snapshot
- 运行时注册表 `L0-install/registry/`（每运行时一个 YAML）
- 契约测试 `L0-install/contract/test_contract.py`（L1 十项能力验证）
- 部署清单 `L0-install/manifest/`（system-assets / deployment-map）
- 当前状态：🚧 部分就绪（OpenClaw 全流程可跑通，其他运行时预留）

---

## W2 迁移对照（继承率可测）

| 源（v7.3） | 必带内容 | 验收判据 |
|---|---|---|
| §3.1 | §3.1 L0 安装层全文（六步流水线/契约验证/快照回滚/编码规范） | v7.3 §3.1 全部小节落位；安装命令逐字保留 |

## 迁移说明

- **继承**：v7.3 对应章节全文（W2 拆入）
- **新增**：见各篇标注的「v8.0 增补」
- **不改**：已锁定的契约与 ADR 编号

> 数字不手写：资产计数由 registry 生成，本篇不固化易过时数字。
