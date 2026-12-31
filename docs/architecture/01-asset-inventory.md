# 系统资产清单

> **本文件由脚本自动生成，请勿手工编辑。**
> 生成器：`scripts/gen_asset_inventory.py` · 触发：git pre-commit hook
> 手动重生成：`python3 scripts/gen_asset_inventory.py`

最后生成：2026-12-31 15:59 UTC+08:00

本清单是 [系统架构文档](./00-system-architecture.md) 的附件，按 4 层架构组织（层级定义见 [ADR-202608-001](../knowledge-base/by-category/project-experience/adr/ADR-202608-001-four-layer-architecture.md)）。

**安全边界**：本清单只记录资产的**存在与元信息**，绝不包含凭据值、token、密钥内容。

---

## L0 — 接入层资产（消息网关）

> **状态**: 📋 架构预留（参考设计）· 已移交运行时原生通道 (ADR-037 / Rex 拍板 2026-11-27)

| 组件 | 路径 | Python 文件 | 测试 | 状态 |
|---|---|---|---|---|
| auth-gateway | `L0-gateway/components/auth-gateway/` | 7 | 1 | 📋 架构预留（参考设计） |
| channel-router | `L0-gateway/components/channel-router/` | 7 | 1 | 📋 架构预留（参考设计） |
| session-manager | `L0-gateway/components/session-manager/` | 6 | 1 | 📋 架构预留（参考设计） |

> 骨架代码保留，作为未来非 OpenClaw 运行时的接入层参考实现，不进入生产链路（ADR-037）。

## L1 — 系统层资产 (OpenClaw 基座)

| 资产 | 值 |
|---|---|
| OpenClaw | OpenClaw 2026.12.1 (6a27c35) |
| Node.js | v26.14.0 |

> L1 基座不可修改，升级跟随官方版本。breaking changes 需走 ADR。

### L1 自建资产（适配层 + 组件）

| 资产 | 路径 | Python 文件 | 测试 | 状态 |
|---|---|---|---|---|
| 运行时适配层（base + openclaw） | `L1_runtime/adapters/` | 17 | — | ✅ 已实现 |
| agent-registry | `L1_runtime/components/agent-registry/` | 6 | 1 | ✅ 已实现 |
| context-bus | `L1_runtime/components/context-bus/` | 6 | 1 | ✅ 已实现 |
| error-handler | `L1_runtime/components/error-handler/` | 7 | 1 | ✅ 已实现 |
| telemetry | `L1_runtime/components/telemetry/` | 7 | 1 | ✅ 已实现 |
| tool-policy | `L1_runtime/components/tool-policy/` | 5 | 1 | ✅ 已实现 |

> L1 测试：`python3 -m pytest L1_runtime/tests/`（52 用例全部通过）。

## L2 — 插件资产 (Plugins)

**总计** 88 个（启用 13） · bundled 79 · config 3 · global 6

> 内置（bundled）插件随 OpenClaw 版本提供，多为按需激活的模型 provider。下表只列**主动安装**或**实际提供工具**的插件。

| ID | 来源 | 提供的工具 | 提供的能力 |
|---|---|---|---|
| `browser` | bundled | `browser` | — |
| `canvas` | bundled | `canvas` | — |
| `context-guardian` | config | — | — |
| `deepseek` | global | — | web-search: deepseek; model-provider: deepseek |
| `feedback-guard` | config | — | — |
| `llama-cpp` | global | `local_image` | model-provider: llama-cpp |
| `longcat` | global | — | model-provider: longcat |
| `memory-core` | bundled | `intent`, `memory_get`, `memory_search` | — |
| `openclaw-weixin` | global | — | channel: openclaw-weixin |
| `session-boundary-guard` | config | — | — |
| `skill-workshop` | bundled | `skill_workshop` | — |
| `tavily` | global | `tavily_search`, `tavily_extract` | web-search: tavily |
| `wecom-openclaw-plugin` | global | `wecom-cli`, `wecom_mcp` | channel: wecom |

## L2 — 技能资产 (Skills)

**总计** 130 个（可用 118）

| 来源 | 数量 | 说明 |
|---|---|---|
| `openclaw-bundled` | 52 | OpenClaw 内置（随版本升级） |
| `openclaw-custodian` | 4 | — |
| `openclaw-extra` | 48 | 插件附带技能 |
| `openclaw-managed` | 26 | 已安装的托管技能 |

### 自建技能（按层分布）

| 层级 | 名称 | 描述 | 路径 |
|---|---|---|---|
| L4 专有业务 | `bangcle-ppt` | Bangcle PPT 模板系统，提供梆梆安全官方 VI 规范的 PPT 生成能力 | `L4-proprietary/skills/bangcle-ppt` |
| L4 专有业务 | `bangcle-project-manager-expert` | Bangcle 项目管理专家 — L4 层 Bangcle 项目管理相关的统一入口。识别项目管理意图并路由协调：交付实施台账、履约义务... | `L4-proprietary/skills/bangcle-project-manager-expert` |
| L4 专有业务 | `bdms-revenue-forecast` | BDMS 确收预算预测（Revenue Forecast）— 基于已提供财报（上一账期收入预算执行对比表）实时/动态确认收入预估的 L... | `L4-proprietary/skills/bdms-revenue-forecast` |
| L4 专有业务 | `bdms-web-ui-design` | BDMS 交付月报 Web UI 前端设计开发最佳实践沉淀（L4 专有业务层）。含核心设计原则、UX/UI 设计规范与 BDMS 已对... | `L4-proprietary/skills/bdms-web-ui-design` |
| L4 专有业务 | `contract-manager-expert` | Bangcle 合同管理专家 — L4 层 Bangcle 合同管理相关的统一入口。合同智能审查（全文扫描/数字化/22 条风险规则）... | `L4-proprietary/skills/contract-manager-expert` |
| L4 专有业务 | `customer-delivery-intelligence` | Bangcle 客户交付智能工作流（L4）统一入口：输入客户官方名/周期/受众，工作流确定性地经已建成的 OA、ONES 自动化直接取... | `L4-proprietary/skills/customer-delivery-intelligence` |
| L4 专有业务 | `fin-l4` | 家庭及个人理财管理系统 FIN-L4：记账、预算、贷款、保险、投资、报表、导出。数据全本地 SQLite，Web UI + CLI +... | `L4-proprietary/skills/fin-l4` |
| L4 专有业务 | `ones-browser-export` | ONES 数据获取：浏览器自动化导出 CSV + GraphQL API 查询。支持签约项目统计/POC统计/异常处置等视图导出，以及... | `L4-proprietary/skills/ones-browser-export` |
| L4 专有业务 | `product-kb` | Bangcle 产品知识库 — 产品信息查询、合同标的匹配、文档知识检索；OA 产品中心文档自动增量同步（水位过滤/一键编排） | `L4-proprietary/skills/product-kb` |
| L4 专有业务 | `product-manager-expert` | Bangcle 产品管理专家 — L4 层 Bangcle 产品相关的统一入口。产品咨询解答、跨产品组合方案、产品知识库检准与维护、O... | `L4-proprietary/skills/product-manager-expert` |
| L4 专有业务 | `wecomcli-contact` | 企业微信通讯录查询：按姓名/关键词检索成员及其所属部门（QueryUserOpenUserInfo.departments），用于判定... | `L4-proprietary/skills/wecomcli-contact` |
| L3 通用业务 | `bangcle-customer-profile` | Bangcle 客户画像分析：业务目标是制定客户画像，基于项目工作项/评论/附件与知识库，输出客户画像，重点为客户环境（云/OS/CP... | `L3-business/skills/bangcle-customer-profile` |
| L3 通用业务 | `bangcle-obligation-summary` | Bangcle 项目履约义务汇总：业务目标是为指定的项目经理服务，参考历史项目的交付情况，按最终用户/客户检索全部项目履约义务工作项，... | `L3-business/skills/bangcle-obligation-summary` |
| L3 通用业务 | `bangcle-project-report` | Bangcle 项目汇报材料生成：输入「客户 + 周期 + 受众」，从 ONES/合同台账取数，经完整取数→口径清洗→多维汇总→目标闭... | `L3-business/skills/bangcle-project-report` |
| L3 通用业务 | `bangcle-project-retrospective` | Bangcle 项目复盘建议：业务目标是对项目或项目集（Program）做复盘，输出产品差异/优化空间与项目管理复盘（含责任方建议），... | `L3-business/skills/bangcle-project-retrospective` |
| L3 通用业务 | `bangcle-project-summary` | Bangcle 项目信息汇总：业务目标是汇总项目交付实施情况，从 ONES 等系统汇总客户名下全部项目/产品/工作项/交付物/责任人，... | `L3-business/skills/bangcle-project-summary` |
| L3 通用业务 | `contract-approval` | 销售合同审批工作流：起草、分级审批、风险扫描、合同生成、归档。基于《民法典》合同编 + CLM 7 阶段方法论。L3 纯逻辑核心，L4... | `L3-business/skills/contract-approval` |
| L3 通用业务 | `customer-rectification-report` | 客户《项目复盘与整改报告》正式 Word 交付物编制：把客户现场反馈的 N 条问题，编制成固定六章四附件、逐条含整改措施/责任方/时限... | `L3-business/skills/customer-rectification-report` |
| L2 基础设施 | `custom-asset-assessment` | 系统自定义资产全盘梳理 → 对照架构契约与 AI Agent 原生能力评估 → 产出编号整改方案的可复用工作流（L2 治理层）。编排复... | `L2-infra/skills/custom-asset-assessment` |
| L2 基础设施 | `dag-orchestrator` | DAG 工作流编排器。将复杂任务分解为有向无环图（DAG），支持并行执行和变量传递。 | `L2-infra/skills/dag-orchestrator` |
| L2 基础设施 | `git-index-misalignment-diagnosis` | Git 跟踪状态三连证诊断。在输出「未跟踪/未提交/丢失/需补提交」强结论或执行 git add/commit 写操作前，强制在仓库根... | `L2-infra/skills/git-index-misalignment-diagnosis` |
| L2 基础设施 | `meeting-minutes` | 把会议录音转写/速记提炼为结构化、可溯源、术语统一的正式纪要，支持会后材料合并与多格式交付。触发：整理会议纪要、会议记录、校订智能纪要... | `L2-infra/skills/meeting-minutes` |
| L2 基础设施 | `model-scheduling` | 模型调度与额度恢复技能（L2 基础设施层）。管理 model-scheduling 路由代理、exhausted 额度恢复（deeps... | `L2-infra/skills/model-scheduling` |
| L2 基础设施 | `ocr-digitalization` | L2 OCR 文档数字化组件 — 扫描件/图片 → 高精度文本 + 签名/印章自动检测 | `L2-infra/skills/ocr-digitalization` |
| L2 基础设施 | `ontology-identity-gate` | 为 Agent 运营本体（Proposal Gate）提供 run-scoped 身份令牌（HMAC-SHA256，零第三方依赖）+ ... | `L2-infra/skills/ontology-identity-gate` |
| L2 基础设施 | `pdf-toolkit` | Page-level PDF operations: merge multiple PDFs into one, split into... | `L2-infra/skills/pdf-toolkit` |
| L2 基础设施 | `role-library` | 标准化 Agent 角色库。支持按角色执行任务，覆盖数据分析、报告生成、系统运维、文档管理等场景。 | `L2-infra/skills/role-library` |
| L2 基础设施 | `system-asset-inventory` | 系统资产全量盘点技能（L2 基础设施层）。按 AI Agent 官方术语盘点系统层级资产：Gateway 基座 / Agent 实例 ... | `L2-infra/skills/system-asset-inventory` |
| L2 基础设施 | `system-governor` | 系统治理工作流技能入口（L2 基础设施层，薄编排层）。把既有 scan_errors / full_audit / tempclean... | `L2-infra/skills/system-governor` |
| L2 基础设施 | `system-health-check` | 系统全量检测技能（L2 基础设施层）。一键运行健康检查并输出结构化报告：含系统全量检查（配置完整性 / 组件健康，8 大类约 30 项... | `L2-infra/skills/system-health-check` |
| L2 基础设施 | `web-ui-design` | Web UI 设计开发系统级最佳实践沉淀（L2 基础设施层）。覆盖内容分层、视觉层次、一致性、简化任务等通用现代 Web UI 设计原... | `L2-infra/skills/web-ui-design` |

