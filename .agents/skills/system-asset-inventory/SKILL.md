---
name: system-asset-inventory
description: "系统资产全量盘点技能（L2 基础设施层）。按 AI Agent 官方术语盘点系统层级资产：Gateway 基座 / Agent 实例 / 通道 / 插件 / 技能 / 模型与提供方 / 钩子与调度 / 凭据 / 数据库 / 临时备份资产 / 可移植性分级；并配套「可备份 GitHub + 一键部署/移植」的部署就绪盘点（Git 入仓清单 / 部署依赖 / L0-install 六步流水线 / 移植缺口）。用于全盘人工盘点、系统现状摸底、备份与移植前评估、年度资产审计。"
---

# system-asset-inventory — 系统资产全量盘点技能

> L2 基础设施层技能。一键盘点系统全部资产，输出人类可读 Markdown 报告 + 机器可读 JSON，
> 支撑「全盘人工盘点 / 备份 GitHub / 一键部署移植」三个业务目标。
>
> **触发场景**：全盘人工盘点、系统现状摸底、备份与移植前评估、年度资产审计、新成员了解系统。

## 定位边界

- ✅ **它盘点**：系统层级配置、组件、插件、技能、模型、调度、凭据（仅元信息）、数据库、临时/备份/未使用文件、可移植性。
- ❌ **它不修改**：纯只读，零写操作（输出只写 `reports/system-inventory/`）。
- ❌ **它不重复建设**：复用既有 `gen_asset_inventory.py` 的能力与路径兜底经验，只补「部署就绪」维度。

## 核心命令

```bash
INV="python3 L2-infra/skills/system-asset-inventory/scripts/system_inventory.py"
DEP="python3 L2-infra/skills/system-asset-inventory/scripts/deploy_readiness.py"

# 1) 全量盘点（默认，零写操作，输出到 reports/system-inventory/）
$INV

# 2) 部署就绪盘点（Git 入仓 / 部署依赖 / 一键部署链路 / 移植缺口）
$DEP

# 3) 程序消费（JSON 摘要）
$INV --json

# 4) 全量 JSON（机器可读明细，供二次加工）
$INV --full-json
```

## 输出产物

| 文件 | 内容 |
|---|---|
| `reports/system-inventory/01-系统资产全量盘点报告.md` | 人类可读全量报告（A-K 共 11 个维度） |
| `reports/system-inventory/02-可移植性与部署就绪报告.md` | 部署/移植专项报告（A-D 四个维度） |
| `reports/system-inventory/system-inventory.json` | 全量 JSON 明细 |
| `reports/system-inventory/deploy-readiness.json` | 部署就绪 JSON 明细 |
| `reports/system-inventory/01-inventory-summary.json` | 摘要统计（供汇报/自动化消费） |

## 盘点维度（A-K）

| 维度 | 内容 | 数据源 |
|---|---|---|
| A. Gateway 基座 | 版本 / CLI 路径 / 配置分区结构 | `openclaw --version` + openclaw.json |
| B. Agent 实例 | 身份 / 模型 / workspace | `openclaw agents list` |
| C. 消息通道 | 通道状态 | `openclaw channels list` |
| D. 插件 | 启用/禁用 / 来源 / 工具贡献 | `openclaw plugins list` |
| E. 技能 | 内置/托管/自建（按 L2/L3/L4 层） | `openclaw skills list` + 目录扫描 |
| F. 模型与提供方 | Provider 分布 / 本地模型 / 上下文 | `openclaw models list` |
| G. 钩子与调度 | 内部 hooks / workspace hooks / launchd / cron | openclaw.json + ~/Library/LaunchAgents |
| H. 凭据（仅元信息） | 名称/类型/作用域，绝不输出值 | ~/.openclaw/secrets/INDEX.md |
| I. 数据库 | SQLite 表结构 / 大小（复制到 /tmp 读） | 状态目录保护规则 |
| J. 临时/备份/未使用资产 | tmp/backups/archive/venv/下载缓存等 22 处 | 目录扫描 |
| K. 可移植性分级 | 各层 git 跟踪 vs 磁盘文件比例 | `git ls-files` + 文件扫描 |

部署就绪报告维度（A-D）：

| 维度 | 内容 |
|---|---|
| A. Git 入仓清单 | 大体积/敏感资产忽略覆盖检查 |
| B. 移植缺口 | 硬编码绝对路径扫描 |
| C. 部署依赖 | launchd plist / venv / 数据库 / 模型提供方凭据引用 |
| D. 一键部署链路 | L0-install 六步流水线完整度 |

## 术语映射（AI Agent 官方术语 → 本系统对应资产）

