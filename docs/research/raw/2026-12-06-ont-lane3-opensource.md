# 运营本体 Action 层 · 开源生态调研报告（lane3：GitHub / 开源 / ClawHub）

> 调研时间：2026-12-06 ｜ 方法：GitHub REST API（repo/releases/commits/search）、npm registry、ClawHub 官方检索 API（clawhub.ai/api/search）、README 直读。未读任何本地仓库源码。
> 口径：star/日期均为 2026-12-06 实测。License 区分可商用（MIT/Apache-2.0/BSD）与 AGPL/NOASSERTION（多许可）。

---

## 一、执行摘要

1. **赛道在 2026 下半年明显升温**：除我们 11-06 已建档的项目外，新冒出一批直接对标 Foundry Ontology / agent action 治理的仓，其中三个量级显著：**NVIDIA/auto-ontology（19.4k★，Apache，Python）**、**microsoft/agent-governance-toolkit（6.6k★，MIT，Python）**、**HelixDB/helix-foundry（2.4k★，Apache，Go）**，以及 **openbkn-ai/bkn-foundry（2.0k★，但 NOASSERTION 多许可）**。它们都在近一个月仍高频提交，属生产化推进期。
2. **老项目状态更新**：`gura105/operational-ontology`（227★，+23）只在打磨文档/发 patch，**`package.json` 仍为 `private: true`，确认从未发 npm**（纯教学参考实现）；`sixb`（141★）**仍在频繁 breaking**——0.2.12（12-04）整段 Breaking changes（包名从 `@sixb/cli` 改成 `@sixb/sixb`、所有 role 命令改为 `sixb serve`、env 变量改名），npm 上以 `@sixb/*` 作用域包发布，**无 `sixb` 裸包**（npm 拒绝该名）。`smilebank7/OpenFoundry` 已 **9 个月无更新（停在 2026-02）**，实质停维。
3. **ClawHub 仍是空白（对我们这类运行时而言）**：ontology 关键词下高下载资产**几乎全是「类型化知识图谱 / agent 记忆」类 skill**（oswalpalash/ontology 20.3 万下载），**没有一个 action-gateway / writeback / Saga / proposal-gate 运行时**；`writeback` 关键词零命中。唯一相关的 `renlimin/skills/ontology-identity-gate`（250 下载，HMAC run-token + 两阶段）是我们身份门思路的社区镜像，非成熟底座。
4. **对我们已建成 P1–P7 的真实增量集中在 5 处**（不是重造 Registry/Saga/Policy，而是我们没覆盖的层）：① **参数值级**的实时 SoR grounding（ActionRail：allow/hold/block）；② **防篡改**决策审计 + OWASP Agentic Top10 合规映射（MS AGT）；③ MCP **服务端下发 skill/工具目录**（FastMCP 4.2）；④ ontology **自动起草 + 用 eval lift 度量本体价值**（NVIDIA）；⑤ 策略外置为 Rego/Cedar + **热分发**（OPA/OPAL）。详见第四节。
5. **可直接换底座的几乎没有**：高 star 新仓要么是 TS/Go（sixb/objectstack/bkn/helix-foundry，与我们 Python 栈不同构），要么 license 不干净（bkn 多许可、constellation AGPL、openai/evals NOASSERTION），要么仍 beta（ActionRail 计划 2026-08 才 v1，现仍 public beta）。结论：**继续以自建 Python 为底座，按模式抄增量，不整体迁移。**

---

## 二、已知项目近一个月变化（11-06 → 12-06）

