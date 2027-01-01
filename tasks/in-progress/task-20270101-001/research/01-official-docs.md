# 调研 01 · 官方文档路：AI 助手系统的可移植性

> FDE DISCOVERY 阶段 · 调研员：subagent「调研1·官方文档」
> 日期：2027-01-01（Asia/Shanghai）
> 调研对象：OpenClaw 官方文档 + 主流 Agent 运行时官方文档（Claude Code / Codex / Gemini CLI / Cursor / Windsurf）
> 本机 OpenClaw 版本基线：本地镜像 CHANGELOG 最新为 **2026.12.1**（`/opt/homebrew/lib/node_modules/openclaw/CHANGELOG.md`）

---

## ① 调研覆盖与方法

### 方法

1. **本地全量镜像优先**：先 `ls` + 全文 `grep` 扫描 `/opt/homebrew/lib/node_modules/openclaw/docs`（npm 包自带官方文档，与 https://docs.openclaw.ai 同构；已用线上页面 `/cli/backup` 与首页交叉验证内容一致），精读与可移植性直接相关的 20+ 个页面。
2. **线上官方站补全与校验**：web_fetch 抓取 docs.openclaw.ai；tavily/web_fetch 抓取 Anthropic（code.claude.com）、OpenAI（developers.openai.com）、Google（github.com/google-gemini）、Windsurf（docs.windsurf.com→docs.devin.ai）、Cursor（cursor.com/docs）官方文档。
3. **官方仓库**：检索 github.com/openclaw/openclaw（README/docs 目录结构）、github.com/openai/codex（README、docs/config.md 跳转、issues 中官方成员对设计的说明仅作旁证，结论以正式文档为准）。
4. 事实均标注来源；官方未覆盖的判断显式标「官方未明确」。

### 查询清单（≥10，实际 12 次不同查询）

| # | 查询（引擎） | 目的 |
|---|---|---|
| 1 | `Claude Code memory CLAUDE.md settings.json best practices project sharing` (web_search) | Claude 记忆/设置分层 |
| 2 | `Claude Code headless non-interactive mode documentation` (web_search) | headless 入口 |
| 3 | `OpenAI Codex CLI config.toml documentation AGENTS.md global project settings site:github.com/openai/codex` (web_search) | Codex 配置与 AGENTS.md 合并 |
| 4 | `Gemini CLI GEMINI.md settings.json documentation github google-gemini` (web_search) | Gemini 上下文文件 |
| 5 | `Cursor rules .cursor/rules .mdc documentation project rules portable sharing` (web_search) | Cursor 规则可移植性 |
| 6 | `Windsurf rules .windsurfrules global rules documentation memories` (web_search) + 站内检索 | Windsurf 规则/记忆边界 |
| 7 | `Claude Code authentication OAuth login keychain credentials file setup` (web_search) | Claude 凭据存储边界 |
| 8 | `github openclaw openclaw repository README docs directory` (tavily) | 官方仓库布局 |
| 9 | `Codex CLI authentication auth.json keychain sign in docs developers.openai.com` (tavily) | Codex 凭据四模式 |
| 10 | `Gemini CLI authentication oauth_creds.json stored location docs backup` (tavily) | Gemini 凭据文件 |
| 11 | `Cursor docs rules ... site:docs.cursor.com OR site:cursor.com` (tavily×2，含重试) | Cursor 官方四类规则 |
| 12 | `Windsurf official docs ... site:docs.windsurf.com OR docs.codeium.com` (tavily) | Windsurf 官方页面定位 |

### 实际读取的官方页面（≥15，实际 30+）

**OpenClaw（本地镜像路径＝docs.openclaw.ai 路由）**
1. `/install/migrating.md`（换机迁移总纲）— https://docs.openclaw.ai/install/migrating
2. `/install/backups.md`（备份策略选择）— https://docs.openclaw.ai/install/backups
3. `/cli/backup.md`（1062 行，完整备份 CLI）— https://docs.openclaw.ai/cli/backup （线上页面已抓取校验）
4. `/cli/migrate.md`（跨系统迁入：Claude/Codex/Hermes）— https://docs.openclaw.ai/cli/migrate
5. `/concepts/agent-workspace.md`（workspace 布局与「什么不在 workspace」）
6. `/concepts/storage-locations.md`（外置加密存储位置）
7. `/concepts/oauth.md`（OAuth token sink 与存储位置）
8. `/auth-credential-semantics.md`（auth profile 语义、agent copy portability）
9. `/help/faq/where-things-live-on-disk.md`（磁盘布局权威表）
10. `/gateway/configuration.md`（JSON5 配置、严格校验、`$include`）
11. `/cli/index.md`（全局参数 `--profile`/`--dev`）
12. `/cli/doctor.md`（健康检查/修复入口索引）
13. `/cli/agent.md`、`/cli/infer.md`（headless：`agent exec` / `infer`）
14. `/cli/onboard.md`（`--non-interactive` 无人值守装配）
15. `/cli/pair.md`、`/cli/pairing.md`、`/cli/devices.md`、`/cli/nodes.md`（设备/节点配对与 token 轮换）
16. `/tools/secrets.md`、`/reference/secretref-credential-surface.md`（secret store / SecretRef）
17. `/tools/skills.md`（skills 7 级加载优先级）
18. `/cli/plugins/install.md`（插件安装源）+ `/cli/backup.md` 中 `backupResources` 清单
19. `/gateway/config-agents.md`（agents 定义与多 agent 路由）
20. `/start/bootstrapping.md`、`/start/docs-directory.md`、`/start/why-openclaw/versioned-state-guarded-upgrades.md`
21. 包根 `CHANGELOG.md`（2026.12.1）、线上首页 https://docs.openclaw.ai/

