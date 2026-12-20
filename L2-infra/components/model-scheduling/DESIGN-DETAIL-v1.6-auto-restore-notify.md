# model-scheduling v1.6 设计 — 自动再准入（enabled:false 自愈）+ 状态翻转企微通知

> **状态**：已评审（2026-12-20 owner 拍板：deepseek 充值后也自动恢复；通知目标 user:1313→实测修正为 1313）
> **前置**：v1.5 abnormal-status-auto-quarantine（结构性失败隔离 + 冷却自愈 + 人工覆盖保护，已上线）
> **提出**：Jerry（来自 2026-12-18 coding-plan-2 恢复靠人工通知的缺口复盘）
> **日期**：2026-12-20

---

## 1. 背景与根因

### 1.1 事故复盘（2026-12-18）

coding-plan 月配额耗尽后，coding-plan-2 与 longCat 恢复用量。owner 必须**人工通知** Jerry 才能更新 model-scheduling——这暴露了两个系统性缺口：

| # | 缺口 | 现象 | 根因 |
|---|---|---|---|
| 1 | **enabled:false 无再准入** | coding-plan-2 于 2026-12-10 因 `400 InvalidSubscription` 被手动 `enabled:false`；12-18 订阅已恢复，但**没有任何机制自动拨回**，只能靠 owner 人工通知 | proxy 周期性探活 `_probe_unhealthy_providers()` 第一行 `if not pconf.get("enabled", False): continue` 跳过 disabled provider；`check_quota_and_restore.py` 的 `QUOTA_CHECK_TARGETS` 硬编码只覆盖 deepseek/longCat，火山系（coding-plan/coding-plan-2）不在自动恢复范围 |
| 2 | **无主动通知** | 无论 provider 耗尽/恢复，都不会给 owner 发消息；`budget_alert.py` 是半成品（阈值检查是 TODO 桩、alert 默认 disabled、从未被调度） | 通知链路缺失；`openclaw message send --channel wecom` 通道存在但无调用方 |

### 1.2 与既有机制的关系（避免重复设计）

v1.5 已实现：结构性失败自动隔离（400/401/403/404 → structural_failure ×3 → exhausted）、冷却到期自动降级 unknown 重探、人工覆盖保护期、网络瞬断分级隔离。**这些不动**。

v1.6 只补两个增量：
1. **自动再准入**：`enabled:false` 但属于「配额/订阅类临时禁用」的 provider → 周期性探活成功 → 自动拨回 `enabled:true`。
2. **状态翻转通知**：provider 健康状态翻转（exhausted 耗尽 / 恢复 healthy / 自动再准入 / 结构性失败隔离）→ 主动推企微。

### 1.3 业界最佳实践（2026-12-20 调研）

| 来源 | 做法 | 本设计借鉴 |
|---|---|---|
| **LiteLLM 官方文档**（docs.litellm.ai/docs/router/learn/reliability） | 路由器是唯一重试循环；冷却到期 "Automatically re-enable deployments when cooldown expires"（自动再准入）；health_check_interval 主动探活 | 冷却到期自动再准入 = 我们的「enabled:false 拨回 true」；探活周期已有（900s） |
| **PiRouter 分析**（pirouter.ai/blog/failover-signals） | 自动 failover 四要素：触发集 + 重试 + 熔断 + **再准入规则**；"what brings it back" 是被大多数网关忽略的第四要素 | 明确指出再准入是完整闭环的缺项——与我们缺口 1 同构 |
| **OmniRoute issue #6842**（GitHub） | 402 → quota 事件而非 generic failure；**reset-aware re-enable**（重置时间到自动再准入） | 我们的 coding-plan 12-22 重置场景 = reset-aware；探活成功即再准入，无需等重置时间戳 |
| **hermes-agent issue #119533**（GitHub） | 单 entry exhausted 不恢复 → 所有 turn 死（`No LLM provider configured`）直到重启 | 教训：exhausted 必须自愈，否则单点耗尽拖垮全链——强化自动再准入必要性 |

