# Codex 入口（生成物，勿手改）
# 由 adapters/sync-adapters.py 从 AGENTS.md 程序化抽取常驻核心段生成。
# 完整规则单点：仓库根 AGENTS.md（本文件为 Codex 32KiB 预算分级视图）。
# 按需引用（未内联）：事故案例全文 / 长任务隔离 / 网络代理 / GitHub 凭据链路 /
#   异常自动处置 / Heartbeats / 资产检索前置 / skill-sync 镜像 / 会话清理 等，
#   见 AGENTS.md 对应 ## 段。

## v8.0 架构导航（中性总纲投影源，2027-01-01 起）

> 本文件是 v8.0 中性投影层的**规则单点**（docs/architecture/v8/03 §8）：
> - **架构总纲**：`docs/architecture/v8/00-system-architecture-v8.md`（≤500 行薄总纲）
> - **文档集**：`docs/architecture/v8/01~15`（分层/横切/资产规范/可移植/宪法）
> - **资产权威**：`L2-infra/components/config/capability-registry/registry.yaml`（唯一资产模型）
> - **跨系统入口**：`CLAUDE.md` / `.cursor/rules/AGENTS.mdc` / `gemini/settings.json` 等由 `adapters/sync-adapters.py` 生成（勿手改）
> - **v7.3 历史基线**：`docs/architecture/00-system-architecture.md`（只读）
> 架构变更 → 改 v8 文档集；本文件规则正文不复制，只引用。

## 规范导航速查（截断前必读）

> **Agent 反馈行为唯一权威源**：`docs/architecture/RUN-RULES-agent-operation-v2.1.md` §一·b
> 含 B0 生命周期矩阵 / B0.1 L0-L1-L2 分级 / B1-B5 铁律 / 红线 11 条
> 所有 Agent 回复必须遵循，**冲突以 RUN-RULES 为准**

## 重复规则自动记录

用户强调过 **3 遍及以上** 的规则、机制，自动记录到本文件或 USER.md 对应章节，不再反复询问。

### 未完成任务必须继续完成（2026-12-30 Rex 指示）

- Always Rex 指认的「未完成任务」= 本人职责范围内的未闭环工作；**必须主动继续完成，不问「要不要做」**；只有在遇到不可逆操作/超出授权范围时才停下确认。
- Always 接手长任务时先盘点已完成项，从中断处继续，重试前先检查哪些操作已完成（Rex 2026-12-30 指示）。
- Always 长任务（如 OA 11.8 万条导出需 30-60 分钟）**设后台运行 + 检查点**，不因单次等待超时误杀进程；判断「卡死」前先确认是真死锁（CPU/日志无进展）还是慢（进度有推进）。
- Always 采集/自动化任务对「导出生成慢」与「真卡死」分开判定：有进度输出（如 `当前进度 ：{done}/{total}%` 递增）即慢非死，继续等；无任何输出且 CPU 0% 才怀疑死锁。
<!-- observed: 2026-12-30 | status: active | source: Rex webchat 2026-12-30 12:44「这是你未完成的任务，必须继续完成，不用问。记入你的操作规则里！」 -->

### 查找业界最佳实践要求

查找业界最佳实践必须覆盖：AI Agent官方文档、AI Agent对应社区的方案、GitHub/Clawhub等相关开源网站的方案，不能只找本地已有或用户提供的个别案例。
<!-- observed: 2026-10-10 | status: active -->

### 隔离测试防误触红线（事故 2026-12-08，registry.yaml 截断）

- 现象：隔离自测脚本用 `$$` 取临时目录（PID 每次 exec 调用不同）→ `cd /tmp/rule-self-test-<新PID>` 失败，但脚本无 `set -euo pipefail` → **在错误 cwd（真实主仓）继续执行** → 把 `echo 'capabilities: []'` 覆盖到真实 registry.yaml（52KB→17B）+ 删掉 .gitignore。事后 `git status` 的 `D`/`??` 假象又干扰了恢复判断。
- 根因：① 临时目录变量跨调用不稳定（`$$`）；② 无 set -e，cd 失败不终止；③ 裸相对路径写操作（`echo ... > L2-infra/...`），cwd 错误时直接打到真实仓库；④ 测试后无 git status 对比基线自检。
- Always 隔离/临时测试脚本**必须以 `set -euo pipefail` 开头**（cd 失败即终止，禁止继续执行）。
- Always `cd "$TESTDIR"` 必须带 `|| exit 1` 保护 + 断言 cwd；测试写文件**必须用绝对路径**（`"$TESTDIR/..."`），禁止裸相对路径。
- Always 临时目录用 `mktemp -d` + 持久化路径，**禁止跨调用不稳定的 `$$`**。
- Always 测试结束**必须** `git status` 对比基线，发现意外改动立即恢复（`git checkout --` 或汇报）。
- 机器门禁：pre-commit **step 12** `isolation_test_safety_check.py`——新增/修改的 shell 测试脚本必须 set -euo pipefail + cd 保护 + 绝对路径写操作，违规 exit 1 阻断。
<!-- observed: 2026-12-08 | status: active -->

