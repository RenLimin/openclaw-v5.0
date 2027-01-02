# 03 · L1 运行时抽象层（v8.0）

> **定位**：定义 Agent 运行时的最小能力契约，隔离具体实现。
> 继承 v7.3 §3.2（契约/适配层/编码规范/能力盘点/自建组件），**新增** adapters 适配槽生成器（v8.0 核心）。
> 上游：总纲 §3 分层契约 · 下游：`14-portability.md` 跨系统投影。

---

## 1. 职责与设计约束

**职责**：定义 Agent 运行时的最小能力契约，隔离具体实现。

**设计约束**：
- **不可直接调用**：L2–L4 只能通过抽象接口调用，不得引用具体运行时 API
- **最小契约**：只抽象当前实际需要的接口，不为未来假设过度设计
- **适配层隔离**：每个运行时一个适配层，放 `L1_runtime/adapters/<runtime>/`
  （物理目录用下划线 `L1_runtime`——它是可 `import` 的 Python 包，连字符是非法标识符）

---

## 2. 最小能力契约（10 项）

> 继承 v7.3 §3.2.1，未改动。Agent 运行时无论底层框架必须提供：

| # | 能力 | 抽象接口 | 说明 |
|---|---|---|---|
| 1 | Agent Loop | `execute(message, context) → response` | 接收消息，推理，工具调用，返回结果 |
| 2 | 工具执行 | `register_tool(name, schema, fn)` / `call_tool(name, input) → output` | 注册和调用工具 |
| 3 | 记忆 | `memory_read/write/search` | 持久化记忆读写检索 |
| 4 | 定时调度 | `schedule(cron, task)` / `cancel` / `list_schedules` | 定时触发任务 |
| 5 | 通道接入 | `register_channel(name, adapter)` / `send_message` | 消息输入输出 |
| 6 | 配置管理 | `config_get/set/validate` | 配置读写校验 |
| 7 | 凭据管理 | `credential_get(ref)` / `credential_rotate(ref)` | 凭据安全引用和轮转 |
| 8 | 沙箱隔离 | `sandbox_execute(command, opts) → result` | 隔离执行环境 |
| 9 | 上下文管理 | `context_status() → tokens` / `context_compact()` | 上下文状态查询和压缩 |
| 10 | 健康检查 | `health() → status` | 运行时健康状态 |

---

## 3. 适配层规范

> 继承 v7.3 §3.2.2。

```
L1_runtime/
├── adapters/                          ← 适配层（按运行时隔离）
│   ├── base/                          ← 抽象基类（Runtime/Memory/Channel/Sandbox/Credential）
│   ├── openclaw/                      ← 当前默认实现
│   │   └── openclaw/{adapter.py, runtime_adapter.py, config.py, health.py}
│   ├── registry.py                    ← 适配层注册表
│   ├── claude-code/                   ← 可选（待实现）
│   ├── crewai/                        ← 可选（待实现）
│   └── custom/                        ← 自研（待实现）
└── components/                        ← L1 自建组件
    ├── tool-policy/ · context-bus/ · agent-registry/ · telemetry/ · error-handler/
```

**适配层职责**：翻译抽象接口为具体运行时 API · 映射运行时特有概念 · 健康检查与能力报告 · 版本绑定同步。

---

## 4. 当前默认运行时：OpenClaw

> 继承 v7.3 §3.2.3。OpenClaw 2026.12.1（6a27c35，实测 2027-01-01），通过适配层实现 L1 契约。

| L1 契约 | OpenClaw 实现 |
|---|---|
| Agent Loop | 内置 agent loop + 模型路由 |
| 工具执行 | 运行时工具系统（ToolPolicy 控制） |
| 记忆 | 运行时记忆系统（本地 embedding） |
| 定时调度 | 运行时调度器（cron/every/event） |
| 通道接入 | 运行时通道系统（WeCom + webchat） |
| 配置管理 | 运行时配置系统（加密引用） |
| 凭据管理 | 运行时凭据系统（轮转） |
| 沙箱隔离 | 运行时沙箱（容器后端） |
| 上下文管理 | 自动压缩 + 溢出防护状态机 |
| 健康检查 | 运行时自检 |

