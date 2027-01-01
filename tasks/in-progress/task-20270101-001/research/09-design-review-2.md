# 09 · v8.0 设计稿 REVIEW-2 复审报告（独立上下文）

> 审计时间：2027-01-01 23:1x (Asia/Shanghai) · 复审基线 commit：`776f14e29c5643b50856545428c29a1249a01623`
> 前置提交：`a43c0416`（BLOCKER+MAJOR 整改）→ `a0a3b453`（B1 收尾）→ `776f14e2`（REVIEW-2 发起）
> 审计者：REVIEW-2 独立上下文子代理（只读；唯一写 = 本文件）
> 判据：REVIEW-1（research/08）4 BLOCKER + MAJOR/MINOR 闭环验证 + 新引入缺陷扫描 + discovery §6(7) + OUTLINE §0.1(R1–R7)
> 口径：所有计数/路径均为 2027-01-01 23:1x 实测（registry.yaml 116 entry；磁盘 L2 30/L3 9/L4 11；ADR 41 文件/40 编号；skills L2 13+L3 8+L4 11=32；asset_gate 15 门；全局 skills 26/plugin-skills 19/agents 8/plugins 2/plist 本系统 28/manifest 26）

---

## 0. 元信息

| 项 | 值 |
|---|---|
| 复审基线 | `776f14e29c5643b50856545428c29a1249a01623`（`git rev-parse HEAD` 实测确认） |
| 复审范围 | 4 BLOCKER（B1–B4）+ 6 MAJOR + 4 MINOR + 判据 A(7)/R(7) + 新引入缺陷 |
| 只读约束 | 未触碰 registry/shared-files/scripts/git index/docs/architecture 生产文件；`git status --porcelain` 前后一致（并行会话在途改动非本审计产生） |
| 实测方法 | 独立重数 registry/磁盘/ADR/asset_gate/plist/skills + 与设计稿逐一核对 |

---

## 1. 总结论

**有条件可进 BUILD**。

REVIEW-1 的 4 个 BLOCKER（数字一致性崩溃 / 骨架空壳 / 可移植覆盖盲区 / ≤500 行与生成视图矛盾）经返工后**全部降级**：B3 完全闭环，B1/B2/B4 仅剩执行细节级残留（1 处图内旧数、1 篇缺 W2 对照表、1 处图注未标），均非设计方向性缺陷；MAJOR 6 项中 5 项闭环；MINOR 4 项全部闭环。判据 A 由 REVIEW-1 的 1PASS/4PARTIAL/2FAIL 提升为 2CLOSED/5PARTIAL，判据 R 由 3PASS/3PARTIAL/1FAIL 提升为 3CLOSED/4PARTIAL，无 FAIL。进 BUILD 前须 owner 裁决 3 类悬置项（见 §7）。

---

## 2. 判据 A 逐条（discovery §6）

