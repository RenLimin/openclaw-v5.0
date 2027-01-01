# 08 · v8.0 设计稿 REVIEW 报告（独立上下文）

> 审计时间：2027-01-01 22:4x (Asia/Shanghai) · 基线 commit：`7f9237ec8ed1e47ef6f9b70fb1a54fc2c65c1825`（docs(arch): 进入 REVIEW 阶段）
> 判据：discovery §6(7) + OUTLINE §0.1(R1–R7) + 额外 8 项
> 审计者：独立上下文 REVIEW 子代理（只读；唯一写 = 本文件）
> 口径：所有计数/路径均为 2027-01-01 22:4x 实测（registry.yaml 116 entry；磁盘 L2 30 / L3 9 / L4 11；ADR 41 文件；skills L2 13+L3 8+L4 11=32）

---

## 一、结论摘要

| 判据 | PASS | PARTIAL | FAIL |
|---|---|---|---|
| 判据 A（discovery §6，7 条） | 1 | 4 | 2 |
| 判据 B（OUTLINE §0.1，R1–R7） | 3 | 3 | 1 |
| 额外审计（8 项） | — | — | 见第四节 |

- **BLOCKER 数量：4**（B1 数字一致性崩溃 / B2 W1 骨架篇实质空壳 / B3 可移植性覆盖盲区 / B4 总纲 ≤500 行与「生成视图」自相矛盾）
- **总体结论：不可进入 BUILD**。方向正确（薄总纲 + 文档集 + 中性投影 + 继承红线），但存在 4 个 BLOCKER 级缺陷：① 数字/口径在稿内自相矛盾且与磁盘实测不符（继承率 ≥80% 无法复核）；② 6 篇 W1 骨架篇为零内容指针，当前设计未完成；③ 可移植性设计（14 篇）对全局 state 树/26 全局 skills/19 plugin-skills/plugins 覆盖不全，与「完整复制」目标冲突；④ 总纲「≤500 行」与「§2 一页 Mermaid canvas + §6 生成视图」在 ≤500 行内不可兼得，验收标准 2/6 自相矛盾。

---

## 二、判据 A 逐条（discovery §6）

### A1 可测场景（ATAM 六要素）≥3 条写入总纲 —— **FAIL**

- 证据：grep 全部 17 篇 v8 稿（`grep -rn "ATAM" tasks/in-progress/task-20270101-001/*.md`）仅 discovery.md §6.1/§5 提到「ATAM 六要素」与 1 条示例场景（≤120min 复制 + 探针全绿）；OUTLINE 与 00/14 全稿**未写入任何一条 ATAM 六要素完整场景**（六要素 = 来源/刺激/环境/工件/响应/响应度量；现只有「空 macOS ≤120min 复制 + 探针全绿」一条，且无六要素展开）。
- 缺口：至少需 3 条结构化场景（复制、结构可见、漂移守卫、凭据重放、restore drill 各一条），每条按六要素写清，并落在总纲/14 篇；14 §1 的 P1–P6 是目标陈述不是 ATAM 场景。
- 严重度：MAJOR（验收 7 条第 1 条直接不达标）。

### A2 结构视图：总纲一页全景（registry 生成，不手画）；任一组件 ≤3 次点击可达 —— **PARTIAL**

- 证据：00 §2 确有一页 Mermaid 全景（00 §2，flowchart TB + 四层 + 横切 + 外部依赖 + 复制边界）；00 §3.4 有层↔文档↔资产归属 Mermaid；00 §6 有「资产与规则索引」生成命令表（`capability_registry.py --list/--validate/--coverage`）。
- 缺口：
  1. **图是手写的**——Mermaid 全景（00 §2）与归属图谱（00 §3.4）均为**手工维护**，无「由 registry 生成」的机器命令/脚本声明（00 §6 的生成命令只生成文本清单，不生成 Mermaid 图）。验收原文是「由 registry 生成（不手画）」，现稿**未满足**，且与「数字不手写」原则相悖（图里的 L2A「组件群 registry·KB·backup…」为手写枚举）。
  2. ≤3 次点击可达：总纲 → 文档集 13/15 篇 → ADR/组件，路径约 2–3 跳可成立（00 §13 导航表 + 07 §2 权威源表），此项基本可行；但组件→其 design/ADR 无自动索引（01-asset-inventory.md 为文本清单），依赖人工导航。
- 严重度：MAJOR（验收第 2 条部分达标，关键缺口 = 图非 registry 生成）。

### A3 应然态 manifest：机器可校验 system-manifest + 对账检查器 —— **PARTIAL**

- 证据：14 §3 定义 system-manifest（schema v1 + `generated_from: capability_registry.py` + components/credentials_slots/scheduling 三块）；14 §7 守卫表列出 `manifest_reconcile`（日级）与 `adr_census`/`machine_feature_scan`/`architecture_link_check` 等；14 §4 定义 system-lock.yaml。
- 缺口：
  1. `capability_registry.py` 现无 `--emit-manifest` 实现（grep `emit-manifest|emit_manifest` 无命中）——生成器待建，manifest 仅为设计样例（14 §3 的 YAML 是示例不是生成物）。
  2. 检查器 `manifest_reconcile` 待建（14 §7 表未标状态，08 §5 未列）；scheduler-guard 现只对账 26 manifest 条目（实测 manifest.yaml entries=26），14 §3 样例写 `guard: scheduler-guard` 但未覆盖未登记 3 plist（ledger-view/bdms.server/gateway 豁免——07 §F）。
  3. registry 现无 `maturity` 字段（实测 116 entry 全 None），08 §4.5 的 maturity 是**待建**字段，与 14 §3 manifest 样例「maturity: L3」冲突（现网无此字段）。
