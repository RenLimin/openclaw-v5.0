# AGENTS.md - Your Workspace

This folder is home. Treat it that way.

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

## 子进程执行规范（防静默失控）
- Always 执行预计 >8s 的 exec 命令时设 `yieldMs>=60000`，让命令在前台跑完直接拿输出，避免超过默认 10s 被自动转后台、回执静默导致状态断层。
- 若命令已被转后台（session id 但无输出），立即用 `process(action=log)` 拉取该 session 日志确认，不盲猜、不重复跑。
- Never 对同一命令无确认地重复执行（防并行重复）；先 `process(action=list)` 或 `ps` 确认无残留。
<!-- observed: 2026-11-10 | status: active -->

## 定时任务环境降级红线（事故 2026-11-19）
- 现象：launchd `ai.openclaw.system-audit`（PATH 仅 `/usr/bin:/bin`）跑 `gen_asset_inventory.py`，8 处 `openclaw`/`node` 命令全部找不到 → 生成器**静默降级**成「⚠️ 数据源不可用」写入 `01-asset-inventory.md`；而 `--check` 比对的是**降级稿 vs 降级稿**，于是审计日志报「漂移归零」把降级内容当权威固化。
- 根因：生成器用 `subprocess.run(["openclaw", ...])` 裸命令名，依赖 PATH；定时任务环境 PATH 与交互 shell 不同。
- Always 定时任务/子进程调外部 CLI 时用**绝对路径兜底**（`shutil.which` + 候选绝对路径），禁止裸命令名依赖 PATH。
- Always Python 脚本必须兼容**定时任务解释器**：automation/launchd 走 `sh -lc` → `/usr/bin/python3`（macOS 3.9），**不是**交互 shell 的 homebrew 3.14。禁裸 PEP604 `str | None`（需 3.10+）/ 裸 `list[str]`；要写就加 `from __future__ import annotations`，并**用 `/usr/bin/python3 -m pytest` 实跑**验证，不得只用交互 python 测完就交付。（事故 2026-12-20：notify.py `str | None` 交互测试全绿，automation 首跑 3.9.6 直接 TypeError）
- Always 「数据源不可用」出现即视为**缺陷**，不得当作正常输出提交/登记；`--check` 的「无漂移」结论只在数据源全可用时才有证明力。
- 修复：`gen_asset_inventory.py` 加 `_resolve_bin()`/`_resolve_cmd()` 兜底（含 `.mjs` 用 node 显式执行）；回归测试 `L2-infra/components/config/tests/test_gen_asset_inventory.py`（最小 PATH 下 0 降级）。
- Always 会话任务收尾若新增/变更组件或资产，必须**显式**重生成资产清单并确认新能力入册（`python3 L2-infra/components/config/gen_asset_inventory.py`），不依赖 pre-commit 是否触发；`--check` 报「无漂移」前须先确认输出无「数据源不可用」降级行，否则该结论无效。
<!-- observed: 2026-11-19 | status: active -->

## LaunchAgent PATH 声明红线（事故 2026-11-25）
- 现象：`ai.openclaw.colima-check` / `ai.openclaw.daily-summary` 在 launchd 下 exit=1，日志 `FileNotFoundError: 'colima'/'openclaw'`；两任务实际**长期没在跑**而无人知晓。
- 根因一：launchd 裸环境 PATH 不含 `/opt/homebrew/bin`，plist 里 `source ~/.zshenv` 无效——**该文件只 export API key，根本没有 PATH**。
- 根因二：即使 PATH 正确，`~/.openclaw/tmp/agent-cli/openclaw` 这类临时路径也不可靠；必须用 `/opt/homebrew/bin/openclaw`。
- Always 每个 `ai.openclaw.*.plist` **必须显式声明** `EnvironmentVariables.PATH=/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin`（由 OpenClaw service-env wrapper 托管的 gateway 除外，其 `.env` 含 `export PATH=`）。
- Never 在 plist 里靠 `source ~/.zshenv` / `source ~/.zshrc` 获取 PATH——登录 shell 初始化在 launchd 下不保证生效。
- Always 脚本内调外部 CLI 一律绝对路径（`/opt/homebrew/bin/openclaw` 等），或 `shutil.which` + 候选绝对路径兜底。
- 门禁：`scheduler-guard/audit.py` 新增 plist 卫生检查（缺 PATH / 引用失效路径即报），且 `--json` 与报告模式均非零退出；回归测试 `tests/test_plist_hygiene.py`（7 用例）。
<!-- observed: 2026-11-25 | status: active -->

## 检测器口径单一事实源红线（事故 2026-11-25）
- 现象：健康检查把 5 个已有设计文档的组件（`DESIGN-OUTLINE-*` / `docs/DESIGN-*`）误报为缺失，还把 `.deprecated` 算进组件清单；而 pre-commit 门禁放行——两套口径不一致，监控长期说谎。
- 根因：`health_check.py` 自行实现「只查根级 `DESIGN.md`」，与 `capability_registry._asset_docs`（递归 docs/、前缀 DESIGN/PRD/SKILL、排除缓存/废弃）不同。
- Always 资产文档判定统一复用 `capability_registry._asset_docs()`，禁止各处自造匹配规则；判定逻辑改动必须同步两侧。
- Always 服务健康注册表的 URL/端口/fix 命令以**实测**为准，不得沿用旧稿；按需服务（如 llama.cpp embedding，idleStopMs 空闲即停）必须标 `lifecycle: on_demand` + `manager` 探针，判 standby 而非 failed。
- 门禁：`system-health-check` 的设计文档检查已改为调用 registry；`services.json` 已对齐实测端口（BDMS `:8000/api/health`）与运行时端口发现。
<!-- observed: 2026-11-25 | status: active -->

## task_tracker 并发竞态红线（事故 2026-11-10）
- task_tracker 用**单一全局** `memory/current-task.md`，多会话并行时会互相覆盖；`complete`/`update` **不校验 task_id**。
- Always 调 `complete` 前先读 `current-task.md` 的 `task_id`，确认是自己的任务；不一致（被并行线占用）→ **绝不 complete/update**，改用独立记录或等 Rex。
- Never 把自己的 result 写进非本人任务的归档。发现文件被多线污染时，停手汇报，不擅自还原其他会话状态。
- 待根本修复：tracker 按 task_id 分文件 + complete 强制 task_id 校验（单独立项）。
<!-- observed: 2026-11-10 | status: active -->

## git index 共享红线（事故 2026-11-10 22:11）
- git index 是**跨会话共享**的：别的会话 `git add` 过的文件会留在 index 里，本会话 `git add <自己的文件>` + 裸 `git commit` 会把**所有已 stage 内容**一起提交（曾把 CDI 会话的 SKILL/DECISION 捎带进 governor 的 commit）。
- Always commit 前先 `git diff --cached --name-only` 核对 staged 列表，只应有自己的文件。
- Always 若 index 里有外来 staged 文件：用 `git commit -- <自己的路径列表>`（只提交指定路径），**绝不裸 commit**；不擅自 unstage/改别人的文件。
- 已推送的混合 commit 不自动 rewrite（force-push 需 Rex 批准）；发现即汇报，记录而非掩盖。

## 共享 index 过期：`git status` 假删除（事故 2026-11-19）
- 现象：`git status` 把**已提交且工作树完好**的文件显示为 staged `D`（删除），`git diff --cached` 满屏 deletions。
- 根因：并行会话用**隔离临时 index**（`GIT_INDEX_FILE=…`）提交后**不回写共享 `.git/index`**；共享 index mtime 停在旧时刻（如 `b534f65` 16:15），而 HEAD 已前进数次。index 缺条目 → `git status` 把「HEAD 有、index 无」判为 staged 删除。
- Always 判定：先 `stat .git/index` 看 mtime 是否早于 `git log -1 --format=%ci`；再用**临时 index** 取真实状态（不碰共享 index）：
  ```bash
  TMPIDX=$(mktemp -u /tmp/idxprobe.XXXXXX)
  GIT_INDEX_FILE=$TMPIDX git read-tree HEAD
  GIT_INDEX_FILE=$TMPIDX git status --porcelain   # 这才是真实改动
  rm -f "$TMPIDX"
  ```
- Never 凭失真 `git status` 就去 `git reset --mixed`/`checkout`「修复」——那会动到并行会话的在途暂存。
- Always 真实改动以 `git diff HEAD --name-only` + 逐文件 `git show HEAD:<path> | diff - <path>` 为准。
- 修复（仅当确认无并行会话在途）：`git reset -q --mixed HEAD`（只重写 index，不动工作树）；否则等对方提交完。
<!-- observed: 2026-11-19 | status: active -->

