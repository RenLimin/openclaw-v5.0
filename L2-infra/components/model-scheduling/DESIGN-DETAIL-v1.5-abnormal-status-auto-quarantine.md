# model-scheduling v1.5 设计 — 智能故障隔离与自愈（auto-quarantine + resilient-network）

> 状态：**设计中（待 owner 评审，2026-12-10 23:03 已并入事故二）** ｜ 事故编号：2026-12-10（事故一：全链瘫痪 4h；事故二：DNS 瞬断误隔离 + 人工纠正被覆盖）
> 日期：2026-12-10
> 提出：Jerry（根因来自 2026-12-10 两起事故）
> 前置：v1.1 throttle、v1.2 session_spread、v1.3 concurrency_cap、v1.4（本组件既有设计）

---

## 1. 背景与根因

### 1.1 事故链路（2026-12-10 实测）

| Provider | 返回 | 现有分类 | 现有处理 | 结果 |
|---|---|---|---|---|
| coding-plan-2 | `400 InvalidSubscription`（订阅过期） | 不属于 429/402/5xx | **不标记** exhausted | 每次请求都撞死 provider → 全链循环失败 |
| longCat | `402 too_many_requests` | 余额不足 → exhausted | 标记并跳过 | ✅ 正常隔离 |
| deepseek | `402` | 余额不足 → exhausted | 标记并跳过 | ✅ 正常隔离 |
| coding-plan | （key 有效，直连 200） | — | 被过期的 exhausted 误标 | ❌ 被错误隔离（07:45 UTC 标记，TTL 1h 已过但无请求触发自愈） |

**核心缺陷**：
1. **`400/401/403/404` 等"结构性失败"不在故障分类里** → proxy 无法自动识别订阅失效/密钥失效类错误 → 永不隔离、永不降级，每次请求都在死 provider 上撞一次（日志里 16:43 仍循环）。
2. **exhausted TTL 自愈是惰性的**——只在"有请求路过该 provider 时"才检查 TTL 并刷新；当死 provider 截走全部请求、活 provider 无请求时，活 provider 的过期误标永远不会被清除（本次 coding-plan 就是这样）。

### 1.3 事故二：DNS 瞬断被重罚 + 人工纠正不被尊重（2026-12-10 20:33 实测）

- **现象**：19:33、20:33 本机 DNS 两次瞬断（`ClientConnectorDNSError ark... not known`），proxy 按现有"连续 3 次网络失败 → unreachable 1h"规则，把**唯一活的 coding-plan 锁死 1 小时**；而此刻 coding-plan-2/longCat/deepseek 全挂 → 全链 503 `No available model`。
- **雪上加霜**：17:13 人工写入的 `coding-plan=healthy`，在 20:33 被 proxy 运行时反馈**无条件覆盖**成 unreachable——人工纠正没有任何保护期。
- 实测 DNS 恢复后直连 `/models` 200、chat 200（137ms / 5.5s），纯属本机瞬时抖动，却造成约 4 分钟全链不可用（直到 20:37 人工再次改回）。

**新增核心缺陷**：
3. **网络瞬断惩罚过重**：DNS/TCP 类瞬时故障与"服务端持续不可达"被同等对待，连续 3 次（可能仅跨几秒）就锁 1h；瞬时抖动应先快速复测确认，而不是直接长隔离。
4. **人工纠正无保护**：自动健康标记可立即覆盖人工写入的 healthy，运维止血动作活不过下一次失败/探活。

### 1.2 设计目标

- **自动隔离**：任何"结构性失败"（400/401/403/404/订阅失效）连续 N 次 → 自动标记 exhausted 冷却，不再每次撞；
- **自动恢复**：exhausted 冷却到期后自动降级 unknown 重新试探（现有 TTL 机制保留）；
- **自动纠错**：过期误标不应阻塞可用 provider——冷却到期后必须真的"试一次"而不是等请求路过；
- **网络韧性（事故二）**：DNS/TCP 瞬时故障先短延迟复测，确认持续故障才隔离，且隔离时长分级（瞬断短冷却、持续不可达长冷却）；
- **人工覆盖（事故二）**：owner 手动纠正（usage.json healthy / providers.yaml enabled）优先级高于自动标记，并享有保护期，不被自动反馈立即覆盖。

---

## 2. 设计

### 2.1 错误分类扩展（核心改动）

```
HTTP 响应 → 分类：
  200                    → healthy
  402 / 403(配额)        → exhausted（余额/配额耗尽，重试无意义）   [现有]
  429                    → rate-limited（突发限流，短暂退让）       [现有]
  5xx / 网络错误          → unreachable（临时不可达，TTL 自愈）      [现有]
  ---------------------------------------------------------------
  400/401/403/404        → structural-failure（订阅/密钥/权限失效） [新增]
```

