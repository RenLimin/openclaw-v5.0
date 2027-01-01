# 系统架构

> **🚩 历史基线（v7.3 只读）**
> 本文件是 v7.3 架构总纲，自 2027-01-01 v8.0 正式落位起转为**只读历史基线**。
> **当前生产版本**：v8.0，总纲见 `v8/00-system-architecture-v8.md`（正文 ≤500 行，16 篇分篇承载）。
> 迁移说明见 `v8/12-change-history.md`；架构决策见 `ADR/ADR-202701-040-architecture-v8-0.md`。
> 本文档不再接受内容修订；如需架构变更，改 v8 文档集并更新 ADR。

> 综合开放平台的分层架构设计。本文档是系统建设的**单一事实来源 (Single Source of Truth)**。
>
> **维护原则**：
> - 架构变了 → 改本文档
> - 架构决策变了 → 改本文档 + 新增/更新 ADR
> - 单文件、单一来源、可被审计
> - 2026-08-21 初始化,2026-08-24 重构为运行时抽象范式
> - **所有系统建设的起点**：任何资产/技能/文档设计与建设以本文档为唯一起点（Rex 2027-01-01 指示）；
>   方法论（FDE/Ontology/Harness）只承载与约束业务需求，不构成独立层

## 0. 元信息

| 字段 | 值 |
|---|---|
| 文档版本 | 7.3 (2027-01-01 — ADR 权威目录归并完成：architecture/adr 唯一权威 41 篇；KB/adr 迁出留指针；全库 24 文件活引用改道；§8 决策表补全 40 行；ADR-202601-040 落库。前版 7.2：§7.2 开发流程仲裁（8 步交付物 × FDE 5 阶段）+ 状态体系批量统一。前版 7.1：独立审计 A 类修复（编号重排/技能台账补齐/计数实测校准/状态映射表）。前版 7.0：① §1.4 新增「建设方法论定位」（FDE/Ontology/Harness 为方法论支柱，非层）；② §11 术语表补充方法论/编号集/治理维度术语；③ §3.3 L2 技能表补登治理技能族 4 技能 + 指向系统级技能设计；④ §4 横切新增「建设方法论」行；⑤ §14 新增「近一年问题沉淀索引」；⑥ §12 变更历史登记) |
| 文档状态 | active |
| 运行时 cron | **以 launchctl / scheduler-guard 实查为准**；文档不固化易过时计数（2027-01-01 实测在册 LaunchAgent 5 个有 PID，loaded 任务 20+） |
| 决策状态 | 5 层架构已锁定(ADR-012); 41 篇 ADR accepted（40 编号，023 双份；含 1 篇旧式无 frontmatter 正文 accepted）; L3 全部资产 5 件套完成; L4 组件已上线（见 §3.5 与 `docs/architecture/01-asset-inventory.md`）; Prompt 规则体系 P0-P3 纵切层已定(ADR-202610-035) |
| 配套文档 | `../knowledge-base/README.md` |
| 待办 | 详见演进路线各阶段（L3 已完成，知识库自建系统 0/7 触发条件暂缓） |

---

## 1. 设计原则

| 原则 | 说明 |
|---|---|
| **分层自治** | 每层只依赖下层,禁止跨层调用 |
| **契约稳定** | 层间通过明确定义的接口契约通信,契约变更需走 ADR |
| **运行时抽象** | L2-L4 只依赖抽象契约,不绑定任何具体 Agent 运行时(ADR-012) |
| **适配隔离** | 运行时切换只改 L1 适配层,不影响上层 |
| **复用优先** | 专有业务必须从通用业务层继承,仅叠加专有规则 |
| **治理横切** | 安全、合规、可观测、成本、组织协作作为横切关注点贯穿所有层 |
| **演进可逆** | 每一层的扩展点允许演进,但不得破坏已有契约 |
| **单一来源** | 系统状态以本文档为准;变更必须更新本文档 |
| **原生优先** | 运行时原生已有的能力(并发控制/限流/队列/嵌套深度/会话管理),L2-L4 一律复用,不重复造轮子;L2 只做原生之上的编排逻辑(任务依赖排序/错峰发起/状态跟踪),不做底层并发控制 |

### 1.1 运行时选型原则

> AI Agent 运行时是**可变因素**,系统安装部署后由使用人指定。

| 原则 | 说明 |
|---|---|
| **安装时选型** | 系统安装完成后,由使用人根据业务需求选择 Agent 运行时 |
| **最小契约** | 运行时只需满足 L1 抽象契约(§3.2),不要求功能完全对等 |
| **适配层隔离** | 每个运行时一个适配层,切换时不影响 L2-L4 |
| **当前默认** | OpenClaw 是当前默认运行时(2026-08-24),非唯一选项 |

**可选运行时**(示例,不限于此):

| 运行时 | 适用场景 | 当前状态 |
|---|---|---|
| **OpenClaw** | 全功能 Agent 平台,多通道,插件生态 | ✅ 当前默认 |
| **Claude Code** | 编码为主,CLI 交互 | 📋 可选 |
| **CrewAI** | 多 Agent 协作,工作流编排 | 📋 可选 |
| **LangGraph** | 复杂状态机,精细控制 | 📋 可选 |
| **自研运行时** | 特殊需求,完全定制 | 📋 可选 |

### 1.2 开发状态标记

> 本文档所有「状态」字段使用以下六态标记。

| 标记 | 含义 | 说明 |
|---|---|---|
| 📐 | 设计态 | 纯设计文档,不涉及代码开发 |
| 📋 | 架构预留 | 接口/概念已定义,待后续版本落地 |
| 🚧 | 部分就绪 | 核心能力已有实现,部分子模块待开发 |
| 🔨 | 开发中 | 当前迭代正在实现 |
| 🧪 | 测试中 | 已实现,正在集成测试 |
| ✅ | 已上线 | 生产环境稳定运行 |

**回写规则**: 每次开发迭代完成后,更新对应的状态标记 + 记录版本号/日期。

**状态体系映射表**（registry 生命周期 ↔ 文档 emoji ↔ 含义）：

| registry 生命周期 | 文档 emoji | 含义 |
|---|---|---|
| `draft` | 📐 设计态 / 📋 架构预留 / 🚧 部分就绪 / 🔨 开发中 / 🧪 测试中 | 未验收，任何未升 stable 的状态 |
| `stable` | ✅ 已上线 | 已验收，生产稳定 |
| `deprecated` | 🗑️ 已废弃（**全仓统一图标**，旧 🗂️ 已清零） | 被替代/下线 |
| `archived` | （无 emoji，归档态） | 归档保留，registry 现无实例（2027-01-01 实测） |

> registry 生命周期合法值 `draft/stable/deprecated/archived`（`capability_registry.py` LEGAL_LIFECYCLE）；
> 现网分布 106 stable / 8 deprecated / 2 draft / 0 archived。两套体系不可混用：emoji 描述**开发阶段**，
> registry 生命周期描述**治理状态**；「stable ↔ ✅ 已上线」是唯一等价对。

---
### 1.3 原生优先原则（全局开发设计规范）

> 适用：**所有 L2/L3/L4 新功能、新组件、新机制设计**（不限于会话编排）。
> 背景：每次新功能设计时，容易重复造轮子、与运行时原生能力冲突，导致两层控制打架、系统不稳定。本原则统一判定标准，避免每次重新讨论。
> 详细落地手册：`docs/conventions/dev-standards.md`（三查 + 六问，所有开发设计强制）。

#### 1.3.1 核心判定：做还是不做

| 场景 | 做法 | 依据 |
|---|---|---|
| 运行时原生已有的能力(并发/限流/队列/嵌套深度/会话生命周期等) | **复用，不自己做** | 原生优先，避免两层控制冲突 |
| 原生能力之上的编排/增量逻辑 | **自建，放合适层** | 原生只提供底层原语，上层业务逻辑需要自建 |
| 不同运行时行为不一致的能力 | **L1 适配层统一抽象，L2-L4 只依赖抽象** | 运行时抽象原则(ADR-012) |
| 运行时完全没有的能力 | **评估后自建** | 最小变更，按需建设 |

#### 1.3.2 新功能设计强制 Checklist（每设计必过）

每次设计新 L2/L3/L4 组件前，按以下顺序核查：

1. **查运行时原生能力** — 官方文档里有没有？有就复用，不自己做
2. **查现有 L2 资产** — 资产清单里有没有类似组件？有就复用/扩展，不新建
3. **查现有 L3/L4 资产** — 通用业务层有没有？有就继承，不重复实现
4. **确认职责边界** — 新建组件只做原生之上的增量逻辑，不做底层控制
5. **确认分层位置** — 按职责放对应层，不越级、不跨层
6. **确认可移植性** — L2-L4 不绑定具体运行时，核心逻辑与适配层分离

> 新组件设计时必须遵守本 Checklist，否则不进入建设。详细能力归属表见 `docs/conventions/dev-standards.md`。

### 1.4 建设方法论定位（FDE / Ontology / Harness）

> **Rex 拍板**（2027-01-01）：FDE、本体论等是**建设方法论**，不是架构层，也不是业务需求本身；
> 它们承载与约束业务需求。任何资产建设以本文档（架构）为唯一起点。

| 支柱 | 回答 | 定位 | 权威源 |
|---|---|---|---|
| **FDE**（Spec-Driven Development） | 怎么造 | 5 阶段门禁 DISCOVERY→DESIGN→REVIEW→BUILD→VERIFY（INTAKE 为可选阶段 0）；约束建设顺序，禁止跳过设计直接写代码 | `docs/architecture/BUILD-RULES-asset-construction-v2.0.md` |
| **Ontology**（本体论） | 懂什么 | 业务语义模型（MVBO 五要素：对象/关系/规则/动作/权限）；承载业务需求，规则封装为确定性校验器 | `docs/research/RESEARCH-ontology-enterprise-semantics-v1.0.md` |
| **Harness**（可靠执行） | 怎么跑 | 运行可靠性（检查点/幂等/审批中断/trace/调度接线对账）；约束运行行为 | `docs/research/RESEARCH-harness-reliable-execution-v1.0.md` |

**定位规则**：
- 三者**不构成独立层**，不进入 §2 分层图；作为横切约束（见 §4）作用于全部层。
- 三者**不是问题陈述的起点**——问题从架构分层缺口与横切盲区出发。
- 三者**承载业务需求**：FDE 把需求转为 spec→设计→验收标准；Ontology 把需求转为语义模型；Harness 把需求转为可靠性约束。
- 冲突优先级：P0 身份宪法 > 架构本文档 > 方法论规则（详见 `RULES-MAP-system-norms-v1.0.md` §4）。

---


## 2. 分层架构

### 2.1 全景图

```
┌─────────────────────────────────────────────────────────────┐
│              横切关注点 (Cross-Cutting Concerns)            │
│  安全·合规·可观测·成本·组织协作·知识管理·Prompt治理·建设方法论 │
└─────────────────────────────────────────────────────────────┘
                          ▲
┌─────────────────────────────────────────────────────────────┐
│  L4  专有业务层 (Proprietary Business Layer)                 │
│      · 继承通用业务能力 + 专有业务规则                       │
│      · 运行时无关                                            │
├─────────────────────────────────────────────────────────────┤
│  L3  通用业务层 (Generic Business Layer)                     │
│      · 跨场景通用业务能力                                    │
│      · 运行时无关                                            │
├─────────────────────────────────────────────────────────────┤
│  L2  基础设施层 (Infrastructure Layer)                       │
│      · 自定义组件 / 系统资产                                 │
│      · 只依赖 L1 抽象契约,不绑定具体运行时                   │
├─────────────────────────────────────────────────────────────┤
│  L1  运行时抽象层 (Runtime Abstraction Layer)                │
│      · 定义 Agent 运行时的最小能力契约                       │
│      · 当前实现: OpenClaw (适配层: adapters/openclaw/)       │
│      · 适配层: adapter.py / config.py / health.py            │
│      · 可替换: Claude Code / CrewAI / LangGraph / 自研       │
├─────────────────────────────────────────────────────────────┤
│  L0  系统安装层 (Installation Layer)                         │
│      · 0→1 安装 / 运行时选型 / 环境验证                      │
│      · 一键部署 + 适配层初始化                               │
└─────────────────────────────────────────────────────────────┘
```

### 2.2 调用关系

```
L4 → L3 → L2 → L1 → L0    (允许)
L4 → L2 / L1 / L0         (禁止 — 跨层调用)
L3 → L4                   (禁止 — 反向依赖)
L1 → 任何上层              (禁止 — 反向依赖)
```

**允许的**:
- 上层调用下层(逐层,不跳跃)
- 同层内通过契约调用
- L0 被 L1 调用(安装层提供环境信息)

**禁止的**:
- 任何层"穿越"调用下下层
- 任何层反向依赖
- L2-L4 直接调用具体运行时 API(必须通过 L1 抽象接口)

---

## 3. 各层详细职责

### 3.1 L0 — 系统安装层 (Installation Layer)

**来源**: 自定义

**职责**: 从零到可运行(0 → 1),包括运行时选型和适配层初始化。

**安装流水线**:

| 步骤 | 内容 | 产出 |
|---|---|---|
| 0.0 | 环境检测(OS/依赖/网络/权限) | 环境报告 |
| 0.1 | 运行时选型(使用人指定) | 运行时配置 |
| 0.2 | 运行时安装(含依赖) | 可用运行时 |
| 0.3 | 适配层初始化 | L1 抽象接口就绪 |
| 0.4 | 系统验证(契约测试) | 验证报告 |
| 0.5 | 快照入库 | 可回溯的基线 |

**选型流程**:

```
使用人指定运行时
  └→ 检查运行时是否满足 L1 最小契约(§3.2)
       ├→ 满足 → 安装运行时 + 初始化适配层
       └→ 不满足 → 提示缺失能力,要求补充适配层或选择其他运行时
```

**当前状态**: 🚧 部分就绪（OpenClaw 全流程可跑通，其他运行时 registry 预留）

#### 3.1.1 L0 双子层划分（见 §3.1.2）

L0 包含两个同级子层：

| 子层 | 目录 | 职责 | 状态 |
|---|---|---|---|
| **L0 Install**（安装侧） | `L0-install/` | 运行时选型、安装流水线、契约测试、部署清单 | 🚧 部分就绪 |
| **L0 Gateway**（网关侧） | `L0-gateway/` | 消息接入、认证鉴权、会话管理、消息路由 | 📋 架构预留（参考设计；已移交运行时原生通道，ADR-037 / Rex 2026-11-27） |

> L0 Install 管"怎么装"，L0 Gateway 管"消息怎么进出"。两者同属 L0 系统外层，但职责正交。

**设计文档**: `L0-install/DESIGN.md`

**运行时注册表**: `L0-install/registry/`（每个运行时一个 YAML 文件）

**安装引擎**: `L0-install/installer/`（六步流水线 + 主入口）

**契约测试**: `L0-install/contract/test_contract.py`（L1 十项能力验证）

**部署清单**: `L0-install/manifest/`（系统资产 + 运行时部署映射）

#### 3.1.2 L0 Gateway — 消息网关与接入层

**目录**: `L0-gateway/`

**职责**: 系统的流量入口与出口，负责所有外部通道的接入、认证、会话生命周期管理与消息路由。

> **状态变更（ADR-037，2026-11-27）**：以上职责自即日起由**运行时原生通道**承担（§3.2.3 映射表逐条列明：通道接入 / 凭据管理 / 沙箱隔离 / 会话生命周期均为 ✅）。`L0-gateway/` 三组件**归档为参考设计**（骨架代码保留，不进入生产链路），仅在未来引入无原生通道能力的新运行时按本设计启用。本节设计内容继续有效，作为参考实现。

**架构模式**: 管道-过滤器。每条入站消息经过处理链：认证 → 限流 → 协议转换 → 路由 → 会话绑定 → L1 Agent。

| 组件 | 目录 | 职责 | 状态 |
|---|---|---|---|
| auth-gateway | `L0-gateway/components/auth-gateway/` | 身份认证（签名/Token/API Key）、接入授权、速率限制、审计日志 | 📋 架构预留 |
| channel-router | `L0-gateway/components/channel-router/` | 入站接收、协议转换、路由分发、出站投递、通道注册 | 📋 架构预留 |
| session-manager | `L0-gateway/components/session-manager/` | 会话创建/查找/恢复/状态流转（active→idle→archived→deleted） | 📋 架构预留 |