| # | 判据 | REVIEW-1 | REVIEW-2 | 证据 |
|---|---|---|---|---|
| A1 | ATAM 六要素场景 ≥3 条写入总纲 | FAIL | **CLOSED** | 14 §9.1 4 场景（S1 复制/S2 漂移守卫/S3 凭据重放/S4 restore drill）每条含 来源/刺激/环境/工件/响应/响应度量 六列（14 §9.1 L213-219） |
| A2 | 结构视图：registry 生成（不手画）+ ≤3 跳 | PARTIAL | **PARTIAL** | 00 §2 图注 B4 决策（生成视图占位，`capability_registry.py --emit-architecture-view` W4 交付）✓；00 §3.4 图未加生成标注（B4 决策要求 §2/§3.4 都标）✗；≤3 跳可达 ✓（00 §13 导航） |
| A3 | 应然态 manifest：机器可校验 + 对账检查器 | PARTIAL | **PARTIAL** | 14 §3 system-manifest 设计（schema v1 + generated_from + 三块）✓；生成器 `--emit-manifest` 实测未实现（capability_registry.py grep 0 命中，W4 待建）✓ 标注一致；adr_census 已标「已有：kb_index.py --adr-audit」✓ |
| A4 | 复制 runbook + checklist + 30 天演练 | PARTIAL | **PARTIAL** | 14 §5 10 步 runbook（S0–S10）✓；14 §9.2 硬承诺「≤30 天（2027-01-31 前）」✓；逐字 checklist 仍为原则（「每步留证据 + 任一步失败即停」），非逐字命令清单（W4 补） |
| A5 | 凭据边界：槽位零值 + 复制包零凭据 + secret-scan | PASS | **CLOSED** | 14 §6 槽位 4 项零值 + 重放命令；secret_scan.py（step 0）实测在跑；Never 凭据进 git/复制包/markdown/记忆 ✓ |
| A6 | 文档集形态：≤500 行 + 波次归位 + 守卫 ≥5 挂 pre-commit | FAIL | **PARTIAL** | 00 实测 404 行 ≤500 ✓；W2 对照表 11/12 篇 + 09/10 实质化 ✓（03 缺表见 §4 B2）；守卫 ≥5 挂 pre-commit 仍全部「待建」（08 §5 9 项，W5 才接入）——BUILD 前不可达成，属 BUILD 阶段验收项非设计缺陷 |
| A7 | 架构文档不破坏既有规则 + sign-off | PARTIAL | **PARTIAL** | 00 §10 变更规则 + 08 §4.8 家族自适用 + v8.0 自身 W6 补 ADR ✓；sign-off 未发生（OUTLINE §8 5 项待确认，流程进行中） |

## 3. 判据 B 逐条（OUTLINE §0.1 R1–R7）

| # | 判据 | REVIEW-1 | REVIEW-2 | 证据 |
|---|---|---|---|---|
| R1 | 可移植 ≤120min/探针全绿/restore drill 每季 | PARTIAL | **PARTIAL** | 14 §1 ≤120min + 100% 绿 ✓；14 §9.2 首次盲跑 ≤30 天（1/31 前）硬承诺 ✓；无基线实测（从未演练，W5 首次）；探针集合 N 未定义（health.py × N） |
| R2 | 结构可见 ≤500 行/≤3 跳/图与 registry 一致 | PARTIAL | **PARTIAL** | 00 404 行（≤500 正文）✓；≤3 跳 ✓；图由 registry 生成 = B4 决策已定、生成器 W4 待建（现图占位 + §2 图注）——2/3 达标，第 3 项依赖 W4 |
| R3 | 先总纲后细化 | PASS | **CLOSED** | OUTLINE 先行 + W1 骨架 → W2 细化；OUTLINE §0.1 R3 写入；不跳级 |
| R4 | 全量调研 2 轮 6 路 87 查询 | PASS | **CLOSED** | discovery 附录 A/B：6 路子代理 87 次查询（61+26）；research/01–05 磁盘实测存在；TASK.yml g1 done |
| R5 | 重构非重写，继承率 ≥80% | FAIL | **PARTIAL** | 41 ADR/registry 116/32 skills/16 红线/asset_gate 15 门零废弃 ✓；OUTLINE §1.3 继承率测量法已定义（W2 章节覆盖率，非文件数）✓；03 篇缺 W2 对照表使测量表不齐（12 篇中 11 篇有表） |
| R6 | 16 红线 + 6 根因全部映射为机制 | PARTIAL | **PARTIAL** | OUTLINE §5 经验映射表 ✓；13 篇 16 红线分级 + C-09/C-16 分级对账注记（待 owner 裁决）✓——映射齐全，悬置裁决项 |
| R7 | 跨系统一致 ≥3 系统入口 + 规则单点 | PASS | **PARTIAL** | 03 §8.2 六系统入口映射表（≥3）✓；规则单点定义 ✓；sync-adapters.py 生成器 W3 待建（现无生成物） |

## 4. B1–B4 逐项闭环验证（含独立重数）