**判定规则**：
- `400`：响应体含 `InvalidSubscription` / `subscription` / `expired` / `invalid_api_key` / `auth` → **structural-failure**；否则（普通参数错误）不隔离（可能是单请求问题，不归因 provider）；
- `401`：一律 structural-failure（密钥失效）；
- `403`：含 `quota` / `permission` / `forbidden` → structural-failure；否则按 429 处理（突发限流）；
- `404`：含 `model not found` / `invalid model` → structural-failure（模型下线/不存在，持续 404 意味着该模型不可用）。

### 2.2 自动隔离状态机（新增）

```
structural-failure 连续 3 次（同 provider，滑动窗口 5 分钟内）
        │
        ▼
标记 exhausted（detail 注明 400 InvalidSubscription）
        │
        ▼
冷却 TTL（默认 3600s，可配置）到期
        │
        ▼
状态降级 unknown → 下一次请求到达时真正发一次试探请求
        │
        ├── 成功 → healthy（恢复）
        └── 仍 structural-failure → 重新标记 exhausted（冷却重置）
```

**与现有 TTL 的区别**：现有 exhausted 自愈"等请求路过"；新增逻辑在**冷却到期后主动置为 unknown 并把该 provider 放回候选集**，确保活 provider 不再被饿死。

### 2.3 主动健康校验（修复"饿死"问题）

新增轻量探活任务（内化在 proxy，复用 startup_probe 的代码路径）：
- 每 15 分钟一次，只探测**当前非 healthy** 的 provider（exhausted 且 TTL 到期 / unknown / degraded）；
- 用最小 chat 请求（`max_tokens=5`）而非 `/models`（避免 402 误判——2026-10-12 已知教训）；
- 成功 → healthy 并刷新 last_checked；失败 → 保持/重新标记 exhausted。

### 2.4 网络瞬断分级隔离（事故二，新增）

现有逻辑：连续 3 次网络失败（`ClientConnectorDNSError`/502/504）→ 直接 unreachable 1h。问题见事故二。改为**两阶段确认**：

```
第 1~2 次网络失败
   → 不计入隔离，仅在 30s 内对该 provider 做 1 次快速复测（轻量 /models，超时 5s）
        ├── 复测成功 → 判定瞬断，清零失败计数，不改变健康状态
        └── 复测失败 → 进入第 3 次计数
第 3 次（已复测确认）网络失败
   → 标记 unreachable，但冷却分级：
        · DNS 解析失败 / TCP 拒绝（疑似本机/网络侧）→ 短冷却 300s
        · 502/504（服务端侧）→ 长冷却 1800s
        · 连续 2 个冷却周期仍失败 → 升级到 3600s
```

- 区分故障来源（DNS/TCP = 链路侧，502/504 = 服务端侧），避免本机瞬断重罚活 provider；
- 关键：**任何情况下不因网络类失败把"唯一可用 provider"锁到全链 503**——若隔离后候选链为空，最后一个 provider 保持"带病可试"（degraded，排链尾但不剔除），沿用现有空链放宽思路。

### 2.5 人工覆盖保护期（事故二，新增）

- `providers.yaml` `enabled: false` > 一切自动标记（现有逻辑已支持：build_fallback_chain 先查 enabled）；
- usage.json 支持人工标记来源：写入 `health.manual: true` + `manual_until` 时间戳。**保护期内自动反馈/探活只能降级该 provider（healthy→degraded），不能直接改 unreachable/exhausted**；必须连续超过阈值且保护期结束才允许自动改写；
- 人工纠正脚本（或直接编辑）后，建议给 coding-plan 这类唯一活 provider 设默认保护期（如 30 分钟）；
- 保护期内若真实请求持续失败，记 WARNING 日志并在保护期结束后补一次确认探活，再决定状态——既尊重人工止血，又不掩盖真故障。

---

## 3. 配置设计