**其他运行时（线上官方域）**
22. https://code.claude.com/docs/en/settings （四文件设置体系）
23. https://code.claude.com/docs/en/memory （CLAUDE.md/AGENTS.md/auto memory）
24. https://code.claude.com/docs/en/headless （`-p` / `--bare`，tavily 抽取正文）
25. https://code.claude.com/docs/en/mcp （MCP local/project/user 三 scope）
26. https://code.claude.com/docs/en/sub-agents （user/project 两 scope）
27. https://developers.openai.com/codex/config-basic （配置 7 层优先级）
28. https://developers.openai.com/codex/config-reference （profiles、项目层禁写键）
29. https://developers.openai.com/codex/auth （`cli_auth_credentials_store` 四模式）
30. https://github.com/openai/codex/blob/main/docs/config.md（指向 developers 文档的官方入口）+ README 中 AGENTS.md 三级合并（官方仓库）
31. https://github.com/google-gemini/gemini-cli/blob/main/docs/reference/configuration.md（raw 正文：settings.json 两级 + GEMINI.md 层级加载）
32. https://docs.windsurf.com/plugins/cascade/memories（完整抓取；现重定向至 docs.devin.ai）
33. https://cursor.com/docs/context/rules（官方四类规则正文，经 tavily 结果获取）

---

## ② 发现（按主题）

### A. OpenClaw 官方的可移植性模型

#### A1. 根本分区：**state 目录 ≠ workspace**，可移植性靠「两棵树 + 一个数据库契约」

- 一切运行时状态在 `$OPENCLAW_STATE_DIR`（默认 `~/.openclaw`）：`openclaw.json`（JSON5 主配置）、`state/openclaw.sqlite`（共享状态＋共享 auth profile）、`agents/<agentId>/agent/openclaw-agent.sqlite`（每 agent 的 auth/session/transcript/记忆索引）、`credentials/`（渠道/provider 状态）、`secrets.json`（可选 file SecretRef 载荷）、`skills/`（托管技能）。
- **workspace 是另一棵树**（默认 `~/.openclaw/workspace`，可由 `agents.defaults.workspace` / `OPENCLAW_WORKSPACE_DIR` 指定）：`AGENTS.md`、`SOUL.md`、`IDENTITY.md`、`USER.md`、`MEMORY.md`、`memory/`、`skills/`。官方明确「workspace 是 agent 的 home，当作私人记忆对待」，并推荐放入**私有 git 仓库**。
- 官方明确列出「什么**不**在 workspace 里」：配置、两个 sqlite、`credentials/`、`codex-home/`、托管 skills 等——这些不应进 workspace 版本库。
- 来源：https://docs.openclaw.ai/help/faq/where-things-live-on-disk ；https://docs.openclaw.ai/concepts/agent-workspace

> 对本系统的直接含义：我们把系统建在 workspace 仓内（L0–L4、docs/ADR、skills/plugins/agents 定义），而官方心智模型是「**人格与指令随 workspace 走、运行时状态随 state 目录走**」。重构文档时必须把这两个 portability domain 画成总纲的第一层。

#### A2. 一等公民的备份/恢复原语：四种，粒度递减

| 原语 | 命令 | 内容 | 可移植性定位 |
|---|---|---|---|
| **全量归档** | `openclaw backup create [--verify] [--output DIR] [--no-include-workspace] [--only-config] [--to LOCATION]` | state＋active config 及其 `$include` 依赖＋`credentials/`＋**所有已配置 agent 目录（含 state 目录之外的自定义 agentDir）**＋workspace（默认）＋激活插件 manifest 声明的持久资源；标准 `.tar.gz` | 换机/灾备的官方主路径 |
| **单库快照** | `openclaw backup sqlite create --global/--agent <id> --repository DIR` | 一个经 online backup API + VACUUM + SHA-256 + owner/role 校验的 `manifest.json`+`database.sqlite`；全局快照会**删除 delivery queue 行**（防重放） | 单库搬运；**禁止直接拷活的 `.sqlite/-wal/-shm/-journal`** |
| **Git 版本化备份** | `openclaw backup git init/create/verify/restore --repository ... [--all] [--push] [--exclude-secrets]` | 每表 JSONL + schema.sql，operator 自己的私有 git 仓；内容不变不产生提交；`--push` 默认脱敏（省略凭据表），`--include-secrets` 才能全保真 | 增量、可 diff、可推私有远端 |
| **异地加密归档** | `openclaw storage init/test` + `backup create --to <name>` + 内置 retention（daily/weekly/monthly） | OCSTOR1：scrypt + AES-256-GCM 每对象独立密钥；filesystem 内置、R2 由插件提供；namespace 默认取主机名并有 `owner.json` 设备归属声明，换机用 `--claim-namespace` 接管 | 异地容灾 |

关键安全语义（均来自官方）：
- **restore 永不原地**：只能 restore 到空的新目录；**激活是显式离线步骤**（停 Gateway → 移入或用 `OPENCLAW_STATE_DIR` 指向 → `openclaw doctor` → restart）。
- 归档校验根 manifest、payload、SQLite 角色/owner；插件 `node_modules` 不归档（恢复后 `openclaw plugins update/install --force`）；`plugin-skills/` 符号链接索引不归档（恢复后自动重建）；`dev/ git/ npm/ tools/ tmp/` 等可再生运行时根不归档。
- 全归档保留配置作者字节/注释/环境占位符，**解析后的密钥绝不写入配置副本**；符号链接按链接条目保存，绝对链接在换机后需人工复核。
- 来源：https://docs.openclaw.ai/cli/backup ；https://docs.openclaw.ai/install/backups