### B1 数字一致性 —— **PARTIAL（正文口径全清零，1 处图内旧数残留）**

**REVIEW-1 点名项清零验证**：

| 旧口径 | REVIEW-1 出处 | REVIEW-2 实测 | 结论 |
|---|---|---|---|
| 177 entry | discovery L32/L39 | discovery 顶部加「勘误」注记（L3）：旧口径误写，实测 116；正文 L41 改 116 | ✅ 清零（research 历史保留合理） |
| 「37 skill」5 处 | OUTLINE L68/L90/L143；03 L131；14 L113/L187 | OUTLINE 3 处全部改 32（13/8/11）；03/14 全部改 32 | ✅ 清零（research/05 L241 历史保留） |
| 「19/7/7」 | CONTEXT L17 | CONTEXT 改 30/9/11 | ✅ 清零 |
| 「13 门禁」 | OUTLINE R5 | OUTLINE R5 改「asset_gate 现行门集合」；CONTEXT/09 写「15 门」；discovery §6.6「pre-commit 13 步」保留为经验回顾句（历史 step 口径，上下文合理） | ✅ 清零（§6.6 历史句保留，见 N11） |

**独立重数 vs 设计稿现写值**：

| 实测项 | 独立重数（2027-01-01 23:1x） | 设计稿现写 | 结论 |
|---|---|---|---|
| registry entry | 116（L2 63/L3 16/L4 37，yaml 实测） | discovery L3/L41 116（L2 63/L3 16/L4 37） | ✅ 一致 |
| registry lifecycle | stable 106 / deprecated 8 / draft 2 / archived 0 | 00 §1.2 L70 同 | ✅ 一致 |
| 组件目录 | L2 30 / L3 9（含 finance_engine symlink）/ L4 11 | CONTEXT L17 30/9/11；09 阶段表 L1 5/L2 30/L3 9/L4 11 | ✅ 一致 |
| 层内 skills | 13+8+11 = 32（磁盘实测） | OUTLINE/03/14 全部 32（13/8/11） | ✅ 一致 |
| asset_gate 门数 | **15 门**（main() 逐门数：明文凭据/资产清单/防重复/强制登记/注册表自校验/生命周期设计/生命周期新增/SKILL frontmatter/生成物 force-add/伪 UTC/版本三源/变更管理/共享文件锁/Release Gate L0/前端规范静态门） | 09 阶段表/CONTEXT「15 门」 | ✅ 一致（注意：pre-commit hook 段为 0,1,2,3,3b,4,5-11 收敛,12 = 8 个命名段，asset_gate 是 15 门内部清单——两口径并存但均如实） |
| ADR | 41 文件 / 40 编号（`202608-018` 与 `202609-018` 同号不同年，无真·重复；023 权威稿+组件副本 copy_of 双份实测在） | 00/10「41 篇/40 编号/023 双份」 | ✅ 一致；10 篇索引表 41 行与磁盘 41 文件逐行一致（diff 0 差异） |
| 全局 state 树 | skills 26（arkcli-* 25 + product-kb 1）/ plugin-skills 19 / agents 8 / plugins 2 / plist 全 37（本系统 28）/ manifest 26 / 未登记 3（gateway、ledger-view、bdms.server） | 14 §2.1 逐项同 | ✅ 全部一致 |

**残留**：**00 §3.4 图 A06「L4-proprietary/<br/>7 专有组件 + 专家 skill」——「7」是 v7.3 旧 L4 组件数（实测 11 目录）**。违反「数字不手写」的图内手写旧数（N1）。

### B2 骨架空壳 —— **PARTIAL（09/10 已实质化；03 缺 W2 对照表）**

REVIEW-1 点名 6 篇（01/02/09/10/11/12/13）零内容指针：

