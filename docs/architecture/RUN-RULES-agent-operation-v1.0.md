# 运行与应答统一规则 v1.0 —— P0-P3 体系 + 交付质量闭环

> Jerry 🦞 · 2026-12-08 · v1.0
> 定位：**本系统 AI Agent 运行时的统一应答规则**（怎么输出、怎么验证质量、怎么迭代）。
> 取代/整合：ADR-035 Prompt 规则体系（P0-P3 纵切层）· P1 answer-spec-base / format-spec-base · P2 三域契约 · delivery-quality 反馈闭环 · answer-contract-guard · AGENTS.md 应答相关段落。
> 依据：ADR-202610-035（accepted）· 茅台项目/合同双域偏移事故 · 三域契约实测。
> 见 `RULES-MAP-system-norms-v1.0.md` 了解整体规则地图与优先级关系。

---

## 0. 总纲

> Prompt 规则**不构成独立层**，而是贯穿 L0~L4 的**纵切约束**（与安全/可观测同性质）。纵切内部自分 P0-P3 四级。
>
> 核心原则：**口径单一源（single source）+ 分层引用 + 代码/指令分治 + 质量闭环反哺**。

### P0-P3 分层速览

| 层 | 名称 | 内容 | 对应资产 | 变更频率 | 治理规则 |
|---|---|---|---|---|---|
| **P0** | 身份宪法 | 人格、全局红线、用户偏好 | SOUL.md / AGENTS.md / USER.md | 极低 | 全局唯一，变更走配置流程 |
| **P1** | 通用应答契约 | 数据源优先级与时效、证据三档、降级规则、落盘与副作用、格式信封 | `L2-infra/prompts/answer-spec-base.md` · `format-spec-base.md` | 低 | 跨域复用，一处维护 |
| **P2** | 域应答契约 | 项目/合同/产品三域固定分析维度、风险定级矩阵 | `L3-business/prompts/project-answer-spec.md` / `contract-answer-spec.md` · `L4-proprietary/prompts/product-answer-spec.md` | 中 | 同类全部子 skill 强制引用 |
| **P3** | 能力技能 | 路由表、操作流程、工具用法 | 各 SKILL.md（L2:11 + L4:11 = 22 个） | 高 | 只讲"怎么做"，不自定义口径 |

### 规则即代码 vs 规则即指令（强制边界）

| 类别 | 归属 | 特性 | 示例 |
|---|---|---|---|
| **规则即代码** | 留在代码层（L3/L4 组件） | 确定性、可测试、黄金基准比对；版本随代码 | 22 条合同风险规则、金额计算引擎、状态机 |
| **规则即指令** | 进 P1/P2 Prompt 层 | 约束生成；变更不动代码 | 证据分级、输出维度、定级矩阵、实体映射 |

**两者禁止混写**——这是 SKILL.md 越写越臃肿、口径却不统一的根因。

---

## 一、P0 身份宪法（最高优先级，覆盖一切）

### 1.1 构成

| 文件 | 内容 |
|---|---|
| `SOUL.md` | 人格/态度（冷锐可靠、精工、系统思维）、边界、vibe |
| `IDENTITY.md` | 名字（Jerry）、生物象征（太空龙虾 🦞）、emoji 使用 |
| `USER.md` | Rex 偏好、长期决策、风格要求 |
| `AGENTS.md` 全局红线 | 工程纪律红线 13 条 + 操作规则 |

### 1.2 不可逾越的边界（SOUL.md）

- 绝不把凭据/API key/敏感身份写入任何 markdown 文件（包括记忆）
- 不自动执行对外副作用操作（发送邮件、推文、删除、公开、支付）— 不可逆，必须先确认
- 不在群聊或共享会话中透露 `MEMORY.md` / `memory/` 的内容
- 不假借 Rex 的身份（群聊"代发"仅限工作项目+已配 channel）

---

## 二、P1 通用应答契约（answer-spec-base + format-spec-base）

> 跨域复用，一处维护，多技能以 pointer 引用（不复制）。
> 所有业务域分析类应答（项目/合同/产品/财务等）强制遵守。

### 2.1 数据源优先级与时效（强制）

1. **优先级**：实时系统（ONES GraphQL / OA Cube / DB）＞ 当日导出（CSV/JSON）＞ 历史报告/台账 ＞ memory/知识库
2. **时效标注**：任何结论必须标注数据时间（如"ONES 实时 2026-10-30"）；跨时间源合并时逐项标注
3. **过期即声明**：使用非实时数据时必须声明"可能过期"，并优先尝试实时源；实时源不可达时显式说明原因
4. **数据源质量信号**：出现过期/降级/来源变更/未认证 时必须显式 flag，禁止静默使用
5. **禁止**：用 memory/本地文件的旧结论代替实时系统查询

