# 08 · 资产开发规范（v8.0）

> **定位**：系统资产建设的**强制规范**。继承 v7.3 §7 与 `BUILD-RULES-asset-construction-v2.0.md`，
> 新增 5 条「经验硬规则」（来自 2026 年一年成败沉淀，调研 6）。
> **权威分工**：本文件 = 架构层强制规范；`BUILD-RULES-v2.0.md` = 三支柱详细规则（不复制，引用）。
> **门禁**：本文件每条 Always 都有对应机器门禁（§5 门禁映射表）。

---

## 1. 文档清单（每个资产必备 5 份）

> 继承 v7.3 §7.1，未改动。

| # | 文档 | 简称 | 内容要求 | 审核人 |
|---|---|---|---|---|
| 1 | 产品需求文档 | **PRD** | 功能清单 + 验收标准 + 问题清单 + 用户故事 | Rex |
| 2 | 产品概要设计 | **DESIGN-OUTLINE** | 整体架构 + 模块划分 + 接口契约 + 数据流 | Rex |
| 3 | 产品详细设计 | **DESIGN-DETAIL** | 接口签名 + 数据模型 + 技术方案 + 逐模块定义 | Rex |
| 4 | 产品测试方案 | **VERIFICATION** | 单元/集成/E2E/性能 + **人工操作手册**（附录） | Rex |
| 5 | 产品操作手册 | **OPERATIONS** | 安装 + 启动 + 操作 + 故障排查 + FAQ | Rex |

**红线**（继承）：禁缺文档合并代码 · 禁先开发后补设计（追认仅限紧急修复）· 禁测试文档无人工手册 · 禁操作手册缺故障排查。

---

## 2. 开发流程（8 步交付物 × FDE 5 阶段门禁）

> 继承 v7.3 §7.2 与 BUILD-RULES v2.0 §一。**仲裁**：8 步 = 交付物模板；FDE 5 阶段 = 阶段门禁；互补不互斥。

| FDE 阶段 | 交付物 | 门禁 |
|---|---|---|
| 0 INTAKE（可选） | intake.md | owner：go / clarify / kill |
| 1 DISCOVERY | PRD + **三查记录** + **任务模式声明** | 0 未决项 + 可测 + 签字 |
| 2 DESIGN | DESIGN-OUTLINE + DESIGN-DETAIL + **六问自答** + ADR + acceptance.md | 双向追溯 + 简单性 + **sign-off** |
| 3 REVIEW | review.md（独立上下文逐条 met/gap/N/A） | 遗留 0 或书面接受 |
| 4 BUILD | IMPLEMENTATION-PLAN + 代码（按 Phase）+ **隔离提交** | pre-commit 0–13 全绿 |
| 5 VERIFY | VERIFICATION（含人工手册）+ OPERATIONS + **沉淀物** | 真实 HTTP/E2E + 证据 + owner 确认 |

**裁剪规则**（继承 BUILD-RULES §1.5）：低风险小改可合并 ①②、跳 ③（④⑤ 机器门禁不可省）；裁剪必须显式声明。

---

## 3. 任务模式矩阵（v8.0 新增 · 痛点 3）

> **问题**：FDE 是**建设流程骨架**，但不同性质的任务（调研/建设/运维/审计/迁移）执行方式全靠个人经验，没固化。
> **规则**：新任务启动时先**归模式**，再套对应模板。抽象层（FDE + Ontology + Harness）对所有模式一致，模式只是步骤展开方式不同。

| 模式 | 适用 | 标准步骤 | 强制交付物 | 门禁 |
|---|---|---|---|---|
| **建设型** | 新组件/新功能 | FDE 5 阶段 | PRD/DESIGN/VERIFICATION/OPERATIONS | 见 §2 |
| **调研型** | 新技术/方案评估 | 三查 → 多路并行调研 → 汇总 → 待拍板 | `discovery.md` + 来源清单 | 0 未决项 + 签字 |
| **运维型** | 故障/告警/迁移 | 告警 → 定位 → 处置 → 复盘 → 入经验库 | incident report + EXP 卡片 | 复盘入 KB |
| **审计型** | 资产盘点/合规 | 范围 → 三源对账 → 缺陷清单 → 整改建议 | audit report + 缺陷台账 | 对账口径三源一致 |
| **迁移型** | 数据/配置/资产搬迁 | 基线快照 → 模拟 → 执行 → 验证 → 回滚预案 | migration runbook | 回滚演练通过 |