**入站流程**:
```
通道适配器接收原始消息
  → 转为统一 InternalMessage
  → AuthProvider 验证身份
  → RateLimiter 检查速率
  → SessionManager 获取或创建会话
  → Router 路由到目标 Agent（通过 L1 RuntimeAdapter 触发执行）
```

**设计决策**:

| 决策 | 选择 | 理由 |
|---|---|---|
| 消息模型 | 统一内部 Message 模型 | 通道协议差异在 adapter 层消化 |
| 会话存储 | 抽象 SessionStore 接口 | 默认内存实现，可切换到 Redis/L1 Memory |
| 认证模型 | 可插拔 AuthProvider | 不同通道用不同认证方式 |
| 限流策略 | 令牌桶 + 漏桶组合 | 突发流量用令牌桶，持续流量用漏桶 |

**依赖**: L1 RuntimeAdapter（session-manager 持久化依赖 L1 Memory）

**演进方式**:
- 新增运行时 = 新增适配层 + 选型选项
- 不影响已有 L2-L4
- 新增通道 = 新增 channel-router 适配器

### 3.2 L1 — 运行时抽象层 (Runtime Abstraction Layer)

**来源**: 抽象契约(自定义) + 适配层(按运行时)

**职责**: 定义 Agent 运行时的最小能力契约,隔离具体实现。

**设计约束**:
- **不可直接调用**: L2-L4 只能通过抽象接口调用,不能直接引用具体运行时 API
- **最小契约**: 只抽象当前实际需要的接口,不为未来假设过度设计
- **适配层隔离**: 每个运行时一个适配层,放在 `L1_runtime/adapters/<runtime>/` 目录下（物理目录用下划线 `L1_runtime`：它是可被 `import` 的 Python 包，连字符是非法标识符）

#### 3.2.1 L1 最小能力契约

Agent 运行时必须提供以下能力,无论底层框架是什么:

| # | 能力 | 抽象接口 | 说明 |
|---|---|---|---|
| 1 | **Agent Loop** | `execute(message, context) → response` | 接收消息,推理,工具调用,返回结果 |
| 2 | **工具执行** | `register_tool(name, schema, fn)` / `call_tool(name, input) → output` | 注册和调用工具 |
| 3 | **记忆** | `memory_read(key)` / `memory_write(key, val)` / `memory_search(query)` | 持久化记忆读写检索 |
| 4 | **定时调度** | `schedule(cron, task)` / `cancel(task_id)` / `list_schedules()` | 定时触发任务 |
| 5 | **通道接入** | `register_channel(name, adapter)` / `send_message(channel, msg)` | 消息输入输出 |
| 6 | **配置管理** | `config_get(path)` / `config_set(path, val)` / `config_validate()` | 配置读写校验 |
| 7 | **凭据管理** | `credential_get(ref)` / `credential_rotate(ref)` | 凭据安全引用和轮转 |
| 8 | **沙箱隔离** | `sandbox_execute(command, opts) → result` | 隔离执行环境 |
| 9 | **上下文管理** | `context_status() → tokens` / `context_compact()` | 上下文状态查询和压缩 |
| 10 | **健康检查** | `health() → status` | 运行时健康状态 |

#### 3.2.2 适配层规范

```
L1_runtime/
├── adapters/                          ← 适配层（按运行时隔离）
│   ├── base/                          ← 抽象基类（Runtime/MEMORY/Channel/Sandbox/Credential 接口）
│   ├── openclaw/                      ← 当前默认实现
│   │   └── openclaw/
│   │       ├── adapter.py             ← L1 抽象接口的 OpenClaw 实现
│   │       ├── runtime_adapter.py     ← 运行时适配器
│   │       ├── config.py              ← OpenClaw 特有配置映射
│   │       └── health.py              ← OpenClaw 健康检查
│   ├── registry.py                    ← 适配层注册表
│   ├── claude-code/                   ← 未来可选(待实现)
│   ├── crewai/                        ← 未来可选(待实现)
│   └── custom/                        ← 自研运行时(待实现)
└── components/                        ← L1 自建组件
    ├── tool-policy/                   ← 工具策略与权限（骨架）
    ├── context-bus/                   ← 跨层事件总线（骨架）
    ├── agent-registry/                ← Agent 注册与发现（骨架）
    └── telemetry/                     ← 遥测与指标收集（骨架）
```

适配层职责:
- 将 L1 抽象接口翻译为具体运行时的 API 调用
- 处理运行时特有概念到抽象契约的映射
- 提供运行时健康检查和能力报告
- 版本绑定: 适配层与运行时版本同步更新

#### 3.2.3 当前默认运行时: OpenClaw

> OpenClaw 是当前默认 Agent 运行时(2026-08-24),通过适配层实现 L1 抽象契约。

**OpenClaw 能力到 L1 契约的映射**:

| L1 契约 | OpenClaw 实现 | 备注 |
|---|---|---|
| Agent Loop | 内置 agent loop + 模型路由 | 自动 prompt 组装,会话管理 |
| 工具执行 | 运行时工具系统 | 通过 ToolPolicy 控制可见工具集 |
| 记忆 | 运行时记忆系统 | 语义检索(当前: 本地 embedding) |
| 定时调度 | 运行时调度器 | 支持 cron/every/event 三种调度 |
| 通道接入 | 运行时通道系统 | 当前: WeCom + webchat |
| 配置管理 | 运行时配置系统 | 结构化配置,支持加密引用 |
| 凭据管理 | 运行时凭据系统 | 集中式安全存储,支持轮转 |
| 沙箱隔离 | 运行时沙箱 | 容器后端,非主会话隔离 |
| 上下文管理 | 运行时上下文系统 | 自动压缩 + 溢出防护状态机 |
| 健康检查 | 运行时自检 | 全面健康状态报告 |

**OpenClaw 特有概念**(仅在适配层内部使用,L2-L4 不可见):

| 概念 | 说明 | L2-L4 是否可见 |
|---|---|---|
| `tools.profile` | 工具白名单配置 | ❌ 抽象为 ToolPolicy |
| `tools.alsoAllow` | 工具追加允许 | ❌ 抽象为 ToolPolicy |
| `plugins.allow` | 插件白名单 | ❌ 抽象为 PluginRegistry |
| `SecretRef` | 凭据引用机制 | ❌ 抽象为 CredentialProvider |
| `heartbeat` | 心跳轮询 | ❌ 抽象为 HealthCheck |
| `compaction.model` | 压缩模型委托 | ❌ 抽象为 ContextManager |

**OpenClaw 版本**: 2026.9.8 (fc23bc8) (适配层需同步更新)

#### 3.2.4 编码规范（强制）

> 硬性规则，保障移植性：
> - ❌ L2-L4 代码不允许 `import openclaw`（除非通过 L1 适配层导入）
> - ❌ L2-L4 代码不允许直接调用 `openclaw.*` 方法
> - ✅ 所有运行时能力必须通过 `L1_runtime` 抽象接口调用
> - ✅ 切换运行时只需要修改 L1 适配层，不需要修改 L2-L4
> 
> **理由**：保障跨 AI Agent 移植性——不同运行时只需要换适配层，业务层代码不动。

#### 3.2.5 L1 能力使用盘点(2026-08-24 实查)

| L1 能力 | 使用状态 | 说明 |
|---|---|---|
| Agent Loop | ✅ 全量使用 | 主 agent + 定时任务隔离运行 |
| 工具执行 | ✅ 使用 | 通过 ToolPolicy 控制可见工具集 |
| 记忆 | ✅ 全量使用 + 自建监控 | 语义检索 + 健康监控 |
| 定时调度 | ✅ 使用 | 以 launchctl / scheduler-guard 实查为准（文档不固化易过时计数） |
| 通道接入 | ⚠️ 部分使用 | 当前: WeCom + webchat |
| 配置管理 | ✅ 全量使用 | + 自建变更治理(ADR-007) |
| 凭据管理 | ✅ 全量使用 | 集中式凭据存储 |
| 沙箱隔离 | ✅ 已启用 | 容器后端,非主会话隔离 |
| 上下文管理 | ✅ 全量使用 | 自动压缩 + 溢出防护状态机 |
| 健康检查 | ✅ 全量使用 | 全面自检 + 行为探针 |

#### 3.2.6 L1 自建组件（2026-09-11 纳入）

L1 层除适配层外，还包含以下自建组件。这些组件**仅依赖 L1 抽象契约**，为 L2/L3 提供横切能力。

| 组件 | 目录 | 职责 | 状态 |
|---|---|---|---|
| **tool-policy** | `L1_runtime/components/tool-policy/` | 工具白/黑名单、策略评估（allow/deny/need-approval）、速率限制 | ✅ 已实现 |
| **context-bus** | `L1_runtime/components/context-bus/` | 跨层事件发布/订阅、请求/响应、上下文传播（trace_id/会话/用户身份） | ✅ 已实现 |
| **agent-registry** | `L1_runtime/components/agent-registry/` | Agent 声明式注册、按能力/角色/标签发现、实例化 | ✅ 已实现 |
| **telemetry** | `L1_runtime/components/telemetry/` | 指标（计数器/直方图/计时器）、分布式追踪、结构化日志收集 | ✅ 已实现 |
| **error-handler** | `L1_runtime/components/error-handler/` | 统一错误处理策略（分级/重试/降级/熔断）、错误分类模型 | ✅ 已实现 |

> **定位**：L1 自建组件是 L1 层的"能力增强"，为上层提供标准化的横切服务。与 L2 的区别在于——L1 组件**仅依赖 L1 抽象契约**，而 L2 组件依赖 L1 + 可能依赖其他 L2。

### 3.3 L2 — 基础设施层 (Infrastructure Layer)

**来源**: 自定义

**职责**: 封装/适配 L1 能力,提供本系统专用的基础设施服务。

**关键约束**:
- **只依赖 L1 抽象契约**,不直接调用具体运行时 API
- 提供给 L3 的接口必须稳定(契约变更需 ADR)
- 不感知 L3 / L4 的业务含义
- 运行时切换时,L2 组件**无需修改**(适配层吸收差异)

**组件分类**(按职能):

| 组件类 | 说明 | 状态 | 标记 |
|---|---|---|---|
| **配置管理** | 变更治理(快照/审计/漂移检测) | 已上线 | ✅ |
| **可观测性适配** | logging、metrics、tracing | 已上线 | ✅ |
| **持久化适配** | memory、文件、KV、未来 SQL/NoSQL | 已上线 | ✅ |
| **知识库能力** | Markdown 解析/索引/三维查询/交叉引用/渲染/导出 | 已上线 | ✅ |
| **系统备份** | 每日自动 Git 备份 + 手动备份 + 验证/恢复 | 已上线 | ✅ |
| **凭据管理** | 集中式 secrets 存储、SecretRef 解析 | 已上线 | ✅ |
| **工具策略** | 工具可见性治理(三态模型) | 已上线 | ✅ |
| **上下文管理** | 自动压缩 + 溢出防护状态机 | 已上线 | ✅ |
| **记忆语义检索** | 本地 embedding + 向量索引 + 健康监控 | 已上线 | ✅ |
| **沙箱隔离** | Docker 后端 + 加固基线 | 已上线 | ✅ |
| **会话生命周期管理** | 自动清理过期会话(分级策略 + deleteAfterRun),每日 02:00 cron | 已上线 | ✅ |
| **错误自动处理** | 检测→分级→自愈闭环(Error Contract),每 2h cron + provider 探测 | 已上线 | ✅ |
| **模型调度** | 智能模型路由(多级 fallback + token 压缩 + 用量感知) | 已上线 | ✅ |
| **Office 文档生成** | Word/Excel/PPT 文件生成（python-docx/openpyxl/xlsxwriter/pptxgenjs） | 已上线 | ✅ |
| **文档数字化(OCR)** | 扫描件/图片→高精度文本（多引擎+预处理+版面分析+纠错） | 已上线 | ✅ |
| **工具/技能封装** | domain-specific skills、工具二次封装 | 复用 + 自建 | 🚧 |
| **调度/任务编排** | 定时任务、隔离运行、心跳 | 复用 L1 | 📋 |
| **会话恢复** | 长任务断点续跑 + 失败自动重试 | 已上线 | ✅ |
| **Web 通用组件** | Design Tokens 设计系统 + 模板宏 + 静态资源 + 视觉回归测试 + UI 验收体系 | v2.0 升级中 | ✅ |
| **维护工具** | Colima/Docker 健康检查 + 仓库维护 | 已上线 | ✅ |

**L2 层技能体系**（`L2-infra/skills/`）:

| 技能 | 目录 | 职责 | 状态 |
|---|---|---|---|
| **dag-orchestrator** | `L2-infra/skills/dag-orchestrator/` | DAG 工作流编排器：将复杂任务分解为有向无环图，按依赖排序执行 | ✅ 已上线 |
| **role-library** | `L2-infra/skills/role-library/` | 标准化 Agent 角色库：按角色定义执行任务，支持角色切换 | ✅ 已上线 |
| **ocr-digitalization** | `L2-infra/skills/ocr-digitalization/` | OCR 技能层：封装底层 OCREngine 为可调用技能，含检查清单 | ✅ 已上线 |
> **状态取值口径**: `已上线` 要求 **ADR + DESIGN.md + 实现** 三件齐备。

**L2 治理技能族**（`L2-infra/skills/`，2026-12 建成）:

| 技能 | 目录 | 职责 | 状态 |
|---|---|---|---|
| **system-asset-inventory** | `L2-infra/skills/system-asset-inventory/` | 系统资产事实盘点（A–K 七族引擎，零写） | ✅ 已上线 |
| **system-governor** | `L2-infra/skills/system-governor/` | 运行态资产治理（L0–L3 闸门 + 4 类处置建议；组件 `governor.py`） | ✅ 已上线 |
| **system-health-check** | `L2-infra/skills/system-health-check/` | 系统健康检查 | ✅ 已上线 |
| **custom-asset-assessment** | `L2-infra/skills/custom-asset-assessment/` | 契约符合性评估 + 编号整改方案 + 归档（只写报告，不执行清理） | 🚧 建设中（draft，验收后升 stable） |

| **git-index-misalignment-diagnosis** | `L2-infra/skills/git-index-misalignment-diagnosis/` | git index 与工作区不一致的诊断与处置（隔离 index 提交、index 假象识别） | ✅ 已上线 |
| **meeting-minutes** | `L2-infra/skills/meeting-minutes/` | 会议纪要技能：录音/转写 → 结构化纪要 + 待办提取 | ✅ 已上线 |
| **model-scheduling** | `L2-infra/skills/model-scheduling/` | 模型调度技能层（与组件 `model-scheduling` 同名，技能入口） | ✅ 已上线 |
| **ontology-identity-gate** | `L2-infra/skills/ontology-identity-gate/` | 本体身份门禁：资产身份/本体一致性校验（与 assessment 同构范式） | ✅ 已上线 |
| **pdf-toolkit** | `L2-infra/skills/pdf-toolkit/` | PDF 工具集：解析/拆分/合并/提取 | ✅ 已上线 |
| **web-ui-design** | `L2-infra/skills/web-ui-design/` | Web UI 设计规范与实现（Tokens + 视觉回归） | ✅ 已上线 |

> **L2 技能体系系统级设计**：见 `docs/architecture/DESIGN-OUTLINE-system-skill-governance-v1.0.md`（全资产技能分类法、加载顺序、治理族、命名/生命周期/归档统一规则）。

**已建设组件四件套清单**:

