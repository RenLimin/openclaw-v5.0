# REVIEW — PDL（L3）× CPR（L4）继承资产 阶段③独立设计评审 v1.0

- 评审日期：2026-12-16
- 评审人：独立评审子代理（**未参与**两资产设计，REVIEW 阶段独立上下文）
- 评审性质：只读评审（除本报告外未修改任何代码/设计/配置）
- 评审对象：
  - L3 父契约：`DESIGN-OUTLINE-project-delivery-ledger-v1.0.md`（PDL-O）、`DESIGN-DESIGN-project-delivery-ledger-v1.0.md`（PDL-D）
  - L4 子实现：`DESIGN-OUTLINE-customer-project-register-v1.0.md`（CPR-O）、`DESIGN-DETAIL-customer-project-register-v1.0.md`（CPR-D）
- 评审依据：`BUILD-RULES-asset-construction-v2.0.md`（FDE 五阶段/DESIGN 准出门禁/六问/§5.4 四同步）、`02-generic-business-layer.md` §1.1–1.3
- 现状核对：`L3-business/skills/bangcle-project-summary/SKILL.md`、CDI `runner/steps/n2_collect.py`、`runner/ledger_source.py`、两份已交付真实报告

---

## 0. 总体结论

**PASS-with-conditions（有条件通过）**

设计方向、分层判断、继承边界、迁移/回滚策略均成立，四实例引用数字经独立重算**全部属实**，未见过度设计。但按 BUILD-RULES §1.1 DESIGN 准出门禁（`BUILD-RULES…v2.0.md:50,61`），当前交付物只有 OUTLINE + DETAIL，**尚缺独立 spec.md（EARS/SHALL）与 acceptance.md、未建立需求↔设计双向追溯矩阵**；另有 1 处父契约运行时无关性破口（`Ledger.proofs` 键硬编码 `ones/oa`）。此 2 项为 BLOCK 级，**必须在进入 BUILD 前补齐/修订并复审**；其余为可并入 BUILD 首批任务的条件项（不阻断方向，阻断开工）。

**BLOCK 级问题数：2**

---

## 1. 逐维度评审表

> 判定：met / gap / N/A。证据格式 `文件:行`。

### A. 分层正确性

| 编号 | 判定 | 证据（文件:行） | 缺口 | 建议 |
|---|---|---|---|---|
| A-1 PDL 无端点/鉴权/厂商主体硬依赖 | **met（含 1 条件）** | PDL-D:9（禁 import IO 库）、PDL-D:177（静态扫描 grep 禁 `ones.bangcle.com/Ones-Auth-Token` 等，机器门）；PDL-O:27-30 落层声明 | §6 归一化默认正则 `XSZS[0-9A-Za-z-]+` 为 Bangcle 合同号族（PDL-D:170），虽自述"可覆盖默认值、CPR 显式注入"，静态门也能过，但首版即把厂商样例放进 L3 默认值，纯净性有瑕（见 C6） | 默认 pattern 置空或中性占位，由 CPR config 注入 Bangcle pattern；静态门维持现状 |
| A-2 `Ledger.proofs` 键硬编码 `ones/oa` | **gap（BLOCK，见 B2）** | PDL-D:118 `proofs: {ones: FetchProof, oa: FetchProof}` | 源标识与 Bangcle 双源 1:1 绑定，换 Jira/Salesforce 场景即不适用，与"运行时无关、换场景无需改 L3"（02 层 §1.3、PDL-O:27-30）冲突 | 改为 `proofs: dict[str, FetchProof]`（key=source id，由 L4 命名），I-PROOF 按实际被引用 source 集合校验 |
| A-3 Bangcle 专有内容全部关在 L4 | **met** | CPR-D:36（端点+`Ones-Auth-Token`，token 不入库）、CPR-D:46-49（done 状态集 config 可配、原值入 vendor_ext）、CPR-D:55（21 家主体白名单 config 非硬编码）、CPR-D:63（fuzzy 权重在 L4 config）；PDL-D:103-105 仅留 `vendor_ext: object` 扩展位 | — | 维持；BUILD code review 时静态复查 L3 无新增厂商标识 |
| A-4 依赖方向严格 L4→L3，无反向 | **met** | PDL-D:31-33（依赖方向：`pdl/*` 仅标准库；L4 implements ports / calls invariants；L3 不得 import L4）；CPR-D:28,71（CPR 调 `pdl.validate_ledger`）；目录拟址 PDL-O:94-103 在 L3、CPR-D:13-31 在 L4 | — | BUILD 时加一条 import-linter/CI 断言（L3 包不得 import L4），把方向约束机器化 |

### B. 继承一致性（CPR DETAIL ↔ PDL DETAIL §2/§3/§4）