| 篇 | REVIEW-2 实测 | 结论 |
|---|---|---|
| 09 演进路线 | **实质化**：阶段总表（5 阶段含实测计数：L1 5/L2 30/L3 9/L4 11/skills 32/15 门/ADR 41）+ 修正过时计数（28 ADR/13 组件 → 实测值）+ W2 对照表 | ✅ 闭环 |
| 10 决策记录 | **实质化**：41 行 ADR 索引表（编号/标题/文件名）与磁盘逐行一致 + 编号规则（040 权威/023 双份/030 旧式/018 同号不同年注记）+ W2 对照表 | ✅ 闭环 |
| 01/02/11/12 | 内容摘要 + **W2 迁移对照表**（源/必带内容/验收判据三列，具体到可勾验：如 01「逐节对照 v7.3：每节有落点；契约条目无删除」；02「安装命令逐字保留」；11「术语条目数不减；引用无断链」） | ✅ 可勾验（骨架 + 验收判据 = 设计完成态） |
| 13 问题索引 | 16 红线分级 + **C-09/C-16 分级对账注记**（待 owner 拍板）+ DEFECT-LEDGER 索引（29 VERIFICATION+4 组件缺陷+34 脚本，与磁盘 DEFECT-LEDGER 实测一致）+ W2 对照表 | ✅ 闭环 |
| **03 L1 抽象** | 实质内容（10 项契约含说明列/适配层目录/OpenClaw 映射/L1 组件表含状态/adapters 8 节）**但缺 W2 迁移对照表**——OUTLINE §1.3 L111 声称「已入 01–07/09–13」与实际不符（12 篇中 11 篇有表） | ⚠️ 缺口（N2） |

### B3 可移植覆盖 —— **CLOSED**

REVIEW-1 点名 14 §2 只画目录名、全局 state 树无清单。REVIEW-2 实测：

- **14 §2.1 state 树逐项清单（B3 补）**：8 项（全局 skills 26/插件自带 skills 19/插件 2/agents 8/调度 28/配置 1/状态库若干/凭据槽位制），每项给 路径（实测）/数量（实测）/来源/复制方式/重放步骤 五列 ✅
- 独立重数全部与表一致（见 B1 表）✅
- **lockfile 扩展段**：L68「现 schema v1 仅 runtime/architecture/adr_set/components/skills/credentials_slots 6 段；B3 要求补 plugins / mcp / 模型路由 / plist 指纹 段（W4 随 manifest 生成同步）」——写明 ✅
- 未登记 3 plist（ledger-view/bdms.server/gateway）处置：表内注明「须豁免或登记（见 07 §F）」——指向 research/07 §F（该节确实写明 3 个未登记 + gateway 建议豁免 + W4 守卫复核）✅（引用歧义见 N5）
- 重放步骤对应 runbook S2–S6（配置 S2/agents S3/skills+plugins S4/调度 S5/凭据 S6）✅

**残余 MINOR**：表引言写「路径/来源/版本/复制方式/重放步骤」但表头无「版本」列（N8）；「版本」由 lockfile 承担，W4 生成时补列。

### B4 ≤500 行 vs 生成视图矛盾 —— **PARTIAL（决策闭环；§3.4 图注落实不全）**

REVIEW-1 指出的不可兼得已通过 **OUTLINE §0.3 B4 决策** 消解：

- **决策**：「结构图由 registry 生成（不手画）」优先；总纲 ≤500 行约束对象 = **正文**（不含生成视图引用）；图由 `capability_registry.py --emit-architecture-view` 输出 Mermaid（W4 交付）；00 §2/§3.4 图注标注生成命令+时间+registry sha，人工不直接改图 ✅
- R2 验收同步改写（OUTLINE §0.1 R2：「总纲 ≤500 行正文；结构图由 --emit-architecture-view 生成」）✅
- **00 正文行数**：实测 404 行（≤500，正文口径更少）✅
- **生成命令状态**：`--emit-architecture-view` 与 `--emit-manifest` 实测均未实现（capability_registry.py grep 0 命中）——设计稿将其标注为「正式落位时由…生成（W4 交付）」，「待建」表述正确，**未把待建误写为已存在** ✅
- 00 §6 生成命令表列出的 `--list/--validate/--coverage`、`gen_asset_inventory.py --check`、`kb_index.py --validate`、`scheduler-guard/audit.py` 全部实测存在 ✅

