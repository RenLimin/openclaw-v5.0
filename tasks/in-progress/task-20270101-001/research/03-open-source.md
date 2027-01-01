# 调研3：可移植 AI Agent 系统 —— 开源方案与现成工具路（GitHub / ClawHub / 开源生态）

> 调研员：subagent（FDE DISCOVERY 阶段）
> 核实日期：**2027-01-01**（所有 star 数/活跃度/许可证均于当日经 GitHub API / 官方文档核实）
> 主题：如何把基于 OpenClaw 的个人 AI 助手系统（L0-L4，资产=components/skills/plugins/agents/docs，仓库 github.com/RenLimin/openclaw-v5.0）**一键/简单/完整**复制到新机器或他人手中，并可持续迭代。
> 本报告只覆盖「开源方案与现成工具」一路；「自建脚本/包格式」一路由并列调研（local 调研）负责，此处仅在与开源方案衔接处给出建议。

---

## ① 调研覆盖

| 维度 | 覆盖内容 | 查询/深读数 |
|---|---|---|
| OpenClaw 官方生态 | openclaw 组织 11 个仓库（openclaw/clawhub/lobster/ansible/nix-openclaw/agent-skills 等）+ ClawHub 站点 + docs.clawhub.ai + docs.openclaw.ai/clawhub | 4 查询 + 11 API 核实 + 2 官方页深读 |
| OpenClaw 迁移/备份官方能力 | docs.openclaw.ai/install/migrating、CLI backup（create/verify/restore）、doctor 迁移修复；issue #45993/#62461/#26515/#13616、PR #53520 | 2 查询 + 3 深读 |
| 社区 starter/template/workspace 仓库 | openclaw-starter-kit、openclaw-workspace-template、awesome-openclaw-skills、awesome-openclaw-agents、openclaw-skill-repo-template、clawmacdo（迁移工具） | 2 查询 + 5 深读 |
| CLAUDE.md / AGENTS.md 规则生态 | awesome-claude-code、agentsmd/agents.md、awesome-cursorrules、claude-md-templates、claude-bible、CLAUDE.md 层级记忆 | 2 查询 + 6 深读 |
| AgentSkills 开放标准 | agentskills.io（SKILL.md 规范，2025-10 发布、2026-10 捐给 Linux 基金会 AAIF） | 1 查询 + 2 深读 |
| MCP 注册表与配置共享 | registry.modelcontextprotocol.io、Smithery、mcp.so、Glama、PulseMCP、mcp-manager 系工具 | 2 查询 + 3 深读 |
| dotfiles 工具链封装 agent | chezmoi（22.7k★，含管理 ~/.claude、~/.codex 的实战案例）、stow、yadm；「5 个 agent 单一 dotfiles 仓」案例 | 2 查询 + 5 深读 |
| Nix 系复现 | nix-darwin、home-manager、nixos-config（dustinlyons 3.7k★）、Nixmac、openclaw/nix-openclaw | 2 查询 + 3 深读 |
| devcontainer / 构建复现 | devcontainer 规范、Claude Code 官方 devcontainer feature、GitHub Codespaces、Earthly/just | 2 查询 + 2 深读 |
| 一键 bootstrap 案例 | curl|bash、setup wizard、doctor/dry-run、DOTS、zer0-mistakes、scripts-to-rule-them-all | 2 查询 + 4 深读 |
| 记忆可移植 | Letta MemFS（markdown in git + dreaming）、mem0、basic-memory、agentmemory（markdown 仓 + SQLite FTS5 可重建索引） | 2 查询 + 4 深读 |
| 自托管整套 AI 助手案例 | sentinel-stack（OpenClaw + MetaMCP 自托管）、ClawBox、oneclaw | 1 查询 + 2 深读 |

> 约束执行：已排除死亡/营销嫌疑项目（见各条目风险栏）；robintux/awesome-openclaw-2026（0★、2026-03 后停更）只作参考不推荐；yadm 最后提交 2025-03，活跃度存疑已标注。

---

## ② 方案清单

### A. OpenClaw 官方生态（本系统直接所在的生态）

#### A1. openclaw/openclaw（核心仓库）
- **URL**: https://github.com/openclaw/openclaw
- **star**: 397,229 ｜ **活跃度**: 2027-01-01 仍在推送（当日更新）｜ **许可证**: MIT
- **解决什么**: OpenClaw 本体（Gateway + CLI + workspace 约定）。官方文档明确：workspace 即 AGENTS/SOUL/USER/MEMORY 等 Markdown 资产；`openclaw doctor` 做配置迁移/修复；`openclaw backup create --verify` 官方备份，restore 到 staging 目录后激活。
- **可借鉴点**: ①官方 backup 已是「一键迁移」事实标准：`backup create --verify` → 转移 tar.gz → `backup verify` → `backup restore --target` → `doctor`；②迁移文档要求「复制整个 state 目录，只拷 openclaw.json 无效」——本系统打包时必须以「state 目录 + workspace」为单位；③doctor 是「配置校验」的官方形态，自建 doctor 应与其对齐口径。
- **风险**: 官方 `migrate export/import` 尚是 PR/issue 状态（见 A7）；backup restore 不覆盖「跨 OS 路径改写」，需人工复核绝对符号链接；全量备份含凭据（`state/openclaw.sqlite`），落到 git 仓库前必须脱敏。

