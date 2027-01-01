# DISCOVERY — 可移植 AI 系统架构总纲（v8.0 预研）

> **勘误（2027-01-01 REVIEW 后修订）**：本文早期稿 registry 计数「177」为旧口径误写，实测 **116 entry**（L2 63/L3 16/L4 37）；组件目录 L2 30/L3 9/L4 11；层内 skills 32（13/8/11）。动态计数一律以 registry/生成视图为准（见 research/08 REVIEW B1）。

> 任务：task-20270101-001 · FDE 阶段 ① DISCOVERY
> 日期：2027-01-01 · owner：Rex（Limin Ren）· 调研执行：main-agent + 4 路子代理
> 状态：**待 owner 签字**（签字后进入 ② DESIGN：先总纲 OUTLINE，逐级细化）
> **v2 更新（2027-01-01 20:50）**：按 owner 追加需求增补第二轮调研——①跨 AI 系统适配槽（中性总纲 + 每系统分槽配置）；②过去一年成败经验回顾；③**红线级约束：基于已有优化、不重建、不丢好东西**。

---

## 1. 业务目标（owner 原话转译）

1. **可移植性**：基于 AI 系统可移植性，构造系统架构文档（基于现有 v7.3），使整套 AI 系统可**随时 / 简单 / 完整**地复制、优化、迭代。
2. **结构清晰可见**：AI 系统的结构必须一眼可见（组件、层级、依赖、状态、落点）。
3. **总纲先行**：先从总纲开始设计，再逐渐演变、细化为整个系统。
4. **工程化 + 全量调研**：完整工程化过程（FDE），全量 web search 参考业界最佳实践、官方文档（已完成，4 路调研）。

## 2. 干系人与角色

| 角色 | 关切 | 使用方式 |
|---|---|---|
| **Rex（owner/使用者）** | 随时换机、复制给他人、持续优化迭代 | 总纲入口 + 复制 runbook + 结构导航 |
| **Jerry（主 agent）** | 按架构文档建设、自我迭代、被复制后快速接管 | 架构总纲 + manifest + 门禁 |
| **新机器/新环境的操作者** | 从零到完整系统的最短路径 | replication-runbook + checklist |
| **审计者/复核子代理** | 系统是否与声明一致、有无漂移 | 机器可校验 manifest + 检查器 |
| **未来协作者/其他 agent** | 理解系统全貌、接入能力 | 结构视图 + registry + ADR |

## 3. 现状（本地三查结论，2027-01-01 实测）

### 3.1 已有基础（不重复建设）

- **OpenClaw 官方可移植原语齐备**：`backup create/verify/restore`（全量归档、永不原地恢复）、`backup git`（逐表 JSONL、--exclude-secrets）、`backup sqlite`、异地加密备份（OCSTOR1）、`migrate`（从 Claude/Codex/Hermes 迁入）、`doctor`（迁移后收尾）、换机 4 步官方 SOP、schema 版本契约。
- **本系统自建资产**：L0 installer（六步流水线 + 契约验证 + 快照回滚）、L2 backup 组件（3-2-1 策略封装官方）、capability_registry（registry 全量 entry，计数以 registry 实时为准 + health 探针）、system-assets.yaml + gen_asset_inventory.py、config.sh（脱敏快照 + 漂移检测）、scheduler-guard（manifest + orphan 扫描 + launchd 对账）、safe_commit.py、kb_index.py（Markdown 源真相 + 索引可重建）、41 篇 ADR、git 仓（workspace 版本化）。

### 3.2 核心缺口（本功能要解决的）

