# model-scheduling 设计细则 v1.2 —— 会话感知的模型分散路由

> 版本：v1.2 ｜ 日期：2026-12-07 ｜ 状态：待审核
> 上游：`DESIGN.md`、`DESIGN-DETAIL-v1.1-throttle.md`（本文为增量，不替代 v1.0/v1.1）
> 解决：6 个会话同时运行时，所有请求集中打同一模型（同 provider）→ 触发并发限流与配额耗尽。
> 复现命令均相对组件目录 `L2-infra/components/model-scheduling`。

---

## 1. 问题定义

### 1.1 背景

Rex 同时使用 6 个会话执行任务，触发了大模型的并发限流。
当前 `model-scheduling/auto` 的路由是**确定性 fallback chain**（按 task_type 固定顺序，取第一个可用模型）。
**所有会话的同类请求都打到链首同一模型**，并发闸门（v1.1 `GlobalGate`）只限制同时发出多少个，不限制打到哪个模型。

### 1.2 现状边界（已实测）

- `build_fallback_chain()` 返回顺序由 `routing.yaml.task_routing.<type>.fallback_chain` 决定，**完全确定性**；
- `select_model()` 返回 `chain[0]`，无任何偏移/轮换/负载均衡；
- proxy 不读取 `session`、`user` 等任何可区分「来自哪个会话」的字段；
- `throttle.py` 已有 per-provider inflight 计数（gate 里有 self._inflight），但**路由不参考这个计数**；
- 6 个会话都跑 coding 任务 → 全部打 `coding-plan-2/doubao-seed-code-preview-251028` → 单 provider 并发堆积 → 429 / quota 先于其他 provider 耗尽。

### 1.3 已有的缓解（为什么还不够）

| 已有能力 | 不足 |
|---|---|
| v1.1 全局并发闸门 `max_concurrent_chat=16` | 只控「发多少」，不控「发给谁」；16 个并发全挤在一个模型上依然触发 per-model 限流 |
| per-provider RPM/TPM 令牌桶 | 只控速率，不控分布；桶满就等，不会自动换路 |
| v1.1 突发 429 退让（burst_backoff） | 退了还会再试同一个 provider；不会把后续请求散到其他模型 |
| fallback chain（请求失败时切下一个） | 必须**先失败**才切；没有「主动分散」能力 |

### 1.4 目标

- 6 个会话的同类请求，**自动分散到 fallback chain 的不同模型上**，最大化利用多 provider 配额池；
- 同一会话的多次请求**相对稳定**（不每轮随机跳，避免上下文状态混乱）；
- 不破坏现有 fallback（失败仍沿链尝试）、不破坏 v1.1 闸门（仍受 RPM/TPM/并发上限约束）；
- 热更新可调，一键旁路。

---

## 2. 业界最佳实践（调研来源）

| 来源 | 要点 | 本方案借鉴 |
|---|---|---|
| **LiteLLM Proxy - Load Balancing**<br>https://docs.litellm.ai/docs/proxy/load_balancing | 支持 `simple`（轮询）、`least-busy`（最少并发）、`latency-based` 等策略；键控路由（key-based routing）用于会话粘性。 | 取 `key-based + least-busy` 混合：稳定 hash 决定起点，当前最闲的优先。 |
| **OpenRouter - Auto Router**<br>https://openrouter.ai/docs/features/routing | 多 provider 间按价格、延迟、可用性动态路由；同一请求可在多个 provider 间选最优。 | 多 provider 分散思路；我们场景规模小（~5 provider），用更简单的确定性起点 + 健康度感知即可。 |
| **Portkey - AI Gateway Load Balancing**<br>https://portkey.ai/docs/gateway-management/load-balancing | 支持权重轮询（weighted round-robin）+ 会话粘性（sticky sessions by user/session header）；粘性避免上下文碎片化。 | **会话粘性**是关键约束：同一会话走同一起点，避免输出风格波动。 |
| **Helicone - Routing**<br>https://www.helicone.ai/docs/routing | fallback + load balancing 两层；fallback 是故障切换，load balancing 是主动分配。 | 区分「主动分散」和「故障切换」：v1.0 已有 fallback，v1.2 补 load balancing。 |
| **Alibaba Cloud Model Studio - 多模型路由**<br>https://www.alibabacloud.com/help/en/model-studio/multi-model-routing | 推荐按**用户标识**做 consistent hashing 分配到不同模型，保证同用户体验一致 + 全局负载均衡。 | consistent hashing 思路；我们用简化版（hash mod chain length）即可。 |

