# 资产建设统一规则 v2.0 —— 三支柱 + 全量门禁

> Jerry 🦞 · 2026-12-08 · v2.0
> 定位：**本系统所有资产建设的唯一权威规则**（组件/skill/文档/配置/记忆产物的新增与演进）。
> 取代/整合：BUILD-RULES v1.0 · docs/conventions/dev-standards.md · docs/conventions/multi-session-build.md · docs/conventions/delivery-acceptance.md · docs/conventions/commit-and-config.md · AGENTS.md 开发流程铁律 · pre-commit asset_gate 5-11 步 · capability-registry 所有门禁。
> 依据：三份独立调研（Ontology / Harness / FDE）+ 本系统 37 个 ADR + 13 条事故红线 + 全量机器门禁盘点。
> 见 `RULES-MAP-system-norms-v1.0.md` 了解整体规则地图与优先级关系。

---

## 0. 总纲

> **Ontology 让系统「懂业务」，Harness 让系统「可靠执行」，FDE 让系统「正确地长出能力」——三者构成 AI 能力建设的完整闭环。**
>
> **任何资产建设，都必须按本规则走**。低风险小改可裁剪阶段，但机器门禁不可省。

| 支柱 | 回答的问题 | 对应机器门禁 |
|---|---|---|
| **FDE**（怎么造） | 流程正确性 | pre-commit step 8 生命周期（设计/scheduling/health） |
| **Ontology**（懂什么） | 业务语义正确性 | pre-commit step 5 防重复 · step 6 强制登记 · step 7 自校验 |
| **Harness**（怎么跑） | 运行可靠性 | scheduler-guard（orphan+intent）· pre-commit step 10 生成物 |

### 资产类型与适用范围

| 资产类型 | FDE 阶段 | 机器门禁 | 说明 |
|---|---|---|---|
| 组件（L2/L3/L4） | 完整 5 阶段 | 全部 11 步 + scheduler-guard | 最重，需 DESIGN/VERIFICATION/registry |
| Skill（L2/L3/L4） | 可省略 DISCOVERY，DESIGN→BUILD→VERIFY | step 5-11（frontmatter 额外） | frontmatter 必填 |
| 文档（docs/） | 视内容而定 | step 0 secret / step 1 inventory / step 3 KB | 研究/设计文档入对应目录 |
| 配置（Gateway 等） | 轻量：调研→验证 | step 0 / step 2 配置快照 | 走 commit-and-config 约定 |
| 记忆产物（MEMORY/） | 由 memory-promotion-gate 治理 | — | 不属本规则范围 |

### 优先级关系（与系统整体规则一致）

1. **安全红线 > 一切**（明文凭据、客户数据外泄、企微只读）
2. **事故红线 > 流程**（13 条族 C 红线）
3. **机器门禁 > 文档描述**（pre-commit 阻断为准）
4. **本规则 > AGENTS.md 零散描述**（冲突以本文件为准）

---

## 一、FDE 支柱：五阶段建设流程（先调研→设计→评审→建设→验证）

业界收敛到 **Spec-Driven Development**：spec 是一等公民和唯一事实源，代码是 spec 的生成产物。「先访谈用户再写 spec」是官方明确动作，且**写好后开新会话建设**。

### 1.1 五阶段总览

```
INTAKE(go/clarify/kill) → ①DISCOVERY(0未决项/可测/业务方签字)
 → ②DESIGN(spec+design+ADR+验收标准; 双向追溯/简单性/sign-off)
 → ③REVIEW(独立上下文对照规格; 需求逐条met/会签)
 → ④BUILD(新会话+tasks+TDD; CI/hook全绿+危险操作人工)
 → ⑤VERIFY(真跑+证据+收敛+复盘; 证据背书+owner确认→入册)
 →(事件/复盘)回流 ①/②
```