#### A2. openclaw/clawhub（技能/插件注册表）
- **URL**: https://github.com/openclaw/clawhub ｜ hub.openclaw.ai ｜ docs.clawhub.ai
- **star**: 9,607 ｜ **活跃度**: 2027-01-01 更新 ｜ **许可证**: MIT
- **解决什么**: OpenClaw 技能与插件的官方市场（>17,000 技能）。`openclaw skills install @owner/slug` / `openclaw plugins install clawhub:<pkg>`；`clawhub` CLI 负责 publish/登录；semver、changelog、下载数、star、安全扫描（scan-held 会下架）。
- **可借鉴点**: ①本系统的 skills 若按 AgentSkills 规范（SKILL.md）组织，天然可发布到 ClawHub 实现「他人一键安装」；②ClawHub 的「版本化 + 安全扫描 + 审计页（/audits）」是分发可信度模型，自建分发清单可模仿；③`openclaw skills install git:owner/repo` 支持从 git 直接安装——本系统可先走 git 分发、再升级到 ClawHub。
- **风险**: 发布需 GitHub 账号过年龄门禁；技能安装执行第三方脚本有供应链风险（ClawHub 扫描非人工审计）；注册表是中心化服务，脱离 OpenClaw 生态即不可用。

#### A3. openclaw/agent-skills（官方技能档案库）
- **URL**: https://github.com/openclaw/agent-skills
- **star**: 1,144 ｜ **活跃度**: 2026-12-31 ｜ **许可证**: MIT
- **解决什么**: 官方维护的「对 agents 有用的技能」集合（通用、跨工具）。
- **可借鉴点**: 观察官方技能的组织/命名/SKILL.md 写法，作为本系统技能库的对照基准。
- **风险**: 低。

#### A4. openclaw/openclaw-ansible（官方 Ansible 安装器）
- **URL**: https://github.com/openclaw/openclaw-ansible
- **star**: 607 ｜ **活跃度**: 2026-12-27 ｜ **许可证**: MIT
- **解决什么**: Debian/Ubuntu 服务器上 hardened 安装（Tailscale VPN + UFW + OpenClaw），自动化部署。
- **可借鉴点**: 「安装即硬化」的清单思维（防火墙/VPN/非 root）；若目标机是 Linux 服务器，可直接用。
- **风险**: 面向服务器场景，与本系统 macOS 桌面场景不同；与官方版本耦合需跟进。

#### A5. openclaw/nix-openclaw（官方 Nix 打包）
- **URL**: https://github.com/openclaw/nix-openclaw
- **star**: 723 ｜ **活跃度**: 2027-01-01 ｜ **许可证**: NOASSERTION（Nix 生态惯例）
- **解决什么**: OpenClaw 的 Nix 包/flake，与 nix-darwin/home-manager 集成。
- **可借鉴点**: 若走 Nix 路线，官方已有包，不用自写打包。
- **风险**: Nix 学习曲线高；NOASSERTION 许可证需自查包内许可。

#### A6. openclaw/lobster（官方 workflow shell）
- **URL**: https://github.com/openclaw/lobster
- **star**: 1,288 ｜ **活跃度**: 2027-01-01 ｜ **许可证**: MIT
- **解决什么**: OpenClaw 原生「工作流宏引擎」，把可复用自动化流程声明成类型化、本地优先的配方。
- **可借鉴点**: 本系统 L0-L4 的管线（如 CPR 管线）若符合「可组合工作流」形态，可研究是否用 lobster 表达以随生态升级。
- **风险**: 较新（2026 年生态），API 可能变动；与本系统现有脚本资产需评估迁移成本。

#### A7. OpenClaw 迁移相关 issue/PR（需求现状）
- **URL**: issue #45993（migrate export/import 功能请求，2026-03 开）、#62461（灾备级 backup/restore，2026-04）、#26515（重复指向 #13616 canonical 备份线）、PR #53520（`feat(cli): add migrate export/import`，含 `--strip-secrets`、跨平台路径重映射、`--merge`、`--dry-run`；评审指出 import 路径遍历漏洞需修）
- **结论**: 官方方向已明确（migrate export/import + 选择性组件 + 脱敏 + dry-run），但尚未合入稳定版（PR 有安全缺陷待修）。**本系统不应等待官方 migrate，而应基于现役 `backup create/verify/restore` + doctor 建立自己的迁移管线**，并在官方 migrate 合入后对齐（含其 `--strip-secrets` 语义）。
- **风险**: 社区 gist/第三方教程（如 adhishthite 迁移脚本、clawmacdo）质量参差，只可参考不可照抄；注意 `--exclude-secrets` 在官方 full archive 上不受支持（见迁移文档警告）。

