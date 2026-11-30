# 资产验收缺陷登记册（DEFECT-LEDGER）

> 来源：2026-11-20「全部补齐」验收中 29 份 VERIFICATION + 4 组件实测发现
> 规则：验收只记录不改代码；本登记册是后续专项修复的权威待办。修一项→改状态→回填证据。

状态图例：🔴 待修 · 🟡 修复中 · ✅ 已修(含证据) · ⚪ 验收为环境/外部(非缺陷) · 🔵 路线图(本就未实现)

## P0 — 真实代码缺陷（影响核心命令/门禁）

| ID | 资产 | 缺陷 | 修复方向 | 状态 |
|---|---|---|---|---|
| D-01 | system-governor | `governor.py report` 无参 `Path(None)` → TypeError 崩溃（SKILL 核心命令第 5 条不可用） | `--ledger` 缺省回退 `ledger.DEFAULT_LEDGER` | ✅ 已修 2026-11-20：无参 exit=0 读到默认账本；回归 50 passed |
| D-02 | bangcle-project-report | `render_report.py` 缺 `fetchedAt` 时产物无【已验证 时间戳】→ check_answer_contract BLOCK（真实 20261106 报告带 47 时间戳则 PASS） | render 缺真实取数时间时 **fail-closed exit=2**（不再产出空日期假章）；normalize/aggregate 透传 `completeness.fetchedAt` | ✅ 已修 2026-11-20：缺 fetchedAt exit=2 零输出；带真实时间戳 exit=0 日期正确；回归测试 4 passed（D-09） |
| D-03 | bangcle-project-summary | 台账 md 缺 `## 0. 溯源链` / `质量信号` 章节 → 契约信封 F4/F5 BLOCK | 台账模板补信封骨架（元信息/溯源链/质量信号/降级标注） | ✅ 已修 2026-11-20：模板补全后真实样例过 check_answer_contract **PASS exit=0** |

## P1 — 回归红项 / 文档与实现不符

| ID | 资产 | 缺陷 | 修复方向 | 状态 |
|---|---|---|---|---|
| D-04 | ocr-digitalization | `test_03_preprocess.py::test_adaptive_binarize` 失败（渐变图二值化 `arr.min()==255`） | 纯渐变图无高频结构，自适应二值化全白是数学必然（OpenCV 同款公式亦然）——**测试夹具不真实**，改用带黑白结构的 text_image | ✅ 已修 2026-11-20：test_03 21 passed，组件全量 113 passed |
| D-05 | ocr-digitalization | SKILL.md 把 `correct_ocr_errors` 列为 `ocr_engine` API，实际在 `ocr_backends.py`（引擎内叫 `correct_contract_text`） | ocr_engine 加 lazy re-export，文档即契约 | ✅ 已修 2026-11-20：`from ocr_engine import correct_ocr_errors` 实测纠错生效 |
| D-06 | model-scheduling / scheduler-guard | `session_cleanup.py` plist 未 loaded → audit inconsistent=1；SKILL.md 仍写「不一致 0」（口径过期） | `launchctl load` 该 plist | ✅ 已修 2026-11-20：load 成功，audit **inconsistent=0**（total=17 scheduled=16 unscheduled=0）；SKILL.md 口径已与实际一致 |
| D-07 | ontology-identity-gate | 聚合 `-k` 跨文件运行时 `test_tampered_signature_rejected` 受同进程 secret/缓存影响变红（单文件 18/18 绿） | 测试隔离 | ⚪ 2026-11-20 复验：聚合选择器 3 连跑 38 passed + 组件全量 175 passed **未复现**；VERIFICATION 记录为 flaky，暂缓处理 |
| D-08 | role-library | 声明 7 内置角色，实际仅 2 个角色文件，其中 1 个还非规定 YAML 格式 | 补 5 个角色 YAML + ui-designer.md 转 YAML | ✅ 已修 2026-11-20：8 个角色文件全 YAML 合规（7 声明 + ui-designer 扩展），frontmatter 六字段齐备 |