_自建技能总计: 31 个（L2: 13, L3: 7, L4: 11, 根目录: 0）_

## L2 — Agent 资产

| ID | 身份 | 模型 | Workspace | 默认 |
|---|---|---|---|---|
| `main` | 🦞 main | `model-scheduling/auto` | `/Users/bangcle/.openclaw/workspace` | ✅ |
| `wecom-default-dm-1313` | 🦞 wecom-default-dm-1313 | `coding-plan/doubao-seed-2-1-turbo` | `/Users/bangcle/.openclaw/workspace` | — |

## L2 — 工具策略资产

| 配置项 | 值 |
|---|---|
| `tools.profile` | `full` |
| `tools.alsoAllow` | `tavily_search`, `tavily_extract`, `message`, `group:messaging`, `wecom-cli`, `wecom-openclaw-plugin`, `imap` |

> `alsoAllow` 是 profile 之上的显式例外，理由见 [EXP-20260821-001](../knowledge-base/by-category/project-experience/correct/EXP-20260821-001-tavily-tools-also-allow.md)。

## L2 — 凭据资产 (仅元信息，不含凭据值)

> 凭据清单 (含轮换周期等元信息): `~/.openclaw/secrets/INDEX.md`

### SQLite Secret Store（主存储）

| 名称 | 类型 | 作用域 |
|---|---|---|
| `CODING_PLAN_API_KEY` | secret | team |
| `CODING_PLAN_API_KEY_2` | secret | team |
| `DEEPSEEK_API_KEY` | secret | team |
| `IAM_BASIC` | env | team |
| `IAM_EMAIL_API` | secret | team |
| `LONGCAT_API_KEY` | secret | team |
| `OA_BASIC` | env | team |
| `ONES_BASIC` | env | team |
| `TAVILY_API_KEY` | secret | team |

### 文件式 SecretRef Providers（辅助）

| 别名 | source | path |
|---|---|---|
| `gatewayauthtoken` | `__OPENCLAW_REDACTED__` | `__OPENCLAW_REDACTED__` |
| `llamacpp` | `__OPENCLAW_REDACTED__` | `__OPENCLAW_REDACTED__` |
| `memorysearchkey` | `__OPENCLAW_REDACTED__` | `__OPENCLAW_REDACTED__` |

### 凭据文件

| 文件 | 权限 | 大小 |
|---|---|---|
| `~/.openclaw/secrets/INDEX.md` | `600` | 3003 B |
| `~/.openclaw/secrets/backup.key` | `600` | 25 B |
| `~/.openclaw/secrets/gateway.auth.token` | `600` | 48 B |
| `~/.openclaw/secrets/github.token` | `600` | 40 B |
| `~/.openclaw/secrets/iam.basic` | `600` | 18 B |
| `~/.openclaw/secrets/iam.email_password` | `600` | 16 B |
| `~/.openclaw/secrets/iam.email_username` | `600` | 21 B |
| `~/.openclaw/secrets/iam.password` | `600` | 8 B |
| `~/.openclaw/secrets/iam.username` | `600` | 9 B |
| `~/.openclaw/secrets/llama.cpp.apiKey` | `600` | 49 B |
| `~/.openclaw/secrets/memory.search.remote.apiKey` | `600` | 9 B |
| `~/.openclaw/secrets/oa.basic` | `600` | 19 B |
| `~/.openclaw/secrets/ones.basic` | `600` | 31 B |

> ⚠️ 标记表示权限不是 600，应执行 `chmod 600` 收紧。

## L2 — 调度资产 (Cron)

| 名称 | 启用 | 调度 | 目标 | 投递 |
|---|---|---|---|---|
| Memory Dreaming Promotion | ✅ | cron `0 3 * * *` | `isolated` | — |
| backlog-keeper | ✅ | 每 1800s | `isolated` | wecom/1313 |
| compaction-gate-fix | ✅ | 每 900s | `isolated` | wecom/1313 |
| daily-inspection-detail | ✅ | cron `0 9 * * *` | `isolated` | wecom/1313 |
| oa-reconcile-daily (P4.4) | ✅ | cron `30 9 * * *` | `isolated` | last |
| quota-restore-check | ✅ | 每 7200s | `isolated` | wecom/1313 |
| session-auto-retry | ✅ | 每 1800s | `isolated` | wecom/1313 |
| workspace-temp-cleanup (INFRA-CLN-001) | ✅ | cron `30 3 * * *` | `isolated` | wecom/1313 |

## L2 — 重启安全与压缩守护

| 资产 | 路径 | 职责 |
|---|---|---|
| compaction-guard hook | `hooks/compaction-guard/` | 订阅 session:compact:before/after，将 in-flight 压缩写入状态文件 |
| pre-restart guard | `L2-infra/components/gateway-safety/scripts/pre_restart_guard.py` | 有新鲜 in-flight 压缩则 rc=1 硬阻断；标记超 6 分钟视为 stale |
| safe restart wrapper | `L2-infra/components/gateway-safety/scripts/safe_restart.sh` | 先跑 guard，通过后才执行 openclaw gateway restart |

> config-patch 触发的进程内自动重启无外部否决点，仅能事前 guard + 优先热加载。

## L2 — 会话边界护栏（ADR-202611-036）

