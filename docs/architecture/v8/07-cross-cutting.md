# 07 · 横切关注点（v8.0）

> **定位**：继承 v7.3 §4 + §5.5–5.7。
> **继承来源**：`docs/architecture/00-system-architecture.md §4、§5.5–5.7`
> **迁移状态**：已迁移（W2 完成，v7.3 §4/§5.5–5.7 内容拆入）

---

## 1. 关注点 ↔ 机制 ↔ 落地组件（v8.0：抽象词落到组件名）

| 关注点 | 机制 | 落地组件 / 权威源 |
|---|---|---|
| 安全 | 凭据零入库 · 只读红线 · 明文扫描 | `secret_scan`（门禁 step0）· credentials · **wecom-ax-collector（C-01 只读实现）** |
| 合规 | 客户数据不入库 · force-add 门禁 | tracked_artifact_check（step10） |
| 可观测 | 健康探针 · 错误扫描 · 水位预警 | observability · logs · error-scan（plist） |
| 可靠性/自守护 | 会话护栏 · 恢复 · 隔离 · 网关安全 | context-management · **context-guardian** · session-boundary-guard · session-isolation · session-recovery · **gateway-safety** · auto-recovery · service-guardian |
| 系统治理 | 资产/规则/调度治理 | system-governor · capability-router · scheduler-guard · delivery-quality |
| 记忆 | 记忆嵌入 · 晋升门 · AI 知识库 | memory-embedding · **memory-promotion-gate** · ai-knowledge-base |
| 成本 | 模型调度 · 用量统计 | model-scheduling · provider-health（plist） |
| 知识管理 | Markdown 源真相 + 索引可重建 | knowledge-base · `kb_index.py` |
| Prompt 治理 | P0–P3 纵切层（ADR-035/039） | answer-contract-spec/guard · ADR |
| 建设方法论 | FDE / Ontology / Harness | BUILD-RULES（见 §2） |
| 可移植（v8.0） | 两树复制 · manifest · 中性投影 | `14-portability.md` |
| 工程纪律（v8.0） | 16 红线 S/A/B + 架构家族自适用 | `15-constitution.md` · `13-lessons-index.md` · 08 §4.8 |
| 规则冲突治理（v8.0） | 优先级仲裁 + 机器识别 | `rule_conflict_check.py`（08 §4.7） |
| 分层契约（v8.0/W7-C） | 层扫描守卫 + ADR 例外登记 | `w7_layer_audit.py`（硬违规 exit 1）· ADR-041 · 01 §2.1 例外条款 |
| 统一错误契约 | 信封 code/message/stage/evidence | error-handler（L1） |
| 运行时守护 | 重启安全 · 压缩守护 · 看门狗 | gateway-watchdog · compaction-gate（plist，§5.6 继承） |

## 2. 规则/规范家族权威源（v8.0 补挂，research/07 §D）

> 规则单点定义、不复制正文；下列文件是各主题的**唯一权威源**，文档集只引用。

| 主题 | 权威文件 |
|---|---|
| 资产建设三支柱 | `docs/architecture/BUILD-RULES-asset-construction-v2.0.md` |
| AI 能力工程 | `docs/architecture/BUILD-RULES-AI-capability-engineering-v1.0.md` |
| 运行/应答反馈（唯一源） | `docs/architecture/RUN-RULES-agent-operation-v2.1.md` |
| 全规则地图 + 优先级仲裁 | `docs/architecture/RULES-MAP-system-norms-v1.0.md` |
| 事故红线全索引 | `docs/architecture/INCIDENT-REDLINES-index-v1.0.md` |
| **版本/变更管理（唯一源）** | `docs/conventions/version-management.md` |
| 提交与配置 | `docs/conventions/commit-and-config.md` |
| 交付验收 7 步法 | `docs/conventions/delivery-acceptance.md` |
| 开发标准 | `docs/conventions/dev-standards.md` |
| Git 协作隔离 | `docs/conventions/github-collaboration.md` |
| 多会话建设 | `docs/conventions/multi-session-build.md` |

## 3. 继承的运行时契约（v7.3 §5.5–5.7 全文拆入）

### 3.1 统一错误契约（v7.3 §5.5，ADR-202608-011）

> 跨层错误协议，定义见 `adr/ADR-202608-011-unified-error-contract.md`。所有层（L0–L4）错误统一结构：

| 字段 | 说明 |
|---|---|
| `code` | 全局唯一，格式 `ERR_{LAYER}_{TYPE}` |
| `severity` | Sev1 致命 / Sev2 严重 / Sev3 警告 / Sev4 信息 |
| `recoverable` | 系统能否自动恢复 |
| `retryable` | 是否可以重试 |
| `message` | 人类可读描述 |
| `context` | 至少含 `layer` + `component` |

**已分类的历史错误**：见 ADR-011 §6.4。

