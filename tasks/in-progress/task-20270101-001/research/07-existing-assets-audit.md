# 07 · 已有资产全盘对账审计（三源）

> **审计型任务** · 触发：owner 2027-01-01 22:12/22:15 两问
> ① 全盘梳理已有资产，是否还有「已存在但没纳入架构文档 / 差点重造」的机制？
> ② 架构文档及其家族的变更，是否遵守它自己制定的变更管理规则？
> **快照时点**：2027-01-01 22:20 (Asia/Shanghai) · HEAD `076ecf9b` · 分支 main
> **口径**：三源 = workspace 仓（git）+ 全局 `~/.openclaw/` + 配置/调度；官方/第三方与自建分列。

---

## A. 结论速览（先看这个）

1. **v8.0 设计稿的资产计数全面过时**——不是没资产，是稿沿用了旧口径。真实规模更大（见 B）。
2. **5 个组件已登记 registry 但 v7.3 架构正文从未提及**（真·「已有没纳入架构」，见 C）。
3. **一整个「规则/规范家族」v8.0 稿几乎没引用**：`docs/conventions/` 6 篇（含**变更管理权威源 version-management**）、AI 能力工程规则、RUN-RULES（见 D）。这与 owner 上一问「规则冲突仲裁已有基础」同源：**规则早存在，散在多处，v8 稿差点当新东西或直接漏掉**。
4. **一批 2026 Q4 建的自守护组件**（system-governor / context-guardian / session-* / gateway-safety / delivery-quality…）没在 v8 横切篇挂接（见 E）。
5. **架构变更部分守规矩、但有真实缺口——owner 的担心成立**：L3「owner 拍板 + ADR」是建议文字、无机器强制；架构家族锁清单不全（见 G）。

---

## B. 资产计数对账（v8 稿口径 vs 实测）

| 项 | v8 稿写的 | 实测（2027-01-01） | 结论 |
|---|---|---|---|
| registry entry | 177 | **116**（L2 63 / L3 16 / L4 37；含组件+skill+脚本） | ❌ 稿过时 |
| L1 组件 | 5 | 5 | ✅ |
| L2 组件目录 | 19 | **30** | ❌ |
| L3 组件目录 | 7 | **9** | ❌ |
| L4 组件目录 | 7 | **11** | ❌ |
| 仓内 skills | 37 | **32**（L2 13 / L3 8 / L4 11） | ❌ |
| registry `maturity` 字段 | 假设已有 | **0 个**（字段不存在） | §4.5 成熟度是真新增 |
| LaunchAgents（本系统） | 未提 | **28**（manifest 登记 26） | 见 F |
| 全局 `~/.openclaw/skills` | 未提 | 26（含 arkcli-* 第三方） | 三源盲区 |
| 全局 plugin-skills | 未提 | 19（多为 wecomcli-* 插件自带） | 第三方，单列 |
| architecture 规范 .md | 未提 | 55 | 家族庞大 |

> **处置**：v8 遵循「数字不手写」——正文删除全部硬编码计数，01 资产清单改 registry 生成视图；本报告计数仅作快照，W2 迁移时以生成值为准。

---

## C. 已登记 registry 但 v7.3 架构正文未提及的组件（5 个，真遗漏）

| 组件 | 层 | 职责（据 registry/文档） | v8 稿 |
|---|---|---|---|
| `context-guardian` | L2 | 上下文护栏（防溢出/污染） | 未提 |
| `gateway-safety` | L2 | 网关操作安全护栏 | 未提 |
| `memory-promotion-gate` | L2 | 记忆晋升门（high-risk 拦截/幂等去重；BUILD-RULES 门禁表提过，架构正文无） | 未提 |
| `wecom-ax-collector` | L2 | 企微 AX **只读**采集（宪法 C-01 的机器实现） | 未提 |
| `customer-project-register` | L4 | 客户项目登记（有完整 PRD/SPEC/REVIEW/ACCEPTANCE） | 未提 |

