# 11 · 术语表（v8.0）

> **定位**：继承 v7.3 §11。
> **继承来源**：`docs/architecture/00-system-architecture.md §11`（v7.3 内容拆分继承，非重写）
> **迁移状态**：已迁移（W2 完成，v7.3 §11 全部术语已迁入）

---

## 术语表

| 术语 | 含义 |
|---|---|
| **运行时** | Agent 运行时的简称，如 OpenClaw / Claude Code / CrewAI |
| **L1 抽象契约** | 运行时必须提供的最小能力集（03 §2） |
| **适配层** | 将 L1 抽象接口翻译为具体运行时 API 的代码层 |
| **契约** | 层间或模块间明确定义的接口约定，变更需 ADR |
| **维度** | L3 业务能力的切分单位（如 user/order/payment） |
| **扩展点** | 父层为子层预留的可扩展位置 |
| **横切关注点** | 贯穿多层的通用约束（安全/合规/可观测等） |
| **SecretRef** | 凭据引用机制（运行时适配层内部实现，L2–L4 通过 CredentialProvider 抽象访问） |
| **ToolPolicy** | 工具可见性治理抽象（替代运行时的 tools.profile/alsoAllow） |
| **CredentialProvider** | 凭据管理抽象（替代运行时的 SecretRef 直接调用） |
| **ContextManager** | 上下文管理抽象（替代运行时的 compaction 配置直接访问） |
| **HealthCheck** | 健康检查抽象（替代运行时的 heartbeat/doctor 直接调用） |
| **FDE** | 借自 Forward Deployed Engineering，本系统释义为 Spec-Driven Development；5 阶段门禁 DISCOVERY→DESIGN→REVIEW→BUILD→VERIFY（INTAKE 为可选阶段 0），建设方法论支柱（总纲 §1.4） |
| **Ontology / MVBO** | 本体论（Ontology）；MVBO=最小可行业务本体（Minimum Viable Business Ontology）；五要素：对象/关系/规则/动作/权限（总纲 §1.4） |
| **Harness** | 可靠执行（检查点/幂等/审批中断/trace），建设方法论支柱（总纲 §1.4） |
| **治理 4 维** | 发现 / 登记 / 版本变更 / 归档（资产治理口径） |
| **生命周期** | draft / stable / deprecated / archived（registry 强制四选一） |
| **编号集** | LEV（10 份，`reports/system-inventory/LEV-*.md`）；V5（`13-…v5.2 固定模板`）；V6（`14-…v6.0 固定模板`）；**V7 为预留前缀，尚无 V7 报告**；R1–R7（owner 决策项） |
| **加载优先级** | 官方 Skills 加载顺序 1–7（1 最高） |
| **运行时适配例外（ADR 例外）** | 满足 ADR-041 四条件的 L4→L2 sys.path/进程外调用（无业务语义/有 ADR/进 allowlist/有消除路径）；命中计层扫描 `exceptions`，审计可见不静默（01 §2.1） |
| **生成视图** | 由 registry/脚本生成的文档图/清单（如 §2 系统全景图、system-manifest），标记区间由生成器重出、不手工合并（B4/D4） |
| **层扫描** | `w7_layer_audit.py` 对 L2–L4 自建代码的跨层依赖扫描：未登记硬违规 exit 1，ADR 例外单独计数 |

---

## W2 迁移对照（继承率可测）

| 源（v7.3） | 必带内容 | 验收判据 |
|---|---|---|
| §11 | §11 术语表全部术语 | 术语条目数不减；术语↔组件引用无断链 |

## 迁移说明

- **继承**：v7.3 §11 全部术语（W2 拆入完成）
- **新增**：无（与 v7.3 一致，仅章节引用改指 v8 文档）
- **不改**：术语定义本身

> 数字不手写：资产计数由 registry 生成，本篇不固化易过时数字。