| 编号 | 判定 | 证据（文件:行） | 缺口 | 建议 |
|---|---|---|---|---|
| B-1 端口实现一一对应 | **met** | PDL-D:41-57 两 Protocol 五方法；CPR-D:36-49（ones 实现 enumerate_projects/work_items/obligations/snapshot_proof）、CPR-D:51-53（oa 实现 enumerate_contracts）；P-cov-1..4 在 CPR-D:38,43,53 逐条落地（不预过滤/触顶缺陷/时区/抛 `SourceUnavailable`） | `resolve_candidates` 在 CPR 由 identity/resolver 承担（CPR-D:54-58），但 CPR-D §2/§3 未逐字点名实现该方法 | CPR DETAIL 补一行方法映射表（端口方法→CPR 函数名），消除"实现了但没回链"的追溯缝 |
| B-2 数据模型继承不重定义 | **met** | CPR-O:106-107（模型以 PDL `ledger-schema.json` 为唯一权威，CPR 仅追加 SSXM/billid 可选字段）；CPR-D 无并行 schema 定义 | — | spec.md 中固化字段级追溯（PDL 字段 ↔ CPR 来源字段） |
| B-3 不变式由 L3 唯一定义、L4 不重复 | **met** | CPR-O:101（"不在 L4 重新定义台账规则，统一引用 L3 PDL"）；CPR-D:71（S4 出口强制 `pdl.validate_ledger`，ERROR 即停）；作废/无效金额口径 CPR-D:53 显式回链 I-AMOUNT | — | — |
| B-4 I-EXACT-KEY / I-FUZZY-GATE / I-NONE-EXPLICIT 与 CPR 三档映射对应 | **met（措辞需收紧，见 C10）** | PDL-D:139-141 ↔ CPR-D:62-65（XSZS 正则 exact 自动 / fuzzy 强制 gate1 写 `gate1_decided` / none 显式占位）；多合同项目 CPR-D:65 全量入 Link 不择一 | PDL-D:150-156 `bucket()` 文案"score≥t_confirm → 候选 exact/fuzzy 上送"与"仅高置信键才允许 exact"两句并存，exact 究竟由键还是分数决定存在读法歧义；CPR 实操是"正则键命中即 exact" | PDL-D §5 明确：**exact 只由高置信键（合同号命中且 verified）产生，分数永不能产生 exact**；`bucket()` 只输出 fuzzy/none，上送 exact 走独立键路径 |
| B-5 `AmbiguityReport` 契约缺口 | **gap（条件）** | PDL-D:39 import `AmbiguityReport`，但 §3 模型清单（PDL-D:71-121）只定义了 CustomerEntity，**无 AmbiguityReport 字段定义**；CPR gate0 歧义清单（CPR-D:56）依赖它 | L4 依赖了一个 L3 漏定义的类型（契约缺口），BUILD 时两边各自意会即漂移 | PDL §3 补 `AmbiguityReport` schema（候选实体[]/不可合并原因/exclude 命中/证据），并明确 I-ENTITY 只允许伴随该报告产出 |
| B-6 I-LINK-BUCKET 计数口径未覆盖"一项目多合同" | **gap（条件）** | PDL-D:138 "exact+fuzzy+none 计数与两侧参与总数一致"；CPR-D:65 一个项目命中多合同号 → 多条 Link | 两侧参与总数按"项目数"还是"Link 行数"计未定义；1 project :N contract 时，若按 n_projects/n_contracts 对账必然不平，可能被误判违规或被绕过 | 明确对账单位为 **Link 行**：每个参与配对的 contract_no/project_no 出现次数与 Link 行中两侧引用计数分别相等；补 1 正例（一项目两合同）1 反例单测 |
| B-7 contract 侧 none（历史合同无项目）未对称入不变式 | **gap（条件）** | PDL-D:141 I-NONE-EXPLICIT 仅写"POC/pre_sales/**项目**必须有 none link"；山东实例有 7 份 2016–2019 历史合同无 ONES 项目（山东报告:行"2016–2019 历史合同（7 份）"） | 无合同号的项目有显式占位保护，**无项目的合同**却无对称规则，contract-only 行可能在台账"消失"，违反同一方法论直觉 | I-NONE-EXPLICIT 扩为双侧：未参与任何 link 的 contract 同样必须有 `confidence=none、project_no=null` 占位行；CPR linker 对 OA 全集做覆盖核对 |
| B-8 重复建档合同无契约表达 | **gap（条件）** | 山东报告:§1（billid 9028/9113 重复建档，去重后 ¥11,524,000 vs 名义 ¥12,374,000）；PDL I-AMOUNT（PDL-D:145）只排除作废/无效，**无 duplicate 状态/Link** | CPR 若照现状实现，山东实例的重复件要么被双计金额、要么被静默丢弃（后者违反 none 显式原则） | PDL 增 `Contract.dedup_status(unique|duplicate_of)` 或一类 WARN/Link 表达；I-AMOUNT 规定 duplicate 不计有效金额但显式单列；CPR 回归断言山东有效口径 |

### C. FDE 合规