### B. 规则/模板生态（AGENTS.md / CLAUDE.md）

#### B1. hesreallyhim/awesome-claude-code
- **URL**: https://github.com/hesreallyhim/awesome-claude-code
- **star**: 61,191 ｜ **活跃度**: 2027-01-01 ｜ **许可证**: NOASSERTION（awesome 列表惯例）
- **解决什么**: Claude Code 资源大全（agents、skills、hooks、CLAUDE.md 示例）。
- **可借鉴点**: 找「把整套 agent 配置（settings/agents/skills/hooks）版本化管理」的成熟案例；CLAUDE.md 写作范式。
- **风险**: 列表型仓库内容庞杂，需甄别过时项。

#### B2. agentsmd/agents.md（AGENTS.md 开放格式规范）
- **URL**: https://github.com/agentsmd/agents.md
- **star**: 26,321 ｜ **活跃度**: 2026-09-10（规范已稳定，低频率更新属正常）｜ **许可证**: MIT
- **解决什么**: 跨工具（Codex/Cursor/Copilot/Gemini）统一的 AGENTS.md 规范——本系统 AGENTS.md 正是此形态。
- **可借鉴点**: 本系统 AGENTS.md 可对照规范校验结构；「CLAUDE.md 用一行 `@AGENTS.md` 引用共享 AGENTS.md」的单一事实源模式，防止多工具规则漂移。
- **风险**: 规范仍在演进；低星提交频率不代表死亡（规范型仓库）。

#### B3. PatrickJS/awesome-cursorrules
- **URL**: https://github.com/PatrickJS/awesome-cursorrules
- **star**: 41,285 ｜ **活跃度**: 2026-05-30 ｜ **许可证**: CC0-1.0
- **解决什么**: Cursor 规则/配置合集。
- **可借鉴点**: 规则文件的分层/路径作用域思路（等价于 CLAUDE.md 层级记忆）。
- **风险**: 与 OpenClaw 生态无直接关系，仅作规则设计参考。

#### B4. tonydzi/claude-bible（规则即文件的治理范式）
- **URL**: https://github.com/tonydzi/claude-bible
- **star**: 15（新）｜ **活跃度**: 2026-12 ｜ **许可证**: MIT
- **解决什么**: 规则拆成「一规则一文件 + 日期/owner + 索引」，CLAUDE.md 只留指针行——解决规则文件越长、agent 越记不住的问题。
- **可借鉴点**: 本系统 AGENTS.md 已 50KB+，**正是 claude-bible 要治的病症**：可借鉴「规则文件 + 索引指针 + 来源/日期元数据」结构，控制主文件膨胀（与本系统「红线记入 AGENTS.md + pre-commit 门禁」策略互补）。
- **风险**: 星少、新项目，模式成熟度待观察；不要全盘引入，只取「指针化 + 元数据」两点。

#### B5. fablerlabs/claude-md-templates（CLAUDE.md 模板/自举案例）
- **URL**: https://github.com/fablerlabs/claude-md-templates
- **star**: 10 ｜ **活跃度**: 2026-07 ｜ **许可证**: MIT
- **可借鉴点**: 「autonomous agent starter kit」模板（无人工值守时的预算上限/记忆协议/安全护栏）与本系统「自动化长任务 + 后台运行」场景契合。
- **风险**: 星少，营销成分（付费 Kit）明显，只借鉴免费模板结构。

### C. dotfiles 工具链封装 agent（环境复现）

#### C1. twpayne/chezmoi ★★（本系统最值得直接复用的候选之一）
- **URL**: https://github.com/twpayne/chezmoi
- **star**: 22,730 ｜ **活跃度**: 2026-12-30 ｜ **许可证**: MIT
- **解决什么**: 声明式 dotfiles 管理，跨机器。**社区已把它用于管理 AI agent 配置**：`~/.claude/`（CLAUDE.md/commands/skills/hooks/settings.json.tmpl）、`~/.codex/config.toml`、opencode.json 全部纳入 chezmoi 源仓；`run_onchange_*`/`run_once_*` 脚本做 brew bundle / mise install；`chezmoi add --encrypt`（age/GPG）加密凭据文件；模板 `{{ .Env.API_KEY }}` 让密钥永不进仓；`chezmoi init --ssh user` + `chezmoi diff`（dry-run 预览）+ `chezmoi apply` 一键上新机。真实案例：zenn 文章（dot_claude/ 整个目录进 chezmoi）、pmgledhill102/dotfiles（chezmoi external 挂载 agentic-coding-config 仓库到 ~/.claude）、jayantak.com（5 个 agent 单一仓、symlink 层 + template 层双层架构）。
- **可借鉴点**: ①**凭据不入库的成熟方案**（age 加密 + env 模板 + password-manager 模板）——正是本系统红线「凭据不入库」的现成实现；②`chezmoi diff` = 天然 dry-run；③`run_onchange` 把「安装/配置」脚本与文件一起版本化；④agent 自行改写被管理文件时，`chezmoi status/diff` 检测漂移（与本系统「agent 自改配置」场景吻合）。
- **风险**: chezmoi 管理的是 `$HOME` 文件级配置；**OpenClaw 的 state 目录（sqlite 会话/凭据）和 workspace 内容不适合直接放进 chezmoi**（大、二进制、含凭据）——应分层：chezmoi 管「可版本化配置文件」，`openclaw backup` 管「state 快照」，git 仓管「workspace 资产」。需避免「两套工具管同一文件」的冲突。