| 阶段 | 做法 | 交付物 | 准出门禁 |
|---|---|---|---|
| **0 INTAKE**（可选） | 业务问题/角色/痛点/可观测结果/价值成本 | intake.md | 🧑 owner：go / needs-clarification / kill（带理由 kill 也合法） |
| **1 调研 DISCOVERY** | Agent 以顾问身份做**多轮选择题式访谈**直到能写规格；必要外部/代码库调研；显式 out-of-scope；**三查**（查架构/查官方文档/查现有资产） | discovery.md（目标/干系人/现状/用户故事）+ 0 个未决项 | 🖥️ `capability_registry.py --query <kw>` 查已有能力（防重复）；🖥️ 无遗留 `[NEEDS CLARIFICATION]`、每故事可测；🧑 业务方签字 |
| **2 设计 DESIGN** | 基于已批准需求做技术设计；**先定验收标准/eval rubric 再写实现**（20 条真实用例起步）；**六问**逐条自答；生成 ADR | spec.md（EARS/SHALL，禁 HOW）、design.md（架构/时序/数据流/错误/测试策略）、ADR、acceptance.md | 🖥️ 需求↔设计双向追溯、简单性/反过度设计门；🧑 设计评审 sign-off。**未过审禁止开工，禁止先开发后补设计** |
| **3 评审 REVIEW** | **未参与建设的独立上下文**对照 spec+acceptance 逐条核对 | review.md（每条 met/gap/N/A 回链，skip style） | 🖥️ 遗留 0 或书面接受；🧑 评审人+（必要时）安全会签 |
| **4 建设 BUILD** | 干净会话按 tasks.md（契约/场景派生、标依赖、回链需求）逐任务实施；TDD：contract→integration→e2e→unit→source；单会话 ≤约500 非测试行；**多会话并行**走任务卡协议 | tasks.md 逐任务完成 + 测试 | 🖥️ pre-commit 0-11 全套门禁（见 §四）；🖥️ 每任务独立 inspect；🧑 危险/不可逆/生产写人工批准 |
| **5 验证 VERIFY** | **交付验收 7 步法**（独立审计）；真实运行验收（安全/网络用**真实 HTTP**、模拟人工 E2E）；按 rubric 跑 eval，converge | verification.md（**命令+输出+截图**证据；LLM-judge 0-1/pass-fail + 人工抽检）；registry 入册 + 资产清单四同步；retro.md | 🖥️ 每条验收有 verifier 证据或书面例外；🖥️ 需自动运行的有可持续触发（launchd/cron + manifest + 真实 kickstart）；🧑 owner 按 DoD 确认 done 才准入册 |

### 1.2 建设前三查（强制，与 dev-standards 对齐）

| # | 查什么 | 怎么查 | 不通过怎么办 |
|---|---|---|---|
| 1 | 系统架构 | 读 `docs/architecture/00-system-architecture.md` 分层契约 + ADR-001 | 定位不确定→问 owner，不猜 |
| 2 | AI Agent 官方文档 | 查 OpenClaw 官方文档 + provider 文档 | 原生能力能搞定就不造轮子 |
| 3 | 现有资产 | `capability_registry.py --query <关键词>` + `--list` 扫全表 | 已有则复用/扩展，不重复建设 |

### 1.3 设计六问（强制，逐条自答）

1. **业务问题是什么？**（非"我要做个组件"，而是"解决谁的什么痛点"）
2. **为什么不能用现有能力解决？**（必须列出现有能力的具体缺口）
3. **放在哪一层？**（L0~L4 层级归属，依据 ADR-001）
4. **输入/输出契约是什么？**（参数 schema、返回结构、错误码）
5. **失败了怎么办？**（降级路径、幂等、补偿、可观测信号）
6. **怎么证明做成了？**（验收标准 + 可运行的测试命令）

### 1.4 多会话并行建设（任务卡协议，与 multi-session-build 对齐）