| 编号 | 判定 | 证据（文件:行） | 缺口 | 建议 |
|---|---|---|---|---|
| C-1 DESIGN 阶段交付物完整性 | **gap（BLOCK，见 B1）** | BUILD-RULES:61 要求 spec.md（EARS/SHALL，禁 HOW）+ design.md + ADR + acceptance.md；现存仅 2 OUTLINE+2 DETAIL，`find` 全仓无对应 spec/acceptance 文件（已核）；四份文内均无 ADR 短号引用 | 高风险资产（PDL-O:8、CPR-O:10 自声明不裁剪、走完整 FDE）缺 2 类强制交付物；DETAIL 含 HOW（CPR-D 本就是 HOW 文档），不能替代禁 HOW 的 spec | BUILD 前补：①`SPEC-project-delivery-ledger`/`SPEC-customer-project-register`（EARS WHEN/THEN + SHALL 逐条）；②两份 acceptance.md；③本决策链补 ADR（L3/L4 拆分、CPR 作 CDI 上游、薄路由） |
| C-2 六问答全 | **met** | PDL-O:13,21,27,32,79,86 六问各成节；CPR 六问实质覆盖：§1 业务问题、§2-3 现有能力缺口、§5 落层与 IO 契约、§6+§9 失败/回滚、§10 AC1-8 验证 | CPR 无独立"六问 5 失败怎么办"小节，失败语义散在 gate/回滚（CPR-D:68-71,87-90），形式不显 | 在 spec/acceptance 中按六问编号形式化归位（内容已具备，无须重新调研） |
| C-3 需求↔设计双向追溯 | **gap（BLOCK，并入 B1）** | BUILD-RULES:61 准出门禁明列"需求↔设计双向追溯"；现仅有 design↔design 章节呼应（PDL-D:181-186 §8 接口清单 ↔ CPR-D 各节），无需求→spec SHALL→design 机制→AC→测试命令的端到端链 | 无法在 REVIEW/VERIFY 机器核对"每条需求有实现、每条实现有需求" | acceptance.md 内建追溯矩阵：需求ID ↔ SHALL ↔ PDL I-*/端口 ↔ CPR 模块 ↔ AC ↔ 可运行测试命令 |
| C-4 验收标准先行且可测 | **gap（条件）** | PDL-O:86-92 AC-L3-1..5、CPR-O:129-136 AC1-8 方向清晰；但 BUILD-RULES:61 要求"先定验收标准/eval rubric（20 条真实用例起步）" | 现 AC 为陈述式，未映射测试命令/夹具；四实例只给了 2 个客户的完整期望数（合肥/山东），建行（仅 14 合同/¥5.62M、无 ONES 项目列）与华夏（27 合同/20 项目/114 义务，CPR-O:18）的可回归数字基线不完整 | acceptance.md 附四实例 expected-figure 表（逐客户列可得字段，建行只对合同侧需写明）；L3 纯校验器 ≥20 内存用例（每条 I-* 正反例已在 PDL-D:175 要求，落成编号用例） |
| C-5 简单性/反过度设计门 | **met** | L3 仅契约+纯校验器、渲染全部归 L4（PDL-O:124 决策1、PDL-D:188-191）；scoring 只给机制、厂商权重由 L4 注入（PDL-D:148-156）；CPR 复用 CDI engine/state 不重造（CPR-O:113）、不重写 L2（CPR-O:118） | PDL-D:23-24 首版即保留 `rules/invariants.py` re-export 兼容路径，而旧路径尚不存在、无兼容包袱，属轻度冗余 | 首版只留 `pdl/invariants.py` 单一位置，避免两套导入路径；如确需兼容等真有旧消费者再加 |
| C-6 三查/不重复建设 | **met** | CPR-O:30-35 三查结论（架构层判据/官方文档/registry 现有资产清单），明确 ones-export/oa-ledger-export/delivery-center/CDI 复用、能力缺失成立 | registry 三查为作者自述；本评审已核 registry.yaml:721 CDI 存在、:1190 skill 存在，与陈述一致 | BUILD 前以 `capability_registry.py --query` 留机读输出作证据（VERIFY 阶段） |

### D. 数字与事实（独立重算）