## P2 — 方法论型 skill 无自动化测试（非红项，工程债）

| ID | 资产 | 现状 | 状态 |
|---|---|---|---|
| D-09 | 5 个 L3 skill（project-report/summary/retrospective/obligation-summary/customer-profile） | 均无 `tests/` 目录，验收靠真实运行+手动步骤 | ✅ 已修 2026-11-20：5 个 skill 全补关键路径 pytest（模板实例化过契约闸门 / 报告骨架 + 6 指标铁律），18 passed |
| D-10 | dag-orchestrator | DAG 执行引擎未实现（SKILL 自身已标 `[ ]`）；定义层/模板达标，运行时未验收 | ✅ 已实现 2026-11-22：DESIGN-v1.0.md 评审通过后落地 `scripts/` 执行引擎（loader/graph/executor/artifact_store/state/runner/viz，graphlib+concurrent.futures 零依赖）；同日晚补齐 **4 个内置模板 YAML 定义块** + **agent 派发后端**（dispatch.py，可插拔，默认 openclaw CLI 真实派发）；`tests/` **34 用例全绿**（并行真实/变量传递/失败停下游/超时/契约门禁 fail-closed/Mermaid/派发 T14-T20）；真实运行 SKILL.md 示例 YAML success exit=0；SKILL.md 打钩、registry 补 runner.py+dispatch.py 入口、VERIFICATION 升级 v1.1 |
| D-12 | bangcle-project-report | 新增 `tests/test_render_fail_closed.py`（4 用例）：缺 fetchedAt fail-closed exit=2 + normalize/aggregate 透传 + 带时间戳渲染，防 D-02 复发 | ✅ 已修 2026-11-20：4 passed |
| D-11 | ones-browser-export | 仅离线契约验证，真实浏览器/OA 链路未验 | ⚪ 待有登录态/专用 CDP 时补 E2E |

## 环境性 / 外部（非代码缺陷，仅留证）

| ID | 现象 | 判定 |
|---|---|---|
| E-01 | bangcle-ppt visual 3 failed、fin-l4 visual 14 failed（127.0.0.1:18806 ERR_CONNECTION_REFUSED） | ✅ 已治理（2026-11-21）：共享基类加「服务缺失即 skip」前置守卫，服务未启动不再误报 fail（见修复记录）；功能测试 249/189 全绿 |
| E-06 | visual 套件跨组件**端口撞号**：L4 组件内 `tests/visual/test_pages.py` 四处 BASE 错乱（ppt→18806 无服务、fin→18801 撞 PPT、dc→18804 撞 FIN、oc→18803 撞 DC），L2 web-common 套件端口正确；服务起到权威端口时错乱套件打 404 | ✅ 已治理（2026-11-22）：4 个 L4 套件 BASE 对齐权威映射（PPT:18801/CISSP:18802/DC:18803/FIN:18804/OC:18805）；真实服务身份经 lsof+health+title 三方钉死；对齐后四套件 18 passed（此前 18 failed 全 404），6 个 skip 为 golden 首建非缺陷。**同日晚已去重（Rex 拍板）**：删除 6 组件 7 个 L4 重复套件（bdms test_pages/test_visual_dashboard、dc/ppt/oc/fin/cissp test_pages），保留 L2 聚合套件为唯一权威（唯一运行器 run-visual-tests.sh + 唯一 golden 库 + web-common DESIGN-DETAIL §6 声称）；合并 L4 独有覆盖到 L2（bdms error 404 页、ppt 真实模板路由 cover-light）；清理 10 张 L4 独有命名孤儿 golden（index/dashboard_view/master_data/revenue_compare/report_detail/coverage_gap/contract_list/contract_new/risk_rules/detail）；同步 CI glob、ui-designer.yaml、bdms README。去重后 42 tests collected、golden 0 孤儿。 |
| E-02 | system-health-check：bdms-web、llama-cpp-embedding Connection refused | ⚪ 真实服务未启动，三态判定正确 |
| E-03 | model-scheduling：deepseek 两模型 HTTP 402 | ⚪ 外部账户额度，脚本判定正确 |
| E-04 | product-manager-expert 检准 1 error：源文件缺失 | ⚪ 真实数据问题，按 SKILL 由维护者补录 |
| E-05 | product-kb/CDI 等 openpyxl/pydantic/PyPDF2 弃用告警 | ⚪ 依赖告警非失败 |
| D-13 | bdms/scripts 历史重复脚本归并 | 34 个 git 跟踪脚本，经只读分析聚类：A 组 ONES 导出 11、B 组认证诊断 9、C 组页面诊断 3、D 组 OA 导出 5、E 组企微/异常 3、F 组报告 2、G 组通用 1 | ✅ 已治理（2026-11-22）：**删除 30 个重复/一次性脚本**（A11+B7+C3+BC2+EF5+D2，git 历史可恢复，supersedes 谱系保留）；**保留 4 个待 Rex 拍板**（oa_export_playwright / oa_export_full / export_abnormal_osascript / start_wecom_chrome，被跨组件文档引用）；registry 幽灵路径已修（D-13 关联）。前置：detect_duplicates 只按文件名不查存在性→测试固定输入仍通过；pre-commit ACMR 排除 D；无代码 import 引用 |

