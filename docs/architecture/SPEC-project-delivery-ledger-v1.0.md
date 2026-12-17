# SPEC — 项目交付台账方法论（PDL）v1.0

- 状态：DESIGN 阶段需求规格（EARS/SHALL，**只写 WHAT，禁 HOW**）· 2026-12-16
- 关联：OUTLINE/DETAIL(r1)/ADR-038/REVIEW；落层 L3，运行时无关
- 约定：EARS 关键词 **WHEN/IF/WHILE/THEN/SHALL**；每条需求带 ID（PDL-REQ-xx）供 acceptance 双向追溯

## 1. 利益相关者与目标
- 复用方（L4 适配器/引擎，如 CPR）：需要稳定、可校验、与具体系统无关的台账契约。
- 业务方（PM/交付）：需要跨客户口径一致、可审计、不漏项的交付事实台账。
- 目标：定义"合格交付台账是什么、如何判定合格"，不含任何取数实现。

## 2. 功能需求（SHALL）

| ID | 需求（SHALL） | EARS 句式 |
|---|---|---|
| PDL-REQ-01 | PDL **应**定义源无关的台账数据模型（Customer/Contract/Project/WorkItem/Obligation/Link/Ledger/FetchProof/AmbiguityReport） | The system shall define a runtime-agnostic ledger model. |
| PDL-REQ-02 | PDL **应**定义两个抽象源端口 ProjectSource/ContractSource，且不提供其实现 | The system shall specify source ports without implementations. |
| PDL-REQ-03 | 每条事实字段 **应**携带证据档 verified/inferred/missing + source + observed_at + note | Each fact shall carry a three-grade evidence record. |
| PDL-REQ-04 | PDL **应**提供纯函数校验器 `validate_ledger(ledger, now, thresholds)`，不执行任何 IO/网络/时钟读取 | The validator shall be a pure function with injected time. |
| PDL-REQ-05 | **WHEN** 客户实体 resolve_state=ambiguous，系统 **应**只允许输出伴随 AmbiguityReport 的歧义清单，THEN 禁止正式台账 | WHEN entity ambiguous, THE SYSTEM SHALL block the formal ledger. |
| PDL-REQ-06 | 系统 **应**校验工作项计数按项目分组之和守恒，且每个工作项恰属一个存在的项目 | The system shall enforce work-item count conservation. |
| PDL-REQ-07 | 系统 **应**校验履约义务 done+open=总数（项目级与全局） | The system shall enforce obligation sum conservation. |
| PDL-REQ-08 | 系统 **应**以 Link 行为对账单位校验映射分档；**WHILE** 一个项目对应多个合同，系统 **应**允许多条 Link 且两侧引用计数分别守恒 | The system shall reconcile at Link-row granularity. |
| PDL-REQ-09 | `exact` 映射 **应**仅由高置信键命中（合同号+verified）产生；模糊分数 **不应**能产生 exact | exact SHALL only originate from a verified high-confidence key. |
| PDL-REQ-10 | **WHEN** 存在 confidence=fuzzy 的 Link 且 gate1_decided≠true，系统 **应**阻断正式台账 | THE SYSTEM SHALL block while any fuzzy link is undecided. |
| PDL-REQ-11 | **IF** 项目或合同未参与任何非 none 映射，系统 **应**为其生成 confidence=none 的显式占位（项目侧与合同侧双侧） | The system SHALL keep unmatched projects AND contracts explicit. |
| PDL-REQ-12 | project_no **应**唯一；台账项目行数 **应**等于项目数 | The system shall reject duplicate/missing project rows. |
| PDL-REQ-13 | 系统 **应**按 referenced_sources 集合逐个校验 FetchProof 存在且 page_capped=false；**IF** 缺 proof 或触顶，**THEN** 判该源为缺陷并阻断 | THE SYSTEM SHALL fail-closed on missing/capped source proof. |
| PDL-REQ-14 | 有效金额 **应**= unique 且非作废/无效合同金额之和；作废/无效/duplicate_of **应**单列不计入 | Valid amount shall exclude void and duplicate contracts, listed separately. |
| PDL-REQ-15 | 系统 **应**输出 WARN（陈旧源/产品线推断占比/owner 缺失/去重提示），WARN **不应**阻断但须进质量信号 | The system shall emit non-blocking quality warnings. |
| PDL-REQ-16 | PDL **应**提供源无关的模糊打分机制 `score_link/bucket`，bucket 仅产出 fuzzy/none；权重/合同号 pattern **应**由调用方注入，默认无厂商值 | Scoring shall be mechanism-only and vendor-neutral by default. |
| PDL-REQ-17 | PDL **不应**包含渲染、取数、鉴权、浏览器、文件/网络 IO，或任何厂商端点/主体/合同号样例 | PDL shall contain no IO and no vendor identifiers. |

## 3. 非功能需求
- PDL-NF-1 运行时无关：换数据源/业务场景无需改 PDL 代码（以非 Bangcle 源 id 夹具证明）。
- PDL-NF-2 纯度与幂等：注入固定 now，两次校验结果完全一致。
- PDL-NF-3 可测试性：每条 ERROR 不变式至少 1 正 1 反例，纯内存、无网络。
- PDL-NF-4 依赖方向：L3 不得 import L4（import-linter 机器断言）。

## 4. 约束与不做
不渲染、不取数、不定义厂商规则；不做复盘/画像/回款/验收结论。
