# 调研 05：跨 AI 系统可移植架构——中性总纲 + 每系统适配槽（OpenClaw / WorkBuddy / OpenAI 等）

> FDE DISCOVERY 阶段 · 调研员：调研 5 子代理（跨系统适配主题） · 日期：2027-01-01（Asia/Shanghai）
> 方法：web_search / tavily_search / tavily_extract / web_fetch，**20 个不同查询 + 深读 20+ 来源**（含 WorkBuddy 官方 open.workbuddy.cn 三页全文、OpenAI Codex 官方文档两页、Claude Code 官方 settings/memory 页、agents.md 与 agentskills.io 规范原文）。
> 标注约定：【事实】= 官方文档/规范/发布物可核实内容（附 URL）；【观点】= 作者/社区主张；【营销】= 厂商宣传口径需打折。
> 核实日期：2027-01-01。本地系统事实来自 `/Users/bangcle/.openclaw/workspace` 实读（架构文档 00-system-architecture.md v7.3、L0-L4 目录、37 个层内 skill 的 frontmatter 抽样）。

---

## ① 调研覆盖（查询清单）

| # | 查询（引擎） | 命中核心来源 |
|---|---|---|
| 1 | WorkBuddy AI agent platform（tavily advanced） | workbuddy.ai / workbuddy.cn 官网、Tencent Cloud techpedia、Gate News、eigent.ai 评测 |
| 2 | WorkBuddy open platform Skill Expert Connector MCP docs（tavily） | open.workbuddy.cn/en/docs/connector、/docs/expert、aistacknav 教程、Pangolinfo 接入指南 |
| 3 | open.workbuddy.cn skill / expert / connector 全文（tavily_extract） | 官方开发者文档三页（SKILL.md 结构、plugin.json、mcp.json、connector-meta.json） |
| 4 | WorkBuddy 任务栏 权限模式 规则（tavily） | workbuddy.cn/docs Task-Bar、Permission-Modes（官方中文文档）、neohoy WorkBuddy 手册、Awesome-OKF 事实登记 F-001~F-520 |
| 5 | OpenAI Codex CLI config.toml AGENTS.md（tavily） | codegateway、diylabhub、traversaal、shipyard、cubic、dev.to |
| 6 | developers.openai.com codex agents-md / config-basic / rules（tavily + extract） | OpenAI 官方文档：AGENTS.md 指令链、7 级配置优先级、rules 沙箱外命令 |
| 7 | OpenAI Agents SDK agents handoffs guardrails（tavily） | openai.github.io/openai-agents-python（官方）、blaxel、techjacksolutions、promptfoo |
| 8 | GPTs export / retirement Assistants API（tavily） | help.openai.com（官方）、softdoes、tin.computer、masaischool、ai.setapp |
| 9 | Claude Code CLAUDE.md settings.json skills plugins headless（tavily） | code.claude.com/docs/en/settings（官方）、claude-code-architecture skill、hidekazu-konishi 参考、Claude Harnesses |
| 10 | Claude Code plugin format（tavily） | claudefa.st、bogdanmatasaru guide、jiezhi 官方镜像、Shiplight |
| 11 | Claude Code AGENTS.md native support（tavily） | code.claude.com/docs/zh-CN/memory（官方：v2.1.277+ 原生读 AGENTS.md）、dev.to、apidog、alexdunlop、travis.media |
| 12 | Google Gemini CLI GEMINI.md（tavily） | docs.cloud.google.com（官方）、agent-anatomy/gemini、harshthummar、agent-policy、gitagent adapter、AgentVera、willmendesneto |
| 13 | Cursor rules mdc Windsurf rules memories（tavily） | memorylake.ai、thepromptshelf、zyvop、prompttly、baeseokjae |
| 14 | CrewAI agents.yaml LangGraph LangChain declarative（tavily） | agents-lib.com、zylos.ai、IBM developer、deepwiki、mellea skills compiler |
| 15 | smolagents HuggingFace（tavily） | huggingface.co/blog/smolagents（官方）、HF docs、Groundy |
| 16 | agents.md open standard（tavily + extract） | agents.md（官方站全文）、context-v corpus、prompt-architects、ai-config、AddyOsmani、morphllm |
| 17 | Agent Skills open standard agentskills.io（tavily + extract） | agentskills.io/specification（规范原文）、agentpedia、stackness、clawdocx、aiagentslab、safeguard |
| 18 | MCP config portability .mcp.json（tavily） | dialmcp.com、mcp.tc、GitHub MCP discussion #2218、requesty、scalar、llms.blog、medium izgorodin |
| 19 | same agent config multi tools one source of truth（tavily） | agyn.io、neurycode、buildbetter、codex.danielvaughan、towardsai、mindstudio |
| 20 | capability profile graceful degradation multi runtime（tavily） | intl.cloud.baidu.com、AgentGoverning AG-722、agentpatternscatalog、tfsfventures、ProblemRider、Zylos |
| 21 | GitHub Copilot instructions skills .agents/skills（tavily） | docs.github.com（官方）、code.visualstudio.com（官方）、skillgild |
| 22 | Kubernetes control plane kubelet Terraform provider analogy（tavily） | plural.sh Virtual Kubelet、controlplane.com、Medium K8s 架构 |

---

## ② WorkBuddy / OpenAI / 各系统事实核查（带 URL）

### 2.1 WorkBuddy 是什么（官方口径）

**【事实】** WorkBuddy 是腾讯出品的「全场景 AI 办公工作台」（国内站 workbuddy.cn 与海外站 workbuddy.ai 同产品；Google Play 开发者登记为 Tencent Mobility Limited）。核心定位与 OpenClaw 不同：**它是面向最终用户的「任务 → 编排 → 并行专家 → 交付成果」的办公 Agent 平台**，而非可编程的个人助手运行时。
来源：https://www.workbuddy.cn 、https://www.workbuddy.ai 、https://play.google.com/store/apps/details?id=com.tencent.workbuddy.app （【官方】2027-01-01 核实）

**四大能力支柱**（Tencent Cloud 官方 techpedia）：Personal Assistant（一句话端到端执行）、Expert Center（100+ 领域专家虚拟团队并行协作）、Skills Marketplace（基于 MCP 生态 + 可定制 Skills）、Office Ecosystem（腾讯办公生态打通 + 移动远程控制）。底层模型编排走 Tencent Cloud TokenHub 多模型统一编排，内置模型含 GLM-5.3、Deepseek-V4、Kimi-K3、MiniMax-M3、Hy4 等多家模型（F-196 事实登记）。
来源：https://www.tencentcloud.com/techpedia/144197 （【官方】）；https://awesome-flexloop.github.io/awesome-okf/bundles/jishu/ai/ecosystems/tencent/workbuddy-official-docs/references/article-source.html （【第三方事实登记】F-001~F-520，逐条标注官方页来源与核验状态）

**与 OpenClaw 的异同**：
- 同：都支持 **SKILL.md 技能**（且官方文档明确「兼容 OpenClaw 社区技能导入」——见下方 2.1.1）、都支持 **MCP 连接器**、都有**权限/沙箱**概念、都有**多通道远程控制**（WorkBuddy：微信/企微/QQ/飞书/钉钉/Slack/Telegram/Discord；OpenClaw：WeCom + webchat 等通道插件）。
- 异：WorkBuddy 是**桌面/移动端办公产品 + 云端开放平台**，无本地可编程 agent 定义文件体系；OpenClaw 是**本地运行时 + 工作区文件（AGENTS.md/SOUL.md/USER.md）+ 插件 SDK**。WorkBuddy 的「规则入口」是 UI 内的「自定义指令/全局个人偏好指令」，而 OpenClaw 的规则入口是工作区 AGENTS.md 文件。
来源：https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Task-Bar （【官方】）；https://docs.openclaw.ai/concepts/agent-workspace （【官方】OpenClaw 工作区文件映射：AGENTS.md = operating instructions）