```yaml
# config.yaml 新增
auto_quarantine:
  enabled: true
  structural_failure_threshold: 3        # 连续 N 次结构性失败 → 隔离
  window_seconds: 300                    # 滑动窗口
  cooldown_seconds: 3600                 # 结构性失败隔离冷却时长
  probe_interval_seconds: 900            # 主动探活周期（仅探测非 healthy）
  probe_max_tokens: 5                    # 探活最小请求
  structural_error_codes: [400, 401, 403, 404]
  # 400/403 需要 body 关键词判定，见 2.1；401/404 直接隔离

# 事故二：网络瞬断韧性
network_resilience:
  enabled: true
  rapid_retry_seconds: 30                # 前 2 次网络失败后，30s 内快速复测
  rapid_retry_timeout_seconds: 5
  network_fail_threshold: 3              # 复测确认后第 3 次才隔离
  cooldown_dns_seconds: 300              # DNS/TCP（链路侧）短冷却
  cooldown_upstream_seconds: 1800        # 502/504（服务端侧）冷却
  cooldown_escalate_seconds: 3600        # 连续 2 周期失败升级
  never_isolate_last_provider: true      # 唯一可用 provider 不因网络故障被剔空（degraded 带病保留）

# 事故二：人工纠正保护期
manual_override:
  enabled: true
  default_protection_seconds: 1800       # 人工 healthy 的默认保护期
  allow_downgrade_to_degraded: true      # 保护期内最多降到 degraded，不直接 unreachable/exhausted
  confirm_after_protection: true         # 保护期结束补一次确认探活再定状态
```

## 4. 验收标准

| # | 场景 | 预期 |
|---|---|---|
| 1 | coding-plan-2 返回 400 InvalidSubscription 连续 3 次 | 5 分钟内自动标记 exhausted，链中跳过，不再每请求撞一次 |
| 2 | 冷却到期后 coding-plan-2 仍 400 | 自动探活失败 → 重新标记 exhausted，冷却重置 |
| 3 | coding-plan 被误标 exhausted（直连 200） | 冷却到期后探活成功 → 自动恢复 healthy |
| 4 | 普通 400（参数错误） | 不隔离（不归因 provider） |
| 5 | providers.yaml enabled:false | 隔离优先级最高，自动标记不覆盖 |
| 6 | 全部 provider 非 healthy | 保持现有行为（带病上线，路由层跳过，返 503/429） |
| 7 | DNS 瞬断 2 次后恢复（事故二） | 30s 复测成功 → 清零计数，**不隔离**，coding-plan 仍 healthy |
| 8 | DNS 持续失败（复测也失败） | 第 3 次才隔离，且先短冷却 300s（非直接 1h） |
| 9 | coding-plan 是唯一可用 provider 时网络故障 | 降级 degraded 排链尾但**不剔除**，不出现全链 503 |
| 10 | 人工写 healthy 后 30min 内出现网络失败 | 保护期内最多降 degraded，不被自动改 unreachable；日志 WARNING |
| 11 | 保护期结束且持续失败 | 补一次确认探活，失败才正式隔离 |

## 5. 测试计划

- **单元测试**：错误分类函数（400/401/403/404/429/5xx 各分支，含 body 关键词判定）；
- **单元测试**：状态机转移（healthy → structural ×3 → exhausted → 冷却到期 → unknown → 试探成功 → healthy / 失败 → exhausted）；
- **单元测试（事故二）**：网络失败分级——DNS×2 后复测成功不清隔离；DNS×3 复测失败走 300s 短冷却；502/504 走 1800s；连续 2 周期升级 3600s；唯一 provider 不被剔空；
- **单元测试（事故二）**：人工保护期——manual healthy 在保护期内网络失败只降 degraded；保护期结束 + 确认探活失败才隔离；
- **集成测试**：mock provider 返回 400，断言连续 3 次后链中剔除、日志记录；mock DNS 瞬断恢复，断言不误隔离；
- **回归测试**：现有 v1.1–v1.3 全量测试套件通过（tests/ 目录）；
- **实测验证**：按验收标准 1–6 手工演练，结果记录到 VERIFICATION-v1.5。

## 6. 风险与回滚

- 风险：body 关键词误判（如 400 普通错误被当订阅失效）→ 阈值 3 次 + 窗口内连续才隔离，且冷却到期自动试探，误隔离影响有限；
- 回滚：`config.yaml` `auto_quarantine.enabled: false` 即完全旁路（热更新，无需重启）；
- 兼容：不改变现有 429/402 分类行为；400/401/403/404 走新增 structural-failure；网络失败（DNS/TCP/502/504）改走两阶段确认+分级冷却，故障计数语义保持兼容。
- 事故二额外风险：快速复测增加少量请求（仅在网络失败时触发，成功即止，正常时零开销）；`never_isolate_last_provider` 可能让真挂的最后 provider 被反复尝试——但排链尾 + degraded，且优于全链 503。

## 7. 文档与版本

- 本设计评审通过后实施；代码改动集中在 `scripts/proxy.py`（错误分类 + 状态机 + 探活）；
- 同步更新 CHANGELOG.md、KNOWN-ISSUES.md（登记 2026-12-10 事故）；
- 验证结果落 VERIFICATION-v1.5.md。