**共识**：
1. 「fallback（故障切换）」和「load balancing（主动分散）」是两件事，要分层做；
2. 多会话场景**必须**有会话粘性，否则同一会话在不同模型间跳来跳去会导致质量波动、token 计数混乱；
3. 纯随机不好（可能重新扎堆），纯轮序需要全局状态（单进程可接受，但状态易漂移）。**稳定 hash + 健康感知**是最稳的小系统方案。

---

## 3. 方案取舍

| 方案 | 结论 | 理由 |
|---|---|---|
| 纯随机选起点 | ❌ | 概率上仍可能重新扎堆（生日悖论），且同一会话每次随机 → 无粘性 |
| 全局 round-robin（原子计数器） | ⚠️ 备选 | 分散最优，但同一会话不保证稳定；且需维护全局 counter（单进程问题不大，重启漂移） |
| **按请求标识 hash 决定起点（sticky by key）** | ✅ 主方案 | 同 key 同起点 → 会话粘性；不同 key 均匀分散 → 负载均衡；零全局可变状态 |
| least-busy（选 inflight 最少的 provider） | ✅ 次级 | 与 hash 起点叠加：起点若排队严重，从起点开始往后找第一个「最闲」的；既保粘性又防过载 |
| consistent hashing（虚拟节点环） | ❌ | 模型数 < 10，hash mod 足够，没必要引入复杂度 |
| 按 provider 权重分配 | ❌ | 各模型能力/价格差异大，人工权重难维护；当前 fallback_chain 顺序已隐含优先级 |
| 新配置文件 `routing-strategy.yaml` | ❌ | 热更新 watcher 只看已知文件；复用 `routing.yaml` 零改动 |
| **复用 `routing.yaml` 新增 `session_spread:` 段** | ✅ | 已在热更新缓存中，开关与参数即改即生效 |

**最终方案**：`key-based sticky start + least-busy aware`

- 第一步（粘性）：从请求中提取稳定标识 key → hash → `start_index = hash(key) % len(chain)`，从该位置开始尝试链；
- 第二步（感知负载）：从 start_index 起遍历链，取**第一个 inflight 低于链平均水平**的模型（不严格 least-busy，避免每次都全局扫描；粘性优先）；
- 第三步（兜底）：若全链都繁忙，回退到原逻辑（start_index 第一个可用的），由 v1.1 throttle gate 负责排队；
- fallback 行为不变：选中的模型失败了，仍沿链往后找下一个。

---

## 4. 设计

### 4.1 请求标识 key 的提取（实测确定）

**2026-12-07 实测结论**：

- OpenClaw 网关（OpenAI/JS SDK 7.47.0）发往 proxy 的真实请求**不带 `user` 字段**；
  body 顶层只有 `max_completion_tokens/messages/model/stream/stream_options/tool_choice/tools`；
- 请求头**带 W3C Trace Context 标准头 `traceparent`**（OpenTelemetry 自动注入，SDK 内置，零配置）：
  `traceparent: 00-<32hex trace-id>-<16hex span-id>-01`；
- 同一回合内的连续请求共享同一 `trace-id`（实测：同 trace `09ee9aa2…`、不同 span `c0246…`/`aa834…`）；
- 不同回合/不同会话的 trace-id 不同（OpenTelemetry 规范保证每次新 trace 生成新 id）。

**结论**：用 `traceparent` 头的 **trace-id 段**（前 32 位 hex）作为粘性 key。
比「会话级粘性」更优：

| 粒度 | 行为 | 适配性 |
|---|---|---|
| 会话级（session id） | 同一会话永远同一模型 | 一个会话占一个模型，6 会话分散到 6 模型 ✓；但会话内长时连续请求会长期钉住一个模型 |
| **trace 级（trace-id）** | 同一回合/请求流同一模型；不同回合分散 | 并发限流发生在「同时活跃的请求流」粒度，trace 粒度恰好匹配 ✓；天然防钉住 |

**key 提取优先级**（取第一个存在且非空的）：

1. **`traceparent` 头的 trace-id 段**（首选，已实测）；
2. `X-OpenClaw-Session-Id` 请求头（若未来 OpenClaw 加此头则自动升级为会话级）；
3. 请求 body 的 `user` 字段（第三方调用方会填）；
4. `X-Forwarded-For` / 源 IP（兜底，本机部署价值低）；
5. **兜底**：空字符串 → hash 后 offset=0 → 等同于当前行为（确定性首选项）。

**hash 算法**：`hashlib.md5(key.encode()).hexdigest()` → 取前 8 位 hex → int → mod chain length。
不用 Python 内置 `hash()`（PYTHONHASHSEED 重启变化导致粘性失效）。


### 4.2 least-busy 感知（轻量版）

在 `build_fallback_chain()` 返回链后、`select_model()` 取首项前，执行：