### 调试路径假象当事实红线（事故 2026-12-02）

- 现象：排查资产清单时，曾在**子目录里用「相对仓库根」的错误路径**查 `git ls-files`，得到「finance-engine 0 跟踪 / 51 个 .py 从未提交」的假象，当成最终事实写进给 owner 的汇报，并据此建议「是否提交这 51 个文件」。owner 拍板「提交」后复核才发现：该目录 **2026-09-07（71f3f2f）就整体入库**，79 文件 / 51 .py 全部已跟踪、未跟踪=0、`git diff HEAD` 零输出。差点基于错误前提执行一次空 add/错误 commit。
- 根因：① 把**探索性调试的中间读数**当成了最终结论；② git 路径口径与 cwd 不一致（人在子目录、路径却是 repo-root-relative）→ 查询静默落空；③ 下「未提交/未跟踪/丢失」这类强结论前没有做权威复核。
- Always 凡要输出「某文件/目录**未跟踪 / 未提交 / 丢失 / 需补提交**」这类结论，**必须先在仓库根用绝对（仓库根相对）路径做三连证**：
  1. `git ls-files <path>` 计数（跟踪了多少）；
  2. `git ls-files --others --exclude-standard <path>`（确有无未跟踪）；
  3. `git diff HEAD -- <path>` 为空 + `git log --diff-filter=A --reverse -- <path>` 有入库提交。
  三者一致才可下结论；任一与初判矛盾即视为假象，重查 cwd 与路径口径。
- Never 把 debug 中途、cwd/路径尚未对齐时读到的数字，写进给用户的**最终事实结论**或提交建议。
- Always 用户基于你给的前提拍板（如「提交！」）而该前提是「是否需要写操作」时，**动手前先复核前提**；前提不成立就停手、当面纠正并给证据，**绝不将错就错造一个空 commit 或多余 commit**。
<!-- observed: 2026-12-02 | status: active -->

### Office 旧版 .doc 表单域读取假象红线（事故 2026-12-06，OA 合同 890839）

- 现象：核 OA 合同付款条款时，用 `data.decode("utf-16-le")` 粗抽 WordDocument 流，把第 2.1 条"服务验收完成后**15**日内全额付款"读成空白/缓存的"**5**"，据此报"付款账期空白需补"。owner 用 OA 在线渲染截图纠正：真值是 **15**。差点把不存在的合同缺陷写进评审备注并随真写流转。
- 根因：旧版二进制 .doc（OLE/CFB）里，**手工填写的数字/文本常是 Word 表单域 FORMTEXT**，其**真实结果值存在表格流（0Table/1Table）的 FFData 结构**，WordDocument 主流只残留**缓存占位字形**（本例残留"5"）。对主流做 utf-16 字符串抽取会拿到缓存值甚至读残；纯文本抽取器（无 antiword/catdoc/libreoffice 时的 fallback）对多 run/域拼接不可靠。
- Always 读 .doc/.docx 关键字段（金额、账期天数、日期、账号、邮箱、数量）时，**字段真值以"权威渲染"为准**：优先 OA/Office **在线渲染视图或 PDF/截图**、或用真正解析器（libreoffice/soffice 转文本、python-docx 处理 .docx、解析 OLE 表格流取 FFData 域结果）；**禁止只凭对 WordDocument 原始字节的 utf-16 正则抽取就下"空白/缺失/数值=X"的结论**。
- Always 文本抽取值与在线渲染/截图**冲突即判为假象**，以渲染真值为准并注明抽取法失效原因；关键字段至少**两源一致**（如截图 + 解析器）才写进结论。
- Never 把"我没抽到"等同于"合同没写"。缺字段类指控（缺验收/缺账期/缺驻场约定）属强结论，必须在权威渲染里确认确无，再上报。
- Always 引用合同条款支撑某风险点时，**核对所引原文与风险点是否同一主题**——本例 AI 把第七条"维权产生的交通费/差旅费"张冠李戴成"驻场差旅未约定"，而服务方式实为"设备寄到梆梆+线上"，全文无"驻场/现场"。引句≠相关，须做主题一致性校验。
<!-- observed: 2026-12-06 | status: active -->