#### 2.1.1 WorkBuddy 开放平台（2026-09-02 上线）——四层能力模型【事实】

WorkBuddy Open Platform 于 2026-09-02 正式上线，开放 Buddy 应用、专家（Expert）、技能（Skill）、连接器（Connector）、硬件五类生态能力，100+ 合作伙伴。开发者通过 **Skill / Expert / Connector 三类接口**接入：
- **Skill = 方法层**：「怎么做」。官方 Skill 文档的结构为 `{skill-name}/SKILL.md（必须）+ references/ + scripts/ + templates/`；SKILL.md 为 YAML frontmatter + Markdown 正文，frontmatter 字段含 `name / display_name / description / description_zh / examples / version / author` 等（注意：**比 agentskills.io 六字段多了 display_name/examples/version 等自有字段**，是其私有方言）。
- **Expert = 角色层**：「稳定的角色与任务编排」。`plugin.json` 定义 agent（头像/展示信息），可声明依赖 Skills、MCP 与既有 Connector；也可在插件根放 `.mcp.json`（**标准 MCP 配置格式**，字段 `url / type / headers / x-workbuddy`）。
- **Connector = 入口层**：「外部能力的产品化分发」。包结构 `connector-meta.json + mcp.json 或 cli.json + icon + skills/{skill-name}/SKILL.md`；官方明确推荐 **MCP + Skill** 方案（MCP 已有标准工具描述，Skill 可选；CLI + Skill 仅适合成熟跨平台 CLI，Skill 强烈推荐）。
- **MCP = 协议层**：官方文档称「MCP 是连接器应优先采用的连接协议」，要求 HTTPS 远程 MCP（SSE / Streamable HTTP）、单请求 30 秒内响应、涉及用户数据必须鉴权（OAuth server-side 或 Token 表单）。
来源：https://open.workbuddy.cn/en/docs/skill 、https://open.workbuddy.cn/en/docs/expert 、https://open.workbuddy.cn/en/docs/connector （全部【官方】文档全文核实）；https://www.gate.com/news/detail/tencent-workbuddy-open-platform-launches-with-100-partners-26557526 （【新闻】开放平台上线时间）

**关键结论**：WorkBuddy 的 Skill 体系与 Agent Skills 开放标准**同构**（SKILL.md + references/scripts），只是 frontmatter 有私有扩展字段；其 MCP 配置直接采用标准 mcpServers 格式。这意味着**「标准 SKILL.md + 标准 MCP server」资产可以在 WorkBuddy 与 OpenClaw/Claude Code/Codex 之间直接复用**，差别只在打包形态（WorkBuddy 要求上传到开放平台或市场）与 frontmatter 方言字段。

#### 2.1.2 WorkBuddy 的规则入口【事实+部分社区推测】

WorkBuddy 官方中文文档中的「规则」载体是 **UI 内的自定义指令**：任务栏支持工作模式（默认 Agent 模式 / 仅问答 Ask 模式 / 目标模式 /goal）、选择技能（内置 20+ 技能包 + 兼容 OpenClaw 社区技能导入 + 自然语言创建自定义技能）、连接第三方应用（连接器 = MCP）、权限管理（默认权限 vs 完全访问权限，后者为全局开关）。
来源：https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Task-Bar 、https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Permission-Modes （【官方】）

**关于 AGENTS.md**：官方文档未见「自动读取仓库根 AGENTS.md」的明确机制描述；但社区教程普遍把 `AGENTS.md`（或「工作区规则.md」）放在固定工作目录根作为「写给 AI 的入职须知」（腾讯云开发者社区文章、X 万字教程：「任何对话中都会初始加载」）。AgentClaw 规则生成器把 WorkBuddy 的规则路径标为「工作区设置 / 自定义指令栏」，并说明「WorkBuddy 则直接粘贴进『自定义指令』」。
来源：https://developer.cloud.tencent.com/article/2709139 （【观点/教程】）；https://www.agentclaw.net/tools/rules-generator （【工具方说法】）；⚠️ 此点官方未明示，**列为未决问题（见 ⑤）**——设计适配槽时需以「自定义指令粘贴」为兜底通道。

### 2.2 OpenAI 侧

#### 2.2.1 Codex CLI（官方口径）【事实】

- **两类文件分工**：`config.toml` = 机器/工具配置（模型、reasoning effort、审批策略、沙箱、MCP、hooks、rules）；`AGENTS.md` = 行为指导（每次会话首轮注入，跨模型升级存活）。官方文档：「Codex reads `AGENTS.md` files before doing any work」「config.toml says how Codex runs, AGENTS.md says what it should know」。
- **AGENTS.md 指令链**（官方）：全局 `~/.codex/AGENTS.md`（或 `AGENTS.override.md`，二选一取首个非空）→ 从项目根（git root）向下到 cwd，每目录按 `AGENTS.override.md → AGENTS.md → project_doc_fallback_filenames` 顺序，每目录最多取一个文件，从根向下拼接、靠 cwd 近的在后（冲突时优先）。`project_doc_max_bytes` 默认 32 KiB（官方示例 65536）。
- **config.toml 7 级优先级**（官方）：CLI flags/`--config` → 项目 `.codex/config.toml`（仅受信任项目，自根向下近者胜）→ `--profile` 配置文件 → 用户 `~/.codex/config.toml` → 云托管默认 → 系统 `/etc/codex/config.toml` → 内置默认。项目 `.codex/` 层（config/hooks/rules）仅在该项目被 trust 后才加载。
- **Rules**（官方）：`rules/` 目录放 `.rules` 文件，控制沙箱外命令执行（prefix_rule：allow/prompt/forbidden），管理员可用 `requirements.toml` 强制。
- **Skills**：Codex 用 `.agents/skills/`（Agent Skills 开放标准共享目录）与 `~/.agents/skills/`；SKILL.md 保持标准六字段，OpenAI 专属配置放 sidecar `agents/openai.yaml`（interface 展示 / policy 调用策略如 `allow_implicit_invocation` / dependencies 如 MCP 工具）。OpenAI 把技能打包为 **plugins**（含 skills + apps + MCP servers + hooks），ChatGPT 与 Codex 共享插件目录。
- **MCP**：`[mcp_servers]` TOML 表，项目级在 `.codex/config.toml`（受信任才加载）。
来源：https://developers.openai.com/codex/agent-configuration/agents-md 、https://developers.openai.com/codex/config-file/config-basic 、https://developers.openai.com/codex/agent-configuration/rules 、https://developers.openai.com/codex/learn/best-practices （全部【官方】）；skills/plugins 见 https://wefaro.com/plugins/agent-skills/codex 、https://opentools.ai/resources/codex-skills-and-plugins （【第三方深读】）

#### 2.2.2 OpenAI Agents SDK【事实】

