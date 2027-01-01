# 调研 2：AI Agent 系统可移植性/可复现性——业界实践与社区（结构化结果补录）

> 子代理结构化回传（reportPath 声称写入但文件未落盘，据 outputSchema 结构化结果补录）
> 2027-01-01 · 18 个 web 查询 · 全文精读 7 篇 + 系统摘录 30+ 篇（2025-09 ~ 2026-12）

## 一、核心结论

行业正收敛到「agent 配置即代码 / 行为即数据」（AGENTS.md 60k+ 项目采用；Skills/MCP/AGENTS.md 已归 Linux Foundation AAIF 治理）。但同一份声明配置在 LLM 非确定性下**不保证同行为**——可移植靠「声明 + lockfile + 三层配置级联」，可复现靠「区分 reconstruction/replay/fresh-rerun + 配置 hash 上日志 + 外部返回值入史 + 模型快照 pin」，可信复制的唯一验收是**新人盲跑 fresh-machine runbook 演练**。

## 二、主题发现（带来源）

1. **方法论：12-Factor Agents / Agent-as-Code** — HumanLayer 12-Factor Agents（27.9k★）：生产 agent 大部分是普通软件，关键是收回 prompt/context、control flow/state、HITL 三边界；Factor 5/12（状态外置、agent 做成无状态 reducer）是可移植性理论基础。业界把 CLAUDE.md/AGENTS.md/agents.yaml 类比 Terraform，但承认 IaC 类比边界：同一配置两天内可能因模型别名漂移/非确定性/累积上下文而行为不同。（github.com/humanlayer/12-factor-agents；zylos.ai/research/2026-05-18-agent-configuration-as-code-declarative-definitions/）

2. **标准协议：MCP/A2A/Agent Protocol 与注册表** — 协议三层定型：MCP（agent↔工具，N×M→N+M，2025-12 迁入 AAIF，OAuth 2025-03 加入）、A2A（agent↔agent，v1.0 2026-03，Agent Card 放 /.well-known/ 可签名）、AP（harness 层）。Agent Skills 2025-12-18 开放标准化、2026-10-22 捐赠 AAIF；跨平台可移植有条件（仅 6 个标准 frontmatter 字段 + .agents/skills 共享目录）。Microsoft APM 用 apm.yml + apm.lock.yaml（pin 40 字符 SHA）实现 agent 配置包管理，部署产物反而入库。（agentprotocol.ai；developers.googleblog.com/developers-guide-to-ai-agent-protocols；dev.to/pwd9000/agent-package-manager-apm-a-devops-guide-to-reproducible-ai-agents-4c25）

3. **可靠性工程：复现的三层含义与配置指纹** — AAIF 官方博客区分 reconstruction（查清当时条件）/ replay（用记录结果重放，类 Temporal history、LangGraph checkpoint）/ fresh rerun（用今天环境重跑）；执行记录须含模型 deployment ID、工具 schema 版本、检索内容 hash、当时外部返回值、权限上下文、人工审批事件。Levy Street：manifest+引用文件算 sha256 短 hash 记入每次调用 trace；eval 集 append-only；prompt 用语义版本，连改错别字都算 PATCH 且必须重跑 eval。（aaif.io/blog/can-you-reproduce-an-agent-run；levystreet.com/engineering/versioning-prompts-and-evaluations/）

4. **LLM 确定性边界** — 多源实测一致：temperature=0+seed 在共享推理上仍不可复现（batch invariance 改变 logits、GPU 非确定内核、调度顺序；PyTorch 不承诺跨平台一致）。可行模式是「双泳道」：留档/审计/eval 走 pin 镜像 digest+引擎+GPU+seed 的确定性泳道并夜间抽样 replay 比对，交互流量不强制；prompt 回归用语义相似度而非 exact match。（appscale.blog/en/blog/llm-nondeterminism-temperature-zero-batch-invariance-2026；blog.rinet.one/deterministic-replay-llm-inference-temperature-0-seed）

5. **社区多机/迁移真实经验** — 共识「永远不要同步整个 .claude 目录」：共享 agents/commands/hooks/skills 入库，model endpoint/API key/会话历史/cache 绝不同步（整目录拷贝导致 Bedrock 模型 ID 在直连机上 404）。三级级联：用户层（不入 git）/共享项目层（入库）/settings.local.json（gitignore）。真实陷阱：本地 allow 静默覆盖团队 deny、复制粘贴的 CLAUDE.md 分叉漂移、新 MCP server 审批被盲点头。换机丢配置是高频事故，催生 claude-sync/claude-exit（checksum 验证才许卸载）/dotfiles 仓；官方同步缺口有 issue #47205 为证。（jguillaumesio.com/blog/sharing-claude-code-config-team/；ai.rundatarun.io/practical-applications/syncing-claude-code-configs-across-machines；github.com/anthropics/claude-code/issues/47205）

