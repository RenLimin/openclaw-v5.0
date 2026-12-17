# DESIGN-OUTLINE — 客户项目汇总台账引擎（CPR）v1.0（待评审）

- 状态：**待 Rex 评审** · 2026-12-16 · 归属 Jerry🦞
- 落层：**L4 专有业务层**（拟 `L4-proprietary/components/customer-project-register/`）
- 性质：**基于已建成资产的重构**（refactor），非全新建设、非简单升级
- **继承关系：子实现**。继承 L3 `project-delivery-ledger`（PDL，父契约），实现其抽象源端口并叠加 Bangcle 专有规则
- 关联：`DESIGN-OUTLINE-project-delivery-ledger-v1.0.md`（父，L3）；重构对象 L4 `customer-delivery-intelligence`（CDI-001）、L3 `skill-bangcle-project-summary`

> **裁剪声明**：本资产为跨层新建+重构（L4 新组件 + L3 skill 重构 + CDI 接线），按 BUILD-RULES v2.0 §1.5 属**高风险**，**走完整 FDE 五阶段（INTAKE→DISCOVERY→DESIGN→REVIEW→BUILD→VERIFY），不裁剪**。本文件为阶段②DESIGN 的大纲；**评审 sign-off 前禁止 BUILD**，禁止先开发后补设计。

---

## 1. 背景：四个真实任务暴露的问题

已完成 4 个「以客户/最终用户命名」的项目汇总任务，方法论高度一致，但 3/4 靠临时脚本（`/tmp/*.py`）手工完成，不可复现、口径漂移：

| 客户 | OA 合同 | ONES 项目 | 履约义务 | OA↔ONES 映射 | 实际执行方式 |
|---|---|---|---|---|---|
| 中国建设银行 | 14 / ¥5.62M | — | — | — | 走 CDI（唯一实例） |
| 山东城商行联盟 | 20 / ¥12.37M | 42 | 已统计 | 11 份精确 | **tmp 临时脚本** |
| 华夏银行信用卡中心 | 27 | 20 | 114 | billid 关联 | **tmp 临时脚本** |
| 合肥梆梆信息科技 | 119 / ¥9.44M | 100 | 663 | 33 份精确 | **tmp 临时脚本** |

四个任务反复手工做同一件事：双源实时取数 → 实体归一消歧 → OA合同↔ONES项目映射 → 履约义务/产品线聚合 → P2 契约报告 + Excel + fail-closed 校验。
**其中"台账长什么样、如何校验"属 L3 PDL；"在 Bangcle ONES/OA 上如何确定性算出来"属本资产 CPR。**

## 2. DISCOVERY 三查结论（BUILD-RULES §1.2，强制）

| 查 | 结论（2026-12-16） |
|---|---|
| ① 系统架构 | 读 `00-system-architecture.md` + `02-generic-business-layer.md` §1.3：强绑 ones.bangcle.com/OA 内部端点/梆梆主体 → 属 **L4**；通用台账契约属 L3。依赖方向 L4→L3 |
| ② AI Agent 官方文档 | LangGraph 官方：确定性状态图 / state schema / checkpointer / interrupt 人工闸 / durable execution（见 §4） |
| ③ 现有资产（`capability_registry.py --list`） | 已有原子取数 `ones-export`/`ones-auth`/`oa-ledger-export`/`delivery-center`、编排 `customer-delivery-intelligence`、待重构 `skill-bangcle-project-summary`；**无"双源客户项目汇总台账引擎"，能力缺失成立，不构成重复** |

## 3. 现有两个资产的真相（为什么重构而非直接用）

| 资产 | 现状 | 病根 |
|---|---|---|
| L3 `bangcle-project-summary` | 仅 SKILL.md + 模板 + 1 个模板测试，无确定性执行器 | 靠模型自由发挥写 tmp 脚本 → 口径漂移；Bangcle 专属内容放错层（L3 要求运行时无关） |
| L4 CDI（runner 1371 行） | 状态机/checkpoint/双闸骨架已建成，storage/golden 全是建行 | 取数层读**固定路径静态「签约项目周报 CSV」**，非按客户实时 GraphQL 枚举 → 拿不到 POC/提前实施/履约义务/工作项；客户匹配硬编码前 4 字、无消歧、无双源映射；E2E-02「换客户」从未真正跑通 |

**缺口**：独立的「OA×ONES 双源客户项目事实引擎」，它实现 L3 PDL 的端口契约，又能被 CDI 复用为取数/事实底座。

## 4. 业界最佳实践（官方 / 社区 / 开源三类，2025–2026）