Python/TS 库，核心原语：**Agent**（dataclass：name + instructions + tools + handoffs + guardrails + mcp_servers + sessions）、**Tools**（@tool / function_tool，自动 schema + Pydantic 校验）、**Handoffs**（转移会话给专家 agent，模型把 handoff 视为工具；可用 input_filter 裁剪历史）、**Guardrails**（input/output guardrail，tripwire 可中断运行；agent 级 guardrail 只在链首/链尾生效，工具级 guardrail 附着于具体函数工具——注意：**与 OpenClaw 的 PreToolUse/PostToolUse hooks 是同一类「工具调用前/后校验」概念，但 OpenClaw 的 hooks 是运行时生命周期事件机制，SDK 的 guardrail 是代码内对象**）、**Sessions**（SQLite 持久会话记忆）、**Sandbox agents**（隔离工作区）、Tracing。
配置形态：**全代码内声明**（Python/TS），**无中立配置文件**；可经 promptfoo 等第三方以 YAML 文件加载（`agent: file://path`）。即：Agents SDK 的「agent 定义」不是可复制的文件，而是代码——跨系统复用只能靠「指令文本 + 工具列表」的语义映射。
来源：https://openai.github.io/openai-agents-python/ 、https://openai.github.io/openai-agents-python/agents （【官方】）；https://www.promptfoo.dev/docs/providers/openai-agents （【第三方】YAML 加载形态）

#### 2.2.3 GPTs / Assistant API / Agent Builder——全部走向退休【事实】（重要风险信号）

- **Custom GPTs**：2026-12-11 全计划退休（FedRAMP/延期企业至 2027-02-28）；迁移方向 = **plugins**（GPT 的 instructions 变成 plugin 内的 skill，knowledge 文件随迁，actions 需重建为 app 或自定义 MCP server；conversation starters 不迁移）。新 GPT 创建已于 2026-10-26 结束。
- **Assistants API**：2026-08-26 已 sunset，替代 = **Responses API + Conversations API**。
- **Agent Builder**：2026-11-30 关闭，替代 = **Agents SDK / ChatGPT workspace agents**。
- **GPT Actions**：基于 OpenAPI schema 的 function calling 封装，认证 None/API key/OAuth。
- **无原生导出**：官方无「导出 GPT 包」功能（第三方才提供备份工具）。
来源：https://help.openai.com/en/articles/9442513-configuring-actions-in-gpts 、https://help.openai.com/en/articles/8554397-creating-and-editing-gpts （【官方】）；https://softdoes.com/services/ai/custom-gpt-migration 、https://tin.computer/blog/custom-gpts-retire-december-11-migration-guide （【第三方】时间线汇总 2026-11-24 核实）；https://ai.setapp.com/blog/ai-model-deprecations-and-retirements （【第三方】）

**关键结论**：OpenAI 自身正把「自定义 GPT（无文件配置）→ skill-in-plugin（SKILL.md 文件化）」——**与 Agent Skills 开放标准收敛**。ChatGPT/Codex 的插件 = skills + MCP + apps，正是「SKILL.md + mcpServers」的组合，这与 WorkBuddy、Claude Code 插件的骨架一致。**「插件化 + SKILL.md + MCP」已成为跨厂商事实标准**。

### 2.3 Anthropic Claude Code【事实】

- **规则入口**：`CLAUDE.md`（企业 managed → 项目 `.claude/CLAUDE.md`/`./CLAUDE.md` → 用户 `~/.claude/CLAUDE.md` 多级，全部加载不互斥；`CLAUDE.local.md` 个人偏好、gitignore）；`@import` 语法（如 `@AGENTS.md`，相对路径、可嵌套 4 层）；`.claude/rules/*.md` 自动加载规则；**v2.1.277（2026-09-18）起原生支持直接读 AGENTS.md**（当工作目录及以上无 CLAUDE.md 时；可经 `/config` 的 Project instructions 设为 `claude-md / agents-md / claude-md-and-agents-md`）。
- **settings.json**（6 级：managed → file-managed → CLI → local → shared → user）：permissions（allow/ask/deny）、hooks、env；`settings.local.json` gitignored；org 用 `managed-settings.json` 强制。
- **Skills**：`.claude/skills/<name>/SKILL.md`（项目/用户），frontmatter 共 20 字段（6 个规范字段 + `when_to_use / hooks / context / disable-model-invocation / user-invocable / argument-hint` 等私有扩展）——**带私有扩展的 skill 离开 Claude Code 会失效**，claude.ai 上传/`package_skill.py` 对非六字段报 `Unexpected key(s)` 错误。
- **Plugins**：`.claude-plugin/plugin.json` manifest + 根目录 `skills/ + agents/ + hooks/hooks.json + commands/ + .mcp.json`（只有 plugin.json 在 .claude-plugin/ 内）；插件 skill 命名空间 `/plugin-name:skill-name`；插件 hook 与 settings.json 的 hooks 同 schema。
- **Subagents**：`.claude/agents/*.md`（独立上下文窗口 + 独立工具限制）；**workflows**：`workflows/*.js`。
- **Headless**：`claude -p`（--print）非交互、`--allowedTools`、`--json-schema`、GitHub Action/定时任务/pre-commit 集成；headless 复用同一 settings/hooks/permissions。
- **MCP**：项目 `.mcp.json`（git 共享，交互会话首次使用需批准）、本地/用户 `~/.claude.json`、`claude mcp add`；远程条目 `type: "http" + url`。
来源：https://code.claude.com/docs/en/settings 、https://code.claude.com/docs/zh-CN/memory （【官方】）；https://jiezhi.github.io/dochub/claude-code/plugins__create （【官方镜像】）；https://claudefa.st/blog/tools/mcp-extensions/plugins-distribution 、https://www.shiplight.ai/blog/claude-code-plugins （【第三方】）；AGENTS.md 原生支持时间线：https://www.alexdunlop.com/writing/claude-md-vs-agents-md 、https://dev.to/valyuai/claude-code-now-supports-agentsmd-natively-heres-how-it-actually-works-5nl （【第三方】交叉核实 v2.1.277 / issue #6235 2026-08-17 closed）

### 2.4 Google Gemini CLI【事实】

- **规则入口**：`GEMINI.md` 三层：全局 `~/.gemini/GEMINI.md` → 项目根及父目录 → 子目录 JIT（工具触碰子目录文件时加载该子目录及祖先的 GEMINI.md）；`@./path` 导入；**可在 `.gemini/settings.json` 设 `context.fileName: ["AGENTS.md","GEMINI.md"]` 直接复用 AGENTS.md**（官方与社区一致确认）。
- **settings.json**：用户 `~/.gemini/settings.json`、项目 `.gemini/settings.json`、系统级（/etc/gemini-cli/settings.json）；model / allowedTools / approvalMode / hooks / mcpServers。
- **Skills**：`.gemini/skills/` 与 `.agents/skills/`（官方迁移指南显示 `.agents/skills/` 是共享路径别名且优先）。
- **自定义命令**：`.gemini/commands/*.toml`；扩展/插件体系存在（Gemini 也有 hooks/extensions）。
- **MCP**：mcpServers 在 settings.json；per-server `trust/includeTools/excludeTools/timeout` 私有字段；env 用 `$VAR`/`${VAR}`。
- **Gemini Gems**：个人 Gems 2026-11-17 只读、2026-12-17 消失（比 Custom GPTs 晚 6 天），转向 **SKILL.md-based Gemini Skills**——又一个「私有助手格式 → 开放 SKILL.md」的迁移案例。
来源：https://docs.cloud.google.com/gemini/docs/codeassist/use-agentic-chat-pair-programmer （【官方】GEMINI.md 位置表）；https://github.com/agent-anatomy/gemini 、https://www.harshthummar.in/blog/gemini-cli-setup-guide 、https://agentvera.dev/en/blog/how-to-use-gemini-cli （【第三方】）；Gems 退休：https://tin.computer/blog/custom-gpts-retire-december-11-migration-guide （【第三方】）

### 2.5 Cursor / Windsurf【事实】