## 修复纪律

- 每项修复必须真实运行验证（禁止读代码自认修好），回填命令+结果到本文件。
- 验收文档与登记册口径同步：修复后更新对应 VERIFICATION 的「遗留问题」。
- P0/P1 代码修复走 pre-commit 全门禁 + 显式 pathspec 提交（共享 index 有并行会话文件）。
- D-10 引擎类大改须先 DESIGN 评审，不在本批次顺手做。

## E-01 修复记录（2026-11-21）：visual 服务缺失 skip 守卫

**根因**：`web-common/tests/visual/base.py` 直接 `page.goto()`，预览服务未启动时浏览器抛 `ERR_CONNECTION_REFUSED`，被记成视觉回归 failed——但这是「环境未就绪」而非「页面回归」。

**改动**（共享基类，一处覆盖全部 visual 套件：ppt:18806 / fin:18801 / cissp:18802 / dc:18803 / oc:18805 / bdms:8000）：
- 新增 `ensure_http_service_available()`：导航前用 `socket.create_connection` 探测目标主机端口，**仅** `ECONNREFUSED` → `pytest.skip`；服务在监听（哪怕返回 4xx/5xx）、超时、非 http URL 一律不 skip，交后续真实浏览器/像素校验暴露，不用 skip 掩盖产品缺陷。
- `assert_visual_match()` 在 `goto` 前调用该守卫。

**验证（真实运行）**：
- hermetic 单测 `tests/visual/test_service_guard.py`（3 用例：关端口必 skip / 在监听不 skip / file:// 绕过）：**3 passed**。
- 真实 ppt visual 套件（18806 无服务）：改动前 3 failed（ERR_CONNECTION_REFUSED）→ 改动后 **3 skipped**。
- 全 visual 聚合跑（`--import-mode=importlib`，绕过既有同名 test_pages.py 收集冲突）：服务在的套件真实执行像素对比；无服务的 skip。聚合中 18 failed 经逐一定位**全部是 404（E-06 端口撞号），无一例 ERR_CONNECTION_REFUSED 误报**，反证守卫语义正确。
- 非 visual 功能测试不受影响（守卫只在 VisualTestBase 内）。

**文件**：`L2-infra/components/web-common/tests/visual/base.py`、`L2-infra/components/web-common/tests/visual/test_service_guard.py`（新增）。

## 修复记录（2026-11-20 批次）