### 1.4 设计目标

- **自动再准入**：`enabled:false` + 标记 `auto_restore: true` 的 provider，周期探活成功 → 自动 `enabled:true`，无需人工；
- **意图可区分**：`enabled:false` 的原因分两类——`auto_restore: true`（配额/订阅类，自动恢复）vs `auto_restore: false`（owner 有意长期停用，如 deepseek 余额待充值，不自动动）；
- **主动通知**：健康状态翻转 → 企微推送给 owner（按系统既定通道 `openclaw message send --channel wecom --target user:1313`）；
- **不重复造轮子**：复用 v1.5 探活路径（`_probe_unhealthy_providers` 的最小 chat 请求），只放开 enabled 过滤 + 写回 providers.yaml。

---

## 2. 设计

### 2.1 providers.yaml 新增字段

```yaml
providers:
  coding-plan-2:
    enabled: false        # 手动/自动禁用
    auto_restore: true    # 新增：配额/订阅类临时禁用 → 探活成功自动拨回 true
    # 原 2026-12-10 注释保留，追加禁用原因分类
```

- `auto_restore` 缺省值：**true**（默认视为临时禁用可自动恢复；存量 `enabled:false` 的 provider 未声明时按 true 处理，避免遗留死provider）；
- **owner 2026-12-20 拍板：所有 provider 一律 `auto_restore: true`**，包括 deepseek——充值后探活成功即自动拨回 `enabled:true`，不再需要人工通知。`auto_restore: false` 仅作为**保留的逃生舱**（未来确有长期停用需求时才用），当前配置里不出现；
- 语义：`auto_restore` 只作用于 `enabled:false` 的 provider；`enabled:true` 的 provider 此字段无意义（忽略）。

### 2.2 自动再准入流程

```
周期性探活（每 900s，复用 _probe_unhealthy_providers）
    │
    ├── provider.enabled == false
    │     └── auto_restore == true（缺省 true）
    │           ├── 发最小 chat 请求（复用 _probe_provider_chat）
    │           │     ├── 200 → 拨回 enabled:true + usage.json health=healthy
    │           │     │        → 通知「provider 自动恢复」
    │           │     └── 失败 → 保持 disabled，等下周期（不重复通知）
    │           └── auto_restore == false → 跳过（owner 有意停用，永不自动动）
    │
    └── provider.enabled == true（既有逻辑不变）
          └── 非 healthy → 探活 → 恢复 healthy → 通知（新增）
```

**关键实现点**：
1. `_probe_unhealthy_providers()` 的 `if not pconf.get("enabled", False): continue` 改为：
   ```python
   enabled = pconf.get("enabled", False)
   if not enabled and not pconf.get("auto_restore", True):
       continue  # owner 有意停用，永不自动拨回
   if not enabled and pconf.get("auto_restore", True):
       # 进入探活；成功 → 写回 providers.yaml enabled:true + 通知
       pass
   ```
2. 写回 `providers.yaml` 必须**只改该 provider 的 enabled 行**（避免 yaml.dump 全量重写丢注释）——用逐行文本替换或精准 yaml round-trip；写后 config_watcher 热更新 ≤10s；
3. 探活成功判定复用 v1.5 的 `_probe_provider_chat`（最小 chat 请求，max_tokens=5，**不用 /models**——2026-10-12 教训：/models 200 不代表配额可用）；
4. **通知去重**：同一 provider 同一状态翻转（exhausted→healthy / disabled→enabled）只通知一次，避免每 900s 重复轰炸；用 quota_state.json 的 sig 去重机制（已存在：`_load_prev_sig` / `_save_sig`）扩展到通知场景。

### 2.3 状态翻转通知（新增 notify.py 或内化到探活）

**触发点**（4 类事件）：

