# AI Agent 系统资产盘点最佳实践调研报告

> 调研时间：2026-12-29 · 调研人：Jerry（子代理） · 用途：`system-asset-inventory` 技能设计依据
> 三源覆盖：OpenClaw 官方文档（本地 mirror + docs.openclaw.ai/llms.txt）、community.openclaw.ai 社区、GitHub/ClawHub 开源方案

## 一、OpenClaw 官方术语表（术语 + 定义 + 层级归属）

OpenClaw 体系按「Gateway 单进程持有全部消息面 + 可插拔扩展 + 文件型记忆」组织：

| 术语 | 官方定义 | 层级 |
|---|---|---|
| **Gateway** | 唯一长驻 WebSocket 服务器（默认 127.0.0.1:18789），拥有所有消息面、session 状态、节点与客户端连接 | 系统核心（L1） |
| **Agent** | 配置单元：独立 workspace + bootstrap 文件 + session 存储，`agents.entries.<id>` 定义，可多 agent 路由 | 运行实体 |
| **Session** | 按消息来源路由的会话；全部状态归 Gateway 所有，UI 客户端仅查询 | 运行实体 |
| **Channel** | 聊天账户接入（Telegram/WeCom 等），`channels.*` 配置，账户级 status 标签 | 接入层 |
| **Plugin** | 扩展机制（channel/provider/harness/tool/hook 等），`plugins.entries` + `openclaw.plugin.json`（configSchema） | 扩展层 |
| **Skill** | 教 agent 用工具的 SKILL.md 指令包；7 级加载优先级（workspace > .agents > 个人 > managed > workshop > bundled > extraDirs） | 扩展层 |
| **Tool** | agent 可调用的能力，受 ToolPolicy 三态治理（denied/allowed-but-broken/allowed-and-working） | 运行实体 |
| **Provider/Model** | 模型提供商与模型目录，`models.providers`，`provider/model` 引用 | 资源层 |
| **Memory** | 纯 Markdown 文件（USER.md/MEMORY.md/memory/日期.md/DREAMS.md），无隐藏状态 | 数据层 |
| **Workspace** | agent 唯一 cwd（默认 ~/.openclaw/workspace）；与 ~/.openclaw（config/凭据/session）分离 | 数据层 |
| **Hook** | 命令/消息/session/Gateway 生命周期事件处理器 | 扩展层 |
| **MCP** | 双向：`mcp.servers` 定义外部 server（入向），`openclaw mcp serve` 暴露 OpenClaw（出向） | 扩展层 |
| **Automation** | 内置调度器（cron/event/webhook），`automations`/`cron` 配置，含 runs 历史 | 调度层 |
| **Command** | `/` 斜杠命令与 bang 命令（`!`），需授权 | 交互层 |
| **Task** | 任务生命周期（list/audit/maintenance/show/cancel），与 session 分离记账 | 运行实体 |
| **Credential/Secret** | SecretRef 机制（env/file/exec provider）+ team-scoped secret store；`secrets audit` 扫描明文残留 | 安全层 |

官方配置 schema 顶层键：`agents / channels / plugins / skills / mcp / models / session / messages / cron(automations) / hooks / storage / database / gateway / logging.audit` 等，JSON5 格式 `~/.openclaw/openclaw.json`。

## 二、官方盘点类命令清单（均有 `--json` 机器输出）

- **插件**：`openclaw plugins list [--enabled|--verbose]`、`plugins inspect <id> --runtime`、`plugins registry`、`plugins doctor`
- **技能**：`openclaw skills list [--eligible]`、`skills info <name>`、`skills check`
- **Agent**：`openclaw agents list [--bindings]`
- **通道**：`openclaw channels list [--all]`、`channels status [--probe]`、`channels capabilities`
- **模型/凭据**：`openclaw models list / status / auth list`、`models scan`
- **会话**：`openclaw sessions [--all-agents|--active N]`
- **MCP**：`openclaw mcp list / status --verbose / doctor`
- **Hook**：`openclaw hooks list / info / check`
- **调度**：`openclaw automations list / runs <id>`、`cron status`
- **任务**：`openclaw tasks list / audit / maintenance`
- **审计**：`openclaw audit`（元数据台账，30 天）、`openclaw security audit [--deep]`、`openclaw secrets audit --check`
- **健康总览**：`openclaw status --all/--deep`、`health`、`doctor`、`gateway diagnostics export`

