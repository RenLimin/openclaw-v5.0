# SPEC — 客户项目汇总台账引擎（CPR）v1.0

- 状态：DESIGN 阶段需求规格（EARS/SHALL，WHAT）· 2026-12-16
- 关联：OUTLINE/DETAIL(r1)/ADR-038/REVIEW；落层 L4；**继承 PDL SPEC**，CPR-REQ 回链 PDL-REQ/端口

## 1. 目标与利益相关者
输入"客户名"，确定性产出该客户在 Bangcle OA（销售合同）× ONES（项目/履约）双源下唯一可信的项目交付台账（MD+Excel+raw），并作为 CDI 的事实上游。PM/交付为主要使用者；owner 为人工闸裁决人。

## 2. 功能需求（SHALL）

| ID | 需求（SHALL） | EARS | 回链 PDL |
|---|---|---|---|
| CPR-REQ-01 | CPR **应**实现 PDL ProjectSource 端口的 ONES 适配器，按客户名实时枚举**全部**项目（formal/poc/pre_sales/supplement/unknown），不得使用静态周报 CSV 预过滤 | WHEN a customer is given, THE SYSTEM SHALL enumerate all ONES projects live | P-cov-1 |
| CPR-REQ-02 | CPR **应**实现 PDL ContractSource 的 OA 适配器，按归一客户在客户名称/最终用户两列召回合同，废止硬编码前 4 字 | The system shall recall OA contracts by normalized entity | — |
| CPR-REQ-03 | CPR **应**对每项目枚举工作项与项目履约义务，并将各源状态名归一到 done/open（done 集合 config，原值入 vendor_ext） | The system shall normalize obligation states | PDL-REQ-07 |
| CPR-REQ-04 | **WHEN** 双侧召回多个不可合并主体（如梆梆 21 家/同名地域），系统 **应**置 ambiguous 并在 gate0 停等人工确认，未确认不得取数 | THE SYSTEM SHALL gate entity ambiguity before collection | PDL-REQ-05 |
| CPR-REQ-05 | CPR **应**用 blocking 分块做主体候选召回以降低比对复杂度 | The system shall block candidates before matching | — |
| CPR-REQ-06 | 合同↔项目映射 **应**三档：合同号键命中=exact（自动）；无键经打分=fuzzy（必进 gate1）；无匹配=none（显式占位）；一项目多合同全部保留 | Mapping shall be exact/fuzzy/none per PDL | PDL-REQ-08/09/10/11 |
| CPR-REQ-07 | **WHEN** 人工在 gate1 裁决一条 fuzzy 映射，系统 **应**回写结果并重跑 validate_ledger，全绿才继续 | AFTER a gate1 decision THE SYSTEM SHALL revalidate | PDL-REQ-10 |
| CPR-REQ-08 | CPR **应**在分页无法证明取全时判 page_capped=true（fail-toward-capped）并阻断该源 | THE SYSTEM SHALL fail toward capped | PDL-REQ-13 |
| CPR-REQ-09 | CPR **应**注入 PDL 所需 pattern/weights/阈值/now，聚合后调 validate_ledger；**IF** 有 ERROR **THEN** 停止，不渲染 | The system shall stop on validator ERROR | PDL-REQ-04 |
| CPR-REQ-10 | CPR **应**渲染 P2 契约 Markdown 报告 + Excel 台账 + raw JSON + 溯源链，落盘跑 check_answer_contract.py，非 0 退出阻断交付 | The system shall render and fail-closed on contract check | PDL-REQ-03 |
| CPR-REQ-11 | **WHEN** audience=external，系统 **应**在 gate2 停等人工签发；internal 可跳过 gate2，但 gate0/gate1 永不可跳 | External output SHALL require a sign-off gate | — |
| CPR-REQ-12 | CPR **应**复用 CDI 状态机/checkpoint，支持断点精确恢复（不重跑已取文件） | The system shall resume from checkpoints | — |
| CPR-REQ-13 | OA 旧台账与 ONES 实时快照差超阈值 **应**触发陈旧 WARN 与报告降级声明（双时间戳） | Stale sources shall be declared | PDL-REQ-15 |
| CPR-REQ-14 | CPR **应**将作废/无效/重复建档合同剔除有效金额并单列（山东重复件口径） | Duplicate/void contracts listed, excluded from valid amount | PDL-REQ-14 |
| CPR-REQ-15 | CPR **应**通过 feature flag `cdi.use_cpr` 被 CDI 复用为 N2/事实源，默认关、四实例回归全绿后切默认；可回滚 | CDI integration shall be flagged and reversible | ADR D2 |
| CPR-REQ-16 | CPR **不应**重写 L2 浏览器自动化/鉴权/下载，不应自动发起 OA 流程或对外发送，凭据不应入任何产物 | The system shall reuse L2 and forbid external side effects | — |

## 3. 非功能需求
- CPR-NF-1 真实取数：E2E 必须真实 HTTP/浏览器，禁用 TestClient 替代网络/鉴权口径。
- CPR-NF-2 幂等：同客户同输入连跑两次 metrics 完全一致。
- CPR-NF-3 进度：>10s 操作走 job 表异步 + 前端轮询进度。
- CPR-NF-4 可恢复：gate 可跨天，状态 SQLite 持久化。
- CPR-NF-5 scheduling=on_demand（CLI/skill 触发，无定时），按 on_demand 口径声明 health（CLI 自检），入册不悬置。

## 4. 约束与不做
不做 CDI 六产物（验收单/回款等）；不重新定义台账规则（统一引用 PDL）；LLM 不做实体/映射最终裁决。