| 编号 | 判定 | 证据（文件:行 + 本评审重算） | 缺口 | 建议 |
|---|---|---|---|---|
| D-1 合肥 项目100 | **met** | 合肥报告:§1、§3 表头；本评审脚本重算 §3 表 `SSXM-` 行 = **100**（签约37+POC36+提前实施27，与报告:§1 完全一致） | — | — |
| D-2 合肥 合同119 / 有效金额 ¥9,437,788 | **met** | 报告:§1（119 条、¥9,437,788，剔除作废/无效）；CPR-D:53 引用"119 条 ¥9,625,596，剔 2 条无效 ¥187,808 → ¥9,437,788"；本评审核验 **9,625,596−187,808=9,437,788 算术成立** | 表内映射行金额合计仅 ¥2,724,900 为本评审重算所得，与全量 119 条口径不同——设计已正确区分总额口径（CPR-D:53），非遗漏；建议 acceptance 注明"映射行金额≠有效总额"防回归误读 | 回归断言按全量合同口径，勿按映射行求和 |
| D-3 合肥 履约663=587+76 | **met** | 报告:§1（完成587/未完成76）；本评审对 §3 每行"义务完成 x/y"重算：义务总数 **663**、完成 **587**、未完成 **76**，I-OBL-SUM 自洽 | — | — |
| D-4 合肥 exact=33 | **met** | 报告:§1、溯源③（33/100 精确映射）；本评审正则统计全文 XSZS 号：**33 个且无重复号**；CPR-O:18、CPR-D:62 引用一致 | "33 份/33 项目"措辞在两份设计间混用，实物为 33 个项目各带 1 个唯一合同号（本实例恰好 1:1）；多合同情形另见 B-6 | 术语统一为"33 个项目含精确合同号（33 个 Link）" |
| D-5 合肥工作项 1128 | **met（附注）** | 报告:溯源①、§7（100 项目/1128 任务）；本评审重算 §3 工作项列之和 = **1128** | 任务给定的四实例数字未列 1128，但设计 CPR-D:107 E2E 断言集也未对 1128 断言 | 建议把工作项总数纳入 E2E 断言（I-WI-COUNT 的实例锚点） |
| D-6 山东 项目42/合同20/exact11 | **met** | 山东报告:§1（ONES 42=14正式+28 POC/提前；OA 20 条；11 份精确对齐 11 个正式项目）；CPR-O:18 引用一致 | 报告另载名义 ¥12,374,000 / 去重 ¥11,524,000——引出 B-8 重复建档契约缺口（数字本身真实） | 见 B-8 |
| D-7 现状代码陈述真实性 | **met** | n2_collect.py:21-22 确为固定路径周报 CSV/台账（证实 CPR-O:40"静态周报"指控）；ledger_source.py:13 确为硬编码 `[:4]` 前4字匹配（证实 CPR-O:40、CPR-O:98）；CDI runner/engine.py、state.py 实际存在（CPR-D:24 复用前提成立） | — | 现状指控全部属实，重构动机成立 |
| D-8 引用路径有效性 | **met** | PDL-O:77 引用的 `L3-business/prompts/project-answer-spec.md`、`L2-infra/prompts/answer-spec-base.md`、`L2-infra/prompts/tools/check_answer_contract.py`、CPR-D:36 引用的 `references/ones-query.md`、模板 `assets/delivery-ledger-template.md`——本评审逐一 `ls`，**全部存在**；AC-L3-3 事实基础成立 | — | — |

### E. 关键机制可实现性

| 编号 | 判定 | 证据（文件:行） | 缺口 | 建议 |
|---|---|---|---|---|
| E-1 I-* 可纯函数无 IO 校验 | **met** | PDL-D:124 全部 `(ledger)->list[Violation]`、`validate_ledger(ledger)->Report`；仅吃内存对象，时间阈值类（W-STALE-SOURCE）所需时间以字段入参/可配置阈值，不依赖时钟 IO | `generated_at`/快照时间比较若直接读系统时钟会破纯度——文中未点明时钟须注入 | 签名上明确"当前时间由调用方注入"，保纯函数可重放（与幂等 AC7 一致） |
| E-2 gate0/gate1/gate2 自洽 | **met** | CPR-D:68-71：gate0 实体、gate1 fuzzy、gate2 仅 external；gate0/gate1 不可跳、决策落事件可跨天；S4 ERROR→`_event=fail` 禁入 S5（CPR-D:71），与 I-ENTITY/I-FUZZY-GATE 闭环 | — | BUILD 时对"跳过 gate1 必须失败""gate0 未决不得 S2"写集成测试（AC1/AC5 已有要求） |
| E-3 page_capped 缺陷判定 | **gap（条件）** | PDL-D:48 FetchProof 字段、PDL-D:61 P-cov-2 触顶即缺陷；CPR-D:38 判定法="本页返回数==page_size **且无下一页确认**" | "没有下一页确认"在 API 不返回 has_next/total 时是**不可证否**命题——等于把"不知道全不全"当成"全"，与 fail-closed 相悖；正是合肥报告:§7"无 500 触顶"想防的漏项 | 判定改为 fail-toward-capped：仅当 API 显式给出末页信号（has_next=false 或返回数<page_size）才 `page_capped=false`；无法证明取全一律 `true`（缺陷）。recorded/replay 用例覆盖"满页即末页"陷阱（CPR-D:111 已计划 replay 测试） |
| E-4 XSZS↔SSXM 三档映射 | **met（关联 B-4/B-6）** | CPR-D:61-65 exact 正则键/fuzzy 四信号+gate1/none 占位/多合同全保留；PDL-D:150-156 bucket 阈值 0.85/0.55、纯函数不调 LLM、LLM 只能建议且须回写 signals 再过 bucket | fuzzy 信号中年份取自"SSXM 段/qs"（CPR-D:63），"qs"含义未释义；`name_similarity` 归一算法未定（PDL 给机制，L4 须定算法） | CPR 在 config/代码评审前定：年份字段抽取规则、相似度算法（如 token_sort_ratio）并写黄金分对；不影响架构，BUILD 设计内补 |
| E-5 POC/提前实施漏项防护 | **met** | PDL-D:59 P-cov-1 不得按"已签约"预过滤、类型缺失归 unknown 不丢弃；CPR-D:40 类型归一名单（POC/提前实施/补充/正式/unknown）；I-NONE-EXPLICIT（PDL-D:141）兜底显式占位；合肥实例 POC36+提前实施27 已用此法保住 | — | 用合肥 63 个无号项目做 none 档回归计数（63=100−37，注意 37 签约中亦有 4 个无号，none 总数以实算为准，acceptance 中给出期望） |
| E-6 fuzzy 未决路径 | **met** | I-FUZZY-GATE（PDL-D:140）未决不得出正式台账；CPR-D:63 强制人工写 `gate1_decided`；PDL-O:81 歧义可跨天、状态持久化 | 人工决定回写后"再过一遍 invariants"的闭环时序未画（决定可能把 fuzzy 改判 exact 或 none） | 在 CPR DETAIL 补一小段状态时序：gate1 decision → 回写 Link → 重跑 validate_ledger → 方可 S5 |
| E-7 金额/状态归一可实现 | **met** | CPR-D:46-49 done 集合可配+原值 vendor_ext；CPR-D:52-53 金额数值化、作废/无效剔除单列，回链 I-AMOUNT（PDL-D:145，按币种分桶） | OA"作废/无效"的实际状态字面量需以台账列真值为准（设计写的是状态集合，未见台账列枚举核对） | BUILD 取数阶段先 dump OA 状态列全部取值再配集合，防字面量漂移（呼应字段真值以实测为准红线） |