| 资产 | 路径 | 职责 |
|---|---|---|
| ADR-202611-036 决策 | `docs/knowledge-base/by-category/project-experience/adr/ADR-202611-036-session-boundary-guard.md` | 机制性拦截 agent 向 pinned/live 会话注入消息/任务（FB-20261103-03）；sessionKey 前缀判据，不依赖实时状态查询 |
| 护栏插件 | `L2-infra/components/session-boundary-guard/` | before_tool_call 插件：匹配 sessions_send/sessions_spawn(visible)，目标 agent:main:dashboard:* → requireApproval/block（fail-closed 15s）；纯逻辑 core.js 零依赖可单测 |
| 审计日志 | `~/.openclaw/state/session-boundary-guard.jsonl` | 每次拦截记录来源/目标/工具/决策（ts/sourceSessionKey/toolName/targetSessionKey/decision/mode），反哺 delivery-quality |

> 放行路径：sessions_spawn 普通 subagent（旁路排查唯一合法路径）、resume 自己 child、cron/wecom 会话投递、conversations_send 外部渠道。状态：✅ 已上线（2026-11-03）。

## L2 — Prompt 治理（ADR-035 纵切层）

| 资产 | 路径 | 职责 |
|---|---|---|
| ADR-035 决策 | `docs/knowledge-base/by-category/project-experience/adr/ADR-202610-035-prompt-rule-system.md` | Prompt 规则为贯穿 L0~L4 的正交纵切层；P0-P3 四级 + 规则即代码/指令边界 |
| P1 通用应答契约 | `L2-infra/prompts/answer-spec-base.md` | 证据分级强制时间戳、数据时效/降级、claim-引文绑定、溯源链、交付自检（v1.2） |
| P1 输出格式契约 | `L2-infra/prompts/format-spec-base.md` | 报告型统一信封 F1-F5(H1/元信息/数据基准/§0溯源/质量信号)+report/receipt判定(v1.0) |
| P2 项目域契约 | `L3-business/prompts/project-answer-spec.md` | 项目/进度/风险维度合格判据（v1.2，跨域机制直接适用 P1） |
| P2 合同域契约 | `L3-business/prompts/contract-answer-spec.md` | 合同主体/金额/节点/风险维度合格判据（v1.2） |
| P2 产品域契约 | `L4-proprietary/prompts/product-answer-spec.md` | 产品/需求/文档出处维度合格判据（v1.2） |
| 应答契约校验器 | `L2-infra/prompts/tools/check_answer_contract.py` | 确定性 fail-closed：内容(时间戳/溯源/降级)+格式(信封F1-F5)双层校验，被12 SKILL闸门调用 |
| 黄金基准测试 | `L2-infra/prompts/tests/run_tests.sh` | 2 合规必 PASS / 2 违规必 BLOCK + guard 单测；pre-commit 自动运行防门禁退化 |
| 运行时交付守卫 | `hooks/answer-contract-guard/` | message:sent 审计携带证据标记的交付，写 answer-contract-audit.log；只观察不拦截 |
| 交付质量反馈库 | `L2-infra/components/delivery-quality/feedback.jsonl` | 默认记录 Rex 交付纠正（record.py），git-tracked JSONL；6 维度/域/严重度结构化 |
| 反馈即时 review | `L2-infra/components/delivery-quality/review.py` | 反馈确认后即时触发(事件驱动,无cron)：聚类+复发根因(≥2)+高危单次，只读报告反哺 P2/fixture/KB |

> 12 个 SKILL 引用校验器：9 个分析类强制闸门 + 3 个作用域受限（system-health-check / fin-l4 / role-library，仅约束报告结论、豁免操作回执）。规则即代码（CHECK_RULES）保留在代码层；纯工具型 skill（PDF/OCR/DAG/UI/数据源/PPT 渲染）不挂硬门以防误拦。

## 文档资产

| 类别 | 数量 | 来源 |
|---|---|---|
| ADR（架构决策记录） | 32 | `docs/knowledge-base/**` |
| ADR（架构目录） | 9 | `docs/architecture/adr/` |
| EXP（经验卡片） | 32 | `docs/knowledge-base/**` |
| 模板 | 4 | `docs/knowledge-base/templates/` |

### ADR 清单（知识库）

| 文件 | 状态 |
|---|---|
| [`ADR-202608-001-four-layer-architecture`](../knowledge-base/by-category/project-experience/adr/ADR-202608-001-four-layer-architecture.md) | accepted |
| [`ADR-202608-002-knowledge-base-three-dimensions`](../knowledge-base/by-category/project-experience/adr/ADR-202608-002-knowledge-base-three-dimensions.md) | accepted |
| [`ADR-202608-003-knowledge-base-evolution-path`](../knowledge-base/by-category/project-experience/adr/ADR-202608-003-knowledge-base-evolution-path.md) | accepted |
| [`ADR-202608-004-observability-adapter`](../knowledge-base/by-category/project-experience/adr/ADR-202608-004-observability-adapter.md) | accepted |
| [`ADR-202608-005-credential-management`](../knowledge-base/by-category/project-experience/adr/ADR-202608-005-credential-management.md) | accepted |
| [`ADR-202608-006-persistence-adapter`](../knowledge-base/by-category/project-experience/adr/ADR-202608-006-persistence-adapter.md) | accepted |
| [`ADR-202608-007-config-management`](../knowledge-base/by-category/project-experience/adr/ADR-202608-007-config-management.md) | accepted |
| [`ADR-202608-008-tool-policy-governance`](../knowledge-base/by-category/project-experience/adr/ADR-202608-008-tool-policy-governance.md) | accepted |
| [`ADR-202608-009-memory-embedding-provider`](../knowledge-base/by-category/project-experience/adr/ADR-202608-009-memory-embedding-provider.md) | accepted |
| [`ADR-202608-010-knowledge-base-tooling`](../knowledge-base/by-category/project-experience/adr/ADR-202608-010-knowledge-base-tooling.md) | accepted |
| [`ADR-202608-011-unified-error-contract`](../knowledge-base/by-category/project-experience/adr/ADR-202608-011-unified-error-contract.md) | accepted |
| [`ADR-202608-012-agent-runtime-as-variable`](../knowledge-base/by-category/project-experience/adr/ADR-202608-012-agent-runtime-as-variable.md) | accepted |
| [`ADR-202608-013-session-lifecycle-management`](../knowledge-base/by-category/project-experience/adr/ADR-202608-013-session-lifecycle-management.md) | accepted |
| [`ADR-202608-014-error-auto-handling`](../knowledge-base/by-category/project-experience/adr/ADR-202608-014-error-auto-handling.md) | accepted |
| [`ADR-202608-015-dynamic-compaction-model-routing`](../knowledge-base/by-category/project-experience/adr/ADR-202608-015-dynamic-compaction-model-routing.md) | accepted |
| [`ADR-202608-016-office-document-generation`](../knowledge-base/by-category/project-experience/adr/ADR-202608-016-office-document-generation.md) | accepted |
| [`ADR-202608-017-bangcle-ppt-template`](../knowledge-base/by-category/project-experience/adr/ADR-202608-017-bangcle-ppt-template.md) | accepted |
| [`ADR-202608-018-context-management`](../knowledge-base/by-category/project-experience/adr/ADR-202608-018-context-management.md) | accepted |
| [`ADR-202608-019-sandbox-isolation`](../knowledge-base/by-category/project-experience/adr/ADR-202608-019-sandbox-isolation.md) | accepted |
| [`ADR-202608-020-model-scheduling`](../knowledge-base/by-category/project-experience/adr/ADR-202608-020-model-scheduling.md) | accepted |
| [`ADR-202608-021-system-backup`](../knowledge-base/by-category/project-experience/adr/ADR-202608-021-system-backup.md) | accepted |
| [`ADR-202608-022-bdms-delivery-center`](../knowledge-base/by-category/project-experience/adr/ADR-202608-022-bdms-delivery-center.md) | accepted |
| [`ADR-202609-018-sales-contract-approval`](../knowledge-base/by-category/project-experience/adr/ADR-202609-018-sales-contract-approval.md) | accepted |
| [`ADR-202609-023-ocr-digitalization`](../knowledge-base/by-category/project-experience/adr/ADR-202609-023-ocr-digitalization.md) | accepted |
| [`ADR-202609-024-session-isolation-sharing`](../knowledge-base/by-category/project-experience/adr/ADR-202609-024-session-isolation-sharing.md) | accepted |
| [`ADR-202609-025-delivery-management-framework`](../knowledge-base/by-category/project-experience/adr/ADR-202609-025-delivery-management-framework.md) | accepted |
| [`ADR-202609-026-personal-finance-framework-L3`](../knowledge-base/by-category/project-experience/adr/ADR-202609-026-personal-finance-framework-L3.md) | accepted |
| [`ADR-202609-027-fin-l4-system-design`](../knowledge-base/by-category/project-experience/adr/ADR-202609-027-fin-l4-system-design.md) | accepted |
| [`ADR-202609-028-l0-installation-layer`](../knowledge-base/by-category/project-experience/adr/ADR-202609-028-l0-installation-layer.md) | accepted |
| [`ADR-202609-029-l3-office-business-dimension`](../knowledge-base/by-category/project-experience/adr/ADR-202609-029-l3-office-business-dimension.md) | accepted |
| [`ADR-202610-035-prompt-rule-system`](../knowledge-base/by-category/project-experience/adr/ADR-202610-035-prompt-rule-system.md) | accepted |
| [`ADR-202611-036-session-boundary-guard`](../knowledge-base/by-category/project-experience/adr/ADR-202611-036-session-boundary-guard.md) | accepted |