- 严重度：MAJOR（设计方向对，但生成器/字段/对账均待建，属「设计未闭环」非「设计错误」）。

### A4 复制 runbook + checklist；首次 fresh-machine 演练 30 天内 —— **PARTIAL**

- 证据：14 §5 有 10 步 runbook（S0–S10 含 120min 验收）+ §9 季度 restore drill + 验收标准 P1–P6。
- 缺口：
  1. **无逐字 checklist**（14 §5 只有步骤标题 + mermaid 图；「每步留证据 + 任一步失败即停」是原则不是逐字命令）。
  2. **无 30 天内演练承诺**——14 §9 只写「每季度一次（Q1 2027 首次）」，未落实 discovery §6.4「首次 fresh-machine 演练在 30 天内完成」；OUTLINE 波次 W5 写「首次 fresh-machine 盲跑」但未给日期上限。
  3. 步骤依赖「state 恢复（openclaw backup restore）」，但两树模型（14 §2）未定义备份包格式/校验（依赖官方原语，未给具体命令）。
- 严重度：MAJOR（runbook 骨架在，逐字 checklist + 30 天演练承诺缺失）。

### A5 凭据边界：credentials-manifest 只记槽位与重放指引；复制包零凭据；secret-scan 生效 —— **PASS**

- 证据：14 §6 凭据槽位表 4 项（TAVILY/DEEPSEEK/LONGCAT/CODING_PLAN，只记槽位 + 重放命令，零值）；「Never：凭据写进 git/复制包/markdown/记忆」；14 §2 决策「凭据不进复制包，只进槽位清单」；secret_scan.py 实测在跑（pre-commit step 0 真实存在，.git/hooks/pre-commit 第 22 行起）；C-02/C-04 宪法（15 篇 §1）与 INCIDENT-REDLINES v1.0 一致。
- 注意：槽位清单 4 项是否穷尽全部凭据（keychain/secret store 条目数未对账），但边界原则与门禁本身符合验收第 5 条。判定 PASS（边界设计达标；槽位穷尽性留 W2 对账）。

### A6 文档集形态：总纲 ≤500 行薄文档 + 文档集分治；v7.3 内容按波次归位；机器守卫 ≥5 个挂 pre-commit —— **FAIL**

- 证据：
  1. 总纲 00 实测 **383 行**（wc -l DESIGN-00 = 383，PASS ≤500）；但 OUTLINE §1.1 说「总纲 ≤500 行」，而 00 §2 一页 Mermaid + §3.4 归属图 + §6 生成视图 + §13 导航在 383 行内实现——**若 W2 把 v7.3 §3 全部细节下沉后 00 会超行**；更关键：验收要求「≤500 行薄文档 + 一页 registry 生成全景」——00 的 §2 图是手写、§6 是命令表不是生成物，两个验收子项在 ≤500 行内不可兼得（生成视图需要工具链支持，现无）。
  2. v7.3 内容按波次归位：W0–W6 波次表在（OUTLINE §6），但 6 篇 W1 骨架篇（01/02/09/10/11/12/13）只有「内容摘要 + 迁移说明」指针，**无任何 v7.3 对应章节的实际内容**（见额外审计 #2）——「按波次归位」只是计划，当前 13 篇中 6 篇是空壳。
  3. 机器守卫 ≥5 挂 pre-commit：08 §5 门禁映射表 9 项全部「待建」，继承的 step 0–13 在跑；**当前无任何 v8 新增守卫挂上 pre-commit**（asset_gate 实测 15 门：0–13 + Release Gate + UI Convention，全部为既有门禁；v8 新增 6 个守卫全部待建）。验收「≥5 个挂 pre-commit」在 BUILD 前不可达成。
- 严重度：BLOCKER（验收第 6 条 3 个子项中 2 个未满足，且总纲行数与生成视图存在结构矛盾）。

### A7 架构文档本身：不破坏 FDE/ADR/分层契约既有规则；sign-off 流程照走 —— **PARTIAL**

- 证据：00 §10 变更规则 + 08 §4.8 架构家族自适用（L3 变更 = owner sign-off + ADR + 迁移指引；v8.0 自身 W6 落位前补 ADR）——设计稿自身承认「v8.0 自身是一次 L3 变更，尚未配 ADR」（08 §4.8 + research/07 §G.2.3）；08 §4.8 机器门禁 `architecture_change_gate.py` 待建。
- 缺口：本设计稿（16 篇 v8 文档）尚未有 ADR 编号/owner sign-off（W6 才补）；REVIEW 本身在跑（本报告），符合流程但**尚未 sign-off**。设计**承诺**不破坏既有规则（00 §1 原则表继承 + 15 篇宪法），但「架构基线 sign-off」未发生，且 `architecture_change_gate.py`（step 16）待建——机器强制缺失。
- 严重度：MAJOR（流程方向正确，但 sign-off 未发生 + 新门禁待建；这是 FDE 预期状态，属「进行中」而非「缺陷」，但须在 BUILD 前闭环）。