### F. 迁移 / 回滚 / 边界

| 编号 | 判定 | 证据（文件:行） | 缺口 | 建议 |
|---|---|---|---|---|
| F-1 CDI 接线 feature-flag、非破坏 | **met** | CPR-D:82-85（n2/ledger_source 改调 CPR，保持对外 HITL 语义，分两步小 PR：先并行 flag→四实例回归→切默认删旧）；CPR-D:89 flag `cdi.use_cpr=false→true`、不过即切回、旧码保留至 golden 冻结 | — | flag 默认值与切换判据（四实例全绿）写入 OPERATIONS |
| F-2 旧 skill 薄路由 | **met** | PDL-O:126 决策2、CPR-O:122、CPR-D:88：旧 SKILL.md 改薄路由指向 PDL+CPR，保留一个发布周期 | 薄路由期 frontmatter/registry 的 `authority` 如何标（deprecated 指向新 id）未写 | registry 登记时旧 id 标 `deprecated`+supersedes 指向 CPR/PDL（registry 注释已支持该机制，见 registry.yaml:20-22） |
| F-3 不重写 L2 | **met** | CPR-O:118、CPR-D:44（复用 ones-auth/oa-ledger-export/delivery-center，auth 绝不存凭据）；n2_collect.py 现有"绝不重写浏览器自动化"注释与新设计一致 | — | — |
| F-4 scheduling(on_demand) 声明 | **met** | CPR-D:109 明确"CPR 为 on_demand CLI/skill，无定时"；registry.yaml:27-33 on_demand 为合法缺省枚举，无需 launchd/manifest 对账，不触发 scheduler-guard intent_not_wired | pre-commit step8 `--require-scheduling` 要求新资产显式写 scheduling 键——设计层已表态，登记时务必显式写出而非靠缺省 | registry 入册显式 `scheduling: on_demand` |
| F-5 health 探针 | **gap（条件）** | BUILD-RULES step8 新增资产 `--require-health`；CPR-D:109 仅写"scheduling/health 按需声明" | on_demand 资产如何满足 health 门未交代（无常驻端口可探） | 登记时按 on_demand 口径声明 health（manager 探针/CLI 自检命令），或在验收中书面引用 on_demand 免活探针的判定；勿留门禁悬置 |
| F-6 资产四同步 / 提交隔离 | **met** | CPR-O:136 AC8、CPR-D:105,109（registry 入册+四同步）；CPR-D:90 隔离 index + old-value 守卫，符合事故红线；§5.4 上位规范已引 | 四同步属 VERIFY 阶段动作，DESIGN 阶段声明充分 | VERIFY 按 BUILD-RULES §5.4 与 version-management 执行并留证据 |
| F-7 安全边界 | **met** | CPR-O:119-123（不自动发起 OA、不对外发送、gate2 人签、凭据不入产物）；CPR-D:36 token 由 ones-auth 提供不入库 | — | — |

---

## 2. BLOCK 级问题清单（必须在 BUILD 前解决）