- **架构一致**：每个会话严格遵循分层契约
- **资产共享**：已建成组件/设计/决策/技能跨会话可见可复用
- **互不冲突**：同组件并发时通过任务卡分工，避免覆盖
- **任务卡要素**：任务ID / 归属组件 / 改动文件列表 / 负责人 / 状态 / 依赖
- **提交隔离**：用隔离临时 index（`GIT_INDEX_FILE`）提交，不污染共享 index
- **同步机制**：完成即 push，其他会话 pull --rebase，遇冲突先沟通

### 1.5 裁剪规则

- **低风险小改**（如修 bug、加配置项、文档修正）：①② 可合并为一段设计说明，③ 可跳过，④⑤ 机器门禁不可省
- **中风险扩展**（已有组件加功能）：DISCOVERY 可简化为「需求说明 + 影响分析」，其余完整走
- **高风险新建 / 跨系统 / 受监管**：完整 5 阶段 + 独立评审 + 安全会签
- **裁剪必须显式声明**：在设计文档开头写「裁剪说明：跳过 XX 阶段，理由 YY」，无声明按完整流程卡

---

## 二、Ontology 支柱：业务语义能力（五要素 MVBO）

> 给概率性 LLM 配确定性符号骨架，让 AI 从「生成文本」进化为「在受约束世界里可靠运营」。
> 标杆：Palantir Foundry Ontology。

### 2.1 五要素（统一词汇，直接对标业界）

| 要素 | 语义 | 工程对应 | Agent 如何消费 |
|---|---|---|---|
| **业务对象** Object | 企业真实事物（客户/合同/订单/资产…） | Object Type ≈ 表；Property ≈ 列；强类型 Value Type | 检索、过滤、展示的对象模型 |
| **对象关系** Relation | 对象间语义联系（属于/依赖/包含…） | Link Type：双向、基数、可带属性、自反 | 图遍历/沿关系发现 |
| **业务规则** Rule | 不变式/约束/状态机/派生逻辑 | 确定性 Function + Submission Criteria + SHACL/Pydantic | **写入前硬校验闸门**：违规回喂自纠，而非靠模型自觉 |
| **操作动作** Action | 改变世界的「动词」 | Action Type：参数 schema + 前置条件 + 副作用 + 审计；自动 surface 为 tool | 只提议不提交：propose→review→commit |
| **安全权限** Security | 谁能看/谁能动 | Roles(RBAC) + 行列级(ABAC) + Marking(CBAC) + default:deny | 人与 Agent **同一套**权限；Agent 默认 stage-only |

### 2.2 铁律

- **Don't let the LLM guess the rules** —— 规则封装为确定性 Function/校验器，LLM 调用而非推理。
- **语义必须配动力学**（"semantics must be paired with kinetics"）：只有对象没有动作的系统是死的。
- **本体（T-Box）≠ 知识图谱（A-Box）**：GraphRAG/Neo4j 做实例抽取与检索，规则/动作/权限要自建。
- **权限不靠模型自觉**：Text2Cypher 不直连生产；读时过滤 ≠ 写/下游安全；Agent 写默认 staging + 人审。
- **关键事实双时态**：事实作废不删除，带 valid_from/to + provenance，保审计链。
- **核心对象/动作/权限 prescribed 先行**（人定义），长尾实体 learned 归并——不一上完整 OWL，从 YAML 五段式起步。

### 2.3 最小可行本体（MVBO）落地模板

```yaml
ontology:
  id: <domain>-ops
  version: 1
  domains: [...]
object_types:
  - id: <object>
    key: <primary_key>
    properties:
      - {name: ..., type: ..., required: bool, pii: bool}
    security: {markings: [...], row_policy: ...}
relation_types:
  - {from: a, role: ..., to: b, cardinality: "1:N"}
rules:
  - {kind: constraint, on: object, expr: "...", severity: error}
  - {kind: state_machine, on: object, transitions: [...]}
action_types:
  - id: <action>
    on: <object>
    parameters: {...}
    preconditions: [...]
    requires_human_approval: bool
    audit: true
security:
  roles: [...]
  agent_principals:
    - id: jerry
      allowed_actions: [...]
      write_mode: stage_only
```