- **Cursor**：旧 `.cursorrules`（已弃用、Agent 模式忽略）→ 新 `.cursor/rules/*.mdc`（YAML frontmatter：`description / globs / alwaysApply` + 四种激活模式 always/auto/glob/manual）；用户级 `~/.cursor/rules/`；**原生支持 AGENTS.md**（与 .mdc 并存时都读）；Notepads（可复用提示词）；MCP：`.cursor/mcp.json`（项目）/ `~/.cursor/mcp.json`（全局）。
- **Windsurf**：旧 `.windsurfrules`（兼容）→ `.windsurf/rules/*.md`（frontmatter `trigger: always_on / glob / model_decision` + `globs`，**单文件 6000 字/合计 12000 字硬上限**）；全局 `~/.codeium/windsurf/memories/global_rules.md`；**Cascade Memories**（会话中自动生成的持久记忆，工作区级，免费）——这是其区别于 Cursor/Claude Code 的独有能力；也读 AGENTS.md。
- **迁移关系**：`.cursorrules → .windsurfrules` 需手工转换（15-30 分钟/仓库）；两家互不读对方 rules 格式，**AGENTS.md 是唯一两边都认的中性载体**；MCP-based 记忆层（如 MemoryLake）可让两 IDE 读同一源。
来源：https://www.memorylake.ai/en/blogs/migrate-cursor-rules-to-windsurf 、https://thepromptshelf.dev/blog/windsurf-vs-cursor-vs-agents-md-2026 、https://zyvop.com/prompt-rules-quality-for-cursor-windsurf-and-claude-code-the-complete-developer-guide-rk7u5 、https://prompttly.com/resources/cursorrules-vs-windsurf-rules 、https://baeseokjae.github.io/posts/windsurf-memories-guide-2026 （【第三方】，多源交叉）

### 2.6 LangChain/LangGraph / CrewAI / smolagents【事实】

- **CrewAI**：**YAML-first 声明式**——`config/agents.yaml`（role/goal/backstory + `{topic}` 占位符）+ `config/tasks.yaml`（description/expected_output/agent/context）+ `crew.py`（@CrewBase + @agent/@task/@crew 装饰器绑定）+ Flows（@start/@listen/@router 过程式扩展）；CLI 可脚手架。**CrewAI 是「agent 定义可文件化」的最佳框架例**。
- **LangGraph**：程序化 TypedDict state + node 函数 + 图结构，checkpoint/中断/恢复（适合长任务与人工审批中点）；无中立配置。
- **Google ADK**：Agent Config YAML（2025-08）+ Visual Agent Builder（拖拽生成 YAML），显式「visual ↔ YAML ↔ Python」升级路径——**业界「声明式中性层 + 代码可编程」双轨的最明确表述**。
- **n8n**：可视化节点编排 + Workflow Tool 委派子 agent。
- **smolagents**（HuggingFace）：**Python-first**，CodeAgent（动作=Python 代码块）/ToolCallingAgent（JSON 工具调用）、@tool 装饰器、ManagedAgent 多 agent、MCPClient、沙箱执行（Docker/E2B/WASM）。无文件配置；工具可经 Hub 分享。
- **综合**：框架界呈「YAML 声明式（CrewAI/ADK）⇄ 代码编程式（LangGraph/smolagents）」光谱，且 2025-2026 多数框架双轨收敛（CrewAI 加 Flows、LangGraph 也支持声明式）。
来源：https://agents-lib.com/compare/crewai-vs-langgraph 、https://zylos.ai/zh/research/2026-07-01-declarative-vs-imperative-agent-workflow-orchestration 、https://developer.ibm.com/articles/awb-comparing-ai-agent-frameworks-crewai-langgraph-and-beeai 、https://huggingface.co/blog/smolagents （【官方/权威】）；https://www.skillsdirectory.com/skills/terminalskills-smolagents （【第三方】）

### 2.7 GitHub Copilot / VS Code【事实】

- **规则入口**：`.github/copilot-instructions.md`（仓库级常驻）+ `.github/instructions/*.instructions.md`（路径级）+ **AGENTS.md（最近者优先）**。
- **Skills**：项目级 `.github/skills` / `.claude/skills` / **`.agents/skills`** 三选一；个人级 `~/.copilot/skills` / `~/.agents/skills`。VS Code 官方文档明确「Agent Skills = 跨 AI 工具可复用的能力」「share a repository's .github/copilot-instructions.md between VS Code and Copilot CLI」。
- **Copilot 对 AGENTS.md 的定位**：指令（常驻上下文）vs Skills（按需过程）——与社区共识一致。
来源：https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills （【官方】）、https://code.visualstudio.com/docs/agent-customization/agent-skills （【官方】）、https://skillgild.dev/blog/copilot-skills-vs-instructions （【第三方】）

### 2.8 中性层规范（agents.md / Agent Skills / MCP）——哪些已跨系统可复用【事实】

| 规范 | 治理 | 格式 | 跨系统复用现状 |
|---|---|---|---|
| **AGENTS.md**（agents.md） | 2025-08 OpenAI 发起；**2025-12 捐赠 AAIF（Linux Foundation）**，与 MCP、Goose 并列；60,000+ 开源项目采用；无版本无 schema（「plain Markdown，无必填字段」，唯一规则 = 最近文件优先、用户聊天覆盖） | 纯 Markdown | ✅ 原生支持：Codex、Cursor、Gemini（settings.fileName）、Copilot、Amp、Jules、OpenCode、Aider 等 23+ 工具；Claude Code v2.1.277+ 原生（无 CLAUDE.md 时）或经 `@import`/symlink；**WorkBuddy：官方未明示，社区以工作区文件/自定义指令承载** |
| **Agent Skills**（agentskills.io） | 2025-10-16 Anthropic 发布；2025-12-18 开放标准；**2026-10-22 捐赠 AAIF**；Apache-2.0 代码 / CC BY 4.0 文档；46+ 客户端 | SKILL.md：YAML frontmatter **六字段**（name 必填 1-64 小写连字符须匹配目录名、description 必填 ≤1024、license、compatibility、metadata、allowed-tools 实验性）+ 渐进披露（~100 token 元数据 → <5000 token 正文 → 资源按需）+ scripts/references/assets | ✅ **SKILL.md 本体跨系统复用**（只留六字段时）；`.agents/skills/` 为共享目录约定（规范客户端实现指南推荐，Codex/Gemini/Cursor/Copilot/VS Code 原生读；Claude Code 读 .claude/skills；WorkBuddy 用同构 SKILL.md + 私有 frontmatter）；**私有扩展字段会破坏可移植性**（Claude 20 字段、WorkBuddy display_name/examples/version、Codex 用 openai.yaml sidecar 隔离） |
| **MCP** | 开放协议（AAIF 托管） | 服务端协议已标准化；**客户端配置无标准**（文件名/根键/环境变量语法各异：.mcp.json vs .cursor/mcp.json vs config.toml [mcp_servers] vs settings.json；${VAR} vs ${env:VAR}） | ⚠️ **MCP Server 一次构建处处复用**（协议层）；**客户端配置不可直接复制**（每宿主一套方言；dialmcp/mcp.tc 实测）；社区提案 #2218 正在争取统一 mcp.json 标准 |

**「哪些已可跨系统直接复用」一句话**：**规则层** —— 中性规则写成 AGENTS.md（agents.md 开放格式），各系统经「原生读 / settings 指向 / 薄包装 @import / 粘贴自定义指令」四种通道接入（映射见 §4.3）；**资产层** —— 技能写成六字段标准 SKILL.md 放 `.agents/skills/`，可被 Codex/Gemini/Cursor/Copilot/VS Code/OpenClaw 原生发现，Claude Code/WorkBuddy 经目录映射或导入；MCP server 本体跨系统复用，配置需每系统生成；**能力层** —— hooks/调度/门禁等运行时专属能力无标准，需能力声明 + 降级（§4.5）。