| # | 缺口 | 证据 |
|---|---|---|
| G1 | **两个世界未统一编排**：workspace（git 仓）与 state（~/.openclaw：SQLite/凭据/cron/渠道态）是两棵树，官方只给原语，没有「复制整套 Jerry 系统」的编排层 + runbook | 官方 migrating.md 是手工 5 步；L0 installer 验证的是 L1 最小契约而非整套系统 |
| G2 | **无系统级应然态 manifest + lockfile**：组件版本/依赖（brew/npm/pip）/模型路由/插件/MCP/launchd plist/skills 无一张「系统应然态」总清单；system-assets.yaml 偏资产登记非可复现 manifest | 调研 3/4 共同结论；capability_registry 有全量 entry（2027-01-01 实测 116：L2 63/L3 16/L4 37）但缺 lifecycle/owner/dependsOn/版本 |
| G3 | **结构不可一眼见全**：架构文档 1568 行单文件（方法论反模式），职责与台账混杂；无自动生成的组件/依赖/数据流视图；§2.1 手画 ASCII 图已与实态脱节 | 调研 4：Nygard「大文档永不被更新」；v7.3 §2.1 漂移活标本 |
| G4 | **无复制 runbook + fresh-machine 实测**：从空 macOS 到完整系统的端到端路径从未演练过；「随时/简单/完整复制」无验收证据 | 调研 1/2/3：fresh-machine 盲跑是唯一可信验收；本系统从未实测 |
| G5 | **无机器守卫防不可移植**：无「禁止硬编码机器特征（/Users/bangcle、主机名）」门禁；无 restore drill 定期触发；演进路线计数过时（§6.1 28 ADR/13 组件） | 调研 4：7 个检查器建议；v7.3 旧计数漂移实锤 |
| G6 | **凭据边界靠约定**：keychain/SQLite secret store 不入库的规则散落文档，无「凭据槽位清单 + 新机重放指引」 | 调研 1：官方 19+ 张脱敏表需重登；调研 3：credentials-manifest 只记槽位不记值 |
| G7 | **演进路线过时**：§6.3 的 2027-Q1 兜底已到（ADR-003 要求做一次自建知识库系统阶段评估） | 今日 2027-01-01 |

## 4. 业界/官方关键发现（4 路调研汇总，详细见 research/01~04）

1. **行业收敛**：agent 配置即代码（AGENTS.md 60k+ 采用；Skills/MCP/AGENTS.md 归 Linux Foundation AAIF）；12-Factor Agents（状态外置、无状态 reducer）；Microsoft APM 用 40 位 SHA lockfile。
2. **官方可移植模型**：OpenClaw = state 目录/workspace 两树分离 + 四类备份原语 + 4 步换机 SOP + schema 版本契约；身份边界明确（OAuth refresh 不随拷贝、设备配对双边注册、ratchet 渠道重连、脱敏备份恢复需重登）。
3. **跨厂商共同模式**：指令/配置/密钥三层分离；分层合并就近优先；AGENTS.md 中立化；headless 走 API key。
4. **可复现边界**：temperature=0 ≠ 可复现（batch invariance/GPU 非确定性）；可行 = 双泳道（确定性泳道走 pin 镜像 + 夜间 replay 比对）+ 配置指纹（manifest sha256 + 模型 deployment ID + 工具 schema 版本 + 外部返回值入史）。
5. **方法论**：arc42（12 区模板 + §5 分层白盒「Level-1 is your friend」）+ C4（4 级视图，图表即代码）+ ADR（Nygard/MADR）；ISO 42010 三视图（运行时/部署/质量）现版缺失；Diátaxis 文档四分式；Backstage catalog schema 可借；architecture fitness functions + doc-drift-guard 可机器化；ATAM 把「可移植」转成可测场景。
6. **开源生态**：无整套现成方案（差异化机会）；直接复用 = 官方 backup + ClawHub + chezmoi（跨机配置 + 凭据不入库）+ script/bootstrap|doctor 惯例；记忆可移植共识 = 「Markdown 源真相 + 索引可重建」（Letta MemFS/basic-memory/agentmemory 三项目同向验证）；排除 yadm（停更）/mem0（格式私有）。
7. **反模式红线**：同步整个配置目录 / 只拷 config 不拷 state / 硬编码密钥（2025 凭据泄露 +81.5%）/ 索引当源真相 / 规则只写散文无门禁 / 备份无验证 / 恢复无盲测。