#### A3. 官方换机流程（machine-to-machine）是冻结的 4 步 SOP

1. 旧机停 Gateway → `openclaw backup create --output ... --verify`（多 profile 各跑一次）；
2. 新机装 CLI/Node（onboarding 产生的新 `~/.openclaw` 会被覆盖，没关系）；
3. scp/外接盘传归档 → `openclaw backup restore <archive> --target ~/openclaw-restored` → 按 manifest 映射归位或指 `OPENCLAW_STATE_DIR`；
4. `openclaw doctor` → `openclaw gateway restart` → `openclaw status`，并给了验收清单（渠道仍连接、dashboard 有历史会话、workspace 文件齐全）。

官方明确的常见坑：① profile/state-dir 不匹配（渠道显示登出、会话为空）——必须用**同一 profile/state-dir** 启动；②**只拷 openclaw.json 不够**（共享 auth 在 `state/openclaw.sqlite`，agent auth 在 agent sqlite，渠道态在 `credentials/`）；③ root 拷贝导致属主/权限错误；④ remote 模式要迁的是 gateway 主机；⑤ 备份含密，必须加密传输与存放。
来源：https://docs.openclaw.ai/install/migrating

#### A4. 跨**系统**迁移是插件化 provider：`openclaw migrate`

- 内置 provider：**Claude（~/.claude）、Codex（~/.codex / CODEX_HOME）、Hermes**；插件可注册更多。preview-first、apply 前自动做并验证 OpenClaw 备份、冲突需 `--overwrite`、凭据默认单独征询（`--include-secrets` 才无人值守导入，macOS 可能弹 Keychain 授权）。
- Claude provider 迁入项：auto-memory Markdown → `memory/imports/claude-code/`；项目 `CLAUDE.md`/`.claude/CLAUDE.md` → workspace 的 `AGENTS.md`；用户 `~/.claude/CLAUDE.md` 追加进 `USER.md`；`.mcp.json`、`~/.claude.json`（含 per-project）、`claude_desktop_config.json` 的 MCP 定义；`SKILL.md` 技能目录；commands 转手动调用技能。**不导入** hooks、宽泛 allowlist、OAuth/Desktop 凭据态（人工复核项）。
- Codex provider 迁入：ChatGPT OAuth/API key（仅 `--include-secrets`，进 agent 的 OpenClaw auth store，**不直接消费拷来的 `auth.json`**）、`memories/*` → `memory/imports/codex/`、`$CODEX_HOME/skills`、`$HOME/.agents/skills`、curated plugins；不迁会话/rollout 历史；`config.toml`、hooks、非 curated marketplace 仅人工复核。
- `openclaw onboard --flow import` 支持新机「导入式 onboarding」，但仅限全新 setup（已有状态需先 reset）。
- 来源：https://docs.openclaw.ai/cli/migrate

#### A5. 配置即数据：单文件 JSON5 + 严格 schema + `$include` 模块化 + SecretRef

- 配置是 `~/.openclaw/openclaw.json`（JSON5，允许注释）；`openclaw config get/set/unset` 定点改；Control UI 从 live JSON Schema 生成表单；**未知键/类型错误直接拒绝启动**（exit 78），只能先 `openclaw doctor --fix`。
- 支持 `$include` 拆分多文件（全归档会把必需 include 一并打包；`--only-config` 不含 include，只是 root-file 导出）。
- SecretRef 体系：密钥字段可以是 `env/file/exec/store` 引用而非明文；`secrets` 工具让 agent 永不接触密钥原值；`secret_store_entries` 表在脱敏 git 备份中被整表省略。
- 来源：https://docs.openclaw.ai/gateway/configuration ；https://docs.openclaw.ai/tools/secrets ；https://docs.openclaw.ai/reference/secretref-credential-surface

#### A6. 多 profile / 多机路径隔离是**内置一等能力**

- 全局 `--profile <name>`：state 隔离到 `~/.openclaw-<name>`（等价于切换 `OPENCLAW_STATE_DIR`/`OPENCLAW_CONFIG_PATH`）；`--dev` 隔离到 `~/.openclaw-dev`；workspace 默认随 profile 变为 `~/.openclaw-<profile>/workspace`。
- 同名 profile 会替换从另一 profile 继承的 state/config 路径（含正在运行的 Gateway 服务）。
- 来源：https://docs.openclaw.ai/cli/index ；https://docs.openclaw.ai/concepts/agent-workspace

#### A7. Skills / Plugins / Agents 的定义与发现（决定「拷什么能复活能力」）