**Always**：任务启动声明 `mode`（五选一）；无 mode 不得开工。
**机器门禁**：`tasks/in-progress/*/TASK.yml` 缺 `mode` 或 mode 不在白名单 → pre-commit 阻断；`tasks/_templates/` 五模式骨架。

---

## 4. 五条经验硬规则（v8.0 新增 · 调研 6 提炼）

### 4.1 资产三查前置（痛点 1）

> **问题**：新需求从头开始，不查已有资产/已试方案。
> **根因**：三查规则已存在（BUILD-RULES §1.2），但**未前置到任务启动**，靠自觉。

**Always**：任何新业务需求进入 DISCOVERY 前，必须完成三查并**写入 `discovery.md` 三查章节**：
1. 查 registry（`capability_registry.py --query <kw>` + `--list`）
2. 查知识库经验卡（`kb_index.py --require "task/<id>"` 返回 top-5 相关 EXP/ADR/资产）
3. 查 ADR（同主题决策）

**Never**：三查章节缺失或无任何资产引用的 discovery.md 进入 DESIGN。
**机器门禁**：`asset_prerequisite_check.py`（pre-commit step 14）扫描 discovery.md 三查章节 + ≥3 资产引用。

### 4.2 资产级版本 + 并行写隔离（痛点 2）

> **问题**：版本管理混乱；并行会话/任务造成提交冲突。
> **根因**：组件无独立版本字段；共享文件写无锁；共享 index 污染（红线 C-06）。

**Always**：
- 每个组件/skill 自带语义化版本（frontmatter `version`）；**组件版本 ≠ 仓库版本**（系统级版本 = 架构文档版本，资产级版本 = 组件 frontmatter）
- 所有共享写入（registry / 资产清单 / 架构文档 / AGENTS.md）走 `safe_commit.py`（隔离临时 index + 显式路径）
- 长任务改共享文件前取 `baseBlob` 锁；提交时 baseBlob 已变 → 停手汇报，不硬覆盖

**Never**：裸 `git add -A` / 裸 `git commit` / `git add -f` / 凭失真 `git status` 做 reset/checkout。
**机器门禁**：pre-commit step 15 `version_bump_check.py`（组件代码/文档变更但 version 未升 → 阻断）；`safe_commit.py --lock` 锁模式；共享文件 `.lock.<baseBlob>`。

### 4.3 执行方案固化 = 模式矩阵 + 模板（痛点 3）

见 §3。**Always**：抽象层一致（FDE/Ontology/Harness），步骤按模式展开；**Never**：同模式任务自由发挥步骤。

### 4.4 沉淀闭环（痛点 4）

> **问题**：成功/失败案例没沉淀（EXP 32 张都是事后补的，不是强制输出）。

**Always**：任务进入 `done` 前必须产出 ≥1 份沉淀物（按任务性质四选一）：
1. **EXP 经验卡片** → `docs/knowledge-base/by-category/project-experience/`
2. **ADR** → `docs/architecture/adr/`
3. **组件升级** → registry lifecycle 推进
4. **规则更新** → AGENTS.md / 架构文档对应节

**Never**：无沉淀物的任务归档（停在 `completed-no-lessons` 等待补沉淀）。
**机器门禁**：`task archive` 前置校验（引用 ≥1 新 EXP/ADR/组件升级/规则变更）；月度沉淀审计（归档任务沉淀缺失率 >20% 告警）；EXP 纳入 `kb_index` → 与 §4.1 三查形成「沉淀→检索→复用」闭环。

### 4.5 能力成熟度 5 级 + 重建禁令（痛点 5）

> **问题**：同类能力（如浏览器自动化）反复尝试、反复重建，没工程化交付。
> **根因**：无「做到什么程度算交付」的硬标准；无「已有实现禁止重做」的约束。