---

## ③ 「一套定义、多运行时」业界模式（调研问题 1-5 的答案）

### 3.1 先例与类比（映射到 agent 系统怎么设计）

| 业界先例 | 机制 | 映射到 agent 系统 |
|---|---|---|
| **OpenAPI → 多语言 SDK** | 一份契约描述 API，代码生成器按目标语言产出 SDK | 「一份中性 agent 定义（规则+技能+工具契约）」→ 按目标运行时生成入口文件/配置（§4.2 适配槽） |
| **Terraform provider 抽象** | HCL 声明式资源定义 + provider 实现各云 API；plan/apply/diff 生命周期 | 中性规则/资产 = HCL；每个 AI 系统的「适配器」（入口文件生成 + 能力探针）= provider；校验/漂移检查 = plan |
| **Kubernetes control plane + kubelet** | API server 存期望状态，kubelet（每节点 agent）拉取 PodSpec 转容器运行时指令并回报状态；Virtual Kubelet 进一步把 kubelet 与具体机器解耦、按 provider 转发 | 「总纲/规则/资产清单」= control plane 期望状态；每个 AI 运行时 = 一个「agent 节点」的 kubelet，负责把中性资产翻译成该运行时的原生形态并回报能力状态（§4.5 capability profile 探针） |
| **12-Factor backing services** | 依赖以 URL/配置注入、可替换实现 | 能力依赖（hooks/调度/门禁）声明为可注入服务，运行时无则降级（§4.5） |
| **Devcontainer/Nix（环境即代码）** | devcontainer.json / flake.lock 把环境描述入库、跨工具同构 | 「agent 工作区即代码」：AGENTS.md + .agents/skills/ + MCP 清单入库，clone 即得（§4 建议第 1 条） |

来源：https://www.plural.sh/blog/virtual-kubelet-explained 、https://controlplane.com/blog/post/portable-applications-across-cloud-providers 、https://controlplane.com/blog/post/kubernetes-architecture-explained-control-plane-data-plane-and-what-managed-kubernetes-actually-abstracts （【官方/权威】K8s/Terraform 类比）；12-factor-agents 见调研 02（humanlayer/12-factor-agents）；OpenAPI 类比见调研 02 Q18。

### 3.2 业界主流的「一套规则多系统」实操模式（调研问题 2/5）【事实+观点】

社区 2026 年已形成明确共识与成熟打法（多篇独立来源交叉验证）：

1. **单一事实源 = AGENTS.md**（agents.md 开放格式）：把仓库级共享规则全部写入 AGENTS.md，其余文件都是薄包装。
   - Claude Code：`CLAUDE.md` 首行 `@AGENTS.md`（import 优于 symlink——symlink 在 Windows 上会被 git 检出为 9 字节文本、Claude Edit/Write 工具拒绝写穿 symlink；v2.1.277+ 无 CLAUDE.md 时原生直读）。`CLAUDE.md` 可追加 Claude 专属段。
   - Gemini CLI：`.gemini/settings.json` 设 `context.fileName: ["AGENTS.md"]`（⚠️ 若同时列 GEMINI.md 会重复加载，agent-policy 文档点名该坑）。
   - Cursor/Windsurf/Copilot/Codex：原生读 AGENTS.md；Cursor 专属（glob 激活）放 .mdc 薄包装。
   - WorkBuddy：无文件通道则「自定义指令」粘贴（官方未明示自动读文件）。
2. **symlink 方案**（`ln -s AGENTS.md CLAUDE.md`）：Unix 团队可用，Windows 有坑，官方已推荐 import 优先。
3. **生成脚本方案**：`sync-ai-config.sh` 类脚本从 AGENTS.md 按 `##` 章节切分出 `.cursor/rules/*.md` 等目标格式（codex.danielvaughan 示例）——即「模板 + 生成」适配槽雏形。
4. **资产同构：.agents/skills/ 作为技能共享目录**：Codex/Gemini/Cursor/Copilot/VS Code 原生读；Claude Code 经 .claude/skills 或 symlink；「保持六字段 + 私有配置放 sidecar（openai.yaml / Claude frontmatter 扩展）」是技能跨系统的铁律。
5. **MCP 一次构建多系统复用**：工具层全部 MCP 化后，Claude/Cursor/Codex/WorkBuddy 都能调同一 server；配置逐系统生成（每宿主方言不同）。
6. **工具：`npx skills`（Vercel skills CLI）** 一条命令把同一 skill 安装到 claude-code / codex / cursor 三处；`gh skill`（GitHub CLI 2.90+）搜索/安装/发布 agent skills。
来源：https://agyn.io/blog/claude-md-agents-md-compatibility 、https://neurycode.com/blog/agents-md-claude-code-codex-cursor 、https://codex.danielvaughan.com/2026/05/06/codex-cli-external-agent-migration-detect-import-api-cross-agent-portability 、https://pub.towardsai.net/your-ai-agent-rules-one-source-of-truth-for-cursor-claude-code-and-every-tool-youll-adopt-next-cd7f1353dbbc 、https://www.mindstudio.ai/blog/portable-ai-agent-stack-avoid-vendor-lock-in 、https://baeseokjae.github.io/posts/portable-handoff-agent-context （【第三方】，6 源交叉）

### 3.3 能力差异处理（调研问题 4）——业界模式【事实+观点】

- **统一适配层 + 能力探测 + 协商 + 优雅降级**（百度智能云工程文，观点但有清晰框架）：capability abstraction（统一接口/会话模型/错误模型）→ environment probing（探测 agent 类型/版本/可用能力/权限边界）→ capability negotiation（按探测结果选路径）→ graceful degradation（不支持时降级到可接受替代，不硬失败）→ 安全治理。「先探测后调用，未知即允许降级」。
- **Feature detection 替代版本嗅探**（ProblemRider）：用运行时能力探针替代版本号分支，探测缺失即优雅降级 + 记录降级日志 + 测试模拟有无两种情况——与 OpenClaw 现有「行为探针 + 健康检查」思路一致。
- **Graceful degradation 目录模式**（agentpatternscatalog）：逐功能定义降级路径（如视觉不可用→文本描述模式），**触发降级必须向用户披露**（degraded mode badge），不能静默降级。
- **AG-722（AgentGoverning 协议）**：每个运行时能力注册基线健康画像（期望响应格式/延迟/新鲜度/状态码），初始化时注册、版本化；检测到降级必须发结构化降级信号（能力身份/严重度/时间戳/影响面/补救动作），并以自然语言告知操作者。⚠️ 该协议是第三方治理框架（非官方标准），但其「注册基线 + 降级信号」设计可直接借鉴。
- **12-Factor Agents（调研 02 已有）**：执行状态外置、无状态 reducer——跨运行时可迁移的理论基础。
来源：https://intl.cloud.baidu.com/en/article/9829644 、https://feststelltaste.github.io/problemrider/solutions/feature-detection.html 、https://agentpatternscatalog.github.io/patterns/patterns/graceful-degradation.html 、https://www.agentgoverning.com/protocols/AG-722-graceful-capability-degradation-governance （【第三方】）

### 3.4 复制/迁移实践（调研问题 5）——真实案例与坑【事实+观点】