### 批量脚本正则截断红线（事故 2026-11-30）

- 现象：批量改 frontmatter 时用非贪婪正则 `re.match(r'\A(---\s*\n)(.*?)(\n---)', re.DOTALL)` 截取块，**正文里的 Markdown 分隔线 `---` 被误当结束符**，26 个文件正文被截断（3373 行删除）后提交。
- 根因：`.*?` 非贪婪遇到正文第一个 `---` 就停；且脚本写回时用 `m.group(1)+fm+m.group(3)`，把「正文全部丢弃」当成了「只改 frontmatter」。
- Always 批量改 Markdown frontmatter 时：**逐行精确锚定** `^---$`（文件首行 + 第一个闭合 `---` 行），绝不用非贪婪跨行正则；写回必须**保留正文**（`body_start` 之后的原始行）。
- Always 批量脚本提交前先做**完整性校验**：对比每个改动文件与 HEAD~1 行数，任何文件行数减少即停（`git show HEAD~1:$f | wc -l` vs `wc -l < $f`）。
- Always 提交信息出现异常大的删除量（如 3373 deletions）时，先 diff 核实再提交，不盲信「对账一致」。
- 修复路径：坏提交未推送 → 隔离临时 index（`GIT_INDEX_FILE`）+ `read-tree HEAD` + 恢复文件到工作树 + `commit-tree`/`update-ref` 替换（守护旧哈希）；全程不碰共享 index、不动并行会话 WIP。
<!-- observed: 2026-11-30 | status: active -->

### 定时任务接线红线（事故 2026-12-01，同类第二次）

- 现象：memory-promotion-gate 按资产生命周期全闭环（DESIGN→测试→VERIFICATION→registry 入册→资产清单），
  **但 promote.py 从未接入 launchd/cron** → 验收后 4 天零运行，MEMORY.md 晋升停滞。
  组件在 registry/清单里「看似已交付」，实际是哑资产。
- 前科：2026-11-08 check_quota_and_restore.py 写好但从未被调度（16 个「自动」脚本仅 1 个被调度）——同类根因第二次。
- 根因：**scheduler-guard 只审计 manifest.yaml 内登记过的脚本**；漏登记对象对审计完全不可见 → 全绿假象。
  而 manifest 登记靠人工自觉，必然漏。更糟的是 audit.py 自身也从未登记（自审盲区）。
- Always 组件闭环验收项必须包含「**存在可持续触发机制**」：
  需自动运行的脚本必须有 launchd/cron 调度 + scheduler-guard manifest 登记，两者齐备才算闭环。
- Always 新增/变更 plist 后同步三处：`~/Library/LaunchAgents/` + `scheduler-guard/LaunchAgent/` 模板库 + `manifest.yaml`。
- 机器门禁：scheduler-guard 新增 `find_orphan_scripts()`——反向扫描所有 plist 引用，
  凡 manifest 未登记的一律报 `unregistered_schedule` 并阻断退出（tests/test_orphan_scripts.py 5 用例）。
- 二次根治（2026-12-01 DESIGN-v1.1）：孤儿检测只抓「有 plist 但没登记」，抓不住「既无 plist 也未登记」
  ——registry 增加 `scheduling:` 调度意图声明维度（on_demand/scheduled/event），
  新增资产必须显式表态（`--lifecycle --require-scheduling` 门禁）；
  scheduler-guard 新增 `find_unwired_intents()` 双向对账：声明 scheduled 必须 manifest 有条目
  + plist 真实加载，三缺一即 `intent_not_wired` 阻断（tests/test_schedule_intent.py 9 用例）。
  关键词猜意图不可行（原型实测 23/32 误报），意图必须作者登记时拍板。
- 验证口径：launchd 任务用 `launchctl bootstrap/kickstart` 真实触发验证，
  禁止仅凭 `ls plist` 或 `launchctl list` 存在就当已生效。
