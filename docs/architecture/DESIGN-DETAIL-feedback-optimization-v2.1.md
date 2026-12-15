# 详细设计：RUN-RULES v2.1 Agent 反馈规范优化

> 版本：v1.0 · 日期：2026-12-14 · 作者：Jerry 🦞 · 状态：待审核
> 上游：概要设计 v0.1（owner 已拍板方案 A + L0 签名压缩 + 记录优化建议）
> 依据：
> - `tmp/feedback-optimize/RESEARCH-web-bestpractices.md`（29 业界来源）
> - `tmp/feedback-optimize/LOCAL-doc-alignment.md`（本机本体论/架构对齐，12 处冲突）
> - `docs/architecture/BUILD-RULES-asset-construction-v2.0.md` §1.1 FDE 五阶段 / §3.3 Harness 状态机
> - `L2-infra/components/ai-knowledge-base/docs/DESIGN-OUTLINE-operational-ontology-v1.0.md` §5.2/§5.4/§7（Proposal Gate / required_approval）
> - ADR-202610-035（P0-P3 纵切层，反馈规范属 P0）

---

## 0. 目标与验收标准

| # | 验收项 | 标准 |
|---|---|---|
| A1 | 生命周期结构 | RUN-RULES v2.1 §一·b 含 B0 生命周期反馈矩阵，四阶段（INTAKE/DESIGN/BUILD/VERIFY）各自明确「要看到什么 / Agent 必做 / 豁免」 |
| A2 | 反馈分级 | 新增 L0/L1/L2 三级表：触发条件、体量上限、模板；L0 签名压缩为单行（含本机+后台双模型） |
| A3 | 12 处冲突修正 | D1/D7/D11 三处硬错修复；D2-D6/D8-D10/D12 去重改指针，不留同义异文 |
| A4 | 架构一致性 | 不新增架构层、不新立文档；P1/P2/信封/checker 语义不动；B1-B5 保持横切规则库，B0 只放指针 |
| A5 | 机器门禁 | asset-gate 全 PASS；registry.yaml / 资产清单 / RULES-MAP 引用同步 v2.1 文件名 |
| A6 | 文件名版本约定 | 按 BUILD-RULES §七，文件重命名 `RUN-RULES-agent-operation-v2.0.md` → `-v2.1.md`，全仓引用同步 |

---

## 1. 变更范围

**改 1 个文件**：`docs/architecture/RUN-RULES-agent-operation-v2.0.md`（484 行）→ 重命名 `-v2.1.md`，内容增量升级。

**改 3 个登记文件**：registry.yaml（run-rules 条目路径/版本）、01-asset-inventory.md（重生成）、RULES-MAP-system-norms-v1.0.md（B8 行版本注记）。

**改 3 个指针文件**：SOUL.md:57、USER.md:21、AGENTS.md:308/493（`-v2.0.md` → `-v2.1.md`）。

**不动**：ADR-035、format-spec-base.md、check_answer_contract.py、BUILD-RULES、本体组件、delivery-quality record.py/SCHEMA.md。

**新增文件**：无（设计文档本身 `DESIGN-DETAIL-feedback-optimization-v2.1.md` 属资产文档，随本提交入库）。

---

## 2. 详细设计

### 2.1 新增 B0：任务生命周期反馈矩阵（§一·b 开头）

定位：一张指针式矩阵，把 owner 的四段诉求挂到 FDE 五阶段 × 反馈类型二维上。**只放指针引用 B1-B5 条款，不复制规则**（ADR-035 single source）。

```markdown
### B0 任务生命周期反馈矩阵

> 横切：B1-B5 管"怎么反馈"；本矩阵管"什么阶段该反馈什么"。
> 阶段命名沿用 BUILD-RULES FDE（INTAKE→DESIGN→BUILD→VERIFY），不另造体系。

| 阶段 | owner 要看到 | Agent 必做 | 豁免/静默 | 引用 |
|---|---|---|---|---|
| INTAKE 任务前 | 疑问/假设/待决策点 | 需求三要素齐全→声明假设直接干；不齐→疑问门（≤2 问，带默认值）；不可逆/大任务→可审查计划 | 可逆小任务零提问 | B1 复述澄清 / B4 停手表 |
| DESIGN 设计中 | 备选方案+推荐+拍板点 | 先定验收标准；2-4 选项+优劣+推荐；human 门等 sign-off（仅重型） | 低风险小改合并阶段 | B1 决策卡 / B5 验收先行 |
| BUILD 建设中 | 里程碑进度（非过程噪音） | 长任务 task_tracker；>10s 一行状态；过程走瞬态通道不进正式回复 | 短任务零汇报 | B3 进度 / B6 生命周期 |
| VERIFY 任务后 | 结果+证据+遗留 | BLUF 结论先行；证据/对账/遗留/ask；L2 走 7 步验收+信封 | L0 不套信封 | B5 交付汇报 / P1 信封 |
```

### 2.2 新增 L0/L1/L2 反馈分级（§一·b B0 后）