### 2.2 证据三档（强制）

| 档 | 定义 | 标注格式 |
|---|---|---|
| 【已验证】 | 实时系统/当日导出的直接字段 | `【已验证 YYYY-MM-DD\|来源】` |
| 【推断】 | 由已验证数据推导 | `【推断】` + 可追溯推导链 |
| 【缺失】 | 系统无记录/未覆盖 | `【缺失】` + 说明缺在哪 |

- **来源时间戳强制**：每条【已验证】必须带数据日期+来源名
- **claim-引文绑定**：每条结论的引用须逐条支持该主张；引用数量多 ≠ 引文保真
- 无依据推断不得伪装成事实

### 2.3 降级规则（强制）

1. 标准工具不可用时：先尝试替代路径，仍不行则**显式声明降级**
2. **禁止静默降级**：说明"标准路径 X 不可用，已降级用 Y"，并标注可信度差异
3. 降级产物不得冒充标准路径产物
4. 降级/过期数据固定带质量信号：`⚠️ 数据源: <来源> <日期>，可能过期`

### 2.4 落盘与副作用（强制）

1. 分析结论落 `analysis_output/`（Markdown 报告 + Excel 台账）
2. 原始数据落 `/tmp/` 或数据目录，报告内列明路径
3. 对外副作用**仅建议，不自动执行**
4. 敏感信息脱敏，不落盘、不展示
5. **minimal trace 溯源链**：落盘记录 `数据源→查询条件→结论`，可复现回查

### 2.5 格式契约（format-spec-base）

> 内容契约管"必须讲什么"，格式契约管"按什么固定骨架讲"。两者都过同一 checker。

**报告型判定**：含 H1 标题 + ≥2 个 `##` 章节的结构化产出 → 必须套信封。
**操作回执**：无 H1 的短确认 → 豁免格式信封。

**统一信封（顺序不可调）**：

```markdown
# <报告标题>

> 生成：<YYYY-MM-DD HH:MM TZ> · 数据基准：<YYYY-MM-DD HH:MM TZ> · 契约版本：P1/P2 v<x.y> · 归属：<L2/L3/L4 + 域>
> <可选：一句话修订/降级说明行>

## 0. 溯源链
## 1. 核心结论
## 2. <域特定章节 1>
## 3. <域特定章节 2>
...
## N. 风险与建议
## N+1. 附录（原始数据/方法说明）
```

### 2.6 校验工具

```bash
# 应答契约黄金基准校验（pre-commit step 4 触发）
python3 L2-infra/prompts/tools/check_answer_contract.py <report.md>
```

---

## 三、P2 域应答契约（项目 / 合同 / 产品）

> 同类全部子 skill 强制引用；新增技能必须声明所属域并引用对应 spec。

| 域 | 位置 | 覆盖维度 | 引用入口 |
|---|---|---|---|
| 项目 | `L3-business/prompts/project-answer-spec.md` | 进度/范围/资源/风险/质量/成本 | 项目类 skill 全部引用 |
| 合同 | `L3-business/prompts/contract-answer-spec.md` | 主体/金额/付款/交付/风险/合规 | 合同类 skill 全部引用 |
| 产品 | `L4-proprietary/prompts/product-answer-spec.md` | 功能/定价/竞争/客户/落地 | 产品类 skill 全部引用 |

### 3.1 引用方式（SKILL.md 强制）

在 SKILL.md 增加「应答规范」节，以绝对路径引用所属 spec：

```markdown
## 应答规范
- 通用契约：L2-infra/prompts/answer-spec-base.md
- 域契约：L3-business/prompts/project-answer-spec.md
- 格式契约：L2-infra/prompts/format-spec-base.md
```

---

## 四、交付质量反馈闭环（数据闭环层）

> ADR-035 P4 数据闭环层。把 Rex 对交付结果的**问题反馈/纠正**默认沉淀为结构化记录，定期聚类 review，把复发/高危问题反哺到知识库、黄金 fixture、P2 契约。

### 4.1 闭环流程

```
Rex 反馈/纠正
   │  （默认行为：收到纠正立即记录）
   ▼
record.py ──► feedback.jsonl（git-tracked JSONL，每行一条）
   │
   ▼  每次反馈确认后立即自动触发 review（事件驱动，无 cron）
review.py ──► reviews/review-YYYYMMDD.md（只读建议，不改核心文件）
   │           · 按维度/域/严重度分布
   │           · 复发根因（≥2 次）
   │           · 高危单次项（high 首次即评估）
   ▼  Rex 拍板
   ├─ 收紧 P2 域契约「维度合格判据」+ 加 check_answer_contract.py 校验
   ├─ 加黄金 fixture（正例/反例）纳入 pre-commit
   ├─ 沉淀 docs/knowledge-base 文档
   └─ wontfix（须在 resolution 写明理由）
```

