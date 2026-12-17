# DESIGN-OUTLINE — 项目交付台账方法论（PDL）v1.0（待评审）

- 状态：**待 Rex 评审** · 2026-12-16 · 归属 Jerry🦞
- 落层：**L3 通用业务层**（skill：`project-delivery-ledger`，运行时无关）
- 性质：**重构抽取**——从 L3 `bangcle-project-summary` 抽出去梆梆化的通用方法论契约
- 继承关系：**父契约**。L4 `customer-project-register`（CPR）继承本契约并叠加 Bangcle 专有适配器
- 关联：`DESIGN-OUTLINE-customer-project-register-v1.0.md`（子，L4）

> **裁剪声明**：本资产与其子 CPR 构成跨层新建+重构，按 BUILD-RULES v2.0 §1.5 属**高风险**，**走完整 FDE 五阶段，不裁剪**；本文件仅为阶段②DESIGN 的大纲（OUTLINE），评审 sign-off 前禁止 BUILD。

---

## 1. 业务问题（设计六问 1）

四个客户汇总任务（建行/山东城商行/华夏信用卡/合肥梆梆）反复手工回答同一个通用问题：

> "某客户名下的项目**实际交付得怎么样**——有哪些项目/合同、各工作项与履约义务处于什么状态、谁负责、交了什么凭证？"

该问题**不依赖任何具体系统**：换一家企业、把 ONES/OA 换成 Jira/Salesforce，台账口径依然成立。当前痛点是这套口径被埋在 Bangcle 专属 skill 和 `/tmp` 脚本里，无法被非 Bangcle 场景复用，也没有强制校验 → 每次口径漂移。

## 2. 为什么现有能力不能解决（六问 2）

- `skill-bangcle-project-summary`：含正确的台账直觉，但混杂 `ones.bangcle.com` 端点、Bangcle 主体等专有内容，且无确定性执行器。
- 注册表三查（`capability_registry.py --list`，2026-12-16）：有原子取数（`ones-export`/`oa-ledger-export`/`delivery-center`）与 CDI 编排，但**无运行时无关的"交付台账方法论契约"**。
- 缺口：一个只定义"台账长什么样、数据怎么算合格、结论怎么标证据"，而不关心数据从哪个系统来的 **L3 契约层**。

## 3. 放在哪一层（六问 3）

L3。判据（`02-generic-business-layer.md` §1.3）：**跨场景通用、运行时无关、换业务场景无需改**。
本资产**不含**任何端点 URL、鉴权、Bangcle 主体名/产品名；具体系统接入由 L4 适配器实现。依赖方向仅 **L4 → L3**，L3 不反向依赖任何专有层。

## 4. 输入/输出契约（六问 4）

L3 只定义**端口（port）与数据模型**，不定义取数实现：

### 4.1 抽象源端口（由 L4 实现，L3 仅定契约）
```
ProjectSource:
  enumerate_projects(customer_ref) -> [Project]          # 必须含全部类型：正式/POC/提前实施
  enumerate_work_items(project)    -> [WorkItem]
  enumerate_obligations(project)   -> [PerformanceObligation]
  snapshot_proof()                 -> FetchProof          # 分页触顶标志 + 快照时间 + 来源 URI
ContractSource:
  enumerate_contracts(customer_ref) -> [Contract]
  snapshot_proof()                  -> FetchProof
```
> L3 不实现这些端口；CPR（L4）提供 `OnesProjectSource` / `OaContractSource` 适配器。换系统=换适配器，台账契约不变。

### 4.2 标准台账数据模型（运行时无关）
| 对象 | 关键字段 |
|---|---|
| CustomerEntity | 规范名 / 别名[] / 排除主体[] / 消歧状态(resolved/ambiguous) |
| Contract | 合同号 / 名称 / 甲方 / 乙方 / 最终用户 / 金额 / 币种 / 状态 / 服务期 / 时效戳 |
| Project | 项目号 / 名称 / 类型(正式/POC/提前实施/补充) / 状态 / 年份 |
| WorkItem | 编号 / 名称 / 状态 / 责任人 / 类型 / 附件数 / 评论数 |
| PerformanceObligation | 编号 / 描述 / 产品线归类 / 状态 |
| Link | contract_no ↔ project_no / **confidence(exact/fuzzy/none)** / evidence |

### 4.3 输出
统一 **交付台账**（规范列见 §5）+ 溯源链；承载格式（Markdown/Excel）由 L4 渲染，L3 定义列与必填语义。

## 5. 核心方法论（L3 的真正资产）