**多目标编译**：Action → JSON Schema（OpenAI Structured Outputs）/ MCP tool（发现+ACI）/ Pydantic 校验 / SHACL / 图 DDL / 权限策略。
**运行时链**：`参数 schema 校验 → rules/SHACL/Pydantic 校验 → PEP 授权(RBAC+ABAC+marking) → (人审? scenario) → 写对象(带有效期+溯源) → side effects → 审计血缘`。

### 2.4 与 capability-registry 的对应

- Object/Relation → capability 的 `interfaces` / `entry`（可检索）
- Action → capability 条目本身（一个 Action = 一个可调用能力）
- Security → capability 的 `domain` / `authority` + 各组件自己的权限实现
- 新增能力必须在 registry.yaml 登记（pre-commit step 6 强制），**entry 必须是可直接调用的路径/命令**

---

## 三、Harness 支柱：可靠流程执行能力

> 可靠性几乎全部来自 Harness，而非模型：工具循环 + 持久化状态机 + 检查点 + 审批中断 + 可观测。
> 流程完整性 = 可恢复 × 可干预 × 可观测，缺一长任务不可信。

### 3.1 业界收敛核心机制

| 能力 | 最佳实践 | 本系统对应 |
|---|---|---|
| 执行循环 | Runner 确定性循环；tool_not_found→错误回灌模型自愈 | session-recovery + agent runtime |
| 检查点 | **每 super-step 落盘**；time-travel 重放 | session-recovery |
| 审批 | = **持久化中断**（非 input()）：状态存服务端、快照鉴权防重放、副作用工具带**幂等键** | 写治理 propose→commit 闸门 |
| 重试 | 节点级一等配置：指数退避、只重试可能成功的错误、单次超时 | model-scheduling 路由 + 限流 |
| 补偿 | Saga：不可逆动作登记 compensate()；文件类用 checkpoint rewind | reliability-auto-recovery |
| 编排 | 子任务首要价值是**上下文隔离+屏障汇总**；强耦合共享可写状态勿盲目拆多 agent | subagents + sessions_spawn |
| 持久化 | 执行状态与业务状态落同一处；无状态 reducer 可重放 | ADR-012 + ADR-006 |
| 可观测 | rationale→action→observation 全程 trace | observability 组件 + trace_id |
| 调度接线 | manifest.yaml + plist + 真实加载，三缺一即阻断 | scheduler-guard（orphan + intent_not_wired） |

### 3.2 铁律

- **把 Agent 写成无状态 reducer**：每步落检查点，副作用带幂等键放进可重放 Activity，人是一次持久化的中断，决策与动作进同一条 trace。
- **审批 ≠ 恰好一次**：崩溃恢复可能重复执行（如重复付款），副作用动作必须分配稳定幂等键由下游原子去重。
- **HITL 拦截在动作执行前**（intercept BEFORE the risky op）；沉默绝不是同意（unanswered → wait/refuse）。
- **先问「这步能否用确定性 workflow 固定」**：把模型自由度限制在真正需动态决策的节点。
- **为模型设计工具（ACI）**：工具语法/输出格式/错误反馈/约束直接决定犯错率；优化工具的时间超过优化提示词。
- **状态对象带版本号**；多 agent 光存消息不够，要持久化「调度游标（轮到谁）」。

### 3.3 最小可靠执行状态机

```
Run 级（每次长任务）:
  PLANNED → CHECKPOINTED(每 super-step) → WAITING_HUMAN(持久态,进程可死)
           → RESUMABLE(重放确定性步骤,幂等键去重) → DONE / FAILED→COMPENSATED
Step/Tool 级:
  PLANNED → GUARDRAIL_CHECK(pre) ─fail→ BLOCKED
          └pass→ NEEDS_APPROVAL ─reject→ REJECTED
                           └approve→ GUARDRAIL_REVALIDATE → SCHEDULED → RUNNING(带 idempotency_key)
  RUNNING ─ok→ SUCCEEDED(写 observation)
          ─transient→ RETRYING(backoff)→RUNNING
          ─fatal→ FAILED → COMPENSATING → COMPENSATED
```