#### C2. TheLocehiliosan/yadm
- **URL**: https://github.com/TheLocehiliosan/yadm
- **star**: 6,500 ｜ **活跃度**: 最后提交 2025-03（**>1 年无更新，活跃度存疑**）｜ **许可证**: GPL-3.0
- **解决什么**: git + 模板 + 加密的 dotfiles 管理。
- **可借鉴点**: 概念与 chezmoi 重叠。
- **风险**: 按本任务约束（>1 年无更新不推荐），**不推荐选用**，仅作对照。

#### C3. GNU stow
- **URL**: https://www.gnu.org/software/stow/
- **star**: n/a（GNU 官方）｜ **活跃度**: 稳定维护 ｜ **许可证**: GPL-3.0
- **解决什么**: 符号链接农场。优点：零学习成本、纯 symlink 非破坏。
- **可借鉴点**: 若只想把 agent 配置目录链接到仓库，stow 最简。
- **风险**: 无模板/加密/多机差异处理（对比表显示 secrets ❌），凭据问题要自己解决；不适合作为本系统主方案。

### D. Nix 系复现

#### D1. nix-community/home-manager
- **URL**: https://github.com/nix-community/home-manager
- **star**: ~11,000 ｜ **活跃度**: 昨日更新 ｜ **许可证**: MIT
- **解决什么**: 用户级声明式环境（dotfiles、程序配置、systemd user services），可声明 Claude Code/Codex profile。
- **可借鉴点**: 「同一份配置多机一致」的最终形态；社区已有 nix-darwin + home-manager + Claude Code profile 完整仓库（DebopamParam/nix-darwin）。
- **风险**: Nix 学习曲线与迁移成本高；**对「复制给他人」场景过重**（他人要先学 Nix 才敢动配置）。建议列为「远期可选」，不作为第一路线。

#### D2. LnL7/nix-darwin
- **URL**: https://github.com/LnL7/nix-darwin
- **star**: ~6,200 ｜ **活跃度**: 本周更新 ｜ **许可证**: MIT
- **风险/可借鉴**: 同 D1；整机声明式 macOS，重且侵入（`homebrew.onActivation.cleanup="zap"` 有删包风险，见 dustinlyons 仓警告）。

#### D3. dustinlyons/nixos-config（agent-ready 模板）
- **URL**: https://github.com/dustinlyons/nixos-config
- **star**: 3,700 ｜ **活跃度**: 2026-12-30 ｜ **许可证**: BSD-3-Clause
- **解决什么**: 「Agent-ready」NixOS/macOS starter：flake + home-manager + Homebrew + agenix，**内置 AGENTS.md 与 skills**（对 AI 助手可读的配置）。
- **可借鉴点**: 「配置即文档、agent 可读」理念——把环境声明成文本让 agent 自己维护（与本系统 L0-L4 的 agent 自治方向一致）。
- **风险**: 全量 Nix 迁移对现有系统不现实；可作为「配置可读性」参考。

#### D4. openclaw/nix-openclaw（见 A5）

### E. devcontainer / 构建复现（封装「整套 AI 助手」）

#### E1. devcontainer 规范 + GitHub Codespaces
- **URL**: https://containers.dev / https://docs.github.com/codespaces
- **活跃度**: 活跃（微软 + GitHub 维护）｜ **许可证**: 规范开放
- **解决什么**: 把「开发环境 + agent 工具链」打包成 `.devcontainer/devcontainer.json`（image + features + postCreate 脚本），VSCode/Codespaces/Claude Code 官方 feature（`ghcr.io/anthropics/devcontainer-features/claude-code:1.0`）直接拉起。Claude Code 官方把它作为**给他人干净环境**的推荐路径。
- **可借鉴点**: ①「一次性可丢弃环境」是安全运行自主 agent 的推荐模式（与 AGENTS.md 中「隔离测试防误触红线」哲学同源）；②若目标用户是开发者，devcontainer 是「无需本机装 OpenClaw」的替代分发面。
- **风险**: OpenClaw 官方无 devcontainer feature（需自建）；容器内运行需处理 macOS 特有依赖（launchd/Keychain 不可用）——**只适合作为可选/沙箱面，不是主分发路径**。

#### E2. Earthly / just / make
- **URL**: https://github.com/earthly/earthly
- **活跃度**: 活跃 ｜ **许可证**: MPL-2.0
- **可借鉴点**: Earthly「同一份脚本本地与 CI 行为一致」对 bootstrap 脚本的可验证性有价值；但 Earthly 官方 2024-2025 重心转移，维护状态需复查（来源：Big Iron 2026 对比文）。just/make 更轻。**对本系统建议：bootstrap 用 make/just 级别即可，不必上 Earthly**。