### B1｜DESIGN 强制交付物缺失：无独立 spec.md（EARS/SHALL）与 acceptance.md，双向追溯未建立
- 依据：`BUILD-RULES-asset-construction-v2.0.md:50,61`（DESIGN 准出门禁：spec+design+ADR+验收标准；需求↔设计双向追溯；sign-off 前禁止开工）；两资产均自声明高风险、不裁剪、走完整 FDE（PDL-O:8、CPR-O:10）。
- 现状：仅 OUTLINE+DETAIL（DETAIL 含 HOW，不能替代"禁 HOW"的 spec）；全仓 find 无对应 spec/acceptance；无 ADR；AC 为陈述式、未挂测试命令、四实例期望数不完整（C-1/C-3/C-4）。
- 关闭标准：①两份 SPEC（EARS WHEN/THEN + SHALL，PDL 只写 WHAT）；②两份 acceptance.md，内含 **需求ID↔SHALL↔PDL 端口/I-*↔CPR 模块↔AC↔可运行测试命令** 追溯矩阵与四实例 expected-figure 表；③补 ADR（L3/L4 拆分、CPR 作 CDI 上游、薄路由保留一周期、L3 不含渲染）；④复审追溯矩阵无孤儿行。

### B2｜父契约运行时无关性破口：`Ledger.proofs` 硬编码 `{ones, oa}`
- 证据：PDL-D:118。
- 问题：L3 数据模型把源标识钉死为 Bangcle 双源名字，违背 PDL-O:27-30 与 02 层 §1.3 的"换业务场景无需改 L3"；且 I-PROOF（PDL-D:143）按该固定键校验，连带把源集合也写死。
- 关闭标准：改为 `proofs: dict[str, FetchProof]`（source id 由 L4 命名注入）；I-PROOF 按 Ledger 内实际被引用 source 集合校验存在性与 `page_capped=false`；PDL 单测补一个"源 id 完全非 Bangcle（如 jira/salesforce）"的夹具证明运行时无关；改完后静态扫描门（PDL-D:177）增补对 proofs 键名的检查。

---

## 3. 非阻断条件项（建议在 BUILD 首批任务中消化，进 VERIFY 前必须闭合）

| # | 项 | 位置 | 要求 |
|---|---|---|---|
| C1（=B-6 关联） | I-LINK-BUCKET 对账单位明确为 Link 行，覆盖一项目多合同 | PDL-D:138 / CPR-D:65 | 补正反例单测 |
| C2（=E-3） | page_capped 改 fail-toward-capped（无显式末页信号即判触顶） | CPR-D:38 / PDL-D:61 | replay 夹具覆盖"满页即末页" |
| C3（=B-5） | 补 `AmbiguityReport` schema | PDL-D:39 | gate0 产物有契约可依 |
| C4（=B-8） | 重复建档合同的 dedup 表达 + I-AMOUNT 去重口径 | PDL-D:145 | 山东 9028/9113 回归断言 |
| C5（=B-7） | I-NONE-EXPLICIT 双侧化（无项目的合同也要 none 占位） | PDL-D:141 | 山东 7 份历史合同回归 |
| C6（=A-1） | normalize 默认合同号 pattern 中性化，由 CPR 注入 | PDL-D:170 | 静态扫描保持绿 |
| C7（=C-4） | 四实例 expected-figure 补齐（建行合同侧、华夏 27/20/114、工作项 1128） | CPR-O:18 / CPR-D:106-108 | acceptance 成表 |
| C8（=E-6） | gate1 决定回写后重跑 invariants 的状态时序 | CPR-D §6 | 时序小段+测试 |
| C9（=F-5） | on_demand 资产 health 口径明确 | CPR-D:109 | registry 登记不悬置 |
| C10（=B-4） | exact 只能由高置信键产生，分数永不产生 exact | PDL-D:150-156 | 措辞收紧+黄金分对 |
| C11（=C-5） | 去掉首版无谓的 `rules/invariants.py` 双路径；时钟注入保纯度 | PDL-D:23-24, PDL-D:124 | BUILD 代码结构 |
| C12（=E-4/E-7） | fuzzy 年份/"qs"/相似度算法落定；OA 状态列字面量实测后配置 | CPR-D:63, CPR-D:52 | 取数阶段 dump 真值 |

---

## 4. 建议补齐的交付物清单（BUILD 前）

1. `SPEC-project-delivery-ledger-v1.0.md`（L3，EARS/SHALL，禁 HOW；含 B2 修订后的源无关 proofs 契约）。
2. `SPEC-customer-project-register-v1.0.md`（L4，SHALL 回链 PDL 端口/不变式编号）。
3. `ACCEPTANCE-project-delivery-ledger-v1.0.md` / `ACCEPTANCE-customer-project-register-v1.0.md`（双向追溯矩阵 + ≥20 真实用例 + 四实例 expected-figure 表 + 每条 AC 的可运行验证命令）。
4. 关联 ADR 至少 4 条：L3/L4 拆分与继承、CPR 作 CDI 上游（CDI 依赖 CPR）、L3 仅契约+纯校验器不含渲染、旧 skill 薄路由一发布周期。
5. PDL DETAIL 勘误版：proofs 泛型化（B2）、AmbiguityReport（C3）、I-LINK-BUCKET/I-NONE-EXPLICIT 口径（C1/C5）、dedup（C4）、exact 措辞（C10）。

> 上述补齐后，本评审项 B1/B2 需一次轻量复审（对照关闭标准），其余条件项可在 BUILD 任务卡中直接领取并由 VERIFY 7 步法核对。

---

## 5. 一句话结论