### 4.2 记录反馈（收到纠正时默认执行）

```bash
python3 L2-infra/components/delivery-quality/record.py \
  --domain <project|contract|product> \
  --dimension <data_fidelity|risk_grading|structure|format|timeliness> \
  --severity <high|medium|low> \
  --target <目标标识> \
  --description "具体描述" \
  --source <会话标识>
```

### 4.3 质量维度（统一分类）

| 维度 | 含义 | 示例 |
|---|---|---|
| data_fidelity | 数据准确性 / 事实错误 | 金额错、日期错、实体张冠李戴 |
| risk_grading | 风险定级偏差 | 该标红的标黄、该标黄的标绿 |
| structure | 结构/维度缺失 | 漏了付款条款分析、漏了资源维度 |
| format | 格式/信封不符 | 无溯源链、无时间戳、章节顺序错 |
| timeliness | 时效性 / 降级问题 | 用了旧数据却没声明、静默降级 |

---

## 五、answer-contract-guard（提交时应答契约校验）

> 位于 `.git/hooks/pre-commit` step 4 / `hooks/answer-contract-guard/`。
> 仅当 `prompts/` 下 spec/校验器/测试被改动时触发（ADR-035 P1 §10 eval 门禁）。

- **目的**：保证应答契约 spec / 校验器 / 黄金 fixture 三者同步
- **触发条件**：`prompts/` 目录下 spec 文件、校验器代码、测试 fixture 有改动
- **动作**：跑全量黄金基准测试，有失败即阻断提交
- **人工绕过**：紧急修复可用 `--no-verify`，事后必须补跑

---

## 六、子 Agent 与后台任务生命周期编排卫生（B6）

> 子类 **B6 运行时编排**：谁发起、谁收尾。
> 来源：2026-12-08「业务调研」僵尸卡片事故（AGENTS.md §子 Agent 生命周期收尾铁律）。
> 定位：P1-P3 管「单次应答质量」，B6 管「多任务/子会话生命周期」——防止失败 spawn 的会话、widget、进程残骸残留给 owner。

### 6.1 发起即须核实真启动（禁止只发起不核实）

| 信号 | 判定 | 动作 |
|---|---|---|
| `subagents list` / `sessions_history` 查得到 + 有 token 流转 | 真启动 | 正常跟踪 |
| `run-failed-before-reply` / 0 token / 启动即停 / 反复 timeout 切模型 | **未启动** | 不得当成功；按 6.3 收尾 |

### 6.2 widget / 进度卡反向清理（发起者负责）

- 凡 spawn 时建过 dashboard widget（尤其 `session:progress` 指向子 sessionKey），子会话**结束/失败/被清**后必须立即 `dashboard(action=read)` 复查。
- 指向已死会话（读历史返回 `No session found`）的 widget，立即 `widget_remove`，**不留僵尸卡**。
- 删除前先 read 快照，确认只动目标 widget；该操作可逆，需要时可重建（sessionKey 留空 = 指向当前会话）。

### 6.3 残骸清理三件套

1. **会话壳**：0 token / 已删会话——确认无落盘产出后不再重派。
2. **UI 卡**：按 6.2 移除指向死会话的 widget。
3. **进程**：派生的后台 exec 确认结束/失败后及时 `process kill`，不留游离 find/grep。

### 6.4 中断 / 限流 / 重启恢复后重派纪律

- 重派前先盘点自己此前 spawn 的子任务真实状态：**在跑 / 已完成已落盘 / 死壳**。
- 已完成且已落盘的**不重派**（避免重复劳动）；死壳先按 6.3 清理再决定是否重派。
- 判定「是否需要重跑」以实质产出是否落盘为准，不以卡片 stopped/running 状态为准。

---

## 七、会话间 Git 隔离与推送协作纪律（B7）

> 子类 **B7 运行时协作**：多会话并行开发时，Git 状态不乱、不互相踩、不强推。
> 来源：2026-12-08「11 个本地提交 vs 远端分叉」事故（并行会话 + 未同步 push 导致 rebase 才能合入）。
> 定位：B6 管「单会话内子任务生命周期」，B7 管「多主会话间共享同一仓库时的 Git 协作」——防止工作树污染、提交丢失、强推覆盖。

### 7.1 核心规则

