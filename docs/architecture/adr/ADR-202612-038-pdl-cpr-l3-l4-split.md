---
type: adr
id: ADR-202612-038
status: accepted
date: 2026-12-16
deciders: [Rex]
layers: [L3, L4]
stage: design
tags: [project-summary, ledger, entity-resolution, l3-l4-boundary, cdi, adr]
---
# ADR-202612-038：客户项目汇总能力的 L3/L4 拆分与继承（PDL × CPR）

> 状态：**accepted**（2026-12-16 Rex 分两轮拍板：16:23 确认 4 点方向，16:32 确认 L3 不含渲染、旧 skill 薄路由）
> 提案人：Jerry🦞 · 关联：REVIEW v1.0（PASS-with-conditions，2 BLOCK 已在设计层清零）

## 背景
四个真实客户汇总（建行/山东城商行/华夏信用卡/合肥梆梆）方法论一致，3/4 靠 `/tmp` 临时脚本手工完成，不可复现、口径漂移。既有 `bangcle-project-summary`（L3，无执行器且含 Bangcle 专属内容放错层）与 CDI（L4，取数层读静态周报 CSV、硬编码客户前 4 字、E2E 换客户未跑通）均不能直接满足。

## 决策（一组关联决策）
- **D1 L3/L4 拆分与继承**：新建 L3 `project-delivery-ledger`（PDL）为父契约，只含运行时无关的台账数据模型、抽象源端口、证据三档、映射三档、纯函数不变式校验器；新建 L4 `customer-project-register`（CPR）为子实现，继承 PDL 并实现 ONES/OA 适配器、Bangcle 主体消歧、XSZS↔SSXM 映射与确定性引擎。依赖严格单向 L4→L3。
- **D2 CPR 作 CDI 上游**：CPR 作为独立事实引擎，CDI 的 N2 取数/签约事实源重构为调用 CPR；CDI 专注六产物编排与签发。CDI 依赖 CPR，不反向。经 feature flag `cdi.use_cpr` 灰度，四实例回归全绿后切默认。
- **D3 L3 仅契约 + 纯校验器，不含渲染**：Markdown/Excel 渲染全部归 L4，保 L3 运行时无关纯净（L3 禁止任何 IO/网络/厂商标识，静态扫描门强制）。
- **D4 旧 skill 薄路由保留一个发布周期**：`bangcle-project-summary` 通用段迁入 PDL、专有段下沉 CPR 后，旧 SKILL.md 改薄路由指向 PDL/CPR，registry 旧 id 标 deprecated+supersedes；一个发布周期后再评估删除。

## 备选与拒绝
- 直接改造 CDI（方案A）：拒绝——CDI 是六产物重闭环，真实需求多为轻量台账；且客户取数逻辑塞在 L4 工作流里无法被独立复用。
- 全新独立资产不抽 L3（方案C）：拒绝——台账 schema/校验是运行时无关通用能力，放 L4 会丢失复用并使 L3 分层债扩大。
- 仅升级 L3 skill 加执行器：拒绝——执行器强绑 Bangcle 端点，违背 L3 运行时无关。

## 影响
- BUILD 顺序：PDL（契约+纯校验器）→ CPR（适配器+引擎）→ CDI 接线。
- 其余 4 个 bangcle-* L3 skill 的分层债本次不处理，另记 backlog。
- 高风险资产走完整 FDE 五阶段，DESIGN 经独立 REVIEW，BLOCK 清零后方可 BUILD。