> 术语定义以 OpenClaw 官方文档为准（详见 `assets/inventory-best-practices.md` 三源调研报告）。
> 关键口径：**enabled ≠ in-use** —— 插件/技能「启用」不等于「在干活」，本报告标注数据源（注册表事实 vs 运行时事实）。

| 官方术语 | 定义（官方） | 本系统对应资产 | 盘点位置 |
|---|---|---|---|
| Gateway | 唯一长驻 WebSocket 服务器，拥有所有消息面、session 状态、节点与客户端连接 | `~/.openclaw/openclaw.json` + launchd `ai.openclaw.gateway` | A/G |
| Agent | 配置单元：独立 workspace + bootstrap + session 存储 | `main`、`wecom-default-dm-1313` | B |
| Session | 按消息来源路由的会话，状态归 Gateway | `~/.openclaw/agents/*/sessions/` | (运行时) |
| Channel | 聊天账户接入，`channels.*` 配置 | WeCom（企业微信） | C |
| Plugin | 扩展机制（channel/provider/tool/hook），`plugins.entries` | 13 enabled / 88 total | D |
| Skill | SKILL.md 指令包；7 级加载优先级 | 129 total / 117 ready（自建 29 个按层） | E |
| Tool | agent 可调用能力，受 ToolPolicy 三态治理 | browser/exec/message/memory 等 | D/E |
| Provider/Model | 模型提供方与模型目录，`models.providers` | coding-plan/deepseek/llama-cpp/longcat/model-scheduling | F |
| Memory | 纯 Markdown 文件，无隐藏状态 | workspace memory/ + MEMORY.md + memory-core | E/G |
| Workspace | agent 唯一 cwd；与 ~/.openclaw（config/凭据）分离 | `/Users/bangcle/.openclaw/workspace` | 全局 |
| Hook | 生命周期事件处理器 | hooks/answer-contract-guard 等 3 个 + workspace hooks | G |
| Automation | 内置调度器（cron/event/webhook） | OpenClaw cron + launchd 37 个 | G |
| Command | `/` 斜杠命令与 bang 命令 | (配置层) | A |
| Task | 任务生命周期，与 session 分离记账 | OpenClaw tasks | (运行时) |
| Credential/Secret | SecretRef + team-scoped store；`secrets audit` 扫明文 | ~/.openclaw/secrets/ + INDEX.md | H |

## 官方盘点命令（本技能数据源）

| 类别 | 命令 | 本技能用途 |
|---|---|---|
| 插件 | `openclaw plugins list --json` | D 维度（注册表事实） |
| 技能 | `openclaw skills list --json` | E 维度 |
| Agent | `openclaw agents list --json` | B 维度 |
| 通道 | `openclaw channels list --json` | C 维度 |
| 模型 | `openclaw models list --json` | F 维度 |
| 审计 | `openclaw audit` / `secrets audit --check` | H 维度（凭据元信息） |
| 调度 | `openclaw automations list` + launchctl | G 维度 |

## 安全与约束

1. **只读**：本技能零写操作，不修改任何系统状态、配置、文件。
2. **凭据安全**：只列凭据名称/类型/作用域，**绝不读取或输出任何值**（遵守 ADR-005 凭据语义）。
3. **状态目录保护**：`~/.openclaw/data` 下的数据库先复制到 `/tmp/system-inventory/` 再读取。
4. **失败可见**：数据源不可用时标记 `⚠️ 数据源不可用`，不静默跳过（事故 2026-11-19 教训：降级稿不得当权威）。
5. **输出位置**：只写 `reports/system-inventory/`（该目录为 git 未跟踪，不入仓库）。

## 使用示例

```bash
# 全盘人工盘点（业务目标 1：了解全局能力与现状）
python3 L2-infra/skills/system-asset-inventory/scripts/system_inventory.py

# 备份 GitHub + 一键部署评估（业务目标 2）
python3 L2-infra/skills/system-asset-inventory/scripts/deploy_readiness.py

# 汇报用摘要
python3 L2-infra/skills/system-asset-inventory/scripts/system_inventory.py --json
```

## 变更历史

- 2026-12-29: 创建。配合「全盘人工盘点」需求；盘点引擎复用 gen_asset_inventory.py 经验（路径兜底/失败可见），新增部署就绪维度。
- 2026-12-29: 首跑发现并处理公开仓库敏感文件——MEMORY.md / USER.md 已 `git rm --cached` 脱管（磁盘保留）+ .gitignore 补规则；仓库确认为 PUBLIC，历史无真实凭据值（仅有使用方式描述）。