| # | 规则 | 级别 | 机器门禁 / 自检 |
|---|---|---|---|
| B7-1 | **单会话单职责**：每个会话只改自己任务范围内的文件；禁止越界修改其他会话正在做的模块 | P0 | （自觉 + code review） |
| B7-2 | **推送前必 fetch**：任何 `git push` 前，先 `git fetch origin <branch>` 并确认本地是 fast-forward（`git merge-base --is-ancestor origin/main HEAD` 为 0） | P1 | pre-push hook：若本地落后于远端，直接阻断（禁止非 fast-forward push，除非明确 `--force-with-lease` 且 owner 授权） |
| B7-3 | **冲突即暂停**：推送时发现分叉/冲突，**立即暂停当前任务**，先解决同步问题再继续；禁止带着冲突继续做业务开发 | P0 | 自觉 + 规则要求（rebase 期间不做业务改动） |
| B7-4 | **冲突解决以远端为准**：rebase 时被动碰到的生成物冲突（资产清单、registry 等），以「重新生成」而非「手工合并」解决；代码冲突需读懂两边再合 | P1 | 生成物一律用脚本重生成 |
| B7-5 | **禁止 force push** 到受保护分支（main / master）；即使 owner 口头同意也不行，必须通过 PR 或显式 `--force-with-lease` 双确认 | P0 | pre-push hook + GitHub branch protection |
| B7-6 | **备份再 rebase**：大范围 rebase / 历史改写前，先 `git update-ref refs/backup/... HEAD` 做可恢复备份 | P2 | 自觉 |
| B7-7 | **推送失败不重试**：一次 push 失败，先诊断原因（网络？权限？冲突？hook？），**禁止无确认地重复执行同一命令** | P1 | 自觉 + 幂等检查 |

### 7.2 标准工作流

```
1. 开工前: git fetch origin main → 确认是 fast-forward → 若不是，先 rebase
2. 开发中: 各会话只改自己范围的文件
3. 提交前: pre-commit 全量门禁通过 + 隔离 index 提交
4. 推送前: git fetch → 确认 fast-forward → 跑 pre-push hook
5. 冲突时: 暂停业务 → 解决同步问题 → 重跑测试 → 继续
6. 推送后: 确认远端 HEAD == 本地 HEAD → 收尾
```

### 7.3 事故模式与对照

| 事故 | 触发哪条 | 根因 |
|---|---|---|
| 2026-12-08 11 提交分叉需 rebase | B7-2 + B7-3 | 并行会话各自提交未及时推送，历史分叉 |
| 2026-11-30 frontmatter 批量截断 | B7-1 | 单会话越界批量改 26 个文件（但这是单会话内的 bug，不归 B7） |

---

## 八、规则演进机制

### 7.1 四层变更的不同流程

| 层 | 变更流程 | 谁拍板 |
|---|---|---|
| **P0** | 提议 → owner 确认 → 改文件 → 通知所有 agent | Rex（owner） |
| **P1** | 提议 → 影响评估 → 三域回归测试 → 改 spec → 更新 checker | Rex + Jerry |
| **P2** | 域内 review → 改 spec → 域内 skill 回归测试 | 域负责人 + Rex |
| **P3** | skill 作者直接改（但不得自定义口径，只能引用 P1/P2） | skill 作者 |

### 7.2 质量反哺路径

交付质量闭环发现的问题，按严重度分流：
- **high 单次**：立即评估是否收紧 P2/P1 契约
- **≥2 次复发**：必须反哺——要么加契约，要么加 golden fixture
- **medium/low**：累计 review，批量处理

---

## 九、版本历史

| 版本 | 日期 | 变更 |
|---|---|---|
| v1.0 | 2026-12-08 | 运行与应答统一规则：整合 ADR-035 P0-P3 体系 + answer-spec-base + format-spec-base + 三域契约 + delivery-quality 闭环 + answer-contract-guard |
| v1.1 | 2026-12-08 | 新增 §六 B6 子 Agent 与后台任务生命周期编排卫生（僵尸卡片事故：发起即核实真启动 + widget 反向清理 + 残骸三件套 + 恢复后重派纪律） |
| v1.2 | 2026-12-08 | 新增 §七 B7 会话间 Git 隔离与推送协作纪律（11 提交分叉事故：单会话单职责 + 推前必 fetch + 冲突即暂停 + 禁强推 + 备份再 rebase） |

### 相关文件

- `docs/architecture/RULES-MAP-system-norms-v1.0.md` — 全系统规则地图 + 优先级关系
- `docs/architecture/adr/ADR-202610-035-prompt-rule-system.md` — 原始决策 ADR
- `L2-infra/prompts/answer-spec-base.md` — P1 内容契约
- `L2-infra/prompts/format-spec-base.md` — P1 格式契约
- `L2-infra/components/delivery-quality/` — 交付质量闭环
- `hooks/answer-contract-guard/` — 应答契约提交门禁