| 组件 | ADR | DESIGN.md | 实现 | 验证方式 |
|---|---|---|---|---|
| 可观测性 | 004 | `L2-infra/components/observability/` | `L2-infra/components/observability/scripts/agent_observer.py` | `--daily --jsonl` 实跑 |
| 凭据管理 | 005 | `L2-infra/components/credentials/` | `L2-infra/components/credentials/credentials.sh` | `scan_secrets.sh` |
| 持久化 | 006 | `L2-infra/components/persistence/` | `persistence/` (connection/repository/migration/schemas) | 迁移幂等测试 |
| 配置管理 | 007 | `L2-infra/components/config/` | `L2-infra/components/config/config.sh` | `config.sh diff` 漂移检测 |
| 工具策略 | 008 | `L2-infra/components/tool-policy/` | `L2-infra/components/tool-policy/tool_policy_audit.sh` | 六项审计 |
| 记忆嵌入计算 | 009 | `L2-infra/components/memory-embedding/` | 本地 GGUF 嵌入模型管理 + 向量计算 | memory_search / knowledge-base 依赖 |
| 知识库能力 | 010 | `L2-infra/components/knowledge-base/` | 通用向量知识库(解析/分块/向量化/索引/检索/管理) + kb_index 工具 | 43 个单元测试 + pre-commit 阻塞 |
| Office 文档生成 | 011 | `L2-infra/components/office-generation/` | unified SDK: create/read/update/parse/convert (v2.0.0) + 6 库工具链(python-docx/docxtpl/openpyxl/xlsxwriter/pandas/python-pptx) + pptxgenjs-pro 技能 | 6/6 库实测通过 |
| 文档数字化(OCR) | 023 | `L2-infra/components/ocr-digitalization/` | L2标准组件: OCREngine统一API + 4后端自动发现 + 预处理管线 + 质量评分 + 后处理纠错 + PDF原生提取 | v2.0升级 · 113个测试通过 |
| Workspace 临时清理 | 034 | `L2-infra/components/workspace-temp-cleanup/` | L2标准组件 INFRA-CLN-001: tempcleanctl（识别/判定/dry-run/trash 执行/verify）+ 临时资产标记约定(目录命名+`.openclaw-temp.json`) + cron isolated 每日03:30 清理 | 13 tests 全绿 · cron 手动 run 端到端 ok |

**已建设组件清单**(详细):

1. **上下文管理** (2026-08-21 初始化, 10-10 升级为四层防护)
   - 组件 ID: 上下文管理配置 + 溢出防护状态机 + 四层自动恢复体系
   - 功能: **四层防护** + 生命周期治理，全覆盖
     - **第 1 层（配置优化）**: Auto-compaction safeguard 模式 + contextPruning cache-ttl + maxHistoryShare 0.7 + reserveTokensFloor 10000 + bootstrapMaxChars 15000
     - **第 2 层（实时拦截）**: Context Guardian 插件 — 主动监控 context 压力 + 动态裁剪大 tool result + 提前触发压缩
     - **第 3 层（cron 巡检兜底）**: 三层自动恢复 — `/compact` 预警 → `/reset soft` 恢复 → `/new` 终极兜底 + 任务持久化恢复
     - **第 4 层（治理规范）**: 长任务 subagent 化 + 大内容落盘 + MEMORY/AGENTS 定期归档瘦身
   - 生命周期治理: 会话生命周期管理 cron(每日 02:00)替代原 session pruning，分级清理过期会话 + deleteAfterRun
   - Subagent 保护: 分段执行 + runTimeoutSeconds + 输出精简(见 AGENTS.md 规范)
   - Compaction fallback: 同 provider 模型复用 + memoryFlush 独立模型兜底
   - 溢出防护状态机: NORMAL → WARN(80%) → ERROR(95%) → RECOVERED
     - 预警（80%）: 自动 `/compact` 预压缩
     - 危险（95%）: `/reset soft`（保留 transcript，清会话状态）
     - 终极: 保存任务到 `memory/current-task.md` + `/new` 开新会话
   - 关键配置(2026-10-10 升级):
     - `compaction.mode: "safeguard"` / `keepRecentTokens: 30000` / `maxActiveTranscriptBytes: "6mb"`
     - `compaction.maxHistoryShare: 0.7` / `compaction.reserveTokensFloor: 10000`
     - `compaction.midTurnPrecheck.enabled: true` / `compaction.notifyUser: true`
     - `contextPruning.mode: "cache-ttl"` / `contextPruning.ttl: "15m"`
     - `bootstrapMaxChars: 15000`
   - contextWindow 校准(实测二分探边界):
     - ark-code-latest: 229376(224k) / deepseek-v4-flash: 1048576 / glm-5.3: 1M / minimax-m3: 1M
   - 文档: `components/context-management/DESIGN.md` / ADR-202610-032

2. **配置管理** (2026-08-22)
   - 组件 ID: `L2-infra/components/config/config.sh` + `config-snapshots/`
   - 定位: **治理封装**,不重新实现运行时的配置读写
   - 解决的四个治理问题:
     - P1 变更不可追溯 → 脱敏快照入 git
     - P2 "应用成功"≠"生效" → 四步流程固化,强制读回确认
     - P3 能力声明靠推断 → 实测探边界
     - P4 配置漂移无人发现 → `--check` 模式 + pre-commit 提醒
   - 关键子命令: `audit` / `snapshot` / `diff` / `apply <patch>` / `probe <model>`
   - 脱敏策略: 精确字段名匹配 + 白名单
   - ADR: ADR-007

3. **工具策略治理** (2026-08-22)
   - 组件 ID: `L2-infra/components/tool-policy/tool_policy_audit.sh`
   - 核心认知: **「允许」≠「可用」** —— 三态治理(denied / allowed-but-broken / allowed-and-working)
   - 当前策略: 最小权限原则,基础工具集 + 显式追加
   - 实测发现: 记忆检索静默降级(缺 embedding provider)· 12 技能缺依赖
   - ADR: ADR-008

4. **知识库能力** (2026-08-23)
   - 组件 ID: `L2-infra/components/knowledge-base/kb_index.py`
   - 定位: **工具链层**(非服务层)。Markdown 是永久单一来源,本组件只读
   - 能力: `--validate` / `--stats` / `--query` / `--tags` / `--xref` / `--emit-index` / `--json` / `--render` / `--export`
   - 契约: 不反向写内容文件(唯一例外: INDEX.md 标记区,纯派生视图)
   - 治理: pre-commit 第 3 段 — 阻断性错误拒绝提交
   - ADR: ADR-010

5. **凭据管理** (2026-08-21)
   - 组件 ID: `L2-infra/components/credentials/credentials.sh`
   - 方案: 文件存储 + SecretRef provider + 标准生命周期(add/rotate/revoke/audit)
   - ADR: ADR-005

6. **持久化适配** (2026-08-21)
   - 组件 ID: `persistence/` (connection/repository/migration/schemas)
   - 方案: SQLite + Repository 模式 + 版本化迁移
   - 演进路径: sqlite3 stdlib → SQLAlchemy Core → PostgreSQL
   - ADR: ADR-006

7. **记忆语义检索** (2026-08-22)
   - 组件 ID: `L2-infra/components/observability/scripts/memory_search_monitor.py`
   - 方案: 本地 GGUF embedding(零成本/零外发) + 向量索引
   - 健康监控: 行为探针三态判据(ok / degraded / down) + 注入故障双向验证
   - ADR: ADR-009

8. **沙箱隔离** (2026-08-24)
   - 组件 ID: Docker 后端 + 加固基线
   - 方案: colima 0.10.3 + docker 29.7.2 + 自定义沙箱镜像
   - 基线: `workspaceAccess=ro` / `readOnlyRoot` / `network:none` / `capDrop:ALL`
   - 验证: 子会话 uid=1000(sandbox) + 写拦截 + 断网 + 上层通道正常

9. **会话生命周期管理** (2026-08-24, 08-26 状态更新)
   - 组件 ID: `pruneAfter=48h` + `deleteAfterRun` + 分级策略 (cron 已重建，每日 02:00 执行)
   - 功能: 自动清理过期会话,保持会话存储健康
   - 分级策略:
     - 主会话: 永不清理
     - cron run: 完成后立即清理(deleteAfterRun)
     - 已完成 subagent: 7d 后清理
     - 探测会话: 24h 后清理
     - 每日 02:00 自动执行 `sessions cleanup --enforce`
   - 保护: `--active-key agent:main:main` 保护主会话
   - **当前状态**: ✅ 已上线 — cron 任务已重建（ID: 2f7846b7，每日 02:00，状态 ok），分级清理策略生效
   - ADR: ADR-013
   - 设计: 功能已集成至「上下文管理」组件（§3.3 #1 生命周期治理子模块），无独立 DESIGN.md

10. **错误自动处理** (2026-08-24, 08-26 状态更新)
    - 组件 ID: Error Contract 分级 + cron 扫描 (cron 已重建，每 2h 执行)
    - 功能: 检测→分级→自愈闭环
    - 检测: 每 2h 扫描 cron runs 失败 + 上下文水位 + 记忆检索健康
    - 分级: Sev1-4(对齐 ADR-011 Error Contract)
    - 自愈: 记忆降级→重建索引 / 上下文溢出→分流 / cron 失败→记录模式
    - 通知: Sev1 立即通知 / Sev2 下次 heartbeat / Sev3-4 日志
    - **当前状态**: ✅ 已上线 — cron 任务已重建（ID: 2f7846b7，每日 02:00，状态 ok），分级清理策略生效
    - ADR: ADR-014
    - 设计: 功能已集成至「错误自动处理」组件（§3.3 #10），无独立 DESIGN.md

11. **模型调度** (2026-08-24, 09-03 增强)
    - 组件 ID: `model-scheduling/`
    - 功能: 智能模型路由 — 按任务类型、用量、网络健康选择最优模型
    - 核心能力:
      - 模型注册表: `config/models.yaml`(从 openclaw.json 自动同步)
      - 路由规则: `config/routing.yaml`(多级 fallback + token 压缩)
      - 用量追踪: `config/usage.json`(每周从 provider API 获取)
      - 健康探测: 每小时 ping provider,标记不可用
      - **model ID 验证**: 每次 health_check 对每个配置的 model 发最小推理请求,检测 model ID 是否实际可用(2026-09-03 新增)
      - 任务分类: coding / reasoning / research / chat → 不同模型策略
    - 多级 fallback: L1 优先 → L2 降级 → L3 保底
    - Token 压缩: 参考 9router RTK,对超大工具输出截断(git diff > 200 行 → 100 行)
    - 设计约束:
      - 只读 openclaw.json(通过 `config get`),绝不写入
      - 外部文件存储所有状态,故障不影响系统运行
      - 变更前必须 dry-run + 读回验证
    - 脚本: `sync_models.py` / `fetch_usage.py` / `router.py` / `health_check.py` / `proxy.py` / `config_watcher.py`
    - 代理服务: `proxy.py`(:3000,智能路由 + 跨 vendor fallback + health TTL 自动降级)
    - **OpenClaw 集成**: 注册为 custom provider (`models.providers.model-scheduling` → baseUrl 127.0.0.1:3000)
      - session model 设为 `model-scheduling/auto` 时，Gateway → proxy → 智能路由 + fallback
      - 注册脚本: `scripts/register_provider.py`（支持 --dry-run / --force / --unregister）
      - 分层设计: proxy 是标准 OpenAI-compatible endpoint，与 OpenClaw 解耦，可移植到其他运行时
    - 热更新: `config_watcher.py`(文件变更 → ≤ 10 秒自动生效)
    - 自动启动: LaunchAgent `ai.openclaw.model-scheduling`(开机自启 + 崩溃重启)
    - 回退方案: `config/rollback_main_agent.json` + `config/rollback_defaults.json` + `config/rollback_provider.json`
    - 设计: `model-scheduling/DESIGN.md`
    - 注册状态: ✅ 已注册（2026-09-16）

12. **Office 文档生成** (2026-08-31)
    - 组件 ID: 011
    - 功能: 按需求 + 原始数据生成 Word/Excel/PPT 文件
    - 工具链:
      - Word: python-docx(主力) + docxtpl(模板渲染)
      - Excel: openpyxl(读写+格式) + xlsxwriter(大数据写入) + pandas(快导出)
      - PPT: pptxgenjs(高质量,已有技能 pptxgenjs-pro) + python-pptx(Python原生批量)
    - 实测验证: 6/6 库全部通过实测
      - sample_word.docx (38KB) — 标题/表格/样式/页眉页脚
      - rendered_working.docx (37KB) — 模板渲染/段落循环/条件
      - sample_excel.xlsx (9.7KB) — 多sheet/公式/条件格式/图表
      - sample_xlsxwriter.xlsx (273KB) — 10000行/0.05s/数据条/图表
      - sample_pandas.xlsx (6.6KB) — DataFrame导出/多sheet
      - sample_ppt.pptx (42KB) — 3页/表格/柱状图/备注
    - 已知限制: docxtpl表格循环bug / xlsxwriter只写不改 / openpyxl number_format需单独赋值
    - ADR: ADR-016
    - 设计: `L2-infra/components/office-generation/DESIGN-v1.0.md`


13. **会话隔离与共享** (2026-09-02)
    - 组件 ID: 013 (ADR-202609-024)
    - 功能: 跨会话状态协作 — 默认隔离 + 显式共享
    - 协议层(零耦合,纯文件/数据结构):
      - Task Protocol: `tasks/<task_id>/TASK.yml`(任务定义 + goals + blockers)
      - State Protocol: `state/` 命名空间(scope: session/task/project/user/global)
      - Event Protocol: `tasks/<task_id>/events.jsonl`(审计日志)
    - 分层约束: L2 服务层只依赖 L1 抽象契约(ADR-012);OpenClaw hooks 仅在适配层
    - 与现有组件正交:
      - 会话生命周期(ADR-013): 管清理,本组件管共享 → 不冲突
      - 上下文管理(ADR-018): 管溢出,本组件管共享 → 不冲突
      - 错误自动处理(ADR-014): 管故障,supervisor 归其管 → 范围不膨胀
    - **任务编排子模块(2026-09-08 并入)**: 多子会话并行编排 — 任务依赖排序 + 错峰发起 + 批量调度
      - 业务场景: 多子会话并行建设(读 tasks/ 待办 → 排序 → 错峰发起原生 sessions_spawn)
      - 并发控制/嵌套深度/限流 → 复用运行时原生,不在组件内实现
      - 实现: P1 阶段扩展(scripts/ + 适配层),见 DESIGN.md §6
    - 当前状态: ✅ 已落地(CLI 可用: task-init/state-write/event-log; 协议层 + 任务卡模板已验证)
    - ADR: ADR-202609-024
    - 设计: `L2-infra/components/session-isolation/DESIGN-v1.0.md`


### 新增 L2 基础设施组件（2026-09-07 补全）

| 组件 | ADR | DESIGN.md | 实现 | 当前状态 |
|---|---|---|---|---|
| 系统备份 | ADR-021 | `L2-infra/components/backup/` | `config_snapshot.py` | ✅ 已上线 |
| MCP Server 适配 | 无 | `L2-infra/components/mcp-server/` | 适配层契约 | 📋 预留（目录待建） |
| 可观测性适配 | ADR-004 | `L2-infra/components/observability/` | `agent_observer.py` | ✅ 已上线 |
| OCR 文档数字化 | ADR-023 | `L2-infra/components/ocr-digitalization/` | L2标准组件: 多后端引擎 + 预处理管线 + 质量评分 + 后处理纠错 + 批量处理 | ✅ v2.0 已上线 |
| ~~会话任务编排~~ | — | ~~`L2-infra/components/session-orchestrator/`~~ | ~~独立组件~~ → **并入 session-isolation 子模块** | ❌ 已废弃 |

**L2 组件职责边界（避免重复建设，全组件适用）**：

| 组件 | 管什么 | 不管什么 | 协同关系 |
|---|---|---|---|
| **model-scheduling** | 用哪个模型（路由/健康/用量/预算） | 什么时候发、发多少个 | 编排发起任务前调用它选模型 |
| **session-isolation** | 任务卡/状态/事件协议 + **任务编排子模块**(依赖排序/错峰发起/批量调度) | 并发上限/限流/嵌套深度（复用原生） | 调用原生 `sessions_spawn` 发起，并发由运行时控制 |
| **context-management** | 上下文窗口估算/分段策略 | 任务编排/并发控制 | 编排参考它的预算决定是否错峰 |

> 以上边界基于「原生优先」原则；任何新组件加入前先过 §1.3.2 Checklist + `docs/conventions/dev-standards.md`。


### L3 通用业务组件