**OpenClaw 特有概念**（仅适配层内部，L2–L4 不可见）：

| 概念 | 说明 | L2–L4 是否可见 |
|---|---|---|
| `tools.profile` | 工具白名单配置 | ❌ 抽象为 ToolPolicy |
| `tools.alsoAllow` | 工具追加允许 | ❌ 抽象为 ToolPolicy |
| `plugins.allow` | 插件白名单 | ❌ 抽象为 PluginRegistry |
| `SecretRef` | 凭据引用机制 | ❌ 抽象为 CredentialProvider |
| `heartbeat` | 心跳轮询 | ❌ 抽象为 HealthCheck |
| `compaction.model` | 压缩模型委托 | ❌ 抽象为 ContextManager |

---

## 5. 编码规范（强制，继承）

- ❌ L2–L4 代码不允许 `import openclaw`（除非经 L1 适配层）
- ❌ L2–L4 不允许直接调用 `openclaw.*`
- ✅ 运行时能力必须通过 `L1_runtime` 抽象接口
- ✅ 切换运行时只改 L1 适配层

**理由**：保障跨 AI Agent 移植性——换运行时只换适配层，业务层不动。

---

## 6. 能力使用盘点

> 继承 v7.3 §3.2.5。**以 launchctl / scheduler-guard 实查为准**（文档不固化易过时计数）。

| L1 能力 | 使用状态 | 说明 |
|---|---|---|
| Agent Loop | ✅ 全量使用 | 主 agent + 定时任务隔离运行 |
| 工具执行 | ✅ 使用 | 通过 ToolPolicy 控制可见工具集 |
| 记忆 | ✅ 全量使用 + 自建监控 | 语义检索 + 健康监控 |
| 定时调度 | ✅ 使用 | 以 launchctl / scheduler-guard 实查为准 |
| 通道接入 | ⚠️ 部分使用 | 当前：WeCom + webchat |
| 配置管理 | ✅ 全量使用 | + 自建变更治理（ADR-007） |
| 凭据管理 | ✅ 全量使用 | 集中式凭据存储 |
| 沙箱隔离 | ✅ 已启用 | 容器后端，非主会话隔离 |
| 上下文管理 | ✅ 全量使用 | 自动压缩 + 溢出防护状态机 |
| 健康检查 | ✅ 全量使用 | 全面自检 + 行为探针 |

---

## 7. L1 自建组件（继承 v7.3 §3.2.6）

| 组件 | 目录 | 职责 | 状态 |
|---|---|---|---|
| tool-policy | `L1_runtime/components/tool-policy/` | 工具白/黑名单、策略评估、速率限制 | ✅ 已实现 |
| context-bus | `L1_runtime/components/context-bus/` | 跨层事件总线、上下文传播（trace_id） | ✅ 已实现 |
| agent-registry | `L1_runtime/components/agent-registry/` | Agent 声明式注册、按能力/角色发现 | ✅ 已实现 |
| telemetry | `L1_runtime/components/telemetry/` | 指标/追踪/结构化日志 | ✅ 已实现 |
| error-handler | `L1_runtime/components/error-handler/` | 统一错误处理（分级/重试/降级/熔断） | ✅ 已实现 |

> **定位**：L1 组件**仅依赖 L1 抽象契约**；L2 组件依赖 L1 + 可能依赖其他 L2。
> **登记口径（实测 2027-01-01，待 W2 裁决）**：registry `scope_exemptions` 豁免 4 个 L1 组件（agent-registry/context-bus/error-handler/telemetry）；**tool-policy 物理上双位置存在**（`L1_runtime/components/tool-policy` 与 `L2-infra/components/tool-policy` 各自独立实现，非 symlink），registry 仅按 **L2 entry**（L595）登记。W2 必须裁决 tool-policy 归属（收敛到 L1 并豁免，或保留 L2）并同步 04 篇，见 research/07 §C。

---

## 8. adapters 适配槽生成器（v8.0 新增 · D10）

> **问题**：跨 AI 系统（OpenClaw/Claude Code/Gemini/WorkBuddy/Cursor/OpenAI…）的规则/资产入口格式各异，手写各系统入口文件 → 漂移、双写、平台锁定。
> **方案**：**一份中性总纲（AGENTS.md）+ 一个幂等生成器**，生成各系统入口文件。归属 **L1 适配层新增职责**（与 ADR-012 一致，不新建层）。

