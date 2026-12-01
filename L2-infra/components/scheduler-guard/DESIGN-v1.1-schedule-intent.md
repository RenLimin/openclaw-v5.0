# DESIGN-v1.1 — 调度意图声明与双向对账（根治「建了没接线」盲区）

> 状态：待评审 → 建设
> 日期：2026-12-01
> 范围：增强已有两组件 `config/capability-registry` + `scheduler-guard`（非新建资产目录）
> 前置：v1.0 孤儿检测（commit 016cea7）已堵「有 plist 但没登记」；本档堵另一半

---

## 1. 问题（剩余盲区）

v1.0 的孤儿检测是**单向反向扫描**：plist → manifest。它能抓住「接线了但没登记」，
却抓不住 memory-promotion-gate 的原始事故形态——**「建了没接线」：既无 plist，manifest
也没登记**。这种对象对一切扫描隐身，因为没有任何地方回答过：

> 「这个能力，到底需不需要一个定时器？」

注册表（registry）只描述「能力存在 + 入口可调用」，**没有调度意图维度**；
scheduler-guard 只盘点「已接线的脚本」。两者中间是真空：

```
 registry（能力存在）          scheduler-guard（已接线脚本）
 ─────────────────            ──────────────────────────
  回答：是什么 / 怎么调          回答：哪些脚本被 launchd 跑了
        ❌ 不回答：要不要定时            ❌ 看不见：没接线的
```

### 为什么不能靠「扫文档关键词」猜意图

原型实测（`/tmp/sig_probe.py`，扫全部组件 DESIGN/README/PRD 的 cron/定期/每日/巡检…）：
32 个资产命中信号，其中 **23 个未在 manifest**——人工核对绝大多数是**叙述性误报**
（skill 文档举例提到 cron、BDMS 需求描述「定时任务」、合同专家「每日」、`launchd` 出现在
排障 runbook…）。关键词召回的假阳性率太高，做成门禁会天天误红 → 必然被加白绕过 = 门禁死亡。

**结论：意图必须由作者在登记时显式声明，不能由系统猜。**

---

## 2. 业界最佳实践（调研三覆盖）

| 来源 | 范式 | 借鉴点 |
|---|---|---|
| **官方/产品文档**：Spacelift Drift Detection（docs.spacelift.io）、Stategraph Drift | 声明式期望态 + 定时 drift detection + 可选 reconcile | 「期望态 vs 实际态」周期性对账，漂移即阻断 |
| **社区/工程博客**：mattias.engineer Spacelift 实战、CronRadar「Scheduled Job Inventory」(cronradar.com) | 定时盘点所有 recurring job；离开 registry 的 job 标 no-longer-discovered | 以清单反查实际运行项，15min reconcile 一次 |
| **开源/技能**：Revka declarative cron（revka.ai）、dev-task-scheduler（skills.rest，launchd/cron/schtasks） | 声明式 job 打 `source=declarative`，与命令式临时 job 区分；**registry-first**，从中央注册表幂等同步到 OS scheduler 并去重 | 调度意图登记在先；OS 接线是注册表的投影 |

共同骨架 = **声明面（intent）→ 投影面（OS scheduler）→ 双向 reconcile 环**。
本设计把这个环落到本机：registry 是声明面，launchd plist 是投影面，scheduler-guard 是 reconciler。

---

## 3. 方案

### 3.1 registry 增「调度意图」字段

每个 capability 增加一个**可选枚举字段** `scheduling`：

| 取值 | 含义 | 对账期望 |
|---|---|---|
| `on_demand`（缺省） | 按需调用：CLI / skill / MCP / 被会话触发，**不需要**定时器 | 不要求 plist |
| `scheduled` | 需要 OS 级周期触发（launchd/cron） | **必须**在 scheduler-guard manifest 有 status=scheduled 条目且 plist 已加载 |
| `event` | 由 gateway 插件 / automation 事件触发（非 launchd） | 不要求 plist；由各自插件/automation 生命周期负责 |

可选补充字段 `schedule_label: ai.openclaw.xxx`（scheduled 时建议填，用于精确定位 launchd job）。

> 设计取舍：用**扁平单字段枚举**而非嵌套结构，把 85 条存量的回填成本压到最低；
> 三态覆盖本机全部真实形态（手动 / launchd / 插件事件），不留「无法归类」的第四态。

### 3.2 新增资产门禁（shift-left，真正的根治点）

参考既有 `--lifecycle --require-health`（新增资产强制 health 探针或豁免）同款机制：

- 新增 `--lifecycle --require-scheduling`：**新增资产的 registry 条目必须显式写出
  `scheduling:` 键**（哪怕值是 `on_demand`）。
- 关键：**「字段缺失」与「字段=on_demand」要能区分**。缺字段 = 作者从没回答过这个问题
  → 阻断并提示；显式 `on_demand` = 作者确认「这就是个按需能力」→ 通过。