---

## 三、判据 B 逐条（OUTLINE §0.1 R1–R7）

### R1 可移植（≤120min/探针全绿/restore drill 每季）—— **PARTIAL**

- 证据：14 §1 量化红线 ≤120min + 100% 绿；14 §9 每季 drill；OUTLINE R1 行一致。
- 缺口：120min 目标无基线实测（fresh-machine 从未演练，30 天承诺缺失，见 A4）；探针清单（health.py × N）未定义 N 与探针集合（14 §5 S7 写「health.py × N」无具体清单）；「任意时刻可发起复制」P1 与「档位 A 人工执行」矛盾（人工 runbook 无法保证任意时刻无停机，未声明停机窗口）。
- 严重度：MAJOR。

### R2 结构可见（≤500 行/≤3 跳/图与 registry 一致）—— **PARTIAL**

- 证据：00 383 行（≤500 ✅）；≤3 跳可达 ✅（00 §13 + 07 §2）；**图与 registry 一致 ❌**（00 §2/§3.4 Mermaid 手绘，无 registry 生成命令，见 A2）。
- 严重度：MAJOR（2/3 达标，第 3 项未满足）。

### R3 先总纲后细化 —— **PASS**

- 证据：OUTLINE（总纲）先行（§2 骨架 12 节 + §1.2 14 篇拆分表 + §6 波次）；16 篇文档集与总纲 00 均已起草且 00 标注「本文是 v7.3 的结构优化版，v7.3 保留为历史基线只读」；「总纲先行评审 → 逐级细化；不跳级」写入 OUTLINE §0.1 R3；W1 骨架 = 先总纲后细化流程的直接体现（骨架先行）。
- 缺口：无（流程性要求满足；质量缺陷见额外审计）。

### R4 全量调研（2 轮 6 路 87 查询）—— **PASS**

- 证据：discovery §附录 A/B：6 路子代理 87 次查询（第一轮 61 + 第二轮 26）、60+ 官方页、40+ GitHub 仓库；research/01–05 五份调研文件在磁盘实测存在（05-cross-runtime 55KB / 06-experience-retrospective 9KB / 07-existing-assets-audit 10KB）；TASK.yml g1 done。
- 缺口：87 查询计数无法独立复核（research 文件无查询日志），但调研产物规模与内容（跨系统适配、方法论、官方原语）与 claim 相符。判定 PASS（来源充分）。

### R5 重构非重写（41 ADR/registry 全量/skill/16 红线/13 门禁零废弃，继承率≥80%）—— **FAIL**

- 证据：
  1. **继承率无法复核**：OUTLINE §1.2 自评「14 篇文档集中 12 篇继承 + 2 篇新增 → ≥80%」——但 6 篇 W1 骨架（01/02/09/10/11/12/13）是零内容指针，所谓「继承」未发生（内容在 W2 才拆入）；继承率只能按「文件数」算，不能按「内容」算。抽查 3 篇（见额外审计 #1）：03 继承 v7.3 §3.2 基本完整但砍掉「L0 双子层/§5.1-5.3 可控/不可控/扩展点明细 + 工具策略三态表 + 错误信封字段表 + 各组件四件套清单」；04 继承 §3.3 但丢「组件四件套清单/L2 技能体系 13 技能表/§3.3 职责边界表/配置安全保护五步流程」；00 继承 v7.3 §9.1.1 运行时服务管理（v7.3 有「当前服务实测表 + 治理规则 3 条」）——00 §9 只有「强依赖：OpenClaw/Python3.14/git」3 行，**运行时服务管理整节消失**。
  2. **「13 门禁」口径过时**：asset_gate 实测 15 门（0–13 + Release Gate L0 + 前端规范静态门），OUTLINE R5 仍写「13 门禁」（见额外审计 #3 数字一致性）。
  3. **继承率 ≥80% 无测量方法**：稿未定义继承率如何测量（按行？按章？按资产？），无法机器验证。
- 严重度：BLOCKER（继承率 claim 无证据支撑，且 6 篇骨架零内容）。

### R6 经验整合（16 红线 + 6 根因全部映射为机制）—— **PARTIAL**

- 证据：OUTLINE §5 经验映射表（6 根因 → 机制 → 落点）；15 篇宪法（S 级 4 + A 级 4 升格）；13 篇（B 级 8 索引）；08 §4.4/4.5/4.6/4.7/4.8 五条经验硬规则；07 §1 自守护组件挂接。16 红线分级与 INCIDENT-REDLINES v1.0 实测一致（S=C-01~04 / A=C-05~08 / B=C-09~16，其中 C-16 在 v1.0 标注「A 级：数据完整性」但 13 篇把 C-16 归 B 级 —— 见矛盾 #7）。
- 缺口：C-16 分级冲突（REDLINES 标题「C-16 隔离测试防误触红线（A 级：数据完整性）」vs 13 篇「B 级：C-16 隔离测试」vs 15 篇「A 级 C-05~C-08 升格」——A 级 = C-05~C-08，C-16 在 REDLINES 是 A 级但在 13/15 篇被划为 B 级）；「16 红线全部映射」成立但 C-16 归属矛盾需消解。
- 严重度：MAJOR（映射基本齐全，C-16 分级矛盾一处）。