### 3.4 调度接线要求（与 scheduler-guard 对齐）

> 需自动运行的脚本必须有 launchd/cron 调度 + scheduler-guard manifest 登记 + plist 真实加载，三者齐备才算闭环。

- **manifest 登记**：`scheduler-guard/manifest.yaml` 是调度资产清单唯一权威
- **三处同步**：`~/Library/LaunchAgents/` + `scheduler-guard/LaunchAgent/` 模板库 + `manifest.yaml`
- **门禁**：`scheduler-guard/audit.py` 检测 orphan（有 plist 没登记）+ intent_not_wired（声明 scheduled 但没接线）
- **验证口径**：用 `launchctl bootstrap/kickstart` 真实触发验证，**禁止仅凭 `ls plist` 或 `launchctl list` 就当已生效**
- **PATH 约定**：禁止在 plist 里靠 `source ~/.zshenv` 获取 PATH；用绝对路径兜底（`shutil.which` + 候选路径）

---

## 四、机器门禁总表（pre-commit 0-11 + 独立门禁）

> 规则必须转成机器门禁——能机器判的一律做成 hook/CI/状态机，禁止只停留在文档。
> 唯一入口：`L2-infra/components/config/asset_gate.py`（pre-commit / safe_commit / CI 三处同一套判定）。

| Step | 门禁名 | 执行命令 | 阻断条件 | 对应支柱 |
|---|---|---|---|---|
| 0 | 明文凭据扫描 | `secret_scan.py` | 暂存区含疑似明文凭据 | 安全（最高优先级） |
| 1 | 资产清单新鲜度 | `gen_asset_inventory.py --check` | 清单漂移（自动重生成并 add） | A1（流程） |
| 2 | 配置快照提醒 | （仅提醒） | `~/.openclaw/openclaw.json` 未快照 | A5（提交） |
| 3 | 知识库 schema + INDEX 同步 | `kb_index.py --validate` + ADR 跨目录普查 | schema 不合规 / ADR 短号撞号 | B（运行） |
| 4 | 应答契约黄金基准 | `check_answer_contract.py` | prompts/ 下 spec/校验器/测试改动触发 | B（运行） |
| **5** | **防重复建设** | `capability_registry.py --check --staged` | 新脚本命中重复家族（OA/ONES 导出等） | A4（登记） |
| **6** | **强制登记** | `capability_registry.py --coverage` | 新增组件/skill 未入 registry.yaml | A4（登记） |
| **7** | **注册表自校验** | `capability_registry.py --validate` | entry 路径不存在 / health 探针失败 | A4（登记） |
| **8** | **生命周期·设计** | `capability_registry.py --lifecycle --require-design` | 新增资产无 DESIGN 文档 | A1（流程） |
| — | 生命周期·新增 | `--lifecycle --require-health --require-scheduling` | 新增资产无 health 探针 / 无 scheduling 声明 | A3（Harness） |
| 9 | SKILL frontmatter | `skill_frontmatter_check.py` | skill 缺 frontmatter 字段 | A4（登记） |
| 10 | 生成物 force-add | `tracked_artifact_check.py` | 已跟踪却命中 .gitignore 的文件 | A5（提交） |
| 11 | 伪 UTC 时间戳 | `utc_timestamp_check.py` | 用本地时间伪装 UTC | A3（Harness） |
| — | 调度接线对账 | `scheduler-guard/audit.py` | orphan / intent_not_wired | A3（Harness） |
| — | memory-promotion-gate | `memory-promotion-gate/promote.py` | high-risk 拦截 / 幂等去重 | —（记忆层） |