| ID | 验证证据 |
|---|---|
| D-01 | `governor.py report` 无参 exit=0 输出默认账本；system-governor 回归 50 passed in 12.60s |
| D-02 | 缺 fetchedAt：exit=2、stdout 0 字节、stderr 报 missing fetchedAt；带 fetchedAt：exit=0、报告含【已验证 2026-11-20|…】 |
| D-03 | 模板样例过 `check_answer_contract.py`：2 处时间戳、全部硬性项通过、PASS exit=0 |
| D-04 | `test_03_preprocess.py` 21 passed；ocr 组件全量 113 passed in 0.22s |
| D-05 | `from ocr_engine import correct_ocr_errors` 实测 `合同产晶数量→合同产品数量` |
| D-06 | `launchctl load` exit=0；`audit.py --json`：total=17 scheduled=16 unscheduled=0 **inconsistent=0** |
| D-07 | 聚合 `-k` 3 连跑 38 passed；组件全量 175 passed in 4.13s（未复现，标记 flaky） |
| D-08 | 8 个 YAML 角色文件 frontmatter 六字段全齐，无非 YAML 残留 |
| D-09 | 5 skill 关键路径测试 18 passed in 0.30s（project-report 4 + summary 3 + obligation 3 + customer-profile 3 + retrospective 3 + 交叉） |

---

# 长期项总清单（2026-11-27 盘点）

> 来源：2026-11-27 全仓只读取证（task-20261127-arch-audit-fix）。本表是「之前提过的所有长期项」的**单一事实源**，与上方 D-/E- 缺陷账本互补（此处多为决策项 / 工程债 / 口径核验，非单点代码缺陷）。
> 状态图例同上。Owner 列「待定」= 需 Rex 拍板归属；证据均为实测，未核实项归入 D 类并标明待核实点。

## A 类 · 待拍板才能动（决策项）

| ID | 事项 | 现状（实测证据） | 需 Rex 拍板 |
|---|---|---|---|
| L-A-01 | Q-2 意图基准集 20 条定标 | `docs/architecture/intent-benchmark-20-calibration.md` 已备 20 条 + 理由，最终 YAML fixture **未生成** | **B-1**（customer-rectification-report 是否算 retrospective 竞品）、**B-4**（system-governor vs dag-orchestrator）、**B-7**（统一入口是否应优先于底层组件）、**A-4**（wecomcli-contact 走自建还是同名 plugin） |
| L-A-02 | 会话中断根因修复 | 压缩截断为主因：日志 13 次 `compaction-safeguard`（多为 `loss=summary-tail`）；`postCompactionMaxChars=40000` 偏小。另有「发消息挤掉维护压缩」（`Session maintenance yielded to a foreground turn`）、子代理超时（`b87fcbb9…` / `af5af78e…` TimeoutError）、transcript 抢写（`SessionTranscriptWriterClaimReboundError`） | ✅ 2026-11-30 已执行（Limin Ren 授权）：`postCompactionMaxChars` 40000→96000（备份 `~/.openclaw/openclaw.json.bak.20261130`，JSON 校验通过）；`keepRecentTokens` 上调与 transcript 按 task_id 分文件单独立项（owner=主会话） |
| L-A-03 | 5 份 proposed ADR 定性 | KB：`ADR-202609-024` / `-028` / `-029` / `ADR-202611-036-session-boundary-guard`；arch：`ADR-033-web-ui-design-system` | ✅ 2026-11-30 定性完成（提交 `4ac248c`）：024/028/029/036 + arch 033 全部 **accepted**；028 契约实测 9P/1partial + 与 ADR-037 边界说明；033 本轮改号 ADR-202610-033 |

## B 类 · 条件具备，可直接开工

