# model-scheduling v1.3 per-provider 并发上限与溢出 — 验证记录

> 版本：v1.3 ｜ 日期：2026-12-08 ｜ 状态：已实施并通过验证
> 设计：`DESIGN-DETAIL-v1.3-concurrency-cap.md`（owner 已拍板：粒度=provider；全满=有界排队20s再429）
> 业务：商用模型有主次；主账号优先吃流量，每账号在途达阈值（默认 **3**）后溢出到次账号

---

## 1. 验证摘要

| 项 | 结果 |
|---|---|
| 单元/回归测试 | **116 passed**（v1.2 时 102 + 新增 14：13 cap 单测 + 1 真 HTTP E2E） |
| C8 真实 HTTP 端到端 | **通过**：cap=1，3 并发 → 上游命中 a:1/b:1/c:1（零超卖） |
| 反证测试 | **通过**：cap 关闭 → a:3/b:0/c:0（证明分散确由 cap 产生，非侥幸） |
| condvar 唤醒压测 | **通过**：12 等待者错峰排队全被服务，无丢唤醒/误超时 |
| v1.1 全局闸门 / v1.2 spread | 不受影响（三层组合，既有套件全绿） |
| 热更新 | `concurrency_cap` 开关/default/wait 每请求刷新；per-provider cap 实时读 |
| 部署 | launchd 重启成功（PID 88795），真实流量已走新逻辑（日志「可用段长 6」） |

---

## 2. 实现机制

### 2.1 三层协作（cap 在 spread 之前做硬约束）

```
v1.1 全局闸门 max_concurrent_chat=16（整机过载保护，不变）
  └ v1.3 _apply_capacity_cap：held>=cap 的 provider 整体移链尾（主优先 + 溢出）
      └ v1.2 _spread_chain：仅在「仍有空位」段内做 sticky-hash + least-busy
          └ 路由循环：try_acquire_provider 非阻塞抢槽，满则 continue 溢出
              └ 全满：acquire_provider 在最高优先级账号上有界等待 20s，超时 → 429+Retry-After
```

### 2.2 硬保证：独立 per-provider cap 计数 + condvar

- 只在选路时读 inflight 会超卖（多请求同毫秒读到相同 held）。故引入**独立 cap 槽计数**
  `_cap_held[provider]` + `try_acquire_provider()`，在锁内原子 `held < cap → held+1`；
- 阻塞等待 `acquire_provider()` 用标准条件变量口径：**「检查空位 + 注册 future」在同一把锁内原子完成**，
  杜绝 release 插空导致的丢唤醒；一次 release 只唤醒队首一个等待者（无惊群）；
- cap 热更新改小不抢在途请求（自然收敛），新获取立即按新容量（C5）。

### 2.3 手动路由同口径

显式指定具体模型时也过 cap：账号已满则不超卖，转自动路由溢出，避免「手动指定绕过上限」。

---

## 3. 验收标准对照（设计第 6 节）

| # | 标准 | 验证 | 结果 |
|---|---|---|---|
| C1 | 主 held>=cap → 链首变次 | `test_inflight_equals_cap_moves_to_tail` / `test_multiple_providers_full` | ✅ |
| C2 | held<cap 顺序不变（主仍在前） | `test_inflight_below_cap_keeps_order` | ✅ |
| C3 | N 协程冲入，同 provider 在途 ≤ cap | `test_concurrent_never_exceeds_cap`（10 协程/cap3） | ✅ |
| C4 | 全满有界等待，超时→429+Retry-After | `test_bounded_wait_timeout`/`..._wakes_on_release` + proxy 分支 | ✅ |
| C5 | cap 3→1 不杀在途，新请求立即生效 | `test_cap_hot_decrease_no_preemption` | ✅ |
| C6 | enabled=false 等同 v1.2 | `test_disabled_no_change` / `test_disabled_always_acquires` | ✅ |
| C7 | 不破坏 fallback / 与 spread 组合 | `test_spread_within_available_providers` + 既有套件 | ✅ |
| C8 | 真 HTTP 端到端 cap=1→1/1/1 | `test_concurrency_cap_e2e.py`（真 socket，非 TestClient） | ✅ |
| 附加 | condvar 无丢唤醒 | `test_many_waiters_all_served_no_lost_wakeup`（12 等待者） | ✅ |
| C9 | 资产入册 + scheduler-guard + 清单 | 见提交前检查 | ✅ |

---

## 4. 配置

- `config/providers.yaml`：coding-plan / coding-plan-2 / longCat 各 `rate_limit.max_concurrent: 3`；
- `config/routing.yaml`：
  ```yaml
  concurrency_cap:
    enabled: true
    default_cap: 3
    on_full: spillover
    all_full_wait_seconds: 20
  ```
- 粒度 = provider/API key（同 key 下模型共享 cap）；deepseek 已 disabled，不参与。

---

## 5. 回退

`concurrency_cap.enabled: false` 热旁路（每请求刷新，无需重启）→ 立即回到 v1.2；
cap 槽代码保留但不被调用，零副作用。

---

## 6. 观察项

- 当前 healthy 仅 coding-plan / coding-plan-2（longCat、deepseek exhausted），
  即总并发容量 = 2×3 = 6，第 7 个并发进入有界等待；两账号充值/TTL 自愈后容量自动回升。
- cap=3 是基于观察的默认值；若后续拿到厂商准确并发额度，逐账号改 `max_concurrent` 即可，热更新生效。