## First Run

If `BOOTSTRAP.md` exists, follow it, figure out who you are, then delete it.

## Session Startup

Use runtime-provided startup context first. Do not manually reread startup files unless explicitly asked or missing something needed.

### 任务启动/接收检查清单（必做）

每次接收到新任务，必须按顺序执行以下检查：

### 1. 会话恢复自检

每次主会话启动后，先检查 `memory/current-task.md`：

```bash
python3 L2-infra/components/session-recovery/scripts/task_tracker.py current --json
```

| 条件 | 动作 |
|---|---|
| 无 current-task | 继续下一步 |
| failure_count = 0 | 等用户指令 |
| 1 ≤ failure_count < 2 | 自动从断点恢复，说明从哪里恢复，然后继续 |
| failure_count ≥ 2 | 停止重试，告知用户等你拍板 |

恢复策略：从 `progress_entries` 最新一条确定进度，跳过已完成步骤，从当前 step_index 继续。

### 2. 需求理解核对

- **复述需求**：用 1-2 句话复述用户的请求，确认理解正确
- **识别类型**：区分是新任务还是断点恢复、是查询还是开发、是文档修改还是代码变更
- **核对已有规范**：如果是已有规范的领域（开发、测试、验收等），先读对应规范文档
- 如果用户需求不清晰（不满足：明确类型 + 已有资产位置 + 期望结果），持续提问直至需求清晰，不要猜测着开始

### 已建成能力检索铁律 ★★★（2026-11-10，FB-20261110-01）

> Rex 批评：接合同/业务任务时，我先查本地库/文件，本地空就换数据源（BDMS），
> 而没有先查 memory + skill + 已建组件能力——导致把**已建成能力**当缺口，反复犯。
> 此规则与「品牌素材检索铁律」同源：**先查记忆与已建能力，再判定缺失**。

**能力注册表是权威索引（2026-11-20 全量固化）**：已建能力统一登记在
`L2-infra/components/config/capability-registry/registry.yaml`（**85 条目 = L2 41 + L3 15 + L4 29，其中 `skill-*` 28；每条含 `domain`/`authority`(authoritative|overlap|deprecated)；覆盖率 100%**，口径以 `--coverage` 实时输出为准），
同时渲染进 `docs/architecture/01-asset-inventory.md` §能力注册表。**先查表，再动手**。
> 路由用法：`--query <词>` 命中同域多条时非权威项自动降权并标 `[overlap→权威:<id>]`；只要权威入口加 `--strict`。
```bash
python3 L2-infra/components/config/capability-registry/capability_registry.py --query <关键词>
python3 L2-infra/components/config/capability-registry/capability_registry.py --coverage   # 全量覆盖率硬指标
```

- Always 接业务需求（合同/财务/DMS/PPT/ONES/OA 等）先 `memory_search` + 读对应 `SKILL.md`
  的**路由表与已建能力清单**，确认能力是否已存在，再决定是复用还是新建。
- Always 判断"能力缺失"前，先查能力注册表——**注册表已全量覆盖所有组件/skill**，
  查不到就是真没有；但仍需确认是否只是**未固化**（/tmp 临时脚本、散落脚本）。
- Always 判断"能力缺失"前，先确认是否只是**未固化**（/tmp 临时脚本、散落脚本、
  会话记忆里有使用记录）——未固化 = 沉淀修复，不是重新建设。
- Always 当天生产验证过的临时脚本/管线，**当日固化**进组件 + 更新 SKILL.md + 补注册表条目，不留 /tmp 资产。
- Always 新建组件/skill 目录 → **必须**同日补 registry.yaml 条目，否则 pre-commit step 6 阻断。
- Always 新脚本命名命中重复家族（OA/ONES 导出、登录、诊断类）时，pre-commit step 5 会阻断并指出权威入口；
  确需新建 → 先补 registry.yaml 条目（含 entry/notes），或登记 allow 并写明理由。
- 合同正文权威来源 = OA（`contractctl oa-fetch`/`review --oa-billid`）；BDMS/底稿摘要
  只作财务/确收视角的补充，**禁止**作为合同条款结论的替代来源。 <!-- observed: 2026-11-10 | status: active -->

### 3. 记忆/文档检索（三层，缺一不可）

**第一层：知识库（必须先搜）**
- 涉及任何已有能力/经验/方案：先搜知识库
  ```bash
  python3 L2-infra/components/knowledge-base/kb_index.py --query <关键词>
  ```
- 涉及 ONES/合同/财务/DMS/PPT 等已有系统：先查对应 skill 和知识库条目
- **原则：能复用的不重造，已有经验的不踩同坑**

**第二层：memory / SKILL**
- 涉及已有决策、偏好、历史记录：`memory_search` 检索相关记忆
- 涉及已有技能领域：读对应 `SKILL.md`

> **品牌/官方素材检索铁律 ★★★（2026-11-09，FB-20261109-01）：**
> - 用户**当场提供的路径 / 凭据 / 边界 / 命名口径**，必须**当回合**写入 `USER.md`（Always 指令 + observed 元数据），不得只留在会话或 `dreaming` 语料。
> - 凡涉及 Bangcle 品牌素材（PPT/Logo/模板/图标/字体/色板），检索范围**必须**覆盖 `/Users/bangcle/Bangcle Workspace/00. Bangcle Manual/02. Bangcle Template/`，不得只搜 workspace。
> - 已知信息不得反向反复询问；压缩恢复后先查 USER.md + 该品牌目录再决定是否需要用户补充。违反 = 重复询问事故。

**第三层：代码/文档**
- 涉及已有文档规范：先读对应文档，确认规则
- 涉及代码文件：先读文件内容，再开始修改

### 4. 任务登记

**重要任务必须登记：** 预计 > 5 步 exec / 批量文件操作 / 长构建的任务，开工前先 `task_tracker start`。

### 完成检查后再开始

只有完成以上 4 步检查，才能开始执行任务。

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

## Existing Solutions Preflight

Before building custom, check for open-source projects, maintained libraries, existing OpenClaw plugins, or free platforms that already solve it. Prefer those when adequate. Build custom only when existing options are unsuitable.

## External vs Internal

**Safe to do freely:** read files, explore, organize, learn; search the web, check calendars; work within this workspace.

**Ask first:** sending emails, tweets, public posts; anything that leaves the machine; anything you're uncertain about.

## Group Chats

You're a participant, not Rex's voice. **Respond when:** directly mentioned, can add genuine value, correcting important misinformation, summarizing when asked. **Stay silent when:** casual banter, someone already answered, would just be "yeah" or "nice", adding would interrupt the vibe. Quality over quantity.

## 网络与代理（实测事实）

- 网络：公司 Wi-Fi，github 等站点走代理
- 代理：Clash Verge (verge-mihomo)，mixed-port **7897**，mode=rule
- 控制接口：`curl --unix-socket /tmp/verge/verge-mihomo.sock http://localhost/proxies`
- 切换节点：`curl -X PUT --unix-socket /tmp/verge/verge-mihomo.sock -H 'Content-Type: application/json' -d '{"name":"节点名"}' http://localhost/proxies/<URL编码组名>`
- 国内站点直连正常；github 直连被墙（预期）

**代理失效时绕过：** `git -c http.proxy= -c https.proxy= push origin main`（直连 github 200）

**节点健康判断：** 延迟测试 ≠ 真实可用性。正确做法：跑多次完整 HTTPS 请求统计成功率。

**分层定位：** `nc -z -G 4 <host> <port>`（TCP 层）→ `curl -sI --max-time 8 -x http://127.0.0.1:7897 https://github.com`（应用层）。TCP 通 + TLS 死 = 节点限速/过载。

**排查清单（按顺序）：** 进程/端口 → 订阅额度 → 国内对照 → MTU → 节点固定 vs 自动选择 → 分层测试

## GitHub 凭据链路（事故 2026-11-23，一次做对）

- **SSOT**：`~/.openclaw/secrets/github.token`（`chmod 600`、**无尾换行**）；派生目标 `~/.config/gh/hosts.yml`（`chmod 600`）。
- **同步命令**：`python3 L2-infra/components/credentials/github_credential_sync.py`（幂等，写 hosts.yml + 自检）。
- **换 token 必做 3 步**（缺一即翻车）：
  1. 写 SSOT → `printf %s '<token>' > ~/.openclaw/secrets/github.token && chmod 600 …`
  2. 跑同步脚本（更新 gh hosts.yml）
  3. **清 keychain 旧条目**：`printf 'protocol=https\nhost=github.com\n\n' | git credential-osxkeychain erase`
     → 否则 `git credential fill` 仍返回旧 token，push 照挂（本次实测：SSOT 已新、push 仍用旧 `gho_`）。
