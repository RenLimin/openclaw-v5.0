# 04 · L2 基础设施层（v8.0）

> **定位**：继承 v7.3 §3.3（含 2026-09-07 / 09-11 补全段）。
> **继承来源**：`docs/architecture/00-system-architecture.md §3.3`（内容拆分继承，非重写）
> **迁移状态**：W1 骨架 + 三源对账补登（2027-01-01）；W2 拆入 v7.3 全文
> **计数口径**：组件清单以 registry + 磁盘对账为准（见 `research/07`），本篇不固化总数。

---

## 1. 层契约

- 只依赖 L1 抽象契约，**不绑定具体运行时**（ADR-012）；L2 组件之间可相互依赖（L1 横切组件仅依赖 L1）。
- 组件编码 `INFRA-<DOMAIN>-<NNN>`；目录 `L2-infra/components/<name>`。
- 每个组件：健康探针 + 调度声明（如需要）+ registry 生命周期 + 四同步；**v8.0 起新增 `maturity` 字段（L0–L4，见 08 §4.5）**。
- manifest 生成视图：`capability_registry.py --emit-manifest`。

## 2. 组件全景（按域，registry/磁盘对账 2027-01-01）

> 粗体 = 本轮三源对账**补登**（已在 registry、v7.3 正文漏提，见 `research/07` §C）。

| 域 | 组件 |
|---|---|
| **资产/注册治理** | config（registry/safe_commit/asset_gate）· capability-router · system-governor · maintenance · workspace-temp-cleanup |
| **知识/记忆** | knowledge-base · ai-knowledge-base · memory-embedding · **memory-promotion-gate** |
| **可靠性/自守护** | backup · observability · logs · persistence · sandbox · delivery-quality · **context-guardian** · context-management · session-boundary-guard · session-isolation · session-recovery · **gateway-safety** |
| **调度** | scheduler-guard |
| **浏览器/Web** | browser-automation（stable v1.1）· web-common |
| **办公/采集** | office-generation · ocr-digitalization · **wecom-ax-collector**（企微 AX **只读**采集，宪法 C-01 机器实现） |
| **凭据** | credentials |
| **模型** | model-scheduling |
| **L1 同位横切** | tool-policy（亦在 L1_runtime/components） |

> 权威清单（含 skill/脚本/文档混合 entry 与 lifecycle/health/scheduling 字段）以 `registry.yaml` 为准；本表仅做域分组导航，不作为计数源。

## 3. 三源对账补登记录（2027-01-01）

| 组件 | 补登原因 |
|---|---|
| context-guardian | 已 registry stable，架构正文漏提 |
| gateway-safety | 同上 |
| memory-promotion-gate | BUILD-RULES 门禁表提及、架构正文漏提 |
| wecom-ax-collector | C-01 只读红线的机器实现，正文漏提 |

---

## 迁移说明

- **继承**：v7.3 §3.3 全文（W2 拆入）
- **新增**：maturity 字段；manifest 生成视图；4 组件补登
- **不改**：已锁定契约与 ADR 编号