| 来源类别 | 代表 | 落地结论 |
|---|---|---|
| **AI Agent 官方框架文档** | LangGraph（状态图/checkpointer/interrupt/durable execution） | 固定拓扑 + checkpoint 断点恢复 + 人工闸用**确定性状态机代码强制**，不靠模型自觉（与 CDI 既有选型一致，沿用） |
| **社区/行业方案** | Customer 360、Tilores「Identity-before-retrieval / IdentityRAG」、Databricks·Zingg agentic CDP | 先消歧再取数；确定性规则做高置信匹配、LLM 只判 uncertain band、疑似交人工 steward；保留 source link + lineage |
| **GitHub 开源** | `dedupeio/dedupe`（4.5k★，blocking+active learning）、`moj-analytical-services/splink`、`zingg` | blocking 把 O(n²) 比对降到 O(n log n)；精确键优先、模糊对才启发式；匹配透明可审计 |

> 上述模式在 L3 PDL 已固化为台账方法论铁律（identity-before-retrieval、映射三档、恒等式校验）。CPR 负责**用 Bangcle 数据确定性实现**它们，不重复定义规则。

## 5. 重构目标与定位（六问 3/4）

**一句话**：客户名是唯一主变量，输入「客户名」，确定性地产出该客户在 OA（销售合同）× ONES（项目/履约）双源下的唯一可信项目汇总台账，并实现 L3 PDL 的全部端口与规则。

- **L4 判据**：强绑 ones.bangcle.com / OA 内部端点 / 梆梆产品体系与 21 家销售主体规则，换业务场景必改。
- **独立可产出**：单独运行即输出轻量「项目汇总台账（MD+Excel）」——四个真实任务所需。
- **作为 CDI 事实底座**：CDI 重构后 N2 取数 / 签约项目事实源改调 CPR，专注六产物编排与签发闭环。

```
L4  customer-project-register (CPR) ★实现 PDL 端口的双源事实引擎
        implements▶ L3 PDL: ProjectSource / ContractSource 端口
        ├─ adapters/ones   → GraphQL 全项目+工作项+履约义务实时枚举
        ├─ adapters/oa     → OA 合同台账按归一客户过滤
        ├─ identity (Bangcue 主体消歧) / linker (XSZS↔SSXM 映射)
        └─ 复用 L3 PDL: 台账 schema / 三档证据 / 映射三档 / 恒等式校验 / P2 契约
        ├──► 独立交付（MD + Excel + raw JSON）
        └──► CDI 复用为 N2 取数 + 项目/签约事实层 → 六产物闭环
L2  ones-export / ones-auth / oa-ledger-export / delivery-center（原子取数，复用不重造）
```

## 6. 架构：五阶段确定性流水线（实现 PDL 规则）

```
S1 Scope 实体护栏   客户名 → OA/ONES 双侧候选实体枚举(blocking 分块)
                   → resolve 唯一实体 + 同名歧义清单[PDL identity 规则]
                   歧义 → [gate0 实体确认 HITL]
S2 Collect 双源实时 adapters/ones: GraphQL 全项目(含POC/提前实施)+工作项+履约义务
                   adapters/oa: 台账按归一客户过滤；分页触顶校验+快照时间[PDL FetchProof]
S3 Resolve+Link    实体落定；XSZS合同号 exact(自动) → 最终用户+年份+产品 fuzzy(分档)
                   fuzzy → [gate1 映射确认 HITL]；none 显式列出不丢弃[PDL 映射三档]
S4 Aggregate       项目/义务/产品线/金额聚合；跑 PDL invariants 恒等式 fail-closed
S5 Render+Gate     MD(P2)+Excel+rawJSON+溯源 → check_answer_contract(PASS 才交付)
                   对外受众 → [gate2 签发 HITL]
```

- 拓扑/checkpoint/断点恢复/人工闸：**重构复用 CDI 已验证的 engine/state 骨架**（LangGraph 式确定性状态机）。
- 取数层：**重写**（静态周报 CSV → 实时双源 adapter，实现 PDL 端口），核心修复点。
- 复用 L2 原子能力做浏览器自动化/鉴权/下载，CPR 只编排汇总，不重造取数轮子。

## 7. 模块与数据模型

| 模块 | 职责 | 继承/来源 |
|---|---|---|
| `adapters/ones_client` | 实现 PDL `ProjectSource`：GraphQL 全项目+工作项+履约义务 | **新建**（固化 tmp 脚本真实逻辑） |
| `adapters/oa_ledger` | 实现 PDL `ContractSource`：台账按客户过滤 | **重构** CDI `ledger_source.py`（去硬编码前4字） |
| `identity/resolver` | Bangcle 21 主体/同名地域消歧 + blocking | **新建**（PDL identity 规则的 Bangcle 实现） |
| `linker/contract_project` | XSZS↔SSXM 映射，输出 exact/fuzzy/none + evidence | **新建**（固化 tmp 脚本） |
| `aggregator/` | 项目/义务/产品线/金额聚合 | 调 **L3 PDL invariants** 校验 |
| `render/` | MD(P2)+Excel+raw+溯源 | 模板复用 L3 PDL，Bangcle 列在适配器补充 |
| `engine/`,`state/` | 状态机/checkpoint/闸 | **重构复用** CDI 骨架 |