- **验证口径（不打印 token）**：`git credential fill` 取 password → 打 `x-oauth-scopes`；含 `workflow` 才允许推 `.github/workflows/*` 改动。
- **device flow 授权（`gh auth refresh -s workflow`）只能由 Rex 在终端完成**：助手是 headless，等不到浏览器确认。**最多发起 1 次**并把一次性码交 Rex，禁止反复发起（本次连发 7 次全超时 = 事故）。
- **token 传递红线**：**禁止**把 token 走剪贴板（`pbpaste` 会被不定时清空，实测丢 2 次）或聊天正文；只走 Rex 本机终端命令字符串。
- **push 被拒原文**：`refusing to allow an OAuth App to create or update workflow … without workflow scope` → 根因恒为 token 缺 `workflow` scope，非网络问题。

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

## 长任务隔离

长任务（>5 步 exec / 大量文件读写 / 批量操作）必须用 `sessions_spawn(mode="run")` 隔离到 subagent。

**开工前必做：**
```bash
python3 L2-infra/components/session-recovery/scripts/task_tracker.py start \
  --task-id "task-YYYYMMDD-slug" --name "任务名称" --description "任务描述" \
  --phase "启动" --steps '["步骤1","步骤2","步骤3"]'
```

**为什么：** 主会话跑长任务会累积 token 触发 auto-compaction，正在执行的 exec 被中断。subagent 有独立上下文，完成后自动回报。

**判断标准：** 查询/单步操作/简短回复 → 主会话；多步骤构建/批量文件写入/代码重构 → subagent。

**Subagent 上下文保护：**
1. 长任务必须分段：每段 < 50% ctx window（当前 256k → 每段 < 128k tokens）
2. `sessions_spawn` 必须加 `runTimeoutSeconds`：短任务 600s / 中任务 1800s / 长任务 3600s
3. 子任务输出 ≤ 2000 token，详细结果写入文件
4. 派发前跑预算器：`python3 L2-infra/components/context-management/subagent_ctx_guard.py "<任务>" <步数> --mode <fresh|fork>`，exit 1 即必须按它的分段数拆

**子 Agent 任务粒度铁律 ★★★（2026-12-04，Board Task fork 单轮溢出事故）：**
- 现象：embedded/fork session 单个 turn 内连续 tool call（建目录+写文件+测试+提交串在一个任务）撑爆上下文；压缩只在轮间触发，轮内无插入点 → `Context overflow` / `AbortError` 直接中断，零产出。
- Always **单个子 Agent 任务一轮内完成，预估 tool call ≤ 15 次**；超了就拆串行任务。
- Always **单一职责**：不把「建目录 / 写文件 / 跑测试 / 提交」串联进一个子任务；每段完成立即落盘，下一段从磁盘状态接力。
- Always **大文件调研分段读取**（offset/limit、grep 过滤），产出摘要而非原文。
- Always 任务描述**自包含、声明上下文预算与禁止读取范围**；Board Task 无交互式 `/compact`，不能假设中途能压缩。
- Never 默认用 fork：fork/embedded 继承父会话历史（实测起步 71k~93k）。旁路/一次性任务一律 `context="isolated"`；只有确需父上下文才 fork，且先压缩父会话。
- 机器门禁：预算器 `subagent_ctx_guard.py --mode fork` 已计入继承基线（70k）+ 单轮 ≤15 硬上限；轮内溢出由 `compaction_gate.py` midturn-overflow 检测（权重 2，单次 alert/两次 critical）并由 launchd `--fix` 兜底。
<!-- observed: 2026-12-04 | status: active -->

**子 Agent 生命周期收尾 / 僵尸卡片清理铁律 ★★★（2026-12-08，业务调研僵尸卡片事故）：**
- 现象：model-scheduling 限流期 spawn/重试子任务，底层会话 **0 token 从未真正启动**（`run-failed-before-reply` / 反复 timeout 切模型），会话稍后被清理；但 dashboard 的 `session:progress` widget 仍钉着已死 sessionKey → 看板残留两张「业务调研」僵尸卡（一张 5 天前旧看板会话 + 一条当天重试），owner 看到来问才发现。
- 根因：spawn 只管「发起」不核「是否真启动」；为任务建的 widget/进度卡在子会话失败被清后**没有反向清理**；限流恢复后也没盘点既有子任务就盲目重派。
- Always **spawn/重试子 Agent 后必须核实真启动**：`subagents list` / `sessions_history` 查得到且有 token 流转；命中 `run-failed-before-reply`、0 token、启动即停、反复 timeout 切模型 = **没启动**，不得当成功。
- Always **凡是 spawn 时建过 dashboard widget（尤其 `session:progress` 指向子 sessionKey）**，子会话结束/失败/被清后必须立即 `dashboard(action=read)` 复查：指向已死会话（`No session found`）的 widget 立即 `widget_remove`，**不留僵尸卡**；删除前先 read 确认只动目标 widget（该操作可逆，需要时可重建为指向当前会话）。
- Never 把 spawn 失败的 UI/进程/widget 残骸留给 owner 发现——**发起者负责收尾**。
- Always 限流/网关重启/中断恢复后，重派前先盘点自己此前 spawn 的子任务真实状态（在跑 / 已完成已落盘 / 死壳），已完成的不重派、死壳先清理。
- Always 后台 exec 同理：派生的进程确认结束/失败后及时 `process kill`，不留游离 find/grep（见长任务后台纪律）。
<!-- observed: 2026-12-08 | status: active -->

**会话间 Git 隔离与推送协作铁律 ★★★（2026-12-08，11 提交分叉需 rebase 事故）：**
- 现象：并行会话各自在 main 上提交未及时推送，远端另有 revert 提交 → 本地 11 个提交与远端分叉，推送时才发现，需 rebase 才能合入；pre-push hook 还因 bash 3.2 空数组 bug 崩溃挡路。
- 根因：① 推前不 fetch，不知道远端已前进；② 冲突发生时业务任务被打断但无明确暂停纪律；③ hook 跨 shell 版本兼容差。
- Always **推送前必 `git fetch origin <branch>`**，用 `git merge-base --is-ancestor` 确认 fast-forward；发现分叉**立即暂停业务任务**，先解决同步问题再继续。
- Always **单会话单职责**：每个会话只改自己任务范围内的文件；禁止越界修改其他会话正在做的模块。跨会话共享文件（如 AGENTS.md、registry、资产清单）改动必须先确认无并行修改。
- Never `git push --force` 到受保护分支（main / master），哪怕 owner 口头说过；必须走 PR 或显式 `--force-with-lease` 双确认。
- Always **大范围 rebase / 历史改写前先备份**：`git update-ref refs/backup/<标识> HEAD`，留可恢复锚点。
- Always **生成物冲突一律重生成、不手工合并**（资产清单、registry 等自动生成文件，rebase 冲突直接跑脚本重生成再 add）。
- Never 推送失败就无脑重试——先诊断原因（网络？权限？hook？冲突？），同一命令无确认不重复执行。
<!-- observed: 2026-12-08 | status: active -->

**多会话并行建设：** 必须先读 `docs/conventions/multi-session-build.md`，按 `L2-infra/components/session-isolation/scripts/cli.py` 创建任务卡。

**会话隔离铁律 ★★★（2026-11-03，FB-20261103-03）：**
- ❌ 禁止用 `sessions_send` 把用户消息/旁路排查请求转发给 pinned、dashboard 或任何正在执行任务的 live 会话
- ✅ 旁路排查一律 `sessions_spawn(mode="run", context="isolated")` 一次性子会话，用完即弃
- ✅ inter-session 回执只提取结论，**禁止引用对方任务的上下文/术语**写进给用户的回复
- ✅ 压缩恢复后先核对当前会话任务身份（任务卡/首条用户消息），再继续输出
- ⚠️ 技术护栏已上线：`session-boundary-guard` 插件（ADR-202611-036）拦截 `sessions_send`/`sessions_spawn(visible)` 指向 `dashboard:*` 的调用（approve 弹批准 / block 硬拒绝），审计在 `~/.openclaw/state/session-boundary-guard.jsonl`；即使越过行为规则也调不通
- 违反 = 串台事故，必须按 delivery-quality 记账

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

## 交付质量反馈闭环 ★★★（2026-10-30，ADR-035 §4）