<!-- observed: 2026-12-01 | status: active -->

### 生成物/客户数据 force-add 入库红线（事故四连，2026-11~12）

- 现象：文件已写进 `.gitignore`（规则说「不该入库」），却被 `git add -f` / 共享 index 污染塞进版本库，
  规则与跟踪状态**自相矛盾**。四连：office-generation `tests/output/` 48 个测试产物（每次 pytest 同秒重写→永久脏）、
  bdms 2 个运行时日志、contract-approval `output/` 20 个**真实客户合同 OCR/审计报告**（敏感数据外泄面）、
  revenue-recognition `output/` 客户报表 xlsx + 3 个零引用 `.bak`。
- 根因：`git add -f` 无任何拦截；历史 force-add 后忽略规则对已跟踪文件不生效；脱管靠人工发现。
- Always 生成物（测试产物 / 运行时日志 / output 报表 / 客户数据 / `.bak` / state 快照）**一律不入库**；
  需要忽略就在**就近或根 `.gitignore` 入库规则**，历史误跟踪用 `git rm --cached <path>`（磁盘保留）脱管。
- Never 用 `git add -f` 强行加入命中忽略规则的文件；确属刻意保留（如 `.gitignore` 本体）；个人记忆/偏好类（MEMORY.md/USER.md/memory/）**一律不入库**（2026-12-31 决策：公开仓库下脱管，磁盘保留）
  在 `L2-infra/components/config/tracked-artifact.allowlist` 逐行精确登记路径 + 理由。
- 机器门禁：pre-commit **step 10** `tracked_artifact_check.py` 用 `git ls-files -i -c --exclude-standard`
  反查「已跟踪却命中忽略」的文件，有违规即 exit 1 阻断；`.gitignore` 本体结构性豁免，allowlist 显式豁免。
  回归测试 `tests/test_tracked_artifact_check.py`（含 tmp 真实 git 仓库 force-add 端到端 + 本仓 0 违规基线）。
- 关联：另一条共性是「资产变更四同步」——改 registry 必须同步**清单 / 派生索引（如 capability_index 指纹）/ 测试期望**，
  否则 coverage/指纹/ADR 状态会说谎（2026-12-01 capability-router 未入册、ADR-036 期望过时即此型）。
<!-- observed: 2026-12-02 | status: active -->

### 资产生命周期闭环铁律（调研-设计-测试/验收标准-建设-测试-验收）

所有系统资产（组件/skill）建设必须走完闭环，**且每一段都有机器门禁**：

| 阶段 | 要求 | 机器门禁 |
|---|---|---|
| 1. 调研 | 动手前先 `--query` 查能力注册表（避免重复建设），再基于 PRD 做业界最佳实践调研（AI Agent 官方文档/社区、GitHub、Clawhub） | pre-commit step 8（新增资产无设计文档即阻断） |
| 2. 设计 | PRD/DESIGN 必须包含：业界最佳实践引用、调研来源、方案取舍 | 同上 |
| 3. 测试/验收标准 | 先定验收标准（怎么算「做成」），再写测试 | — |
| 4. 建设 | 禁止跳过设计直接写代码 | — |
| 5. 测试 | 真实运行验证（非仅读代码） | pre-commit step 0/3 等 |
| 6. 验收 | 产出 `VERIFICATION*.md`（验收结论 + 证据）；完成 #1 闭环后登记入册 | `--lifecycle` 报告 |

- Always 新增组件/skill 目录 → 先写 DESIGN/PRD/SKILL.md，再写代码；否则 pre-commit step 8 阻断。
- Always 完成闭环后当日登记：registry.yaml 补条目（entry 可直接调用）→ `--coverage` 必须 100%。
- Never 把「规则只在 AGENTS.md」当达标——规则必须转为 pre-commit 门禁（可发现 + 前置门禁，而非靠自觉）。
<!-- observed: 2026-11-20 | status: active -->

## Memory