- **Skills 七级发现优先级**（高→低）：① `<workspace>/skills` ② `<workspace>/.agents/skills` ③ `~/.agents/skills`（仅默认 state）④ `<state-dir>/skills` 托管技能 ⑤ workshop 自学习技能 ⑥ 内置/custodian ⑦ `skills.load.extraDirs` + 插件技能。即「随仓库走的能力」放 workspace/skills 或 `.agents/skills`，天然可移植。来源：https://docs.openclaw.ai/tools/skills
- **Plugins**：安装源支持 ClawHub / npm / `git:` / 本地路径 / marketplace；激活状态在配置（`plugins.entries`），文件落在 state 的 `extensions/`；插件通过 manifest 声明 `backupResources`（`disposition: include` 的持久库才进备份，`node_modules` 视为可再生）。来源：https://docs.openclaw.ai/cli/plugins/install ＋ /cli/backup
- **Agents 是配置数据**：agent roster 在 `agents.entries`（workspace、model、sandbox、skills 等都是每 agent 配置键）；多 agent 显式 roster 打 `agents.ownership: "explicit"`，渠道靠 bindings 绑定。agent 身份/目录靠配置解析，备份按配置发现自定义 `agentDir`。来源：https://docs.openclaw.ai/gateway/config-agents
- 引导文件（AGENTS/SOUL/IDENTITY/USER…）由 onboarding/bootstrap 播种，缺失有 marker 不致命；`skipBootstrap` 可自管。来源：https://docs.openclaw.ai/start/bootstrapping

#### A8. Headless / 无人值守

- `openclaw agent exec "<prompt>"`：**官方推荐的 CI/自动化 headless 入口**，不连 Gateway 跑一个 embedded turn，内存分层配置不落盘，临时 state 目录用完清理，默认 `--cwd` 限定、`skipBootstrap: true`，但复用普通配置里的 provider/credential/harness；仍注入现有 `AGENTS.md`（可用 `contextInjection: "never"` 关）。
- `openclaw infer`：provider 推理能力的 headless 稳定面（model/image/audio/tts/video/web/embedding），稳定 `--json` 信封。
- `openclaw onboard --non-interactive ...`：无人值守装配；迁移旧式凭据 JSON 后再选 auth，部署包装应通过 onboarding/model-auth 命令传凭据而非手写 sqlite。
- 来源：https://docs.openclaw.ai/cli/agent ；/cli/infer ；/cli/onboard

#### A9. 状态版本化与升级守卫（换机时跨版本兼容的官方承诺）

- 数据库优先的状态：一个全局库 + 每 agent 库；schema 带两位版本契约，**新 build 拒绝打开比自己新的库**，`openclaw update` 预检拒绝降级到不支持当前磁盘 schema 的版本；`doctor --fix` 是 file→SQLite 迁移的唯一owner 并留回执；快照支持有限旧版本直接验证/恢复，运行时打开时再迁移。
- 来源：https://docs.openclaw.ai/start/why-openclaw/versioned-state-guarded-upgrades

#### A10. Doctor / status 是移植后的官方「校验器」

- `openclaw doctor` 覆盖 gateway、渠道、插件、技能、模型路由、本地状态、配置迁移；备份新鲜度也纳入（14 天无成功备份给 hint；异地计划失败点名 location 与 `storage test`）。换机 SOP 的最后一步必跑 doctor。
- 来源：https://docs.openclaw.ai/cli/doctor ；/cli/backup（recorded runs and freshness）

### B. 凭据 / 身份边界：什么【不】能随文件复制

#### B1. OpenClaw 官方边界

- **OAuth refresh token 是最敏感物**：provider 常「发新 refresh 即作废旧 refresh」，OpenClaw 把 auth profile store 设计成 **token sink**（一个 agent 一个读取点；外部 CLI 复用仅限 bootstrap，之后以本地 refresh 为准）；文档原话「normal copy flows skip them by default」——**普通拷贝流程默认不带 OAuth refresh**，需要独立身份就给 agent 单独 OAuth 登录。来源：https://docs.openclaw.ai/concepts/oauth
- **agent 凭据是读时继承（read-through），不复制密钥**：agent 无本地 profile 时运行时从共享 store 解析，secret 材料不拷进 agent sqlite。来源：https://docs.openclaw.ai/auth-credential-semantics （「Agent copy portability」节）
- **Git 备份 `--exclude-secrets` 的精确省略清单**是源码级契约（`src/state/secret-state-tables.ts`）：`device_identities`、`device_auth_tokens`、`device_pairing_*`、`secret_store_entries`、`mcp_oauth_stores`、各渠道插件凭据 scope 等整表省略；**从脱敏备份恢复后必须重新登录/重新配对设备**。来源：https://docs.openclaw.ai/cli/backup
- **ratchet 型渠道凭据不可时光倒流**：官方警告恢复归档是 time travel，**WhatsApp 等带 ratchet 状态的渠道可能失步需重新 linking**；审批/去重态也回滚。来源：/install/migrating、/cli/backup
- **设备身份不共享**：异地备份 namespace 有 `owner.json` 设备归属声明，「相同主机名不代表共有」；克隆体同时运行共享同一 device identity 必须用独立 namespace；接管退役设备的 namespace 要 `--claim-namespace` 且应先停旧机。来源：https://docs.openclaw.ai/concepts/storage-locations
- **设备/节点配对是独立的双边注册动作**，不是复制文件：`openclaw devices join-code` 签发一次性 node onboarding URL（新机用 `npx openclaw connect <url> --service --session-host`）；`openclaw pair <code>` 批准浏览器（10 分钟、一次性、operator.admin）；node 角色可由 SSH 校验自动批准；token 可 rotate/revoke。来源：https://docs.openclaw.ai/cli/devices ；/cli/pair ；/cli/nodes
- 密钥存放：模型/渠道凭据在 SQLite 表；**macOS Keychain 的使用主要出现在迁入 Claude/Codex 时读取其原生存储**（弹 Keychain 授权）；OpenClaw 自身另有 file/env/exec/store SecretRef 与 shared secret store。本机任务背景所称「keychain + SQLite secret store」与此一致（keychain 侧主要存被集成 CLI 的凭据）。

