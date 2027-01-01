---
name: custom-asset-assessment
description: "系统自定义资产全盘梳理 → 对照架构契约与 AI Agent 原生能力评估 → 产出编号整改方案的可复用工作流（L2 治理层）。编排复用 system_inventory.py 与 capability_registry 门禁，不重造盘点器；强制三源取证、机器复验、只信事实不信声称，输出增量重评报告 + 稳定编号整改集。用于年度/阶段性资产审计、整改闭环后重评、迁移前对标。"
---

# custom-asset-assessment — 自定义资产评估→整改工作流

> L2 治理层技能。把「全盘梳理自定义资产（规则/工作流/技能/插件/hook/调度）→ 按系统架构与 AI Agent 原生能力评估 → 出整改方案」固化为可重复执行的流程。
>
> **它不重造盘点器**：取证阶段编排调用 `system-asset-inventory` 技能的引擎与 `capability_registry.py` 门禁；本技能的增量价值是**评估框架、判定纪律、报告与整改集结构**。
>
> **治理技能族（governance-skill-family，2026-12-31 Rex sign-off）**：本技能与 `system-asset-inventory`（事实盘点）、`system-governor`（运行态治理/清理编排）组成三段式单向依赖——inventory 出纯事实 → governor 出运行态处置 → 本技能做契约符合性评估与编号整改方案。**不合并成一个巨型技能**，各自保持单一职责；本技能 `depends_on` inventory + registry 门禁，可选读 governor audit 回执；清理动作一律委托 governor `--apply`，本技能不删文件。

## 触发场景

- owner 要求「全盘梳理 / 重新评估一次系统自定义资产」
- 上一轮整改（LEV/V5 集）闭环后的**重评**
- 跨平台迁移前的原生依赖对标
- 年度/阶段性资产审计

## 与 system-asset-inventory 的分工

| 技能 | 产出 | 写不写 |
|---|---|---|
| system-asset-inventory | A–K 事实盘点 + 部署就绪（系统里**有什么**、状态如何） | 只写 reports/system-inventory |
| **custom-asset-assessment（本技能）** | 对照标尺的**评估结论 + 编号整改方案**（**好不好、该不该自建、怎么改**） | 只写 reports/system-inventory |

先盘点（事实），后评估（判断）——不跳过事实直接下结论。

## 执行流程（SOP）

### 步骤 0 · 先找上一版，做增量不重做
- 列 `reports/system-inventory/0[1-9]*.md`、`1[0-9]*.md`，定位最新评估版（如 `08-...重构版`）与其整改集（LEV-xx）。
- 明确本次定位：**重评**（核对旧整改是否真落地 + 找新增量），除非 owner 明确要求推翻重来。
- 教训（2026-12-31）：owner 说「重新执行一次」≠ 抛弃既有方案；先复用成熟框架，避免重造。

### 步骤 1 · 基线快照
- 记录：时间、`git rev-parse HEAD`、branch、`git status --porcelain`。
- 评估全程**只读**；写产物仅限 `reports/system-inventory/`。

### 步骤 2 · 三源取证（「全量」≠「仓内」）
1. **workspace 仓**：`git ls-files` + `L0–L4` 各层 components/skills/hooks/plugins/prompts/scripts/.github 枚举。
2. **全局 `~/.openclaw/`**：skills / plugin-skills / plugins / agents / bin / tools。
3. **openclaw.json 配置**：agents / bindings / plugins.entries / skills.entries / hooks.internal / cron。
- 跑引擎拿事实：
  ```bash
  python3 L2-infra/skills/system-asset-inventory/scripts/system_inventory.py --json
  python3 L2-infra/skills/system-asset-inventory/scripts/system_inventory.py --full-json
  ```
- 任一源有、他源无的项单列；配置 enabled=true 但无落点 = `config_dangling`。

### 步骤 3 · 机器复验门禁（不信文档「已完成」，逐项独立验证）
```bash
python3 L2-infra/components/config/capability-registry/capability_registry.py --validate   # 路径/lifecycle/绑定/health 探针
python3 L2-infra/components/config/capability-registry/capability_registry.py --coverage   # 登记覆盖率
```
- 用脚本直接解析 registry.yaml 复核字段分布（lifecycle / runtime_binding / native_deps / release_gate），**grep 计数 ≠ 非空计数**，要区分空值合法与缺失。
- health 探针须真跑（看 passed/OK），不是「脚本存在」就算在役。