### ADR 清单（架构目录）

| 文件 | 状态 |
|---|---|
| [`ADR-202609-030-fin-l4-split-l3-l4`](../architecture/adr/ADR-202609-030-fin-l4-split-l3-l4.md) | accepted |
| [`ADR-202609-031-contract-approval-l3-l4-boundary`](../architecture/adr/ADR-202609-031-contract-approval-l3-l4-boundary.md) | accepted |
| [`ADR-202610-032-context-overflow-auto-recovery`](../architecture/adr/ADR-202610-032-context-overflow-auto-recovery.md) | accepted |
| [`ADR-202610-033-web-ui-design-system`](../architecture/adr/ADR-202610-033-web-ui-design-system.md) | accepted |
| [`ADR-202610-034-workspace-temp-cleanup`](../architecture/adr/ADR-202610-034-workspace-temp-cleanup.md) | accepted |
| [`ADR-202610-035-prompt-rule-system`](../architecture/adr/ADR-202610-035-prompt-rule-system.md) | accepted |
| [`ADR-202611-037-capability-routing-orchestration-layer`](../architecture/adr/ADR-202611-037-capability-routing-orchestration-layer.md) | accepted |
| [`ADR-202612-038-pdl-cpr-l3-l4-split`](../architecture/adr/ADR-202612-038-pdl-cpr-l3-l4-split.md) | accepted |
| [`ADR-202612-039-knowledge-system-reconciliation`](../architecture/adr/ADR-202612-039-knowledge-system-reconciliation.md) | accepted |

### 经验卡片清单

| 文件 | 状态 |
|---|---|
| [`EXP-20260821-001-tavily-tools-also-allow`](../knowledge-base/by-category/project-experience/correct/EXP-20260821-001-tavily-tools-also-allow.md) | active |
| [`EXP-20260821-002-github-file-credential-helper`](../knowledge-base/by-category/project-experience/correct/EXP-20260821-002-github-file-credential-helper.md) | active |
| [`EXP-20260821-003-compaction-model-delegation`](../knowledge-base/by-category/project-experience/correct/EXP-20260821-003-compaction-model-delegation.md) | superseded |
| [`EXP-20260822-004-context-window-empirical-probe`](../knowledge-base/by-category/project-experience/correct/EXP-20260822-004-context-window-empirical-probe.md) | active |
| [`EXP-20260822-005-cron-delivery-pollutes-status`](../knowledge-base/by-category/project-experience/correct/EXP-20260822-005-cron-delivery-pollutes-status.md) | active |
| [`EXP-20260822-006-wecom-aibot-cannot-push-proactively`](../knowledge-base/by-category/project-experience/correct/EXP-20260822-006-wecom-aibot-cannot-push-proactively.md) | active |
| [`EXP-20260823-007-plugin-declares-compat-but-imports-missing-sdk-subpath`](../knowledge-base/by-category/project-experience/correct/EXP-20260823-007-plugin-declares-compat-but-imports-missing-sdk-subpath.md) | active |
| [`EXP-20260823-008-kb-phase3-evaluation`](../knowledge-base/by-category/project-experience/correct/EXP-20260823-008-kb-phase3-evaluation.md) | active |
| [`EXP-20260823-009-review-selective-citation-and-drift-taxonomy`](../knowledge-base/by-category/project-experience/correct/EXP-20260823-009-review-selective-citation-and-drift-taxonomy.md) | active |
| [`EXP-20260823-010-heuristics-instead-of-evidence`](../knowledge-base/by-category/project-experience/correct/EXP-20260823-010-heuristics-instead-of-evidence.md) | active |
| [`EXP-20260824-011-catalog-is-not-entitlement`](../knowledge-base/by-category/project-experience/correct/EXP-20260824-011-catalog-is-not-entitlement.md) | active |
| [`EXP-20260824-012-kb-phase3-readiness`](../knowledge-base/by-category/project-experience/correct/EXP-20260824-012-kb-phase3-readiness.md) | active |
| [`EXP-20260901-018-ppt-capability-deep-research`](../knowledge-base/by-category/project-experience/correct/EXP-20260901-018-ppt-capability-deep-research.md) | active |
| [`EXP-20260902-001-contract-approval-skill`](../knowledge-base/by-category/project-experience/correct/EXP-20260902-001-contract-approval-skill.md) | — |
| [`EXP-20260903-001-ocr-coordinate-system`](../knowledge-base/by-category/project-experience/correct/EXP-20260903-001-ocr-coordinate-system.md) | active |
| [`EXP-20260903-002-audit-scope-filter`](../knowledge-base/by-category/project-experience/correct/EXP-20260903-002-audit-scope-filter.md) | active |
| [`EXP-20260903-006-dms-framework-phase1`](../knowledge-base/by-category/project-experience/correct/EXP-20260903-006-dms-framework-phase1.md) | — |
| [`EXP-20260903-007-dms-framework-phase2`](../knowledge-base/by-category/project-experience/correct/EXP-20260903-007-dms-framework-phase2.md) | — |
| [`EXP-20260903-008-dms-framework-phase3`](../knowledge-base/by-category/project-experience/correct/EXP-20260903-008-dms-framework-phase3.md) | — |
| [`EXP-20260903-009-dms-framework-phase4`](../knowledge-base/by-category/project-experience/correct/EXP-20260903-009-dms-framework-phase4.md) | — |
| [`EXP-20260903-010-dms-framework-l3-complete`](../knowledge-base/by-category/project-experience/correct/EXP-20260903-010-dms-framework-l3-complete.md) | — |
| [`EXP-20260915-013-double-entry-bookkeeping-for-family`](../knowledge-base/by-category/project-experience/correct/EXP-20260915-013-double-entry-bookkeeping-for-family.md) | active |
| [`EXP-20260915-014-decimal-precision-finance`](../knowledge-base/by-category/project-experience/correct/EXP-20260915-014-decimal-precision-finance.md) | active |
| [`EXP-20260915-015-bank-statement-import-4-formats`](../knowledge-base/by-category/project-experience/correct/EXP-20260915-015-bank-statement-import-4-formats.md) | active |
| [`EXP-20260915-016-web-ui-component-library`](../knowledge-base/by-category/project-experience/correct/EXP-20260915-016-web-ui-component-library.md) | active |
| [`EXP-20260915-020-dms-module-registry-capability`](../knowledge-base/by-category/project-experience/correct/EXP-20260915-020-dms-module-registry-capability.md) | — |
| [`EXP-20260915-021-dms-state-machine-capability`](../knowledge-base/by-category/project-experience/correct/EXP-20260915-021-dms-state-machine-capability.md) | — |
| [`EXP-20260915-022-dms-raci-capability`](../knowledge-base/by-category/project-experience/correct/EXP-20260915-022-dms-raci-capability.md) | — |
| [`EXP-20260915-023-dms-event-bus-capability`](../knowledge-base/by-category/project-experience/correct/EXP-20260915-023-dms-event-bus-capability.md) | — |
| [`EXP-20260915-024-dms-cli-usage-guide`](../knowledge-base/by-category/project-experience/correct/EXP-20260915-024-dms-cli-usage-guide.md) | — |
| [`EXP-20260915-025-dms-best-practices`](../knowledge-base/by-category/project-experience/correct/EXP-20260915-025-dms-best-practices.md) | — |
| [`EXP-20261003-001-48h-ops-retrospective`](../knowledge-base/by-category/project-experience/correct/EXP-20261003-001-48h-ops-retrospective.md) | active |

## 仓库资产

| 项 | 值 |
|---|---|
| Remote | https://github.com/RenLimin/openclaw-v5.0.git |
| HEAD | `b16b46b4` |
| Commit 数 | 1279 |

**不入版本控制**（见 `.gitignore`）：`MEMORY.md` · `memory/` · `skills/` · `business/*/logs/`

---

## L2 / L3 / L4 组件资产

### L2 基础设施