| 组件 | ADR | DESIGN.md | 说明 | 状态 |
|---|---|---|---|---|
| 交付管理框架(DMS) | ADR-025 | `L3-business/components/delivery-management-framework/` | 通用交付运营框架 | ✅ 已上线 |
| 个人理财通用框架 | ADR-026/027 | `docs/architecture/components/personal-finance/` (仅 DESIGN.md) | 个人理财引擎基类/规范（设计态） | 📐 设计态 |
| DMS 核心框架 | — | `L3-business/components/dms-framework/` | DMS 底层引擎：工作流/状态机/事件总线/RACI/数据库迁移/WebUI | ✅ 已上线 |
| CISSP 学习系统 | — | `L4-proprietary/components/.deprecated/cissp-learning/` | CISSP 知识图谱 + 学习计划 + 测验 + 笔记 + 进度跟踪（L3 壳已合并入 deprecated，实现在 .deprecated 完整保留；L4 继承实现见 cissp-trainer） | 🗑️ 已废弃 |
| 健康引擎 | — | `L3-business/components/personal-health-engine/` | 6 大健康评分引擎(评分/生命体征/运动/营养/睡眠/压力)（骨架阶段，README/DESIGN 自述无实现） | 📐 设计态 |
| 健康管理系统 | — | `L3-business/components/personal-health-management/` | 体检/健康计划/用药/指标/风险评估/档案管理 | ✅ 已上线 |
| 办公业务组件 | ADR-029 | `L3-business/components/office-business/` | 合同/方案/报告/演示模板 + 角色定义 + 变量系统 | ✅ 已上线 |
| 家庭理财引擎 | ADR-026/027 | `L3-business/components/finance-engine/` | 账户/贷款/保险/投资/利率/建议 6 大引擎 + Web UI | ✅ 已上线 |
| 通用合同管理专家 | — | `L3-business/components/contract-management/` | 通用合同管理纯逻辑核心（状态机 / 风险规则 CHECK_RULES / 分级审批 / 金额工具 / OA 连接器抽象），CLM-GEN-001，73 passed；统一入口 `contract-manager-expert`（CME-001） | ✅ 已上线 |

> **命名对齐**：`finance_engine` 是 `finance-engine` 的 symlink，两者等价。

**L3 层技能**（`L3-business/skills/`）:

| 技能 | 目录 | 职责 | 状态 |
|---|---|---|---|
| **bangcle-project-summary** | `L3-business/skills/bangcle-project-summary/` | 项目信息汇总：汇总项目交付实施情况，输出结构化交付台账（其他项目管理技能的事实基线） | ✅ 已上线 |
| **bangcle-obligation-summary** | `L3-business/skills/bangcle-obligation-summary/` | 项目履约义务汇总：为指定项目经理服务，参考历史项目交付情况，汇总履约义务/子任务/授权维保到期 | ✅ 已上线 |
| **bangcle-project-retrospective** | `L3-business/skills/bangcle-project-retrospective/` | 项目复盘建议：项目/项目集复盘，优化后续项目交付方案与项目计划 | ✅ 已上线 |
| **bangcle-customer-profile** | `L3-business/skills/bangcle-customer-profile/` | 客户画像分析：制定客户画像（环境/要求/定制/安全等级/安全需求） | ✅ 已上线 |
| **contract-approval** | `L3-business/skills/contract-approval/` | 销售合同审批工作流（L3 纯逻辑技能，L4 实例见 bangcle-contract） | ✅ 已上线 |

| **bangcle-project-report** | `L3-business/skills/bangcle-project-report/` | 项目报告生成 | ✅ 已上线 |
| **customer-rectification-report** | `L3-business/skills/customer-rectification-report/` | 客户整改报告 | ✅ 已上线 |
| **project-delivery-ledger** | `L3-business/skills/project-delivery-ledger/` | 项目交付台账（PDL，ADR-202612-038） | ✅ 已上线 |

> L3 项目管理四技能（summary/obligation/retrospective/customer-profile）统一由 L4 入口 `bangcle-project-manager-expert`（PJME-001）路由协调。

### L4 专有业务组件

| 组件 | ADR | DESIGN.md | 说明 | 状态 |
|---|---|---|---|---|
| Bangcle PPT 模板系统 | ADR-017 | `L4-proprietary/components/bangcle-ppt/` | Bangcle 官方 VI 规范 + PPT 生成模板 | ✅ 已上线 |
| 销售合同审批模块 | ADR-018 | `L3-business/components/contract-approval/` (组件) + `L3-business/skills/contract-approval/` (技能) | 销售合同审批工作流 + OCR 识别 | ✅ 已上线 |
| BDMS 交付中心 | ADR-022 | `L4-proprietary/components/delivery-center/` (+v2) | 交付中心运营引擎 | ✅ 已上线 |
| CISSP 训练系统 | — | `L4-proprietary/components/cissp-trainer/` | 智能刷题 + 学习路径 + 模拟考试 + 知识图谱 + Web | ✅ 已上线 |
| Office 合同审批 | — | `L4-proprietary/components/office-contract/` | 企业 Office 场景销售合同审批全流程（起草→归档） | ✅ 已上线 |
| 家庭理财实例引擎 | ADR-027 | `L4-proprietary/components/fin-l4/` | FIN-L4 专有实例：Rex 家庭理财系统（CLI + Web UI + 测试数据） | ✅ 已上线 |
| 收入确认引擎 | — | `L4-proprietary/components/revenue-recognition/` | ASC 606 / IFRS 15 收入确认：合同识别→履约义务→价格分配→时点/时段确认→报表（v1 + v2 双版本） | ✅ 已上线 |
| CISSP 学习系统(v1) | — | `L4-proprietary/components/.deprecated/cissp-learning/` | 已被 cissp-trainer(v2) 替代 | 🗑️ 已废弃 |
| Bangcle 产品知识库 | — | `L4-proprietary/components/product-kb/` | 产品信息查询、合同标的匹配、文档知识检索（8 产品线 / 37 分类 / 193 产品 / 385 SKU / 900+ 文档），PKB-001 | ✅ 已上线 |
| Bangcle 合同管理专家 | — | `L4-proprietary/components/bangcle-contract/` | 合同智能审查五步闭环（数字化/22 条风险规则/产品知识库参照）+ 泛微 OA Cube 集成，CLM-BANGCLE-001，125 passed/覆盖率95%；统一入口 `contract-manager-expert`（CME-001） | ✅ 已上线 |

**L4 层技能**（`L4-proprietary/skills/`）:

| 技能 | 目录 | 职责 | 状态 |
|---|---|---|---|
| **bangcle-project-manager-expert** | `L4-proprietary/skills/bangcle-project-manager-expert/` | **Bangcle 项目管理相关统一入口**：意图识别+路由协调 L3 项目管理四技能（台账/履约/复盘/客户画像）+ delivery-center(BDMS) + ones-browser-export（PJME-001，不管产品/合同/PPT） | ✅ 已上线 |
| **product-manager-expert** | `L4-proprietary/skills/product-manager-expert/` | **Bangcle 产品相关统一入口**：产品咨询解答、跨产品组合方案、知识库检准与维护 + product-kb 数据查询路由（PME-001，不管合同/PPT/项目） | ✅ 已上线 |
| **contract-manager-expert** | `L4-proprietary/skills/contract-manager-expert/` | **Bangcle 合同管理相关统一入口**：合同智能审查/风险扫描/标的参照直接产出，路由协调 contract-approval（L3）/contract-management（L3）/office-contract/product-kb（CME-001，不管产品/PPT/项目/收入） | ✅ 已上线 |
| **product-kb** | `L4-proprietary/skills/product-kb/` | Bangcle 产品知识库：产品信息查询、合同标的匹配、文档知识检索（PKB-001） | ✅ 已上线 |
| **bangcle-ppt** | `L4-proprietary/skills/bangcle-ppt/` | Bangcle PPT 模板系统：官方 VI 规范的 PPT 生成能力（CPT-012） | ✅ 已上线 |
| **ones-browser-export** | `L4-proprietary/skills/ones-browser-export/` | ONES 浏览器自动化数据导出（osascript 控制 Chrome 导出 CSV） | ✅ 已上线 |
| **bdms-web-ui-design** | `L4-proprietary/skills/bdms-web-ui-design/` | BDMS 交付中心 Web UI 设计规范 | ✅ 已上线 |
| **fin-l4** | `L4-proprietary/skills/fin-l4/` | 家庭及个人理财技能层（FIN-L4）：记账/预算/投资/债务/保险/税务 6 大模块 | ✅ 已上线 |
| **bdms-revenue-forecast** | `L4-proprietary/skills/bdms-revenue-forecast/` | BDMS 收入预测 | ✅ 已上线 |
| **customer-delivery-intelligence** | `L4-proprietary/skills/customer-delivery-intelligence/` | 客户交付智能 | ✅ 已上线 |
| **wecomcli-contact** | `L4-proprietary/skills/wecomcli-contact/` | 企业微信通讯录技能 | ✅ 已上线 |

**已废弃组件**:

| 组件 | 目录 | 说明 |
|---|---|---|
| CISSP 学习系统(v1) | `L4-proprietary/components/.deprecated/cissp-learning/` | 已被 cissp-trainer(v2) 替代 |


**L2 组件建设状态**: **30 个 L2 基础设施组件目录**（实测 2027-01-01；以 registry 自动登记为准）,其中已建设完成（含 OPERATIONS/VERIFICATION 证据或 README+实质代码）以《系统资产清单》自动登记为准,设计/骨架态组件在下表标注（会话任务编排已并入会话隔离与共享组件）。
全库 DESIGN*.md 覆盖 **43 个组件目录**（L2 29 + L3 7 + L4 7，实测 2027-01-01；文件总数 147 份），分布于 L2/L3/L4 各组件目录；`docs/architecture/components/` 目录下为 **6 份浏览器自动化（browser-automation）专项设计文档**。

### 新增 L2 基础设施组件（2026-09-11 纳入）

以下组件此前有实现代码但未在架构文档中声明，现正式纳入：

| 组件 | 目录 | DESIGN.md | 实现 | 当前状态 |
|---|---|---|---|---|
| 会话恢复 | `L2-infra/components/session-recovery/` | ✅ | task_tracker.py + check_and_retry.py + cron_retry.sh | ✅ 已上线 |
| Web 通用组件 | `L2-infra/components/web-common/` | ✅ | macros + static(css/js) + examples + tests | ✅ 已上线 |
| 维护工具 | `L2-infra/components/maintenance/` | ✅ | colima-docker-check.py + tests | ✅ 已上线 |
| 上下文管理 | `L2-infra/components/context-management/` | ✅ | probe_context_window.py + subagent_ctx_guard.py | ✅ 已上线 |
| 记忆嵌入 | `L2-infra/components/memory-embedding/` | ✅ | kb_index.py + README + TROUBLESHOOTING | ✅ 已上线 |
| 可观测性 | `L2-infra/components/observability/` | ✅ | agent_observer.py + logging + tracing + memory_search_monitor | ✅ 已上线 |
| 持久化 | `L2-infra/components/persistence/` | ✅ | connection + repository + migration + schemas | ✅ 已上线 |
| 会话隔离 | `L2-infra/components/session-isolation/` | ✅ | Task/State/Event 三协议 + 调度器 + Spawner | ✅ 已上线 |
| 备份 | `L2-infra/components/backup/` | ✅ | backup.sh | ✅ 已上线 |
| 凭据管理 | `L2-infra/components/credentials/` | ✅ | cred_scan.py + credentials.sh + scan_secrets.sh | ✅ 已上线 |
| 工具策略 | `L2-infra/components/tool-policy/` | ✅ | tool_policy_audit.sh | ✅ 已上线 |
| 沙箱隔离 | `L2-infra/components/sandbox/` | ✅ | cli + policy + sandbox + service | ✅ 已上线 |
| 配置管理 | `L2-infra/components/config/` | ✅ | config.sh + config_safe_write.sh + snapshot_config.py + gen_asset_inventory.py | ✅ 已上线 |
| 知识库能力 | `L2-infra/components/knowledge-base/` | ✅ | kb_index.py + 解析/分块/向量化/索引/检索/管理 | ✅ 已上线 |
| 模型调度 | `L2-infra/components/model-scheduling/` | ✅ | 智能路由 + 多级 fallback + token 压缩 + 用量感知 | ✅ 已上线 |
| 文档数字化(OCR) | `L2-infra/components/ocr-digitalization/` | ✅ | 多后端引擎 + 预处理管线 + 质量评分 + 后处理纠错 | ✅ 已上线 |
| Office 文档生成 | `L2-infra/components/office-generation/` | ✅ | Word/Excel/PPT 统一 SDK + 6 库工具链 | ✅ 已上线 |
| 日志管理 | `L2-infra/components/logs/` | ✅ | 骨架阶段（目录结构预留，observability 子目录） | 📐 骨架阶段 |
| 会话边界护栏 | `L2-infra/components/session-boundary-guard/` | ✅ 已落地 | `before_tool_call` 插件：拦截 agent 向 pinned/live 会话注入消息/任务（FB-20261103-03），单测 13/13，生产 enabled（mode=approve） | ✅ 已落地（ADR-202611-036，2026-11-30 回写） |
| 能力路由与编排 | `L2-infra/components/capability-router/` | 🚧 建设中 | 7 模块（index_builder / intent / retriever / injector / planner / dag_bridge / registry_client）；复用 dag-orchestrator 引擎 + registry 打分；降级=全量注入=现状；ADR-037 accepted | 🚧 建设中（P0 基准定标待 Rex，P1/P3 先行） |

> **会话边界护栏**（2026-11-03，ADR-202611-036）：机制性兜底，与 session-isolation（上下文不可见）正交 —— 将隔离从"不可见"升级到"不可注入"。判据为 sessionKey 前缀（`dashboard:` = pinned 会话 → 拦截；`subagent:`/`cron:`/`wecom:` → 放行），不依赖运行时实时状态查询。

> **命名对齐**（2026-09-11）：config-management→config, sandbox-isolation→sandbox，统一为简短命名。

**配置安全保护** (横切关注点,2026-08-26):
- **问题**：自定义资产直接写入 openclaw.json 无任何保护,可能导致系统 crash(参考 08-26 SQLite 损坏事故)
- **统一原则**：所有写 openclaw.json 的操作必须经过保护通道(五步流程: 回退点→dry-run→写入→validate→读回)
- **安全写入通道**：`L2-infra/components/config/config_safe_write.sh` — 统一入口,禁止绕过
- **已加固资产**：`adapter.py`(内部实现同等保护) / `config.sh apply`(深层读回+自动回退) / `setup_agents.sh`(幂等+动态rollback)
- **回退机制**：写入前自动保存带时间戳的快照到 `~/.openclaw/backups/config-safe-write/`,失败自动恢复

**预留位**:
- 知识库**自建系统**(服务形态: DB + Web 渲染) — 与上方「知识库能力」组件区分
  - 启动条件见 ADR-003 §4.2 七触发条件(2026-08-24 复测仍 **0/7**,暂缓)
  - 就绪度: 能力已备 6/6,需求未达 0/7

**设计文档**: `L0-install/DESIGN.md`

**运行时注册表**: `L0-install/registry/`（每个运行时一个 YAML 文件）

**安装引擎**: `L0-install/installer/`（六步流水线 + 主入口）

**契约测试**: `L0-install/contract/test_contract.py`（L1 十项能力验证）

**部署清单**: `L0-install/manifest/`（系统资产 + 运行时部署映射）

**演进方式**:
- 优先复用 L1 能力
- 必要时自建 wrapper,但不得绕过 L1 抽象层
- 每个组件必须有"配置 → 验证 → 监控"三件套
- 组件变更如影响 L3 接口 → 需 ADR

### 3.4 L3 — 通用业务层 (Generic Business Layer)

**来源**: 自定义

**职责**: 跨场景通用的业务能力,可被 L4 复用。**运行时无关**。

**组织方式**:
- 按业务维度切分,每维度独立模块
- 维度间通过契约通信

**关键约束**:
- 不感知专有业务上下文
- 不直接依赖 L4(反向依赖禁止)
- 不直接调用 L1/L2(应通过 L3 间接获得基础设施能力)

#### 3.4.1 业务维度划分原则

| 维度类型 | 划分依据 | 示例 |
|---|---|---|
| **领域实体** | 业务核心实体 | user / product / order / payment |
| **领域流程** | 跨实体的业务流 | checkout / fulfillment / refund |
| **横切能力** | 通用工具 | notification / search / analytics / audit |

**判断标准**("这个能力属于 L3 还是 L4?"):
- ✅ L3: 跨项目/跨客户通用、不含专有规则
- ❌ L4: 仅 1 个项目/客户使用、含专有规则或专有数据

#### 3.4.2 通用业务层状态

**当前**: 📐 设计中 — [L3 架构设计](./02-generic-business-layer.md) v1.4 + 理财框架 DESIGN.md v1.0 已提交，ADR-026 accepted，待启动建设

**预留位**(待启动时填充):
- L3 第一个维度的选型理由
- 维度间的依赖图
- 维度的最小能力清单
- 维度的契约形式(API / event / data schema)