**残留**：00 §3.4 归属图谱未加生成视图标注（B4 决策要求 §2/§3.4 都标，实际仅 §2 有）（N3）。

## 5. MAJOR/MINOR 处置核对

### MAJOR（6）

| # | 问题 | REVIEW-2 处置验证 | 结论 |
|---|---|---|---|
| M1 | ATAM 六要素场景未写入 + 30 天演练承诺缺失 | 14 §9.1 4 场景六要素表（超 REVIEW-1 要求的 3 条）+ §9.2 硬承诺「≤30 天（2027-01-31 前）」 | **CLOSED** |
| M2 | 继承率 claim 无测量方法 + 抽查丢 12 处内容 | OUTLINE §1.3 测量法定义（W2 章节覆盖率）；00 §9.1 运行时服务管理补回（治理规则 3 条实测在）；04 §4 四件套清单 + §5 配置安全保护补回；03 §2 契约说明列 + §7 状态列补回 | **CLOSED**（03 缺 W2 表使测量表不齐，见 N2） |
| M3 | 00 §2/§3.4 图手写非 registry 生成 | B4 决策 + §2 图注（占位 + 生成命令 + W4）✓；§3.4 未标 | **PARTIAL**（同 N3） |
| M4 | tool-policy 双登记 | 04 §2 末行「tool-policy 为 **L1 组件**（归属见 03 §7），L2 仅引用不重复登记」——设计稿内部统一为 L1；与 registry 现状（L2 entry，L1 组件以 scope_exemptions 豁免 4 个、tool-policy 未豁免）的差异由 03 §7 注明「W2 需在 registry 明确登记方式」 | **CLOSED**（设计稿消解；registry 对齐留 W2，03 §7 已注明） |
| M5 | 00 §4 错引「见 08 §4.6」 | 实测 00 L236 已改「见 08 §4.7」（rule_conflict 确实在 08 §4.7） | **CLOSED** |
| M6 | 14 §7 adr_census 重复列 | 实测 14 §7 标注「**已有**：kb_index.py --adr-audit，不重复建设」；kb_index.py --adr-audit 参数实测存在 | **CLOSED** |

### MINOR（4）

| # | 问题 | REVIEW-2 处置验证 | 结论 |
|---|---|---|---|
| m1 | C-16 分级三处不一 | 13 篇 L15 加「分级对账（REVIEW m1，待 owner 拍板）」注记：REDLINES C-09 物理在 §2 A 段、C-16 标题标 A 级但物理在 §3 B 段（实测确认）；「裁决前不擅自降级任何红线」 | **CLOSED**（注记化，裁决挂 owner §7） |
| m2 | 00 §0 配套文档行 3 项 vs 07 §2 家族 11 项 | 00 L21 已改「规则/规范家族权威源全表见 07-cross-cutting.md §2」 | **CLOSED** |
| m3 | finance_engine symlink W3 处置悬空 | OUTLINE §6 W3 行已加「**finance_engine symlink → 跨平台 import 适配（去 symlink 依赖，Windows 可检出）+ 验证**」；05 §2 symlink 说明 + 不可删理由实测一致（symlink 存在） | **CLOSED** |
| m4 | 14 §3 manifest 样例 maturity 与现网冲突 | 14 L91 标注「maturity: L3 # W4 随 registry 扩展引入（现网暂无此字段，见 08 §4.5）」；registry 实测 0 个 maturity 字段 | **CLOSED** |

## 6. 新引入缺陷扫描（REVIEW-2 发现，均 MINOR 级）