### R7 跨系统一致（≥3 系统入口 + 规则单点定义）—— **PASS**

- 证据：03 §8.2 六系统入口映射表（OpenClaw/Claude/Codex/Gemini/WorkBuddy/Cursor/OpenAI）≥3 ✅；03 §8.3 硬约束「规则单点定义、最小补丁、幂等生成」；00 §5.1 三层可移植结构（①总纲 ②中性投影 ③复制编排）；OUTLINE §3 中性投影层设计（AGENTS.md 只投影不复制）；research/05 跨系统适配调研支撑（WorkBuddy 四层模型核查）。
- 缺口：生成器 sync-adapters.py 待建（03 §8.1 只有输入输出图，无接口/参数/输出格式定义）；「≥3 系统入口」是生成器目标，当前无生成物。规则单点定义原则成立（架构 SSOT + AGENTS.md 投影）。判定 PASS（设计原则达标，生成器待建属 BUILD 范围）。

---

## 四、额外审计 8 项

### #1 继承率真伪（抽查 3 篇对照 v7.3）—— **严重度：高**

抽查 03（L1）/04（L2）/00（总纲）对照 v7.3 正文（docs/architecture/00-system-architecture.md，1568 行）：

**03 继承 v7.3 §3.2（v7.3 L194–420）**：
- ✅ 继承：10 项契约表、适配层目录树、OpenClaw 映射表（10 行）、特有概念表（6 项）、编码规范、能力盘点、自建组件 5 个。
- ❌ 丢/变薄：① v7.3 §3.2.1 契约表有「说明」列（10 行每行含说明），03 §2 只剩接口签名（说明列删除）；② v7.3 §3.2.2 适配层注释「base（Runtime/MEMORY/Channel/Sandbox/Credential 接口）」被 03 改为「base（Runtime/Memory/Channel/Sandbox/Credential）」；③ v7.3 §3.2.6 组件状态（✅ 已实现）在 03 §7 表无状态列；④ v7.3 §3.2.3 含「OpenClaw 版本 2026.9.8 (fc23bc8)（适配层需同步更新）」——03 §4 保留版本但去掉「适配层需同步更新」提醒；⑤ 03 新增 §8 adapters（实质内容，好）。

**04 继承 v7.3 §3.3（v7.3 L420–899）**：
- ✅ 继承：层契约、组件域分组（30 目录实测与 04 §2 表一致）。
- ❌ 丢/变薄：① **组件四件套清单（ADR/DESIGN/实现/验证方式）整表消失**（v7.3 有 11 个组件四件套 + 13 个详细组件条目，每条目含功能/ADR/状态——04 §2 只剩域名分组一行）；② **L2 技能体系表（13 技能 + 4 治理技能 + 设计文档指针）消失**；③ §3.3「已建设组件清单（1–13 详细）」全部消失；④ 职责边界表（model-scheduling vs session-isolation vs context-management）消失；⑤ 配置安全保护（五步流程 + config_safe_write.sh）消失；⑥ 预留位（知识库自建系统 0/7）在 04 无对应行（00 §8 有）。

**00 继承 v7.3 §9.1.1 运行时服务管理**：
- ❌ **整节消失**：v7.3 §9.1.1（L1379–1413）有「运行时服务管理——当前服务实测表 + 治理规则 3 条（新增服务必须登记/清理 workspace 同步停用/监听默认 127.0.0.1）」，00 §9 只剩 3 行强依赖（OpenClaw/Python3.14/git）+ 选型边界，**「服务管理治理规则」无继承**。

结论：继承率按「文件数」可算 ≥80%，按「内容」远未达标（03 丢 5 处 / 04 丢 6 处 / 00 丢 1 整节）；且 W2 承诺拆入但当前无内容 —— **继承率 ≥80% 为未兑现 claim**。

### #2 W1 骨架篇是否空壳 —— **严重度：高**

- 01（24 行）/02（25 行）/09（25 行）/10（24 行）/11（24 行）/12（25 行）/13（26 行）——全部为「定位 + 内容摘要（4–8 行 bullet）+ 迁移说明（3 行）」三件套，**零实质设计内容**。其中 13 篇的摘要还有一处与 REDLINES 冲突（C-16 分级，见 #7）。
- 特别指出：**09 演进路线是 v8.0 新增阶段五的核心篇**，但只有 5 行摘要，未承载「修正过时计数」的实际内容（v7.3 §6.1 的「28 份 ADR/13 个组件」过时计数在 09 稿中无修正结果）；**10 决策记录**是 41 ADR 索引篇，摘要只 3 行（41 篇数字对，但索引表本体在 W2 才拆入——当前读者无法从 10 篇看到任何 ADR 列表）。
- 影响：这 6 篇当前是「占位符」。若按现稿进 BUILD，W2 拆入是**内容迁移**（把 v7.3 章节全文复制+拆分），非「细化已有设计」——骨架篇没承载设计。设计未完成。
- 判定：**6/15 篇（40%）为设计空壳**，R5/判据 A6 受影响。

