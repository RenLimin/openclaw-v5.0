# DESIGN-DETAIL — Operational Ontology P8：评测层 + 写效果边界 v1.0

> L2 · ai-knowledge-base · 归属：Operational Ontology P8（P7 之后下一阶段）
> 版本 v1.0 · 状态：**设计待审** · 2026-12-06 · Jerry 🦞
> 依据：`docs/research/ASSESSMENT-ontology-optimization-gaps-v1.0.md`（G1/G2，owner 已拍板立项 + P8.1 定为 P4 强制前置）
> 业界依据：AIP Evals（官方）、IETF action-evidence-boundary/attestation-receipts、ToolJet/ActionRail、NVIDIA auto-ontology eval-lift、EIO-Agents（社区/开源三路调研，见 raw/2026-12-06-ont-lane{1,2,3}.md）

---

## 0. 目标与边界

**目标**：把"治理机制本身"变成可评测、可证有效的对象（P8.0），并为外部写回补上"效果证据链"（P8.1，P4 OA 真写回前置）。

**不做**：不引入任何新第三方依赖（延续 P1–P7 纪律）；不改既有 P1–P7 语义（Proposal Gate / Saga / Markings 契约不变）；不真写任何外部系统（P4 仍冻结，P8.1 只建证据机制与 dry-run 通道）。

**红线**：P8.1 的效果回执/readback 只是"证据采集 + 判定"，**绝不改变"OA 写不可自动回滚、人工工单补偿"这一 P4 冻结语义**；评测结果可失败、可告警，但**永不自动作出允许/拒绝**（评测只产出度量，不进决策路径）。

---

## 1. 缺口与需求（G1/G2 展开）

- **G1 评测层缺失**：548 用例测"机制对不对"，没测"装上本体后 agent 任务完成率 / gate 拦截率 / 全链路 pass^k / 规则形式化覆盖率"。
- **G2 效果边界缺失**：commit 不绑定 args 哈希（批 A 执 B）；写成功靠 saga 自报、无接收方回执/独立 readback；outcome 无 indeterminate；审计同库可被 agent 写路径触达、非防篡改。

---

## 2. 设计（两阶段，可独立验收）

### Phase A — P8.0 评测层（Ontology Eval Harness）

**A1 评测套件注册**（新表 `ont_eval_suite` + `ont_eval_case`）
- 一个套件绑定一个目标（action_type / function / domain），一套件多用例。
- 用例字段：`kind`（action / retrieval / decision）、`input`（动作参数/查询）、`expected`（期望：`block`/`allow`/特定 outcome/检索命中 id 集合）、`assert_type`（exact / contains / block / allow / trajectory）、`weight`（默认 1）。
- 关键语义：**预期被挡**（block）用例 = 故障注入——故意构造"必被 gate 拦下"的违规提案，断言 proposal/commit 一定拒绝。

**A2 执行与报告**（`EvalHarness.run(suite_id)`）
- 每条用例走真实 `ProposalService.propose → validate → review(human token) → commit(dry-run)` 全链路（不落真实写）。
- 产出 `ont_eval_run` + `ont_eval_result`：pass/fail、实际 decision 代码、耗时。
- **pass^k 指标**：`pass@1` = 单次通过率；`pass@3` = 同一用例连跑 3 次全通过率（社区：单次 75% 时 pass@3≈42%，故必须连跑）。
- **trajectory 断言**：`assert_type=trajectory` 用例校验顺序不变量（如 `precondition→propose→review→commit` 成对出现、`commit 必须先于 writeback`、`dry-run 不得产生真实写`）。

**A3 形式化覆盖率指标**（`ontology_metrics` 视图/统计函数）
- `formalization_coverage` = 绑定可执行检查（precondition / eval case / policy 规则）的规则数 ÷ 规则总数。社区硬数据：全测绿系统仍有 46% 规则只在 prompt——我们要把"可执行绑定率"变成可查数字。
- 配套 `fault_injection_coverage` = 每个 action_type 至少 1 条 block 用例的比例。

**A4 与现有 metrics.py 的关系**
- 保留 `MetricsCollector`（检索/ingest 计数）；新增的评测指标独立落 `ont_eval_*` 表 + 一个汇总查询函数，不混入检索计数器。

### Phase B — P8.1 写效果边界（Write Evidence Boundary）

**B1 提案内容哈希绑定**（`ont_proposal` 增列）
- `content_hash`：propose 时对 `(action_type_id, object_refs, change_set, params)` 做规范序列化 + SHA-256。
- `commit` 时**重算**并比对：不一致 → 拒绝并记 `evidence_mismatch`（防"批 A 执 B"、防审批后参数被改）。这是 IETF exact-action binding 的落点。
- 幂等键继续生效（`idempotency_key` UNIQUE 不变）。

**B2 效果回执 + 写后 readback**（`ont_writeback_effect` 新表，dry-run 通道）
- 每次写回 connector 完成后（或 dry-run 时）采集"效果证据"：
  - `receiver_receipt`：接收方签署的回执原文（**外部系统给才采；自报不算**；P4 前无真实接收方 → 该字段为 null，dry-run 记录 `simulated`）。
  - `readback`：写后**独立**查询（逐字段比对写前快照 vs 写后状态），产出 `matched` / `mismatched` / `unreadable`。
  - `outcome` 枚举：`confirmed`（readback 匹配）/ `indeterminate`（无法确证，如接收方无回执且读不到）/ `failed`。
- **关键语义**：`indeterminate` ≠ 成功。commit 事务对 `indeterminate` 的处理：**仍按现有规则落地本地状态**，但 `ont_writeback_effect.outcome=indeterminate` + 审计告警，后续对账（P4.4 reconcile）把它当"待确认"而非"已成功"。
- **canary 规则**：多步骤 writeback_steps 时，第一步先执行并 readback，`confirmed` 才继续后续步骤；否则中止（批量写首条 canary）。