| 项目 | License | 语言 | Star（现在/约一月前） | 最近更新 | 近一月动态 / 生产化判断 |
|---|---|---|---|---|---|
| gura105/operational-ontology | MIT | TypeScript | 227（约204） | 2026-11-30 | v0.6.1→**v0.6.3**（10-26/11-19），多为 README 韩译、措辞修订；**`private:true`，未发 npm**；定位仍是「最小可读参考实现」，非生产框架。 |
| sixb-ai/sixb | MIT | TypeScript | 141（约134） | 2026-12-05 | **0.2.6→0.2.12 共 6+ 版，仍频繁 breaking**。0.2.12 重大变更：包名 `@sixb/cli`→`@sixb/sixb`、role 命令并入 `sixb serve`、env 改名、退出码语义重定义。新功能：**git 分支挂生产数据副本旁跑（自动关闭 writeback/connector/cron，`branch.refused`）**、语义化历史检索。模块化 worker（rules/workflow/pipeline）。**生产化推进但 API 未稳定，不宜作为底座。** npm=`@sixb/*`，无裸 `sixb`。 |
| objectstack-ai/objectstack（旧 objectstack/objectstack，已改名迁移） | Apache-2.0 | TypeScript | 113 | 2026-12-06（日更） | monorepo 已发到 **`19.0.0-next.5`**（`@objectstack/types`、`verify`、`trigger-schedule`、`create-objectstack`）。「本体即软件」：一份元数据→可运行 App + Console + 内置 MCP（read-only key 拒绝写）。极活跃、有 Cloud/Enterprise 商业版，社区版 Apache。 |
| HelixDB/helix-db | Apache-2.0 | Rust | 6,345 | 2026-12-05 | v3.6.1→**v3.9.0**（约一月 5 个 minor），OLTP 图库 + 向量/全文，对象存储底座，生产化成熟度高（底座而非 action 层）。 |
| PrefectHQ/fastmcp | Apache-2.0 | Python | 28,869 | 2026-12-06 | v4.x 高速迭代，**v4.2.0（11-13）新增服务端 skill 目录下发**（`SkillCatalogProvider`，配合 MCP Skills SEP-2640）；v4.1 全面支持 Python 3.15、安全收紧。维护 v3.4.x 与 v4.x 双线。 |
| smilebank7/OpenFoundry | Apache-2.0 | Open Policy Agent | 7 | 2026-02-22 | **停维 9 个月**（创建即最后 push），仅蓝图，不可依赖。OPA+outbox+idempotency 思路可参考但仓本身放弃。 |
| linkml/linkml | Apache-2.0 | Python | 729 | 2026-12-05 | 常规维护，模式/schema 建模老牌工具，与 action 运行时无直接关系。 |

---

## 三、2026 下半年新出现的相关项目（候选表）

### A. 直接对标 Operational Ontology / Foundry
| Repo | License | 语言 | Star | 创建 / 最近更新 | 一句话 |
|---|---|---|---|---|---|
| https://github.com/NVIDIA/auto-ontology | **Apache-2.0** | Python | 19,418 | 2026-04-27 / 2026-12-06 | 从 schema/元数据/查询历史**自动起草本体**、跨系统 reconcile 定义，经 MCP/CLI/API 服务给 agent；BIRD-Interact / BEAVER text-to-SQL 榜 #1；**强调用 eval lift 衡量本体**。v1.3.0（11-24）。 |
| https://github.com/microsoft/agent-governance-toolkit | **MIT** | Python | 6,645 | 2026-03-02 / 2026-12-04 | Agent 治理工具包：策略执行、零信任身份、沙箱、SRE；**防篡改决策记录**；覆盖 OWASP Agentic Top10（7 Full/3 Partial）、AARM R1–R9、ATF。PyPI + npm + NuGet 三 SDK。v4.1.0。 |
| https://github.com/HelixDB/helix-foundry | **Apache-2.0** | Go | 2,351 | 2026-10-07 / 2026-12-05 | 连数据→agent 起草本体→载入 HelixDB 成单一图谱，可自托管。无 release（快速迭代期）。 |
| https://github.com/openbkn-ai/bkn-foundry | **NOASSERTION（多许可，含上游 Apache-2.0 逐文件声明）** | Go | 2,038 | 2026-05-26 / 2026-12-06 | 本体后端：data/logic/**actions**/security governance/observability；CLI/SDK/API（无 UI）。**许可不干净，商用前须逐文件审 LICENSE/NOTICE。** |
| https://github.com/objectstack-ai/objectstack | **Apache-2.0** | TypeScript | 113 | 2026-01-18 / 2026-12-06 | 可执行业务本体运行时，AI 写元数据、agent 经 MCP 操作，读写 key 分权。 |
| https://github.com/syzygyhack/open-foundry | **Apache-2.0** | TypeScript | 148 | 2026-02-09 / 2026-11-29 | 运营数字孪生本体平台，PostgreSQL + Apache-Age + **OpenFGA ReBAC** 授权 + GraphQL/FHIR。 |
| https://github.com/cloudbadal007/foundry-ontology-open | MIT | Python | 123 | 2026-03-22 / 2026-11-29 | Foundry Ontology 架构的 Python 实现，带 **OWL/SHACL 导出桥**。 |
| https://github.com/deeplethe/utopia | **Apache-2.0** | Rust | 9,025 | 2026-08-07 / 2026-12-06 | 开源企业「世界模型」：双时态（bitemporal）知识图谱 + GraphRAG + pgvector。本体存储/时间维度参考。 |
| https://github.com/wenhaoyu-bryan/Prompt-to-Ontology | MIT | JavaScript | 17 | 2026-05-12 / 2026-11-06 | 运营本体教学实验室 + 可跑参考实现。 |
| https://github.com/endgame-build/khub | Apache-2.0 | Go | 8 | 2026-10-07 / 2026-12-06 | Git 后端、本体类型化知识库 + operational presets（很小但新）。 |