- **Daily notes:** `memory/YYYY-MM-DD.md` - raw logs
- **User model:** `USER.md` - durable preferences and profile facts
- **Long-term:** `MEMORY.md** - durable non-profile facts and decisions (main session only, never leak to shared contexts)

Write stable preferences as `Always` / `Never` / `Prefer` directives with `<!-- observed: YYYY-MM-DD | status: active -->` metadata. Mark old entries `superseded` when changing.

Write It Down: "remember this" → update daily file; lesson learned → update AGENTS.md or skill; mistake → document it.

## 开发流程铁律（强制）

所有功能开发必须按顺序执行，不可跳步：

```
1. 明确需求 → PRD（功能清单 + 验收标准）
2. 设计大纲 → DESIGN-OUTLINE（整体架构 + 模块划分）
3. 详细设计 → DESIGN-DETAIL（接口契约 + 数据模型 + 技术方案）
4. 测试方案 → 验收标准 + 测试用例 + 黄金基准
5. 操作手册 → OPERATIONS（安装/启动/故障排查）
6. 开发计划 → IMPLEMENTATION-PLAN（Phase 拆分 + 工时）
7. 开发建设 → 按 Phase 逐步实现
8. E2E 自测 → 自动化测试全部通过
9. E2E 人工测试 → 按操作手册逐条执行
```

**红线：**
- ❌ 禁止跳过设计文档直接写代码
- ❌ 禁止先开发再补设计文档（追认制仅适用于紧急修复）
- ❌ 禁止设计文档未审核就开始建设
- ✅ 每份设计文档必须经 Rex 明确"通过"后才能进入下一阶段

**AI 能力建设规则体系 ★★★（2026-12-08，三族 + 优先级）**
- **规则地图**：`docs/architecture/RULES-MAP-system-norms-v1.0.md`（全系统规则全景盘点 + 优先级关系 + 冲突仲裁）
- **族 A — 资产建设规则**：`docs/architecture/BUILD-RULES-asset-construction-v2.0.md`（三支柱 + 11 步门禁全表 + 7 步验收 + 提交入库规范）
- **族 B — 运行与应答规则**：`docs/architecture/RUN-RULES-agent-operation-v2.1.md`（ADR-035 P0-P3 体系 + 交付质量闭环）
- **族 C — 事故红线**：`docs/architecture/INCIDENT-REDLINES-index-v1.0.md`（15 条，S/A/B 三级，血泪教训）
- **优先级**：P0 身份宪法 + 安全红线 > 族 C 事故红线 > 族 A 资产建设 > 族 B 运行应答 > P3 技能层；冲突仲裁 6 条见规则地图。 <!-- observed: 2026-12-08 | status: active -->

**旧代码迁移规范：** 迁移前必须先读 DESIGN-DETAIL 文档；旧代码与文档契约不一致时以文档为准；迁移完成后验证数据流、生命周期、接口签名。

**测试规范：** Web/安全功能验收必须用真实 HTTP；禁止用 FastAPI TestClient 测试网络安全/Cookie/访问控制；所有 E2E 自测务必使用真实的模拟人工操作的方式进行；E2E 测试必须覆盖真实用户操作路径；后端 API 应同时兼容多种输入格式。 <!-- observed: 2026-10-07 | status: active -->

**PPT 字体与布局校验铁律：** 生成 PPT 一律使用目标机确定已安装的字体（Windows/Office 环境优先微软雅黑、宋体），禁止假设「思源黑体/Source Han」等用户未声明安装的字体；布局是否溢出不得只看渲染预览（预览可能用替代字体造成假象），必须用真实字体的字宽（fontTools 读 hmtx）机器校验折行与碰撞。 <!-- observed: 2026-11-09 | status: active -->

**进度条铁律：** 所有响应时间超过 10s 的用户操作，必须展示实时进度条（分步进度 + 当前步骤说明），禁止让用户面对空白页面等待。后端用 job 表异步 + 前端轮询模式实现。 <!-- observed: 2026-10-21 | status: active -->

**文档命名：** `DESIGN-OUTLINE-<topic>-<version>.md` / `DESIGN-DETAIL-<module>-<version>.md` / `IMPLEMENTATION-PLAN-<version>.md` / `VERIFICATION-<phase>-<version>.md`

> 2026-09-21 Rex 制定 | 违反此规则 = 开发事故

## Red Lines

- Don't exfiltrate private data. Ever.
- **NEVER close user-manual-opened browser sessions/tabs without explicit user approval.** Before closing, ask first and wait for approval.
- Don't run destructive commands without asking.
- Before changing config or schedulers, inspect existing state first and preserve/merge by default.
- Prefer `trash` over `rm`.
- When in doubt, ask.

## 工具策略（Tools）

**Skills 落盘位置：** 新建 skill 必须落到 workspace 分层目录才会持久化 + 进 git：
- `L2-infra/skills/` — 通用基础能力
- `L3-business/skills/` — 通用业务
- `L4-proprietary/skills/` — 专有业务
- 注册路径：`openclaw.json` → `skills.load.extraDirs`
- `~/.openclaw/skills/` + `~/.openclaw/plugin-skills/` 是系统级目录，勿动
- ⚠️ **根 `skills/`（沙箱内）是 OpenClaw 同步托管目录**（受 `.openclaw-sync.json` 管理），手动新建的技能会被周期同步清空。新建 skill 一律写入上面三个分层目录，写后即校验存在性。 <!-- observed: 2026-10-27 | status: active -->

**Voice storytelling:** `sag` (ElevenLabs TTS) — 当前不可用，缺 `ELEVENLABS_API_KEY`。

**Local environment:**
- WeCom 已配置并启用（2026-08-22），其他渠道未配置
- `memory_search` 语义召回正常（local GGUF embeddings，768-dim，557 chunks）
- ⚠️ 模型文件 `~/.node-llama-cpp/models/hf_ggml-org_embeddinggemma-300m-qat-Q8_0.gguf` — 不要改名或设 `local.modelPath`
- 12 个 skills 允许但非功能（缺 bins/env）：`coding-agent`, `goplaces`, `mcporter`, `obsidian`, `openai-whisper`, `openai-whisper-api`, `oracle`, `sag`, `session-logs`, `sherpa-onnx-tts`, `spotify-player`, `trello`

**Image/Screenshot 识别优先级：** Local Tesseract OCR → Local llama-cpp vision → Remote multi-modal API

## 交付验收方法（7 步法）★强制

任何宣称"完成"的长任务，交付前必须跑完整 7 步验收。完整规范：`docs/conventions/delivery-acceptance.md`

| # | 步骤 | 关键动作 |
|---|---|---|
| 1 | 清空上下文，独立审计 | 不读自己的总结，从代码现状出发 |
| 2 | 契约对齐检查 | 核对设计文档承诺的每个接口/文件 |
| 3 | 全入口覆盖执行 | CLI 每子命令 + Web 每端点实际跑 |
| 4 | 黄金基准对比 | 有手工报表的必须同口径对比 |
| 5 | 幂等性测试 | 同一操作连跑 3 次结果稳定 |
| 6 | Bug 修复调用点扫描 | grep 全代码库找所有调用点 |
| 7 | 回归测试锁定 | 新增测试数 ≥ 修复 bug 数 |

**四条铁律：** 参数被解析 ≠ 参数生效；收参数必须用参数；修 bug 要 grep 全调用点；验证覆盖率比验证结论更值得怀疑。

### 既有组件增量扩展的完成检查 ★（2026-11-03，FB-20261103-04）

在**已交付组件上加新能力**时，"代码跑通+OPERATIONS更新"**不算完成**，还必须逐项落实：

| # | 检查项 | 动作 |
|---|---|---|
| 1 | 技能固化 | 对应专家/组件的分层 SKILL（`L2/L3/L4` 分层目录）加能力描述与路由 |
| 2 | 资产清单 | frontmatter 改后由 pre-commit 自动重生成 `01-asset-inventory.md`，确认新能力进清单 |
| 3 | 文档版本对齐 | PRD/设计/计划/验收随能力**升版**（增量文档如 `*-<topic>-vX.Y.md`），旧版加变更指针、不回改正文 |
| 4 | README/scripts | 组件 README 的脚本清单与用法同步 |

**红线：** 禁止把建设后的能力回改进历史版本正文冒充当初设计；用新版本/变更指针并存，保审计链。


## Agent 反馈规范（集中单一权威源）★★★（2026-12-14，Rex 拍板）

Agent 所有对外反馈行为（回复内容铁律、格式、进度、阻塞失败、交付汇报、Rex 反馈接收、子 Agent 回执）集中在：

**`docs/architecture/RUN-RULES-agent-operation-v2.1.md` §一·b（P0 反馈行为规范）**

该文件与下列散落条款冲突时以它为准；本节下方 delivery-quality 是其中 §四的完整操作规范。

## 统一安全提交规则（2026-11-25 owner 指示重立）

**权威工具**：`L2-infra/components/config/safe_commit.py`（隔离临时 index + plumbing，内置门禁预检）。

**门禁单一入口**：`L2-infra/components/config/asset_gate.py`（2026-12-02 起）——
pre-commit（`--mode staged`）/ safe_commit（`--mode paths`）/ CI（`--mode range`，
`.github/workflows/asset-gate.yml`）三处同一套只读门禁：防重复建设 / 强制登记(coverage) /
注册表自校验(validate+health) / 生命周期(设计+探针+scheduling) / SKILL frontmatter /
tracked-but-ignored / 伪 UTC。safe_commit 预检已从「手抄 secret+validate 两条」
升级为整组统一门禁（此前漏掉强制登记/生命周期 = 隔离通道可绕登记，2026-12-02 事故）。

- Always 本仓（`~/.openclaw/workspace`）提交一律走该工具：`--paths <逐条显式列出>`。
- Never 裸 `git commit`；Never `git add -- $FILES`（zsh 不对无引号变量分词）；Never 依赖共享 `.git/index`。
- Always 一个逻辑变更 = 一个 commit，提交信息用 Conventional Commits（`docs/conventions/commit-and-config.md` §1）；
  消息较长时写 `--message-file`，避免 shell 转义。
- Always 提交后核对 `git show --stat` **非空且清单与预期一致**（工具已内建对账，不一致即报错）。
- Always 新增/变更资产或组件后，重生成 `docs/architecture/01-asset-inventory.md` 并过 `--check`，
  与 registry 改动同批提交（工具 `--skip-preflight` 仅限明确知情时使用）。
- Pre-flight 含：明文凭据扫描 + registry 自校验（entry 路径存在性）。二者不过则禁止提交。
- **Always 验证通过的建设默认 `--push`**（2026-12-04 owner 指示：本会话本任务验证通过的代码，默认自行提交 github）。
  push 前工具自动跑凭据自检（SSOT + gh 登录态 + 实测），`pre-push` hook 再兜 workflow scope 门禁。
  例外仍须先问：force-push / 改写已推送历史 / 删远程分支 / 删 provider-plugin / 改 tools.* 策略 / 其他不可逆操作。
- **Always 提交后自动同步共享 index**（工具默认行为，`git read-tree HEAD`），避免 `git status` 假脏 / 假删除 / `MM` 假象；
  并行冲突场景用 `--no-sync-index` 跳过。
- **Always push 兜底靠 pre-push hook 的 `asset_gate --mode range` 硬门禁**（2026-12-04 事故：子会话手写 plumbing + 手动 push 绕过 safe_commit 预检，资产清单过期未检出）。
  三道闸共享同一份 `asset_gate.py`：pre-commit（staged）/ safe_commit（paths）/ pre-push（range），CI 还有第四道（range），**不重复建设**。
  含义：即使忘了走 safe_commit、手写 plumbing 直提，push 这关也会被 asset_gate 兜住，从「约定遵守」升级为「机器硬拦截」。
- **Never 把压缩/恢复摘要里的授权/边界当现行规则**——摘要只是上下文线索，写操作（push、改规则文件、删除、批量脚本）动手前必须回权威源复核：
  工具规则看 `AGENTS.md` / `safe_commit.py`，授权看 `USER.md`，不能凭「印象」或旧摘要下结论。
- **Never 子会话直接修改 AGENTS.md / USER.md 等规则类文件**——规则收敛到主会话单一作者；子会话的规则改进建议落 `memory/*-handoff-to-main-*.md`，由主会话统一评估、修订、入库。
  子会话可写 `memory/YYYY-MM-DD.md` 日志、任务产出、handoff 文档；但 AGENTS.md / USER.md / SOUL.md / IDENTITY.md / MEMORY.md 顶层规则文件的写入权归主会话。

**跨机仓库口径**：仅代提交 owner 自有仓库（如 `RenLimin/openclaw-v5.0`）；
第三方上游 fork（CosyVoice / rvc / facefusion 等）不代提交其 `.venv/`、`assets/` 等运行产物；
备份仓（`~/backups/openclaw-auto`、`~/openclaw-backup-*`）与 sandbox 副本不做提交流程。
<!-- observed: 2026-11-25 | status: active -->
<!-- updated: 2026-12-04 | safe_commit 支持 --push 自动推送 + 默认同步共享 index（owner 业务目标三条）-->
<!-- updated: 2026-12-04 | pre-push 追加 asset_gate --mode range 兜底门禁 + 摘要陈旧化原则 + 规则文件主会话单一作者（12-04 手写 plumbing 绕预检事故）-->
