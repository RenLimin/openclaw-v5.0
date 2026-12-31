---
name: custom-asset-assessment
description: "系统自定义资产全盘梳理 → 对照架构契约与 AI Agent 原生能力评估 → 产出编号整改方案的可复用工作流（L2 治理层）。编排复用 system_inventory.py 与 capability_registry 门禁，不重造盘点器；强制三源取证、机器复验、只信事实不信声称，输出增量重评报告 + 稳定编号整改集。用于年度/阶段性资产审计、整改闭环后重评、迁移前对标。"
---

# custom-asset-assessment — 自定义资产评估→整改工作流

> L2 治理层技能。把「全盘梳理自定义资产（规则/工作流/技能/插件/hook/调度）→ 按系统架构与 AI Agent 原生能力评估 → 出整改方案」固化为可重复执行的流程。
>
> **它不重造盘点器**：取证阶段编排调用 `system-asset-inventory` 技能的引擎与 `capability_registry.py` 门禁；本技能的增量价值是**评估框架、判定纪律、报告与整改集结构**。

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

### 步骤 6 · 产出报告 + 编号整改集
- 报告写到 `reports/system-inventory/NN-<主题>-<YYYYMMDD>.md`，含：
  1. 上一版整改集的**机器复验结果**（证据，不看声称）；
  2. 三源自定义资产总盘子；
  3. **本轮新增量**（只列新暴露/已漂移项，不为凑数重开已闭环项）；
  4. 明确「不需要动」的健康项（防过度整改）；
  5. 分波次处置表（风险/值守级别）+ 执行约束。
- 整改动作用**稳定前缀编号**（LEV / V5 / V6…），可在提交、验收单中引用。
- 波次分级：Wave1 元数据/文档可自动连续；Wave2 实测门禁需决策点（「不符即停」）；Wave3 改名/重构必须人工。

### 步骤 7 · 交付与登记
- 新增/变更技能本身要登记 registry（否则 `--coverage` 报缺口），跑 validate + coverage 复验。
- 报告与 registry 变更只走 `safe_commit.py` 显式路径，禁 `git add -A` / `--no-verify`；共享文件（registry/01 清单）改动遵守冻结窗口与并发预检。

## 判定纪律（红线）

1. **只信事实**：文档/口头「已完成」必须有本轮机器证据；探索性中途读数不得写成最终结论。
2. **失败可见**：数据源不可用标 ⚠️，不得当「无问题」（无漂移结论只在数据源全可用时有效）。
3. **只读评估**：凭据只列元信息绝不读值；数据库复制到 /tmp 再读；不改 ONES/OA 等外部共享配置（除非另行授权）。
4. **不重开健康项**：已闭环且复验通过的，明确写「不动」，抵抗过度工程。
5. **快照时效**：动态资产（在途建设会话相关）绑定度结论标注时点，收敛后重评。
6. **客户/采集物排除**：从客户网盘采来的第三方脚本、recovered/tmp/sandboxes/backups 不是自建能力，禁止误收编。

## 变更历史
- 2026-12-31: 创建。源于 Rex「全盘梳理自定义资产→评估→整改方案，固化为技能/工作流」；沉淀 06→07→08(v4.3)→09→11(v5.0) 的迭代方法与「先找上一版、机器复验、只信事实、分波次」纪律。