6. **Environment-as-Code 与灾备演练** — Devcontainer（上手快但未 pin digest 会漂移）、Nix flakes（flake.lock bit-for-bit 复现，学习曲线约一周，80% 用户已用 flakes）、mise/asdf（工具链版本入库契约，管理器自身版本也要 pin）；这些只解决环境，解决不了未跟踪本地文件造成的不可移植。DR runbook 铁律：由没写它的人逐字盲跑、禁止即兴、每个偏差回写文档；嵌入基础设施的 agent 自写恢复文档存在「主体即作者」悖论需外部盲测。（cleartechy.com/article/devcontainers-vs-nix-reproducible-dev-environments；moto-westai.github.io/2026/03/28/the-runbook-paradox）

7. **反模式与供应链安全** — 硬编码密钥在 agent 供应链被量化：GitGuardian 称 2025 年 AI 相关凭据泄露 +81.5%、24,008 个唯一密钥暴露于 MCP 配置文件；Mitiga 发现 instruction 文件（Skills/hooks/AGENTS.md/MCP config）可被武器化为 prompt/密钥窃取通道（1,230+ key/JWT）。架构反模式：prompt 只在对话里不落文件、隐式状态、浮动 latest 别名、工具列表膨胀、配置只在一台机器手改无漂移检测、规则只写散文无机器门禁。（nhimg.org/faq/should-organisations-allow-ai-agents-to-use-hardcoded-secrets；machinelearningmastery.com/building-ai-agents-here-are-some-anti-patterns-to-avoid/）

## 三、落地实践清单（按复制/优化/迭代/结构可见分组，22 条精要）

- **复制**：金配置仓 + 三级配置级联（共享入库/gitignore 覆盖/凭据永不入库）；显式「同步/永不同步」两张清单；fresh-machine runbook 盲跑；环境 as-code（mise.toml 起步、中期 Nix）；40 位 SHA lockfile 钉外部依赖；凭据零硬编码（${ENV_VAR} 引用）+ secret-scan 门禁；checksum 验证的一键归档/恢复
- **优化**：漂移检测常态化（--check 对比声明态与落点，漂移当缺陷修声明）；配置指纹上日志（manifest sha256 + 模型 deployment ID + 工具 schema 版本 + 外部返回值入史）；eval 随系统复制（append-only 测试集 + 评分器入仓）
- **迭代**：prompt/skill 语义版本 + changelog，任何改动重跑 eval；模型升级 = 一行配置 PR 先过 eval；回滚 = 分钟级 alias 切换并预演
- **结构可见**：总纲入口 → L0-L4 索引 → 资产 registry（每项 owner/版本/上游 URL/落点/触发方式/最后核实时间，即 agent 系统 SBOM）→ ADR；声明文件机器可校验；调度可触发性纳入复制验收（launchd/cron + manifest 登记 + 健康探针必须一并恢复）

## 四、反模式清单（16 条精要）

硬编码密钥 / prompt 只在对话 / 隐式状态 / 浮动 latest 别名 / 工具列表膨胀 / 单机手改无漂移检测 / 规则只写散文无门禁 / 同步整个配置目录 / 复制粘贴规则文件致分叉 / 盲点 MCP 审批 / 只拷 config 不拷 state / 忽略 schema 版本 / 备份无验证 / 恢复无盲测 / 凭据混入备份包 / 索引当源真相（索引必须可重建）

## 五、未决问题（8 条精要）

AGENTS.md 中立层与 OpenClaw 富语义取舍 / 记忆与会话可携带性无标准解 / 闭源模型版本 pin 只能可归因不可重放 / Microsoft APM 是否直接采用 / env-as-code 选型（devcontainer vs Nix vs mise）/ A2A/Agent Card 对单用户系统是否必要 / 配置 hash 记录规模与敏感数据留存边界 / 与 L0-L4/registry/scheduler-guard 的逐文件映射差距（DESIGN 阶段工作）

## 六、来源清单（27 条）

见结构化回传 sources：humanlayer/12-factor-agents、AAIF blog、Zylos Research、Claude Code 团队共享指南、APM DevOps 指南、Levy Street、AgentProtocol.ai、Google Developers Blog、Levr A2A、AppScale、Sovereign Stack、AIXplore、claude-sync(Medium)、claude-code#47205、claude-exit(HN)、Safeguard Skills、AgenticSkills Linux Foundation、LocalEnvAuto、Bright Coding Nix/devenv、Runbook Paradox、SE Guide IaC、ML Mastery 反模式、NHI GitGuardian/Mitiga、Spec Coding MCP、github/plugin-marketplace-starter、agentskillexchange/skills、Latent Space、BMAD-METHOD、Elsner Interoperable Context