## 5. 用户故事（可测）

- **US-1（换机复制）**：作为 Rex，当我的 Mac 需要更换时，我能按 runbook 把整套 Jerry 系统复制到新机，使所有组件/技能/知识/调度恢复可用，凭据按清单重登。
- **US-2（克隆分发）**：作为 Rex，当我要把系统复制给他人/新环境时，我能导出一份**脱敏可移植包**（无凭据、无机器特征），对方按引导向导在目标机完成装配。
- **US-3（结构可见）**：作为任意读者，当我打开架构文档入口时，我能一眼看到系统全貌（分层/组件/依赖/状态/落点），并沿导航钻取任意组件细节。
- **US-4（迭代演进）**：作为建设者，当我要新增/修改/删除一个组件时，我能按 FDE 流程在总纲中找到它的位置、评估影响面、过机器门禁，并留下 ADR。
- **US-5（漂移守卫）**：作为审计者，当我运行检查器时，我能发现声明态与实然态的漂移（组件缺失/计数过时/硬编码路径/调度未接线），并以机器结果为准。
- **US-6（灾难恢复）**：作为操作者，当系统损坏时，我能从备份恢复到最近可用状态，验证通过后恢复运行（restore drill 定期演练）。

## 6. 验收标准（DISCOVERY 出口，owner 签字后生效）

1. **可测场景**（ATAM 六要素）至少 3 条写入总纲：如「空 macOS 上操作者按 runbook 在 ≤120 分钟内完成复制且全部健康探针变绿」。
2. **结构视图**：总纲含一页系统全景（组件×层×状态×依赖），由 registry 生成（不手画）；任意组件 ≤3 次点击可达其设计/状态/ADR。
3. **应然态 manifest**：一份机器可校验的 system-manifest（含组件/版本/来源/落点/触发方式），与 registry/config.sh/launchctl 对账有检查器。
4. **复制 runbook + checklist**：从空环境到全绿探针的逐字步骤 + ATAM 场景判定清单；首次 fresh-machine 演练在 30 天内完成。
5. **凭据边界**：credentials-manifest 只记槽位与重放指引；复制包零凭据；secret-scan 门禁生效。
6. **文档集形态**：总纲 ≤500 行薄文档 + 文档集分治；v7.3 内容按迁移波次归位；机器守卫 ≥5 个挂 pre-commit。
7. **架构文档本身**：不破坏 FDE/ADR/分层契约既有规则；架构基线 sign-off 流程照走。

## 6.5 跨系统适配调研结论（第二轮·调研 5）

**核心事实（2027-01-01 核实）**：
- **WorkBuddy** = 腾讯 AI 办公工作台（workbuddy.cn），2026-09-02 开放平台四层模型：Skill（SKILL.md+references/scripts）/ Expert（角色编排 plugin.json）/ Connector（入口层 MCP/CLI 分发）/ MCP（协议层）。SKILL.md 与开放标准同构、frontmatter 有私有字段；规则入口为 UI「自定义指令」，官方未明示自动读 AGENTS.md（需实机验证）。
- **业界「一套定义多运行时」已有成熟先例**：AGENTS.md（agents.md 开放格式，2025-12 入 Linux Foundation AAIF，60k+ 项目）作单一事实源 + 每系统薄包装（Claude Code `@AGENTS.md` import / Gemini `settings.json context.fileName` / Cursor 原生直读）+ `.agents/skills/` 共享技能目录 + MCP 一次构建多系统复用。社区已有 sync 脚本生成器、Vercel skills CLI、gitagent export/run/import 三向转换器。
- **平台退休是常态**：Custom GPTs（2026-12-11 退休）、Gemini Gems（2026-12-17 消失）、Assistants API（2026-08-26 sunset）全部迁往 SKILL.md 文件化插件形态 → **「资产文件化 + 开放技能格式」是抵御平台锁定的事实方向** = owner 可移植需求的最强论据。
- **能力差异处理**：能力探针 + 声明 + 优雅降级（降级必披露，禁静默）；机器门禁（pre-commit/scheduler-guard）留在仓库 Git hooks 层（与运行时无关）。