### 3.5 L4 — 专有业务层 (Proprietary Business Layer)

**来源**: 自定义

**职责**: 在通用业务能力之上叠加专有业务信息。**运行时无关**。

**关键约束**:
- 必须继承 L3,不得重写通用能力
- 仅新增: 专有规则、专有数据、专有流程
- 不直接调用 L2(应通过 L3 间接获得)

**继承机制**:

```
L4 专有业务
  ├── extends L3 通用业务维度 A
  ├── extends L3 通用业务维度 B
  └── adds 专有规则/数据/流程
```

**扩展点类型**:

| 扩展类型 | 说明 | 例子 |
|---|---|---|
| **数据扩展** | 继承 L3 schema,添加专有字段 | `User` L3 + `User.proprietary_metadata` L4 |
| **规则扩展** | 继承 L3 业务逻辑,添加专有规则 | `Order.validate()` L3 + `Order.compliance_check()` L4 |
| **流程扩展** | 继承 L3 流程,插入专有步骤 | `checkout` L3 + `risk_assessment` L4 |
| **接口扩展** | L4 暴露专有 API,不影响 L3 | `/api/proprietary/*` |

**当前**: ✅ 已上线 — 11 个 L4 组件目录（实测 2027-01-01）（已建设完成情况以《系统资产清单》自动登记为准）

**已建设组件** (通用框架 → 专有实例):

| 通用框架 | 专有实例 | 职责 | ADR | DESIGN.md | 状态 |
|---|---|---|---|---|---|
| — | CPT-012 (Bangcle PPT) | Bangcle 官方 VI 设计规范 + 页面类型模板 + pptxgenjs 代码模板 | ADR-017 | `L4-proprietary/components/bangcle-ppt/` | ✅ 已上线 |
| DMS-001 (DMS 框架) | BDMS-L4 (交付中心) | DMS 框架: 交付管理通用引擎 + 项目/合同核心模块; 交付中心: 基于 DMS 框架的 Bangcle 交付中心实例（数据采集 + 业务引擎 + 报告生成 + 调度监控） | ADR-025 (框架) / ADR-022 (实例) | `docs/architecture/components/delivery-management-framework/` (框架) | ✅ 已上线 |
| SCA-001 (合同审批框架) | SCA-L4 (销售合同审批) | 通用框架: 分级审批流程 + 风险扫描 + 合同生成; 实例: 对应销售合同审批规则 | ADR-018 (框架) | `L3-business/skills/contract-approval/` (框架) | ✅ 已上线 |
| FIN-L3 (家庭理财框架) | FIN-L4 (Rex 家庭理财) | 通用框架: 账户/贷款/保险/投资/利率/建议; 实例: Rex 家庭理财系统 (CLI + Web UI + 测试数据) | ADR-026 (框架) / ADR-027 (实例) | `docs/architecture/components/personal-finance/` (框架) | ✅ 已上线 |

> **BDMS 详情**: 197 个 Python 文件，45683 行代码（排除 backups）。9 个业务模块（delivery_report/revenue/dashboard/master_data/contract_management/profit_management/project_management/integration/settings）+ Web 层（FastAPI + Jinja + 10 模板）+ 审批流程 + 调度监控。2026-11 按定稿原型完成前端重建（P1–P4）。

> **与 L2 协同**: BDMS(L4) 调用持久化适配(L2, SQLite) + Office 文档生成(L2, openpyxl) + 知识库工具链(L2)。

---

## 4. 横切关注点 (Cross-Cutting Concerns)

横切关注点**不构成独立层**,而是贯穿 L0~L4 的约束与能力。

| 关注点 | 在每层的要求 | 当前状态 | 标记 |
|---|---|---|---|
| **安全** | 凭据管理、权限边界、输入校验、审计日志 | 凭据管理已上线 | 🚧 |
| **合规** | 数据驻留、隐私、监管要求 | 架构预留 | 📋 |
| **可观测** | 日志、指标、追踪、告警 | 架构预留(当前依赖运行时 + 业务日志) | 📋 |
| **成本** | 资源使用、API 调用、外部服务计费 | 架构预留 | 📋 |
| **组织协作** | 文档、决策记录、知识沉淀 | 已上线(知识库 + ADR + EXP) | ✅ |
| **知识管理** | 知识库分层、经验沉淀、ADR | 已上线(轻量方案) | ✅ |
| **建设方法论** | FDE（怎么造）/ Ontology（懂什么）/ Harness（怎么跑）；横切约束，不构成独立层 | 已上线（三支柱成文，见 §1.4） | ✅ |
| **Prompt 治理** | 应答契约(P0-P3)、证据分级、数据时效、降级规则、实体归一 | 已上线(ADR-202610-035, 2026-10-30) | ✅ |

---

## 5. 运行时契约边界

> 这是本系统最重要的约束 —— **L2-L4 不得绕过 L1 抽象层直接调用运行时 API**。

### 5.1 可控范围
- Skills / 自定义插件
- Workspace 文件 / 配置
- 定时任务 / 自动化任务
- 自有工具(exec、文件、网络)
- Memory / 日志
- 第三方集成(IM、平台)
- 工具策略(通过 ToolPolicy 抽象)
- 凭据管理(通过 CredentialProvider 抽象)

### 5.2 不可控范围
- 运行时核心行为 / 安全策略
- Gateway 内部实现
- Agent prompt / 工具策略(除非显式允许)
- 系统提示注入
- 运行时内部 API 行为

### 5.3 扩展点(已知)
- Skills: 新增、扩展
- Agent 配置: 模型、工具、权限
- 定时任务: 自定义任务
- 工具: 新增(需符合契约)
- Memory: 读写
- 外部平台: 经由运行时提供的接入
- 凭据: SecretRef(provider 形式: env/file/exec)

> 任何试图绕过 5.2 或在 5.3 之外扩展的能力,必须先走 ADR。

### 5.4 工具策略治理

**核心认知修正**: 工具治理不只是"哪些被 deny",而是**三种状态**:

| 状态 | 可表达 | 危险性 |
|---|---|---|
| `denied` | ✅ | 低 —— 明确失败 |
| `allowed-but-broken` | ❌ **不能** | **高 —— 静默失败** |
| `allowed-and-working` | ✅ | — |

**审计**: `bash components/tool-policy/tool_policy_audit.sh`(六项检查)

### 5.5 统一错误契约

> 跨层错误协议,定义见 [ADR-202608-011](adr/ADR-202608-011-unified-error-contract.md)

所有层(L0-L4)产生的错误统一使用以下结构:

| 字段 | 说明 |
|---|---|
| `code` | 全局唯一,格式 `ERR_{LAYER}_{TYPE}` |
| `severity` | Sev1 致命 / Sev2 严重 / Sev3 警告 / Sev4 信息 |
| `recoverable` | 系统能否自动恢复 |
| `retryable` | 是否可以重试 |
| `message` | 人类可读描述 |
| `context` | 至少含 `layer` + `component` |

**已分类的历史错误**: 见 ADR-011 §6.4

### 5.6 Gateway 重启安全与压缩守护（2026-10-27）

> 详见 [error-handling DESIGN](components/error-handling/DESIGN.md) §4.5 与 [context-management DESIGN](components/context-management/DESIGN.md) §2.2

**问题**：自动压缩在 180s 硬超时处反复失败；config-patch 触发的重启又打断进行中的压缩（`gateway is draining for restart`），形成"超时 → 重启 → 大上下文仍在 → 再超时"循环。

**机制**：

| 层 | 资产 | 职责 |
|---|---|---|
| 判据 | `compaction-guard` hook（`hooks/compaction-guard/`） | 订阅 `session:compact:before/after`，写 `~/.openclaw/state/compaction-state.json` |
| 拦截 | `pre_restart_guard.py` | 有新鲜 in-flight 压缩 → rc=1 硬阻断；超 6 分钟视为 stale |
| 入口 | `safe_restart.sh` | 所有主动重启必先过 guard |
| 配置 | `compaction.timeoutSeconds=300` | 180→300，热加载 |

**铁律**：agent/脚本发起的重启一律走 `safe_restart.sh`，禁止裸调 `openclaw gateway restart`（会绕过 guard）。错误扫描器检测到压缩失败时**绝不自动重启**。

**架构边界**：config-patch 触发的进程内自动重启**无外部否决点**，in-process hook 只能观察、无法 cancel。缓解仅能靠"改配置前手动跑 guard + 优先热加载"。硬缺口需上游暴露 pre-restart veto 扩展点或改核心。

### 5.7 会话边界护栏（2026-11-03）

> 详见 [ADR-202611-036](adr/ADR-202611-036-session-boundary-guard.md) 与组件 DESIGN-DETAIL（`L2-infra/components/session-boundary-guard/`）

**问题**：会话隔离只约束上下文可见性，不约束 agent 主动的跨会话写入。FB-20261103-03 串台事故中，agent 将消息注入 pinned/live 会话做旁路排查，其回执携带无关任务上下文混入用户回复。行为规则依赖模型自觉，明知规范仍可能违反。

**机制**（与 §5.6 同构：判据 + 拦截 + 入口 + 配置）：

| 层 | 资产 | 职责 |
|---|---|---|
| 判据 | `session-boundary-guard` 插件（`before_tool_call`） | 匹配 `sessions_send`/`sessions_spawn(visible)`，目标 sessionKey 前缀 `agent:main:dashboard:` → 拦截（requireApproval 或 block，fail-closed 15s） |
| 拦截 | 插件返回值 `block`/`requireApproval` | 调用不生效，或需 Rex 显式批准 |
| 审计 | 插件写 state 日志（`~/.openclaw/state/session-boundary-guard.jsonl`） | 每次拦截记录来源/目标/工具/决策，反哺 delivery-quality |
| 配置 | `plugins.entries.session-boundary-guard.config` | 拦截模式（approve/block）、allow 前缀白名单 |

**放行路径**（不受影响）：
- `sessions_spawn` 普通 subagent（`agent:main:subagent:*`）—— 旁路排查唯一合法路径
- `sessions_send` resume 自己 paused 的 child（`agent:main:subagent:*`）
- `sessions_send` 指向 cron / wecom 会话（`agent:main:cron:*`、`agent:main:wecom:*`）
- `conversations_send` / `conversations_turn`（外部渠道投递，不属会话注入）

**架构边界**：
- 判据基于 OpenClaw 稳定契约（sessionKey 前缀格式），**不查询实时会话状态**（`api.runtime.gateway.request` 拒绝 external plugin，ADR-202611-036 §3 选项 C 否决）
- 护栏失效方向安全：插件加载失败 → 调用被 block（fail-closed），不会放行
- 合法通知若需发给 dashboard 会话 → 走 allow 白名单（默认最小集，Rex 拍板）

---

## 6. 演进路线

### 6.1 阶段一:基座搭建(✅ 已上线,2026-08-21~24)

| 项 | 状态 | 标记 |
|---|---|---|
| L0 + L1 + L2 最小可用 | 已上线 | ✅ |
| L3 已启动，L4 五组件已上线 | 已落地 | ✅ |
| 知识库轻量方案(Markdown + 元数据) | 已上线 | ✅ |
| 工作区基础文件(AGENTS / IDENTITY / SOUL / USER / MEMORY) | 已上线 | ✅ |
| 13 个 L2 组件设计齐备（12 个已上线） | 已上线 | ✅ |
| 28 份 ADR accepted | 已上线 | ✅ |
| 模型调度(智能路由 + 多级 fallback + token 压缩) | 已上线 | ✅ |
| 上下文溢出防护状态机 | 已上线 | ✅ |
| 运行时抽象层(L1) | 已上线 | ✅ |
| 会话生命周期管理(cron + 分级策略) | 已上线 | ✅ |
| 错误自动处理(检测→分级→自愈闭环) | 已上线 | ✅ |
| Office 文档生成(Word/Excel/PPT,6库实测) | 已上线 | ✅ |
| L4 Bangcle PPT 模板系统(VI规范,ADR-017) | 已上线 | ✅ |

**目标**: 跑通分层,验证契约 ✅

**完成条件核对**:
- ✅ 系统架构文档(本文件)
- ✅ 知识库骨架(三维模型 + ADR-002)
- ✅ 工作区配置(USER/IDENTITY/SOUL)
- ✅ 第一个 L2 组件(Tavily)
- ✅ ADR-001/002/003(4 层架构 + 三维模型 + 演进路径)
- ✅ 上下文管理(两层压缩防线 + 生命周期治理 + subagent 保护 + compaction fallback — 全覆盖)
- ✅ 配置管理(快照 + 四步流程 + 漂移检测)
- ✅ 工具策略治理(三态模型 + 六项审计)
- ✅ 记忆语义检索(本地 embedding + 健康监控)
- ✅ 知识库工具链(`kb_index.py`: 六项子能力全备)
- ✅ 沙箱隔离(Docker + non-main,实测 uid=1000)
- ✅ 运行时抽象层(L1 契约 + OpenClaw 适配层)

### 6.2 阶段二:业务能力沉淀(**L4 已启动,L3 待 Rex 定夺**)

| 项 | 状态 | 标记 |
|---|---|---|
| L3 按业务维度逐步建设 | 家庭理财 FIN 已上线（6 引擎迁 L3 + fin-l4 实例，ADR-026/027） | ✅ |
| L4 交付中心运营引擎(BDMS) | **已上线** | ✅ |
| L4 Bangcle PPT 模板系统 | **已上线** | ✅ |
| L4 销售合同审批模块(SCA-001) | **已上线** | ✅ |
| 知识库继续以文件形式承载,增加工具链 | 已上线 | ✅ |

**目标**: 验证 L3 维度划分、L4 继承机制

**入口条件已满足**。L4 已启动并交付首个组件(BDMS)。L3 建设待 Rex 定夺。

### 6.3 阶段三:自建知识库系统(**暂缓** — 触发条件 0/7)

| 项 | 状态 | 标记 |
|---|---|---|
| L2 通用知识库组件(解析/分块/向量化/索引/检索/管理 + kb_index) | 已上线 (2026-09-10 独立化) | ✅ |
| L2 服务层(DB + Web 渲染) | 架构预留 | 📋 |
| 人机协作阅读、跨系统移植 | CLI 已就绪 / 服务形态预留 | 🚧 |
| 文档/经验/ADR 全部迁入自建系统 | 架构预留 | 📋 |
| 文件形式保留为**导出格式** | 已上线 | ✅ |

**启动触发条件**(ADR-003 §4.2,**需 ≥2 个达成**):
- 2026-08-24 复测: **0/7**
- 就绪度: 能力已备 6/6,需求未达 0/7
- 下一评估: ADR-003 阶段 1 验收(2026-09-21 或内容质变时)

### 6.4 阶段四:企业级治理

| 项 | 状态 | 标记 |
|---|---|---|
| 横切关注点全面落地 | 架构预留 | 📋 |
| 完整的可观测、合规、安全体系 | 架构预留 | 📋 |
| 成本管理(资源、API、外部服务计费) | 架构预留 | 📋 |

**入口条件**: 业务规模/团队规模驱动治理需求

---

## 7. 资产开发规范（强制）

> **参考业界最佳实践**：
> - 互联网产品：PRD → 概要设计 → 详细设计 → 测试方案 → 操作手册（5 件套）
> - 软件 CMMI：需求 → 设计 → 实现 → 测试 → 运维（生命周期）
> - 敏捷 Scrum：Sprint Planning → Development → Review → Retro（迭代闭环）
> - 安全等保：需求 → 设计 → 实现 → 测试 → 上线 → 运维（全流程）
>
> **核心原则**：每个系统资产必须是**可被独立交付、可被独立审计**的完整单元。
> 不允许出现"后端可用、前台不可操作"的半成品。

### 7.1 文档清单（每个资产必备 5 份）

| # | 文档 | 简称 | 内容要求 | 审核人 |
|---|------|------|---------|--------|
| 1 | 产品需求文档 | **PRD** | 功能清单 + 验收标准 + 问题清单 + 用户故事 | Rex |
| 2 | 产品概要设计 | **DESIGN-OUTLINE** | 整体架构 + 模块划分 + 接口契约 + 数据流 | Rex |
| 3 | 产品详细设计 | **DESIGN-DETAIL** | 接口签名 + 数据模型 + 技术方案 + 逐模块定义 | Rex |
| 4 | 产品测试方案 | **VERIFICATION** | 单元/集成/E2E/性能测试 + **人工操作手册**（附录） | Rex |
| 5 | 产品操作手册 | **OPERATIONS** | 安装 + 启动 + 操作指南 + 故障排查 + FAQ | Rex |