### F. 一键 bootstrap / 安装向导案例

#### F1. 「Scripts to Rule Them All」+ script/doctor 惯例
- **URL**: https://github.com/github/scripts-to-rule-them-all
- **可借鉴点**: `script/bootstrap`（装依赖）+ `script/setup`（配环境）+ `script/server` + `script/test` + `script/doctor`（缺啥打印「运行 X 修复」）——**本系统 setup 向导可直接采用这套命名与职责划分**；doctor 只读、报修复建议、不自动改（与 taba issue #263 的 doctor 设计约束一致：不打印密钥值、离线模式、可选择性运行）。

#### F2. sempervent DOTS（交互向导 + 非交互 bootstrap 双模）
- **URL**: https://sempervent.github.io/dots/getting-started/install
- **可借鉴点**: wizard（机器角色→profile→组件→runtime→模型→review→bootstrap→verify）+ `--dry-run`/`--show` + 幂等（中断可重跑）+ `--with` 按需启用 AI 客户端（「二进制存在 ≠ 授权配置」，需要显式声明）——**这最后一条正是本系统「凭据/接入按需启用」的现成先例**。
- **风险**: 小众项目，模式可借鉴，代码不可照搬。

#### F3. Franck-Sorel/bootstrap-toolkit（curl|bash 模块化）
- **URL**: https://github.com/Franck-Sorel/bootstrap-toolkit
- **可借鉴点**: `install/*.sh` 每个定义 `run()`、主脚本问 yes/no、错误捕获后继续、结尾 summary；`NONINTERACTIVE=1` 全 dry-run。模块化 + 可中断 + 有日志。
- **风险**: 星少，但结构值得抄。

#### F4. daviddwlee84/dotfiles（bootstrap 细节打磨）
- **URL**: https://github.com/daviddwlee84/dotfiles（bootstrap 文档页）
- **可借鉴点**: `--doctor`（schema 一致性校验，CI 友好退出非零）、`--list-bundles`、`DOTFILES_BOOTSTRAP_VERBOSE=1`（`set -x` 排查「5 分钟无输出是否卡死」——与本系统 AGENTS.md「慢 vs 死锁分开判定」一致）、推荐克隆后本地跑而不是每次 curl 管道（防 raw.githubusercontent 依赖）。

### G. MCP 注册表与配置共享

#### G1. 官方 MCP Registry（registry.modelcontextprotocol.io）
- **URL**: https://registry.modelcontextprotocol.io ｜ **活跃度**: 活跃（官方）｜ **许可证**: 开放规范
- **解决什么**: MCP server 的 canonical 上游注册表；Smithery/mcp.so/Glama/PulseMCP 均从它镜像/摄取。一个 `server.json` + 命名空间，下游目录自动继承。
- **可借鉴点**: 若本系统自建 MCP server（如 wecom 类），「先发上游、目录自动镜像」是分发杠杆；**配置共享层面**：各目录提供 `mcpServers` JSON 片段，但**带密钥的 env 从不入 JSON 片段**（API key 需用户自填）——这是「配置可分享、凭据不入库」在 MCP 世界的标准做法，与本系统需求一致。
- **风险**: 注册表只解决「发现/配置片段」，不解决「整套 agent 系统可移植」。

#### G2. Smithery（最大 MCP 目录 + CLI 安装）
- **URL**: https://smithery.ai ｜ **规模**: 5,000+ server
- **可借鉴点**: `npx @smithery/cli install <server> --client claude` 的「按客户端写入配置」模式 = **MCP 配置的声明式安装器**；本系统插件清单可借鉴其「每个 server 一页：描述/工具/安装命令/所需密钥/统计」的展示结构。
- **风险**: 平台化服务，依赖其 API。

#### G3. mcp-manager 类工具（本地 MCP 配置管理器）
- **URL**: nstebbins/mcp-manager（pip）、flemzord/mcp-manager（npm）、vlazic/mcp-server-manager（Go 单二进制 + Web UI）
- **可借鉴点**: 单一配置文件管理多客户端 MCP、`config path`/`config set-path`、自动同步到各客户端配置——**本系统若管理多个 MCP server 配置，可用单一 config.yaml + 生成各客户端片段**，这是「一处声明、多处生效」模式。
- **风险**: 均为小项目，选型需实测；与本系统自建插件注册表存在重叠（可参考其 config 格式，不必引入）。

### H. 记忆/知识库可移植