### 3.2 Gateway 重启安全与压缩守护（v7.3 §5.6，2026-10-27）

> 详见 `components/error-handling/DESIGN.md` §4.5 与 `components/context-management/DESIGN.md` §2.2。

**问题**：自动压缩在 180s 硬超时处反复失败；config-patch 触发的重启又打断进行中的压缩，形成「超时 → 重启 → 大上下文仍在 → 再超时」循环。

**机制**（判据 + 拦截 + 入口 + 配置）：

| 层 | 资产 | 职责 |
|---|---|---|
| 判据 | `compaction-guard` hook（`hooks/compaction-guard/`） | 订阅 `session:compact:before/after`，写 `~/.openclaw/state/compaction-state.json` |
| 拦截 | `pre_restart_guard.py` | 有新鲜 in-flight 压缩 → rc=1 硬阻断；超 6 分钟视为 stale |
| 入口 | `safe_restart.sh` | 所有主动重启必先过 guard |
| 配置 | `compaction.timeoutSeconds=300` | 180→300，热加载 |

**铁律**：agent/脚本发起的重启一律走 `safe_restart.sh`，禁止裸调 `openclaw gateway restart`（会绕过 guard）。错误扫描器检测到压缩失败时**绝不自动重启**。

**架构边界**：config-patch 触发的进程内自动重启**无外部否决点**，in-process hook 只能观察、无法 cancel；缓解仅能靠「改配置前手动跑 guard + 优先热加载」。

### 3.3 会话边界护栏（v7.3 §5.7，2026-11-03，ADR-202611-036）

> 详见 `adr/ADR-202611-036-session-boundary-guard.md` 与 `L2-infra/components/session-boundary-guard/`。

**问题**：会话隔离只约束上下文可见性，不约束 agent 主动的跨会话写入（FB-20261103-03 串台事故）。

**机制**（判据 + 拦截 + 审计 + 配置）：

| 层 | 资产 | 职责 |
|---|---|---|
| 判据 | `session-boundary-guard` 插件（`before_tool_call`） | 匹配 `sessions_send`/`sessions_spawn(visible)`，目标 sessionKey 前缀 `agent:main:dashboard:` → 拦截（requireApproval 或 block，fail-closed 15s） |
| 拦截 | 插件返回值 `block`/`requireApproval` | 调用不生效，或需显式批准 |
| 审计 | 插件写 state 日志（`~/.openclaw/state/session-boundary-guard.jsonl`） | 每次拦截记录来源/目标/工具/决策 |
| 配置 | `plugins.entries.session-boundary-guard.config` | 拦截模式（approve/block）、allow 前缀白名单 |

**放行路径**：`sessions_spawn` 普通 subagent（`agent:main:subagent:*`）· resume 自己 paused child · cron/wecom 会话 · `conversations_send/turn`（外部渠道）。

**架构边界**：判据基于 sessionKey 前缀稳定契约，**不查询实时会话状态**；护栏失效方向安全（插件加载失败 → block，fail-closed）；合法通知走 allow 白名单（默认最小集）。

## 4. 横切关注点在每层的要求（v7.3 §4 全文拆入）

横切关注点**不构成独立层**，而是贯穿 L0~L4 的约束与能力。

| 关注点 | 在每层的要求 | 当前状态 | 标记 |
|---|---|---|---|
| 安全 | 凭据管理、权限边界、输入校验、审计日志 | 凭据管理已上线 | 🚧 |
| 合规 | 数据驻留、隐私、监管要求 | 架构预留 | 📋 |
| 可观测 | 日志、指标、追踪、告警 | 架构预留（当前依赖运行时 + 业务日志） | 📋 |
| 成本 | 资源使用、API 调用、外部服务计费 | 架构预留 | 📋 |
| 组织协作 | 文档、决策记录、知识沉淀 | 已上线（知识库 + ADR + EXP） | ✅ |
| 知识管理 | 知识库分层、经验沉淀、ADR | 已上线（轻量方案） | ✅ |
| 建设方法论 | FDE/Ontology/Harness；横切约束，不构成独立层 | 已上线（三支柱成文） | ✅ |
| Prompt 治理 | 应答契约（P0-P3）、证据分级、数据时效、降级规则、实体归一 | 已上线（ADR-202610-035） | ✅ |

---

## W2 迁移对照（继承率可测）

| 源（v7.3） | 必带内容 | 验收判据 |
|---|---|---|
| §4、§5.5-5.7 | §4 横切 + §5.5 错误契约 + §5.6 重启/压缩 + §5.7 会话护栏 | 横切 8 类全在；运行时守护 3 节无删 |

## 迁移说明

- **继承**：v7.3 §4、§5.5–5.7 全文（W2 拆入）
- **新增**：自守护组件挂接（粗体）；规则家族权威源表；可移植/工程纪律/规则冲突三行
- **不改**：已锁定契约与 ADR 编号