| ID | 事项 | 证据 | 建议 |
|---|---|---|---|
| L-B-01 | capability-router 建设 | `ADR-202611-037` 已 accepted，但代码未建；`dag-orchestrator` 有完整执行引擎却**零生产调用方**（引用仅落在自身目录 / registry / 描述性提及） | 🟡 已立项（2026-11-30，提交 `15785c4`）：骨架 + DESIGN-v1.0 + router-policy.yaml + 架构登记；P0 基准集待 Q-2 定标；P1-P4 建设中（owner=主会话） |
| L-B-02 | 自建 SKILL.md 依赖门禁未声明 | **口径已修正（2026-11-28）**：顶层 `bins:`/`env:` 并非 SKILL.md 字段，真身是 `metadata.openclaw.requires.{bins,env}`（官方 docs/tools/skills.md §Optional frontmatter keys）。实测 28 份中 16 份有 `metadata.openclaw`、其中仅 8 份声明 `requires`；另 12 份完全无 metadata 块 | **不在本轮盲改**：`requires.bins` 会使缺失二进制的 skill 直接失格（加载期硬门禁），误加会把现有可用 skill 弄成不可见，须逐份核实真实外部依赖后再加。降为 D 类核验项（见 L-D-06） |
| L-B-03 | ones-browser-export 真实 E2E | 同 D-11：仍受登录态 / CDP 阻塞，离线契约已过 | 待专用 CDP 环境，可与其他 E2E 合并排期 | **owner=主会话**（2026-11-30 默认承接）；待专用 CDP 环境，可与其他 E2E 合并排期（P3） |

## C 类 · 外部 / 环境阻塞（留证即可）

| ID | 事项 | 判定 |
|---|---|---|
| L-C-01 | deepseek 两模型 HTTP 402 | 同 E-03：账户额度问题，脚本判定正确，非代码缺陷 | **owner=主会话**（2026-11-30 默认承接，P4：额度恢复后验证） |
| L-C-02 | visual 端口撞号 / 服务缺失误报 | E-01、E-06 均已治理，可销账 |
| L-C-03 | openpyxl / pydantic / PyPDF2 弃用告警 | E-05，依赖告警非失败 |

## D 类 · 口径待核实（未下结论，禁止当既成事实引用）