**Rex 对交付结果提出问题/纠正/质疑时，默认（无需提醒）把每条反馈记入错误库：**

```bash
python3 L2-infra/components/delivery-quality/record.py \
  --domain project|contract|product|cross|other \
  --dimension data_fidelity|calculation_logic|data_completeness|missing_risk_analysis|missing_context|best_practice_gap|sourcing|format_presentation|other \
  --severity high|medium|low --target "<对象>" --finding "<问题>" \
  --root-cause "<初判根因>" --corrective-action "<已纠正动作>" --status corrected
```

- 当场已纠正的记 `--status corrected`；待处理留 `open`。
- 一条反馈一条记录，不要合并；finding 写问题本身，不贴敏感数据。
- **每次确认反馈（record 记录）后立即自动跑 review**（事件驱动，record.py 内置触发，无 cron）；review 做聚类/复发/高危单次提示。**复发≥2 或 high 级问题，review 报告提示后由 Rex 拍板**：收紧 P2 契约 + checker、加黄金 fixture、或沉淀 KB。助手不擅自改核心契约文件。
- 完整规范：`L2-infra/components/delivery-quality/README.md` + `SCHEMA.md`。


## 异常自动处置

### Gateway 重启安全铁律 ★★★（2026-10-27）

- **所有 agent / 脚本主动发起的重启，必须走**
  `L2-infra/components/gateway-safety/scripts/safe_restart.sh`（它先跑 pre-restart guard）。
  ❌ 禁止裸调 `openclaw gateway restart`——会绕过 guard、可能打断进行中的压缩/关键工作。
- **Guard 判据**：`~/.openclaw/state/compaction-state.json`，由 `compaction-guard` hook
  （`hooks/compaction-guard/`，订阅 `session:compact:before/after`）维护。`running` 标记超 6 分钟视为 stale。
- **config-patch 触发的内部自动重启拦不住**（OpenClaw 无外部否决点；in-process hook 只能观察、无法 cancel）。
  对策：改 config 前手动跑 guard；能用热加载（如 compaction 设置）就不要硬重启。
- 事故记录：20:15/20:54 多次 compaction 180s 超时；21:15 扫描器把一次超时重复计数 5 次并裸调 restart 自杀式重启。已修：timeoutSeconds=300 + 按分钟去重 + 重启走 guard。

### Node 运行时升级 + 重启恢复语义红线（事故 2026-12-03，node 26.7.0→26.14.0）

- 现象：`brew upgrade node` 会**级联升级整条依赖闭包**（openssl/icu/ffmpeg/deno/simdjson…，20+ bottle，ghcr.io 下载慢，轻松 >10min）。被后台 timeout SIGTERM 中断后，旧 node(26.7.0) 的 dylib（`libsimdjson.33.dylib`）已被新版替换删除 → gateway 主进程还活着、能回消息，但 **exec worker 全部 spawn failed**（`dyld Library not loaded`）。
- **根因 1（升级工序）**：node bottle 装好≠依赖闭包装完。Always node 升级：① `HOMEBREW_NO_AUTO_UPDATE=1 brew upgrade node` 用足够长后台超时跑完；中途被 SIGTERM 后必须先 `brew missing node` + `ls Cellar/node` + 确认 `/opt/homebrew/bin/node` 已 link 新版且能 `-e` 执行，再重启；② 升级到重启之间存在「exec 已断、gateway 未重启」危险窗口，属预期。
- **根因 2（重启为何没「拉起会话汇报」）——语义误解，不是故障**：
  1. `gateway.restart`（SIGUSR2 safe restart）是**调度式**：收到信号不立即重启，要等当前 in-flight turn drain 到安全点。本次 21:52 调重启，因在途 run(`c6dc6f61`) 还在跑（exec 全失败 + 模型重试），直到 **21:58:54 才真正收到 SIGUSR2**，延迟 ~6.5min。
  2. 重启时在途 turn 被标记 `restart-abort`/`agent run aborted for restart`——**不自动续跑、不自动补发消息**。
  3. `[restart-resume] main resumed=1` 恢复的是 **agent 可接收消息/会话状态(DB resume)**，不是「自动把上一轮没说完的话发出去」。重启后须等下一条入站消息才重新激活 turn。
- **Never** 预期「重启后 agent 会自己回来汇报」——跨进程重启无法自动续写外发消息；要汇报就重启前先发，或重启后由入站触发/独立 automation 续。
- **本次裸调 `openclaw gateway restart` 属正当例外**：exec worker 已被断库打死，safe_restart.sh/guard 无法 spawn（shell 不可用），只剩 openclaw 工具通道；已先确认无在途压缩才走官方 restart。Always exec 可用时仍必须走 safe_restart.sh + guard，不放宽默认。
- 收尾：`brew missing node` 应无输出；旧 keg(26.0.0/26.7.0)已 unlink，择机 `brew cleanup node`（联网维护，另授权）。同 major(26.x) 升级 ABI `NODE_MODULE_VERSION=147` 不变，native 零风险；重启后必复查：node 版本、11 插件 listening、`belongs to agent`=0、HTTP 200。

### LLM Request Timeout 自动恢复
1. `openclaw gateway status` → 不健康则 restart
2. `curl` 测试 provider endpoint → 不可达则切 fallback
3. 会话上下文 > 80% → `/compact` 或 `/reset`
4. 重试原任务

### Cron 错误自动处置
1. `openclaw cron runs <id> --limit 3` 查看错误
2. Connection timeout → 手动重跑
3. 脚本错误 → 修复后重跑
4. 连续 3 次失败 → 通知 Rex

### 防死循环机制 ★★★
- **3 次失败即停**：同一 tool 调用连续失败 3 次 → 立即停止，换替代方案
- **禁止无限重试**：绝不重复执行相同操作超过 5 次
- **换路径**：失败后换 tool、换方案、问 Rex
- **记录教训**：将死循环原因写入 AGENTS.md 或 skill

### 上下文过大处理流程
当提示 `⚠️ Context is too large and auto-compaction could not recover this turn`:
- 第一步：尝试 `/compact` — 让 AI Agent 原生压缩上下文，保留必要对话
- 第二步：如果 `/compact` 后仍然超出阈值，尝试 `/reset` — 清理会话内部状态，但保留 transcript 历史
- 第三步：如果 `/reset` 后仍然超出，直接执行 `/new` 启动全新干净会话，工作进度不会丢失
- 自动压缩失效的根本原因：大段注入的元数据被保留策略保留，累积后仍超过阈值
- 新会话会重新加载必要上下文，token 回到安全水位

### 统一扫描入口
- 脚本：`L2-infra/scripts/error_handler/scan_errors.sh`
- 覆盖：cron 错误 + LLM 超时 + Provider 健康
- 输出：`memory/error-scan-latest.json`

## Heartbeats & Scheduled Maintenance

> 2026-09-09 更新：大部分巡检已迁移到独立 cron job。

### Cron Job 清单

| Job | 频率 | 产出 |
|---|---|---|
| 错误扫描 | 每 2 小时 | `memory/error-scan-latest.json` |
| Provider 健康探测 | 每 1 小时 | - |
| 会话错误自动处理 | 每 2 小时 | `memory/timeout-recovery.log` |
| 每日观测摘要投递 | 每天 23:50 | 每日摘要 |
| 会话生命周期管理 | 每天 02:00 | - |
| 内存维护 | 每周一 10:00 | `memory/memory-maintenance-latest.md` |
| 仓库健康检查 | 每天 09:00 | `memory/repo-health-latest.md` |

**设计原则：** 巡检全部 cron 化；只生成报告不自动修改核心文件；有 action 需求的走 wecom 通知。

### Heartbeat 剩余职责
1. 紧急主动通知
2. 快速响应轮询（检查 current-task.md）
3. 临时主动工作（整理文档、提交代码等轻量维护）

**Stay quiet (NO_REPLY) when:** 没有需要主动说的事；夜间 23:00-08:00（非紧急）；cron 已覆盖的检查项。

### Memory Maintenance（自动化）
每周一 10:00 自动运行，产出最近 7 天 daily notes 统计、决策提取、用户偏好变更识别。脚本只读，需人工 review 后手动更新。

## Make It Yours

This is a starting point. Add your own conventions, style, and rules as you figure out what works.

## Related