#### H1. Letta（MemFS：git 仓库里的 Markdown 记忆）★★
- **URL**: https://github.com/letta-ai/letta
- **star**: ~26,000 ｜ **活跃度**: 2026-10 ｜ **许可证**: Apache-2.0
- **解决什么**: agent 记忆 = 一个 git 仓库的 Markdown 文件（MemFS）；根级文件每轮进 system prompt，深层文件夹靠 MEMORY.md 索引按需读取；**每次编辑自动 git commit**（历史即版本）；后台「dreaming」子 agent 定期整合记忆；**默认无向量索引**——记忆本身就是可移植文件，向量索引是可选增强（可重建）。
- **可借鉴点**: ①本系统 MEMORY.md/记忆体系已天然是「git 仓库 + Markdown」形态，与 MemFS 同构——**正确方向验证**；②「深层文件夹 + MEMORY.md 索引 + 按需读取」的分层记忆结构与本系统 L0-L4 分层一致；③「编辑即 commit」保证记忆可回滚、可 diff、可同步到任意仓库。
- **风险**: 引入 Letta 即绑定其 runtime/agent 模型（记忆与运行时不分离），本系统不需要；**只借鉴架构模式，不引入依赖**。

#### H2. mem0
- **URL**: https://github.com/mem0ai/mem0
- **star**: ~71,000 ｜ **活跃度**: 当日更新 ｜ **许可证**: Apache-2.0
- **解决什么**: 记忆抽取 + 语义检索（向量 + BM25 + 实体）。Add-only（2026-04 起），导出靠 API。
- **可借鉴点**: 检索融合思路。
- **风险**: 记忆是「抽取出来的事实」而非原文文件，**可移植性差**（导出格式私有、依赖服务）——与本系统「Markdown 为交换格式」的目标相悖，**不选**。

#### H3. basicmachines-co/basic-memory
- **URL**: https://github.com/basicmachines-co/basic-memory
- **star**: ~3,400 ｜ **活跃度**: 2026-07（v0.22.1）｜ **许可证**: AGPL-3.0
- **解决什么**: 本地优先知识图谱 MCP server：**Markdown 是源真相、SQLite 是镜像索引**；语义搜索 + wikilink 图 + 双向同步（人与 agent 共写同一批文件）；Obsidian 可直接打开。
- **可借鉴点**: 「Markdown canonical + DB 索引可再生」正是本系统记忆可移植所需的架构：**索引丢了无所谓，重建即可**；「人/agent 同文件共写」保证数据永远是人的。
- **风险**: AGPL-3.0（若引入需合规审查）；云端版与 OSS 版边界模糊（README 同时含 cloud 营销）；2026-07 后更新放缓需复查。

#### H4. shivang-jindal/agentmemory
- **URL**: https://github.com/shivang-jindal/agentmemory
- **star**: 0（全新）｜ **活跃度**: 2026-12 ｜ **许可证**: MIT
- **解决什么**: 一记忆一 Markdown 文件 + 可重建的 SQLite FTS5 索引；`export`/`reindex`/`consolidate` 命令；git 历史同步。
- **可借鉴点**: 与本系统记忆诉求几乎完全一致（Markdown 文件 + 可重建索引 + git），且是 CLI-first（无 runtime 绑定）。**可作自建「记忆导出/重建」子工具的直接蓝本**。
- **风险**: 0★ 全新项目、无社区验证；只抄设计不抄代码（或等其成熟）。

#### H5. NevaMind-AI/memU
- **URL**: https://github.com/NevaMind-AI/memU
- **star**: 14,702 ｜ **活跃度**: 2026-12-31 ｜ **许可证**: NOASSERTION（需查）
- **解决什么**: 面向 agent 的长期记忆层。
- **可借鉴点**: 生态热度高，值得后续深读其格式可移植性。
- **风险**: 许可证未标，需核实再考虑引用。

### I. 自托管整套 AI 助手案例（与本系统形态最接近）

#### I1. azfarh95/sentinel-stack-public（OpenClaw 自托管全家桶）
- **URL**: https://github.com/azfarh95/sentinel-stack-public
- **可借鉴点**: 以 OpenClaw 为核心、MetaMCP 网关 + Watchdog bot + Docker/系统服务编排、`START_AI_STACK.bat` 一键起——展示「整套 agent 系统脚本化启动」的现实可行；含 UI/仪表盘/重启按钮（运维面）。
- **风险**: Windows/WSL2 特定场景；星数未核实（样本小）；**只作架构参考**。

#### I2. ClawBox / oneclaw（商业封装，对照用）
- **URL**: clawbox.tech（OpenClaw 即开即用硬件盒）；oneclaw.net（模板化一键部署）
- **可借鉴点**: 「模板选择 → 填 API key → 部署」的向导流程 = 本系统「复制给他人」的产品化参照；「模板=可复用的整套配置」概念与本系统 workspace 模板化一致。
- **风险**: 商业/营销性质，按任务约束**不推荐**，仅用于验证需求形态。

---

## ③ 对本系统的具体建议

### 总体判断
「可移植 AI 助手」在 2026-2027 开源生态中**没有现成的整体一键方案**——OpenClaw 官方 backup 覆盖「同一机器恢复」，社区迁移脚本/模板覆盖「配置搬运」，chezmoi 覆盖「文件级配置跨机」，但**没有人把「L0-L4 分层 + 资产清单 + 凭据脱敏 + 目标机引导」做成完整可复制包**。这正是本系统的差异化机会。建议**分层组合**，不押注单一工具。