#### B2. 其他运行时的凭据边界（换机不可复制性的旁证）

- **Claude Code**：macOS 上 OAuth token 在系统 **Keychain**（条目名 `Claude Code-credentials`，非默认 config dir 时带路径 SHA-256 前 8 位后缀）；Linux/Windows 才落 `~/.claude/.credentials.json`（0600）；macOS 版会主动删除该文件迁入 Keychain。headless `--bare` 甚至**不用订阅登录**，要求 `ANTHROPIC_API_KEY`。即：订阅身份绑设备原生凭据库，换机＝重新登录，CI 用 API key。来源：code.claude.com/docs/en/settings、/headless（官方）；Keychain 服务名细节来自社区实测，标注为旁证。
- **Codex CLI**：官方配置项 `cli_auth_credentials_store = "file" | "keyring" | "auto" | "ephemeral"`——`file` 落 `$CODEX_HOME/auth.json`（默认 `~/.codex`），官方明确「treat it like a password… don't commit/share」；`keyring` 用 OS 凭据库；`ephemeral` 只在进程内存。CLI 与 IDE 扩展共享缓存登录，任一处登出另一处需重登。来源：https://developers.openai.com/codex/auth
- **Gemini CLI**：Google 登录态在 `~/.gemini/oauth_creds.json`（0600），API key 走 keychain item `gemini-cli-api-key` 并以 `~/.gemini/gemini-credentials.json` 回退；社区 dotfiles 共识是 settings.json 可同步、凭据文件**绝不**同步（官方文档明确文件位置，「不可同步」为社区实践，官方未明确禁止）。来源：github.com/google-gemini/gemini-cli 官方 docs。
- **Windsurf**：自动 Memories **不随 git 传播**（官方：Memories 关联本地 workspace，另一 workspace 不可用；团队公共约定不能只靠 Memories）。来源：https://docs.windsurf.com/plugins/cascade/memories

### C. 其他主流运行时的「拷走即可复现 agent」官方定义

#### C1. Claude Code（配置/指令/能力三层分离最完整）

- **Settings 四文件 + 一私有状态文件**：
  - `~/.claude/settings.json`（user，本机全部项目）
  - `.claude/settings.json`（shared project，**提交进 git 全队生效**：permissions/hooks/plugins/env）
  - `.claude/settings.local.json`（本机本项目；Claude 首次写它时自动加全局 git exclude；手工自建需自己 gitignore）
  - `managed-settings.json`（组织托管，云端/MDM 下发，唯一能进 cloud session 的层）
  - 另有 `~/.claude.json` 为程序自写（账户细节、MCP 配置、per-project 信任态），**不需要手改**。
  - 来源：https://code.claude.com/docs/en/settings
- **指令文件层级 CLAUDE.md**（官方定位「context, not configuration」，不具强制力；强制靠 PreToolUse hook）：managed policy 路径 ＞ `~/.claude/CLAUDE.md`（user）＞ 项目 `./CLAUDE.md` 或 `.claude/CLAUDE.md`（随 git 共享）＞ `./CLAUDE.local.md`（本地，gitignore）；支持 `@path` 导入（最多 4 跳）、`.claude/rules/**` 路径作用域规则、可直接读仓库的 **AGENTS.md** 作为项目指令；建议每文件 <200 行。Auto memory 按 git 仓库分段（`~/.claude/projects/*/memory`），跨 worktree 共享但不随项目走。来源：https://code.claude.com/docs/en/memory
- **Subagents 两 scope**：`~/.claude/agents/*.md`（user，全项目可用）与项目 `.claude/agents/`（check in 给团队）；按 cwd 向上发现，同名就近优先。来源：https://code.claude.com/docs/en/sub-agents
- **MCP 三 scope**：local（默认，写 `~/.claude.json` 的 per-project 段，私有）、**project（`.mcp.json` 提交即全队共享，首次有信任批准）**、user（`claude mcp add --scope user`）；另有 managed。来源：https://code.claude.com/docs/en/mcp
- **Headless**：`claude -p`（非交互、stdin/stdout、JSON/stream-json 输出）；`--bare` 跳过 hooks/skills/commands/subagents/MCP/auto-memory/CLAUDE.md 以加速（但仍读 settings 与权限规则），官方推荐脚本/SDK 用 bare，未来将成为 `-p` 默认。来源：https://code.claude.com/docs/en/headless
- 官方对「哪些文件拷走复现」的答案因此非常清晰：**提交 `.claude/settings.json` + `CLAUDE.md`/`.claude/rules` + `.claude/agents/` + `.mcp.json` + `.claude/skills/`；每台机器各自登录（Keychain）、各自维护 local 文件**。

#### C2. OpenAI Codex CLI

- 配置 7 层优先级（高→低）：CLI flags/`--config` ＞ 项目 `.codex/config.toml`（从 repo root 到 cwd，就近胜，**仅信任项目**）＞ `--profile` 选择的 `~/.codex/<name>.config.toml` ＞ 用户 `~/.codex/config.toml` ＞ 云托管默认 ＞ `/etc/codex/config.toml` ＞ 内建默认。
- **项目层禁写机器本地键**：`model_providers`、`model_provider`、auth、notify、`profiles`、otel 等出现在项目 `.codex/config.toml` 会被忽略——官方硬性划清「可随仓库的」与「留机器上的」边界。
- AGENTS.md 官方合并顺序：① `~/.codex/AGENTS.md`（个人全局）② repo 根 `AGENTS.md`（团队共享）③ cwd 的 `AGENTS.md`（子目录细则）；仅在 project root（最近 `.git`）到 cwd 之间发现，可用 `project_root_markers` 加标记；也支持 `project_doc_fallback_filenames=["CLAUDE.md"]` 兼容。
- 来源：https://developers.openai.com/codex/config-basic 、/config-reference ；github.com/openai/codex README 与 issues 中官方说明（旁证）。