### #3 数字一致性（硬编码计数 vs 磁盘实测）—— **严重度：高（BLOCKER）**

| 稿中数字 | 出处 | 实测 | 结论 |
|---|---|---|---|
| registry 177 entry | discovery §3.1 / §G2（22:37 前稿），OUTLINE 无 | **116**（L2 63/L3 16/L4 37，registry.yaml 实测） | ❌ discovery.md 仍残留 177（L32/L39） |
| 仓内 skills 37 | OUTLINE L68/L90/L143；14 L113/L187；03 L131 | **32**（L2 13 + L3 8 + L4 11，磁盘实测） | ❌ 3 篇共 5 处仍写 37 |
| 「13 门禁」 | OUTLINE R5 | asset_gate 实测 15 门（0–13 + Release Gate + UI 规范门） | ❌ 过时 |
| L2/L3/L4 组件目录 19/7/7 | CONTEXT.md L17 | **30/9/11** | ❌ CONTEXT.md 残留 |
| 177/19/37/32 | — | 177/19/37 为过时；32 = 实测 | — |
| 106 stable / 8 dep / 2 draft | 00 §1.2 | 实测一致 ✅ | ✅ |
| 41 ADR / 40 编号 | 00 §7 / 10 篇 | 41 文件 / 40 编号（023 双份）✅ | ✅ |
| 28 plist / 26 manifest | 00 §6 调度行 / 07 §F | 37 plist 在 ~/Library/LaunchAgents（含第三方），本系统 28；manifest 26 | ✅（口径：本系统 28 vs manifest 26，未登记 3 个：ledger-view/bdms.server/gateway 豁免——07 §F 已记） |
| 5 个补登组件 | 04/06/07 | registry 实测全 FOUND（context-guardian/gateway-safety/memory-promotion-gate/wecom-ax-collector/customer-project-register） | ✅ |
| `credentials_slots: 4` | 14 §4 | 槽位表 4 项（14 §6） | ✅（但穷尽性未对账） |

- 核心：**discovery.md（已 owner 签字的入口文档）仍含 177/19/37 过时数字**；OUTLINE/03/14 的「37 skill」与实测 32 冲突 5 处。v8 稿声称「数字不手写」但自身到处手写。
- 判定：**BLOCKER**（数字一致性是 REVIEW 判据明确点名的核查项，现稿多处未纠偏）。

### #4 规则家族是否真挂齐 —— **严重度：低（基本达标，1 处遗漏）**

- 07 §2 权威源表实测齐：conventions/6 篇（version-management/commit-and-config/delivery-acceptance/dev-standards/github-collaboration/multi-session-build）全部列出 + BUILD-RULES-v2.0 + AI-capability + RUN-RULES + RULES-MAP + REDLINES ✅（L36–45）。
- 00 §13 导航表尾注「外部权威源不复制…见 07 §2」✅。
- 遗漏：00 §0 元信息「配套文档」行只列 `../knowledge-base/README.md · ../conventions/dev-standards.md · INCIDENT-REDLINES-index-v1.0.md` 3 项——与 07 §2 的 11 项家族不一致（口径不齐，但 00 §13 已兜底）。AI-capability-engineering 在 07 有、00 无指针（00 只引 dev-standards）。**均为指针不复制正文**（符合规则单点原则）✅。
- 判定：达标（1 处配套文档行口径不齐，MINOR）。

### #5 5 个补登组件真实出现且描述准确 —— **严重度：低（达标，1 处描述存疑）**

- 04 §2 粗体补登 4 个（context-guardian/gateway-safety/memory-promotion-gate/wecom-ax-collector）+ 06 §2 补登 customer-project-register；07 §1 挂接 4 个（memory-promotion-gate/context-guardian/gateway-safety/wecom-ax-collector）。
- 描述核对：
  - wecom-ax-collector：「企微 AX 只读采集，宪法 C-01 机器实现」——与 REDLINES C-01 门禁（`wecom-ax-collector/tests/test_02_readonly_guard.py`）一致 ✅。
  - memory-promotion-gate：「记忆晋升门」——与 BUILD-RULES 门禁表（promote.py high-risk 拦截/幂等去重）一致 ✅。
  - customer-project-register：「客户项目登记，有完整 PRD/SPEC/REVIEW/ACCEPTANCE」——磁盘实测 `docs/architecture/{PRD,SPEC,REVIEW,ACCEPTANCE}-customer-project-register-v1.0.md` 存在 ✅。
  - 存疑：04 §2 把 tool-policy 同时列入「L2 组件全景（资产/注册治理域）」并在末行注明「亦在 L1_runtime/components」——**tool-policy 是 L1 组件（实测 L1_runtime/components/tool-policy 存在，且 registry 无 L1 层 entry），04 把它列入 L2 表会与 03 §7（L1 自建组件表含 tool-policy）双记**。属同一资产两处登记（违背 00 §3.4 铁律 1「一个资产只归一层一目录」），需消解。