- **案例 A（多工具同源）**：NeuryCode 作者实测「AGENTS.md 作 canon + .agents/skills/ 作技能 canon」，Claude Code 经 @import 桥接，Codex/Cursor 原生直读；**坑**：CLAUDE.md 与 AGENTS.md 曾经是互相拷贝 → 无人注意时已漂移（「copies drift」）。教训：**同一事实只放一个文件，其余指向它**。
- **案例 B（Cursor→Windsurf 迁移）**：MemoryLake 实测两套 rules 格式不互通，需手工转换 15-30 分钟/仓库；Notepads → Cascade memories 语义不完全对等。教训：**私有格式迁移成本高，AGENTS.md 是唯一中性桥**。
- **案例 C（Claude Code 读 AGENTS.md 的坑）**：`AGENTS.override.md`/`.agents/` 目录内容不被 Claude 读；有 `CLAUDE.local.md` 会停止 AGENTS.md 直读（需设 `claude-md-and-agents-md`）；import 只在工作目录所在 CLAUDE.md 可靠、父目录 import 子目录启动不展开；symlink 在 Windows/写工具下失效。教训：**每系统的读取语义必须实测，不能想当然**。
- **案例 D（GPTs→Plugins 官方迁移）**：instructions 迁为 skill、知识文件随迁、actions 需重建为 app/MCP server、conversation starters 不迁移。教训：**平台退休是常态，资产文件化（SKILL.md/MCP）才能免于绑架**——这正是 owner「可移植/可复制」需求的最强论据。
- **案例 E（Claude Code config-as-infrastructure）**：Prule 用 `dev.yaml` 单一源，每次启动重写 `~/.claude/CLAUDE.md` + 安装/更新 skills + 启用 plugins——「单源 + 生成器」模式的家用实现。
- **案例 F（gitagent 适配器）**：open-gitagent 提供 export/run/import 三向转换（gitagent ↔ Gemini CLI 格式），把 SOUL/RULES/Skills/Tools 渲染成 GEMINI.md + .gemini/settings.json——**与我们要做的「中性层 + 每系统适配槽」几乎同构**，可直接借鉴其渲染器设计。
来源：https://neurycode.com/blog/agents-md-claude-code-codex-cursor 、https://www.memorylake.ai/en/blogs/migrate-cursor-rules-to-windsurf 、https://www.alexdunlop.com/writing/claude-md-vs-agents-md 、https://softdoes.com/services/ai/custom-gpt-migration 、https://prule.github.io/pauls-blog/post/coding/2026/claude-code-config-as-infrastructure 、https://raw.githubusercontent.com/open-gitagent/gitagent/main/docs/adapters/gemini.md （全部【第三方实测/官方仓库】）

---

## ④ 对本系统的【总纲中性层 + 适配槽】具体结构建议

> 依据：本地系统实读（00-system-architecture.md v7.3：L0-L4 分层、L1 运行时抽象契约 10 项、运行时选型「安装时选型/最小契约/适配层隔离/当前默认 OpenClaw」；37 个层内 skill 均为「标准 name/description frontmatter + metadata 私有扩展」形态）+ 上述业界事实。owner 需求 ①②③ 的映射：①总纲 = 中性层；②具体内容按系统分槽 = 适配槽；③不重写 = 现有资产即中性资产，只加「入口生成 + 能力声明」。

### 4.1 总体结构（三块）

```
repo/
├── AGENTS.md                  ← 中性规则总纲（agents.md 开放格式，唯一事实源）
│     ├── 0. 身份宪法（P0，跨系统恒定）
│     ├── 1. 架构总纲（L0-L4 + 运行时抽象契约——运行时无关部分）
│     ├── 2. 方法论（FDE/Ontology/Harness 定位——只读引用架构文档）
│     ├── 3. 运行规则（运行时无关的 Always/Never/Prefer + 红线；可含「按能力分级的规则」见 §4.5）
│     ├── 4. 资产索引（skills/plugins/MCP/scripts 清单 + 用途一句话）
│     └── 5. 能力声明（capability profile：本系统需要的运行时能力清单，见 §4.5）
├── .agents/
│     └── skills/              ← 中性技能库：标准六字段 SKILL.md（现有 37 技能迁移至此或保留原层目录+软链）
├── adapters/                  ← 适配槽（每系统一个目录）
│     ├── openclaw/            ← 生成: 工作区 AGENTS.md 组装（现有文件即产物） + skills 发现
│     ├── claude-code/         ← 生成: CLAUDE.md（@AGENTS.md import + Claude 专属段） + .claude/skills 链接
│     ├── codex/               ← 生成: ~/.codex/AGENTS.md 或 config.toml 指向 + .agents/skills 直用
│     ├── gemini/              ← 生成: .gemini/settings.json（context.fileName=[AGENTS.md]）+ GEMINI.md 薄包装
│     ├── workbuddy/           ← 生成: 自定义指令粘贴文本（官方无文件通道） + 技能打包上传格式
│     └── cursor/opencode/…    ← 生成: .cursor/rules 章节拆分 / AGENTS.md 直用
├── scripts/
│     └── sync-adapters.py     ← 适配槽生成器（单源 AGENTS.md + 技能清单 → 各系统入口文件；幂等 + diff 校验）
└── docs/architecture/         ← 不变（架构文档仍是建设起点与 SSOT；AGENTS.md 中性总纲指向它）
```

设计原则（对齐业界共识 + 本系统既有原则）：
1. **一个事实只在一个文件**——规则事实在 AGENTS.md，其余入口文件全部是「生成物」或「薄包装」，禁止手工双写（教训：拷贝漂移）。
2. **现有资产即中性资产，不重写**——37 个 skill 已符合标准六字段，只需把私有扩展字段收敛到 `metadata:`（agentskills.io 允许 metadata 承载非规范内容）或 sidecar 文件，即可跨系统。
3. **适配槽 = 生成器 + 能力探针**，不是重写系统——与 L1 适配层现有思想一致（运行时切换只改适配层），只是把「适配」从代码层扩展到「配置/入口文件层」。
4. **能力差异靠声明 + 降级，不靠删减**（§4.5）。

### 4.2 规则入口映射表（一份中性规则 → 每系统入口）

| AI 系统 | 规则入口文件/通道 | 接入方式（推荐顺序） | 备注/坑 |
|---|---|---|---|
| **OpenClaw**（当前默认） | 工作区 `AGENTS.md`（operating instructions，每会话加载）+ SOUL.md/USER.md/IDENTITY.md 伴生文件 | 中性 AGENTS.md 即工作区 AGENTS.md（合并 identity 段）；`/agents/skills` 已在技能加载优先级第 2 位 | OpenClaw 官方文档：workspace 文件映射明确；skills 优先级 workspace → .agents/skills → ~/.agents/skills → ~/.openclaw/skills → bundled → extraDirs（clawbot wiki 交叉核实） |
| **Claude Code** | `CLAUDE.md`（多级）+ `.claude/rules/*.md` + settings.json | ①生成 `CLAUDE.md` 首行 `@AGENTS.md` + Claude 专属段（Plan mode/记忆规则）；②v2.1.277+ 可设 Project instructions=`claude-md-and-agents-md`；③symlink 仅 Unix 兜底 | import 优先于 symlink（Windows/写工具坑）；父目录 import 在子目录启动不展开 |
| **Codex CLI** | `~/.codex/AGENTS.md`（全局）+ 仓库 AGENTS.md + config.toml | 中性 AGENTS.md 放仓库根即原生直读；全局默认段生成到 ~/.codex/AGENTS.md；`project_doc_max_bytes` 需 ≥ 中性总纲字节数（默认 32KiB，总纲过长要调或拆分引用） | AGENTS.override.md 优先于 AGENTS.md；每目录至多一个文件；32KiB 预算——**总纲必须瘦身 + 用引用（文件路径）而非内联** |
| **Gemini CLI** | `GEMINI.md` + `.gemini/settings.json` | 生成 `.gemini/settings.json`：`context.fileName: ["AGENTS.md"]`（勿同时列 GEMINI.md，防双载） | JIT 子目录加载；`@./` 导入可用 |
| **WorkBuddy** | 「自定义指令」（UI 通道；官方未确认文件自动读取） | 生成「自定义指令」粘贴文本（AGENTS.md 的规则摘要 + 指向资料库）；官方兼容 OpenClaw 社区技能导入——技能资产直接可入 | ⚠️ 官方未明示 AGENTS.md 自动加载，需实测；列为未决问题 |
| **Cursor** | `.cursor/rules/*.mdc` + AGENTS.md | 中性 AGENTS.md 原生直读；如需 glob 级规则，由生成器按 `##` 章节拆 .mdc（alwaysApply/globs frontmatter） | 与 AGENTS.md 并存时都读；规则 ≤500 行/文件 |
| **Windsurf** | `.windsurf/rules/*.md` + AGENTS.md | AGENTS.md 直读；生成器按需产出 trigger 化规则（注意 12,000 字总上限） | 上限紧，大规则拆分 |
| **Copilot / VS Code** | `.github/copilot-instructions.md` + AGENTS.md | AGENTS.md 直读（官方文档确认） | `.github/instructions/` 路径级可选 |
| **OpenAI Agents SDK / smolagents / LangGraph（代码型）** | 无文件入口——agent 定义在代码 | 「instructions 文本」从 AGENTS.md 提取作为 system prompt 常量；工具列表从 MCP 清单装载（各 SDK 均有 MCP client） | 只能语义映射，无法文件直读——适配槽输出「代码片段模板」而非配置文件 |
| **CrewAI / Google ADK（YAML 型）** | agents.yaml / Agent Config YAML | 生成器把「角色/职责」段映射为 YAML agent 定义 | 占位符 {topic} 语法兼容 |
| **GPTs（ChatGPT 桌面）** | plugins（skill-in-plugin） | skill 打包成 plugin（SKILL.md + openai.yaml + MCP），经 Plugin Creator 上传 | GPTs 已退休（2026-12-11），仅 FedRAMP 延期至 2027-02-28 |