### 直接复用（现成、低风险）
1. **OpenClaw 官方 `openclaw backup create --verify` / `backup verify` / `backup restore --target` + `openclaw doctor`** 作为「状态目录级迁移」底座（文档：docs.openclaw.ai/install/migrating、cli/backup）。注意：restore 到 staging 再激活；备份含凭据，落盘前用 age/GPG 加密。
2. **ClawHub 作为技能分发通道**（`openclaw skills install @owner/slug` / `git:owner/repo`）：本系统 skills 若按 AgentSkills 规范（SKILL.md，agentskills.io）整理，直接可发布/安装，他人拿到技能即「部分系统」。
3. **chezmoi（22.7k★ MIT）**：管「跨机需要一致的配置文件」这一层（如 shell rc、git config、agent 级 settings.json.tmpl），**用其 age 加密 + env 模板机制解决「凭据不入库」**——这是被社区反复验证的成熟路径。只放配置、不放 workspace 与 state。
4. **`script/bootstrap|setup|server|test|doctor` 惯例 + dry-run**：本系统 bootstrap 向导的骨架直接采用（含 doctor 只读、报修复建议、不打印密钥值、支持 `--offline`）。
5. **Markdown 记忆形态**：本系统 MEMORY.md/USER.md 已是正确形态（Letta MemFS/basic-memory/agentmemory 三个独立项目同向验证），继续坚持「Markdown 为源真相 + 索引可重建」。

### 参考借鉴（抄模式，不引入依赖）
1. **basic-memory / agentmemory**：自建「记忆导出 + 索引重建」（`export`/`reindex`/`consolidate`）子命令的直接蓝本；理念=索引是派生物、丢了重建。
2. **claude-bible**：把 50KB+ 的 AGENTS.md 拆成「一规则一文件 + 索引指针 + 来源/日期元数据」，控制主文件膨胀（与本系统红线记录策略互补）。
3. **DOTS wizard**：机器角色→profile→组件→runtime→模型→review→bootstrap→verify 的向导流程 + `--dry-run` + 幂等 + **「二进制存在 ≠ 授权配置」按需启用**。
4. **devcontainer / Codespaces**：作为「沙箱/他人体验面」的可选分发路径（Claude Code 官方 feature 先例）；不作为主路径（macOS 特有依赖冲突）。
5. **mcp-manager 类单一 config.yaml + 生成各客户端片段**：若本系统管理多个 MCP server 配置时采用；同时遵循「MCP 配置片段可分享、密钥 env 由用户填」的生态惯例。
6. **ClawHub 的「版本 + 安全扫描 + 审计页」**：自建资产清单/分发索引时模仿其可信度模型。
7. **sentinel-stack 的「一键脚本起整套」**：确认整套系统脚本化编排是可行的最终形态。

### 自建（无现成，必须自己造）
1. **「打包-分发-目标机引导」三件套**：①导出器（调官方 backup + 资产清单 + 版本戳 + 完整性校验）②可移植包格式（含跨 OS 路径映射表 + manifest，参考官方 PR #53520 的 `--strip-secrets`/`--merge`/`--dry-run` 语义但自实现）③目标机向导（检测 → doctor → 凭据引导 → 验证清单）。官方 migrate 未合入前不能等。
2. **凭据策略**：分层——可公开资产（components/skills/plugins/agents/docs 入 git 仓）+ 个人配置（chezmoi 加密模板）+ 运行时凭据（state sqlite，backup 加密，**永不入 git**）。需要一套「导出前扫描凭据并提示脱敏」的检查器（借鉴官方 `--strip-secrets` 与 doctor 只读约束）。
3. **验证/验收清单**：目标机恢复后的可验证状态（doctor 通过 + gateway 启动 + 每类资产抽查 + 一条 E2E 冒烟消息）——对齐官方「restore drill」理念（每季度演练一次恢复）。
4. **版本化工作流**：L0-L4 管线若用 lobster 表达可随官方生态升级——先观察，暂不迁移。

### 优先级排序（建议路线）
- P0（现在做）：官方 backup 管线 + git 仓资产分离 + 凭据脱敏检查器 + script/bootstrap|doctor 骨架 + 按 AgentSkills 规范整理 skills。
- P1（下一迭代）：chezmoi 管配置文件层（age 加密）+ 记忆导出/重建工具（借 basic-memory/agentmemory 设计）+ 目标机引导向导（DOTS 流程）。
- P2（远期可选）：devcontainer 沙箱面、nix-openclaw 打包、ClawHub 正式发布技能。

---

## ④ 未决问题