- 判定：5 个补登 ✅，但 tool-policy 双登记为 MAJOR 级一致性缺陷。

### #6 机器守卫可建性（08 §5 待建守卫）—— **严重度：中**

| 守卫 | 输入/输出/判据定义 | 可建性 |
|---|---|---|
| `asset_prerequisite_check.py`（step14） | 08 §4.1：扫 discovery.md 三查章节 + ≥3 资产引用 | 有输入（discovery.md）输出（pass/fail）判据（≥3 引用）→ **可建** ✅ |
| `version_bump_check.py`（step15） | 08 §4.2：组件代码/文档变更但 version 未升 → 阻断 | 有判据，但**未定义「组件代码/文档变更」的触发面**（哪些路径算组件？frontmatter version 字段格式？）→ 半可建 ⚠️ |
| `rule_conflict_check.py` | 08 §4.7：conflict/drift/dangling 三类 | 有输出三类 + 触发（pre-commit 规则文件变更时 + 月度）→ **可建** ✅（但「规则登记表（registry 旁）」落点未定——08 只说「登记进规则登记表（registry 旁）」无具体文件路径） |
| `architecture_change_gate.py`（step16） | 08 §4.8：家族清单 + ADR id + sign-off 标记 | **可建** ✅（家族清单已列 6 类） |
| `kb_index attempts/` | 08 §4.4.1：schema 加 capability 归并键 | 可建 ✅（kb_index.py 已有 --validate 基础） |
| `page_actions.py`（04 §4.6 目标） | 08 §4.6：DSL + 选择器策略 + E2E 套件 | **待细化**——「page_actions DSL」无语法/语义/示例定义；选择器优先级（role/text/data-testid）有原则无实现细节 ⚠️ |
| `manifest_reconcile`（14 §7） | registry↔manifest↔磁盘三向 | 可建 ✅（三源已定义） |
| `sync-adapters.py`（03 §8.1） | 输入 3 + 输出 6 已定义，但**无 CLI 接口/参数/幂等判据（diff 校验的具体比较基准）** | 半可建 ⚠️ |
| `architecture_link_check`（14 §7） | 断链检测 | 可建 ✅（通用） |
| `machine_feature_scan`（14 §7） | 绝对路径/主机名/用户名扫描 | 可建 ✅ |
| `adr_census`（14 §7） | ADR 跨目录普查 | **已存在**（pre-commit 3b `kb_index.py --adr-audit` 实测在跑）——14 §7 把它当新守卫列出，未标注「已有」→ 重复列 ⚠️ |

- 判定：6 个核心守卫（prereq/conflict/arch_gate/kb_attempts/reconcile/link/feature_scan）定义到可实现；2 个（version_bump 触发面 / sync-adapters CLI）半可建；1 个重复（adr_census 已存在）；page_actions 需细化。总体**不是空泛口号，但 3 项需补细节**。

### #7 自相矛盾 —— **严重度：中（4 处）**

1. **C-16 分级冲突**：REDLINES v1.0 C-16 标题「（A 级：数据完整性）」（L167）；13 篇摘要「B 级：…C-16 隔离测试」（L13）；15 篇「A 级 C-05~C-08 升格」（C-16 不在其中）。三处口径不一。→ 需定 C-16 到底 S/A/B 哪级（REDLINES 正文为 A，13/15 篇划 B）。
2. **03 禁 symlink vs 05 记 finance_engine symlink**：03 §8.3「禁 symlink」+ 14 两树模型（Windows 检出断链）vs 05 §2「现存 symlink（不可删）…迁移期 W3 改 import」——**不是真矛盾**（05 已显式声明冲突 + 处置 = W3），但 W1 骨架 05 已有实质内容而 W3 处置在波次表中无对应交付物（OUTLINE §6 W3 = 中性层三件，未列「finance_engine symlink 改造」）→ **处置项悬空**。另：03 §8.2 Claude Code 行「无（import 优先于 symlink）」与 05 symlink 无直接关系，但全稿对「禁 symlink」原则与现存 symlink 并存无统一处置清单。
3. **14 篇口径 vs 00 计数口径**：14 §4 lockfile `skills: 37` vs 实测 32（见 #3）；14 §3 manifest 样例 `maturity: L3` vs registry 无 maturity 字段；14 §7 `adr_census` 重复列（已存在）。
4. **00 §4 引用错误**：00 §4 规则冲突治理行「见 08 §4.6」——rule_conflict 实际在 **08 §4.7**（08 自身在 L4 正确自指 §4.7；00 L235 错指 §4.6）。交叉引用断链。
5. **03 §3 适配层目录 vs 03 §4**：03 §3 目录树 `adapters/openclaw/openclaw/{adapter.py,...}`（双 openclaw 嵌套，继承 v7.3）与 03 §4 表格 OK，一致 ✅。

### #8 可移植性真缺口（14 篇两树模型覆盖度）—— **严重度：高（BLOCKER）**

14 §2 两树模型定义：
- workspace 树：docs/L0-L4/tasks/prompts + .git —— ✅ 覆盖
- state 树（~/.openclaw）：openclaw.json / secrets/ / agents/ · skills/ · plugins/ / *.db / LaunchAgents —— ✅ 列出