### 4.3 资产入口映射表（技能 / 插件 / MCP / 工具声明）

| 资产类型 | 中性形态（一处声明） | OpenClaw | Claude Code | Codex | Gemini | WorkBuddy | Cursor/Windsurf/Copilot |
|---|---|---|---|---|---|---|---|
| **技能 Skills** | 标准 SKILL.md（六字段）+ `.agents/skills/<name>/` | ✅ 原生（workspace skills 或 .agents/skills） | `.claude/skills/`（symlink/复制/插件打包） | ✅ `.agents/skills/` 原生 | ✅ `.agents/skills/` 原生（别名优先） | 同构 SKILL.md + 私有 frontmatter，开放平台上架或「兼容 OpenClaw 社区技能导入」 | ✅ `.agents/skills/`（Copilot/VS Code 官方）；Cursor `.cursor/skills/` |
| **技能私有扩展** | 收敛进 `metadata:`（规范允许）或 sidecar（Codex: agents/openai.yaml；Claude: frontmatter 扩展字段） | metadata 已支持 | frontmatter 扩展（离开 Claude 失效） | openai.yaml | metadata | display_name/examples/version 等私有字段 | metadata |
| **插件 Plugins** | 无统一中性格式（各厂私有 manifest：openclaw.plugin.json / .claude-plugin/plugin.json / OpenAI plugin / WorkBuddy 插件包） | 原生插件 + 「兼容包」（官方支持 Agent Plugins/Codex/Claude/Cursor 布局映射） | .claude-plugin 格式 | plugins（skills+MCP+hooks） | 扩展/插件体系 | 插件=技能+连接器+快捷指令+自动化规则 | — |
| **MCP servers** | 一份 mcpServers 清单（标准协议）+ 每系统生成客户端配置 | 运行时 MCP 工具插件 | `.mcp.json`（项目级共享，首次需批准） | `[mcp_servers]` TOML（受信任项目） | settings.json mcpServers（$VAR env） | mcp.json（标准 mcpServers 格式 + x-workbuddy 元数据） | `.cursor/mcp.json`（${env:VAR}）/ `.mcp.json`（VS Code portable） |
| **工具声明 Tools** | MCP 化即一次声明多系统复用；非 MCP 工具（脚本/CLI）随 skill 的 scripts/ 携带 | 运行时工具系统 + ToolPolicy | tools 由 MCP/插件注入 | 同上 | 同上 | Connector CLI + Skill 方案 | 同上 |
| **Hooks / 门禁 / 调度** | ⚠️ 无跨系统标准——见 §4.5 能力降级表 | 原生最强（api.on 生命周期 hooks、cron、scheduler-guard、pre-commit 门禁） | hooks（settings.json/插件 hooks.json 同 schema） | hooks.json / rules/（沙箱外命令控制） | hooks 存在 | 自动化（定时任务）+ 权限模式（默认/完全访问） | 无/弱 |

### 4.4 与现有 L0-L4 / L1 适配层的衔接建议

- 现有 **L1 运行时抽象契约（10 项能力）与「适配层隔离」原则就是本方案的内核**——建议把「配置/入口文件适配」作为 L1 适配层的新增职责（除 adapter.py 代码适配外，增加 `entrypoint 生成器`），不新建层、不改变分层（对齐 owner「不重写、只重构」与架构文档 §1.1「安装时选型」）。
- 中性总纲 AGENTS.md 与 `docs/architecture/00-system-architecture.md` 的关系：**架构文档仍是 SSOT（系统建设的唯一起点）**；AGENTS.md 中性总纲是「跨系统投影」——包含身份宪法 + 指向架构文档的引用 + 运行时无关规则 + 资产索引 + 能力声明。规则事实不双写（总纲写运行时无关规则，架构细节引用架构文档路径）。
- 现有 41 篇 ADR、RULES-MAP、RUN-RULES 等：运行时无关部分进中性总纲；明显绑定 OpenClaw 的部分（hooks/launchd/scheduler-guard 具体命令）保留在架构/规则文档，由适配槽按系统过滤（见 §4.5 降级表）。
- **能力声明（capability profile）建议落位**：`AGENTS.md §5` 或独立 `capability-profile.yaml`（复用现有 `capability_registry.py` 的生命周期/门禁机制做校验），字段：`requires: {hooks: [PreToolUse,...], scheduling: [cron], gating: [precommit], memory: [semantic], channels: [...]}` + `per_runtime: {openclaw: {…}, workbuddy: {…}}` 覆盖/降级矩阵。生成器据此决定每系统入口文件里**保留哪些规则段、降级哪些规则为「提示性」、跳过哪些**。

### 4.5 能力差异降级表（OpenClaw 强能力 vs 纯 prompt 型系统）