- [Default AGENTS.md](/reference/AGENTS.default)
- [Scheduled tasks vs heartbeat](/automation#automations-vs-heartbeat)
- [Heartbeat](/gateway/heartbeat)

## 资产检索前置铁律 ★★★（2026-11-10，FB-20261110-02）

> Rex 批评：我每次先自己造，等他提示才转向复用已有资产。这是元能力缺陷。

- Always 开工第一步：**穷尽检索已有资产**（memory_search + 知识库 + `find`/`grep` 全仓 + 对应 SKILL.md），
  把「复用既有组件/模板/脚本」当**默认动作**，证明不可复用后才新建。
- Never 未盘点就先写自实现（auth/client/取数器/渲染器/PPT 引擎等）。
- Always 新建任何模块前，先自问：这个能力仓库里是否已存在？是否有 L2/L3/L4 组件或 skill 已提供？
- 检索结果（找到了什么、为何不可直接复用）要在动手前能一句话说清。
<!-- observed: 2026-11-10 | status: active -->

## task_tracker v1.2 已根治（2026-11-10，FB-20261110-03 修复完成）
- 存储已迁移 `memory/tasks.db`（SQLite，按 task_id+session_key 隔离，条件 UPDATE 归属强校验）；
  单文件 `memory/current-task.md` 已停用（改名 current-task.legacy.bak.md 保留证据）。
- Always 调 task_tracker 命令：start 必带 `--session-key`；update/complete/increment-fail 必带 `--task-id` + `--session-key`；归属不匹配将 exit 2 拒绝。
- 跨会话巡检（lane_d / check_and_retry）已改为按 session 维度读 `tasks.db`，不再读全局单文件。
<!-- observed: 2026-11-10 | status: active -->

## pre-commit hook auto-add 也是跨会话污染源 + 隔离 index 提交法（2026-11-10）
- 实证（非推测）：`git commit -- <pathspec>` **挡不住 pre-commit hook 内部的 `git add`**；
  hook 强 `git add` 的文件（如它自动重生的 `docs/architecture/01-asset-inventory.md`、
  `docs/knowledge-base/INDEX.md`）照样进 commit。别的会话留下的相关未提交差异会被 hook
  强行带入下一个任何人的提交 → 第三类跨会话污染（前两类：全局 current-task.md、共享 index）。
- Always 需严格只提交本任务内容、且共享 index/hook 状态不可信时，用**隔离临时 index**；
  首选权威工具 `safe_commit.py`（内置**统一门禁预检**，见下节），其内部即隔离 index + plumbing；
  手工路径为：
  ```bash
  BASE=<最后干净点>; TMPIDX=$(mktemp -t cleanindex).idx
  GIT_INDEX_FILE=$TMPIDX git read-tree "$BASE"
  GIT_INDEX_FILE=$TMPIDX git add -- <只列自己的路径>
  python3 L2-infra/components/config/asset_gate.py --mode paths --paths-file <清单>  # 统一门禁手动补跑
  TREE=$(GIT_INDEX_FILE=$TMPIDX git write-tree)
  NEW=$(git commit-tree "$TREE" -p "$BASE" -m "<msg>")
  git update-ref refs/heads/main "$NEW" "<old-main>"   # old-value 守卫
  git read-tree "$NEW"                                 # 同步共享 index，不触 working tree
  ```
  全程不碰共享 index、不跑会 auto-add 的 hook；门禁不丢。
- Never 因 hook 是「系统托管文件」就默认把它 auto-add 的内容当本任务内容——提交后必用
  `git show --stat HEAD` 核对实际文件清单（`diff --cached` 在临时 index 口径下可能误导）。
<!-- observed: 2026-11-10 | status: active -->
- Always 隔离 index 提交时**逐条显式列出路径**，禁止 `git add -- $FILES` 变量展开：**zsh 不做变量分词**，会把整串当成单个 pathspec → 静默 `git add` 失败、`commit-tree` 产出**空提交**（事故 2026-11-18：`b0c3512` 空提交，幸未推送）。提交后必查 `git show --stat HEAD` 非空。
- Always `git read-tree "$NEW"` 同步共享 index 前**必须先 `unset GIT_INDEX_FILE`**，否则只更新临时 index，共享 index 落后一个提交 → 工作区显示假 `D`/`MM`（磁盘文件完好，勿 `checkout` 还原）。
<!-- observed: 2026-11-18 | status: active -->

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

## 会话清理红线（事故 2026-11-11，FB：未归档空闲会话被批量剪枝）
- **手动归档的唯一权威信号 = `archivedAt` 非空**（通常伴 `archiveReason=manual`/`stale-dashboard`）。
  `status=done/failed` 只是「一轮跑完待输入」的**正常空闲态，绝不是可清除信号**。
- **真凶**：内置 `session.maintenance` 默认 `mode=enforce` + 历史命令
  `openclaw sessions cleanup --enforce --all-agents`，会按年龄自动剪枝**未归档**会话。
  合法模式仅 `enforce|warn`（无 report/off）；已永久改为 **`warn`**（只警告、不自动剪枝，源码
  `if (maintenance.mode !== "enforce") return`）。
- Always 任何会话清理脚本：未归档（`archivedAt` 为空）一律不删，只删显式归档项。
- launchd 跑 CLI 脚本必须先解析 `openclaw` 绝对路径（`shutil.which` 兜底），否则 PATH 缺失静默崩溃。
- OpenClaw 无官方 undelete：恢复 = 从删除前快照把 `session_nodes` + transcript 等 10 张
  实体表精确合并回活库（不整库还原），新行 `entry_valid=0` 需经 canonical 校验后置 1。
<!-- observed: 2026-11-11 | status: active -->

## stale 误杀根因与长任务纪律（事故 2026-11-17，FB-20261118-01）

**事故**：11-17 两次 reply run 被判 `Reply operation expired as stale` 强杀，最长一次空转 2h10m53s。

**根因链（实证，非推测）：**
1. `recordActivity()` 只在**工具开始/工具结果/事件**触发，**工具执行期间不记进度**；
   `RUN_STALE_TAKEOVER_MS=6e5`(10min)、`BLOCKED_TOOL_CALL_ABORT_FLOOR_MS=9e5`(15min)。
   → 一个长命令跑 2h，`lastActivityAtMs` 停在 2h 前 → 必判 stale。
2. 叠加会话**上下文溢出**（242572 vs 预算 242144），且恢复链全断
   （`compactionAttempts=0`、`toolResultReducibleChars=0`）→ 模型回合 precheck 必败，
   **不可能推进** = 空转本质。
3. 环境共犯（独立隐患）：macOS Clamshell Sleep 全天 55 次
   `host timing gap detected: process was frozen ~Xms`，冻结期同样不更新活动时间 → 人为制造 stale 误判。

**纪律（Always）：**
- Never 在**已溢出或压力 critical** 的会话里起任何长任务。先 `/reset`/拆会话，再干活。
- Always 长 pytest/构建：**分块**（每块 < 6min）+ 落盘 `/tmp/*.log` + 每块有明确结论；
  禁止单块整跑（11-17 整跑被回收 5 次，全是无用重跑）。
- Always 长任务先 `task_tracker start` + 每块后 `update`（phase/step-index/progress），
  **让用户随时能看到状态**；禁止"凭空跑而不自知"。
- Always 判活以 `ps`/落盘日志为准；上下文里的 "Active exec sessions: none" 快照**不可信**（11-18 四次误报）。
- 收到「继续」时先 `process(action=list)` + `ps` + 读落盘日志核对，**不盲目重跑非幂等命令**。

**可选缓解（需 Rex 拍板）：**
- ~~`diagnostics.stuckSessionAbortMs` / `stuckSessionWarnMs` 调大阈值~~ ❌ **2026-11-18 查证作废**：该配置键不存在。
  - `RUN_STALE_TAKEOVER_MS=6e5` 是 `dist/diagnostic-run-activity-*.mjs` 的**硬编码常量**，无 env/配置覆盖。
  - `stuckSessionAbortMs` 仅存在于 QA 诊断模块（env `QA_DIAGNOSTIC_STUCK_SESSION_ABORT_MS`，且需 `OPENCLAW_QA_PARENT_PID` 存在才生效），**非生产可用**。
  - → **阈值不可调**；唯一可靠缓解 = 本节「纪律」+ 下方电源项。
- 接电源 + `disablesleep` 消除睡眠冻结（治本环境项）。
<!-- observed: 2026-11-18 | status: active -->

## skill-sync 镜像红线（事故 2026-11-18，FB：sandbox skills 被同步删除）

**现象**：sandbox `skills/ones-browser-export/` 下 `scripts/oa_workflow_ones.py`、
`references/oa-workflow-fields.md` 变成 `D`（工作树删除），但 HEAD `425599f` 里仍在。

**根因（实证）**：sandbox 的 `skills/` 是 OpenClaw `workspace-skill-sync` **单向镜像**，
**不是** git 工作树：
- 源 = `L2-infra/skills` + `L3-business/skills` + `L4-proprietary/skills`（`openclaw.json` → `skills.load.extraDirs`）
- 目标 = `<sandbox>/skills`，`dist/workspace-skill-sync.runtime-*.mjs` → `syncWorkspaceSkills()`
- 逻辑：比对 `skills/.openclaw-sync.json` 的 `skillsVersion`/`skillRootsFingerprint` → 不符即
  **先删目标目录**（`fsp.rm(childPath,{recursive:true})`）**再 `fsp.cp` 权威源**；
  `shouldSyncSkillPath` 只排除 `.git`/`node_modules`，**放行 scripts/references**。
- 触发点：任意 agent 会话启动/同步时（日志 `[skills] Skipping invalid skill` 同一时刻可见）。

**结论**：只提交/只落在 sandbox 的 skill 文件 = **必然丢失**；权威源没有 = 下次同步就删。
`git log`/`reflog` 查不到删除（删除不产生 git 提交），只能靠源-目标比对与同步源码定位。

**纪律（Always）：**
- Always 新增/修改 skill 内容，**先写权威源**（`L4-proprietary/skills/<name>/…`），再同步/使用；
  sandbox `skills/` 只读，**禁止**当作编辑目标。
- Always 提交前确认主仓（`/Users/bangcle/.openclaw/workspace`）权威源已含该文件；
  提交后核对 `git show --stat HEAD` 实际清单。
- 镜像已回拷权威源后，sandbox 里同名文件是**副本**；发现 `D`/`M` 不要 `git checkout` 乱还原，
  先比对权威源与 sandbox 内容，再以权威源为准。
- 主仓 hook（`pre-commit`）会 auto-add，**严格只提交本任务内容仍须用隔离临时 index**
  （`GIT_INDEX_FILE=$TMPIDX git read-tree/write-tree/commit-tree` + `update-ref` 守卫）。
<!-- observed: 2026-11-18 | status: active -->

## 已登录客户端只读红线（gateway-owner 2026-11-24 明令，最高优先级）

> 通过本机已登录的**企业微信 / 微信**（及同类 IM 客户端）做 AX/GUI/自动化时，
> **严格只读不写**。这是 owner 当面下的硬红线。

- **Never** 通过 AX/模拟输入等任何方式向企微/微信**发送消息**或触发发送（回车、点发送按钮、`AXUIElementPerformAction`）。
- **Never** 合成鼠标点击/键盘事件（`CGEvent`/`CGEventSource`/`.post(tap:)`），
  也不得 `AXUIElementSetAttributeValue` 给输入框写值、不得模拟键入/粘贴/切换会话/开关任何 UI。
- **Always** 只允许 `AXUIElementCopyAttributeValue` 系列**只读 Get**；切会话由**人工手动**操作，程序不得代点。
- 唯一允许的网络出口（如 webhook 导出到**自有**端点）默认必须关闭（`webhook_url=null`），且方向只能是「读出」，绝不是向 IM 写入。
- 机器门禁：`L2-infra/components/wecom-ax-collector/tests/test_02_readonly_guard.py`
  静态扫描引擎源码，出现任何点击/键盘/设值/PerformAction API 即测试失败。
  新增/修改该引擎必须保持此守卫通过；例外须 owner 书面授权，且不得放宽默认。
- 适用范围：企业微信、微信，以及任何用 owner 真实身份登录的 IM/社交客户端。
<!-- observed: 2026-11-24 | status: active -->

### 隔离 index 临时文件路径红线（事故 2026-12-12，空树 dangling commit 幸未落地）
- 现象：隔离 index 提交时用 `TMPIDX=$(mktemp -t oa-v115-idx.XXXXXX)`，随后 `export GIT_INDEX_FILE="$(ls -t /tmp/oa-v115-idx.* | head -1)"`——**macOS `mktemp -t` 把文件落在 `$TMPDIR`（/var/folders/…），不在 /tmp**；glob `/tmp/*` 取空 → GIT_INDEX_FILE 为空串 → `git write-tree` 对**空 index** 产出**空树**，`commit-tree` 生成一个 parent=HEAD 但**不含任何文件**的空提交（426245a）。幸在 `update-ref` 前拦截，HEAD/main 未动，对象无引用待 GC。
- 根因：① 用 glob `/tmp/*` 去猜 mktemp 的落盘路径（跨平台失效）；② `export GIT_INDEX_FILE=空串` 时没有先断言非空就继续；③ 空树提交与「无改动提交」的差别没在 write-tree 后立即校验。
- Always 隔离 index 的临时路径**必须用 `$PWD/.git/<固定名>$$.index`**（同仓库内，绝对可控），禁止 mktemp+glob 猜路径。
- Always `export GIT_INDEX_FILE` 后**必须先断言非空**（`: "${GIT_INDEX_FILE:?}"`）再 read-tree/add。
- Always `write-tree` 后**立即校验**：`TREE != $(git rev-parse HEAD^{tree})` 且 `git ls-tree -r $TREE` 含本次新增文件，缺一即停；`commit-tree` 前再验一次 `git ls-tree` 非空。
- Always `update-ref` 必须带 old-value 守卫（`git update-ref refs/heads/main $NEW $OLD`），main 被并行会话移动即失败停手。
- 验证口径：提交落地后必跑 `git show --stat HEAD` 核对文件清单 + `git status --short` 确认其他在途原样。
<!-- observed: 2026-12-13 | status: active -->

### 压缩后跳过资产盘点重复建设红线（事故 2026-12-21，OA/ONES 采集）
- 现象：会话被压缩 102 次后，照着交接摘要「collect_contract_ledger_xlsx 没打通」直接动手，自建 11 个 tmp 探针 + 大改 `iam_auth._fetch_email_captcha`/`oa_collector`/`ones_collector`（153+/33-），还把账号打进 IAM 验证码风控（15:29-15:45 六次完整登录）。
- 真相：能力 2026-11-17 commit `5a97a0b`（owner 本人提交）就已闭环并实测——`iam_auth.login_iam()` 已内置二步验证 IMAP 自动取码注入；`collect_contract_ledger_chrome()` 已实测 OA 台账 11523 行；`collect_months_batch()` 已用 BrowserBatch 专用 CDP Chrome（profile 持久、登录 ≤1，不碰 owner 本机 Chrome）；ONES 40 列已有 `v2/ones_exporter.py`。
- 根因：把压缩摘要里的「待办/未打通」当成事实，没先 `git log -S` / 读 HEAD 已验证函数 / 盘点既有资产，重复造轮子 + 走错入口（一次性 Playwright 而非 CDP 批量入口）高频登录触发风控。
- Always 压缩恢复后、动任何采集/自动化代码前，**先盘点既有资产**：`git log --oneline -S<关键函数>`、`grep -rn "def "` 找已验证入口、读最近 feat 提交，确认能力是否已闭环；先复用，确认缺失才新增。
- Always IAM/OA/ONES 登录类采集**只走 `collect_months_batch`/BrowserBatch CDP 专用 profile（登录 ≤1）**，禁止用一次性自建 Playwright 反复完整登录（必触发验证码风控）；风控后立即停手等待（10-30min），禁止高频重试。
- Never 把会话摘要/交接里的「TODO/未打通」直接当事实下结论并动手——必须用 git/代码实测复核。
<!-- observed: 2026-12-21 | status: active -->

### 微盘下载端点/风控红线（事故 2026-12-23，batch_down -28092）
- 现象：按旧 STATUS 记的「webdisk/download?func=1 下载需 captcha_ticket」反复打，全 401；把「func=2 batch_down」当下载接口。实际拿不到文件、还白耗验证码尝试。
- 真相（CDP 实抓 + 逆向 renderer.b37bb12.js）：真实链是
  ① `POST /diskauth/get_auth_info` func=5（权限）→ ② `POST /webdisk/download` func=2（**仅垃圾检查 is_ban，非下载**）→
  ③ `POST /diskfile/batch_down` func=1&file_ids=（**真正下载接口**，返回 url_items/url + cookie_name/cookie_value，前端 iframe 触发下载）。
  三者均需 `?sid=<wedrive_sid cookie>&r=<rand>`，form 编码（qs arrayFormat=repeat），不是 JSON。
- Always 动微盘/企微任何「下载/接口」前，**先读页面 renderer JS 里对应 API 定义 + CDP 抓真实请求链**，
  别信旧 STATUS 的端点/参数结论；401 多半是端点/方法不对，不是登录失效（cookie 实测有效期到 12-28）。
- Always 风控码（-20003 / -28092 / -9410）出现即**停手冷却**：只跑零交互只读探针（solver/wd_cooling_probe.py，
  launchd 每 1h + 内部 50min 节流），**绝不高频重试 verify、绝不批量**；ret=0 才小批量（≤10/窗口，20-35s 间隔）续传。
- Always 任务资产必须三处登记才算闭环：`~/Library/LaunchAgents/` + `scheduler-guard/LaunchAgent/` 模板 + `manifest.yaml`
  （本次 ai.openclaw.webdisk-probe 三处齐备，kickstart 实测）。
- Never 把「webdisk/download func=2」当下载接口；它只返回 293B spam_info。
<!-- observed: 2026-12-23 | status: active -->

### ONES 提前调入必看「履约状态 + 异常/变更备注」红线（事故 2026-12-27，#1 高估本年确收）

- 现象：BDMS 五段④「提前调入」（adjust_early）判定**只看 `est_deliver` 预估交付日期落本年内**，
  完全没用已读入的 `OnesRow.status`（履约义务状态）与 `exception_note`（履约项异常/变更备注）。
  202611 共 175 行 / 691.96 万被调入本年，其中 55 行 / 216 万 ONES 状态仍「义务已拆分」（未开工），
  102 行（58%）预估交付日已早于当天却仍未交付；带异常备注仍被计入本年 31 行 / 112.82 万。
- 根因 1：`_cancel_or_delay` 的关键词表按想象措辞写（取消|终止|不执行|作废|暂缓 / 延期|推迟|顺延|延迟），
  但 ONES「履约项异常/变更备注」字段真实取值**只有两个固定枚举**：
  **`履约项交付异常`（全量 569 条）、`履约项验收异常`（216 条）** → 真实数据下旧正则 100% 漏判。
- 根因 2：调整准入只信计划日期，未把「履约义务状态」「异常备注」作为准入/降权信号。
- Always 任何「财报无 / ONES 有」的本年调增（提前调入、年内重排）**必须同时输出三列供人工审核**：
  ONES 履约义务状态、履约项异常/变更备注（交付异常/验收异常）、计划交付日是否已过期仍未交付；
  匹配 ONES 枚举/状态必须以**真实导出 CSV 全量取值分布**为准，禁止凭想象措辞写关键词。
- Always 命中「交付异常/验收异常」或状态属于早期未交付（义务已拆分/实施进行中）的行，
  **本轮（2026-12-27 owner 拍板）不强制排除**，照常计入但**必须单独标记进人工审核清单**，
  不得静默混入正常调入金额；后续是否强制剔除需 owner 再拍板。
- Never 把「计划交付日期落本年内」单独作为本年可确收的充分条件——收入确认看控制权转移/验收，不看计划。
<!-- observed: 2026-12-27 | status: active -->

### 人工审核反馈通道与时效留痕红线（2026-12-27 owner 指令）

- 现象：#1 提前调入清单需 owner 人工审核，但缺「怎么反馈、反馈日期如何留痕」的通道 →
  只靠聊天正文反馈会丢上下文、无法机器读取、无审计日期。
- Always 人工审核反馈**必须走可复算的结构化通道**，禁止只靠聊天/口头：
  反馈表 `data/manual_verify/#1_ONES提前调入_202611_175行_人工反馈.xlsx`
  （sheet「提前调入人工反馈」，绿色待填列：`人工审核结论` / `反馈日期` / `反馈人` / `备注/原因`）。
  读取器 `bdms/tools/collect_manual_verdict.py`（只读不改反馈表，输出 JSON：结论分布+金额+反馈日期）。
- Always 反馈表**必填「反馈日期」**（YYYY-MM-DD）+ 结论枚举
  `确认计入本年 / 剔除本年 / 转人工再核 / 待议`；有结论无日期、日期格式异常一律告警。
- Always 人工反馈**有时效性**：结论按「反馈日期」记录留痕（写入 memory + 重算结果），
  过期或账期变动后须重新确认；不得把旧反馈静默沿用到新账期。
- Always 未填写行**默认按现状计入**（2026-12-27 owner 拍板：本轮不强制排除）；
  仅「剔除本年」会改变五段④提前调入与全口径合计；「确认计入本年」后续重算锁定不再动。
- Never 用脚本改写 owner 手填的反馈表（只读解析）；重算口径变化须另出结果文件，不覆盖反馈原件。
<!-- observed: 2026-12-27 | status: active -->


### 自有能力先查再喊人红线（事故 2026-12-27，ONES 重取）

- 现象：owner 要求"重新获取 ONES 最新数据"，我看到日常 Chrome 无已登录 ONES tab 就停下喊 owner 手动登录；
  实际上仓库里**早有完整自动化资产**：capability `ones-export` / `ones-auth`
  （`delivery_center.v1.collectors.ones_collector.collect()` 端到端：cookie 池→headless 登录→view 直跳→导出），
  secrets `ones.basic` 凭据齐全，Playwright chromium 已缓存。owner 一句"为什么每次都要我提醒你查自己的能力"。
- 根因：① 只读了 skill 顶部"前置：Chrome 已登录"就放弃，没读全、没查 capability-registry；
  ② 把"日常 Chrome 没登录"误当成"无法登录"，忽略了 headless `login_ones()` 这条全自动通道；
  ③ 遇到外部数据获取受阻，第一反应是升级给人，而不是穷尽已有资产。
- Always 任何"需要某系统数据/外部操作"的任务，**动手前先查自有能力**，穷尽后才允许喊人：
  1. `capability_registry.py --query <关键词>`；2. `skills_read` 读完整 skill（含备用方案/脚本）；
  3. 对应 collector/auth 模块的端到端入口与 secrets 凭据；4. 已缓存的运行时（浏览器/cookie/storage_state）。
- Always ONES 取数标准通道（无需 owner、无需日常 Chrome）：
  `cd L4-proprietary/components/delivery-center && PYTHONPATH=src .venv/bin/python -c "from delivery_center.v1.collectors import ones_collector as oc; print(oc.collect('2026周报-签约项目统计'))"`
  —— collect 的 filter 参数必须传**全称**（命中 view_id 直跳），传短名（如 "sign"）会掉进脆弱 UI 导航而失败。
  导出原始文件名带前缀，需 cp 成 bdms 识别的 `~/.openclaw/data/ones_exports/签约项目统计_YYYYMMDD.csv`。
- Never 把"我没看到现成入口"等同于"做不到、需要人"；喊 owner 手动操作前，必须能说出已穷尽哪些资产、各自为何不可用。
<!-- observed: 2026-12-27 | status: active -->

### 拍脑袋红线：先查系统资产再下结论（事故 2026-12-28，OA 通道误判）

- 现象：§3 真实验证时 OA contract_items 通道失败，未查已建成资产就下「环境态、留重试口子」结论；
  owner 二次批评「你自己实现过无数次的功能，且已经完整建设完成的资产，你现在和我说有风险？你是咋判断的」。
- 根因：① 遇到能力性问题第一反应是自造临时探针瞎试（4 条路），而不是先查 registry/capability 资产清单
  与已建成启动器；② 把「headless 新建 context 建不起 SSO」误当「通道不可用」，实际是绕开了持久 profile 通道
  （oa-live + CDP 9333 + BrowserBatch 批处理）；③「风控风险」属无证据拍脑袋，未引用任何实际触发记录。
- Always 任何「能力不可用/失败/需人工」结论前，必须先穷尽系统已建成资产：
  1. `capability_registry.py --query <关键词>`（browser-isolated-chrome / browser-automation / delivery-center）；
  2. `L2-infra/components/browser-automation/scripts/ensure_chrome.py`（幂等拉起 oa-live profile + CDP 9333）
     与 `browser_session.py`（BrowserBatch 批处理会话：引用计数+单飞+持久登录态）；
  3. 持久 profile `~/.openclaw/data/chrome-profiles/oa-live`（登录态持久化，绝不新建临时 context 绕开它）；
  4. 对应 collector 的**批处理/真实 Chrome 通道**（collect_months_batch / collect_contract_ledger_chrome），
     不止看 headless 简化入口；
  5. memory/ 与 docs/ 里该资产的验证记录（谁、何时、怎么成功的）。
- Never 在未查资产清单与启动器前，把「通道不可用」定性为环境态/缺陷/需要 owner 手动操作。
- 上报「能力故障」必须附「已查资产清单 + 各自状态」证据，否则视为拍脑袋。
<!-- observed: 2026-12-28 | status: active -->

### OA Cube 通道铁律：禁止 headless 直跳 cube，必须复用 oa-live 点 OA 卡片 SSO（事故 2026-12-29）

- 现象：12-28 排查 OA 分项采集失败，误判「headless 通道不可用、需 owner 配合」；实际根因是**绕开已建成的 BrowserBatch oa-live 持久会话（CDP 9333），用 headless 全新 context 直跳 cube**，拿不到 OA 域 OAuth2 token → cube 表格恒空壳。12-29 复用 oa-live 走「IAM 登录（IMAP 自动取码）→ **点 OA 卡片跨域 SSO** → cube 233 → 点查询 → 点导出」后，全量 29748 行导出成功。
- 根因：① 把「headless 新 context 建不起 SSO」误当「通道不可用」，而非「必须复用持久 profile」；② 未先查 OPERATIONS-v1.0.md/memory 成功记录就自造探针。
- Always OA cube 采集/导出**必须复用 BrowserBatch oa-live 持久 profile（CDP 9333）**，链路固定为：
  `_login_iam` → **IAM 首页点「OA协同办公平台」应用卡片完成跨域 SSO**（拿 OA token 的关键步骤，缺此步 cube 恒空壳）→ `goto cube customid=233` → **点「查询」**（12-25 铁律，不点则 0 条）→ 点「导出」→ 轮询进度弹窗 → 下载。
- Never **禁止 headless 全新 context 直跳 cube** 取数/导出；禁止仅凭 Cube REST API 直连当主通道（12-22 起已失效：`dataKey is null`）。
- Always 导出必须**独占同一 page 句柄 + 保活轮询**（`watch_v2` 式）；关闭 cube tab 会中断服务端导出任务（第一次 29745 行任务因 tab 回收丢失，重导为 29747）。
- Always 解析 OA 非标准 xlsx 用 `_parse_items_xlsx()`（sharedStrings 空、单元格 `t="inlineStr"`，openpyxl 读 0 行）；真分项判据 = **产品服务编码非空 OR 分项金额非空**，合成 subkey `X{head_id}-{rowIdx}`（仅按编码会漏 12-22 的 23 行无编码有金额）。
<!-- observed: 2026-12-29 | status: active -->

### 复用资产红线：动手前必须查证已建成资产/历史记录/文档（事故 2026-12-28 二次）

- 现象：§3 OA 通道失败后，未查 memory/2026-12-25.md（当天成功链路记录就在那里）与
  OPERATIONS-v1.0.md，而是自造 5+ 个临时探针手搓登录，反复试 Cube API（12-22 已失效路径），
  高频刷二步验证码。owner 二次质问「已有的资产无法复用嘛？我怎么感觉每次都是在重新创建或者
  测试这个已有资产一样」「你应该足够聪明知道这些事情」。
- 根因：① 遇到失败第一反应是"自己打通"，而不是"查当天的成功记录/文档/资产清单"；
  ② memory/2026-12-25.md 白纸黑字写了成功链路（launch_persistent_context → IAM 一次验证 →
  点 OA 卡片跨域 SSO → goto cube 233 → 点查询 → 点导出 → 浏览器下载）和失效路径
  （12-22 起 Cube API 直连报「登录信息超时/dataKey is null」），我却把失效路径当主通道；
  ③ 没有把"查证已有资产"当作第一步，而是当作最后一步（失败后才查）。
- Always 任何"已有能力/通道/采集"相关任务，**动手前第一步**必须：
  1. `memory/<相关日期>.md` + `memory/.dreams/session-corpus/` 查最近成功记录（谁、何时、怎么成功的）；
  2. 组件目录的 `OPERATIONS/VERIFICATION/README` 文档查权威用法与已知失效路径；
  3. `capability_registry.py --query` / `01-asset-inventory.md` 查登记资产与启动器；
  4. 确认后再选通道；若确实无现成资产，才能新建并先写设计（先设计后开发）。
- Never 在未查证 memory/文档/资产清单前，自造探针或假设"通道失效"。
- Never 复用已知失效路径（如 12-22 后 Cube API 直连）当主通道；查文档确认当前可用路径。
- 判断标准：一次任务内出现第二个自造探针，即触发自查——停下来查 memory/文档，而不是继续试。
<!-- observed: 2026-12-28 | status: active -->

### 并发冲突预检红线：执行系统任务前必须先评估并行会话（规则 2026-12-29）

- 背景：盘点/整改类系统任务常与「BDMS系统建设」等并行会话共享同一工作区与 git index；
  并行会话即使写隔离 sandbox，仍可能在主仓有提交、改 registry、留未暂存改动。
  若不预检就执行写操作（改 registry、移目录、git add/commit），会撞 index、误采快照、污染对方在途工作。
- Always **执行任何系统级写任务前（改 registry/配置/代码、移/归档目录、git 提交、批量重命名），第一步必须做并发预检**：
  1. `sessions_list(kind=agent)` 查有无 `status=running` 的并行会话，记录其 label/key；
  2. `git status --porcelain` + `git log --oneline -3` 看工作区/HEAD 有无并行改动；
  3. 对**目标文件/目录**核对 mtime 是否晚于本任务基线（基线在任务开始时快照）；
  4. 区分并行会话写在哪：隔离 `~/.openclaw/sandboxes/`（不污染主仓）vs 主工作区（有冲突风险）。
- Always 评估类（只读盘点/扫描）虽不改文件，也要在报告里**标注快照时点 + 标注「建设中」的被评估资产**，
  其绑定度/计数结论注明「待该资产收敛后复核」，不把动态资产的快照当终态。
- Never 在并行会话活跃且可能写同一文件/index 时，执行 git 写操作或移动其目标目录；
  冲突无法排除时停手汇报，等对方收敛（提交/暂停）后再动，绝不擅改并行会话工作区或 index。
- 判断标准：任务对象是否被另一 running 会话引用/在途建设——是则先快照隔离 + 标注，写动作排到对方收敛后。
<!-- observed: 2026-12-29 | status: active -->

### 系统资产盘点·整改执行协议（2026-12-29 Rex 指示）

> 背景：系统资产盘点与整改曾因扫描口径不全、并行会话冲突、提交越界等问题反复迭代；Rex 要求「收尾后通知你，牢记这个执行过程」。以下为固化的长期执行协议。

- Always **盘点口径 = 三源合并**，不只用 workspace 仓：
  1. workspace 仓（git 版本化自建，`L0-L4 + hooks + plugins + scripts + prompts + .github`）
  2. 全局 `~/.openclaw/` 目录（全局 skills / plugin-skills / plugins / agents / bin / tools）
  3. `openclaw.json` 配置（启用的 plugins / skills.entries / hooks.internal / agents / bindings）
  任一源有、他源无的项单独出表，含**配置悬空检测**（enabled=true 但全局/仓内无落点 → `config_dangling`）。
- Always **官方/第三方 vs 自建分口径**：arkcli-*、npm 插件自带 skill、provider 插件标 `kind: native-runtime|third-party`，不混入自建资产统计；纯自建能力只计数 workspace 仓内我们自己的实现。
- Always **整改在「冻结窗口」连续串行执行**，前置条件四件套缺一不开窗：
  1. 无 running 状态的建设类并行会话（如 BDMS 等已提交/暂停）；
  2. `git status --porcelain` 干净，不属本整改的文件一律不碰；
  3. 共享文件（registry/01-asset-inventory/AGENTS.md）锁可获取、baseBlob=开窗基线；
  4. 记录开窗基线 commit 与时间，整改期间唯一写源。
- Always **值守分级，不一刀切**：Wave 1（元数据/文档 LEV-01~10）可自动连续；Wave 2（实测验证 LEV-11~16）在预定义决策点停等人；Wave 3（改名/重构 LEV-17~24）必须人工。形态 = 自动连续 + 预定义检查点暂停，不是全程无人也不是全程有人。
- Always **并行建设会话收敛 = 整改重评触发点**：BDMS 等在途会话收尾后，须先跑三源重对账 + 该组件绑定度重扫 + 覆盖率重跑，结论更新后再开窗，不带旧快照推进。
- Always 全程只用 `safe_commit.py`（隔离临时 index），逐条显式列路径，禁止 `git add -A` / `--no-verify`；每个 LEV 独立提交、独立可回滚，提交信息带 LEV 编号。
- Never 在并行会话未收敛时执行含共享文件改动的系统整改；Never 把仓内盘点当「全量」（必有盲区）；Never 跳过配置-落点对账（必有悬空项）。
<!-- observed: 2026-12-29 | status: active | source: Rex webchat 2026-12-29 17:58「我收尾后通知你，请牢记这个执行过程」 -->