| ID | 事项 | 待核实点 |
|---|---|---|
| L-D-01 | **dreaming 管线「只进不出」**（2026-11-28 定性，真实缺陷） | 实测（md5 逐篇去重）：`light` 83 篇均有内容，含 **7599 条 `- Candidate:` 且全部 `status: staged`**；`deep` 83 篇仅 **3 种内容**（80 篇同一 md5 的固定句「Ranked 0 candidate(s)…Promoted 0…」）；`rem` 83 篇仅 **68 种内容**（16 篇同 md5 的「No strong patterns surfaced.」）。旧记「7499 staged」与实测 7599 为同批数字（口径漂移非矛盾），但「staged 从不 promote」属实 | 待决策：dreaming 的 deep/rem 两层产出高度模板化、且候选无晋级通道——需先定机制（谁来 rank/promote、阈值、去重）再动；属新组件建设，须走完整生命周期。**owner=主会话**（2026-11-30 默认承接，P1：先出机制方案交 Limin Ren 拍板） |
| L-D-02 | ~~delivery-quality 闭环是否在跑~~ | **2026-11-28 澄清：按设计已接线，销账**。`record.py` 每次记录后默认 subprocess 调 `review.py`（内置触发，非 cron），AGENTS.md §交付质量反馈闭环明文要求「收到纠正即记录」；实测 `feedback.jsonl` 38 行、`reviews/` 9 份，链路与约定一致 |
| L-D-03 | ~~P6 sha256 语义重复~~ | **2026-11-28 证伪，销账**：`archive.py` 中 `sha256_file()` 仅定义一次，两处调用分别作用于不同文件（`move.dst` 冲突检测 / `mv.src` 入 manifest），非重复实现；所谓「10 处」是把字段名与注释一并计入所致 |
| L-D-04 | ~~kb collectors 重叠~~ | **2026-11-28 查实为伪缺口，销账**：三者职责不同且不重复——`kb_index` 做 frontmatter schema 校验+索引派生（扫 `docs/knowledge-base`）、`lane_d_tasks` 只扫 L2/L3/L4 的 `- [ ]` 未勾选项（不解析 frontmatter）、`system_full_audit` 做全系统计数体检且已复用 `kb_index --stats`；后者 ADR/EXP 计数路径（`KB_DIR/adr`、`KB_DIR/correct`）经核实指向真实目录。无需划边界 |
| L-D-05 | ~~P4 JSON Schema 校验器~~ | **2026-11-28 已闭环，销账**：`_MiniJSONSchema` 已支持 `$ref`（本地 `#/definitions/*`、`#/$defs/*`）、`oneOf`/`anyOf`/`allOf`/`not`、布尔 schema、嵌套深度上限防自引用环；跨文件/URL `$ref` fail-closed。回归 `tests/test_mini_json_schema.py` 12 例 + 组件全量 187 passed。提交 `7ab7529`（原文 TODO 以变更指针保留） |
| L-E-04 | P4 JSON Schema 校验器扩展 | 同 L-D-05（销账行），实施提交 `7ab7529` |
| L-D-06 | 自建 SKILL.md 元数据：**5 份无 frontmatter（已修，第 11 处真缺陷）+ 6 份有 FM 仅缺 metadata（已核，销账）** | 2026-11-29 实测（源码坐实 `loadSingleSkillDirectory`）：无 frontmatter 的 SKILL.md 被 `onDiagnostic(kind=invalid)` 直接 `return null`，skill **整体不可见**——`openclaw skills list/check/info` 三处 + 会话 `available_skills` 均查无（旧记 12 份 → 实测 11 份）。已给 5 份（model-scheduling / system-governor / system-health-check / web-ui-design / bdms-web-ui-design）补最小合法 `name`+`description`，实测 `skills list` 117→122、5 份均 `source=openclaw-extra`（提交 `71143ce`）。**未加 `requires`**（未逐份核实外部命令，禁止盲加）。剩余 6 份（dag-orchestrator / ocr-digitalization / role-library / contract-approval / fin-l4 / ones-browser-export）有 FM 仅 name/description、缺 `metadata.openclaw` 块：**2026-11-30 逐份核实真实外部依赖后销账**——(1) ocr 用 macOS 内置 `sips` + rapidocr（纯 Python，已装），`tesseract` 仅可选后端且本机未装；(2) contract-approval 的 `sqlite3` 是 `import sqlite3` 标准库非 CLI；(3) fin-l4 组件零 subprocess（纯 Python）；(4) ones-browser-export 走 playwright Python 包 + Chrome.app，osascript 默认关；(5) role-library 无 Python 脚本；(6) dag-orchestrator 唯一真实 CLI 是 `openclaw`（脚本已用绝对路径兑底）。**结论：6 份均不写 `requires.bins`**——L1 源码实锤缺失 bin → `eligible:false` → skill 失格，而这些 skill 的「缺 metadata」本就不影响加载，写错反而制造缺陷（风险见 L-B-02）。**2026-11-29 补机器门禁**：`skill_frontmatter_check.py` 接入 pre-commit step 9，防「无 FM/缺 description → skill 不可见」复发（见 L-E-08） |

## E 类 · 已闭环可销账