| # | 缺陷 | 位置 | 严重度 |
|---|---|---|---|
| N1 | 00 §3.4 图 A06「7 专有组件」= v7.3 旧 L4 数（实测 11 目录）——图内手写旧数，B1 唯一残留 | 00 L195 | MINOR（B1 残余） |
| N2 | 03 篇缺 W2 迁移对照表；OUTLINE §1.3「已入 01–07/09–13」声称与实际（11/12 篇有表）不符 | 03 全篇 / OUTLINE L111 | MINOR（B2 残余，影响继承率测量完备性） |
| N3 | 00 §3.4 图无 B4 生成标注（仅 §2 有），B4 决策执行不全 | 00 §3.4 | MINOR |
| N4 | 00 §13「../INCIDENT-REDLINES-index-v1.0.md」相对路径——v8 落位 docs/architecture/ 后解析为 docs/INCIDENT-REDLINES…（实际文件在 docs/architecture/ 同目录），断链 | 00 §13 | MINOR |
| N5 | 14 §2.1「见 07 §F」——07 设计稿无 §F 节（§F 在 research/07-existing-assets-audit.md），跨文件引用歧义 | 14 L63 | MINOR |
| N6 | 06 篇「contracts.db* 待 owner 确认后 trash」——owner 22:36 已确认并 trash（TASK.yml L59 留痕，磁盘实测无残留），描述过时 | 06 L29 | MINOR |
| N7 | 03 §4 / 14 §4 lockfile OpenClaw 版本「2026.9.8 (fc23bc8)」——实测运行时 **2026.12.1 (6a27c35)**（`openclaw --version`），继承 v7.3 旧值未更新；14 §4 还标「实测版本」 | 03 L64 / 14 L122 | MINOR |
| N8 | 14 §2.1 表引言「路径/来源/版本/复制方式/重放步骤」但表无「版本」列（版本由 lockfile 承担） | 14 §2.1 | MINOR |
| N9 | 00 §3.4「§4.5 成熟度门禁」引用歧义——00 自身无 §4.5（§4 是横切关注点），实际指 08 §4.5（能力成熟度） | 00 L178/L217 | MINOR |
| N10 | 13 篇 L13 C-15 摘要列表无标题（REDLINES C-15 有「Node 运行时升级+重启恢复语义」标题） | 13 L13 | MINOR |
| N11 | discovery §6.6「pre-commit 13 步机器门禁」与新 15 门口径并存（历史经验句，上下文合理但口径双轨） | discovery L92 | MINOR（可接受，建议加注） |
| N12 | 03 §7「registry.yaml 的 path: 注释/清单登记」与 registry 实际机制（scope_exemptions 显式豁免 4 个 L1 组件）描述不精确 | 03 L118 | MINOR |

**无断链/重复计数类新缺陷**：10 篇 ADR 索引 41 行与磁盘 41 文件逐行一致（无断链）；202608-018 与 202609-018 同号不同年注记正确（磁盘实测两个文件均存在、编号集无真重复）；W2 对照表 12 篇中 11 篇有表（缺 03，N2）；tool-policy 设计稿内部统一为 L1（04 末行引用不重复登记），与 registry L2 现状差异已注明 W2 处理（无重复登记口径）。

## 7. 进 BUILD 前 owner 必决清单

| # | 悬置项 | 出处 | 类型 |
|---|---|---|---|
| **C-09/C-16 分级** | REDLINES 实测：C-09 物理位于 §2 A 级段（L104）；C-16 标题标「A 级：数据完整性」（L167）但物理位于 §3 B 段（L114 起）；v8 设计稿 13 篇把 C-09~C-16 全列 B 级、15 篇宪法只含 C-01~C-08。**owner 须裁决 C-09/C-16 最终分级**（S/A/B），并同步修订 REDLINES；裁决前设计不擅自降级（13 篇已注明） | 13 篇 L15 注记 / REDLINES | **裁决**（REVIEW-1 遗留，REVIEW-2 确认仍悬置） |
| OUTLINE §8 5 项 | 总纲 12 节 / 文档集拆分方案 / 中性层归属 L1 / 波次 W0–W6 / 16 红线分级（8 升宪法+8 留索引）——仍待 owner 确认 | OUTLINE §8 | **sign-off** |
| v8.0 自身 ADR | 08 §4.8「v8.0 自身即首个自适用样本：W6 正式落位 docs/architecture/ 前补 ADR + owner sign-off + 迁移指引」——落位前必补 | 08 §4.8 / research/07 §G.2.3 | **BUILD 前置**（W6） |
| B1/N1 | 00 §3.4 图 A06「7 专有组件」→ 改为 registry 生成口径或去掉数字（进入 BUILD 前顺手改） | 00 L195 | **修复确认** |
| B2/N2 | 03 篇补 W2 迁移对照表（源/必带内容/验收判据 三列） | 03 | **修复确认** |