依据：本体 C9 `required_approval(none/auto/human)` + C8 MCP 三分类。

```markdown
### B0.1 反馈体量分级 L0/L1/L2

| 级 | 触发（任一） | 体量上限 | 模板/签名 |
|---|---|---|---|
| **L0 轻量** | 单步可逆 / query 读查 / <5 步且 <10s / receipt 型 | 1-3 行：结果+关键数字/路径 | 签名压单行尾注；不复述、不列计划、不套信封、不主动升级报告 |
| **L1 标准** | 5-15 步 / 多文件写 / compute 分析 / auto 审批 | 结论/证据/遗留 三节封顶 | 完整三行签名；报告型才套 P1 信封 |
| **L2 重型** | 资产建设 / propose+human 审批 / 不可逆 / 跨系统 / >15 步 | 全量：决策卡→验收先行→task_tracker→7 步法→B5 必含→信封 | 现有全部规则 |

- 默认就低判定：拿不准按 L1；**禁止用 L2 模板处理 L0**（治"自保式冗长"）。
- 升级条件：L0→L1 触发于失败≥2 / 数据源降级 / 出现未决项；L1→L2 触发于 BUILD-RULES 资产类型表 / B4 停手表。
- 分级表属 P1 指令；report/receipt 判定复用 checker 既有逻辑，不改代码。
```

### 2.3 L0 签名压缩（Rex 拍板第 2 点）

**新约定**：L0 轻量回执的模型签名压为**单行尾注**，必须同时含「本机模型配置 + 后台真实模型配置」两个信息：

```
🦞 model: model-scheduling/auto（本机路由）· 实际: <后台真实 provider/model>
```

- L1/L2 保持现有完整三行块（SOUL.md §模型信息透明）。
- 红线 8 相应改为「L1/L2 缺完整签名块 或 L0 完全无签名 = 事故」。
- SOUL.md §模型信息透明 加一行：L0 允许压缩单行（指针到 RUN-RULES B0.1）。

### 2.4 修 12 处冲突（D1-D12）

| # | 修复动作 |
|---|---|
| D1 | §4.3 dimension 列表**只保留 9 个代码枚举**（data_fidelity/calculation_logic/data_completeness/missing_risk_analysis/missing_context/best_practice_gap/sourcing/format_presentation/other）；risk_grading/structure/format/timeliness 4 个同义项改为「历史叫法→现值」映射表，注明 record.py 只认 9 个 |
| D2 | B2 只留对话级格式（语言/代码块/MEDIA/签名），报告信封/溯源链一句指针指向 §2.5 |
| D3 | 红线 1/2 改指针式：标题 + 指向 B1 详述 |
| D4 | 红线 3/10/11 改指针式：指向 B4 停手表 |
| D5 | 统一为「交付验收法（见 BUILD-RULES §6.1 8 步表）」；delivery-acceptance.md 加整合注记 |
| D6 | >10s 给一行状态即可；分步进度条绑定 L1/L2 长任务（Web 后端场景） |
| D7 | 删除 §4.2 命令块（`--description/--source` 不存在），保留 §4.3 与代码一致版 |
| D8 | B4 失败 5 要素加指针：机器错误按架构 §5.5 统一错误契约（ERR_ 结构），人工反馈用 5 要素；重试判断引用 retryable |
| D9 | §6.5 子 Agent 回执统一 token 口径（≤2000 token），派发模板沿用 |
| D10 | RULES-MAP B8 行注明「内部细则 B1-B7 见 RUN-RULES」 |
| D11 | §八 小节编号 7.1/7.2 → 8.1/8.2 |
| D12 | B5「数据口径」必含项改指针指向 P1 §2.1/§2.2 |

### 2.5 B1-B5 条款加双标签

每条规则行内补 `【阶段: *|INTAKE|DESIGN|BUILD|VERIFY】` + `【级别: L0/L1/L2】`，标注适用边界。**不搬迁规则正文**（方案 A 核心：横切规则库保持单一权威）。

### 2.6 版本历史与头部

- 头部：`# 运行与应答统一规则 v2.1 —— P0-P3 体系 + 任务生命周期反馈 + 分级体量`
- §十 版本历史加 v2.1 行：新增 B0 矩阵 + L0/L1/L2 分级 + L0 签名压缩 + 修 12 处冲突（D1-D12）
- 相关文件加 `DESIGN-DETAIL-feedback-optimization-v2.1.md` 指针

---

## 3. 实施步骤（建设期）

1. `git mv` RUN-RULES v2.0 → v2.1（同仓隔离 index）
2. 编辑内容：B0 矩阵 + B0.1 分级 + L0 签名 + D1-D12 修复 + 双标签 + 版本历史
3. 更新 3 个登记文件 + 3 个指针文件（SOUL/USER/AGENTS）
4. `gen_asset_inventory.py` 重生成资产清单
5. 隔离 index 提交（USER.md 用精确 blob 注入，不碰他线在途）
6. asset-gate 全量门禁 + 推送（fetch 校验 fast-forward）