| 事件 | 触发位置 | 消息示例 |
|---|---|---|
| provider 耗尽 | proxy 运行时反馈 `_mark_exhausted` / `_mark_structural_failure` | ⚠ coding-plan 月配额耗尽（AccountQuotaExceeded），已隔离；预计 12-22 恢复 |
| provider 恢复 healthy | 周期性探活成功 | ✓ coding-plan-2 订阅已恢复，自动拨回 enabled:true |
| enabled:false 自动再准入 | 2.2 流程成功 | ✓ coding-plan-2 自动再准入成功（探活 200） |
| 全链不可用 | startup_probe healthy_count==0 | ✗ 全部 provider 不可用！检查网络/配额 |

**发送通道**（系统既定通道，与 daily-summary-delivery.py 一致）：
```python
openclaw message send --channel wecom --target 1313 --message "<text>"
```
- **目标实测修正（2026-12-20）**：budget_alert.py 旧默认 `user:1313` 实测报 `93006 invalid chatid`；实际可用的是纯数字 `--target 1313`（owner 既有会话，`conversations_list` label `wecom:g-1313`，2026-12-20 实测 messageId 发送成功）。`user:`/`channel:` 前缀形式均不可用；
- 失败不阻塞主流程（subprocess 调用，returncode 非 0 只记日志）；
- 通知频率限制：同一事件 24h 内最多 1 条（quota_state.json 记 last_notify_at + event_key）。

**落点选择**：新建 `scripts/notify.py`（独立小模块，供 proxy.py 与 check_quota_and_restore.py 复用），比内化到 proxy 更可测试、不污染热更新路径。

### 2.4 check_quota_and_restore.py 扩展

现状：`QUOTA_CHECK_TARGETS` 硬编码 `[deepseek, longCat]`。改为**从 providers.yaml 动态读取**：
- 目标 = `auto_restore: true` 且 `enabled: false` 的 provider（配额/订阅类临时禁用）；
- 覆盖火山系（coding-plan/coding-plan-2）+ deepseek + longCat 的 auto_restore 成员；
- 深拷贝保留 deepseek 现状（`auto_restore: false` → 不自动恢复，仍走 owner 手动）——与 2.1 语义一致，**不改动 deepseek 的行为**；
- 恢复流程复用现有 `update_usage_health` + `restore_in_routing`，新增 `update_providers_enabled`（写回 enabled:true）。

**与 proxy 周期性探活的分工**：
- proxy 探活（900s）：实时性高，覆盖 enabled:false 再准入 + 非 healthy 恢复；
- check_quota_and_restore（6h）：低频兜底，恢复 fallback chain 位置（routing.yaml 的 deepseek/longCat 链位）+ 双保险；
- 两者都触发通知，但**通知去重**由 quota_state.json 事件 sig 保证，不会重复发。

### 2.5 配置设计

```yaml
# config.yaml 新增（v1.6）
auto_restore:
  enabled: true                    # 总开关；关闭则退回「人工通知」模式
  probe_interval_seconds: 900      # 复用 auto_quarantine.probe_interval_seconds
  writeback: true                  # 探活成功是否写回 providers.yaml enabled:true

notify:
  enabled: true                    # 状态翻转通知总开关
  channel: "wecom"                 # 系统既定通道
  target: "user:1313"              # owner
  dedup_ttl_seconds: 86400         # 同一事件 24h 内最多 1 条
  dry_run: false                   # true = 只打日志不发（测试用）
```

---

## 3. 验收标准

| # | 场景 | 预期 |
|---|---|---|
| 1 | coding-plan-2 `enabled:false` + `auto_restore:true`（缺省）探活 200 | 自动拨回 enabled:true，usage.json healthy，收到企微「自动恢复」通知 |
| 2 | deepseek `enabled:false`（auto_restore 缺省 true）探活 200 | 自动拨回 enabled:true，收到「自动恢复」通知（owner 2026-12-20 拍板：充值后也自动恢复） |
| 3 | coding-plan 月配额耗尽（AccountQuotaExceeded） | 收到企微「耗尽」通知，provider 隔离，路由跳过 |
| 4 | coding-plan 12-22 重置后探活 200 | 自动恢复 healthy（现有 v1.5 逻辑），收到「恢复」通知 |
| 5 | 探活失败（仍不可用） | 保持 disabled/exhausted，**不重复通知**（同事件 24h 去重） |
| 6 | 全链不可用（healthy_count==0） | 收到「全链不可用」通知一次 |
| 7 | `notify.enabled:false` | 状态翻转照常处理，但不发任何消息 |
| 8 | `auto_restore.enabled:false` | 退回人工模式：disabled 永不自动拨回，无通知 |
| 9 | 通知发送失败（openclaw CLI 非 0） | 记日志 WARNING，不影响探活/再准入主流程 |
| 10 | check_quota_and_restore 恢复 routing.yaml fallback chain | 与 proxy 再准入一致，无重复通知（sig 去重） |