> 三连证方法：磁盘目录 ↔ registry 路径/id ↔ v7.3 全文字符串。L1 的 agent-registry/context-bus/error-handler/telemetry **已在 registry 以 `path:` 形式登记**（registry.yaml L85-99 注释说明），非遗漏。

---

## D. v8.0 稿漏掉的「规则/规范家族」（比单组件更关键）

| 规范文件 | 角色 | v8 稿引用次数 |
|---|---|---|
| `docs/conventions/version-management.md` | **版本/变更唯一权威源 v1.1**（SemVer/变更分级 L1-L3/四同步/锁+CAS） | **0** |
| `docs/conventions/commit-and-config.md` | 提交与配置约定 | 0 |
| `docs/conventions/delivery-acceptance.md` | 交付验收 7 步法 | 0 |
| `docs/conventions/dev-standards.md` | 开发标准 | 2 |
| `docs/conventions/github-collaboration.md` | Git 协作隔离 | 0 |
| `docs/conventions/multi-session-build.md` | 多会话建设 | 0 |
| `BUILD-RULES-AI-capability-engineering-v1.0.md` | AI 能力工程规则 | 0 |
| `RUN-RULES-agent-operation-v2.1.md` | **Agent 对外反馈行为唯一权威源** | 待补 |
| `RULES-MAP-system-norms-v1.0.md` | 全规则地图 + 优先级仲裁 | 已引（08 §4.7） |

> **处置**：v8 文档集导航（00 §13）+ 07 横切篇必须把这一家族作为「引用的权威源」挂齐；规则单点定义、不复制正文。

---

## E. 未在 v8 横切篇挂接的「自守护」体系（2026 Q4 建成）

真实组件，应在 `07-cross-cutting.md` 从抽象词落到组件名：

- **上下文/会话**：context-management · context-guardian · session-boundary-guard · session-isolation · session-recovery
- **系统守护**：system-governor · gateway-safety · delivery-quality · capability-router
- **记忆**：memory-embedding · memory-promotion-gate · ai-knowledge-base
- **调度可靠性**（plist 形态）：auto-recovery · service-guardian(-daemon) · scheduling-health · provider-health · gateway-watchdog · compaction-gate
- **采集**：wecom-ax-collector（只读红线落地）

---

## F. 调度接线（28 plist vs manifest 26）

未登记 manifest 的 3 个：`ai.openclaw.gateway`（运行时自身，建议豁免）、`ai.openclaw.ledger-view`、`com.bdms.server`。
> 这是红线 C-11（定时任务必须接线）的活样本；scheduler-guard `find_orphan_scripts()` 应覆盖。W4 守卫复核。

---

## G. 架构家族变更是否守自己的规则？（owner 第 2 问）

### G.1 已遵守的

- `docs/architecture/00-system-architecture.md` 在 `shared-files.yaml` **A 层 mode:mixed** → 必须走 `safe_commit.py`（隔离 index + 锁/CAS）。本次 v8 全程用 safe_commit，✅。
- asset_gate **step12 变更管理 + step13 共享文件锁** 在跑（每次提交实测 PASS）。
- version-management §2.1 已规定：**L3 系统级变更（架构级调整/根规则修改）= owner 拍板 + ADR + 迁移指引**。
- 本次 v8.0 走了完整 FDE（DISCOVERY owner 签字 → DESIGN → 待 REVIEW），且只在任务目录起草、未动正式架构文件，方向正确。

### G.2 真实缺口（担心成立）