| 组件 | Python 模块 | 文档 | 测试 | 路径 |
|---|---|---|---|---|
| `ai-knowledge-base` | 119 | 38 | 28 | `L2-infra/components/ai-knowledge-base` |
| `backup` | 0 | 0 | 0 | `L2-infra/components/backup` |
| `browser-automation` | 5 | 0 | 3 | `L2-infra/components/browser-automation` |
| `capability-router` | 15 | 0 | 7 | `L2-infra/components/capability-router` |
| `config` | 32 | 0 | 13 | `L2-infra/components/config` |
| `context-guardian` | 0 | 0 | 0 | `L2-infra/components/context-guardian` |
| `context-management` | 8 | 0 | 3 | `L2-infra/components/context-management` |
| `credentials` | 6 | 0 | 3 | `L2-infra/components/credentials` |
| `delivery-quality` | 3 | 0 | 1 | `L2-infra/components/delivery-quality` |
| `gateway-safety` | 4 | 0 | 1 | `L2-infra/components/gateway-safety` |
| `knowledge-base` | 22 | 0 | 9 | `L2-infra/components/knowledge-base` |
| `logs` | 5 | 0 | 1 | `L2-infra/components/logs` |
| `maintenance` | 3 | 0 | 1 | `L2-infra/components/maintenance` |
| `memory-embedding` | 3 | 0 | 1 | `L2-infra/components/memory-embedding` |
| `memory-promotion-gate` | 8 | 0 | 6 | `L2-infra/components/memory-promotion-gate` |
| `model-scheduling` | 29 | 0 | 13 | `L2-infra/components/model-scheduling` |
| `observability` | 14 | 0 | 4 | `L2-infra/components/observability` |
| `ocr-digitalization` | 24 | 0 | 7 | `L2-infra/components/ocr-digitalization` |
| `office-generation` | 16 | 0 | 6 | `L2-infra/components/office-generation` |
| `persistence` | 8 | 0 | 1 | `L2-infra/components/persistence` |
| `sandbox` | 9 | 0 | 1 | `L2-infra/components/sandbox` |
| `scheduler-guard` | 6 | 1 | 4 | `L2-infra/components/scheduler-guard` |
| `session-boundary-guard` | 0 | 0 | 0 | `L2-infra/components/session-boundary-guard` |
| `session-isolation` | 17 | 0 | 6 | `L2-infra/components/session-isolation` |
| `session-recovery` | 13 | 0 | 5 | `L2-infra/components/session-recovery` |
| `system-governor` | 20 | 0 | 6 | `L2-infra/components/system-governor` |
| `tool-policy` | 0 | 0 | 0 | `L2-infra/components/tool-policy` |
| `web-common` | 14 | 4 | 2 | `L2-infra/components/web-common` |
| `wecom-ax-collector` | 8 | 0 | 4 | `L2-infra/components/wecom-ax-collector` |
| `workspace-temp-cleanup` | 5 | 0 | 1 | `L2-infra/components/workspace-temp-cleanup` |

### L3 通用业务

| 组件 | Python 模块 | 文档 | 测试 | 路径 |
|---|---|---|---|---|
| `contract-approval` | 0 | 0 | 0 | `L3-business/components/contract-approval` |
| `contract-management` | 32 | 13 | 15 | `L3-business/components/contract-management` |
| `delivery-management-framework` | 40 | 0 | 10 | `L3-business/components/delivery-management-framework` |
| `dms-framework` | 50 | 0 | 17 | `L3-business/components/dms-framework` |
| `finance-engine` | 25 | 0 | 8 | `L3-business/components/finance-engine` |
| `office-business` | 0 | 0 | 0 | `L3-business/components/office-business` |
| `personal-health-engine` | 0 | 0 | 0 | `L3-business/components/personal-health-engine` |
| `personal-health-management` | 30 | 0 | 7 | `L3-business/components/personal-health-management` |

### L4 专有业务

| 组件 | Python 模块 | 文档 | 测试 | 路径 |
|---|---|---|---|---|
| `bangcle-contract` | 156 | 77 | 3 | `L4-proprietary/components/bangcle-contract` |
| `bangcle-ppt` | 32 | 0 | 6 | `L4-proprietary/components/bangcle-ppt` |
| `bdms` | 195 | 34 | 54 | `L4-proprietary/components/bdms` |
| `cissp-trainer` | 24 | 0 | 9 | `L4-proprietary/components/cissp-trainer` |
| `customer-delivery-intelligence` | 28 | 9 | 5 | `L4-proprietary/components/customer-delivery-intelligence` |
| `customer-project-register` | 29 | 0 | 8 | `L4-proprietary/components/customer-project-register` |
| `delivery-center` | 81 | 0 | 16 | `L4-proprietary/components/delivery-center` |
| `fin-l4` | 56 | 0 | 14 | `L4-proprietary/components/fin-l4` |
| `office-contract` | 14 | 0 | 3 | `L4-proprietary/components/office-contract` |
| `product-kb` | 20 | 20 | 7 | `L4-proprietary/components/product-kb` |
| `revenue-recognition` | 21 | 0 | 0 | `L4-proprietary/components/revenue-recognition` |

---

## L2 / L3 / L4 已建设完成组件（自动登记）

> 由 `gen_asset_inventory.discover_completed_components()` 全盘扫描，
> 完成判据：含 OPERATIONS/VERIFICATION/STATUS 证据，或 README + 实质代码。当前 48 个。

### L2 基础设施

