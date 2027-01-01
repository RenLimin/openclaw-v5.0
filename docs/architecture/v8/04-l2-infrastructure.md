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
| **L1 同位横切** | tool-policy 为 **L1 组件**（归属见 03 §7），L2 仅引用不重复登记 |

> 权威清单（含 skill/脚本/文档混合 entry 与 lifecycle/health/scheduling 字段）以 `registry.yaml` 为准；本表仅做域分组导航，不作为计数源。

## 3. 三源对账补登记录（2027-01-01）

| 组件 | 补登原因 |
|---|---|
| context-guardian | 已 registry stable，架构正文漏提 |
| gateway-safety | 同上 |
| memory-promotion-gate | BUILD-RULES 门禁表提及、架构正文漏提 |
| wecom-ax-collector | C-01 只读红线的机器实现，正文漏提 |

## 4. 组件四件套清单（继承 v7.3 §3.3，REVIEW M2 补回）

> 每组件必备：ADR（设计决策）/ DESIGN 文档 / 实现代码 / 验证方式。完整清单由 registry + `gen_asset_inventory.py` 生成；下表为域级摘要。

| 域 | ADR | DESIGN | 实现 | 验证 |
|---|---|---|---|---|
| 资产/注册治理 | ADR-040 权威目录 · ADR-037 能力路由 | config/ 内 DESIGN | `L2-infra/components/config/` | asset_gate + health 探针 |
| 知识/记忆 | ADR-002/003/009/010/039 | knowledge-base/DESIGN | `L2-infra/components/knowledge-base/` | `kb_index --validate` |
| 可靠性/自守护 | ADR-032 溢出恢复 · ADR-036 会话护栏 | session-*/DESIGN | `L2-infra/components/session-*` | 隔离测试（C-16） |
| 浏览器/Web | ADR-033 Web UI 体系 | browser-automation/DESIGN | `L2-infra/components/browser-automation/` | 点击级 E2E（08 §4.6） |
| 办公/采集 | ADR-023 OCR · ADR-016 Office | office-*/DESIGN | `L2-infra/components/office-*` | 真实文件回归 |
| 凭据 | ADR-005 凭据管理 | credentials/DESIGN | `L2-infra/components/credentials/` | secret_scan（step 0） |

## 5. 配置安全保护（继承 v7.3 §3.3，REVIEW M2 补回）

- **脱敏快照**：`config.sh` 只对脱敏副本做漂移检测，不读真实密钥。
- **写保护**：共享文件（registry/shared-files 清单）必须走 `safe_commit.py`（隔离 index）+ 锁/CAS。
- **五步流程**：变更前备份 → 改脱敏副本 → diff 审阅 → 写回 → 门禁校验（详见 `docs/conventions/commit-and-config.md`）。
- **机器门**：secret_scan（step0）+ 共享文件锁（step13）。

## 6. L2 组件职责边界（继承 v7.3 §3.3，避免重复建设）

| 组件 | 管什么 | 不管什么 | 协同关系 |
|---|---|---|---|
| **model-scheduling** | 用哪个模型（路由/健康/用量/预算） | 什么时候发、发多少个 | 编排发起任务前调用它选模型 |
| **session-isolation** | 任务卡/状态/事件协议 + **任务编排子模块**（依赖排序/错峰发起/批量调度） | 并发上限/限流/嵌套深度（复用原生） | 调用原生 `sessions_spawn` 发起，并发由运行时控制 |
| **context-management** | 上下文窗口估算/分段策略 | 任务编排/并发控制 | 编排参考它的预算决定是否错峰 |

> 边界基于「原生优先」原则；任何新组件加入前先过 §1.3.2 Checklist + `docs/conventions/dev-standards.md`。

## 7. L2 演进方式（继承 v7.3 §3.3）

- 优先复用 L1 能力
- 必要时自建 wrapper，但不得绕过 L1 抽象层
- 每个组件必须有「配置 → 验证 → 监控」三件套
- 组件变更如影响 L3 接口 → 需 ADR

---

## W2 迁移对照（继承率可测）

| 源（v7.3） | 必带内容 | 验收判据 |
|---|---|---|
| §3.3 | §3.3 L2 组件清单 + 四件套表 + 技能体系表 + 配置安全保护 + 职责边界 | 抽查 04 §3 补回：四件套清单/技能体系/配置安全保护 |

## 迁移说明

- **继承**：v7.3 §3.3 全文（W2 拆入）
- **新增**：maturity 字段；manifest 生成视图；4 组件补登
- **不改**：已锁定契约与 ADR 编号
