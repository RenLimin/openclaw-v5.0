# ACCEPTANCE — PDL（L3）v1.0

- 状态：DESIGN 阶段验收标准（先于实现，BUILD/VERIFY 据此）· 2026-12-16
- 形式：每条 AC 可由可运行命令/测试判定；测试为纯内存无 IO。
- 测试根：`L3-business/skills/project-delivery-ledger/tests/`；运行 `python -m pytest <根> -q`。

## 1. 需求↔设计↔实现↔测试 双向追溯矩阵

| 需求 REQ | SHALL 要点 | 设计契约(PDL DETAIL) | 实现位置 | AC | 测试命令/用例 |
|---|---|---|---|---|---|
| PDL-REQ-01 | 源无关数据模型 | §3 | pdl/models.py + contracts/ledger-schema.json | AC-L3-1 | test_models_schema.py |
| PDL-REQ-02 | 两端口无实现 | §2 | pdl/ports.py | AC-L3-1 | test_ports_are_protocols.py |
| PDL-REQ-03 | 证据三档 | §3 Evidenced | pdl/models.py | AC-L3-1 | test_evidence_grade.py |
| PDL-REQ-04 | 纯函数校验器+注入now | §4 | pdl/invariants.py | AC-L3-1,NF-2 | test_invariants_purity.py |
| PDL-REQ-05 | ambiguous 阻断 | I-ENTITY | invariants | AC-L3-1 | T-05 |
| PDL-REQ-06 | 工作项守恒 | I-WI-COUNT | invariants | AC-L3-1 | T-06 |
| PDL-REQ-07 | 义务守恒 | I-OBL-SUM | invariants | AC-L3-1 | T-07 |
| PDL-REQ-08 | Link 行对账/1:N | I-LINK-BUCKET | invariants | AC-L3-1 | T-08a/b |
| PDL-REQ-09 | exact 仅高置信键 | I-EXACT-KEY | invariants+scoring | AC-L3-1 | T-09 |
| PDL-REQ-10 | fuzzy 未决阻断 | I-FUZZY-GATE | invariants | AC-L3-1 | T-10 |
| PDL-REQ-11 | none 双侧占位 | I-NONE-EXPLICIT | invariants | AC-L3-1 | T-11p/T-11c |
| PDL-REQ-12 | project 唯一 | I-NO-DUP-PROJ | invariants | AC-L3-1 | T-12 |
| PDL-REQ-13 | proof 源无关 fail-closed | I-PROOF | invariants | AC-L3-1,NF-1 | T-13/T-13jira |
| PDL-REQ-14 | 金额去作废/去重 | I-AMOUNT | invariants | AC-L3-1 | T-14 |
| PDL-REQ-15 | WARN 不阻断 | §4 WARN | invariants | AC-L3-1 | T-15 |
| PDL-REQ-16 | 打分机制源无关 | §5/§6 | scoring/normalize | AC-L3-1 | T-16 |
| PDL-REQ-17 | 无 IO 无厂商标识 | §1/§7 | 全包 | AC-L3-2 | test_static_scan.py |
| PDL-NF-4 | L3 不 import L4 | §1 | 全包 | AC-L3-2 | test_import_linter.py |

> 无孤儿行检查：每个 REQ 有 AC 与测试；每个 I-* 在测试中至少 1 正 1 反。

## 2. ≥20 真实用例（内存夹具，编号即测试名）

| # | 用例 | 输入要点 | 期望 |
|---|---|---|---|
| T-05 | 实体歧义 | resolve_state=ambiguous | I-ENTITY ERROR，仅出歧义清单 |
| T-05b | 实体已决 | resolved | 无 I-ENTITY |
| T-06 | 工作项守恒破 | wi 引用不存在 project | I-WI-COUNT ERROR |
| T-06b | 守恒成立 | 分组和=总数 | pass |
| T-07 | 义务守恒破 | done+open≠total | I-OBL-SUM ERROR |
| T-07b | 守恒成立 | — | pass |
| T-08a | 一项目两合同 | 1 project:2 contract Link | I-LINK-BUCKET pass |
| T-08b | 对账不平 | 引用计数不等 | ERROR |
| T-09 | 高分无键不得 exact | score=0.99 但无键 | bucket≠exact；exact 仅键路径 |
| T-09b | 键命中 | 合同号命中+verified | exact pass |
| T-09c | exact 缺 verified | 键命中但 grade=inferred | 降 fuzzy |
| T-10 | fuzzy 未决 | gate1_decided=false | I-FUZZY-GATE ERROR |
| T-10b | fuzzy 已决 | true | pass |
| T-11p | 漏无号项目 | POC 项目无 none 行 | I-NONE-EXPLICIT ERROR |
| T-11c | 漏无项目合同 | 历史合同无 none 行 | ERROR |
| T-11b | 双侧占位齐 | — | pass |
| T-12 | 项目号重复 | 重复 project_no | I-NO-DUP-PROJ ERROR |
| T-13 | proof 触顶 | page_capped=true | I-PROOF ERROR |
| T-13b | 缺 proof | referenced 源无 proof | ERROR |
| T-13jira | **源无关证明** | source_id=jira/salesforce，无 ones/oa | 校验逻辑一致通过/触顶判定不变 |
| T-14 | 去重金额 | 1 主件+1 duplicate_of+1 作废 | 有效额只含主件；剔除单列 |
| T-14b | 金额守恒破 | 聚合≠明细和（按币种） | I-AMOUNT ERROR |
| T-15 | WARN | stale/推断占比高/owner 缺 | 仅 WARN，Report 可交付 |
| T-16 | 打分纯/幂等 | 同 signals 两次 | score/bucket 一致；pattern=None 不抽取 |

## 3. AC 判定
- AC-L3-1：`pytest` 上表全绿（≥23 用例），每条 I-* 正反例齐。
- AC-L3-2：`test_static_scan.py`（grep `requests|httpx|playwright|selenium|ones.bangcle.com|Ones-Auth-Token|XSZS` 命中即失败）+ import-linter（L3 不依赖 L4）通过。
- AC-L3-3：P2 契约引用路径有效（ls 断言 `L3-business/prompts/project-answer-spec.md`、`L2-infra/prompts/.../check_answer_contract.py`）。
- AC-L3-4：CPR 仅实现 §2 端口即通过全部不变式（联合 VERIFY 验证）。
- AC-L3-5：旧 skill 通用段迁移 100% 有归属（diff 核对，无丢失）。