#### C3. Google Gemini CLI

- Settings 两级：`~/.gemini/settings.json`（user，全 session）与项目根 `.gemini/settings.json`（项目覆盖 user 与默认）；可配置 `mcpServers`、sandbox、默认模型等。
- 上下文文件层级加载：`~/.gemini/GEMINI.md`（全局）→ cwd 向上至 project root 的各级 GEMINI.md（含祖先目录）→ 向下子目录扫描（默认 200 目录上限，`context.discoveryMaxDirs` 可调）；文件名可用 `context.fileName` 改成 `AGENTS.md` 等；支持 `@path` 导入；footer 显示加载文件数，`/memory show` 可检查实际拼接结果。
- 来源：https://github.com/google-gemini/gemini-cli/blob/main/docs/reference/configuration.md

#### C4. Cursor

- 官方四类规则：**Project Rules**（`.cursor/rules/*.mdc`，版本控制随仓库；plain `.md` 会被忽略；四种激活方式：Always / Intelligent / 按 globs 指定文件 / Manual @mention）、**User Rules**（账号级，存服务端设置不落在文件系统，跨所有项目）、**Team Rules**（团队仪表盘下发，Team/Enterprise）、**AGENTS.md**（纯 Markdown 的可移植替代）。优先级 Team → Project → User。
- 来源：https://cursor.com/docs/context/rules
- 含义：跨工具可移植的规则用 AGENTS.md；Cursor 专有激活元数据才放 .mdc。

#### C5. Windsurf（现 Devin）

- Global Rules：`global_rules.md`（UI 中编辑，本机跨 workspace，6,000 字符上限）；Workspace Rules：`.windsurf/rules/*.md`（随 git 共享，每文件 12,000 字符，frontmatter `trigger` 决定 always/glob/model/manual 激活；旧 `.windsurfrules` 根文件仍读；新位置也接受 `.devin/rules`）；System-Level Rules（企业：`/Library/Application Support/Windsurf/rules/`、`/etc/windsurf/rules/`、`C:\ProgramData\...`，MDM 下发、用户不可改）。规则从 cwd、子目录、向上到 git root 自动发现并去重。
- Memories 自动生成、本地、不随 git、按 workspace 隔离。
- 来源：https://docs.windsurf.com/plugins/cascade/memories

### D. 跨厂商的共同模式（行业事实归纳）

1. **指令/规则与配置与密钥三者分离**：可随 git 走的（指令、项目设置、agent 定义、MCP 服务器**声明**、技能）vs 只留本机的（密钥、OAuth、设备配对、本地覆盖）——每家都用文件位置/scope 显式编码这条边界（Claude 的 settings.local 自动 gitexclude、Codex 项目层禁写 auth/provider 键、OpenClaw 的 state/workspace 两树）。
2. **分层合并 + 就近优先**是通用心智模型：managed/enterprise ＞ user/global ＞ project（随 VCS）＞ local override。
3. **AGENTS.md 正成为跨工具中立标准**：Codex/Cursor/Windsurf/Claude Code（可读）/OpenClaw（workspace 主指令文件同名）都以 AGENTS.md 为项目级可移植指令载体。
4. **身份不复制，只重新认证/配对**：Keychain/keyring/OAuth 文件全部按「密码级资产」对待；headless/CI 统一走 API key 环境变量（Claude `--bare` + `ANTHROPIC_API_KEY`、Codex `ephemeral`、OpenClaw `agent exec` 复用配置凭据 + onboarding 命令传参）。
5. **声明可复制、运行时可再生层不复制**：OpenClaw 明确不归档 node_modules/工具链/符号索引并给重建命令；其余厂商靠「重新安装 CLI/扩展」隐含同语义。
6. **校验与修复内建**：OpenClaw 把 doctor/verify 做成换机 SOP 组件；Claude Code 有 `/doctor prompt-audit`；其余厂商官方未明确提供移植校验器。

---

## ③ 对本系统（L0–L4 个人 AI 助手系统）的可移植性启示

> 目标：随时/简单/完整地复制、优化、迭代，结构清晰可见，从总纲重构架构文档（现 v7.3）。