1. **L3 的「owner 拍板 + ADR」是建议文字，无机器强制**：`change_management.py` 只卡「版本化 .md 要有变更史表格 + registry↔清单四同步」，**不卡架构变更必须带 ADR/sign-off**。与「三查靠自觉」同构——规则有、门禁缺。
2. **架构家族锁清单不全**：shared-files A 层只锁了 `00/01/02/03 + BUILD-RULES×2 + RUN-RULES`；**`conventions/` 6 篇（含 version-management 自身）、RULES-MAP、REDLINES 索引、v8 新 15 篇文档集均不在锁清单** → 改它们不触发锁/CAS，并行可冲突。
3. **v8.0 自身是一次 L3 变更，尚未配 ADR**：W6 正式落位 `docs/architecture/` 前必须补 ADR（可移植总纲 v8.0）+ owner sign-off + 迁移指引，作为首个「吃自己狗粮」样本。
4. **v7.3「只读历史基线」无机器强制**：目前靠约定，需路径保护/CI 拦截（仅放行「加迁移指针」那一次）。

### G.3 解决方案（写进 v8 设计）

- **架构家族自适用条款**（08 §4.8）：架构/规则文档家族变更一律按 **L3** 走——FDE + owner sign-off + ADR + 迁移指引；紧急修复走追认。
- **新门禁 `architecture_change_gate.py`**：触达架构家族清单 → 校验关联 ADR id + sign-off 标记，缺则阻断；v7.3 基线目录默认拒写（白名单单次放行）。
- **扩锁清单**：把 conventions/、RULES-MAP、REDLINES、v8 文档集 15 篇纳入 shared-files A 层。
- **元规则自举**：`version-management.md` 自身的修改 = 最高门槛（owner + ADR），防「管规则的规则」被悄悄改。

---

## H. 磁盘卫生 / 可移植性（三连证，删前复核纠正了一处误判）

- `L3-business/components/finance_engine`：**不是重复垃圾**——是被 git 跟踪的**符号链接 → finance-engine**（kebab 目录名 + Python `import finance_engine` 需 snake_case 的兼容手段，registry 测试命令依赖）。**不得删除**。真实问题是**可移植性**：symlink 在 Windows（`core.symlinks=false`）检出会断，与 03 §8.3/14「禁 symlink」原则冲突 → W3 改 import 适配/包目录（已记入 05 篇）。
  > 教训：本节初稿曾据 `git ls-files` 的路径前缀折叠误判为「未跟踪重复目录」，删前三连证（C-08）拦下——正是本审计推荐规则的实战验证。
- `L4-proprietary/components/contracts.db*`（52K + wal/shm）：未跟踪 + **已被 .gitignore 覆盖** + 无代码引用（活库为 `L3-business/contracts.db`，代码用 `../../../contracts.db`）+ 停在 2026-10-17，确为残留。**2027-01-01 22:36 owner 确认「删除」，已 trash（可恢复，`~/.Trash/l4-contracts-db-residue-20270101_223700/`）**，原位置清空，git 无变化。

---

## I. Action Items（进入 v8 设计 / BUILD）

| # | 动作 | 波次 |
|---|---|---|
| 1 | 00/02/04/05/06/13/14 删除硬编码计数，统一 registry 生成口径 | W2 |
| 2 | 04 补登 context-guardian/gateway-safety/memory-promotion-gate/wecom-ax-collector；06 补 customer-project-register | W2 |
| 3 | 07 横切篇挂接自守护组件体系（E 表） | W2 |
| 4 | 00 §13 + 07 挂齐 conventions/6 篇 + AI-capability + RUN-RULES 权威源 | W2 |
| 5 | 08 新增 §4.8 架构家族自适用 + `architecture_change_gate.py`；扩 shared-files 锁清单 | W4 |
| 6 | v8.0 落位前补 ADR + owner sign-off（首个自适用样本） | W6 |
| 7 | v7.3 只读基线机器保护 | W6 |
| 8 | scheduler-guard 复核 ledger-view / bdms.server 未登记 | W4 |
| 9 | 磁盘清理：contracts.db（L4 残留）**已 trash（owner 22:36 确认，可恢复）**；finance_engine symlink 不删、W3 做跨平台 import 适配 | 已完成 / W3 |