## 4. 测试计划

- **单元测试**：`auto_restore` 缺省值语义（true/false 分支）；`_probe_unhealthy_providers` 的 enabled+auto_restore 过滤矩阵；
- **单元测试**：providers.yaml 精准写回（只改 enabled 行，注释不丢）；
- **单元测试**：通知去重（同事件 24h 内第二次触发不重复发；不同事件各自计数）；
- **单元测试**：`notify.py` 发送失败不抛异常（subprocess 非 0 → WARNING）；
- **集成测试**：mock provider 返回 200 → 断言 providers.yaml enabled 变 true + usage.json healthy + notify 被调用；
- **集成测试**：deepseek `enabled:false`（auto_restore 缺省 true）+ 200 → 断言 enabled 变 true、收到通知；
- **实测验证**：按验收标准 1–10 手工演练，结果记录到 VERIFICATION-v1.6。

## 5. 风险与回滚

| 风险 | 缓解 |
|---|---|
| 探活误判（chat 200 但真实请求 429） | 复用 v1.5 最小 chat 探活（max_tokens=5）+ 运行时反馈兜底：若再准入后真实请求失败，`_mark_exhausted` 会重新隔离并触发「耗尽」通知 |
| providers.yaml 写回丢注释/格式 | 精准行级替换（正则锚定 `^  <provider>:` 块的 enabled 行），不做 yaml.dump 全量重写；写前备份 + 写后校验 enabled 值 |
| 通知轰炸 | 24h 去重（quota_state.json event_key + last_notify_at） |
| deepseek 被误自动拨回 | owner 2026-12-20 已拍板：deepseek 充值后**就是要**自动恢复，此风险即预期行为；`auto_restore: false` 作为逃生舱保留 |
| config_watcher 热更新竞争 | 写回前读最新 providers.yaml（watcher.get），写后等待 ≤10s 再校验，与 shared_file_lock 语义一致（providers.yaml 不在 shared-files.yaml，组件私有） |

- **回滚**：`auto_restore.enabled: false` + `notify.enabled: false` 即完全退回人工模式（热更新，无需重启）；
- **兼容**：不改变 v1.1–v1.5 行为；`auto_restore` 字段新增，缺省 true 不破坏存量；deepseek 显式补 `auto_restore: false` 保持现状。

## 6. 文档与版本

- 本设计评审通过后实施；代码改动集中在：
  - `scripts/proxy.py`（`_probe_unhealthy_providers` 放开 enabled 过滤 + 再准入写回 + 触发通知）
  - `scripts/notify.py`（新增，企微通知模块）
  - `scripts/check_quota_and_restore.py`（QUOTA_CHECK_TARGETS 动态化 + 写回 enabled）
  - `config/providers.yaml`（所有 provider 补 `auto_restore: true`；deepseek 由 owner 拍板纳入自动恢复）
  - `config/config.yaml`（auto_restore + notify 配置）
- 同步更新 CHANGELOG.md、KNOWN-ISSUES.md（登记 2026-12-18 人工通知缺口）；
- 验证结果落 VERIFICATION-v1.6.md；
- 调度闭环：check_quota_and_restore 已由 `ai.openclaw.quota-restore`（6h）调度，本次不改调度，只改脚本逻辑；新脚本 notify.py 不独立调度（内化到探活/恢复路径调用）。