1. **证据三档**：每条事实标【已验证 时间戳|来源】/【推断】/【缺失】；降级数据必须带质量信号。
2. **Identity-before-retrieval**：先 resolve 唯一客户实体（含同名歧义），再取数；未 resolve 不允许出账（防错误合并主体）。
3. **映射三档语义**（业界 ER「精确键 + 边界对」借鉴）：
   - `exact` 高置信键命中 → 自动；
   - `fuzzy` 启发式边界对 → 必须人工确认，禁止静默合并；
   - `none` 无键（POC/提前实施/历史）→ 显式列为"无合同映射"，**禁止强行配对或丢弃**。
4. **账实恒等不变式（规则，确定性硬校验，非模型自觉）**：
   - 工作项计数 = 各状态计数之和；
   - 履约义务总数 = 已完成 + 未完成；
   - 映射合同数 = exact + fuzzy + none 分档计数之和 = 两侧参与配对总数；
   - 项目数 = 台账行数（无重复无遗漏）。
   任一不满足 → fail-closed，禁止出报告。
5. **只陈述交付事实，不下管理结论**（复盘/画像/回款归其他能力）。
6. **P2 应答契约强制**：复用 `L3-business/prompts/project-answer-spec.md` + P1 `answer-spec-base.md`，落盘跑 `check_answer_contract.py`，exit≠0 阻断。

## 6. 失败了怎么办（六问 5）

- 数据源不可用/分页触顶不确定 → **判缺陷而非正常输出**，标【缺失】并阻断或显式降级（呼应"数据源不可用即缺陷"红线）。
- 实体歧义 / fuzzy 映射 → 不停猜，输出歧义清单交人工闸；等待可跨天，状态持久化。
- 恒等式校验失败 → fail-closed 回喂重做，不交付。
- 时效不一（OA 旧台账 vs ONES 实时）→ 显式双时间戳 + 降级声明。

## 7. 怎么证明做成了（六问 6 · 验收）

- AC-L3-1：台账 schema、三档证据、映射三档、恒等式规则均有**纯逻辑、无 IO 依赖**的校验器与单测（运行时无关可证）。
- AC-L3-2：不出现任何端点/鉴权/厂商主体字样（静态扫描门）。
- AC-L3-3：P2 契约引用与 check_answer_contract 路径有效。
- AC-L3-4：L4 CPR 能仅通过实现 §4.1 端口即复用全部 L3 规则（继承可用性验证）。
- AC-L3-5：从旧 `bangcle-project-summary` 迁移后，通用部分 100% 有归属、无丢失（diff 核对）。

## 8. 资产形态与目录（拟）

```
L3-business/skills/project-delivery-ledger/
├── SKILL.md                 # 方法论（去梆梆化，frontmatter 强制）
├── contracts/
│   ├── ledger-schema.json   # §4.2 数据模型 JSON Schema
│   └── source-ports.md      # §4.1 抽象端口契约
├── assets/delivery-ledger-template.md
├── rules/
│   └── invariants.py        # §5.4 恒等式/三档 纯逻辑校验器（无 IO）
└── tests/                   # 规则单测（运行时无关）
```

## 9. 迁移与继承

| 来源 | 处置 |
|---|---|
| `bangcle-project-summary/SKILL.md` 通用段（证据三档/台账列/P2 引用/验证清单） | **迁入** L3 PDL 并去梆梆化 |
| 同文件 ONES 端点、GraphQL 语法、Bangcle 主体范例 | **下沉** L4 CPR references |
| `assets/delivery-ledger-template.md`、模板测试 | 迁入 L3（模板保持通用列） |
| 旧 skill 名 | 迁移完成后改为指向 CPR/PDL 的薄路由或废弃（在 DETAIL 定迁移步骤与回滚） |

## 10. 与子资产（L4 CPR）的边界

- L3 PDL 回答"**合格的交付台账是什么、如何校验**"；L4 CPR 回答"**在 Bangcle 的 ONES/OA 上如何确定性地把它算出来**"。
- 五阶段流水线、状态机、人工闸、Bangcle 主体消歧、ONES/OA 适配器均属 L4，不进 L3。

## 11. 里程碑（与 CPR 联动）

```
PDL OUTLINE（本文）+ CPR OUTLINE → 评审 sign-off
 → PDL DETAIL（schema/端口/校验器接口，先定）→ CPR DETAIL（继承 PDL，定适配器/阈值/迁移）
 → BUILD：先 L3 PDL（契约+纯校验器）→ 再 L4 CPR（实现端口+引擎）→ CDI 接线
 → 联合 VERIFY（四实例数字回归）
```

## 12. 已拍板决策（Rex 2026-12-16 16:32）
1. L3 **仅放"契约 + 纯逻辑校验器"**，不含 Markdown 渲染助手（渲染归 L4，保运行时无关纯净）。
2. 旧 `bangcle-project-summary` 迁移后**保留薄路由**一段时间指向 PDL/CPR，避免断链。
