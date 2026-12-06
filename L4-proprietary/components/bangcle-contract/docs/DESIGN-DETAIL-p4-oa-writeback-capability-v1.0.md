# DESIGN-DETAIL — P4 OA 真写回「能力」建设（执行仍冻结）v1.0

> L4 · bangcle-contract · 2026-12-06 · Jerry 🦞
> 状态：**能力建设设计**。本设计交付的是"可治理的写回能力骨架 + 证据链贯通"，
> **不包含、也不触发任何对生产泛微 OA 的真实写**。真实写执行必须由 owner 当次明确指令（见 USER.md「OA/P4 真写回执行红线」）。
> 前置：P8.0 评测层（`d471753`）、P8.1 写效果边界（`f58c8da`）已上线。

## 1. 目标与非目标

**目标**
1. 让**多步 Saga** 具备 P8.1 的逐步 readback + 首步 canary 闸（当前只有单步路径有）。
2. 让 `OaWritebackConnector` 在 **dry-run** 下产出**显式标注 `simulated=true` 的效果证据**，贯通"提议→人审→（模拟）写→readback→对账"全链路，可在零外部风险下被 P8.0 评测与回归覆盖。
3. 把"真实写端点"隔离成一个**未闭合就 fail-closed 的插口**（WriteEndpoint），杜绝臆造 URL：只有 owner 人工抓包得到的真实契约注入后才可真写；否则任何 `dry_run=False` 一律拒绝。

**非目标（本轮不做）**
- 不实现任何真实泛微 HTTP 写（P4.2 抓包契约未闭合）。
- 不放开自动执行；commit 仍只能由 human 令牌触发。
- 不改 P1–P8 既有语义；零新增第三方依赖。

## 2. 业界依据（沿用 P8 调研，不重复调研）
- Saga **pivot step / canary**：首步小流量、读回确认后才继续（Azure Microservices Saga、Temporal 活动后 verification）。
- **Effect read-after-write**：外部系统状态以独立读为准，而非调用自报成功（Palantir writeback API 的 confirmation handle 思想）。
- **Fail-closed 插口**：未知外部端点默认拒绝（OWASP Agentic — tool misuse / SSRF 面收敛）。

## 3. 方案

### 3.1 L2 SagaOrchestrator 增加逐步证据 + canary（ai_kb）
- `SagaOrchestrator.run(step_effect_hook=None)`：每步 `apply()` 成功后调用
  `hook(step, ctx, seq) -> None`；hook 抛 `CanaryHalt` 即**停止后续步骤**，report 记
  `ok=False, failed_step=<canary>, error="canary_unconfirmed"`，并对已成功步骤逆序补偿（OA 步补偿恒不可用→标 reconciliation_required）。
- 钩子由 ProposalService 提供（L2 不直接依赖 db recorder 的具体表）：
  调 `connector.readback(ctx)` → `classify_outcome` → `WriteEffectRecorder.record(canary = 1 if seq==0 else 0, commit=False)`；
  **seq==0（首步）若 outcome != confirmed → 抛 CanaryHalt**；后续步非 confirmed 记 indeterminate 但不阻断（除非配置要求步步确认，默认首步闸）。

### 3.2 OA 连接器 dry-run readback（L4）
- `OaWritebackConnector.readback(ctx)`：
  - `dry_run=True`：返回 `{"matched": True, "receipt": None, "payload": ..., "simulated": True}`
    —— 明确是**模拟**确认，证据落库时 outcome 仍走分类，但 payload 带 `simulated` 标记，区别于真实 confirmed。
  - `dry_run=False` 且写端点插口未闭合：`readback` 不可独立核验 → 返回 None（→ indeterminate），与"真实外部写默认不可自证"一致。
- `apply()` 冻结语义不变：`dry_run=False` 且无已授权 WriteEndpoint → RuntimeError fail-closed。

### 3.3 WriteEndpoint 插口（真实写唯一入口，本轮只定契约不接真端点）
- 新增 `OaWriteEndpoint` 协议：`submit(target) -> receipt`、`readback(target) -> dict|None`。
- 默认实现 `FrozenWriteEndpoint`：两个方法都 fail-closed（RuntimeError / None）。
- 真实实现 `CapturedHttpWriteEndpoint` **留待 P4.2**：端点 URL/字段/nonce 来自 owner 人工抓包的契约文件（不入代码硬编码、不含密钥），且对单据白名单 + owner 当次授权双重校验后才允许注入。本轮只留接口与冻结实现 + 测试，不写真实 HTTP。

## 4. 数据与迁移
- 复用 P8.1 `ont_writeback_effect` / `ont_audit_chain` / `ont_proposal.content_hash`，**无新迁移**。
- `ont_writeback_effect` 多步时 step_seq>0；首步 canary=1。payload 中 `simulated` 仅作标记，不改表结构。

## 5. 验收标准（先于代码）
1. 多步 Saga：首步 readback 非 confirmed → 后续步**不执行**，report `canary_unconfirmed`，已成功步进入补偿/对账；`ont_writeback_effect` 首步 canary=1、outcome 非 confirmed。
2. 多步 Saga 全 confirmed → 每步一条 effect（step_seq 递增、首步 canary=1），commit 成功。
3. OA dry-run 全链路（propose→validate→review→commit with OaWritebackConnector）落 `confirmed` + `simulated=true` 证据；不发任何 HTTP（用网络访问禁断/无 endpoint 注入佐证）。
4. `dry_run=False` + 仅 FrozenWriteEndpoint → apply 直接拒绝；readback 给 indeterminate；**测试中无任何真实 OA 主机被连**。
5. 回归：L2 全量、L3 本体集成、L4 本体重依赖全绿；零新增第三方依赖。

## 6. 风险与红线
- 真实写执行 = 最高优先级红线，默认冻结，逐单据逐次授权；本设计任何代码路径都不得在无 owner 当次指令时触达真实 OA。
- 抓包只读取证，写点击由 owner 人工完成（已登录客户端只读红线）。
- 模拟证据必须带 `simulated`，绝不与真实 confirmed 混淆，避免"测试成功"被误读成"生产可写"。

## 7. 交付与提交
- L2 改动（saga.py / proposal.py + 测试）与 L4 改动（oa_connector.py + 新 endpoint 协议 + 测试）分别走资产闭环隔离提交；DESIGN/VERIFICATION 随附。