**B3 防篡改审计（tamper-evident）**
- 新增 `ont_audit_chain` 表：每条 = `(prev_hash, seq, payload_hash, policy_version, decision, reason, ts)`，哈希链。
- 写入点：`PolicyEvaluator` 每次判定（markings/visibility）、`ProposalService` 每次 commit 决策、P8.1 每次证据判定。**链尾哈希**存 `kb_audit_log.details` 或独立 `ont_audit_chain_tail` 表。
- **脱离 agent 写路径**：`kb_audit_log` 保持现状；新增链表的写入点只在 ProposalService/PolicyEvaluator 内（agent 无法经 MCP/query 写），且哈希链使任何篡改可被检测。
- 不引库：SHA-256 + 标准库实现。

**B4 合规对标（文档级，先不做代码）**
- 产出一份 `SECURITY-AGENTIC-TOP10-mapping-v1.0.md`：把现有 P1–P7 + P8 映射到 OWASP Agentic Top10 / AARM R1–R9，标 Full/Partial/Gap。纯文档，不改代码。

---

## 3. 数据模型（新增表，migration v14）

```sql
-- P8.0
ont_eval_suite(id, name, target_type, target_id, domain_id, created_at)
ont_eval_case(id, suite_id, kind, input, expected, assert_type, weight)
ont_eval_run(id, suite_id, run_at, pass_count, fail_count, pass1, pass3)
ont_eval_result(id, run_id, case_id, passed, decision_code, latency_ms, detail)

-- P8.1
ont_proposal   + content_hash TEXT
ont_writeback_effect(id, proposal_id, step_seq, connector_key, outcome,  -- confirmed|indeterminate|failed
                     receiver_receipt, readback_payload, readback_matched, ts)
ont_audit_chain(id, seq, prev_hash, payload_hash, policy_version, decision, reason, actor_kind, ts)
```

---

## 4. 关键决策（含取舍）

| 决策 | 选择 | 理由 |
|---|---|---|
| 评测走真实链路还是 mock | **真实链路 + dry-run** | 与 P1–P7 一致；dry-run 保证不落真实写 |
| pass^k 用几连跑 | **pass@1 + pass@3** | 社区口径；避免单次偶然 |
| args_hash 绑定在哪 | **propose 落库、commit 重算比对** | 最贴近 IETF exact-action binding，改动最小 |
| indeterminate 的处理 | **本地照常落地 + 证据标 indeterminate + 告警** | 不改 P4"外部不可补偿"语义，只补"不确定≠成功"的记账 |
| 审计链实现 | **标准库 SHA-256，不引依赖** | 延续零第三方依赖纪律；MS AGT 只抄设计 |
| 是否允许评测结果自动放行 | **绝不** | 评测只产出度量，决策权永远在 gate + 人 |

---

## 5. 验收标准（Verification 时逐条核对）

1. **P8.0**：建套件 → 跑 run → 报告含 pass@1/pass@3/formalization_coverage/fault_injection_coverage；故障注入 block 用例必 fail-closed；trajectory 用例能抓"顺序违规"。
2. **P8.0**：全部新增用例真实走 propose→validate→review→commit(dry-run)，不产生任何真实写（DB 断言 writeback 无外部调用）。
3. **P8.1**：propose 后篡改 change_set → commit 必须拒绝并记 `evidence_mismatch`。
4. **P8.1**：readback matched → `confirmed`；接收方无回执且读不到 → `indeterminate`（不是 failed，也不是 confirmed）。
5. **P8.1**：多步 writeback 第一步 `indeterminate`/`failed` → 后续步骤中止（canary）。
6. **P8.1**：审计链任意中间一条被改 → 链校验失败可检出；链尾可读。
7. **零新增第三方依赖**；P1–P7 全量回归（548+）不破坏。

---

## 6. 业界最佳实践引用（调研来源）

- Palantir AIP Evals（2026-11，Workflow Lineage 内嵌评测/未评测资源暴露）— lane1 报告 发现2
- Palantir Ontology Snapshots（DevCon 7：生产快照作基准）— lane1 发现2
- IETF draft-schrock-action-evidence-boundary-06 / draft-chueayen-attestation-receipts-04（args_hash、单次、过期、接收方签署回执、indeterminate）— lane2 发现3
- ToolJet/ActionRail（Apache/Py：参数值级 allow/hold/block）— lane3 增量1
- NVIDIA/auto-ontology（Apache/Py：eval-lift 验收口径）— lane3 增量4
- microsoft/agent-governance-toolkit（MIT/Py：防篡改决策审计 + OWASP Agentic Top10 映射）— lane3 增量2
- 预印本 "Formalize or Lose It"（Zenodo 2026-11：46% 规则只在 prompt / 故障注入）— lane2 发现1
- Anthropic pass^k / OpenTelemetry trajectory monitor — lane2 发现5
- EIO-Agents（证据→PASS/REVIEW/BLOCK 可重算记录）— lane2 发现5

---

## 7. 待审项

1. P8.0 评测用例是否先覆盖 **fde-exam + ai-ontology 两个 domain** 的代表性 action（建议：先各 3–5 条，纯增不必多）。
2. content_hash 是否**必填**（建议：新提案必填；历史提案为 null 兼容，commit 遇 null 走旧路径）。
3. `ont_audit_chain` 是否先只记 **PolicyEvaluator + commit 决策**两类（建议：先两类，跑通再扩）。
4. 阶段交付顺序：**先 A（评测层）后 B（效果边界）**，各自独立验收，B 不阻塞 A。
