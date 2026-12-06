# VERIFICATION — Operational Ontology P8.0 评测层（Phase A）v1.0

> L2 · ai-knowledge-base · 2026-12-06 · Jerry 🦞
> 对应设计：`docs/DESIGN-DETAIL-operational-ontology-p8-v1.0.md`（Phase A）
> 结论：**PASS** —— 设计 §5 验收项 #1、#2（属 Phase A 范围）逐条满足，零回归。

---

## 1. 交付物

| 文件 | 说明 |
|---|---|
| `ai_kb/ontology/eval_harness.py`（231 行） | `EvalHarness`：套件/用例注册、真实链路执行、pass@1/pass@k、trajectory 顺序断言、形式化/故障注入覆盖率 |
| `ai_kb/db.py` | 新增 `init_ontology_eval_tables()` + 4 表（`ont_eval_suite/case/run/result`），**migration v14**；挂入统一 `init_ontology_tables()` |
| `ai_kb/ontology/__init__.py` | 导出 `EvalHarness` |
| `tests/test_ontology_eval_harness.py`（249 行，8 用例） | 全部驱动**真实** ProposalService 链路（propose→validate→review/commit），每次连跑用全新临时库 |

**零新增第三方依赖**（仅标准库 json/time + 现有 ai_kb）。

## 2. 验收项逐条核对（设计 §5）

| # | 验收标准 | 结果 | 证据用例 |
|---|---|---|---|
| 1 | 建套件→跑 run→报告含 pass@1/pass@3/formalization/fault_injection；故障注入 block 必 fail-closed；trajectory 能抓顺序违规 | ✅ | `test_allow_case_passes_real_chain`、`test_block_fault_injection_case_must_be_denied`、`test_block_case_fails_if_gate_wrongly_allows`、`test_trajectory_assertion_detects_order_violation`、`test_coverage_metrics` |
| 2 | 全部新用例真实走 propose→validate→review→commit(**dry-run**)，不产生真实写 | ✅ | action 的 `writeback_target=None`；executor 驱动到 committed 但无任何连接器调用；`test_block_*` 同时验证 gate 在 validate 即 fail-closed |
| 附 | pass@3 必须三次全中（2/3 不算） | ✅ | `test_pass3_is_strict_all_three`（flaky executor：pass1>0 但 pass3=0） |
| 附 | migration v14 注册 + 幂等 | ✅ | `test_migration_v14_registered`、`test_eval_tables_idempotent` |

**关键语义已锁死**：评测结果**只写 `ont_eval_*` 度量表，绝不参与任何 allow/deny 决策**（执行器只观察 ProposalService 返回，无任何回调到 gate）。

## 3. 回归证据（实测，2026-12-06，组件 .venv / Python 3.14.7）

- **L2 ai-knowledge-base 单测**：`208 passed`（原 200 + 新增 8），零回归。
- **L2 集成**：`11 passed`（test_ontology_gate_e2e + test_pipeline_e2e）。
- **L3 contract-management 本体集成**：`5 passed`（test_ontology_l2_integration）。
- **L4 bangcle-contract 本体重依赖**：OA writeback proposal / ontology preflight / ontology bridge / bridge e2e 共 `23 passed`。
- **L4 全量**：`509 passed, 13 skipped, 2 failed, 6 error` —— 失败/错误**全部与本次无关**，已逐一核实根因：
  - `fitz`(PyMuPDF) / `rapidocr` / `playwright` 未在 L2 venv 安装（环境缺失，collection/e2e error）；
  - `test_pm_render_risk` 企微可用性断言，属并行会话正在修改的 `services/oa/enhance/pm/risk.py` WIP + 本机企微环境，非本体改动。
  - 本次改动为**纯新增表 + 纯新增模块**，未触碰上述任何文件/路径。
- **迁移升级路径**：v13 老库 → 调统一入口 → 自动升到 v14，4 张 eval 表建立；重复调用幂等（脚本实测 version 13→14，再调仍 14）。

## 4. 设计 §7 待审项落地情况（owner 已授权"按建议执行"）

- 用例先覆盖代表性 action（submit_contract），allow + block 两类，纯增；✅
- content_hash / audit_chain 属 **Phase B（P8.1）**，本阶段不涉及；
- Phase 顺序：先 A 后 B，A 独立验收（本文件）。

## 5. 未完成 / 下一步

- **Phase B（P8.1 写效果边界）** 尚未开工：`ont_proposal.content_hash` 精确绑定、`ont_writeback_effect`（readback/回执/indeterminate/canary）、`ont_audit_chain` 防篡改哈希链、OWASP Agentic Top10 映射文档。这是 P4 OA 真写回强制前置。
- 评测用例目前用参考执行器覆盖 1 个代表性 action；后续可按 domain（fde-exam / ai-ontology）扩套件。

> 本次仅建设 + 自测通过；是否提交及进入 Phase B，按 owner 指令推进。