### 步骤 4 · 对照评估标尺
- **评估范围默认包含本技能自身**（dogfooding）：每轮都要对 `custom-asset-assessment` 自身做一次引用/依赖/lifecycle/release_gate 核查。
- **标尺 A · 原生优先判定表**（`docs/architecture/00-system-architecture.md` §1.3）：原生已有→复用；原生之上编排→自建放合适层；跨运行时不一致→L1 抽象；运行时没有→评估后自建。
- **标尺 B · 治理 4 维**（system-governor v2.0 §3）：资产发现 / 注册登记 / 版本变更（含 Release Gate）/ 归档治理。
- **绑定度 4 级**：🟢 none（纯逻辑直接搬）/ 🟡 path_cli（路径或 CLI）/ 🔴 runtime_api（直依赖运行时）/ ⚫ plugin（hook 扩展件，目标侧重写）。
- **enabled ≠ in-use**：每个「启用」件要找在役证据（被加载/被调度/被接线/health 通过），区分死活。
- **官方/第三方分口径**：标 self-built / native-runtime / third-party，不混入自建统计（arkcli-*、npm 软链 plugin-skills、provider 插件是原生/第三方）。

### 步骤 5 · 自洽性检查（找「标签与事实矛盾」）
- runtime_api 的 native_deps 是否真含运行时原语；若全是外部 CLI（curl/git/node/soffice/sqlite3…）→ 标签与依赖矛盾，应降级或注记「债已由 L1 adapter 吸收」。
- 已走 L1 抽象的组件，组件本体不应重复背 adapter 的移植债。
- lifecycle=draft 但已验收全绿 → 生命周期漂移，建议提升。
- 文档表述与实现位置不一致（如「字段在 registry」实际在扫描器派生）→ 记为文档债。

### 步骤 6 · 产出报告（固定模板，禁止自由发挥结构）
报告写到 `reports/system-inventory/NN-<主题>-<YYYYMMDD>.md`，**必须且只能按以下 7 节固定结构**（固化自 2026-12-31 Rex 评审）：

1. **梳理范围**：本轮目标、纳入/排除边界、评估时点快照（时间/HEAD/branch/工作区）、上一版指针。
2. **相关资产目录**：三源落点清单（仓内 L0–L4 路径 + 全局 `~/.openclaw/*` + 配置项），让人按图索骥找到实物。
3. **分析评估结果**：
   - 3.1 上一轮**已交付物** vs 上一轮**提出的待执行建议**（**严格分栏**，禁止把「建议」写成「承诺已完成项」再去复验，造成「声称完成却未落地」的矛盾——见红线 7）；
   - 3.2 三源资产总盘子（机器计数）；
   - 3.3 **资产关系图谱**（mermaid，**强制保留，禁止删除**：继承 `08 §1.5` 层级关系总图，只允许随资产变化更新数字/节点）；
   - 3.4 逐项评估结论（编号问题：现状/标尺/判定/证据）；
   - 3.5 明确「不需要动」的健康项（防过度整改）。
4. **整改方案**：每个编号项 = 现状/根因/目标/具体动作/影响面/风险/授权级别。
5. **执行顺序/步骤**：分波次表（Wave1 文档/元数据可自动；Wave2 门禁/实测需决策点「不符即停」；Wave3 改名/重构必须人工），每项注明值守级别。
6. **执行结果回填**：**预留空表**，列＝编号/执行人/提交 SHA/门禁结果/完成时间/状态。整改执行后**当场回填**，未执行保持「待执行」，不得预填。
7. **附：方法论自检**：本轮 SOP 跑通情况 + 需回写本技能的修正点。

- 整改动作用**稳定前缀编号**（LEV / V5 / V6 / V7…），可在提交、验收单中引用。