---

## 五、提交与入库规则（与 commit-and-config 对齐）

### 5.1 配置变更约定

- 任何配置变更（Gateway config / 环境变量 / plist）必须可追溯、可回滚、不丢失
- `~/.openclaw/openclaw.json` 变更后走配置快照流程
- 新增 plist 后三处同步（见 §3.4）

### 5.2 生成物入库红线

- **生成物一律不入库**：测试产物 / 运行时日志 / output 报表 / 客户数据 / `.bak` / state 快照
- 需要忽略就在**就近或根 `.gitignore` 入库规则**
- 历史误跟踪用 `git rm --cached <path>`（磁盘保留）脱管
- **禁止用 `git add -f`** 强行加入命中忽略规则的文件
- 确属刻意保留（如 `.gitignore` 本体）→ 在 `tracked_artifact.allowlist` 逐行精确登记 + 理由
- **机器门禁**：pre-commit step 10 `tracked_artifact_check.py`

### 5.3 提交隔离规范（与 git index 共享红线对齐）

- **禁止凭失真 `git status` 就去 `git reset --mixed`/`checkout`**——那会动到并行会话的在途暂存
- **禁止把自己的 result 写进非本人任务的归档**：发现文件被多线污染时，停手汇报，不擅自还原其他会话状态
- **多会话提交用隔离临时 index**：`GIT_INDEX_FILE=$TMPIDX git read-tree HEAD` → add → write-tree → commit-tree → update-ref
- **绝不将错就错造空 commit / 多余 commit**：用户基于你给的前提拍板后，动手前先复核前提

### 5.4 资产变更四同步

> 升级（2026-12-15）：四同步已成为**系统级强制门禁**，上位规范为 `docs/conventions/version-management.md`（版本/变更唯一权威源）。本节省略执行细节，只保留与建设上下文相关的说明。

> 改 registry 必须同步四样，缺一即漂移：
> 1. `registry.yaml` 本体
> 2. `docs/architecture/01-asset-inventory.md` 资产清单
> 3. `docs/knowledge-base/` 派生索引（如 capability_index 指纹）
> 4. 测试（回归用例 + 新功能用例）
>
> 变更分级（L1/L2/L3）、版本三源一致、CHANGELOG 要求见 `version-management.md`。

---

## 六、测试与验收规则（与 delivery-acceptance 7 步法对齐）

### 6.1 交付验收 7 步法（任何"宣称完成"的长任务强制）

| Step | 动作 | 目的 |
|---|---|---|
| 1 | 清空上下文，独立审计 | 防自欺（自己验证自己的产出天然有结构盲点） |
| 2 | 契约对齐检查 | 对照 DESIGN/spec 逐条核对 |
| 3 | 全入口覆盖执行 | 不只测 happy path，所有入口都跑一遍 |
| 4 | 黄金基准对比 | 与 known-good 输出 diff |
| 5 | 幂等性测试 | 跑两次结果一致 |
| 6 | Bug 修复的调用点扫描 | 确保修复不改坏其他地方 |
| 7 | 视觉验收 | UI/Web 项目必做（截图对比） |
| 8 | 回归测试锁定 | 新增测试纳入 CI，防止复发 |

### 6.2 测试规范铁律