### B. Agent action 治理 / 工具网关 / 执行接地（grounding）
| Repo | License | 语言 | Star | 创建 / 最近更新 | 一句话 |
|---|---|---|---|---|---|
| https://github.com/ToolJet/ActionRail | **Apache-2.0** | Python | 38 | 2026-07-17 / 2026-08-14 | **执行前把每个参数值对实时 SoR 接地，返回 allow/hold-for-human/block**；框架中性 `ActionRuntime.execute(action,args,fn,context)` + LangGraph `enforce()` 自动发现包裹工具。**public beta，v1 计划 2026-08**（已临近）。与我们 preflight/权威分类互补（值级 vs 权限级）。 |
| https://github.com/infinri/Writ | MIT | Python | 334 | 2026-03-16 / 2026-12-04 | Claude Code 治理运行时：**tool-time 工作流闸门**、按工作下发工程规则、跨会话保留决策 provenance。 |
| https://github.com/seanbabalala/SiftGate | MIT | TypeScript | 679 | 2026-04-30 / 2026-11-23 | 自托管企业 AI 网关：scoped keys + policy + metering（网关侧治理）。 |
| https://github.com/vivekchand/clawmetry | MIT | Python | 441 | 2026-02-13 / 2026-12-06 | 数字/实体 agent 的可观测与治理（审计/监控视角）。 |
| https://github.com/itseffi/agenticevals | MIT | Python | 334 | 2026-05-12 / 2026-05-25 | **完整轨迹级** agent 评测框架：tasks/actions/observations（非只看终态），可用于 action 层 evals。 |
| https://github.com/JordanDalton/laravel-tackle | MIT | PHP | 86 | 2026-06-13 / 2026-09-12 | 让 agent 在 Laravel 应用内操作的运行时层（action 接地思路的 PHP 版）。 |
| https://github.com/Under-Research-Labs/CONTINUUM | Apache-2.0 | Python | 26 | 2026-08-09 / 2026-12-06 | 长程 agent 的「可验证语义检查点/恢复」，与 Saga 中断恢复相关。 |

### C. 可直接复用的基础模式（规则/幂等/outbox/策略/MCP）
| Repo | License | 语言 | Star | 最近更新 | 用途 |
|---|---|---|---|---|---|
| https://github.com/open-policy-agent/opa | Apache-2.0 | Go（有 Python 侧调用） | 12,568 | 2026-12-06 | Rego 通用策略引擎，规则外置事实标准。 |
| https://github.com/permitio/opal | Apache-2.0 | Python | 5,531 | 2026-11-30 | OPA/Cedar 策略与数据的**实时下发/热更新**（pubsub/websocket）。 |
| https://github.com/cedar-policy/cedar | Apache-2.0 | Rust | 1,925 | 2026-12-04 | AWS Cedar 策略语言官方实现（ABAC，`permit/forbid`）。 |
| https://github.com/sondera-ai/cedar-python | Apache-2.0 | Python（Rust binding） | 7 | 2026-10-23 | Cedar 的 Python 绑定（成熟度低、star 少，**仅评估，勿直接押注**）。 |
| https://github.com/modelcontextprotocol/python-sdk | MIT | Python | 25,073 | 2026-12-01 | MCP 官方 Python SDK。 |
| https://github.com/PrefectHQ/fastmcp | Apache-2.0 | Python | 28,869 | 2026-12-06 | v4.2 服务端 skill 目录下发 + 一动作一工具的高抽象封装。 |
| https://github.com/ademboukabes/natsbox | MIT | Python | 30 | 2026-12-04 | **Postgres + NATS JetStream 事务发件箱（outbox）** Python 实现（与我们栈最近）。 |
| https://github.com/hatchet-dev/pgoutbox | MIT | Go | 52 | 2026-11-26 | pgx 生态事务 outbox（Go，参考实现干净）。 |
| https://github.com/InditexTech/scs-outbox | Apache-2.0 | Java | 37 | 2026-12-03 | Spring Cloud Stream 事务 outbox（大厂 Inditex 生产）。 |
| https://github.com/openai/evals | **NOASSERTION** | Python | 19,841 | 2026-04-14 | LLM/agent eval 框架与基准注册表（**许可非标准，商用注意**）。 |

> AGPL/需规避示例：`OpenMontageInc/OpenMontage`（AGPL-3.0）、`CONSTELLATION-ENGINE/constellation-engine`（AGPL-3.0）；`openbkn-ai/bkn-foundry`、`openai/evals` 为 NOASSERTION，商用前需法务确认。