## 8. 与 REVIEW-1 的结论差异说明

| 维度 | REVIEW-1（research/08） | REVIEW-2（本报告） |
|---|---|---|
| 总体裁决 | **不可进 BUILD**（4 BLOCKER） | **有条件可进 BUILD**（0 BLOCKER，B3 CLOSED / B1·B2·B4 PARTIAL 均为执行细节） |
| 判据 A | 1 PASS / 4 PARTIAL / 2 FAIL（A1/A6 FAIL） | 2 CLOSED / 5 PARTIAL / 0 FAIL |
| 判据 R | 3 PASS / 3 PARTIAL / 1 FAIL（R5 FAIL） | 3 CLOSED / 4 PARTIAL / 0 FAIL |
| BLOCKER 处置 | — | B1 清零（177/37/19·7·7/13 门禁正文全改，唯一残留 00 图「7 专有组件」）；B2 09/10 实质化 + 11 篇对照表（03 缺）；B3 全覆盖 + lockfile 扩展段；B4 决策闭环（§3.4 图注待补） |
| 核心差异原因 | 返工提交 a43c0416/a0a3b453 对 4 BLOCKER 逐一处置，且处置可被独立实测复核（数字/行数/文件数/命令存在性全部与磁盘一致） | 剩余问题全部为 MINOR 级执行细节（图注/对照表/路径/版本），不构成设计方向性缺陷 |
| 新发现 | — | 12 项 MINOR（N1–N12，见 §6），其中 N1/N2/N3 是返工引入的「半闭环」残留 |

---

## 附：审计过程记录（可复核性）

- 基线：`git rev-parse HEAD` = 776f14e2…；`git log --oneline -6` 确认 a43c0416/a0a3b453/776f14e2 三个返工提交
- 独立重数命令：`python3 -c "import yaml; …registry.yaml"`（116/63/16/37/106/8/2/0）、`ls -d L2-infra/components/*/ | wc -l`（30）、`ls -d L3-business/components/*/ | wc -l`（9 含 symlink）、`ls -d L4-proprietary/components/*/ | wc -l`（11）、`ls L2-infra/skills L3-business/skills L4-proprietary/skills | wc -l`（13/8/11）、`ls docs/architecture/adr | wc -l`（41）、`asset_gate.py main()` 逐门数（15）、`ls ~/.openclaw/skills`（26）/`plugin-skills`（19）/`agents`（8）/`plugins`（2）、`ls ~/Library/LaunchAgents/*.plist`（37 全，本系统 28）、`python3 -c "…scheduler-guard/manifest.yaml entries"`（26）、`comm -23` plist↔manifest（未登记 3）、`wc -l DESIGN-00`（404）、`openclaw --version`（2026.12.1）
- 交叉引用：`grep -n "emit" capability_registry.py`（0 命中 = 生成器待建）、`diff` 10 篇 ADR 表 vs 磁盘（0 差异）、07 §2 家族 11 文件逐一存在性检查
- 本审计只写本文件；`git status --porcelain` 前后对比无新增（并行会话在途改动非本审计产生）

<!-- audit: v8.0 design review-2 · independent context · 2027-01-01 -->