1. **官方 `migrate export/import`（PR #53520）何时合入稳定版？** 合入后本系统自建导出器是否直接对齐其 CLI 语义（还是保持自建以支持 L0-L4 专有资产）。
2. **workspace 是否整体适合进 chezmoi？** 初步判断不适合（大、二进制、含凭据），但「哪些文件该走 chezmoi vs git vs backup」的切分线需要实测定稿（与既有 AGENTS.md「git 入库规则」衔接）。
3. **技能分发走 ClawHub 还是私有 git 仓库？** ClawHub 中心化依赖 vs 私有仓可控性；官方 `agent-skills` 与 ClawHub 双轨并存如何取舍。
4. **记忆索引重建的嵌入来源**：向量索引（如 QMD）重建时依赖的 embedding 服务在本系统当前架构中是否随包携带、还是目标机首次启动时引导配置。
5. **目标机形态未定**：新 MacBook（同构，backup 直迁即可）vs 他人电脑（异构，需 wizard + 凭据引导）vs Linux 服务器（官方 ansible 适用）——不同形态对应的「复制包」差异较大，需按目标机分层设计。
6. **L0-L4 管线是否迁移到 lobster**：官方 workflow shell 与本系统既有脚本资产的重叠度与迁移成本未评估（需一次 POC）。
7. **AGENTS.md 拆分为「规则文件 + 指针」后**，与现有 pre-commit 门禁（isolation_test_safety_check 等）及 AGENTS.md 自动记录机制的交互需重新设计，避免双写。

---

## 附：数据核实摘要（2027-01-01，GitHub API / 官方文档）

| 项目 | star | 最后更新 | 许可证 | 备注 |
|---|---|---|---|---|
| openclaw/openclaw | 397,229 | 2027-01-01 | MIT | 当日仍活跃 |
| openclaw/clawhub | 9,607 | 2027-01-01 | MIT | 官方注册表 |
| openclaw/agent-skills | 1,144 | 2026-12-31 | MIT | 官方技能库 |
| openclaw/lobster | 1,288 | 2027-01-01 | MIT | workflow shell |
| openclaw/openclaw-ansible | 607 | 2026-12-27 | MIT | 服务器硬化安装 |
| openclaw/nix-openclaw | 723 | 2027-01-01 | NOASSERTION | Nix 打包 |
| twpayne/chezmoi | 22,730 | 2026-12-30 | MIT | dotfiles 首选 |
| jdx/mise | 37,670 | 2027-01-01 | MIT | 版本管理 |
| asdf-vm/asdf | 25,798 | 2026-12-29 | MIT | 版本管理 |
| LnL7/nix-darwin | ~6,200 | 本周 | MIT | macOS 声明式 |
| nix-community/home-manager | ~11,000 | 昨日 | MIT | 用户级声明式 |
| cachix/devenv | ~7,900 | 本周 | Apache-2.0 | 开发环境 |
| dustinlyons/nixos-config | 3,700 | 2026-12-30 | BSD-3-Clause | agent-ready 模板 |
| TheLocehiliosan/yadm | ~6,500 | 2025-03（停更存疑） | GPL-3.0 | **不推荐** |
| hesreallyhim/awesome-claude-code | 61,191 | 2027-01-01 | NOASSERTION | 资源大全 |
| agentsmd/agents.md | 26,321 | 2026-09-10 | MIT | AGENTS.md 规范 |
| PatrickJS/awesome-cursorrules | 41,285 | 2026-05-30 | CC0-1.0 | Cursor 规则合集 |
| VoltAgent/awesome-openclaw-skills | 54,553 | 2026-12-31 | MIT | OpenClaw 技能索引 |
| mergisi/awesome-openclaw-agents | 4,100 | 2026-11 | MIT | SOUL.md 模板集 |
| block/goose | 58,000 | 昨日 | Apache-2.0 | 通用 agent |
| NevaMind-AI/memU | 14,702 | 2026-12-31 | NOASSERTION | 记忆层 |
| mem0ai/mem0 | ~71,000 | 当日 | Apache-2.0 | 记忆抽取（不选） |
| letta-ai/letta | ~26,000 | 2026-10 | Apache-2.0 | MemFS 借鉴 |
| basicmachines-co/basic-memory | ~3,400 | 2026-07 | AGPL-3.0 | Markdown 记忆图谱 |
| refly-ai/refly | 7,617 | 2026-12-23 | NOASSERTION | 技能构建器 |
| jeffweisbein/openclaw-starter-kit | 75 | 2026-12 | MIT | workspace 模板 |
| kindomLee/openclaw-workspace-template | 8 | 2027-01-01 | MIT | workspace 模板 |
| shivang-jindal/agentmemory | 0 | 2026-12 | MIT | 记忆导出蓝本（过新） |
| tonydzi/claude-bible | 15 | 2026-12 | MIT | 规则治理范式 |
| fablerlabs/claude-md-templates | 10 | 2026-07 | MIT | 模板（有营销成分） |
| robintux/awesome-openclaw-2026 | 0 | 2026-03（停更） | CC0-1.0 | **不推荐** |

（ClawHub 规模数据来源：Awesome-AI-Pedia ClawHub 指南称 17,000+ 技能；hub.openclaw.ai 官方站点当日可访问。）