**未覆盖/未定义**：
1. **全局 skills 26 个（实测 ~/.openclaw/skills，含 arkcli-* 第三方 + product-kb 自建）**：14 §8 只提「.agents/skills/ 37 中性技能」（仓内 32 的过时数），全局 skills 树**未纳入复制编排**（复制后新机无 arkcli-* 技能）。
2. **plugin-skills 19 个（实测 ~/.openclaw/plugin-skills，wecomcli-*/tavily/browser-automation/canvas）**：未提及。插件自带技能不随 workspace 复制。
3. **plugins 目录（实测 ~/.openclaw/plugins：feedback-guard / model-scheduling 等）**：14 §2 S3 列「plugins/」但无清单/版本/来源定义（lockfile 无 plugins 段）。
4. **26 全局 skills + 19 plugin-skills + 8 全局 agents（实测 ~/.openclaw/agents）**：agents 目录未在 14 §2 列出（14 只列 agents/·skills/·plugins/ 三行，agents 内容未定义）。
5. **28 调度项（实测本系统 28 plist）**：14 §2 S5 列 LaunchAgents/ 但无「哪些是本系统、哪些第三方」区分；14 §3 scheduling 段样例只 1 条；07 §F 已指出未登记 3 个（ledger-view/bdms.server/gateway）——14 §7 scheduler-guard 守卫未覆盖此 3 项（07 §F 的「W4 守卫复核」无对应波次交付物）。
6. **schemas 版本契约 / MCP / 模型路由配置 / openclaw.json 全量**：14 §4 lockfile 只有 runtime/architecture/adr_set/components/skills/credentials_slots 6 段——无「plugins/mcp/模型路由/plist 指纹」段。
7. **记忆/会话历史**：discovery §7 显式排除（保持脱管）✅ 一致，无矛盾。

- 结论：两树模型**只覆盖了骨架**，对全局 state 树的实际内容（26 skills/19 plugin-skills/plugins/agents/28 plist 明细）无清单、无版本、无来源、无重放步骤——与「P3 完整复制」目标直接冲突。**BLOCKER**。

---

## 五、按严重度排序的整改清单

### BLOCKER（4）

| # | 问题 | 文件 | 改法 |
|---|---|---|---|
| B1 | 数字一致性崩溃：177/37/13 门禁/19·7·7 残留 + 「数字不手写」自违 | discovery.md L32/L39（177）；CONTEXT.md L17（177/19/7/7）；OUTLINE L68/L90/L143（37）；03 L131（37）；14 L113/L187（37） | 全部改为 registry 生成口径或删除硬编码；OUTLINE R5「13 门禁」改「asset_gate 现行门集合（15 门）或改为『以 asset_gate 为准』」；discovery.md 是 owner 已签字入口文档——在 W2 前由主会话做一次「计数纠偏修订」并标注修订日期（或 owner 追认） |
| B2 | 6 篇 W1 骨架（01/02/09/10/11/12/13）零内容 | 01/02/09/10/11/12/13 各 24–26 行 | BUILD 前至少完成：09 演进路线实际内容（修正过时计数 28 ADR/13 组件→实测 41/116）；10 决策记录 41 ADR 索引表；13 的 C-16 分级修正。其余篇（01/02/11/12）可接受「W2 拆入」但须在 OUTLINE §6 波次表中给每篇拆入的验收判据（行数/章节对照） |
| B3 | 可移植性覆盖盲区（全局 state 树 26 skills/19 plugin-skills/plugins/agents/28 plist 明细） | 14 §2/§3/§4 | 14 篇增加「state 树逐项清单」：每项给路径/来源/版本/复制方式（官方原语 or 人工）/重放步骤；lockfile 增加 plugins/mcp/模型路由/plist 指纹段；未登记 3 plist 给处置（豁免 or 登记） |
| B4 | 总纲 ≤500 行与「registry 生成一页全景」结构矛盾 | 00 §2 + A2 | 二选一：① 承诺生成工具（如 `capability_registry.py --emit-architecture-view` 输出 Mermaid，W4 交付）并把 00 §2 图改为生成物引用；② 若 ≤500 行是硬限，则全景图移出总纲（放 01 篇），00 只留导航。二选一必须在 DESIGN 阶段定，不能留到 BUILD 让两验收条款互相打架 |

### MAJOR（6）