| 级 | 名称 | 硬验收标准 | registry |
|---|---|---|---|
| **L0** | 概念验证 PoC | 有 demo，跑通一次目标场景 | `lifecycle: draft` |
| **L1** | 可复用脚本 | 有 CLI + README，他人能跑 | `draft` + `maturity: l1` |
| **L2** | 工程化组件 | 测试覆盖 ≥80% + 错误处理 + 健康探针 | `draft` → 申请 `stable` |
| **L3** | 稳定资产 | owner 验收 + 持续运行 ≥30 天无 P0 | `lifecycle: stable` |
| **L4** | 跨系统可移植 | 中性层适配 + 跨系统验证 | `stable` + `portable: true` |

**Always**：升线必过对应 VERIFICATION 套件（L1→L2 跑测试+探针；L2→L3 跑 30 天稳定性统计）。
**Never**：同一能力已有 ≥L1 实现时新开任务「重做」——必须走「升级现有」路径；从零开始须先在 discovery.md 证明「现有方案为何不可复用」。
**机器门禁**：`kb_index --duplicate <keyword>` 同能力检测（命中 ≥L1 → 阻断新建）；registry `maturity` 字段 + 升级套件门禁。

---

## 5. 门禁映射表（规则 → 机器执行）

| 规则 | 门禁 | 状态 |
|---|---|---|
| §4.1 三查前置 | `asset_prerequisite_check.py`（step 14） | 待建 |
| §4.2 版本+隔离 | `version_bump_check.py`（step 15）+ `safe_commit.py --lock` | 待建 |
| §3 任务模式 | TASK.yml `mode` 白名单 | 待建 |
| §4.4 沉淀闭环 | `task archive` 前置校验 + 月度审计 | 待建 |
| §4.5 成熟度 | `kb_index --duplicate` + registry `maturity` | 待建 |
| 已有（继承） | step 0–13（凭据/清单/KB/契约/防重/登记/自校验/生命周期/SKILL/生成物/UTC/调度） | ✅ 在跑 |

> **原则**（继承 BUILD-RULES §四）：规则必须转成机器门禁，能机器判的一律做成 hook/CI/状态机，禁止只停留在文档。

---

## 6. 命名规则（继承 v7.3 §7.4，未改动）

- **目录/组件**：全小写 kebab-case，名词性；L4 专有实例加 `bangcle-` 前缀（专家 skill 入口例外，见 v7.3 §7.4.1）
- **组件编码**：L2 `INFRA-<DOMAIN>-<NNN>` · L3 `<DOMAIN>-GEN-<NNN>` · L4 `<DOMAIN>-BANGCLE-<NNN>`
- **文档命名**：`PRD-/DESIGN-OUTLINE-/DESIGN-DETAIL-/VERIFICATION-/OPERATIONS-/IMPLEMENTATION-PLAN-<version>.md`
- **Python**：包/模块 snake_case · CLI `<组件简称>ctl` · 类 PascalCase · 常量 UPPER_SNAKE

---

## 7. 操作手册模板（继承 v7.3 §7.5，未改动）

`OPERATIONS-*.md` 必含 6 章：① 安装与启动（依赖/步骤/命令/健康检查）② 操作指南（场景 + 预期 + 截图）③ 配置说明（路径 + 字段 + 默认值）④ 故障排查（症状→原因→解决 + 日志 + 错误码）⑤ FAQ ⑥ 附录（API/表结构/外部依赖）。

---

## 8. 临时产物约定（继承 v7.3 §7.4.5，未改动）

临时区：`analysis_output/` · `scripts/tmp/` · `tmp/` · `scratch/`；标记二选一（命名 / `.openclaw-temp.json`）；**未标记不删**，删除只用 `trash`；TTL 默认 7 天（中间数据）/30 天（台账）；清理走 cron `isolated` + dry-run。

---

## 9. 文档覆盖情况（继承 v7.3 §7.6）

33 个资产（L2 19 / L3 7 / L4 7）5 件套已补齐（2026-10-04）。**v8.0 起改为 registry 生成视图**（数字不手写），见 `01-asset-inventory.md`。

---

## 10. 版本历史

| 版本 | 日期 | 变更 |
|---|---|---|
| v8.0 | 2027-01-01 | 新增 §3 任务模式矩阵 + §4 五条经验硬规则（三查前置/版本隔离/模式固化/沉淀闭环/成熟度5级）+ §5 门禁映射；继承 v7.3 §7 与 BUILD-RULES v2.0 |
| v7.3 | 2026-12 | §7.2 开发流程仲裁（8 步 × FDE 5 阶段） |