---

## 四、对我们「建成态」有真实增量的可复用项（重点：避开已造好的轮子）

> 前提：我们已有 ActionRegistry+冻结、ProposalService、Saga（writeback-first/逆序补偿/dry-run/preflight/MIXED_AUTHORITY 拒绝）、run-token 身份（仅 human 可 commit）、对象 Markings+行 Visibility 单一 PolicyEvaluator、进程内 Toolchain + 外部 MCP（object→只读 SQL / action→一动作一工具）。下列均为我们**尚未覆盖**的层。

### 1. 参数「值级」实时接地闸门（抄 ActionRail 模式）——增量最实在
- 我们 Saga 的 preflight 解决的是**权限/权威**问题；ActionRail 指出「**permitted + well-formed 仍可能 wrong**」：已退款订单再退一笔、金额超过余额、转账账号真实但属于错客户——allowlist 和 schema 都放行，因为**错的是值不是形**。
- 可抄：在 commit 前增加一帧 **value-grounding**——把参数对实时 SoR 查询，产出 **allow / hold-for-human / block + 可读理由**，凭证与源查询留在环境内，`allow` 后才执行真实函数（`ActionRuntime.execute(name, args, fn, context)`）。
- 我们已有 human review，**hold-for-human 可直接接到 ProposalService 的 review 态**，几乎零结构冲突。
- 来源：https://github.com/ToolJet/ActionRail ｜ Apache-2.0 ｜ Python ｜ 38★ ｜ 2026-08-14（beta，临近 v1，**抄模式不引依赖**，其 Console 为云服务）。

### 2. 防篡改决策审计 + 合规映射（抄 microsoft/agent-governance-toolkit）
- 我们有 audit log 与 run-token，但 MS AGT 强调审计要**防篡改（tamper-evident）**：每条决策记录「生效策略版本 + agent 请求 + allow/deny + 理由」，可哈希链/签名，满足审计员与监管。
- 可抄：① 给 PolicyEvaluator 的每次判定落**含策略版本号与决策理由的哈希链记录**；② 直接复用其 **OWASP Agentic Top10 / AARM(R1–R9) / ATF** 合规对照表来给我们 action 层做安全覆盖度自评（文档级即可，先不引库）。
- 来源：https://github.com/microsoft/agent-governance-toolkit ｜ **MIT** ｜ Python ｜ 6,645★ ｜ v4.1.0，2026-12-04。pip `agent-governance-toolkit`，许可友好、同语言，是**唯一可能逐模块引入**的高 star 项目。

### 3. MCP「服务端下发 skill / 工具目录」（升级我们的一动作一工具）
- 我们的 MCP 已做 action→一工具，但 skill/工具定义仍可能各自存副本。FastMCP 4.2 的 `SkillCatalogProvider` 让**服务端持有唯一一份 skill，一次部署更新所有读取它的 agent**（配合 MCP Skills SEP-2640），天然解决**动作/工具版本化与漂移**。
- 可抄：把 ActionRegistry 导出的工具元数据做成**服务端 catalog + 版本指纹**，agent 端不再硬编码；与我们 AssemblyGate 的运行期冻结理念一致，补的是「分发/版本协商」。
- 来源：https://github.com/PrefectHQ/fastmcp ｜ Apache-2.0 ｜ Python ｜ 28,869★ ｜ v4.2.7，2026-12-04。

### 4. 本体自动起草 + 「用 eval lift 验证本体价值」（抄 NVIDIA/auto-ontology）
- 我们本体靠人工建模；NVIDIA 提供从 schema/元数据/查询历史**自动起草 + 跨系统定义 reconcile**，并明确「专家编辑/认证不可省」。
- 最值得抄的是其**评估方法论**：本体好坏 = 同 agent 在有/无本体时「准确率↑、工具调用数↓、token↓」，用真实业务问题 + 专家标准答案做 eval（BIRD-Interact/BEAVER 同思路）。这给我们 P1–P7 提供了**可量化验收口径**，且经 MCP/CLI/API 暴露，可与我们 OntologyToolchain 并存。
- 来源：https://github.com/NVIDIA/auto-ontology ｜ **Apache-2.0** ｜ Python ｜ 19,418★ ｜ v1.3.0，2026-11-24。轨迹级评测可另参考 https://github.com/itseffi/agenticevals（MIT, 334★）。