**对本系统的落地结构（三块，全部基于现有资产，不重写）**：
1. **AGENTS.md 中性总纲**：身份宪法 + 架构引用 + 运行时无关规则 + 资产索引 + 能力声明（capability profile）；架构文档 00-system-architecture.md 仍为 SSOT，总纲是它的跨系统投影，规则事实不双写。
2. **.agents/skills/ 中性技能库**：现有层内 skill（实测 32：L2 13/L3 8/L4 11）已是标准六字段形态（实读确认），私有扩展收敛进 metadata 即可跨系统复用。
3. **adapters/ 每系统适配槽生成器**（sync-adapters.py，幂等 + diff 校验）：生成每系统入口文件（Claude CLAUDE.md @import / Gemini settings.fileName / WorkBuddy 自定义指令文本 / Cursor .mdc / CrewAI-ADK YAML），作为 **L1 适配层新增职责**（与 ADR-012 一致，不新建层）。

## 6.6 一年成败经验回顾（第二轮·调研 6，主会话提炼）

**成功的沉淀（保留/强化）**：FDE 5 阶段门禁 · 验收 7 步法 · ADR 41 篇制度 · registry 单一事实源 + 资产清单自动生成 · pre-commit 13 步机器门禁（历史口径；现 asset_gate.py 实测 15 门，以 registry/源码为准） · 三查防重复建设 · 知识库 Markdown 源真相 + 索引可重建 · 凭据分层 · 配置治理（脱敏快照 + 漂移检测）。

**失败的教训（16 条红线，转成总纲内置机制）**：
- **S 级安全**：客户端只读 / 明文凭据 / 客户数据 force-add / GitHub 凭据链路
- **A 级数据完整性**：批量正则截断 / git index 共享 / skill-sync 镜像 / 调试路径假象 / 会话 stale 误杀 / 隔离测试防误触
- **B 级流程**：.doc 表单域假象 / 定时任务接线（二次）/ LaunchAgent PATH / 检测器口径分裂 / 重启/升级语义
- **6 大根因类**：① 单一事实源缺失 → **数字不手写，手写不数字**；② 隔离不彻底 → **共享资源要么物理隔离要么显式对账**；③ 凭据/敏感边界靠自觉 → **凭据零入库 + 槽位清单化**；④ 验收缺最后一公里 → **闭环 = 实现+测试+可持续触发+盲跑验收**；⑤ 文档与实现漂移 → **薄总纲 + 文档集 + 机器生成视图 + 漂移守卫**；⑥ 路径/环境硬编码 → **零机器特征硬编码 + 环境声明化**。

**红线级约束（owner 2027-01-01 20:43 明示）**：
- **基于已有优化，不是重建**：现系统架构已经很好了，本次是「进一步优化」；禁止丢弃已有好的部分。
- **重构而非重写**：现有资产（components/skills/plugins/ADR/registry/门禁/文档）全部保留复用。
- **新的一年重新整合出发**：基于一年成功+失败经验重新整合后再出发。

## 7. Out-of-scope（显式排除）

- 不重写 OpenClaw 官方 backup/restore/migrate 原语（封装不重造）。
- 不引入 Structurizr/Java 工具链（图用 Mermaid/D2）。
- 不建自研 state 同步器（官方 restore 语义优先，编排层只在外部）。
- 不做「AI 行为逐字节复现」（业界已证伪；只做可归因 + 双泳道）。
- 本次不评估 L0-L4 迁移 lobster（另立任务）。
- 不把记忆/会话历史纳入复制包默认内容（保持脱管，加密备份另议）。