```python
def _spread_chain(chain, key, providers_inflight):
    """按 key 粘性起点 + 负载感知重排链首。"""
    if not chain:
        return chain
    start = int(hashlib.md5(key.encode()).hexdigest()[:8], 16) % len(chain)
    # 旋转：起点移到链首，保持原链顺序（只是起点变了）
    rotated = chain[start:] + chain[:start]
    # 轻量 least-busy：在前 half 里找 inflight 最少的，移到首位
    # （不全局找，是为了保留「优先级」的大致顺序——前半段模型优先级高）
    window = rotated[:max(1, len(rotated) // 2)]
    least = min(window, key=lambda m: providers_inflight.get(m["provider"], 0))
    idx = rotated.index(least)
    if idx > 0:
        rotated = [rotated[idx]] + rotated[:idx] + rotated[idx+1:]
    return rotated
```

- 扫描窗口 = 链前半段（保证高优先级模型仍在前）；
- 只在窗口内选最闲的，且仍受 v1.1 gate 的 RPM/TPM/并发上限约束；
- 「选最闲」不跳过不可用模型（build_fallback_chain 已做健康过滤），只在可用集合里调顺序。

### 4.3 `providers_inflight` 计数来源

`throttle.py` 的 `GlobalGate` 现有 `_inflight` 是**全局 int**（所有 provider 合计），
**没有 per-provider 计数**（设计 v1.2 初稿误记为已有，实读代码后修正）。
新增 per-provider 计数与只读接口：

```python
# GlobalGate.__init__ 新增：
self._inflight_by_provider: dict[str, int] = {}

# gate() 进入时（与全局 inflight 同步维护）：
with self._lock:
    self._inflight += 1
    self._inflight_by_provider[provider_id] = self._inflight_by_provider.get(provider_id, 0) + 1
# finally 中：
with self._lock:
    self._inflight -= 1
    n = self._inflight_by_provider.get(provider_id, 0) - 1
    if n <= 0:
        self._inflight_by_provider.pop(provider_id, None)
    else:
        self._inflight_by_provider[provider_id] = n

# 新增只读方法：
def inflight_for(self, provider_id: str) -> int:
    """返回 provider 当前在途请求数（只读快照）。"""
    with self._lock:
        return self._inflight_by_provider.get(provider_id, 0)
```

注意：
- 只用作路由顺序调整的**启发式参考**，不做精确同步（路由和 gate 之间有时间差，可接受）；
- 计数在 gate() 内维护，与全局 `_inflight` 同步增减，锁内操作线程安全；
- 不准：没关系，错了最多是分散不均匀，不会出错。

### 4.4 配置（`config/routing.yaml` 新增段）

```yaml
session_spread:
  enabled: true                    # 总开关，false 则完全旁路 = v1.1 行为
  mode: "sticky_hash_least_busy"   # 策略：sticky_hash | sticky_hash_least_busy
  sticky_key_sources:              # key 提取优先级（按顺序取第一个非空）
    - header: traceparent         # W3C Trace Context（已实测，OpenAI/JS SDK 自动带）
    - header: X-OpenClaw-Session-Id
    - body_field: user
    - header: X-Forwarded-For
  least_busy_window_ratio: 0.5     # least-busy 扫描窗口占链长比例（0 = 纯粘性，1 = 全局 least-busy）
  min_chain_length: 3              # 链长 < 此值时不做分散（模型太少分散无意义）
```

- `mode: sticky_hash`：纯粘性 hash，不做 least-busy，最稳；
- `mode: sticky_hash_least_busy`：默认，粘性 + 轻量负载感知；
- 热更新：watcher 已包含 `routing.yaml`，修改后 10s 内生效。

### 4.5 接入点（`scripts/proxy.py`）

改动集中在 `_handle_chat` 和 `build_fallback_chain` / `select_model` 附近：

| 位置 | 改动 |
|---|---|
| `_handle_chat` 开头 body 解析后 | 提取 sticky key（按配置的 sources 顺序从 headers/body 取），存入局部变量 `spread_key` |
| `build_fallback_chain(task_type, est_tokens)` | 签名不变，返回值不变（仍是可用链） |
| `select_model(task_type)` | 新增可选参数 `spread_key: str | None = None`；内部调用 `_spread_chain(chain, key, inflight)` 后取首项 |
| `ProxyHandler.__init__` | 新增 `self.gate` 引用已存在（v1.1 已接入），直接用 `self.gate.get_inflight()` |
| 日志 | 每次请求 INFO 行补充 `spread_key_hash=… start_idx=…`（不记原始 key，保护隐私） |

**改动量预估**：proxy.py 新增 ~60 行，throttle.py 新增 1 个方法（~5 行），routing.yaml 新增 ~8 行，tests 新增 ~150 行。

