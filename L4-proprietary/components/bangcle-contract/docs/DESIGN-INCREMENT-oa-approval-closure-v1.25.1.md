# 设计增量 · OA 合同审批 v1.25 收口（v1.25.1）

> 生成：2026-12-24 ｜ 契约版本：ADR-035 ｜ 归属：OA workflowid=757 合同审批能力 v1.25 两遗留收口 ｜ 数据基准：2026-12-24

## 0. 溯源链

- 输入：R2 会话机制（`services/oa/cube.py`、`browser_fallback.py`）、29 张历史 capture（`tmp/oa-pif/raw/*`）。
- 字段实证：field27999 取值由 body.txt「甲方类型」标签实测（888166=「直销客户商务公司」）。
- 上游：`DESIGN-INCREMENT-oa-approval-gap-fix-v1.25.md`（H1–H5）；本增量只收口该文「已知边界」两条，不回改其正文。
- 授权：Rex 2026-12-24 14:36「参考并处理遗留问题，收口本轮任务」。

## 1. R2 概算 OA 会话自愈前置（带节流，防风控）

### 现状
- R2 读 OA Cube 卡片，会话来自 `state.json`（ecology cookie），与 ONES 9333 是两套独立会话；cookie 过期 → `check_estimate` 返回 `skipped=session_expired`。
- `heal_session()` = 完整 IAM headless 登录（账密 + IMAP 验证码 + SSO 换票），耗验证码、有风控风险，**不得在编排中高频自动触发**。

### 方案（新增 `services/oa/enhance/oa_session.py`，runner 接线）
- 触发点：仅当 R2 `skipped=="session_expired"`（真过期）；`no_billid/no_permission/read_failed/no_data` 不自愈。
- 自愈**至多一次**，随后重试 R2 一次，无重试循环。
- **持久化节流**：marker `~/.openclaw/data/clm-oa-recon/.last_oa_heal` 记录最近一次自愈**尝试**时间（成功/失败都写），跨进程生效；冷却窗口 600s 内不重复完整登录，直接降级并在 `degraded` 加 `OA_SESSION`。
> ⚠️ 数据源可能过期：R2 读 OA Cube ecology cookie，过期时按本节节流自愈；冷却中无法重建则显式降级，不使用可能过期数据出结论。

- 返回 `oa_session: {status: reused|healed|cooldown|failed, detail, cooldown_remaining}` 进入结果，显式可观测。
- 会话有效（R2 正常）时 status=reused，**零登录**。

满足 Rex 条件：非频繁（10 分钟窗口 + 单次编排一次）、仅在真过期时触发；触发本身是无人工的 IAM headless 既有可信通道。

## 2. H1 流程甲方口径——数据驱动重写（复核 29 张历史单）

### 2.1 离线统计【已验证 2026-12-24｜tmp/oa-pif/raw 29 单只读 capture】（零风控）
对 `tmp/oa-pif/raw` 29 张可解析历史单，按甲方类型统计「浏览框甲方 vs 最终用户」：

| field27999 | 含义 | 单数 | 浏览框=最终用户 | 推断正确口径 |
|---|---|---|---|---|
| `0` | 直签 | 15 | 14 | 浏览框**应=最终用户** |
| `1` | 直销客户商务公司（转售） | 3 | 1（892442，异常） | 浏览框应=商务公司 |
| `2` | 代理商（转售） | 11 | 1（894564，即人工退回点） | 浏览框应=代理商 |

关键修正：
1. **type=1「直销客户商务公司」原代码完全漏判**（旧逻辑只认 `0/2`）；它与 type=2 同为转售结构。
2. H1 改为**纯表单口径**（浏览框甲方 × 最终用户 × 甲方类型），不再依赖脆弱的 `.doc` 甲方抽取（抽取失败曾导致 manual）。
3. 合同抽取甲方降级为**弱交叉**：仅转售单且「流程甲方/最终用户/合同甲方」三方互异时追加授权链路提示。

### 2.2 判级（为何主体不一致用 warn 而非 block）
- 直签（type=0）：浏览框=最终用户→pass；不一致→**warn**（仅 890406 一例异常，未经人工证明为错，不臆断）。
- 转售（type=1/2）：浏览框=最终用户→**warn**（894564/892442 形态，提示改填签约中间商）；=中间商→pass；三方互异→warn。
- 甲方类型缺失→manual。
- 全部用 warn/manual，不用 block：转售结构合法，「浏览框填最终用户」是**填写口径偏差需评审确认**，不是确定性合同非法；最终退回由 R2 税率/分项等硬检查 + 人工决定。这与人工在 894564「要求修改流程甲方但仍在评审流」的实际处置一致。

## 3. 影响面 / 回滚
- 新增 `oa_session.py`；改动 `runner.py`（R2 自愈 + oa_session 返回）、`checks.py`（H1 重写）、`oa_form.py`（type=1 注释）。
- 新增单测：`test_oa_session_heal_v125.py`（7，含 runner 自愈/冷却集成）、H1 测试改为 7 个数据驱动用例。
- 回滚：revert 单提交即可，无数据/调度变更。

## 4. 质量信号

- 验收由 `VERIFICATION-oa-approval-closure-v1.25.1.md` 承载：743 passed 全量、29 单统计可复算、真实 R2 读路径 reused=一致。
- 防风控为硬约束（仅真过期触发 + 600s 持久化冷却 + 单次≤1 登录），有专门单测锁死。