### 步骤 7 · 登记、备份与归档
- 新增/变更技能本身要登记 registry（否则 `--coverage` 报缺口），跑 validate + coverage 复验。
- **新技能登记默认 `lifecycle: draft`**，补齐 DESIGN/VERIFICATION + release_gate + health 探针后才升 `stable`（自我修正，2026-12-31）；编排类技能用 `depends_on` 表达对所编排引擎的传递依赖（registry schema 不支持则写 notes）。
- **FDE 两阶段门禁（R5，ontology-identity-gate 同构）**：机器只把本技能推进到 `validated`（DESIGN 存在 + self_test 通过）；`lifecycle: stable` **仅由 owner sign-off 触发**（release-gate.yaml `fail_closed: true`）——缺 DESIGN / 仍 DRAFT / 无 VERIFICATION 一律拒绝升 stable。
- **治理技能族登记（R7）**：registry notes 声明 `family: governance-skill-family` 与 `depends_on: [skill-system-asset-inventory, capability_registry]`（schema 不支持 depends_on 字段则写 notes，沿用 V6-3 口径）。
- 报告与 registry 变更只走 `safe_commit.py` 显式路径，禁 `git add -A` / `--no-verify`；共享文件（registry/01 清单）改动遵守冻结窗口与并发预检。
- **轮次备份（强制）**：一轮的整改**执行并回填第 6 节结果后**，把定稿复制到
  `reports/system-inventory/archive/ASSESSMENT-v<X.Y>-<YYYYMMDD-HHMM>-final.md`，
  并在 `archive/INDEX.md` 追加一行（版本/时间/HEAD/报告编号/覆盖整改区间）。
  下一轮「步骤 0」必须先读最近一份 `-final` 作为基线，做到「在上一次任务基础上」增量推进，不重头再来。
  **归档范围（R2）**：仅收**正式 final 定稿**（完成第 6 节回填 + 过门禁）；临时/测试/生成物不入档。
  **中间产物（R6）**：被取代的旧报告（如 12）**保留备查**，其参考价值结束、经 owner 确认为**临时文件**后再移入归档；未确认前不删不改。
  方案稿（未回填执行结果）不归档为 final。

## 判定纪律（红线）

1. **只信事实**：文档/口头「已完成」必须有本轮机器证据；探索性中途读数不得写成最终结论。
2. **失败可见**：数据源不可用标 ⚠️，不得当「无问题」（无漂移结论只在数据源全可用时有效）。
3. **只读评估**：凭据只列元信息绝不读值；数据库复制到 /tmp 再读；不改 ONES/OA 等外部共享配置（除非另行授权）。
4. **不重开健康项**：已闭环且复验通过的，明确写「不动」，抵抗过度工程。
5. **快照时效**：动态资产（在途建设会话相关）绑定度结论标注时点，收敛后重评。
6. **客户/采集物排除**：从客户网盘采来的第三方脚本、recovered/tmp/sandboxes/backups 不是自建能力，禁止误收编。
7. **「已交付」与「待执行建议」严禁混栏**：上一轮「声称完成」的只能是当轮实际提交/推送的产物；编号整改项在未授权执行前一律是「建议/待执行」。报告 3.1 必须把两者分两栏写，禁止把未执行建议列入「已完成复验」后又标「零落地」——这会造成自相矛盾（2026-12-31 报告 12 教训）。
8. **关系图谱是强制保留项**：层级/资产关系 mermaid 图必须逐版继承（源自 08 §1.5「保留」），只允许随事实更新，禁止在重写报告时丢弃（2026-12-31 报告 11/12 丢图教训）。
9. **输出结构固定**：严格用步骤 6 的 7 节模板，不自由增删主章节；必须预留第 6 节执行结果回填表。

## 变更历史
- 2026-12-31 (v3)：Rex sign-off 后 BUILD——新增治理技能族 family/depends_on 声明；FDE 两阶段门禁（release-gate.yaml fail-closed，R5）；归档范围规则成文（仅 final，R2）；R6 中间产物（报告 12）用后确认临时再归档；模板迁 `assets/report-template-v1.0.md`；self_test 增归档范围 + 图谱节点偏差 ≤30% 机器校验；registry lifecycle 回退 draft。
- 2026-12-31 (v2)：Rex 评审不合格后整改——固定 7 节输出模板（含图谱强制保留、执行结果回填预留）；新增轮次定稿备份到 archive/ 机制；红线 7（已交付 vs 待执行分栏）、红线 8（图谱保留）、红线 9（固定结构）；步骤 4 默认评估技能自身；步骤 7 新技能默认 draft。
- 2026-12-31 (v1)：创建。沉淀 06→07→08(v4.3)→09→11(v5.0) 迭代方法与「先找上一版、机器复验、只信事实、分波次」纪律。