- 存量资产不强制回填（与 health 门禁同样的 new-only 滚动策略，避免 49 条无意义 churn）；
  存量缺字段一律按 `on_demand` 对待，**非阻断**。

这一步把「要不要定时器」从「事后没人查」变成「登记当下必须拍板」，
是让 memory-promotion 事故在**提交时**就暴露、而非 4 天后被人发现的根本机制。

### 3.3 scheduler-guard 双向对账（reconcile 环）

`audit.py` 新增 `find_unwired_intents()`：

1. 读 registry.yaml，取所有 `scheduling: scheduled` 的能力（按组件目录名归一，含 skill- 前缀剥离）；
2. 对每个，在 manifest 里找 `script` 路径位于该组件目录下、且 `status: scheduled` 的条目；
3. 再经既有 `get_plist_scripts()` + `get_loaded_jobs()` 确认 plist 真实存在且已加载；
4. 任一环缺失 → 报 `intent_not_wired`（**这正是 memory-promotion 事故形态**），纳入阻断退出。

对账闭环全景：

```
                         ┌──────────────── scheduler-guard reconciler ───────────────┐
 registry scheduling:    │                                                              │
   scheduled      ───────▶ ① intent_not_wired   （声明要定时，却没 plist/没加载）★新增    │
   on_demand      ───────▶   不要求接线（无检查）                                          │
   event          ───────▶   不要求 plist（插件/automation 自理）                         │
                         │                                                              │
 plist 实际接线   ◀─────── ② unregistered_schedule（有 plist 但 manifest 没登记）v1.0 孤儿 │
 manifest 登记   ◀─────── ③ unscheduled / 不一致 / plist 未加载（v1.0 既有）             │
                         └──────────────────────────────────────────────────────────────┘
```

> 边界：`L2-infra/scripts/` 下的松散脚本（scan_errors / system_full_audit /
> scheduling_health_check）**不是 registry 能力**，继续只走 manifest 审计，
> 不参与 registry 调度意图对账（它们无能力条目，强制其在 registry 表态是错层）。

### 3.4 存量回填（证据驱动，仅回填可实测的）

只给 **manifest + launchd 双重实测已接线** 的 8 个组件能力写 `scheduling: scheduled`：

`backup` · `context-management` · `model-scheduling` · `observability` ·
`session-recovery` · `maintenance` · `scheduler-guard` · `memory-promotion-gate`

其余 49 个组件能力保持缺省（=on_demand，非阻断）；**不**凭文档猜测给任何能力
贴 `scheduled`/`event` 标签（遵循 §1 误报结论，无实测不贴标）。

---

## 4. 验收标准（先于测试定义）

| # | 标准 | 验证方式 |
|---|---|---|
| A1 | Capability 解析 `scheduling`，合法三态保留、非法/缺失归一 `on_demand`，并暴露「键是否显式出现」 | 单元测试 |
| A2 | 新增资产 registry 条目缺 `scheduling:` 键 → `--lifecycle --require-scheduling` 阻断 rc=1 并给处理指引；显式写了（任一态）→ 通过 | 单元测试（monkeypatch 新增集 + tmp 资产） |
| A3 | 某能力 `scheduling: scheduled` 但 manifest 无接线/plist 未加载 → audit 报 `intent_not_wired` 且 rc=1 | audit 单元测试（临时 plist 目录 + 构造 registry） |
| A4 | 干净态：8 个 scheduled 能力全部实测接线 → audit 无 `intent_not_wired`，JSON 含 `scheduling_reconciliation` 段 | 真实跑 audit |
| A5 | **回归历史事故**：把 memory-promotion 的 plist 临时移走/卸载，audit 必须立刻变红（intent_not_wired）；恢复后变绿 | 真实演练（不持久改动） |
| A6 | v1.0 孤儿检测、卫生检查、registry 既有全部测试不回归 | pytest 两套 |
| A7 | 回填后 registry `--validate`（entry 路径）仍全绿；资产清单重生成无「数据源不可用」降级 | 实跑 |

## 5. 不做（范围控制）

- 不做自动 reconcile（不自动 bootstrap plist）——本机红线要求调度变更人工知情；只**检测阻断**。
- 不回填 49 个 on_demand 能力的显式标签（无信息量 churn）；门禁只卡新增。
- 不给 event 态建独立的插件/automation 接线核验（另一层生命周期，本档只占语义位）。
- 不改 L1 dreaming / memory-core（ADR-202608-001 禁改）。

## 6. 变更文件清单（预期）

- `config/capability-registry/capability_registry.py`：Capability 增字段 + load 归一 + lifecycle 门禁 + CLI flag
- `config/capability-registry/registry.yaml`：8 条回填 `scheduling: scheduled` + 头部字段说明
- `config/tests/test_capability_registry.py`：A1/A2 用例
- `scheduler-guard/audit.py`：`find_unwired_intents()` + report 字段 + 阻断 + 报告渲染
- `scheduler-guard/tests/test_schedule_intent.py`：A3/A5 用例
- 本设计 + scheduler-guard `VERIFICATION-v1.1.md`