| 名称 | 描述 | 路径 | 完成证据 |
|---|---|---|---|
| AI Knowledge Base (ai-knowledge-base) | [ADR-202612-039](../../../docs/architecture/adr/ADR-20261... | `L2-infra/components/ai-knowledge-base` | `OPERATIONS-v1.0.md`, `VERIFICATION-HOTFIX-ingest-update-semantics-v1.0.md`, `VERIFICATION-HOTFIX-serve-import-v1.0.md` |
| backup | — | `L2-infra/components/backup` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| browser-automation | — | `L2-infra/components/browser-automation` | `VERIFICATION-v1.0.md`, `VERIFICATION-v2.0.md`, `VERIFICATION-v3.0.md` |
| capability-router — 能力路由与编排层 | L2 基础设施组件：从「有能力目录/注册表/执行引擎」走到「知道该用哪个、怎么串起来」。 | `L2-infra/components/capability-router` | `VERIFICATION-v1.0.md` |
| config | — | `L2-infra/components/config` | `OPERATIONS-v1.0.md`, `VERIFICATION-HOTFIX-safe-commit-robustness-v1.0.md`, `VERIFICATION-RELEASE-GATE-v1.0.md` |
| context-guardian（修复版） | 文档：PRD-v1.0 / DESIGN-OUTLINE-v1.0 / DESIGN-DETAIL-v1.0 / ... | `L2-infra/components/context-guardian` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| context-management | — | `L2-infra/components/context-management` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| credentials | — | `L2-infra/components/credentials` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| delivery-quality：交付质量反馈闭环 | 把 Rex 对交付结果的**问题反馈/纠正**默认沉淀为结构化记录，定期聚类 review，把复发/高危问题反哺到... | `L2-infra/components/delivery-quality` | `VERIFICATION-v1.0.md` |
| gateway-safety | — | `L2-infra/components/gateway-safety` | `VERIFICATION-v1.0.md` |
| knowledge-base — 通用知识库组件 | 模型不可用时自动降级为 MockEmbedder，不影响系统可用性。 | `L2-infra/components/knowledge-base` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md`, `VERIFICATION-xref-weaving-v1.0.md` |
| logs | ✅ 已实现（聚合器核心可用）；日志查询 DSL、轮转策略为演进方向，尚未实现。 | `L2-infra/components/logs` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| maintenance | 返回退出码 0 = 健康，非 0 = 存在问题。 | `L2-infra/components/maintenance` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| memory-embedding — 内存嵌入计算组件 | 模型不可用时自动降级到 MockEmbedder（基于文本哈希的伪向量），保证系统可用但检索质量下降。 | `L2-infra/components/memory-embedding` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| memory-promotion-gate — 记忆晋升门禁 | 高风险候选只输出待确认清单。 | `L2-infra/components/memory-promotion-gate` | `VERIFICATION-v1.0.md`, `VERIFICATION-v1.1.md` |
| model-scheduling — 智能模型调度组件 | 综合模型/供应商调度系统。参考 9router / OpenRouter / Portkey 业界最佳实践。 | `L2-infra/components/model-scheduling` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md`, `VERIFICATION-v1.1.md` |
| observability | — | `L2-infra/components/observability` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| ocr-digitalization — OCR 文档数字化组件 | 1. **表格结构还原**：接入 PP-Structure，识别表格行列并输出结构化数据 | `L2-infra/components/ocr-digitalization` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| office-generation | — | `L2-infra/components/office-generation` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| 持久化适配 (L2 基础设施组件) | — | `L2-infra/components/persistence` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| sandbox | — | `L2-infra/components/sandbox` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| scheduler-guard — 调度资产守卫 | 防止「脚本写好了但从未被调度」这类静默失败。 | `L2-infra/components/scheduler-guard` | `VERIFICATION-v1.0.md`, `VERIFICATION-v1.1.md` |
| session-boundary-guard — 会话边界护栏 | 判据：sessionKey 前缀（稳定契约，不查询实时状态）—— | `L2-infra/components/session-boundary-guard` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| L2 会话隔离组件 (session-isolation) | 统一的会话隔离与编排组件，提供**任务卡协议 + 共享状态 + 事件日志 + 任务调度**四大能力。 | `L2-infra/components/session-isolation` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| session-recovery — 会话失败自动重试与断点记忆（v1.2 SQLite） | 走**条件 UPDATE**，归属不匹配 rowcount=0 → exit 2 拒绝，绝不写入。 | `L2-infra/components/session-recovery` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| system-governor | — | `L2-infra/components/system-governor` | `OPERATIONS-system-governor-v1.0.md`, `VERIFICATION-system-governor-v1.0.md` |
| tool-policy | — | `L2-infra/components/tool-policy` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| 🧩 Web Common — L2 通用 Web UI 组件库 | 1. **零依赖**：仅 Jinja2 + FastAPI，不引入 React/Vue 等前端框架 | `L2-infra/components/web-common` | `OPERATIONS-v1.0.md`, `OPERATIONS-v2.0.md`, `VERIFICATION-v1.0.md` |
| wecom-ax-collector | — | `L2-infra/components/wecom-ax-collector` | `VERIFICATION-v1.0.md` |
| workspace-temp-cleanup | — | `L2-infra/components/workspace-temp-cleanup` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
### L3 通用业务

| 名称 | 描述 | 路径 | 完成证据 |
|---|---|---|---|
| contract-approval | 1. 合同扫描件 → OCR 识别 | `L3-business/components/contract-approval` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| contract-management | — | `L3-business/components/contract-management` | `OPERATIONS-v1.0.md`, `VERIFICATION-clause-article-position-v1.3.md`, `VERIFICATION-contract-effectiveness-v1.4.md` |
| delivery-management-framework | — | `L3-business/components/delivery-management-framework` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| DMS-Framework | L3 通用交付管理框架 — 框架引擎 + 通用模块 + 知识库 + L4 继承机制。 | `L3-business/components/dms-framework` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| Finance Engine — L3 通用理财引擎 | L3 通用业务层组件：纯函数式理财计算引擎，不持有数据、不访问 DB、不做持久化。 | `L3-business/components/finance-engine` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| office-business | — | `L3-business/components/office-business` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| personal-health-management | — | `L3-business/components/personal-health-management` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
### L4 专有业务

| 名称 | 描述 | 路径 | 完成证据 |
|---|---|---|---|
| bangcle-contract | — | `L4-proprietary/components/bangcle-contract` | `OPERATIONS-v1.0.md`, `VERIFICATION-acceptance-email-reachability-v1.21.md`, `VERIFICATION-advance-retro-task-anchor-v1.17.md` |
| Bangcle PPT 模板系统 | 基于梆梆安全官方 VI 规范的 PPT 模板生成系统，提供 DSL + 模板引擎 + 34 个预置模板，一键生成符... | `L4-proprietary/components/bangcle-ppt` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| BDMS — Bangcle 交付管理系统 | — | `L4-proprietary/components/bdms` | `OPERATIONS-RA-NODEP-TWOSTAGE-v1.0.md`, `OPERATIONS-RA-NODEP-TWOSTAGE-v1.1.md`, `OPERATIONS-REVENUE-ANALYSIS-WEB-v1.1.md` |
| CISSP Trainer — CISSP 学习系统 v2 | 1. **安全基础入门** — 域 1、2 达到 50% 掌握度 | `L4-proprietary/components/cissp-trainer` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| customer-delivery-intelligence | — | `L4-proprietary/components/customer-delivery-intelligence` | `OPERATIONS-customer-delivery-intelligence-v1.0.md`, `VERIFICATION-customer-delivery-intelligence-v1.0.md` |
| customer-project-register | — | `L4-proprietary/components/customer-project-register` | `VERIFICATION-v1.0.md` |
| BDMS — 交付月报系统 (Delivery Report Management System) | BDMS (Bangcle Delivery Monthly Statement) — 面向交付团队的自动化月报生... | `L4-proprietary/components/delivery-center` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| fin-l4 | 基于 OpenClaw L4 专有业务层架构，继承 L3 六大财务通用引擎 | `L4-proprietary/components/fin-l4` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| Office 合同审批模块 (OFC-001) | 面向企业 Office 场景的销售合同审批全流程管理，覆盖从合同起草到归档的完整生命周期。 | `L4-proprietary/components/office-contract` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |
| Bangcle 产品/服务知识库 | L4 专有业务模块，提供 Bangcle 产品知识库，支持合同标的比对、产品知识问答、产品对比等功能。 | `L4-proprietary/components/product-kb` | `OPERATIONS-v1.0.md`, `VERIFICATION-identity-p1-v1.0.md`, `VERIFICATION-identity-p3-v1.0.md` |
| Revenue Recognition — 确收管理模块 | 自动化确收报表生成系统。从手工 Excel 报表读取计划确收底稿和预算执行数据，经 SQLite 存储、计算引擎汇... | `L4-proprietary/components/revenue-recognition` | `OPERATIONS-v1.0.md`, `VERIFICATION-v1.0.md` |

#### BDMS 内部结构

| 部分 | 内容 |
|---|---|
| Web 层 | `src/bdms/web/`：`main.py`（入口/侧栏配置）·`api.py`·`api_v2.py`（REST，后端 API 已覆盖全部工作流）·`templates/`（index/report/revenue/revenue_compare/master_data/dashboard/settings/base 等）·`static/`（css/js/img） |
| 业务模块 | `src/bdms/modules/`：`delivery_report`（交付月报）·`revenue`（确收）·`dashboard`（看板）·`master_data`（基础数据）·`contract_management`·`profit_management`·`project_management`·`integration`·`settings` |
| 基础设施 | `src/bdms/core/`·`cli/`·`security.py`（访问控制） |
| 原型 | `prototype/bdms-ui-prototype.html`（UI/视觉定稿基准，真实页面对照重建） |
| 设计文档 | `PRD/设计大纲/8 份详细设计/实施计划/操作手册/验证` v2.1；重建方案 `DESIGN-OUTLINE-BDMS-REBUILD-v1.0.md` |
| 回滚 | `backups/pre-rebuild-20261101/`（重建前完整前端快照）；`data/backups/`（DB 周期备份） |

> 演进路线见 [架构文档 §6 演进路线](./00-system-architecture.md#6-演进路线)。

---

## 能力注册表（Capability Registry）

已建能力的**唯一权威索引**。动手前必须先查：
```bash
python3 L2-infra/components/config/capability-registry/capability_registry.py --query <关键词>
```

> 维护：`L2-infra/components/config/capability-registry/registry.yaml`
> 门禁：pre-commit `--check --staged`（重复家族脚本命中即阻断并指出权威入口）

**共 116 项能力**（更新于 2026-12-29）

| 能力 ID | 名称 | 类型 | 层 | 权威入口 |
|---|---|---|---|---|
| `ai-knowledge-base` | AI 知识库（多 agent 实例 + 导入 + 业务本体 + 反馈回流） | service | L2 | `python3 L2-infra/components/ai-knowledge-base/cli/main.py` |
| `backup` | 备份（SQLite 加密 / 官方全量） | — | L2 | `bash L2-infra/components/backup/backup.sh --daily` |
| `browser-automation` | 浏览器自动化基础设施（隔离 Chrome 幂等管理 + 批处理会话复用） | — | L2 | `python3 L2-infra/components/browser-automation/scripts/ensure_chrome.py ensure` |
| `config` | 配置管理（快照/审计/hook 安装/版本变更门禁） | — | L2 | `bash L2-infra/components/config/config.sh apply` |
| `context-guardian` | 上下文守护（插件） | — | L2 | `node --test L2-infra/components/context-guardian/tests/test_core.js` |
| `feedback-guard` | 反馈规范守护（插件，RUN-RULES v2.1 §一·b 落地） | — | L2 | `node --test L2-infra/plugins/feedback-guard/tests/` |
| `context-management` | 上下文管理（窗口探测 / 子代理守护 / 压缩健康门禁） | — | L2 | `python3 L2-infra/components/context-management/probe_context_window.py` |
| `credentials` | 凭据管理（扫描 / 审计 / GitHub 同步） | — | L2 | `bash L2-infra/components/credentials/credentials.sh audit` |
| `delivery-quality` | 交付质量反馈（记录 / 评审） | — | L2 | `python3 L2-infra/components/delivery-quality/record.py --domain <d> --dimension <d> --severit...` |
| `gateway-safety` | 网关安全（安全重启 / 预检守卫） | — | L2 | `bash L2-infra/components/gateway-safety/scripts/safe_restart.sh` |
| `knowledge-base` | 知识库（索引 / 检索 / 重建） | tool | L2 | `python3 L2-infra/components/knowledge-base/kb_index.py --query <关键词>` |
| `logs` | 日志收集（骨架，由 observability 代理） | — | L2 | `L2-infra/components/logs/ (骨架；日志收集走 observability)` |
| `maintenance` | 维护（记忆维护 / 仓库健康） | — | L2 | `bash L2-infra/scripts/maintenance/memory_maintenance.sh` |
| `memory-embedding` | 记忆与嵌入（openclaw memory） | service | L2 | `openclaw memory search <关键词>` |
| `product-kb-embedding` | 本地按需 embedding（llama-server + embeddinggemma-300m） | service | L4 | `L4-proprietary/components/product-kb/scripts/ensure_embedding.sh start` |
| `model-scheduling` | 模型调度（配额 / 恢复 / 路由 / 错峰限流） | — | L2 | `python3 L2-infra/components/model-scheduling/scripts/check_quota_and_restore.py --detail` |
| `observability` | 可观测性（网关看门狗 / channel 恢复 / 网络定责探针） | — | L2 | `bash L2-infra/components/observability/gateway_watchdog.sh` |
| `ocr-digitalization` | OCR 文档数字化（扫描件/图片 → 文本 + 签名印章检测） | — | L2 | `python3 L2-infra/components/ocr-digitalization/scripts/ocr_main.py --help` |
| `office-generation` | Office 文档生成（Excel / PPT / Word） | — | L2 | `python3 -c "from office_engine import OfficeDocument; print('OK')"  # 库接口，工作目录需含 L2-infra/com...` |
| `persistence` | 持久化（SQLite 迁移 / schema） | — | L2 | `python3 -c "import L2-infra.components.persistence.migration as m; print('OK')"  # 或 python3 ...` |
| `sandbox` | 沙箱（隔离执行 / 健康检查） | — | L2 | `python3 L2-infra/components/sandbox/scripts/cli.py --help` |
| `scheduler-guard` | 调度守卫（LaunchAgent 审计） | — | L2 | `python3 L2-infra/components/scheduler-guard/audit.py` |
| `session-boundary-guard` | 会话边界守卫（插件） | — | L2 | `node --test L2-infra/components/session-boundary-guard/tests/` |
| `session-isolation` | 会话隔离（task/state/event-log） | — | L2 | `python3 L2-infra/components/session-isolation/scripts/cli.py --health` |
| `session-recovery` | 会话恢复（task_tracker / 断点重试） | — | L2 | `python3 L2-infra/components/session-recovery/scripts/task_tracker.py current --json` |
| `system-governor` | 系统治理（审计 P1~P6 / 归位） | — | L2 | `python3 L2-infra/components/system-governor/scripts/governor.py audit` |
| `tool-policy` | 工具策略（审计 / 健康） | — | L2 | `bash L2-infra/components/tool-policy/tool_policy_audit.sh` |
| `web-common` | Web 通用（FastAPI 应用基座） | — | L2 | `python3 -m uvicorn bdms.web.main:app --host 127.0.0.1 --port 8000` |
| `workspace-temp-cleanup` | 工作区临时文件清理 | — | L2 | `python3 L2-infra/components/workspace-temp-cleanup/scripts/tempcleanctl.py dry-run` |
| `wecom-ax-collector` | 企业微信 macOS AX 采集（只读无障碍，零注入） | — | L2 | `python3 L2-infra/components/wecom-ax-collector/scripts/wecom_collector.py --config L2-infra/c...` |
| `memory-promotion-gate` | 记忆晋升门禁（dreaming 死锁旁路 / 召回信号累积） | — | L2 | `python3 L2-infra/components/memory-promotion-gate/scripts/promote.py --dry-run` |
| `capability-router` | 能力路由（意图检索/注入编排，P0→P4 全闭环） | — | L2 | `python3 L2-infra/components/capability-router/scripts/router.py` |
| `contract-approval` | 合同审批（L3 纯逻辑核心） | — | L3 | `python3 -c "from contract_approval import *; print('OK')"` |
| `contract-management` | 合同管理（解析 / 审查 / 风险扫描 / 本体适配） | — | L3 | `python3 L3-business/components/contract-management/contract_management/contract_auditor.py` |
| `delivery-management-framework` | 交付管理框架（DMS CLI） | — | L3 | `python3 L3-business/components/delivery-management-framework/dms_cli.py --help` |
| `dms-framework` | DMS 框架（成员/项目/Web UI） | — | L3 | `python3 L3-business/components/dms-framework/dms.py --help` |
| `finance-engine` | 财务引擎（记账/贷款/保险） | — | L3 | `python3 -c "from finance_engine import *; print('OK')"` |
| `personal-health-engine` | 健康引擎（评分/生命体征） | — | L3 | `python3 -c "from personal_health_engine import *; print('OK')"` |
| `personal-health-management` | 健康管理（档案/体检/仓储） | — | L3 | `python3 -c "from personal_health_management import *; print('OK')"` |
| `office-business` | 办公业务（模板/角色/知识库） | — | L3 | `cat L3-business/components/office-business/templates/index.json \| python3 -m json.tool` |
| `bangcle-contract` | 合同智能审查（contractctl） | workflow | L4 | `python3 L4-proprietary/components/bangcle-contract/cli/contractctl.py --help` |
| `bangcle-ppt` | Bangcle PPT 模板系统 | — | L4 | `node L4-proprietary/components/bangcle-ppt/pptx-automizer/build_final.cjs` |
| `bdms` | BDMS 交付管理系统（Web + 数据库） | — | L4 | `python3 -m uvicorn bdms.web.main:app --host 127.0.0.1 --port 8000` |
| `bdms-cockpit` | 交付经营驾驶舱（九级状态机/确收度/风险闭环/受控KPI/重点客户） | — | L4 | `PYTHONPATH=src python3 -m uvicorn bdms.modules.cockpit.web.app:app --host 127.0.0.1 --port 8391` |
| `cissp-trainer` | CISSP 训练器 | — | L4 | `PYTHONPATH=src python3 -m cissp_trainer.cli init --sample` |
| `customer-delivery-intelligence` | 客户交付智能工作流（CDI） | — | L4 | `python3 -m runner.main decide` |
| `delivery-center` | 交付中心（采集器/月报/导出） | — | L4 | `python3 -c "from delivery_center.v1.collectors import oa_collector, ones_collector"` |
| `fin-l4` | 家庭个人理财 FIN-L4 | — | L4 | `python3 -m fin_l4.cli --help` |
| `office-contract` | 合同编制（contractctl，L4 持久化编排） | — | L4 | `python3 -m cli.contractctl init` |
| `product-kb` | 产品知识库（查询 / 标的匹配 / OA 同步） | service | L4 | `python3 -m product_kb.cli query <关键词>` |
| `revenue-recognition` | 收入确认（v1） | — | L4 | `python3 -m revenue_recognition.v1.main` |
| `oa-session` | OA 会话建立与复用 | — | L4 | `python3 L4-proprietary/components/bangcle-contract/cli/contractctl.py oa-login` |
| `oa-contract-fetch` | OA 合同原文/附件拉取 | — | L4 | `python3 L4-proprietary/components/bangcle-contract/cli/contractctl.py oa-fetch --oa-billid <id>` |
| `oa-attach-ui-download` | OA 单据附件 UI 端到端直接下载 | — | L4 | `python3 L4-proprietary/components/bangcle-contract/cli/contractctl.py oa-dl-attach <requestid...` |
| `jira-rest-readonly` | JIRA 内网 Server 版 REST 只读取数 | — | L4 | `python3 L4-proprietary/components/bangcle-contract/cli/contractctl.py jira-search --ping` |
| `oa-ledger-export` | OA 合同台账导出 | — | L4 | `delivery_center.v1.collectors.oa_collector::collect_contract_ledger_chrome(month)` |
| `oa-contract-items-export` | OA 合同分项明细导出（customid=233） | — | L4 | `delivery_center.v1.collectors.oa_collector::collect_contract_items_export(month)` |
| `oa-workflow-ones` | OA 工作流 → ONES 字段导出 | — | L4 | `python3 L4-proprietary/skills/ones-browser-export/scripts/oa_workflow_ones.py --code <OA编码>` |
| `oa-todo-dist` | OA 待办分发 | — | L4 | `python3 L4-proprietary/skills/ones-browser-export/scripts/oa_todo_dist.py --save` |
| `oa-project-mgmt` | OA 项目实施管理批注（只读） | — | L4 | `python3 L4-proprietary/components/bangcle-contract/cli/contractctl.py oa-project-mgmt --reque...` |
| `ones-export` | ONES 项目数据导出 | — | L4 | `delivery_center.v1.collectors.ones_collector::collect(filter_name)` |
| `ones-auth` | ONES 认证（cookie 复用 + IAM 取码） | — | L4 | `delivery_center.v1.collectors.iam_auth::get_cookie/set_cookie/is_cookie_valid` |
| `script-output-compressor` | L0 工具输出压缩中间件（已归档死件） | — | L2 | `L2-infra/scripts/.deprecated/output_compressor.py` |
| `script-self-audit` | 系统自审计脚本（已归档死件） | — | L2 | `L2-infra/scripts/.deprecated/self_audit.py` |
| `script-session-ctx-watch` | 会话上下文水位预警脚本（已归档死件） | — | L2 | `L2-infra/scripts/.deprecated/session_ctx_watch.py` |
| `session-isolation-sharing` | 会话隔离共享（早期设计，已合并入 session-isolation） | — | L2 | `L2-infra/components/.deprecated/session-isolation-sharing/README.md` |
| `cissp-learning` | CISSP 学习系统 v1（MVP，已废弃） | — | L4 | `L4-proprietary/components/.deprecated/cissp-learning/README.md` |
| `bdms-revenue-analysis-legacy` | BDMS 确收分析报告旧版设计稿（已归档） | — | L4 | `L4-proprietary/components/.deprecated/bdms/DESIGN-DETAIL-REVENUE-ANALYSIS-v1.0.md` |
| `browser-isolated-chrome` | 隔离 Chrome 实例（专用 profile + CDP 端口） | — | L2 | `~/.openclaw/data/chrome-profiles/oa-live + CDP http://127.0.0.1:9333` |
| `github-credential` | GitHub 凭据链路与自检 | — | L2 | `python3 L2-infra/components/credentials/github_credential_sync.py` |
| `skill-dag-orchestrator` | DAG 工作流编排器（skill） | — | L2 | `L2-infra/skills/dag-orchestrator/SKILL.md` |
| `skill-git-index-misalignment-diagnosis` | Git 跟踪状态三连证诊断（skill） | — | L2 | `L2-infra/skills/git-index-misalignment-diagnosis/SKILL.md` |
| `skill-meeting-minutes` | 会议纪要（skill） | — | L2 | `L2-infra/skills/meeting-minutes/SKILL.md` |
| `skill-model-scheduling` | 模型调度（skill） | — | L2 | `L2-infra/skills/model-scheduling/SKILL.md` |
| `skill-ocr-digitalization` | OCR 数字化（skill） | — | L2 | `L2-infra/skills/ocr-digitalization/SKILL.md` |
| `skill-ontology-identity-gate` | 本体身份门禁（skill） | — | L2 | `L2-infra/skills/ontology-identity-gate/SKILL.md` |
| `skill-pdf-toolkit` | PDF 工具箱（skill） | — | L2 | `python3 L2-infra/skills/pdf-toolkit/scripts/pdf_ops.py merge a.pdf b.pdf -o out.pdf` |
| `skill-role-library` | 角色库（skill） | — | L2 | `L2-infra/skills/role-library/SKILL.md` |
| `skill-system-governor` | 系统治理（skill） | — | L2 | `L2-infra/skills/system-governor/SKILL.md` |
| `skill-system-health-check` | 系统健康检查（skill） | — | L2 | `python3 L2-infra/skills/system-health-check/scripts/health_check.py` |
| `skill-web-ui-design` | Web UI 设计（skill） | — | L2 | `L2-infra/skills/web-ui-design/SKILL.md` |
| `skill-bangcle-customer-profile` | 客户画像（skill） | — | L3 | `L3-business/skills/bangcle-customer-profile/SKILL.md` |
| `skill-bangcle-obligation-summary` | 履约义务汇总（skill） | — | L3 | `L3-business/skills/bangcle-obligation-summary/SKILL.md` |
| `skill-bangcle-project-report` | 项目汇报材料（skill） | — | L3 | `L3-business/skills/bangcle-project-report/SKILL.md` |
| `skill-bangcle-project-retrospective` | 项目复盘（skill） | — | L3 | `L3-business/skills/bangcle-project-retrospective/SKILL.md` |
| `skill-customer-rectification-report` | 客户整改报告（项目复盘与整改报告 Word 正式件，skill） | — | L3 | `L3-business/skills/customer-rectification-report/SKILL.md` |
| `skill-bangcle-project-summary` | 项目信息汇总（skill） | — | L3 | `L3-business/skills/bangcle-project-summary/SKILL.md` |
| `skill-contract-approval` | 合同审批（skill） | — | L3 | `L3-business/skills/contract-approval/SKILL.md` |
| `skill-bangcle-ppt` | Bangcle PPT 模板（skill） | — | L4 | `L4-proprietary/skills/bangcle-ppt/SKILL.md` |
| `skill-bangcle-project-manager-expert` | 项目管理专家（skill，统一入口） | — | L4 | `L4-proprietary/skills/bangcle-project-manager-expert/SKILL.md` |
| `skill-bdms-revenue-forecast` | BDMS 确收预算预测（skill） | — | L4 | `L4-proprietary/skills/bdms-revenue-forecast/SKILL.md` |
| `skill-bdms-web-ui-design` | BDMS Web UI 设计（skill） | — | L4 | `L4-proprietary/skills/bdms-web-ui-design/SKILL.md` |
| `skill-contract-manager-expert` | 合同管理专家（skill，统一入口） | — | L4 | `L4-proprietary/skills/contract-manager-expert/SKILL.md` |
| `skill-customer-delivery-intelligence` | 客户交付智能（skill，统一入口） | — | L4 | `L4-proprietary/skills/customer-delivery-intelligence/SKILL.md` |
| `skill-fin-l4` | 家庭理财 FIN-L4（skill） | — | L4 | `L4-proprietary/skills/fin-l4/SKILL.md` |
| `skill-ones-browser-export` | ONES 浏览器导出（skill） | — | L4 | `L4-proprietary/skills/ones-browser-export/SKILL.md` |
| `skill-wecomcli-contact` | 企业微信通讯录查询（skill） | — | L4 | `python3 L4-proprietary/skills/wecomcli-contact/scripts/wecom_contact.py --name <姓名>` |
| `skill-product-kb` | 产品知识库（skill） | — | L4 | `L4-proprietary/skills/product-kb/SKILL.md` |
| `skill-product-manager-expert` | 产品管理专家（skill，统一入口） | — | L4 | `L4-proprietary/skills/product-manager-expert/SKILL.md` |
| `skill-system-asset-inventory` | 系统资产全量盘点（skill，只读审计） | — | L2 | `L2-infra/skills/system-asset-inventory/SKILL.md` |
| `skill-custom-asset-assessment` | 自定义资产全盘评估→整改工作流（编排盘点引擎，不重造盘点器） | — | L2 | `L2-infra/skills/custom-asset-assessment/SKILL.md` |
| `build-rules-ai-capability` | 资产建设统一规则（Ontology×Harness×FDE 三支柱） | — | L2 | `docs/architecture/BUILD-RULES-asset-construction-v2.0.md` |
| `run-rules-agent-operation` | 运行与应答统一规则 v2.1（P0-P3 体系 + 生命周期反馈 + 分级体量 + 交付质量闭环） | — | L2 | `docs/architecture/RUN-RULES-agent-operation-v2.1.md` |
| `incident-redlines-index` | 事故红线索引（族 C 工程纪律，16 条） | — | L2 | `docs/architecture/INCIDENT-REDLINES-index-v1.0.md` |
| `isolation-test-safety` | 隔离测试防误触门禁（set -euo pipefail + cd 保护） | — | L2 | `L2-infra/components/config/isolation_test_safety_check.py` |
| `rules-map-system-norms` | 系统规范全景图（规则地图 + 优先级关系） | — | L2 | `docs/architecture/RULES-MAP-system-norms-v1.0.md` |
| `research-ontology-enterprise-semantics` | 调研：Ontology 企业级业务语义（五要素） | — | L2 | `docs/research/RESEARCH-ontology-enterprise-semantics-v1.0.md` |
| `research-fde-spec-driven` | 调研：FDE 专家式建设方法论（Spec-Driven Development） | — | L2 | `docs/research/RESEARCH-fde-spec-driven-construction-v1.0.md` |
| `research-harness-reliable-execution` | 调研：AI Agent Harness 可靠流程执行 | — | L2 | `docs/research/RESEARCH-harness-reliable-execution-v1.0.md` |
| `project-delivery-ledger` | 交付台账方法论（PDL 契约+纯校验器） | — | L3 | `python3 -m pytest L3-business/skills/project-delivery-ledger/tests -q` |
| `customer-project-register` | 客户项目汇总台账引擎（CPR，OA×ONES 事实引擎） | — | L4 | `python3 L4-proprietary/components/customer-project-register/cpr/health.py` |
| `answer-contract-guard` | 回复契约守护（hook，openclaw.json 加载 + pre-commit 接线） | — | L2 | `node --test hooks/answer-contract-guard/test.mjs` |
| `compaction-guard` | 压缩守护（hook，openclaw.json 加载） | — | L2 | `node hooks/compaction-guard/handler.js --help 2>/dev/null \|\| true` |
| `answer-contract-spec` | 回复契约规范体系（L2 prompts 检查器 + L3/L4 业务 answer-spec） | — | L2 | `python3 L2-infra/prompts/tools/check_answer_contract.py --help 2>/dev/null \|\| true` |
| `system-full-audit` | 系统全量审计（system_full_audit，双 launchd 实调） | — | L2 | `python3 L2-infra/scripts/system_full_audit.py --mode asset --report` |
| `archive-doc` | 文档版本归档工具（M5 在役手动工具） | — | L2 | `python3 L2-infra/scripts/archive_doc.py` |