**红线**：
- ❌ 禁止缺少任何一份文档就合并代码
- ❌ 禁止先开发再补设计文档（追认制仅适用于紧急修复）
- ❌ 禁止测试文档只有自动化用例、没有人工操作手册
- ❌ 禁止操作手册缺失"故障排查"章节

### 7.2 开发流程（8 步交付物 × FDE 5 阶段门禁）

> **仲裁（Rex 2027-01-01 拍板）**：§7 的 8 步 = **交付物模板与强制文档清单**；§1.4 的 FDE 5 阶段 = **阶段门禁**。
> 两者**互补不互斥**，映射如下（建一个资产 = 走完 FDE 阶段，每阶段产出对应交付物）：

| FDE 阶段 | 对应交付物（§7） | 门禁 |
|---|---|---|
| （阶段 0）INTAKE 可选 | —（需求澄清，go/clarify/kill） | 需求明确才进 DISCOVERY |
| DISCOVERY | PRD（需求 + 验收标准） | 0 未决项 + 可测 + 业务方签字 |
| DESIGN | DESIGN-OUTLINE + DESIGN-DETAIL | 双向追溯 / 简单性 / **owner sign-off**；未过审禁止开工 |
| REVIEW | 独立上下文审计（非作者自审） | 契约逐条核对 + 独立审计通过 |
| BUILD | IMPLEMENTATION-PLAN + 代码（按 Phase） | 每 Phase 交付验收 |
| VERIFY | VERIFICATION（含人工手册）+ OPERATIONS | 真实 HTTP/模拟人工 E2E + 独立审计 |

> **优先级**：P0 身份宪法 > 架构本文档 > 事故红线（族 C）> 资产建设规则（族 A，含 FDE）> 运行应答规则（族 B）> 技能层（P3）——详见 `RULES-MAP-system-norms-v1.0.md` §4。

```
1. 明确需求      — PRD（产品需求文档）          ← FDE DISCOVERY
2. 设计大纲      — DESIGN-OUTLINE              ← FDE DESIGN
3. 详细设计      — DESIGN-DETAIL               ← FDE DESIGN
4. 测试方案      — VERIFICATION（含人工手册）    ← FDE VERIFY 准出物（设计期先定）
5. 操作手册      — OPERATIONS                   ← FDE VERIFY 准出物
6. 开发计划      — IMPLEMENTATION-PLAN          ← FDE BUILD 输入
7. 开发建设      — 按 Phase 实现                ← FDE BUILD
8. E2E 验证      — 自动化 + 人工审核            ← FDE VERIFY（+ 独立 REVIEW 贯穿）
```

**通过标准**：8 步全部完成 + FDE 阶段门禁全过 + Rex 明确"通过"。

### 7.3 已知问题与教训（持续更新）

| 日期 | 问题 | 根因 | 修复 | 预防规则 |
|------|------|------|------|---------|
| 09-27 | 月份列表重复显示（2026年06月/2026年-06月） | report_month 表混入 YYYY-MM 格式 | normalize_month() 全链路 + 脏数据清理 | 数据写入前必须在后端统一规范化 |
| 09-27 | 月份输入框无法输入新月份 | 误把 input 改成 select | 改回 input + datalist | 交互控件必须支持"选择已有"和"输入新值" |
| 09-27 | 统计类 Sheet 与手工报表结构不同 | 设计为 DASHBOARD 实时聚合，非 1:1 复刻 | 标注为设计差异 | 测试文档必须区分"精确匹配"和"结构一致" |
| 09-28 | model-scheduling 每次请求延迟 5-10s | 3 个叠加 bug（priority 缺失/能力过滤缺失/排序不稳定） | 全链路修复 | 路由必须有 priority + 能力过滤 + 稳定排序 |
| 09-28 | 前后端交互控件不可用（select 无法输入） | 只修后端不修前端可用性 | input + datalist | 修复必须全链路（后端 + 前端 + 交互） |
| 09-28 | E2E 测试数据污染生产列表 | 测试写入未清理 | 清理 + 备份 | 测试后必须 review 清理脏数据 |
| 09-28 | model-scheduling 修复 6 次才彻底 | 一天 7 个 commit 导致配置混乱 | 限制每日 commit 数 | 一天不超过 3 个功能 commit |

### 7.4 统一命名规则（强制）

> **Rex 拍板**（2026-10-27）：系统架构文档须包含统一风格的命名规则。新增组件必须遵守。

#### 7.4.1 目录 / 组件命名

| 层级 | 位置 | 规则 | 示例 |
|---|---|---|---|
| L2 | `L2-infra/components/<name>` | 全小写 kebab-case，名词性，基础设施能力 | `ai-knowledge-base` / `model-scheduling` |
| L3 | `L3-business/components/<name>` | 全小写 kebab-case，通用业务能力 | `contract-management` / `finance-engine` |
| L4 | `L4-proprietary/components/<name>` | 全小写 kebab-case；Bangcle 专有实例以 `bangcle-` 前缀 | `bangcle-contract` / `product-kb` |

规则：
- 一律 **kebab-case**（小写 + 连字符），不用下划线/驼峰/空格
- 名称用**名词/名词短语**，不带动词、版本号、公司名以外的限定词
- L4 专有实例默认加 `bangcle-` 前缀以区分通用组件（历史命名如 `product-kb` 保留兼容）
- **L4 专家统一入口（skill）不强制 `bangcle-` 前缀**：`*-manager-expert` / `*-expert` 类统一入口属于 skill（位于 `L4-proprietary/skills/`），用于意图识别与路由协调，与 `L4-proprietary/components/` 下的 Bangcle 专有组件区分；入口名以业务角色命名即可，`product-manager-expert`（PME-001）、`contract-manager-expert`（CME-001）、`bangcle-project-manager-expert`（PJME-001）三种写法均视为合规，不要求统一加前缀（Rex 拍板，2026-10-30，方案 A）

#### 7.4.2 组件编码（ID）

| 层级 | 前缀 | 格式 | 示例 |
|---|---|---|---|
| L2 | `INFRA-` | `<PREFIX><DOMAIN>-<NNN>` | `INFRA-KB-001` |
| L3 | 业务域缩写 | `<DOMAIN>-GEN-<NNN>` | `CLM-GEN-001` |
| L4 | 业务域缩写 | `<DOMAIN>-BANGCLE-<NNN>` | `CLM-BANGCLE-001` |

- 编码大写、连字符分隔；`GEN` = 通用（L3），`BANGCLE` = Bangcle 实例（L4）
- 历史编码（如 `SCA-001`、`ADR-018`）在原文档保留，新组件统一按本表

#### 7.4.3 文档命名规范

| 类型 | 命名规则 | 示例 |
|------|---------|------|
| 需求 | `PRD-<topic>-<version>.md` | `PRD-v1.0.md` |
| 大纲 | `DESIGN-OUTLINE-<topic>-<version>.md` | `DESIGN-OUTLINE-v1.0.md` |
| 详细设计 | `DESIGN-DETAIL-<module>-<version>.md` | `DESIGN-DETAIL-CONTRACT-STATE-v1.0.md` |
| 测试方案 | `VERIFICATION-<topic>-<version>.md` | `VERIFICATION-v1.0.md` |
| 操作手册 | `OPERATIONS-<topic>-<version>.md` | `OPERATIONS-v1.0.md` |
| 开发计划 | `IMPLEMENTATION-PLAN-<version>.md` | `IMPLEMENTATION-PLAN-v1.0.md` |
| 验收报告 | `VERIFICATION-<phase>-<version>.md` | `VERIFICATION-Phase1-v1.0.md` |
| 变更记录 | `CHANGELOG-<topic>.md` | `CHANGELOG.md` |

- version 语义化：`v1.0` 起，小修订 `v1.1`，大版本 `v2.0`

#### 7.4.4 Python 包 / 模块 / CLI 命名

| 对象 | 规则 | 示例 |
|---|---|---|
| Python 包目录 | snake_case | `contract_management/` |
| 模块文件 | snake_case | `state_machine.py` |
| CLI 命令 | 小写，组件简称 + `ctl` | `contractctl` |
| 类名 | PascalCase 名词 | `ContractService` |
| 函数/变量 | snake_case | `get_approval_config` |
| 常量 | UPPER_SNAKE | `DEFAULT_APPROVAL_LEVELS` |

#### 7.4.5 临时 / 工作产物统一约定（强制）

> **Rex 拍板**（2026-10-29）：所有系统产生的临时/中间产物必须可识别、可清理；由 L2 组件 `workspace-temp-cleanup`（INFRA-CLN-001）统一执行清理。

**临时区（只允许在这些位置产生工作产物）：**

| 路径 | 用途 |
|---|---|
| `analysis_output/` | 分析/汇总类中间产物（台账、报表、导出件） |
| `scripts/tmp/` | 脚本运行临时数据（已在 .gitignore） |
| `tmp/`、`scratch/` | 通用暂存 |

**标记规则（二选一或并用）：**

| 方式 | 规则 |
|---|---|
| 目录/文件命名 | 目录 `*-tmp/`、`scratch/`；文件 `*.tmp` 自动识别为临时 |
| 显式登记 | `.openclaw-temp.json`（字段：`path` / `ttl_days` / `source_task` / `created`）；AI 写大文件时必须登记 |

**清理铁律：**
- ❌ **未标记的路径一律不删**；删除只用 `trash`，不用 `rm`
- 默认保留期（初始约定，TTL 可在登记时覆盖）：中间数据 **7 天**，台账/报表类 **30 天**
- 正式交付物**不算临时**：不进临时区，直接 commit 进 git
- 清理任务走 cron `isolated`，默认 dry-run 出报告，超 TTL 才实删，有删除动作时 announce 通知

### 7.5 操作手册模板（最低要求）

每个系统的 `OPERATIONS-*.md` 必须包含以下章节：

```markdown
# <系统名> — 操作手册

## 1. 安装与启动
### 1.1 环境依赖（Python 包/系统包/外部服务）
### 1.2 安装步骤
### 1.3 启动命令（完整命令，含路径）
### 1.4 健康检查（如何确认启动成功）

## 2. 操作指南
### 2.1 场景一：<核心操作>（步骤 + 预期结果 + 截图）
### 2.2 场景二：<核心操作>
### ...（覆盖所有用户操作场景）

## 3. 配置说明
### 3.1 配置文件路径 + 各字段含义
### 3.2 默认值 + 推荐值

## 4. 故障排查
### 4.1 <症状 A> → 原因 → 解决方案
### 4.2 <症状 B> → 原因 → 解决方案
### 4.3 日志位置 + 关键错误码

## 5. FAQ
### Q1: <常见问题>
### Q2: <常见问题>

## 6. 附录
### 6.1 API 接口清单
### 6.2 数据库表结构
### 6.3 外部依赖
```

### 7.6 当前资产文档覆盖情况

| 层级 | 资产 | PRD | OUTLINE | DETAIL | VERIFICATION | OPERATIONS | 状态 |
|------|------|-----|---------|--------|-------------|------------|------|
| L2 | backup | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | config | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | context-management | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | credentials | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | knowledge-base | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | logs | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | maintenance | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | memory-embedding | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | model-scheduling | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | observability | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | ocr-digitalization | ✅ (§1-2) | ✅ (§3-4) | ✅ (DESIGN.md 416行 + ADR-023) | ✅ (113 tests) | ✅ | ✅ 完成 |
| L2 | office-generation | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | persistence | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | sandbox | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | session-isolation | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | session-recovery | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | tool-policy | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L2 | web-common | — | — | ✅ | ✅ | ✅ | ✅ 完成 |
| L3 | contract-approval | ✅ | ✅ | ✅ | ✅ (18/18) | ✅ | ✅ 完成 |
| L3 | delivery-management-framework | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ 完成 |
| L3 | dms-framework | ✅ | ✅ | ✅ | ✅ (228/228) | ✅ | ✅ 完成 |
| L3 | finance-engine | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ 完成 |
| L3 | personal-health-engine | — | — | 📐 | 📐 | 📐 | 设计态（骨架，无实现） |
| L3 | personal-health-management | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ 完成 |
| L3 | office-business | ✅ | ✅ | ✅ | ✅ (内容型) | ✅ | ✅ 完成（模板/角色库，内容即实现） |
| L4 | bangcle-ppt | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ 完成 |
| L4 | BDMS v2.1 | ✅ | ✅ | ✅ (7份) | ✅ | ✅ | ✅ 完成 |
| L4 | cissp-trainer | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ 完成 |
| L4 | delivery-center | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ 完成 |
| L4 | fin-l4 | ✅ | ✅ | ✅ | ✅ (189/189) | ✅ | ✅ 完成 |
| L4 | office-contract | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ 完成 |
| L4 | revenue-recognition | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ 完成 |
| L4 | product-kb | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ 完成 |
| L4 | bangcle-contract | ✅ | ✅ | ✅ | ✅ (125/0skip) | ✅ | ✅ 完成 |
| L3 | contract-management | ✅ | ✅ | ✅ | ✅ (73/73) | — | ✅ 完成 |

> **2026-10-04 进度**：全部 33 个资产（L2: 19, L3: 7, L4: 7）5 件套全部补齐。

---

## 8. 决策记录

| # | 主题 | 优先级 | 状态 |
|---|---|---|---|
| ADR-001 | 4 层架构决策 | 高 | ✅ accepted (2026-08-21,已被 ADR-012 替代为 5 层) |
| ADR-002 | 知识库三维模型 | 中 | ✅ accepted (2026-08-21) |
| ADR-003 | 知识库承载形式演进路径 | 中 | ✅ accepted (2026-08-21) |
| ADR-004 | L2 可观测性适配 | 中 | ✅ accepted (2026-08-21) |
| ADR-005 | L2 凭据管理通用化 | 高 | ✅ accepted (2026-08-21) |
| ADR-006 | L2 持久化适配(SQLite + Repository) | 高 | ✅ accepted (2026-08-21) |
| ADR-007 | L2 配置管理(治理封装) | 高 | ✅ accepted (2026-08-22) |
| ADR-008 | L2 工具策略治理(三态模型) | 中 | ✅ accepted (2026-08-22) |
| ADR-009 | L2 记忆语义检索(本地 GGUF embedding) | 高 | ✅ accepted (2026-08-22) |
| ADR-010 | L2 知识库工具链 | 中 | ✅ accepted (2026-08-23) |
| ADR-011 | 统一错误契约(Error Contract) | 中 | ✅ accepted (2026-08-24) |
| ADR-012 | Agent 运行时作为可变因素 | 高 | ✅ accepted (2026-08-24) |
| ADR-013 | L2 会话生命周期管理 | 中 | ✅ accepted (2026-08-24) |
| ADR-014 | L2 错误自动处理(检测→分级→自愈闭环) | 高 | ✅ accepted (2026-08-24) |
| ADR-015 | L2 动态压缩模型路由 | 中 | ✅ accepted (2026-08-25) |
| ADR-016 | L2 Office 文档生成能力(Word/Excel/PPT,6库实测) | 高 | ✅ accepted (2026-08-31) |
| ADR-017 | L4 Bangcle PPT 模板系统(VI规范+页面类型模板) | 中 | ✅ accepted (2026-09-01) |
| ADR-018 | L4 销售合同审批模块(SCA-001) | 高 | ✅ accepted (2026-09-02) |
| ADR-026 | L3 家庭及个人理财通用框架(FIN) | 高 | ✅ accepted (2026-09-03) |
| ADR-024 | L2 会话隔离与共享（Task/State/Event 三协议 + L1 适配层） | 中 | ✅ accepted (2026-11-30，P0/P1 已落地，P2 plugin 化 deferred) |
| ADR-028 | L0 系统安装层（注册表+流水线+契约验证） | 高 | ✅ accepted (2026-11-30 修订：契约实测 9 pass/1 partial；与 ADR-037 正交——本件仅约束 L0-install 安装侧) |
| ADR-029 | L3 Office 业务维度（knowledge+11 模板+2 角色） | 中 | ✅ accepted (2026-11-30，已落地) |
| ADR-202610-033 | Web UI 设计开发能力体系（Tokens+视觉回归+Checklist+角色） | 中 | ✅ accepted (2026-11-30，五模块已落地) |
| ADR-202610-035 | Agent Prompt 规则体系（P0-P3 纵切层）与应答契约治理 | 高 | ✅ accepted (2026-10-30) |
| ADR-037 | 能力路由与编排层（并入 L2 `capability-router`）+ L0-gateway 移交运行时原生通道 | 高 | ✅ accepted (2026-11-27，原编号 ADR-202611-036 因跨目录撞号改 037) |
| ADR-202608-019 | L2 沙箱隔离 — Docker 后端 + 加固基线 | 高 | ✅ accepted (2026-09-01) |
| ADR-202608-020 | L2 模型调度 — 智能模型路由 + 多级 fallback | 高 | ✅ accepted (2026-09-01) |
| ADR-202608-021 | L2 系统备份 — 每日自动 Git 备份 + 手动备份 | 中 | ✅ accepted (2026-09-01) |
| ADR-202608-022 | L4 BDMS 交付中心运营引擎 — 数据采集 + 业务引擎 + 报告生成 | 高 | ✅ accepted (2026-09-01) |
| ADR-202609-023 | L2 OCR 文档数字化组件（OCR-001）建设 | 中 | ✅ accepted (2026-09-02) |
| ADR-202609-025 | L3 通用交付管理框架设计（DMS-Framework） | 中 | ✅ accepted (2026-09-03) |
| ADR-202609-027 | FIN-L4 家庭理财管理系统 — 架构决策 | 高 | ✅ accepted (2026-09-04) |
| ADR-202609-030 | FIN-L4 引擎 L3/L4 分层拆分方案（短号 ADR-026 后独立编号） | 中 | ✅ accepted (2026-09-08) |
| ADR-202609-031 | 合同审批模块 L3/L4 职责边界梳理与重构 | 高 | ✅ accepted (2026-09-10) |
| ADR-202610-032 | 上下文溢出自动恢复（L2 会话上下文管理） | 中 | ✅ accepted (2026-10-10) |
| ADR-202610-034 | workspace 临时目录清理（L2） | 中 | ✅ accepted (2026-10-29) |
| ADR-202611-036 | 会话边界护栏 — 跨会话工具调用的机制性拦截 | 高 | ✅ accepted (2026-11-03) |
| ADR-202612-038 | PDL/CPR L3/L4 分层拆分 | 中 | ✅ accepted (2026-12-16) |
| ADR-202612-039 | 知识体系分层与引擎边界（知识库架构对账） | 高 | ✅ accepted (2026-12-16) |
| ADR-202601-040 | ADR 权威目录归并——architecture/adr 为唯一权威 | 高 | ✅ accepted (2027-01-01) |