### 4.6 对 embedding / models / health 端点的影响

- **embedding**：不做分散（仅 1 个 provider 支持，且 embedding 走单独的 `_embedding_lock`）；
- **models**：纯静态，不涉及；
- **health**：不涉及。

### 4.7 热更新

`routing.yaml` 已在 watcher 中，`session_spread` 段的任何修改（含 enabled 开关）都会在下一轮 `watcher.get()` 时生效，无需重启。

---

## 5. 验收标准（机器可判）

| # | 标准 | 判定方式 |
|---|---|---|
| B1 | 纯粘性：相同 key → 相同 start_index；不同 key → 分布均匀（卡方检验 p>0.01） | `tests/test_session_spread.py` |
| B2 | key 为空 → start_index = 0（等同于当前行为） | 同上 |
| B3 | sticky_hash 模式下，6 个不同 key 的请求落到 5 条链的 5 个不同起点（链长=7 时，散列到 ≥ 4 个不同位置） | 同上（统计 1000 次随机 key） |
| B4 | least-busy 模式下，第一个模型 inflight 高时，请求会偏移到下一个较闲的模型 | 同上（构造 inflight dict 验证顺序变化） |
| B5 | `min_chain_length` 生效：链长 2 时不做分散（start_index 恒为 0） | 同上 |
| B6 | `enabled=false` 时行为完全等同 v1.1（零等待差、零顺序变化） | 同上（与 v1.1 基线对比） |
| B7 | 不破坏 fallback：选中模型失败后，仍能沿链切到下一个 | 复用现有 `test_proxy_exhausted.py`，确保全绿 |
| B8 | 不破坏 v1.1 throttle gate：仍受 max_concurrent / RPM / TPM 约束 | 复用 `test_throttle.py`，确保全绿 |
| B9 | 真实请求端到端不受影响 | 重启 proxy 后 `auto` 链 3 次 chat 成功，日志可见 spread_key_hash |
| B10 | 资产入册 + scheduler-guard 无新增孤儿 | `gen_asset_inventory.py --check` 通过、`audit.py` 零异常 |

---

## 6. 回退方案

1. **一键热旁路**：`routing.yaml` 置 `session_spread.enabled: false` → 10s 内生效，行为完全等同 v1.1。
2. **彻底还原**：回滚 `proxy.py` 中的 `_spread_chain` 和 key 提取逻辑；`session_spread:` 配置段保留（enabled=false 即无副作用）；
3. **数据安全**：本方案不写任何持久化状态，无数据库/文件变更，回退无残留。

---

## 7. 风险与边界

| 风险 | 等级 | 缓解 |
|---|---|---|
| 同一 provider 下多个模型的 inflight 合并计数，导致 least-busy 误判（A 模型闲但 provider 总 inflight 高 → 被跳过） | 中 | 按模型粒度维护 inflight 成本高（模型数 > 20）；一期先按 provider 粒度，足够分散；后续若需更精再细化 |
| trace-id 粒度 vs 会话粒度：同一会话跨多回合可能分散到不同模型（trace-id 每回合变化） | 低 | 这是特性而非缺陷：分散粒度恰好匹配「同时活跃请求流」，并发限流更有效；若个别场景需要强会话级粘性，可通过 `X-OpenClaw-Session-Id` 头自动升级（key 优先级已预留） |
| hash 冲突（两个会话落到同一起点） | 低 | 链长 5~7，6 个会话期望碰撞数 ≈ 6²/(2×6) = 3 次（生日问题），但还有 least-busy 二次分散，实际影响很小 |
| 同一会话因 chain 长度变化（如某模型临时 exhausted 被跳过）导致起点漂移 | 低 | 链长度变化时 hash mod 值变 → 起点变。但 exhausted 是暂时的（1h TTL），影响有限；且 fallback 仍保证可达 |
| 性能影响 | 低 | hash 计算 O(1)，least-busy 扫描窗口 ≤ 链长/2（< 5），与现有路由开销相比可忽略 |

---

## 8. 后续迭代（v1.3+ 候选，本期不做）

1. **模型粒度 inflight**：按 model_id 而非 provider_id 维护并发计数，least-busy 更精准；
2. **延迟感知**：加入 p50/p95 延迟因子，选「最快的可用模型」而非「最闲的」；
3. **成本权重**：不同模型价格差异大时，按成本权重分配流量（便宜的多分）；
4. **warm-up 曲线**：新上线的模型先分少量流量，稳定后再加大（金丝雀）；
5. **多实例场景**：如果未来 proxy 多实例部署，inflight 计数需放 Redis/共享内存，consistent hashing 也需真实实现。