## 8. 待 owner 拍板项（DESIGN 前必须定，来自调研 4 的 Q1-Q8 精选）

| # | 决策点 | 选项 | 调研建议 |
|---|---|---|---|
| D1 | **可移植性目标档位** | A=文档+runbook 描述清楚、人工执行（成本 M-L）/ B=可执行 manifest 对账+一键 bootstrap+季度 restore drill（成本 L+） | **先 A，30 天真机演练后再评 B** |
| D2 | **总纲形态** | (a) 薄总纲+文档集【建议】(b) 单文件强分节折叠 (c) arc42 全量 12 区单文件 | (a) |
| D3 | **图表工具链** | (a) Mermaid (b) D2（已有技能）(c) Structurizr | a+b，不上 Structurizr |
| D4 | **manifest 权威源** | (a) 扩 capability_registry 为唯一模型、system-manifest 为其视图【建议】(b) 新建 system-manifest.yaml 为权威 (c) L0 system-assets.yaml 升正 | (a) |
| D5 | **state 世界纳入方式** | (a) 只封装官方 backup/restore+人工激活做编排层【建议】(b) 自建 state 同步器 | (a) |
| D6 | **凭据策略** | 只做槽位清单+人工重放指引【建议】/ 支持加密包随备份恢复 | 槽位清单先行 |
| D7 | **文档检查器治理位置** | 全部进 pre-commit；日级 manifest_reconcile 登记进 scheduler-guard | 是 |
| D8 | **v7.3 与 v8.0 并存方式** | 并存一个迭代（旧文件加迁移指针，Wave 4 删除）/ 一次性切换 | 并存一迭代 |

## 9. 建议的下一步（DESIGN 阶段入口）

1. owner 对 D1-D8 拍板（可整体采纳调研建议 = 最快路径）。
2. 进入 DESIGN：先出**总纲 OUTLINE**（薄总纲 12 章骨架 + 一页 canvas + 3 视图补全 + 6 件套复制制品声明），owner sign-off 后逐级细化（Wave 0-4 迁移计划）。
3. 总纲 OUTLINE 评审通过前不触碰 v7.3 正文；v7.3 基线保持锁定状态。

---

## 附录 A：调研产物索引

| 文件 | 内容 | 规模 |
|---|---|---|
| research/00-local-three-checks.md | 本地三查（官方能力/自建资产/缺口） | 47 行 |
| research/01-official-docs.md | 官方文档路（OpenClaw 20+ 页 + 13 厂商页） | 299 行 |
| research/02-industry-practices.md | 业界实践路（18 查询 / 22 实践 / 16 反模式） | 43 行（结构化补录） |
| research/03-open-source.md | 开源方案路（40+ 仓库核实） | 349 行 |
| research/04-architecture-methodology.md | 架构方法论路（arc42/C4/ISO/ATAM/迁移波次） | 352 行 |
| research/05-cross-runtime.md | 跨系统适配路（WorkBuddy 核查/AGENTS.md 中性层/适配槽） | 318 行 |
| research/06-experience-retrospective.md | 一年成败经验回顾（16 红线/6 根因/经验→机制映射） | 主线提炼 |

## 附录 B：来源规模统计

- 两轮共 **6 路子代理**执行 **87 次 web 查询**（第一轮 61 + 第二轮 26），深读 **60+ 官方页面/标准/论文**，核实 **40+ GitHub 仓库**（star/许可证/活跃度当日实测）。
- 覆盖：OpenClaw 官方文档（本机镜像 + 线上交叉）、Claude Code / Codex / Gemini CLI / Cursor / Windsurf 官方、arc42 / C4 / ISO 42010 / 12-Factor / ATAM / Diátaxis / MADR / Nygard、AAIF / MCP / A2A / AP、chezmoi / ClawHub / Letta / basic-memory / agentmemory / APM / yuki-code / Backstage / doc-drift-guard 等。