> **注**：§8 历史行采用短号（ADR-001~037），与文件完整序列号对应关系见 `docs/architecture/adr/`（41 篇，唯一权威目录，40 编号——ADR-202609-023 为权威稿+组件副本双份；含 ADR-202601-040）。表中「高/中」为既有行口径，新增行按 高/中 标注。

---

## 9. 依赖与选型约束

### 9.1 强依赖

| 依赖 | 用途 | 约束 |
|---|---|---|
| Node.js v26.7.0 | Agent 运行时基础 | 跟随运行时最低版本 |
| macOS 26.5.2 | 当前运行平台 | 跨平台时需注意服务管理差异 |

### 9.1.1 运行时服务管理

> 运行时以系统服务方式启动,通过 LaunchAgent(macOS)或 systemd(Linux)管理。

**当前服务**(实测@2026-08-24):

| Label | 状态 | 监听 | 备注 |
|---|---|---|---|
| 运行时核心服务 | ✅ 运行中 | loopback | 不可动 |

**治理规则**:
1. 新增任何系统服务必须同步登记到本节
2. 清理 workspace 目录时必须同步停用对应服务
3. 监听地址默认绑 `127.0.0.1`,全网卡暴露需显式理由

### 9.2 选型边界

| 类别 | 可选 | 不可选 |
|---|---|---|
| Agent 运行时 | OpenClaw / Claude Code / CrewAI / LangGraph / 自研 | 不满足 L1 最小契约的运行时 |
| 知识库系统 | Markdown + frontmatter(当前)/ 自建系统(演进) | 强依赖单一外部 SaaS |
| 凭据管理 | SecretRef(env/file/exec) | 硬编码到 markdown |
| 工具来源 | 运行时 built-in + approved plugins | 绕过 L1 抽象层 |

---
## 10. 发布管理（Release Management）

> **Rex 拍板**（2026-10-27）：系统架构的调整及更新须按 release management 思路管理版本编号。适用于：架构文档本身、组件资产、配置变更。

### 10.1 版本编号（语义化版本 SemVer）

| 对象 | 规则 | 示例 |
|---|---|---|
| 架构文档 | `<major>.<minor>`，变更历史 §12 每行登记日期+版本+变更 | `5.1` → 组件清单增改 → `5.2` |
| 组件文档 | `v<major>.<minor>`，小修订 `v1.1`，大版本 `v2.0` | `PRD-v1.0.md` → `PRD-v1.1.md` |
| 组件编码 | 不变更（编码标识身份，不随版本变化） | `CLM-GEN-001` |
| Release 标签 | `v<组件>-<版本>`，git tag 管理 | `vbangcle-contract-1.0` |
| ADR | 递增序号，状态 accepted/proposed/superseded | `ADR-202610-034` |

### 10.2 Release 流程（组件级）

```
1. 设计冻结   — PRD + OUTLINE 经 Rex 审核通过 → 进入开发
2. 开发       — 按 IMPLEMENTATION-PLAN 分 Phase 实现
3. 验证       — VERIFICATION 自动化 + 人工验收全绿
4. 发布       — 打 git tag + 更新架构文档组件清单状态 ✅
5. 变更记录   — 架构文档 §12 变更历史登记一行
```

### 10.3 架构文档变更规则

1. **任何架构调整**（新增/废弃组件、分层变更、契约变更）→ 必须：
   - 更新对应章节 + 变更历史 §12 新增一行（日期 + 版本 + 变更摘要）
   - 涉及契约/决策变更时同步新增/更新 ADR
2. **版本号递增规则**：
   - minor 递增：组件清单增改、文档补齐、状态更新
   - major 递增：分层结构变更、范式转换（如 ADR-012 4 层→5 层）
3. **变更历史格式**（已有 §12 表，保持一致）：
   `| 日期 | 版本 | 变更 |`

### 10.4 组件资产版本状态

> **状态体系已归一**（Rex 2027-01-01 拍板）：组件资产状态统一以 **§1.2 状态体系映射表**为准
> （registry 四态 ↔ 文档 emoji ↔ 含义）。本节不再单列第二套状态定义，避免双口径。
>
> | registry 生命周期 | 文档标记 |
> |---|---|
> | `draft` | 📐 / 📋 / 🚧 / 🔨 / 🧪（未验收的开发阶段） |
> | `stable` | ✅ 已上线 |
> | `deprecated` | 🗑️ 已废弃 |
> | `archived` | 归档态（无 emoji） |
>
> 旧文 🗂️ 已弃用 已全部改为 🗑️ 已废弃（全仓清零）。

---


## 11. 术语表

| 术语 | 含义 |
|---|---|
| **运行时** | Agent 运行时的简称,如 OpenClaw / Claude Code / CrewAI |
| **L1 抽象契约** | 运行时必须提供的最小能力集(§3.2.1) |
| **适配层** | 将 L1 抽象接口翻译为具体运行时 API 的代码层 |
| **契约** | 层间或模块间明确定义的接口约定,变更需 ADR |
| **维度** | L3 业务能力的切分单位(如 user/order/payment) |
| **扩展点** | 父层为子层预留的可扩展位置 |
| **横切关注点** | 贯穿多层的通用约束(安全/合规/可观测等) |
| **SecretRef** | 凭据引用机制(运行时适配层内部实现,L2-L4 通过 CredentialProvider 抽象访问) |
| **ToolPolicy** | 工具可见性治理抽象(替代运行时的 tools.profile/alsoAllow) |
| **CredentialProvider** | 凭据管理抽象(替代运行时的 SecretRef 直接调用) |
| **ContextManager** | 上下文管理抽象(替代运行时的 compaction 配置直接访问) |
| **HealthCheck** | 健康检查抽象(替代运行时的 heartbeat/doctor 直接调用) |
| **FDE** | 借自 Forward Deployed Engineering，本系统释义为 Spec-Driven Development；5 阶段门禁 DISCOVERY→DESIGN→REVIEW→BUILD→VERIFY（INTAKE 为可选阶段 0），建设方法论支柱（§1.4） |
| **Ontology / MVBO** | 本体论（Ontology）；MVBO=最小可行业务本体（Minimum Viable Business Ontology，调研稿仅展开到 Minimum Viable）；五要素：对象/关系/规则/动作/权限（§1.4） |
| **Harness** | 可靠执行（检查点/幂等/审批中断/trace），建设方法论支柱（§1.4） |
| **治理 4 维** | 发现 / 登记 / 版本变更 / 归档（资产治理口径） |
| **生命周期** | draft / stable / deprecated / archived（registry 强制四选一） |
| **编号集** | LEV（10 份，`reports/system-inventory/LEV-*.md`）；V5（`13-…v5.2固定模板`）；V6（`14-…v6.0固定模板`）；**V7 为预留前缀，尚无 V7 报告**；R1–R7（owner 决策项） |
| **加载优先级** | 官方 Skills 加载顺序 1–7（1 最高） |

---

## 12. 变更历史