### 8.1 输入 / 输出

```mermaid
flowchart LR
  A["AGENTS.md 中性总纲<br/>（规则单点）"] --> G["adapters/sync-adapters.py"]
  S[".agents/skills/<br/>层内 skills（实测 32）"] --> G
  C["capability-profile.yaml<br/>（能力声明）"] --> G
  G --> O1["claude/CLAUDE.md<br/>@import"]
  G --> O2["gemini/settings.json<br/>context.fileName"]
  G --> O3["workbuddy/instructions.md"]
  G --> O4["cursor/rules/*.mdc"]
  G --> O5["openai/skills/*.md"]
  G --> O6["codex/AGENTS.md"]
```

### 8.2 各系统入口映射表

| 系统 | 入口文件 | 生成方式 | 差异补丁 |
|---|---|---|---|
| **OpenClaw** | `AGENTS.md`（本体） | 中性总纲直读 | 无（源） |
| **Claude Code** | `CLAUDE.md` | 首行 `@AGENTS.md` import | 无（import 优先于 symlink） |
| **Codex CLI** | `codex/AGENTS.md`（分级入口，生成物） | `sync-adapters.py` 程序化抽取常驻核心段（导航/速查/重复规则/Memory/铁律/红线/工具/交付/反馈/安全提交） | 27KiB ≤ 32KiB 预算；其余段按需引用 AGENTS.md 本体 |
| **Gemini CLI** | `settings.json` | `context.fileName: ["AGENTS.md"]` | **勿同时列 GEMINI.md**（防双载） |
| **WorkBuddy** | `instructions.md` | 自定义指令文本投影 | 私有 frontmatter 字段（待实测） |
| **Cursor** | `.cursor/rules/*.mdc` | 章节拆分 | 原生直读 |
| **OpenAI** | `skills/*.md` | SKILL.md 打包 | 插件生态不稳定，仅做技能上传 |

### 8.3 硬约束

- **幂等**：重复执行输出一致；生成物纳入 git，diff 非空即告警
- **最小补丁**：每系统差异补丁只补「系统特有入口」，**不复制规则正文**
- **禁 symlink**：Windows 检出（`core.symlinks=false`）与写工具拒写穿 symlink → 用 import
- **降级必披露**：能力不支持时生成器输出降级声明，**禁静默**

### 8.4 能力差异降级表（capability profile）

| 能力 | OpenClaw | Claude/Codex/Gemini | WorkBuddy | 纯 prompt 系统 |
|---|---|---|---|---|
| 机器门禁（pre-commit） | ✅ Git hooks | ✅ 同（与运行时无关） | ⚠️ 提交前声明 | 📋 规则文本 |
| 调度（scheduler-guard） | ✅ launchd | ⚠️ 外部 cron + headless | ⚠️ 内置自动化 | ❌ 不支持（披露） |
| 通道接入 | ✅ 多通道 | ⚠️ CLI 本机 | ✅ 原生多通道 | ⚠️ 平台原生 |
| 记忆/知识库 | ✅ 自建 | ⚠️ 文件 | ⚠️ 平台 | ⚠️ 文件 |

**Always**：生成器按 profile 生成，不支持项写「降级声明」；**Never**：静默丢失能力。

---

## W2 迁移对照（继承率可测）

| 源（v7.3） | 必带内容 | 验收判据 |
|---|---|---|
| §3.2 | §3.2.1 十项契约（含说明列）· §3.2.2 适配层目录规范 · §3.2.3 OpenClaw 映射 · §3.2.4/3.2.5 编码规范/能力盘点 · §3.2.6 L1 自建组件（含状态） | 契约 10 项无删除；适配层目录结构逐字保留；tool-policy 归属已裁决（见 §7 注记） |

---

## 9. 版本历史

| 版本 | 日期 | 变更 |
|---|---|---|
| v8.0 | 2027-01-01 | 新增 §8 adapters 适配槽生成器（D10）+ §8.4 capability profile 降级表；继承 v7.3 §3.2 全部契约 |
| v7.3 | 2026-12 | §3.2.6 L1 自建组件纳入 |