**判定 PASS-with-conditions：设计方向、分层与继承、数字事实全部成立，但必须先补齐 spec.md/acceptance.md+双向追溯（B1）并修复 L3 proofs 源键硬编码（B2），方可进入 BUILD——共 2 个 BLOCK 级问题，清零并复审通过后允许开工。**

---

## 6. BLOCK 清零轻量复审（2026-12-16）

- 复审人：独立复审子代理（未参与设计与修复，全新上下文，只读复审）
- 复审范围：仅对照 §2 两个 BLOCK 的关闭标准 + §3 中明确要求进设计层的条件项（C1/C3/C4/C5/C6/C10/C11/E-1/E-3），不重开全面评审。
- 核验文件：PDL-D r1、PDL SPEC、CPR SPEC、PDL/CPR ACCEPTANCE、ADR-202612-038（均 `ls` 确认真实存在，非占位）。

### 6.1 B2（proofs 源键硬编码）—— **closed**

| 关闭标准 | 判定 | 证据 |
|---|---|---|
| `Ledger.proofs` 改 `dict[str, FetchProof]`，source id 由 L4 命名 | closed | PDL-D r1:122 `proofs: dict[str, FetchProof]`（注释明示 key=source id 由 L4 命名 ones/oa/jira，L3 不钉死）；同模型新增 `referenced_sources: [str]`（PDL-D:123） |
| I-PROOF 按实际引用源校验、无 ones/oa 字面假设 | closed | PDL-D r1:146：按 `referenced_sources` 逐源校验 proof 存在且 `page_capped=false`，明示"source_id 取值任意（不含 ones/oa 字面量假设）"；SPEC PDL-REQ-13 同句 WHEN/IF/THEN 落规格（SPEC-PDL 表第13行） |
| 非 Bangcle 源 id（jira/salesforce）夹具证明运行时无关 | closed | PDL-D r1:177 测试策略明确列 "I-PROOF 用非 Bangcle 源 id（jira/salesforce）夹具"；ACCEPTANCE-PDL:55 T-13jira（source_id=jira/salesforce，无 ones/oa，校验逻辑一致） |
| 静态扫描门增补 proofs 键名/XSZS 检查 | closed（附注 R2） | PDL-D r1:180 静态 grep 黑名单已含 `ones.bangcle.com|Ones-Auth-Token|XSZS`；ACCEPTANCE-PDL:63 test_static_scan.py 同清单；C6 闭合后 L3 默认 pattern=None（PDL-D:170-172），XSZS 只允许出现在 L4 注入值 |

### 6.2 B1（spec/acceptance/ADR/双向追溯缺失）—— **closed（3 条非阻断残留，见 6.4）**

| 交付物 | 判定 | 证据 |
|---|---|---|
| SPEC-PDL（EARS WHEN/THEN+SHALL，只 WHAT，逐条 ID） | closed | SPEC-project-delivery-ledger-v1.0.md：17 条 PDL-REQ-01..17，每行 SHALL 中文 + EARS 英文句式（第13-31行表），另 4 条 PDL-NF；全文无取数 HOW，仅定义模型/端口/校验/打分机制 |
| SPEC-CPR（SHALL 回链 PDL REQ/端口） | closed | SPEC-customer-project-register-v1.0.md：16 条 CPR-REQ-01..16，专列"回链 PDL"列（如 CPR-REQ-06→PDL-REQ-08/09/10/11、CPR-REQ-08→PDL-REQ-13、CPR-REQ-15→ADR D2） |
| ACCEPTANCE-PDL（追溯矩阵+≥20 用例） | closed | 矩阵 18 行覆盖 PDL-REQ-01..17 + PDL-NF-4，列含 REQ→SHALL 要点→PDL DETAIL 章节→实现位置→AC→测试命令/用例（:11-29）；§2 编号用例 24 条（≥20），重点反例齐：T-08a/b 一项目两合同、T-09/09b/09c exact 键路径、T-11p/T-11c none 双侧、T-13/T-13b/T-13jira proof、T-14/T-14b 去重 |
| ACCEPTANCE-CPR（追溯矩阵+四实例 expected-figure+AC1-8） | closed | 矩阵 16 行 CPR-REQ-01..16 全覆盖（:10-27）；四实例表（:32-35）；AC1-8 全部给出可运行判定（:39-46，含 pytest unit/e2e、replay、check_answer_contract、flag off/on） |
| ADR-038 四决策 | closed | adr/ADR-202612-038：D1 L3/L4 拆分继承（单向 L4→L3）、D2 CPR 作 CDI 上游（flag 灰度）、D3 L3 不含渲染、D4 旧 skill 薄路由一发布周期，四决策齐全且 status=accepted（含拍板时间） |