| 日期 | 版本 | 变更 |
|---|---|---|
| 2027-01-01 | **7.3** | **ADR 权威目录归并（ADR-202601-040，Rex 拍板）**：① KB/adr 32 篇全部迁移至 `docs/architecture/adr/`（唯一权威目录，保 rename 历史、编号不变）；② ADR-202610-035 去重（删残缺镜像，KB 权威超集版落位）；③ KB/adr 留 README 指针索引；④ 机器依赖改道（gen_asset_inventory / system-assets.yaml）+ 全库 24 文件 ~60 处活引用改道（链接 0 失效）；⑤ §8 决策表补全 40 行 + 新增 ADR-202601-040 行；⑥ §14 口径更新为「41 篇（40 编号，023 双份）唯一权威目录」。 |
| 2027-01-01 | **7.2** | **Rex 拍板落地（B 类规则级）**：① §7.2 开发流程仲裁——8 步交付物 × FDE 5 阶段映射表（INTAKE 可选 0；DISCOVERY→PRD；DESIGN→OUTLINE+DETAIL；REVIEW→独立上下文审计；BUILD→IMPLEMENTATION-PLAN+代码；VERIFY→VERIFICATION+OPERATIONS）；优先级补回事故红线程（P0>架构>族C>族A>族B>P3）；② 状态体系批量统一——§10.4 四态表删除、归并引用 §1.2 映射表；全仓 🗂️ 已弃用 → 🗑️ 已废弃（状态标记清零）；③ ADR 目录归并（见下行 7.3）。 |
| 2027-01-01 | **7.1** | **独立审计 A 类修复（P0/P1/P2 事实与结构类）**：① §3.2 子节重排为 3.2.1 契约→3.2.2 适配→3.2.3 默认运行时→3.2.4 编码→3.2.5 能力盘点→3.2.6 自建组件（消除双 3.2.3 与倒挂）；② §9 子节 8.1/8.1.1/8.2 → 9.1/9.1.1/9.2；③ §3.3 技能台账补齐 L2 +6 / L3 +3 / L4 +3（13/8/11，与 registry 一致）；④ 组件计数实测校准（L2 27→30、L4 10→11、DESIGN 31→43 目录/147 文件）；⑤ §1.2 补**状态体系映射表**（registry 四态 ↔ emoji ↔ 含义，统一弃用图标 🗑️）；⑥ §11 术语补 FDE 全称渊源 / MVBO 中文全称 / V7 标预留；⑦ §14 事故红线与 ADR 口径修正 + 方法论路径补全；⑧ 调度描述改为「以 launchctl/scheduler-guard 实查为准」；⑨ §2.1 横切框补 Prompt 治理 + 建设方法论；⑩ §0 错误引用 §4→§3.5。**B 类（两套建设流程仲裁/ADR 目录归并/registry 前缀）待 owner 拍板**。 |
| 2027-01-01 | **7.0** | **按 Rex 指示升级（架构文档=所有建设起点）**：① §1.4 新增「建设方法论定位」——FDE/Ontology/Harness 为**方法论支柱**（怎么造/懂什么/怎么跑），**不构成独立层、不作问题起点、只承载与约束业务需求**，冲突优先级 P0>架构>方法论；② §11 术语表补 FDE/MVBO/Harness/治理 4 维/生命周期/编号集/加载优先级；③ §3.3 L2 技能表补登**治理技能族 4 技能**（system-asset-inventory / system-governor / system-health-check / custom-asset-assessment）并指向系统级技能设计；④ §4 横切新增「建设方法论」行；⑤ §14 新增「近一年问题沉淀索引」；⑥ §0 元信息加「所有系统建设的起点」声明；⑦ 新增系统级设计 `DESIGN-OUTLINE-system-skill-governance-v1.0.md`。 |
| 2026-11-27 | **6.1** | **能力路由与编排层 + L0-gateway 处置（ADR-037，Rex 拍板）**：① 新增 L2 基础设施组件 `capability-router`（模块：index_builder / intent / retriever / injector / planner / dag_bridge / registry_client；复用 `dag-orchestrator` 引擎不自建，降级回退现状），PRD + DESIGN-OUTLINE + ADR 三件套已出；② **L0-gateway 三组件正式移交运行时原生通道**（原生优先铁律 §1.3；§3.2.3 映射表逐条 ✅），归档为参考设计，§3.1.1 / §3.1.2 状态由 📐 骨架 → 📋 架构预留，骨架代码保留；③ ADR 原编号 ADR-202611-036 与 `docs/knowledge-base/.../ADR-202611-036-session-boundary-guard.md` 撞号，按 §10.1 递增序号规范改为 **ADR-037**；④ 新增 §8 ADR-037 行、§12 本行。 |
| 2026-10-30 | **6.0** | **Agent Prompt 规则体系（ADR-202610-035）**：① 确立 Prompt 规则为贯穿 L0~L4 的正交纵切层，内部 P0 身份宪法 / P1 通用应答契约 / P2 域应答契约 / P3 能力技能四级；② 明确「规则即代码」与「规则即指令」边界（22 条 CHECK_RULES 等确定性规则留代码层，证据/维度/定级等约束进 P1/P2）；③ 新增 P1 spec（L2-infra/prompts/answer-spec-base.md）+ P2 三域 spec（L3-business/prompts/project-answer-spec.md、contract-answer-spec.md；L4-proprietary/prompts/product-answer-spec.md）；④ 9 个 skill（4 项目子 skill + contract-approval + product-kb + 3 入口）补「应答规范」强制引用；⑤ 新增 §4 Prompt 治理行、§8 ADR-202610-035、§12 本行；资产清单补 Prompt 资产分类。 |
| 2026-10-30 | **5.9** | **L4 专家统一入口命名约定（方案 A）**：§7.4.1 明确——`*-manager-expert` / `*-expert` 类**统一入口属于 skill**（`L4-proprietary/skills/`），与 `L4-proprietary/components/` 下 Bangcle 专有组件区分，**不强制 `bangcle-` 前缀**，以业务角色命名即可；PME-001 `product-manager-expert`、CME-001 `contract-manager-expert`、PJME-001 `bangcle-project-manager-expert` 三种写法均合规，不重命名、不动引用。解决三入口前缀不统一的历史疑问。 |
| 2026-10-29 | **5.8** | **INFRA-CLN-001 建设完成转已上线**：① 实现 `tempcleanctl`（4 子命令 dry-run/clean/list/verify + 退出码 0/1/2/3；识别器/判定器/报告器/执行器；fail-closed：未标记不删、只 trash 禁 rm、trash 缺失中止、越界拒绝、symlink 不跟随）；② 13 个测试全绿（真实文件系统 + 真实 trash + 黄金基准）；③ 注册 cron isolated 每日 03:30 `clean --yes`，实删 announce WeCom 1313，无删除静默；④ `verify` 自检接入错误扫描（每 30m）；⑤ 立 **ADR-202610-034**。 |
| 2026-10-29 | **5.7** | **立项 L2 Workspace 临时清理 + 临时资产统一约定**：① 新增 L2 组件 `workspace-temp-cleanup`（INFRA-CLN-001，📐 规划态）——临时资产标记约定 + cron isolated 系统级定期清理（trash、只删已标记、dry-run 先行）；② §7.4 新增 **§7.4.5 临时/工作产物统一约定**：统一临时区（analysis_output / scripts/tmp / tmp / scratch）、双标记方式（目录命名 + `.openclaw-temp.json`）、默认 TTL（中间数据 7 天 / 台账报表 30 天）、正式交付物直接 commit 不进清理。本版本仅登记+约定，不含实现。 |
| 2026-10-29 | **5.6** | **Bangcle 合同管理专家统一入口**：① 新增 L4 技能 `contract-manager-expert`（CME-001），确立为 L4 层 Bangcle「合同管理相关」统一入口（核心职责=合同智能审查/风险/标的参照直接产出，路由 `bangcle-contract`；审批框架→`contract-approval` L3；通用纯逻辑/规则库→`contract-management` L3；Office 审批流→`office-contract`；标的匹配→`product-kb`；产品/PPT/项目/收入列入边界外）；② `bangcle-contract`（CLM-BANGCLE-001）状态 🚧建设中 → ✅已上线（P8 验收通过，125 passed/覆盖率95%）；③ L3 `contract-management`（CLM-GEN-001）状态 → 已上线（73 passed，核心纯逻辑建成）；④ L4 技能表补 CME-001；⑤ §7.6 覆盖表补 bangcle-contract 5 件套 + contract-management。 |
| 2026-10-29 | **5.5** | **Bangcle 项目管理专家统一入口**：① 新增 L4 技能 `bangcle-project-manager-expert`（PJME-001），确立为 L4 层 Bangcle「项目管理相关」统一入口（路由表：交付台账/履约义务/项目复盘/客户画像 → L3 四技能；交付月报/工时/交接 → delivery-center；ONES 数据 → ones-browser-export；产品/合同/PPT 列入边界外）；② 架构文档首次补登 **L3 层技能表**（项目管理四技能 + contract-approval）；③ L3 四技能 SKILL.md 加统一入口反向指针；④ PME 边界表中项目管理四行收敛为指向 PJME-001 单行。 |
| 2026-10-29 | **5.4** | **范围修正：PME 收窄为「产品相关」统一入口**：5.3 误将 `product-manager-expert`（PME-001）定位为整个 Bangcle 业务域统一入口；现按 Rex 修正收窄为 **L4 层 Bangcle「产品相关」统一入口**——仅覆盖产品咨询/功能/跨产品方案/SKU/价格/合同标的匹配/知识库检准，路由对象只有 `product-kb`；合同审批（bangcle-contract）、PPT（bangcle-ppt）、项目交付管理（L3 4 技能）列入 §边界外，不在本入口代办。product-kb(PKB-001) 组件登记与 L4 技能表补全（5.3 的其余内容）保持有效。 |
| 2026-10-29 | **5.3** | **Bangcle 产品管理专家统一入口**：① 新增 L4 技能 `product-manager-expert`（PME-001）并确立为 **L4 层 Bangcle 业务统一入口**（含 Bangcle 域技能/组件路由表：产品咨询/方案/检准核心职责 + product-kb / bangcle-contract / bangcle-ppt / L3 项目技能路由）；② L4 组件清单补入 `product-kb`（PKB-001，产品知识库）；③ L4 技能表由 2 项补全为 6 项（product-manager-expert / product-kb / bangcle-ppt / ones-browser-export / bdms-web-ui-design / fin-l4）；④ §7.6 资产覆盖表补 product-kb 5 件套 ✅。 |
| 2026-10-27 | **5.2** | **分层合同管理专家立项 + 命名规则 + 发布管理**：① 新增 L3 `contract-management`（CLM-GEN-001）与 L4 `bangcle-contract`（CLM-BANGCLE-001，泛微 OA + 企业微信，MVP 聚焦全文扫描解析 + 产品知识库参照）；② §7.4 扩展统一命名规则（目录 kebab-case / 组件编码 / 文档命名 / Python 命名）；③ 新增 §10 发布管理（SemVer + Release 流程 + 变更规则）；④ 历史资产备份 `backups/contract-approval-legacy-20261027/`。 |
| 2026-10-04 | **4.7** | **全量资产 5 件套补齐 + 垃圾清理 + 架构文档对齐**：① L3 7 个组件 PRD + OUTLINE + VERIF + OPS（28 份）；② L2 19 个组件 VERIFICATION.md + OPERATIONS.md（38 份）；③ cissp-learning 移至 L4/.deprecated；④ revenue-recognition 补入 L4 清单；⑤ AGENTS.md 瘦身 24679→11175；⑥ 清理 __pycache__/ .pyc / .bak / /tmp 垃圾；⑦ 资产清单 §7.6 全部标记 ✅。 |
| 2026-09-11 | **3.9** | **L0/L1 文档补齐 + L2 全量对齐**：① L0-gateway（auth-gateway/channel-router/session-manager）纳入架构文档，L0 双子层（Install + Gateway）正式定义；② L1-runtime 路径对齐（`adapters/<runtime>/` → `L1-runtime/adapters/<runtime>/`），纳入 4 个 L1 自建组件（tool-policy/context-bus/agent-registry/telemetry）；③ L2 DESIGN.md 从 3/26 → 18/18（0 缺失）；④ 纳入 13 个未声明 L2 组件；⑤ 命名对齐：config-management→config, sandbox-isolation→sandbox；⑥ 清理空目录 + __pycache__；⑦ 删除 L3-business 空目录。 |
| 2026-08-21 | 0.1 | 初版骨架(4 层架构 + 契约 + 演进路线) |
| 2026-08-21 | 0.3 | 新增 L2 上下文管理组件 |
| 2026-08-22 | 0.4 | 新增 L2 配置管理组件 |
| 2026-08-22 | 0.5 | 新增 L2 工具策略治理 |
| 2026-08-22 | 0.6 | 新增 L2 记忆语义检索组件 |
| 2026-08-23 | 0.7 | 建设路径 review — 文档与实际对齐 |
| 2026-08-23 | 0.8 | 全盘 review + 14 项修复 |
| 2026-08-24 | 0.9 | compaction 跨 provider 反模式定案 |
| 2026-08-24 | 1.0 | 知识库六项子能力补齐 |
| 2026-08-24 | 1.1 | L1 能力盘点补全 |
| 2026-08-24 | 1.2 | 沙箱隔离方案 B 落地 |
| 2026-08-24 | 1.3 | v4.0 对比优化: 状态机 + 六态标记 + Error Contract |
| 2026-08-24 | **2.0** | **范式转换: Agent 运行时作为可变因素。新增 L0 安装层 + L1 运行时抽象层。4 层 → 5 层。L2 解耦(68 处运行时硬耦合 → 抽象接口)。§5 从"OpenClaw 契约边界"改为"运行时契约边界"。ADR-012 accepted。** |
| 2026-08-24 | 2.1 | 补齐 L2 缺失能力: ① 会话生命周期管理(cron 每日清理 + deleteAfterRun + 分级策略,ADR-013); ② 错误自动处理(检测→分级→自愈闭环,ADR-014)。14 份 ADR accepted。10 个 L2 组件齐备。 |
| 2026-08-24 | 2.2 | 建设模型调度组件 model-scheduling: ① 模型注册表(从 openclaw.json 自动同步); ② 智能路由(任务分类 + 多级 fallback); ③ token 压缩(参考 9router RTK); ④ 用量追踪(每周从 provider API 获取); ⑤ 健康探测(每小时 ping)。11 个 L2 组件齐备。 |
| 2026-08-25 | 2.3 | model-scheduling 完善: ① 代理服务(proxy.py,自动启动+热更新); ② 自动启动(LaunchAgent,开机自启+崩溃重启); ③ 热更新(config_watcher.py,文件变更→≤10秒生效); ④ 端到端验证(闲聊→doubao-lite,编码→ark-code,推理→deepseek); ⑤ 回退方案(3份rollback文件)。 |
| 2026-08-26 | **2.4** | **agent 重建(SQLite 损坏) + cron 全清 + 心跳重建。L2 状态更新: 会话生命周期管理 + 错误自动处理 cron 已清除(设计保留,📋 待重建)。资产清单与运行时对齐。AGENTS.md 新增 L1 长任务隔离章节。** |
| 2026-08-31 | 2.7 | 新增 L2 Office 文档生成组件(011): python-docx/docxtpl/openpyxl/xlsxwriter/pandas/python-pptx 6库实测 + pptxgenjs-pro 技能协同,ADR-016 accepted。12 个 L2 组件齐备,10 个已上线。 |
| 2026-09-01 | 2.8 | 新增 L4 Bangcle PPT 模板系统(CPT-012,ADR-017): 深度解析官方模板设计规范(VI色/思源黑体/页面类型),创建 DESIGN.md + skills/bangcle-ppt 技能。首个 L4 组件。 |
| 2026-09-02 | 2.10 | 新增 L4 销售合同审批模块(SCA-001,ADR-018): 分级审批流程(按金额4级) + 风险扫描(基于民法典13项) + 合同生成(docx) + 审计追踪。Skill 形式交付,可独立使用。端到端验证通过。 |
| 2026-09-02 | 2.11 | 新增 L2 OCR 文档数字化组件(OCR-001,ADR-023): 扫描件/图片→高精度文本。RapidOCR主引擎+Paddle可选+600DPI+8版本预处理+版面分析+合同场景40+规则纠错。与Office文档生成(ADR-016)形成一读一写对偶。10页扫描件合同实测通过。 |
| 2026-09-03 | **3.0** | **L3 家庭及个人理财通用框架(FIN)启动: 6 个 FIN 组件设计齐备(ADR-026 accepted), DESIGN.md v1.0, 架构 v3.0 同步** |
| 2026-11-01 | **5.10** | **BDMS 按定稿原型前端重建完成（P1–P4）**: ①P1 base 布局品牌化（方形B标/深蓝侧栏/236↔68 折叠/数字右对齐/焦点环）；②P2 月报 4 子页签工作流重构（ctxbar+步骤条+导入/校准/问题清单/审批+审批时间线）；③P3 全页面标题副标题对齐；④P4 审批时间线字段回填 + 首页动态账期 + 启动迁移（`web/main.py` lifespan 修迁移不执行根因）；⑤遗留项清零（英文文案中文化+logo 去白描边）；⑥回归套件固化（32 项 UI 回归 + 9 页视觉 golden，41 项全绿）；⑦历史备份归档至 `archive/`；⑧架构文档/资产清单同步对齐。** |
| 2026-10-04 | **4.8** | **全量资产文档补齐 + 架构文档与实际对齐 + 系统升级 2026.9.8**: ① L3 7 组件 PRD+OUTLINE+VERIF+OPS (28份); ② L2 19 组件 VERIFICATION+OPERATIONS (38份); ③ L4 补入 revenue-recognition; ④ 架构文档 §7.6 全部标记 ✅; ⑤ OpenClaw 版本 2026.7.2→2026.9.8; ⑥ USER.md/MEMORY.md 瘦身。 |
| 2026-09-01 | **2.9** | **L4 交付中心运营引擎(BDMS v1.0)完整发布**: 24 个 Python 文件,3157 行代码。M1 数据采集(5个采集器) + M2 业务引擎(4个) + M3 报告生成(2个) + M4 审批流程 + M5 调度监控。端到端验证通过。**（注：2026-11 重建后实测 109 文件/30079 行，见 v5.5） |
| 2026-09-12 | **4.4** | **L2 logs 组件补录**: 补录 `L2-infra/components/logs/` 到 L2 组件表（骨架阶段，有 README + DESIGN.md 但未在文档声明）。 |
| 2026-09-11 | **4.3** | **L2 路径补全 + fin-l4 纳入**: ① L2 组件表 19 处路径加 `L2-infra/` 前缀（消除旧格式 `components/xxx/`）；② L4 新增 fin-l4 组件（家庭理财实例引擎，ADR-027）；③ L4 新增 fin-l4 技能（FIN-L4 6 大模块）；④ session-orchestrator 标记为 ❌ 已废弃（已并入 session-isolation 子模块）。 |
| 2026-09-11 | **4.2** | **路径精确化 + 技能体系文档化**: ① L3 组件表 9 处路径加 `L3-business/components/` 前缀；② L4 组件表 3 处路径加 `L4-proprietary/components/` 前缀 + bangcle-ppt-template→bangcle-ppt 修正；③ L2-infra/skills 机制说明（dag-orchestrator/role-library/ocr-digitalization 三个技能）；④ L4 ones-browser-export 技能纳入；⑤ mcp-server 标记为 📋 预留；⑥ session-lifecycle/error-handling DESIGN.md 引用修正（功能已集成至其他组件）。 |
| 2026-10-09 | **4.9** | **浏览器自动化体系化**: ①新增 L2 浏览器自动化设计规范 + 方法论; ②ONES/OA/工时门户/企微文档 4份详细设计; ③OA异步导出+iframe方案验证通过; ④设计文档编制规范制度化(7大必备要素)。 |
| 2026-09-11 | **4.0** | **L3/L4 全量对齐 + L2 路径修复**: ① L3 纳入 6 个未声明组件（DMS 核心框架/CISSP 学习/健康管理/办公业务/家庭理财引擎 + finance_engine symlink 说明）；② L4 纳入 2 个未声明组件（CISSP 训练/Office 合同）+ 已废弃组件声明；③ L1 纳入 error-handler 为第 5 个自建组件；④ L2 修复 6 处过时路径（`scripts/` → `components/<name>/`）；⑤ L2 组件计数修正 17→18（补入 session-isolation-sharing/knowledge-base/model-scheduling/OCR/Office 生成）；⑥ L2 DESIGN.md 全部标记为 ✅。 |
| 2026-09-07 | **3.4** | **文档对齐实际状态 + L3 分层落地**: ① 会话生命周期管理 cron + 错误自动处理 cron 已重建上线（之前 08-26 清除的状态过时）；② L4 Bangcle PPT 模板系统已上线；③ L3 家庭理财 FIN 通用引擎从 L4 迁到 L3，对齐 ADR-026 分层决策；④ 上下文管理全覆盖（补全 subagent 保护规范 + subagent_ctx_guard.py 辅助脚本 + compaction fallback 方案）；⑤ 新增 OCR 文档数字化组件（023）；⑥ 资产清单对齐实际状态。 |

---

## 13. 相关文档

- 知识库索引: `../knowledge-base/README.md`
- 经验沉淀模型: `../knowledge-base/by-category/project-experience/README.md`
- ADR 模板: `../knowledge-base/templates/ADR.md`
- 经验卡片模板: `../knowledge-base/templates/EXPERIENCE-CARD.md`
- OpenClaw 文档: https://docs.openclaw.ai

## 14. 近一年问题沉淀索引（2026-08 ~ 2026-12）

> **用途**：近一年建设过程中的问题、过程、沉淀，统一入口；供新建设**以史为鉴**（起点=本文档，方法=§1.4）。

| 类别 | 沉淀位置 | 说明 |
|---|---|---|
| 事故红线 | `AGENTS.md`（含「事故」段落 25 个 / 去重事故日期 20 个；红线口径以 `INCIDENT-REDLINES-index` C-01~C-16 为准，见 §11 说明） | 路径假象 / 抽取假象 / force-add / 定时接线 / git index / 隔离测试 / 报表截断等 |
| 架构决策 | `docs/architecture/adr/`（**41 篇，唯一权威目录**，40 编号——ADR-202609-023 双份；2027-01-01 归并完成） | 每项重大决策的上下文/选择/后果 |
| 资产台账 | `docs/architecture/01-asset-inventory.md` + `L2-infra/components/config/capability-registry/registry.yaml` | 全量资产 + 能力台账 |
| 评估编号集 | `reports/system-inventory/`（LEV / V5 / V6 系列；V7 为预留前缀） | 历轮评估的编号整改项 |
| 方法论 | `docs/architecture/BUILD-RULES-asset-construction-v2.0.md` / `docs/architecture/RULES-MAP-system-norms-v1.0.md` | FDE/Ontology/Harness 三支柱 + 规则族 |
| 经验沉淀 | `docs/knowledge-base/by-category/project-experience/` | 经验卡片 |
| 系统级设计 | `docs/architecture/DESIGN-OUTLINE-*.md`（含技能体系设计） | 系统级设计大纲 |
| 变更历史 | 本文档 §12 | 逐版本变更记录 |

---