| 本系统能力（OpenClaw 现状） | Claude Code | Codex | Gemini | WorkBuddy | 降级策略（业界模式） |
|---|---|---|---|---|---|
| **hooks（PreToolUse/PostToolUse/SessionStart 生命周期事件）** | ✅ hooks（settings.json / 插件 hooks.json，事件模型相近） | ⚠️ hooks.json（生命周期事件）+ rules/（沙箱外命令） | ⚠️ hooks 存在（能力弱于 CC） | ⚠️ 权限模式（默认/完全访问）替代；安全中心策略 | 门禁规则降级为「规则文本要求 + 人工确认」；hooks 专属规则段仅注入支持的系统（能力探针判定）；对不支持系统输出降级说明 |
| **pre-commit 门禁（scheduler-guard / isolation_test_safety_check 等机器门禁）** | ✅ 外部 Git hooks 机制可挂（headless 支持 GitHub Action/pre-commit） | ✅ 外部可挂 | ⚠️ 外部可挂但无原生门禁概念 | ❌ 无 | 门禁不迁移进 agent 配置，保留为**仓库级 Git hooks（与运行时无关）**——这是最优解：门禁本就该在 repo 层而非 agent 层；纯 prompt 系统只需在规则中声明「提交前跑 xxx 校验」 |
| **launchd/cron 定时调度 + scheduler-guard 审计** | ⚠️ 可经外部 cron + headless 运行（claude -p） | ⚠️ 外部 cron + codex exec | ⚠️ 外部 cron + gemini -p | ✅ 内置自动化（定时任务，个人级） | 调度属运行环境能力：中性层声明「需每日 xx 任务」，适配槽为每系统生成对应调度入口（launchd/cron 模板 / WorkBuddy 自动化配置） |
| **语义记忆（memory_read/write/search + MEMORY.md）** | ✅ CLAUDE.md + 自动记忆（~/.claude/memory/）+ @import | ⚠️ ~/.codex/sessions + AGENTS.md | ⚠️ /memory 命令 + ~/.gemini | ✅ 记忆（每晚提取事实/偏好，仅本人可见） | 记忆格式各系统私有 → 中性层只声明「哪些记忆必须持久」（中性记忆文件放仓库 memory/，各系统用文件读取而非原生记忆 API） |
| **通道接入（WeCom/webchat 多通道）** | ❌（CLI/IDE 为主） | ❌ | ❌ | ✅（微信/企微/飞书/钉钉/Slack 等 + 远程助理） | 通道是运行时特性：中性层声明「需可远程触达的通道」，WorkBuddy 用它原生通道，OpenClaw 用 WeCom，CLI 型系统标注「仅本机交互」 |
| **沙箱隔离（sandbox_execute 容器后端）** | ✅ OS 级沙箱 + 权限 | ✅ sandbox_mode（workspace-write/read-only 等） | ✅ 审批模式 | ✅ 沙箱（命令隔离环境）+ 默认权限 | 各系统均有近似能力，映射到各自配置字段即可（适配槽翻译，不需降级） |
| **上下文管理（auto-compact + 溢出防护）** | ✅ 自动压缩 | ✅（reasoning effort 等） | ✅ | ✅（多模型长上下文，GLM-5.3 1M） | 原生能力，映射即可 |
| **凭据管理（集中式 SecretRef）** | ⚠️ env + 系统钥匙串 | ⚠️ env | ⚠️ .env | ✅（connector 凭证表单 token-schema.json / OAuth） | 中性层只引用凭据名（${VAR}），各系统凭据注入机制不同（适配槽生成各自 env/表单声明）；**凭据永不入库** |
| **子 agent / 多 agent 编排** | ✅ subagents（agents/*.md）+ workflows | ✅ multi_agent feature + subagents | ✅ 扩展 | ✅ 专家/专家团队（plugin.json 声明依赖） | 语义等价映射：Claude agents/*.md ↔ OpenAI SDK handoffs ↔ WorkBuddy Expert；中性层声明「角色清单 + 各自职责」，适配槽转对应形态 |

**降级三原则**（业界共识 + AG-722 信号机制）：①**能力探针先行**（安装时探测目标系统支持哪些能力，写入该系统的 capability profile）；②**降级必披露**（入口文件或运行说明中明示「本系统不支持 X，规则 Y 降级为人工确认」）；③**降级不删语义**（规则仍在，只是执行机制从机器强制变为提示性/人工确认）。

---

## ⑤ 未决问题

1. **WorkBuddy 是否自动读取工作区根 AGENTS.md / CLAUDE.md？** 官方文档未见明确机制描述，社区教程与规则生成器说法不一（「自定义指令」UI 通道 vs 工作区文件）。→ 需要一台装了 WorkBuddy 的实机验证（在新建工作区根放 AGENTS.md，观察首次任务是否自动注入）。适配槽的 WorkBuddy 通道设计取决于此。
2. **WorkBuddy 私有 frontmatter 字段与开放标准的冲突**：其 SKILL.md 使用 display_name/examples/version 等字段，若直接上架开放平台，是否会被 agentskills.io 六字段校验器拒绝？（Claude 生态对非六字段报 Unexpected key 的前例提示可能有问题）→ 需在 WorkBuddy 开放平台实测一个「纯六字段」skill 能否过审。
3. **中性总纲的规模预算**：Codex `project_doc_max_bytes` 默认 32 KiB；本系统 AGENTS.md 现 48 KB+（含大量 OpenClaw 绑定规则）。中性总纲必须瘦身到什么规模、规则如何分「常驻（≤32KiB 内联）/ 按需（引用文件路径）」两档？→ 需要一次规则分级盘点（哪些规则运行时无关且常驻、哪些绑定 OpenClaw 移出）。
4. **适配槽生成器放哪一层**：属 L1 适配层新增职责（推荐，与 ADR-012 一致）还是 L0 安装层（「安装时选型 → 生成入口文件」与 L0 流水线天然契合）？→ 架构决策，需 owner/架构评审拍板。
5. **hooks/门禁的归属**：机器门禁（pre-commit 等）留在仓库 Git hooks 层（与运行时无关）几乎确定是最优解，但 scheduler-guard 的「调度接线对账」依赖 launchd——纯 prompt 系统（如 WorkBuddy）的「调度审计」如何等价实现？→ 待设计。
6. **GPTs 退休后的 OpenAI 侧目标形态**：插件（skill-in-plugin）仍在演进（skills-only 上传曾冻结、公共 MCP 插件禁静态 key 等坑），OpenAI 插件是否值得作为正式适配目标，还是只做「技能资产可打包上传」即可？→ 观察 2027 Q1 插件生态稳定度。
7. **agents.md 规范的无版本风险**：AGENTS.md 无 schema、无版本、无发布 tag（prompt-architects 2026-08 实测），跨系统行为依赖各厂商实现——「最近者优先」在 Claude/Cursor/Gemini 的细节语义（子目录加载时机）不完全一致。中性层是否需要自建「规则分级 + 冲突仲裁」约定来补规范空白？→ 建议在本系统文档中固化仲裁规则（对齐现有 RULES-MAP 冲突优先级体系）。

---

## 来源清单（正文已含 URL；此处汇总关键官方源）

**WorkBuddy 官方**：open.workbuddy.cn/en/docs/skill / expert / connector；workbuddy.cn/docs（Task-Bar、Permission-Modes）；tencentcloud.com/techpedia/144197
**OpenAI 官方**：developers.openai.com/codex/agent-configuration/agents-md；/codex/config-file/config-basic；/codex/agent-configuration/rules；openai.github.io/openai-agents-python；help.openai.com GPTs/Actions
**Anthropic 官方**：code.claude.com/docs/en/settings；code.claude.com/docs/zh-CN/memory；jiezhi.github.io/dochub/claude-code/plugins__create
**Google 官方**：docs.cloud.google.com/gemini/docs/codeassist/use-agentic-chat-pair-programmer
**GitHub/Microsoft 官方**：docs.github.com Copilot add-skills；code.visualstudio.com/docs/agent-customization/agent-skills
**开放标准官方**：agents.md；agentskills.io/specification；modelcontextprotocol GitHub discussion #2218
**OpenClaw 官方**：docs.openclaw.ai/concepts/agent-workspace；docs.openclaw.ai/tools（skills/plugins 概览）；clawbot.ai/wiki（skills 优先级）
**第三方深读**（交叉核实用）：agyn.io、neurycode、codex.danielvaughan、towardsai、mindstudio、alexdunlop、dev.to/valyuai、thepromptshelf、memorylake、dialmcp、mcp.tc、softdoes、tin.computer、awesome-flexloop WorkBuddy 事实登记、open-gitagent/gitagent 适配器
