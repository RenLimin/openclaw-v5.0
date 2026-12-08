# model-scheduling v1.3 设计 — 主次模型 per-provider 并发上限与溢出

> 状态：**已实施（owner 已拍板两点：粒度=provider；全满=有界排队20s再429）** ｜ 验证见 VERIFICATION-v1.4
> 日期：2026-12-08
> 提出：Rex —— 商用大模型有主次之分；主模型最多扛 **3 个并发**，吃满后溢出到次模型
> 前置：v1.1（throttle 全局闸门）、v1.2（session_spread 粘性分散）已上线

---

## 1. 业务目标

- 商用模型/账号**有主次**：主 provider（资源好、优先级高）应优先吃流量；
- 但每个账号有**真实并发上限**（观察值约 2~3），超过即触发并发限流（429 RequestBurstTooFast）；
- 期望行为：**主 provider 在途请求达到阈值（默认 3）后，新请求自动溢出到次 provider**，而不是继续撞主 provider；
- 全闲时仍优先用主模型（不浪费好资源），这与 v1.2「无脑 hash 摊平」需要明确的组合优先级。

## 2. 与 v1.1 / v1.2 的关系（核心：谁先谁后）

三层各管一件事，**v1.3 在 v1.2 之前做硬约束**：

```
请求进入
  │
  ├─[v1.1] 全局闸门 max_concurrent_chat=16 + 平滑/抖动 + 突发退让（不变）
  │
  ├─[v1.3] ① cap 硬约束：过滤/降级「在途已达 cap」的 provider（新增）
  │
  ├─[v1.2] ② 在「仍有空位」的 provider 集合内做 sticky-hash + least-busy（已有，作用域收窄）
  │
  └─[路由循环] ③ try-acquire per-provider 信号量（硬保证，防竞态超卖）→ 转发
```

**组合语义（举例，cap=3）**：

| 时刻 | 在途分布 | 新请求落点 |
|---|---|---|
| 0~2 并发 | 主(coding-plan-2) 0~2 | 主（集合里只有主靠前，sticky/least-busy 都选主） |
| 第 3 并发 | 主=3 已满 | 溢出到次(coding-plan) → 次=1 |
| 第 6 并发 | 主=3、次=3 | 溢出到再次(longCat) |
| 主释放一个 | 主=2 | 新请求回到主（空位集合重新包含主） |

即：**cap 决定「哪些 provider 还能接」，v1.2 决定「在能接的里面这个会话粘谁」**。主次优先保留，又不会超账号并发。

## 3. 配置设计

### 3.1 cap 放在 providers.yaml（因为并发上限是「账号/API key」属性）

```yaml
providers:
  coding-plan-2:
    # ...既有字段...
    rate_limit:
      requests_per_minute: 60
      tokens_per_minute: 100000
      max_concurrent: 3        # 新增：该账号在途 chat 并发硬上限；不写则用 default
  coding-plan:
    rate_limit:
      max_concurrent: 3
  longCat:
    rate_limit:
      max_concurrent: 3
```

### 3.2 总开关与默认值放 routing.yaml（热更新旁路）

```yaml
# ── v1.3 主次模型并发上限与溢出 ──
concurrency_cap:
  enabled: true
  default_cap: 3            # provider 未单独配置时的默认阈值（Rex 指定 3）
  on_full: spillover        # spillover=溢出到下一可用 provider（默认）
  all_full_wait_seconds: 20 # 所有 provider 都满时：在最闲 provider 上 bounded 排队的最长等待
```

`enabled: false` → 完全旁路，回到 v1.2 行为。

## 4. 选路算法（改动点）

### 4.1 链重排新增「cap 降级」步骤

在现有 `_spread_chain` **之前**新增 `_apply_capacity_cap(chain, gate)`：

1. 按 provider 分组，读取 `gate.inflight_for(provider)` 与该 provider 的 cap；
2. `inflight >= cap` 的 provider 名下所有模型**整体移到链尾**（保持组内优先级顺序）；
3. 链首段 = 仍有空位的 provider（保持原 priority 顺序）→ 交给 v1.2 `_spread_chain` 在这段内分散；
4. 链尾段 = 已满 provider，仅作「全满时」兜底。

### 4.2 路由循环里用 try-acquire 消除竞态（硬保证）

只在选路时读 inflight 会超卖：A、B 两个请求同时读到「主=2」，都选主 → 主变 4。

因此在 `throttle.py` 增加 **per-provider 信号量**（容量=cap），并把路由循环的

```python
async with self.gate.gate(provider_id, ...):   # 现在：全局信号量，阻塞
```