| # | 问题 | 文件 | 改法 |
|---|---|---|---|
| M1 | A1/A4：ATAM 六要素场景未写入 + 30 天演练承诺缺失 | 00/14 | 补 3 条 ATAM 六要素场景（复制/漂移守卫/凭据重放）；14 §9 加「首次演练 ≤30 天（2027-01-31 前）」硬承诺 |
| M2 | 继承率 claim 无测量方法 + 抽查丢内容 12 处 | OUTLINE §1.2 / 03 / 04 / 00 | 定义继承率测量（按 W2 拆入后逐篇「章节覆盖率」清单）；03/04/00 对照 v7.3 补回：L2 四件套清单、L2 技能体系表、组件职责边界表、配置安全保护、运行时服务管理治理规则 3 条 |
| M3 | 00 §2/§3.4 图手写非 registry 生成 | 00 | 见 B4；至少在图注标注「生成命令 + 生成时间 + registry sha」 |
| M4 | tool-policy 双登记（L2 表 + L1 组件表） | 04 §2 | 04 删 tool-policy 行或标注「L1 组件，此处仅列引用」；与 03 §7 唯一归属 |
| M5 | 00 §4 引用错指（「见 08 §4.6」应为 §4.7） | 00 L235 | 改 §4.7 |
| M6 | 14 §7 adr_census 重复列（已存在 pre-commit 3b） | 14 §7 | 标注「已有（kb_index.py --adr-audit）」避免重复建设（违反 08 §4.5 重建禁令的自我样本） |

### MINOR（4）

| # | 问题 | 文件 | 改法 |
|---|---|---|---|
| m1 | C-16 分级三处不一 | REDLINES（A 级标题）vs 13 篇（B 级）vs 15 篇（A 级=C-05~08 不含 C-16） | 统一为 REDLINES 正文口径（A 级）或 13/15 篇改；需 owner 定 |
| m2 | 00 §0 配套文档行（3 项）与 07 §2 家族（11 项）口径不齐 | 00 L21 | 改为「见 07 §2 全表」引用 |
| m3 | finance_engine symlink 的 W3 处置悬空（波次表无对应交付物） | OUTLINE §6 W3 / 05 §2 | W3 增加「finance_engine symlink → import 适配改造 + 验证」交付项 |
| m4 | 14 §3 manifest 样例 `maturity: L3` 与现网 registry 无 maturity 字段冲突 | 14 §3 | 标注「maturity 字段 W4 与 registry 扩展同步引入」或改样例去掉 maturity |

---

## 六、作者自证偏差观察（主会话可能高估的成熟度）

1. **继承率 ≥80% 是「文件数继承」不是「内容继承」**——作者把「每篇文档标题上标注了继承来源」当作继承发生；实际 6 篇骨架零内容、抽查 3 篇丢 12 处实质内容。若按内容计，继承率远低于 80%。这是最可能被高估的一项。
2. **「数字不手写」原则被当作已执行**——作者在 22:24 后把 04/05/06/07 改为「registry 生成口径」，但漏掉 discovery.md（owner 签字文档）、CONTEXT.md、OUTLINE 的 37、03/14 的 37。设计稿「说一套、写一套」。
3. **「W1 骨架」被作者视为设计完成**——6 篇 24 行骨架被当作「设计已定、W2 只是搬运」；对 09 演进路线（含过时计数修正承诺）和 10 决策记录（41 ADR 索引）而言，骨架没有承载任何设计决策，读者无法据此评审。
4. **可移植性设计被高估为「完整」**——14 篇对 workspace 树覆盖好，但对 state 树只画了 5 类目录名，26 全局 skills/19 plugin-skills/plugins/agents/28 plist 明细全部缺清单；「P3 完整复制」验收标准与实际覆盖度差距大。
5. **「5 个补登组件」被高估为无争议完成**——补登本身正确（registry 实测 FOUND），但暴露了「架构正文 vs registry 脱节」的治理问题，且 04 把 tool-policy 双登记，说明「层归属唯一性」在作者自己的稿里也没做到（违背自己定的 00 §3.4 铁律 1）。
6. **「待建守卫定义清晰」被高估**——6 个核心守卫可建，但 version_bump 触发面、sync-adapters CLI、page_actions DSL 三个只有原则无细节；adr_census 重复列说明作者对「哪些门禁已存在」的盘点不彻底（与 07 §G 的「盘点盲区」同型）。

---

## 附：审计过程记录（可复核性）

- 所有计数命令：`python3 -c "import yaml; ...registry.yaml"`（116/106/8/2）、`ls L2-infra/components | wc -l`（30）、`ls L3-business/components | wc -l`（9，含 finance_engine symlink）、`ls L4-proprietary/components | wc -l`（11）、`ls docs/architecture/adr | wc -l`（41）、`ls L2/L3/L4-infra skills | wc -l`（13/8/11=32）、`ls ~/.openclaw/skills | wc -l`（26）、`ls ~/.openclaw/plugin-skills | wc -l`（19）、`ls ~/Library/LaunchAgents/*.plist | wc -l`（37 全部，本系统 28）、`grep -c script: scheduler-guard/manifest.yaml`（26）、`wc -l DESIGN-00`（383）、`wc -l 00-system-architecture.md`（1568）。
- v7.3 对照：`sed -n '138,200p'`（§2）、`194,420p`（§3.1-3.2）、`420,899p`（§3.3-3.5）、`899,916p`（§4）、`916,1024p`（§5）、`1330,1379p`（§8）、`1379,1465p`（§9-10）。
- 门禁实测：`.git/hooks/pre-commit`（0–12 + asset_gate 5–11 收口，共 13 段 + asset_gate 15 门）；`asset_gate.py` main() 15 门清单。
- 本审计只写本文件；`git status --porcelain` 前后对比无新增（只读操作）。

<!-- audit: v8.0 design review · independent context · 2027-01-01 -->
