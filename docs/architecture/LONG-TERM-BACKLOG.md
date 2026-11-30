# 长期项总清单 · Owner + 优先级

> 建立：2026-11-30（Limin Ren 指令：无对应执行会话的长期项，默认 owner=主会话 Jerry）
> 单一事实源：`docs/architecture/DEFECT-LEDGER-2026-11-20.md`（本文件为其 owner/优先级投影视图）
> 维护：状态变化时同步两处；本文件不复制大段证据，只放「谁做、什么优先级、卡在哪」。

## 优先级口径

- **P0** 阻塞其他建设 / 安全或正确性红线，需立即推进
- **P1** 本期主线，条件基本具备，应尽快开工
- **P2** 已立项或条件部分具备，按节奏推进
- **P3** 受环境/外部条件阻塞，条件到位即开工
- **P4** 外部额度/低优先观察项，留证即可

## 总表（未闭环项）

| 账本 ID | 事项 | Owner | 优先级 | 当前状态 / 卡点 | 下一步 |
|---|---|---|---|---|---|
| L-A-01 | Q-2 意图基准集 20 条定标 | **Rex 裁定** → 主会话执行 | **P0** | 定标文档已备（`intent-benchmark-20-calibration.md`），4 项争议待 Rex 拍板；YAML fixture 未生成 | Rex 裁 B-1/B-4/B-7/A-4 → 主会话冻结 fixture |
| L-B-01 | capability-router 建设 | **主会话** | **P1** | 已立项骨架（`15785c4`：DESIGN-v1.0 + router-policy.yaml + 架构登记）；P0 基准集卡 Q-2 | P1/P3/P4 不依赖定标可先行；P0 命中率随 Q-2 |
| L-D-01 | dreaming 管线「只进不出」（7599 staged 永不 promote；deep/rem 高度模板化） | **主会话** | **P1** | 真实缺陷已定性；机制未定（谁 rank/promote、阈值、去重），属新组件须走完整生命周期 | 先出机制 DESIGN 交 Rex 拍板，再建设 |
| L-D-07 | delivery-center v2 剩余 26 failed | **BDMS系统建设会话**（主会话已转交） | **P2** | 分类锁定（#N/A 传播 8 / KeyError 5 / …），根因提交 `20f2824`；转交审批 3 次超时 | 需 Rex 在 Control UI 批准转交，或直接到 BDMS 会话下达 |
| L-B-03 | ones-browser-export 真实 E2E | **主会话** | **P3** | 离线契约已过；受登录态 / CDP 环境阻塞 | 待专用 CDP 环境，与其他 E2E 合并排期 |
| L-A-02（残余） | 会话中断根因：`keepRecentTokens` 上调 + transcript 按 task_id 分文件 | **主会话** | **P3** | `postCompactionMaxChars` 40000→96000 已执行（`2f844a7`）；另两项单独立项 | 观察 96000 效果后评估 keepRecentTokens；transcript 分文件立项 |
| L-C-04 | bdms 默认回归耗时长（24m43s，零失败） | **主会话** | **P3** | 已证伪「挂死」：大黄金 xlsx IO + 预测模型耗时；非缺陷 | 全量回归按 ≥25min 预算；考虑 slow 标记细化 |
| L-C-01 | deepseek 两模型 HTTP 402 | **主会话** | **P4** | 外部额度问题；**2026-11-30 coding-plan 额度已恢复** | 择机跑一次两模型调用验证恢复 |

## 已闭环（本期销账，不再占 owner）

L-A-03（5 份 ADR accepted `4ac248c`）、L-D-02/03/04/05（4 项伪缺口/已闭环）、L-D-06（6 份 skill bins 核实不写）、L-E-01/02/03/04/05/06/07/08/09、L-B-02（降级并入 L-D-06）、L-C-02/03（销账/依赖告警）、短号 ADR 改号 032/033/034/035（`5a66a28`/`347ef1c`）。

## 推进顺序建议

1. **Rex 裁 Q-2 四项**（唯一 P0，解锁 capability-router P0 基准）。
2. 主会话并行：capability-router P1/P3/P4（不依赖定标）+ dreaming 机制 DESIGN。
3. BDMS 会话接 L-D-07（待转交通道打通）。
4. 环境到位后做 L-B-03 E2E；观察期后处理 L-A-02 残余；L-C-01 顺手验证。