数据模型（CustomerEntity/Contract/Project/WorkItem/PerformanceObligation/Link）**以 L3 PDL `contracts/ledger-schema.json` 为唯一权威**；CPR 只追加 Bangcle 专有可选字段（如 SSXM 编号、billid），不改基础语义。

## 8. 与现有资产的重构关系（迁移/复用/废弃）

| 资产 | 处置 |
|---|---|
| CDI `runner/steps/n2_collect.py`、`ledger_source.py` | **重构**：静态周报/硬编码 → 改调 CPR adapters + identity/linker |
| CDI `engine.py`/`state.py`/gate/渲染骨架 | **复用**：CPR 与 CDI 共享状态机内核（已拍板：**CPR 作 CDI 上游，CDI 依赖 CPR**） |
| L3 `bangcle-project-summary` 通用段 | 迁入 **L3 PDL**（去梆梆化）；ONES/OA 专属内容下沉 CPR |
| 旧 skill 名 | **保留薄路由**一段时间指向 PDL/CPR，避免断链（已拍板） |
| tmp 脚本真实逻辑（合肥/山东/华夏） | 固化为 adapter/linker 确定性实现 + 回归参照 |
| 其余 4 个 bangcle-* L3 skill | 本次**不动**，分层债另记 backlog（已拍板边界） |

## 9. 边界与不做

- 不重写 L2 浏览器自动化/鉴权/下载，只编排。
- 不做 CDI 的验收单/回款等六产物重闭环（CPR 只产出 P1 项目汇总事实台账）。
- 不自动发起 OA 流程、不对外发送；签字/对外签发停等人工。
- 不在 L4 重新定义台账规则（统一引用 L3 PDL）；不让 LLM 做实体/合同最终裁决；不静默合并/丢弃。
- 凭据不写入任何产物/markdown。

## 10. 验收（暂无黄金基准 → 四实例数字回归）

不冻结 golden，用历史实例做"事后参照回归"，首个客户 E2E 人工确认后再冻结 v1.0：
- AC1 五阶段可运行，checkpoint 断点恢复，gate0/1/2 生效。
- AC2 建行/山东/华夏/合肥重跑，**项目数/合同数/履约义务数/映射数与已交付报告逐项一致**。
- AC3 取数完整性自证（分页触顶+快照时间），无 500 触顶漏项（复用真实 HTTP，禁 TestClient）。
- AC4 实体消歧：梆梆 21 主体、山东同名主体不误合并（gate0 拦截）。
- AC5 映射分档：exact 自动、fuzzy 必进 gate1、none 显式列出。
- AC6 **继承验证**：CPR 仅通过实现 PDL 端口即复用全部 L3 规则；PDL invariants 全过 + check_answer_contract PASS；血缘回溯到 OA billid / ONES 任务号。
- AC7 换客户仅改客户名输入，结构/口径一致；幂等（连跑两次一致）。
- AC8 机器门禁：pre-commit 0-11 全绿；新组件 registry 入册 + 资产四同步（BUILD-RULES §5.4）。

## 11. 里程碑（与 PDL 联动，FDE 严格顺序）

```
②DESIGN  PDL OUTLINE + CPR OUTLINE（本文）→ Rex sign-off
   → PDL DETAIL(schema/端口/校验器接口，先定) → CPR DETAIL(适配器/置信阈值/CDI迁移/回滚)
③REVIEW  独立上下文对照 spec+acceptance 逐条核对（未参与者审）
④BUILD   干净新会话 + tasks.md + TDD：先 L3 PDL(契约+纯校验器) → 再 L4 CPR(适配器+引擎) → CDI 接线
         单会话 ≤约500 非测试行；多会话走任务卡 + 隔离 index
⑤VERIFY  真实 HTTP/浏览器 E2E + 四实例数字回归 + 7 步法 + owner DoD → registry 入册 + 四同步 → 冻结 golden
```

## 12. 已拍板决策（Rex 2026-12-16）
1. 命名 = `customer-project-register`（CPR）。
2. L3 去梆梆化 skill = `project-delivery-ledger`（PDL）。
3. 状态机内核归属 = **CPR 作 CDI 上游**，CDI 依赖 CPR。
4. 本次边界 = 仅 project-summary 一条链；其余 4 个 bangcle-* L3 skill 分层债另开 backlog。
5. PDL 与 CPR 为继承关系 → **两份概要设计齐立，按 BUILD-RULES v2.0 完整 FDE 执行**。
6. L3 PDL **仅契约+纯校验器，不含渲染助手**（16:32 定）。
7. 旧 skill **保留薄路由**（16:32 定）。
