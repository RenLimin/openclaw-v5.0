# VERIFICATION — Operational Ontology P8.1 写效果边界（Phase B）v1.0

> L2 · ai-knowledge-base · 2026-12-06 · Jerry 🦞
> 对应设计：`docs/DESIGN-DETAIL-operational-ontology-p8-v1.0.md`（Phase B）
> 结论：**PASS** —— 设计 §5 验收 #3–#6 逐条满足；B1/B2/B3 建成并测试锁定，B4 文档对标完成；零回归。

## 1. 交付物

| 文件 | 内容 |
|---|---|
| `ai_kb/ontology/evidence.py`（234 行） | B1 `compute/verify_content_hash`+`EvidenceMismatch`；B2 `classify_outcome`+`WriteEffectRecorder`（含 canary 闸）；B3 `AuditChain` 哈希链。仅标准库 hashlib/json |
| `ai_kb/ontology/connectors/base.py` | 连接器新增可选 `readback()` 钩子；`NullConnector` 确定性 confirmed |
| `ai_kb/ontology/proposal.py` | propose 落 content_hash；commit 重算比对（不符 denied+链记录）；单步写回采集效果证据；成功 commit 追加 allowed 哈希链 |
| `ai_kb/db.py` | **migration v15**：`ont_proposal.content_hash`（additive，历史 NULL）+ `ont_writeback_effect` + `ont_audit_chain`；随 proposal 表族幂等创建 |
| `tests/test_ontology_evidence.py`（14 用例） | B1 哈希稳定性/篡改拒绝/历史兼容；B2 outcome 分类/canary/真实 commit 证据；B3 链追加/篡改检出；migration |
| `docs/SECURITY-AGENTIC-TOP10-mapping-v1.0.md` | B4 OWASP Agentic Top10/AARM 自评（Full/Partial/Gap 诚实标注） |

**零新增第三方依赖。**

## 2. 验收逐条（设计 §5）

| # | 标准 | 结果 | 证据 |
|---|---|---|---|
| 3 | propose 后篡改 change_set → commit 拒绝并记 evidence_mismatch | ✅ | `test_tampered_params_after_approval_rejected`（参数改 amount→999999 被拒、状态仍 validated）、`test_tampered_refs_after_approval_rejected`（追加对象引用被拒） |
| 4 | readback matched→confirmed；无回执且读不到→indeterminate（非 failed/confirmed） | ✅ | `test_classify_outcome_states`、`test_commit_records_confirmed_effect_for_null_connector`、`test_commit_records_indeterminate_when_no_readback` |
| 5 | 多步 writeback 第一步非 confirmed → 后续中止（canary） | ✅（机制+单测） | `test_effect_recorder_persists_and_canary_gate`（`canary_may_continue` 仅在最新 canary=confirmed 时 True）；多步编排逐步接入随 P4 OA 解冻（当前无真实多步连接器，编排点已留 readback 钩子） |
| 6 | 审计链中间被改 → 校验失败可检出；链尾可读 | ✅ | `test_audit_chain_append_and_verify`、`test_audit_chain_detects_tampering`（改 seq1 decision → verify 在 broken_at_seq=1 失败）、`tail()` |
| 7 | 零新依赖；P1–P7 回归不破坏 | ✅ | 见 §3 |
| 附 | 历史提案 content_hash=NULL 走旧路径仍可提交（向后兼容） | ✅ | `test_legacy_null_hash_still_commits` |

**不变量保持**：indeterminate **不改变** P4"外部写不可自动补偿"语义——本地状态照常落地，但效果证据标 indeterminate 供后续对账；评测/证据均**不参与 allow/deny 自动决策**。

## 3. 回归证据（实测 2026-12-06，组件 .venv / Python 3.14.7）

- **L2 单测**：`222 passed`（Phase A 后 208 + Phase B 新增 14，含原有）；**L2 集成** `11 passed`。
- **L3 contract-management 本体集成**：`5 passed`。
- **L4 bangcle-contract 本体重依赖**：writeback proposal / ontology preflight / ontology bridge / bridge e2e 共 `23 passed`。
- **迁移**：v13 老库 → 统一入口 → v15；content_hash 列与两张证据表建立；重复调用幂等（脚本实测 before=13→after=15）。
- L4 全量中与环境/并行 WIP 相关的既有失败（fitz/rapidocr/playwright 缺失、pm/risk.py 企微断言）与本次无关，Phase A VERIFICATION 已记录，本次未触碰那些路径。

## 4. 边界与下一步

- **B2 多步 canary 与真实外部 readback/回执**：机制与单测就位，端到端随 **P4 OA 真写回解冻**落地（P8.1 本就是 P4 强制前置——前置已建好）。
- **审计链外部锚定**（WORM/时间戳）为可选增强，未建（见安全映射残余风险 #2）。
- P9（自主权阶梯）按 owner 拍板仅观测，未在本阶段动工。

> P8.0 + P8.1 至此建设 + 自测 + 验收文档齐备；提交按资产闭环隔离进行。