**孤儿行核查**：①每条 REQ 均有 AC 与测试列——PDL 矩阵 17 REQ 全挂 AC-L3-1/2 + 测试文件/T 编号；CPR 矩阵 16 REQ 全挂 AC1-8 + unit/E2E 验证。②PDL 各 I-* 在 §2 用例表落点：I-ENTITY T-05/05b、I-WI-COUNT T-06/06b、I-OBL-SUM T-07/07b、I-LINK-BUCKET T-08a/b、I-EXACT-KEY T-09/09b/09c、I-FUZZY-GATE T-10/10b、I-NONE-EXPLICIT T-11p/11c/11b、I-NO-DUP-PROJ T-12、I-PROOF T-13/T-13b/T-13jira、I-AMOUNT T-14/14b；WARN T-15、scoring T-16。**唯 I-EVIDENCE 无独立编号正反例（残留 R1）**。

**四实例数字核对（与已交付报告逐项比对，全部一致）**：
- 合肥：合同119 / 项目100（37+36+27）/ 工作项1128 / 履约663（587+76）/ exact33 / 有效¥9,437,788（=9,625,596−187,808）✓（ACCEPTANCE-CPR:32）
- 山东：项目42 / 合同20 / exact11 / 名义¥12,374,000 / 去重¥11,524,000，billid 9028/9113 duplicate_of、7 份历史合同走 contract 侧 none ✓（:33）
- 华夏：合同27 / 项目20 / 履约114 ✓（:34）
- 建行：合同14 / ¥5,621,800，仅合同侧断言、不臆造项目侧 ✓（:35）

### 6.3 r1 对设计层条件项的闭合

| 条件 | 判定 | 证据（PDL-D r1） |
|---|---|---|
| C1 I-LINK-BUCKET Link 行对账 + 1项目:N合同 | closed | :141（对账单位=Link 行，两侧引用计数分别守恒，允许多 Link）；T-08a/b |
| C3 AmbiguityReport schema | closed | :91-97（candidates/reasons/exclude_hits/evidence 全字段），CustomerEntity 亦带 exclude/resolve_state |
| C4 dedup_status + I-AMOUNT 去重 | closed | :78 DedupStatus 枚举、:102 Contract.dedup_status/duplicate_of、:148 duplicate_of 不计有效金额但单列；T-14 山东模型 |
| C5 I-NONE-EXPLICIT 双侧化 | closed | :144 项目侧+合同侧两条占位规则；T-11p/T-11c |
| C6 合同号 pattern 默认中性、CPR 注入 | closed | :170-172 pattern 默认 None、CPR 注入 XSZS；静态门:180 XSZS 入禁词 |
| C10 exact 只由高置信键产生、bucket 不出 exact | closed | :142 I-EXACT-KEY（键命中+verified，否则降 fuzzy，分数永不产生 exact）；:158-163 bucket 返回类型收窄为 `fuzzy|none`，exact 走独立键路径；T-09/09b/09c |
| C11 去掉 rules/ 双路径 | closed | :32 "不设 rules/ 兼容 re-export 双路径，单一位置 pdl/invariants.py" |
| E-1 now 注入保纯度 | closed | :133 `validate_ledger(ledger, *, now, thresholds)`，不读系统时钟；SPEC PDL-REQ-04；test_invariants_purity.py |
| E-3 page_capped fail-toward-capped | closed | :68 P-cov-2：仅 has_next=false 或返回数<page_size 才允许 false，满页无末页信号一律 true 判缺陷；CPR SPEC CPR-REQ-08；ACCEPTANCE-CPR replay"满页即末页"（矩阵 REQ-08 行） |

### 6.4 残留问题（均非阻断，领入 BUILD 首批任务，VERIFY 前核对）

- **R1（追溯小缝）** I-EVIDENCE（PDL-D:147）在 ACCEPTANCE-PDL §2 无独立编号正反例（现有 test_evidence_grade.py 只覆盖证据档建模，未覆盖"verified 缺 source/observed_at → ERROR"）。PDL-D §7 自标"每条 I-* ≥1 正 1 反"，BUILD 补 T-17p/T-17n 即可。
- **R2（门可再收紧，非缺口）** 静态扫描禁词已覆盖厂商 URL/token/XSZS，且 T-13jira 已在运行时证明 proofs 键任意；但未对"模型不得出现 proofs 键默认值/源 id 字面枚举"加一条静态断言。建议 BUILD 在 test_static_scan.py 增 1 条 AST/正则断言固化 B2，防回退。
- **R3（数字回填纪律，已设计兜底）** CPR 四实例表中山工作项/履约、华夏部分字段标"以报告为准/以实测为准"，非冻结 golden；ACCEPTANCE-CPR:37 已立"禁止编造、不符即查口径"纪律，BUILD 取数阶段 dump 真值回填即可，不构成开工阻断。

### 6.5 复审结论

**B1 = closed，B2 = closed**；要求进设计层的 9 个条件项（C1/C3/C4/C5/C6/C10/C11/E-1/E-3）在 r1 全部正确闭合，四实例数字独立核对无误，追溯矩阵无 REQ/AC 孤儿行（仅 I-EVIDENCE 用例编号缺，见 R1）。

**终审：BLOCK-CLEARED —— 允许 PDL（L3）→ CPR（L4）进入 BUILD；3 条残留均为非阻断项，随 BUILD 首批任务消化并由 VERIFY 7 步法核对。**