## 4. 验证方案

| 项 | 方法 |
|---|---|
| 门禁 | pre-push asset-gate 全 PASS |
| 引用一致性 | 全仓 `grep RUN-RULES-agent-operation` 无 v1.0/v2.0 残留；registry/清单/RULES-MAP/SOUL/USER/AGENTS 全部指向 v2.1 |
| 内容完整性 | v2.1 含 B0 矩阵 + L0/L1/L2 表 + 9 枚举 dimension + 版本历史 v2.1 行 |
| 他线隔离 | USER.md 工作树他线 42 行未动；提交只含本任务文件 |

---

## 5. 风险与回退

| 风险 | 缓解 |
|---|---|
| 大文件编辑引入格式错乱 | 提交前 `git diff HEAD` 逐段核对；行数对比 HEAD 前版本 |
| 指针遗漏导致断链 | 全仓 grep 三连证（ls-files + others + diff HEAD） |
| 与并行会话冲突 | 隔离 index + update-ref 旧值守卫；推前 fetch fast-forward |
| 回退 | v2.0 版本在 git 历史可完整回溯（`git show <sha>:docs/architecture/RUN-RULES-agent-operation-v2.0.md`） |

---

## 6. 增补：输出机器门禁 feedback-guard 插件（2026-12-15）

> 本节为 v2.1 文档规范经 owner 审核通过后的**机器化落地增补**，不回改上文历史设计。
> 解决缺口 1：文档规则只靠 Agent 自觉，无运行时强制。本插件把 §一·b 可机检的子集做成输出门禁。

### 6.1 定位与边界

- 位置：`L2-infra/plugins/feedback-guard/`（OpenClaw 插件，非新架构层）。
- 钩子：`reply_payload_sending`（payload normalize 后、渠道投递前），对**最终回复文本**做轻量结构校验。
- 单一权威原则（方案 A）：规则库仍是 RUN-RULES v2.1 §一·b；插件**只读校验 + 尾部追加提醒，永不改写回复正文**。插件不持有第二份规则，仅实现可机检子集。

### 6.2 可机检项（与条款映射）

| 校验 | 规则 ID | 对应条款 | 判定 |
|---|---|---|---|
| L0 体量 | `l0Length` | B0.1 | 用 L0 压缩签名但正文 >3 行 = 误标 L0 |
| 签名完整性 | `signature` | B2 | L0 需单行压缩签名（本机路由+后台实际）；L1/L2 需完整三行块（model/ctx/fallback） |
| 结论先行 | `conclusionFirst` | B5 | >12 行长回复首非空行须含结论信号词（✅/完成/失败/阻塞…） |
| 失败 5 要素 | `failureFive` | B4 | 失败语境须含 现象/根因/已尝试/拍板点/状态 |

不可机检项（语气、BLUF 质量、进度条语义等）仍归 Agent 自觉 + 人工评审，插件不假装能判。

### 6.3 行为模式

- `mode=notify`（**默认**）：违规在回复尾部追加 ⚠️ 提示，并落 JSONL；不阻断、不改正文。
- `mode=block`（显式开启，慎用）：违规 `cancel:true` 取消发送。
- 规则可按 rule 独立开关（`config.rules.<id>:false`）。
- 纯媒体/无声/`isReasoning`/`isCommentary` payload 跳过。
- 违规记录：`<rootDir>/.feedback-guard/violations.jsonl`（gitignore 排除，不入库），含 ts/sessionKey/rule/level/mode/resolvedModel/requestedModel。后台真实 model 取自 `usageState.resolvedRef`，无需额外探测。

### 6.4 验证与闭环

| 项 | 结果 |
|---|---|
| 单元测试 | `node --test` 23/23 通过（校验逻辑为纯函数） |
| 真实生效 | 日志实证拦截 dashboard 会话 + main 会话回复，JSONL 落盘含 resolvedRef |
| 登记 | capability-registry 入册（id=feedback-guard，L2）；资产清单重生成（插件 88/启用 12） |
| 门禁 | asset-gate range 全 PASS；pre-push PASS |
| 运行时 | 热加载（generation 4，`Plugin replacement applied`） |

### 6.5 已知限制（后续可选）

- 结论信号词为中文正则词表，存在漏判/误判，保守只在长回复触发。
- 体量按行数近似，未做字符宽度/折行机器校验（PPT 字体铁律那类精确字宽校验不适用文本回复）。
- 暂无聚合看板：JSONL 可后续接 dashboard，但不属本次范围。

---

## 附：审核要点（给 Rex）

1. **方案 A 改良**：B0 矩阵指针式 + L0/L1/L2 分级，B1-B5 横切规则库不动——同意？
2. **L0 签名单行**：`🦞 model: <本机路由> · 实际: <后台真实>`——同意此格式？
3. **12 处冲突修复**：D1 只留 9 枚举、D7 删命令块、D11 编号修正——同意？
4. **文件名 v2.1**：按 BUILD-RULES §七 同步重命名——同意？