### 5. 策略外置为 Rego/Cedar + OPAL 热分发（在我们纯函数 PolicyEvaluator 之外加「策略即代码」层）
- 我们 Markings/Visibility 是纯函数 PolicyEvaluator，优点是简单可测；增量在于把**可由安全/合规同学独立编写、无需发版即生效**的策略外置：OPA(Rego) 或 Cedar(ABAC)，用 **OPAL 做实时策略/数据下发**。
- 建议：保持现有 PolicyEvaluator 为内层快路径，把**易变的合规规则**外挂到 OPA（Go 侧车/二进制，Python 经 HTTP/子进程），OPAL 负责热更新与多实例一致。Cedar 的 **Python 绑定仅 7★、不成熟，暂不押注**；如要 Python 原生可继续纯函数或等绑定成熟。
- 来源：OPA https://github.com/open-policy-agent/opa（Apache-2.0, Go, 12,568★）；OPAL https://github.com/permitio/opal（Apache-2.0, Python, 5,531★）；Cedar https://github.com/cedar-policy/cedar（Apache-2.0, Rust, 1,925★）。均 2026-12 仍活跃。

### 6.（可选）安全预发：分支挂生产数据副本、自动关闭 writeback（sixb branches 模式）
- sixb 0.2.12 的 branches：git 分支在**生产数据的副本**上跑代码，且该分支上 **connectors/sync/writebacks/emails/webhooks/cron 全部关闭并以 `branch.refused` 拒绝**。这与我们 writeback-first、MIXED_AUTHORITY 拒绝理念高度一致，是**「可随便试、绝不下真实写」的预发隔离**现成范式。
- 仅作模式参考：sixb 是 **TypeScript 且仍在频繁 breaking（0.2.12 大量破坏性变更）**，不引依赖。
- 来源：https://github.com/sixb-ai/sixb ｜ MIT ｜ TypeScript ｜ 141★ ｜ 2026-12-05。
- 备注（幂等/outbox）：若我们 Saga **尚未**落「持久化事务发件箱 + 幂等键」，最近的 Python 参考是 https://github.com/ademboukabes/natsbox（MIT, Postgres+NATS, 30★, 2026-12-04）；若已自建则按纪律**不重复造**，仅做口径比对。

---

## 五、ClawHub 生态结论（2026-12-06 实测）

- 检索 `ontology / action-gateway / governance / writeback / sagas / idempotency / foundry / policy / action`：
  - **ontology 高下载资产清一色是「类型化知识图谱 / agent 长期记忆」**：`oswalpalash/skills/ontology`（203,003 下载）、`kaising-openclaw1/skills/long-term-memory`、`thcjp/skills/ontology` 等——是记忆/图谱，不是 action 运行时。
  - `theosunny/ontology-modeling`（822）是 Palantir Ontry 概念讲解；`anjor/pltr-cli`（2,860）是查 Foundry 数据集/本体的 CLI；`li2092/skills/ontology-engineer`（1,507）做本体抽取建模——**全是建模/知识侧**。
  - **`writeback` 关键词零命中**；无 proposal-gate / Saga / action-registry / 一动作一工具 MCP 类运行时资产。
  - 治理类多为**文档/playbook**（`skills-sh/.../agent-governance` 9.7k、CRM data-governance 27k）或链上治理，非执行闸门。
  - 唯一机制相关：`renlimin/skills/ontology-identity-gate`（250 下载，HMAC-SHA256 run-token + 两阶段）——是**我们身份门思路的社区镜像，体量极小、非底座**。
- **结论维持原判：ClawHub 在「operational ontology action gateway / governed writeback」运行时品类上是空白。** 我们若把 action-gateway 能力产品化为 skill/plugin 发布，属于**品类首发空位**（但发布前须按资产闭环铁律走 DESIGN→门禁→登记，且权威源落在 `L4-proprietary/skills/`）。

---

## 六、给主调研的一句话总判断

- **不换底座**：Python 自建 action 层与最对口的两个高 star（NVIDIA auto-ontology、MS AGT）同语言且许可友好，可**逐模式吸收**；TS/Go 阵营（sixb/objectstack/bkn/helix-foundry）不同构，bkn/openai-evals 许可不干净。
- **优先抄的顺序**：① ActionRail 值级 grounding → ② MS AGT 防篡改审计 + OWASP 映射 → ③ NVIDIA 的 eval-lift 验收口径 → ④ FastMCP 服务端工具目录/版本化 → ⑤ OPA+OPAL 策略热插拔（Cedar-Python 暂缓）。
- **避坑**：sixb 仍在频繁 breaking、gura105 未发 npm、OpenFoundry(blueprint) 停维 9 个月、bkn 多许可、ActionRail 仍 beta——**只抄设计，不锁依赖**。