1. **总纲第一层就画两个 portability domain**：①「人格/能力/知识」域（workspace 仓：AGENTS/MEMORY/USER/SOUL/IDENTITY、L0–L4 资产、docs/ADR、skills、agents 定义）——目标是 git clone 即得；②「运行时身份/状态」域（state 目录：sqlite、credentials、secret store、设备配对、会话）——目标是 `backup restore + doctor` 即得，**绝不混入仓库**。现状把大量系统资产建在 workspace 仓内符合 OpenClaw 技能发现优先级（workspace/skills 最高优先级），方向正确。
2. **把官方换机 SOP 固化为我们自己的 L0 runbook**：`gateway stop → backup create --verify → 新机 install → restore --target → doctor → restart → status`，并补我们特有的 launchd 调度、keychain 项、SQLite secret store、外部脚本绝对路径的「第三域：机器基础设施」检查单（官方 SOP 不覆盖 launchd 与第三方 CLI 安装，见④）。
3. **每台机器的差异显式化、不进仓库**：参照 Claude `settings.local.json` / Codex 项目层禁写机器键的做法，把机器本地值（路径、token、主机名、端口、node id）统一收口到 `$include` 的本地片段 + SecretRef/env，仓库内只留占位符；架构文档中给一份「可复制文件白名单 / 机器本地文件清单」。
4. **凭据零复制原则写入总纲**：OAuth/设备配对定义为「新机重新登录/重新配对」资产；迁移演练用 `--exclude-secrets` 的 git 备份验证「无密钥也能恢复结构」；WhatsApp 类 ratchet 渠道单独标注「恢复即重连」；文档明示不要把 refresh token 当可移植数据（与官方 token sink 语义一致）。
5. **以 AGENTS.md 为跨运行时中立接口**：我们已用 AGENTS.md 作 workspace 主指令；建议在总纲声明「AGENTS.md 是可被 Codex/Cursor/Windsurf/Claude Code 复用的可移植指令层，OpenClaw 特有的调度/门禁语义放配套文档而非仅写进 AGENTS.md」，降低单一运行时锁定。
6. **能力资产对齐官方发现机制**：可移植能力优先放 `workspace/skills/`（或 `.agents/skills/`，后者还能被 Codex/Claude 的 `~/.agents` 生态复用）；插件只放「声明 + 配置」，重装命令入 runbook；agent roster 保持纯配置（`agents.entries`），不在文档外保存隐式状态。
7. **备份体系直接用官方四原语，自建层只做编排**：日常用 workspace 私有 git（人格域）+ `backup git --all --push --exclude-secrets`（状态域增量脱敏）+ 定期全归档 verify（完整恢复演练）；不需要自造 sqlite 拷贝逻辑——官方明确禁止拷贝活库文件，且有全局快照去 delivery queue 的防重放语义。
8. **把 `doctor`/`verify`/`status --json` 接进我们的门禁与巡检**：换机/升级后自动跑 doctor 并把结果存档；备份新鲜度（14 天 hint）纳入现有 scheduler-guard 类审计。
9. **schema 版本契约约束我们的迭代节奏**：换机归档跨 OpenClaw 大版本时，遵循「旧快照可被新版验证/恢复、新库不可被旧版打开」——恢复演练应在同版本进行，升级走 guarded update；总纲应注明 OpenClaw 最低版本基线（当前本机 2026.12.1）。
10. **headless 是可复制流水线的前提**：批量验收/新机初始化用 `agent exec` 与 `onboard --non-interactive`，避免把「人工在 TUI 点一遍」写进复制流程。
11. **多 profile 可用于「生产/演练」隔离**：在新机或同一机上用 `--profile` 做隔离恢复演练，不碰主身份，演练后销毁 profile——官方已提供路径隔离与 namespace 归属机制。
12. **绝对符号链接审计**：官方提醒绝对链接换机后目标可能失效；我们的文档盘点应显式列出 workspace/state 内的 symlink（如 plugin-skills 索引是可再生的，自定义绝对链接需人工复核）。

---

## ④ 官方能力 vs 我们需自建 对照表

| 可移植性需求 | OpenClaw/厂商官方已提供 | 我们需自建 |
|---|---|---|
| 人格/指令/技能/知识复制 | workspace 即普通目录，官方建议私有 git；skills 7 级发现；AGENTS.md 标准 | workspace 仓的 L0–L4 组织、ADR、架构总纲、提交纪律 |
| 全量状态备份/恢复/校验 | `backup create/verify/restore`（不原地、manifest、owner 校验） | 备份编排、异地位置初始化、定期演练与记录 |
| 状态增量/版本化备份 | `backup git`（JSONL，脱敏选项） | 私有仓管理、push 凭据、与 workspace 仓的边界 |
| 异地加密/保留 | storage locations（OCSTOR1、R2、retention、namespace 归属） | passphrase 托管（1Password 等）、位置生命周期 |
| 换机 SOP | 官方 4 步 + 验收清单 + 常见坑 | **launchd plist 迁移/重装、第三方 CLI（node/python/homebrew）、绝对路径、磁盘挂载、网络/代理环境**的补充 runbook |
| 凭据存储 | SQLite auth store、SecretRef（env/file/exec/store）、secrets 工具 | 与 macOS Keychain 中第三方 CLI 凭据的衔接清单、换机重新登录矩阵 |
| OAuth/设备身份 | token sink 语义；devices join-code/pair；rotate/revoke；脱敏表 | 「哪些集成新机必须重登/重配对」的台账与验收 |
| 配置可移植 | JSON5 单文件、`$include`、严格 schema、config 定点 CLI | 机器本地片段模板、占位符约定、环境差异白名单 |
| 多机/多实例 | `--profile`、`OPENCLAW_STATE_DIR/CONFIG_PATH/WORKSPACE_DIR`、namespace claim | 生产/演练/多机拓扑约定 |
| 插件/扩展复制 | 配置声明 + 安装源（ClawHub/npm/git/local）；node_modules 不归档+重装命令 | 自建插件/技能的发布通道（私有 git/本地打包）与版本钉选 |
| 跨系统迁入 | `migrate`（Claude/Codex/Hermes，含技能/MCP/记忆映射） | 无需自建；但从我们旧架构手工资产迁入需自备映射 |
| Headless/自动化 | `agent exec`、`infer --json`、`onboard --non-interactive` | 新机初始化脚本、E2E 验收剧本 |
| 升级兼容 | schema 契约、update 预检、doctor 迁移、pre-migration .bak | 我们自身资产的版本兼容矩阵与回归测试 |
| 移植后体检 | doctor/status/backup freshness | 接入自有巡检/门禁与报告归档 |
| 渠道连接态搬迁 | 全归档含 credentials；官方警告 ratchet 渠道可能需 relink | 逐一渠道的重连操作手册与最小停机方案 |
| 跨运行时中立 | AGENTS.md 被多家运行时识别 | 无（保持 AGENTS.md 中立即可） |
| 与 macOS 系统服务集成 | 官方未明确提供 launchd 编排（文档未把 launchd 作为移植单元；仅讲 Gateway service 管理） | **全部自建**：launchd jobs 清单、启用/禁用、与 `scheduler-guard` 类审计的对账 |
| 业务数据库/专有业务（L3/L4）复制 | 仅插件声明的 `backupResources` 进归档；workspace 内 sqlite 作为普通文件 | **自建**：contracts.db/delivery.db 等自有库的备份、一致性与恢复策略 |
| 桌面/浏览器/外设会话 | browser profile user-data 部分入归档（排除 Singleton*）；nodes 重新配对 | 浏览器登录态、外设 node 的重配手册 |