| ID | 事项 | 证据 |
|---|---|---|
| L-E-01 | Q-1 L0-gateway 正式移交运行时原生通道 | `ADR-202611-037-capability-routing-orchestration-layer` accepted（2026-11-27 Rex 拍板）；auth-gateway / channel-router / session-manager 归档为「架构预留 / 参考设计」，骨架保留 |
| L-E-02 | 跨目录 ADR 同号治理 | 提交 `2918ac2`：026 改号 `ADR-202609-030`、035/023 声明权威镜像、`adr_id→id` 归一、`--adr-audit` 接入 pre-commit step 3b、回归 12 例；`--adr-audit` exit=0、阻断错误 0 |
| L-E-03 | 知识库 validate 口径与断链修复 | 提交 `7166df1`：`缺 stage` 检查移入非业务库分支（业务库误报 177→28，剩余 28 份逐份核对确无 dimension）；清零 8 处失效相对链接 + 2 条悬空 ID 引用（EXP-20260903-003/004 号段不存在，改指真实 006~009）；新增回归 4 例（`test_kb_validate_fixes.py`）。全量回归 68 passed |
| L-E-05 | 全仓组件测试巡检 · 8 处真缺陷修复（2026-11-28） | 全量语法编译扫描 0 错误后逐组件跑 pytest，修掉全部**可机械判定**的缺陷：`ecfe8a3` contract `ReviewReport` 重复 kwarg（SyntaxError→422 passed）、`3a068cd` cissp-trainer `get_engine` 全局单例污染（单跑过全量挂→155 passed）、`e7e7dd5` 补回 `finance_engine` 符号链接（从未入 git→145 passed）、`efbe9eb` registry `is_real_asset_dir` 排除 symlink（覆盖率 3 连挂→config 90 passed，覆盖率 75/75）、`0c27b77` bdms `pytest.ini` 补 `pythonpath=src`、`6089f79` web-common 非顶层 conftest 冗余 `pytest_plugins`（整轮收集中断→119 collected）、`2502aeb` persistence `pythonpath=..`、`07ded04` delivery-center 空表 `StringArray & StringArray` 崩溃（concat+all(axis=1) 等价改写） |
| L-D-07 | delivery-center v2 剩余 26 failed（**分类已锁定**，待拍板） | 2026-11-28 逐节点归类：**#N/A 传播口径 8**（exception/generator/handover/mapping）、**KeyError 崩溃 5**、布尔/标记口径 3、年份类型口径 3、列名口径（项目经理）2、状态文案口径 2、PM 部门值 1、异常状态值 1、布尔断言 1。根因统一指向 `20f2824`「与人工基准逐格对齐（TOTAL 711582→0）」：实现改为 `#N/A` 传播语义（`mapping_engine.py` §c80–82），并在 `status_engine.py:129` 新增 `df["所属项目"].fillna("")` 的 fallback——该 fallback **自身在缺「所属项目」列时 KeyError**，使 5 个边界用例（`test_all_missing_fields_tolerant` / `test_empty_status_engine_df` / `test_100_projects_status_engine` 等）由「容错」变崩溃。**修法方向取决于裁定**：以人工基准为准 → 测试过期须改断言；以测试为准 → 实现须补容错（fallback 改列存在性判断，对已含「所属项目」的基准路径零行为变化）。故不在本轮擅动。**2026-11-30 归属确认：delivery-center 属 BDMS 系统建设域，移交「BDMS系统建设」会话跟进** |
| L-C-04 | bdms 默认回归耗时长（慢而非挂死） | **2026-11-28 全量复验坐实**：组件目录跑 `pytest -m "not slow"` → **593 passed, 16 skipped, 2 deselected, exit=0, 1483.09s（24m43s）**，零失败。慢在读 `Bangcle Workspace` 外部黄金 xlsx（22MB 级）+ 预测模型（单文件实测 `test_revenue_analysis_p0_import_unit` 265s、`_web_api` 217s）。2 个 slow 浏览器/E2E 按 `pytest.ini` 设计默认排除。结论：非挂死、非缺陷，是大文件 IO 耗时；300s 探针阈值不适用本组件，全量回归需 ≥25min |
| L-E-08 | SKILL.md frontmatter 无门禁（第 11 处真缺陷，2026-11-29 闭环） | 第 11 处修复（提交 `71143ce`，5 份自建 SKILL.md 补最小 `name`+`description`，`skills list` 117→122）后，发现**同类缺陷无任何机器门禁、可复发**。按 AGENTS.md「规则必须转为 pre-commit 门禁，而非靠自觉」补上：新增 `L2-infra/components/config/skill_frontmatter_check.py`，口径与 L1 源码 `loadSingleSkillDirectory` 对齐（`description` 缺失 = 硬错误，因为 L1 `if (!name || !description) return null`；`name` 缺失仅提示，L1 回退目录名）；另覆盖无 frontmatter / YAML 解析失败 / frontmatter 非映射 / 重复键提示。接入 `pre-commit` step 9（`--staged`）。回归 `tests/test_skill_frontmatter_check.py` **8 passed**（含全仓 29 份 SKILL.md 防复发断言）；全仓扫描 0 错误。**刻意不校验 `requires.bins`**（未逐份核实外部命令，盲加会触发 L1 加载期硬门禁致 skill 失格，见 L-B-02） |
| L-E-07 | contract-approval 契约脚本致 pytest 收集崩溃（第 10 处真缺陷） | `L3-business/skills/contract-approval/tests/test_l3_contract.py` 是**独立脚本**式契约测试（docs/VERIFICATION-v1.0.md 要求直跑，实测 18/18 通过），但文件名匹配 `test_*.py`，且模块顶层即执行并在末尾裸 `sys.exit(0)`——pytest 收集时在 **import 阶段**就抛 `SystemExit` → `INTERNALERROR> SystemExit: 0` / `no tests ran`，会打断该 skill 下任何 pytest 运行（sweep 记 rc=3）。**`__test__ = False` 无效**（错误发生在 import 期间，pytest 尚未读该属性），改用标准做法 `tests/conftest.py` 的 `collect_ignore = ["test_l3_contract.py"]`。验证：直跑仍 rc=0 / 18/18；`pytest tests` 不再 INTERNALERROR（no tests ran）；整个 skill 目录 pytest 14 passed。同类隐患全仓 AST 扫描（顶层 sys.exit 的 `test_*.py`）共 6 命中，其余 5 处均在 `if __name__ == "__main__":` guard 内属安全写法，仅此一处为真缺陷 |
| L-E-06 | TASK.yml 协议文件 YAML 解析缺陷（第 9 处真缺陷） | `tasks/_templates/TASK.yml` 的 `owner: <负责人: main-agent / subagent-xxx / rex>`、归档任务 `tasks/done/task-20260908-office-m2-l3-dimension/TASK.yml` 的 `name: Office Generation M2: L3新增Office业务维度`——两处标量含 `: ` 却未加引号，`yaml.safe_load` 抛 `mapping values are not allowed here`；**有真实消费方** `session-isolation/scripts/utils.py:load_task_yaml`（`scheduler.py` / `service.py` 均调用），解析失败即返回 `(None, error)`，任务上下文读取静默降级。修复：两处值加双引号（模板 owner 保留尖括号占位语义）。新增回归 2 例：`test_workspace_template_is_valid_yaml`（断言仓库模板整文件可解析且 owner 原义）、`test_task_name_with_colon_roundtrips`（含冒号 name/goal 往返）。session-isolation 51→**53 passed**；全仓 YAML 扫描由 10 失败降至 **8 失败**，余 8 均为 role-library `references/roles/*.yaml` 的「YAML frontmatter + Markdown 正文」文档（本非纯 YAML，`safe_load` 整文件解析属口径误报，非缺陷） |
| L-E-09 | KB 149 警告收敛 → 1 + 批量脚本截断事故（2026-11-30） | 实测 149 警告三类：105 = 业务导入库（by-category/business+industry，dimension 体系）缺 id + 3 = by-layer roles 人格文件缺 id（均豁免，导入库/人格文件 id 非 KB 三字段 schema）+ 41 = 自建资产真缺口（补：5 份 by-layer knowledge 卡 id `KB-L2-001/002/003`、`KB-L3-001`、`KB-L4-001`（层前缀防跨层 KB-001 撞号）+ EXP-20260902-001 补 id/layers/stage + 10 个 accepted ADR 补 `stage: manage`（028 proposed 随 ADR-028 修订补）+ 16 个 correct EXP 补 layers/stage）。回归 `test_kb_validate_fixes.py` 4→**7 passed**（新增导入库豁免/人格豁免/自家卡仍报三断言）；组件全量 62 passed；`--validate` rc=0、漂移 0、警告 149→**1**。提交 `dc61cfa`。**事故记录**：首版批量脚本用非贪婪正则 `re.match(r'\A(---\s*\n)(.*?)(\n---)', re.DOTALL)` 截取 frontmatter，正文 Markdown 分隔线 `---` 被误当结束符，26 个文件正文被截断（3373 行删除），坏提交 `8878077` 已用隔离临时 index + `commit-tree`/`update-ref` 替换为 `dc61cfa`（未推送、无残留）。教训见 AGENTS.md「批量脚本正则截断红线」 |