- Web/安全功能验收必须用**真实 HTTP**；**禁止**用 FastAPI TestClient 测试网络安全/Cookie/访问控制
- 所有 E2E 自测务必使用**真实的模拟人工操作**的方式进行
- E2E 测试必须覆盖**真实用户操作路径**
- 后端 API 应同时兼容**多种输入格式**
- **先定验收标准，再写测试，再写代码**（TDD）
- **隔离测试防误触铁律**（2026-12-08 事故：自测脚本 `$$` 跨 exec 调用不一致 → `cd` 失败后仍在主仓 cwd 继续执行 → 截断 registry.yaml 52KB→17B + 删 .gitignore）：
  - 隔离/临时测试脚本**必须**以 `set -euo pipefail` 开头（cd 失败即终止，禁止继续执行）；
  - 所有 `cd` 到临时目录后**必须**校验 cwd（`cd "$T" || exit 1` + `pwd` 断言），杜绝「cd 失败仍继续」；
  - 测试用临时目录**不得**用跨调用不稳定的变量（如 `$$`）；用固定前缀 + `mktemp -d` 并持久化路径；
  - 测试写文件**必须**用**绝对路径**（`"$TESTDIR/..."`），禁止裸相对路径（cwd 错误时会打到真实仓库）；
  - 对真实仓库的写操作（覆盖/删除文件）前，先 `git status` 确认 cwd 正确；
  - 测试结束**必须**自检：`git status` 对比测试前基线，发现意外改动立即恢复。

### 6.3 验收证据要求

- 证据不是「all tests pass」——必须给**命令 + 输出/截图**，可复核
- 每条验收标准必须有对应的 verifier 证据或书面例外
- 关键操作（配置变更、数据迁移）必须附前后对比证据

---

## 七、文档命名与目录规范

| 文档类型 | 命名格式 | 位置 |
|---|---|---|
| 需求文档 | `PRD-<topic>-<version>.md` | docs/architecture/ |
| 设计大纲 | `DESIGN-OUTLINE-<topic>-<version>.md` | docs/architecture/ |
| 详细设计 | `DESIGN-DETAIL-<module>-<version>.md` | docs/architecture/ |
| 实现计划 | `IMPLEMENTATION-PLAN-<version>.md` | docs/architecture/ |
| 验证报告 | `VERIFICATION-<phase>-<version>.md` | docs/architecture/ |
| 调研/研究 | `RESEARCH-<topic>-<version>.md` | docs/research/ |
| 架构决策 | `ADR-<date>-<id>-<title>.md` | docs/architecture/adr/ |
| 运行手册 | RUN-RULES / runbooks | docs/architecture/ + docs/runbooks/ |
| 组件 DESIGN | `DESIGN.md` / `DESIGN-v<x>.md` | 组件目录内 |
| 组件 VERIFICATION | `VERIFICATION.md` / `VERIFICATION-v<x>.md` | 组件目录内 |

---

## 八、规则演进与冲突仲裁

### 8.1 新增/修改规则

- 新增规则必须声明：**所属族（A/B/C）+ 优先级层级 + 对应支柱（如属资产建设）**
- 修改规则必须：更新版本号 + 变更历史 + 回链 ADR（如属架构决策）
- 规则冲突时按优先级仲裁（见 §0.3），无法判定时 escalate 给 owner

### 8.2 版本历史

| 版本 | 日期 | 变更 |
|---|---|---|
| v2.0 | 2026-12-08 | 统一资产建设规则：整合 dev-standards / multi-session-build / delivery-acceptance / commit-and-config / pre-commit 11 步门禁 / capability-registry / scheduler-guard / AGENTS.md 开发铁律；三支柱框架 + 全量门禁总表 |
| v1.0 | 2026-12-08 | 三支柱框架版：Ontology × Harness × FDE 理论框架（已被 v2.0 取代，保留作历史参考） |

### 8.3 相关文件

- `docs/architecture/RULES-MAP-system-norms-v1.0.md` — 全系统规则地图 + 优先级关系
- `docs/research/RESEARCH-ontology-enterprise-semantics-v1.0.md` — Ontology 调研
- `docs/research/RESEARCH-harness-reliable-execution-v1.0.md` — Harness 调研
- `docs/research/RESEARCH-fde-spec-driven-construction-v1.0.md` — FDE 专家式建设调研（Spec-Driven Development，14 个实测 URL）
- `L2-infra/components/config/asset_gate.py` — 机器门禁统一入口
- `L2-infra/components/config/capability-registry/` — 能力注册表
- `L2-infra/components/scheduler-guard/` — 调度接线门禁