---

## ⑤ 未决问题

1. **workspace 仓与 state 目录的交叠边界**：我们把系统资产（含 plugins/agents 定义、config 片段、可能的脚本状态）都建在 `~/.openclaw/workspace` 内，而全归档默认既打 state 又打 workspace——哪些自有文件应被 `.gitignore`、哪些应只在 state 备份里出现，需要在架构总纲中给出权威划分（官方只给原则，未给我们这种「系统即仓库」布局的专门指南——官方未明确）。
2. **launchd 调度的官方可移植性立场**：OpenClaw 文档讲 cron/automation 在 Gateway 内的备份与 `backup enable` 的 Gateway-owned 计划，但**未明确**说明宿主机 launchd 用户作业的迁移/重建是否有内建命令；需要再调研我们是否应把调度整体迁到 `openclaw cron`/backup 自带计划，还是继续自建 launchd 并补恢复工具。
3. **自有 SQLite（contracts.db、delivery.db 等）如何纳入官方备份**：它们不在受管数据库清单也不是插件 `backupResources`，全归档仅按 workspace 普通字节复制（无一致性保证）。是否把它们声明为插件 backupResource、或自管快照机制，需在设计阶段决策。
4. **Keychain 项的权威清单**：OpenClaw 自身有多少凭据落在 macOS Keychain（对比被集成 CLI 的 Keychain 项），官方文档未给完整清单；需要在本机实测 `security dump-keychain` 与 sqlite 表对照后形成换机重导表。
5. **多机并发运行的身份冲突**：同一归档在两台 Mac 同时激活会共享 device identity 与渠道会话（官方只对备份 namespace 给了 claim 规则，并警告「克隆体同时运行」），渠道侧是否导致互踢/封号，需要逐渠道实测，官方未明确给出多机并发操作指南。
6. **`backup git --push` 脱敏后恢复的完整重放工作量**：官方列出省略表并要求重登/重配对，但「结构完整、凭据为空」的最小可运行恢复需要多少人工步骤，尚无官方 runbook，需我们做一次实测演练补全。
7. **跨版本归档恢复窗口**：官方说快照支持「supported older schema versions」，但未给具体 N 个版本的支持窗口数字；长期冷备保留策略需另查版本化文档或实测。
8. **AGENTS.md 中立层与 OpenClaw 富语义的取舍**：把多少规则留在中立 AGENTS.md、多少放 OpenClaw 配置/hook/门禁，官方无迁移指南，需要我们在建总纲时定一条自己的取舍原则。

---

### 附：核心官方来源索引

- OpenClaw 迁移：https://docs.openclaw.ai/install/migrating ｜备份指南：https://docs.openclaw.ai/install/backups ｜备份 CLI：https://docs.openclaw.ai/cli/backup ｜跨系统迁移：https://docs.openclaw.ai/cli/migrate
- OpenClaw 磁盘布局：https://docs.openclaw.ai/help/faq/where-things-live-on-disk ｜workspace：https://docs.openclaw.ai/concepts/agent-workspace ｜配置：https://docs.openclaw.ai/gateway/configuration
- OpenClaw OAuth：https://docs.openclaw.ai/concepts/oauth ｜凭据语义：https://docs.openclaw.ai/auth-credential-semantics ｜SecretRef：https://docs.openclaw.ai/reference/secretref-credential-surface
- OpenClaw 存储位置：https://docs.openclaw.ai/concepts/storage-locations ｜设备：https://docs.openclaw.ai/cli/devices ｜doctor：https://docs.openclaw.ai/cli/doctor ｜skills：https://docs.openclaw.ai/tools/skills
- Claude Code：https://code.claude.com/docs/en/settings ｜/memory ｜/headless ｜/mcp ｜/sub-agents
- Codex：https://developers.openai.com/codex/config-basic ｜/config-reference ｜/auth ｜https://github.com/openai/codex
- Gemini CLI：https://github.com/google-gemini/gemini-cli/blob/main/docs/reference/configuration.md
- Cursor：https://cursor.com/docs/context/rules ｜Windsurf：https://docs.windsurf.com/plugins/cascade/memories