关键口径：
- `plugins list` 是**持久化注册表**（SQLite plugins.installedIndex），非运行时加载状态；运行时事实需 `plugins inspect --runtime` / `channels status --probe`
- `sessions` 非通道活体检查（需 `channels status --probe`）
- **enabled ≠ in-use**：bundled 插件启用≠在干活，报告须标注数据源口径

## 三、社区/开源最佳实践要点

1. **ClawHub `ai-tooling-inventory`（dangsllc）**：盘点必须覆盖五条进入路径（采购/自建/嵌入/第三方披露），仅凭交易记录会"看起来完整却是错的"；分输入 Tier（默认零权限 Tier 0 → 升级 pass）；明确盘点≠风险分析，边界先声明。
2. **GitHub `okjpg/skill-checkup-openclaw`**：用官方 CLI（status/health/security audit/memory status）做五轴评分（可靠运行/官方对齐/权限充足/上下文卫生/可维护性），输出 0-100 分 + top3 风险 + 操作模式分级（audit-only / fix-capable / full-maintenance）。
3. **GitHub `rwake24/openclaw-security`**：资产清单模板按 Risk Level/Storage/Last Rotated 分列，明确要求**存到非 workspace 私有位置**、月度复核。
4. **GitHub `lttcnly/openclaw-guardrails`**：SBOM 资产清单 + 依赖漏洞库关联 + `hash_pin.py` 零信任校验（技能代码防篡改）。
5. **社区共识**：audit 是"第一生产特性"而非事后补救；Skills 供应链风险（ToxicSkills 研究：36% 含 prompt injection），盘点须含**信任溯源**（trust/来源/下载量/年龄——"100/3 规则"）；`openclaw tasks audit` 用于账本状态对账。

## 四、对本系统盘点技能设计的可借鉴建议

1. **以官方 CLI 为唯一事实源**：全部走 `openclaw xxx list --json`，不自己扫描文件；区分"注册表事实"（plugins list/skills list）与"运行时事实"（plugins inspect --runtime、channels status --probe、mcp doctor --probe），报告标注数据源口径。✅ 已采纳（引擎全部走 CLI）
2. **三层盘点模型**：配置层（openclaw.json schema 键对齐）→ 运行层（plugin 加载/hook 注册/channel 活体/automation 接线）→ 健康层（doctor/security audit/audit 台账），对齐官方"enabled≠in-use"。✅ 部分采纳（A-K 维度覆盖配置+运行）
3. **生命周期与调度接线审计**：复用 `tasks audit`/`automations runs` 对账——正是本系统 L2 事故（promote.py 未接线）的官方解法。✅ 采纳（G 维度含 launchd 加载状态）
4. **安全维度内置**：凭据只记元信息（location/scope/risk/rotation，不落值），复用 `secrets audit --check` 扫明文残留；技能带 trust 溯源字段。✅ 采纳（H 维度只记元信息）
5. **输出分级**：默认精简报告（总数 + 异常 + top 风险），`--deep` 出全量；用官方 JSON envelope（`{ok:false, error:{...}}`）约定失败格式，便于 CI 门禁。✅ 采纳（--json 摘要 / --full-json 全量）

---

**调研来源**：本地 mirror `/opt/homebrew/lib/node_modules/openclaw/docs`（cli/plugins、cli/skills、cli/agents、cli/audit、cli/security、cli/secrets、cli/mcp、cli/sessions、gateway/configuration-reference、concepts/agent、concepts/session、concepts/memory、tools/skills、plugins/plugin-inventory、automation/cron-jobs 等 20+ 文档页）；docs.openclaw.ai/llms.txt；community.openclaw.ai；GitHub rwake24/openclaw-security、okjpg/skill-checkup-openclaw、lttcnly/openclaw-guardrails；ClawHub ai-tooling-inventory、agent-audit；Snyk ToxicSkills 研究。