改为「全局槽 + per-provider 非阻塞 try」：

```python
async with self.gate.global_slot(...):        # v1.1 全局 16 不变
    slot = self.gate.try_acquire_provider(provider_id, cap)
    if slot is None:
        # 该 provider 此刻已满 → 不算失败，立即尝试链上下一个 provider
        logger.info(f"[cap] {provider_id} 已满({cap})，溢出到下一 provider")
        continue
    async with slot:
        success, ... = await self._forward_once(...)
```

- `try_acquire_provider` 基于 `asyncio.Semaphore(cap)` 的 `locked()`/立即获取，**不阻塞**；
- per-provider 在途计数（v1.2 已加 `_inflight_by_provider`）与信号量二选一作为权威，建议**信号量为权威**，计数仅用于观测/日志；
- 信号量容量跟随 providers.yaml 热更新（cap 改小：在途请求自然走完，不抢占；新获取按新容量）。

### 4.3 所有 provider 都满时

不直接 503（避免把可排队的瞬时高峰变成错误）。策略 `all_full_wait_seconds`：

1. 在「最闲的健康 provider」上做**有界阻塞等待**（`acquire(timeout=20s)`）；
2. 等到空位 → 正常转发；超时仍满 → 返回 **429（带 Retry-After）**，交给 OpenClaw 自身重试/fallback；
3. 全局 16 闸门仍在最外层，故极端情况下最多 16 个在等，不会无限堆积。

## 5. 边界与口径

- **粒度=provider（账号/key）**：coding-plan-2 下 10 个模型共享同一个 API key → 共享 cap=3。
  这是按「账号并发限制」建模；若某个模型在 provider 侧有独立额度，可后续在 model 级覆盖（本期不做）。
- **stream 长连接**：inflight/信号量在整个流式生成期间占用（数分钟），与厂商「并发」口径一致，正确。
- **exhausted/unreachable provider**：已在 `build_fallback_chain` 过滤，cap 逻辑不再考虑它们。
- **cap 改小到低于当前在途**：不杀在途请求，仅阻止新获取，自然收敛。
- **sticky 在主满时让位**：会话 hash 本粘主 provider，但主满时该请求溢出；主有空位后自动回主。
  即 **cap（硬约束）> sticky（偏好）**，符合「主次 + 不超限」优先于「会话粘性」。

## 6. 验收标准（测试先行）

| # | 标准 |
|---|---|
| C1 | 主 provider cap=3、在途=3 时，新请求链首变为次 provider（`_apply_capacity_cap` 单测） |
| C2 | 在途 < cap 时链顺序不变（主仍在前），不破坏主次 |
| C3 | 并发竞态：N(>cap) 个协程同时进入，落同一 provider 的数量**恰好 ≤ cap**（信号量硬保证，端到端 asyncio 测试） |
| C4 | 全 provider 满 → bounded 等待；等待超时 → 429 + Retry-After，不 503 |
| C5 | cap 热更新（3→2）对在途无杀、对新请求立即生效 |
| C6 | `enabled=false` 完全等同 v1.2，现有 102 测试全绿 |
| C7 | 不破坏既有 fallback：转发失败仍沿链尝试并标健康（try-acquire 跳过与转发失败路径分离） |
| C8 | 真实 HTTP 端到端：人为把主 cap 设 1，并发 3 请求，断言分布=主1/次1/再次1 |
| C9 | 资产入册 + scheduler-guard 0 孤儿 + 资产清单同步 |

## 7. 改动文件（预估）

- `scripts/throttle.py`：per-provider `asyncio.Semaphore` + `try_acquire_provider()` + 全局 slot 拆分 + 热更新容量；
- `scripts/proxy.py`：`_apply_capacity_cap()`；路由循环改 try-acquire；全满 bounded 等待/429；
- `config/providers.yaml`：各 provider `rate_limit.max_concurrent: 3`；
- `config/routing.yaml`：`concurrency_cap:` 段；
- `tests/test_concurrency_cap.py`：C1~C8；
- `CHANGELOG.md` + 本设计 + `VERIFICATION-v1.4`。

## 8. 回退

`concurrency_cap.enabled: false` 热旁路 → 立即回到 v1.2；信号量代码保留但不被调用，零副作用。

---

## owner 拍板点（2026-12-08 已确认）

1. **cap 粒度**：✅ 按 **provider/账号**（厂商并发限制绑定 API key）。
2. **全满策略**：✅ **有界排队 20s 再 429**（吞吐优先）。

阈值默认 **3**（各账号 `max_concurrent: 3`）。
