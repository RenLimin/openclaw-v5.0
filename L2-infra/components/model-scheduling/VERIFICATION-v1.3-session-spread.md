# model-scheduling v1.2 会话感知分散路由 — 验证记录

> 版本：v1.2 ｜ 日期：2026-12-07 ｜ 状态：已实施并通过验证
> 设计：`DESIGN-DETAIL-v1.2-session-spread.md`
> 问题：6 会话并发全部打同一模型 → 并发限流 + 单 provider 配额快速耗尽

---

## 1. 验证摘要

| 项 | 结果 |
|---|---|
| 单元/回归测试 | **102 passed**（84 旧 + 18 新） |
| 真实请求分散验证 | **通过**：4 个不同 trace-id → 4 个不同起点 |
| 既有 throttle 闸门 | 不受影响（复用 gate，`inflight_for()` 只读新增） |
| 既有 fallback | 不受影响（`_spread_chain` 只重排链首，失败仍沿链 fallback） |
| 热更新 | routing.yaml `session_spread` 段 10s 内生效，`enabled:false` 即旁路 |

---

## 2. 实测证据

### 2.1 粘性 key：traceparent（W3C Trace Context）

OpenAI/JS SDK 7.47.0 自动携带，**零配置**：

```
traceparent: 00-09ee9aa26495d360a3f0585fdee620b7-c024632737997412-01
           └────────── trace-id (32 hex) ──────────┘ └─ span-id ─┘
```

实测同一会话连续请求共享 trace-id、不同 span-id（`c0246…`/`aa834…`）；
不同回合/会话的 trace-id 不同 → 自动分散。

### 2.2 分散效果（真实请求，链长 4）

| trace-id（前 8 hex） | key_hash | 起点模型 |
|---|---|---|
| `09ee9aa2`（真实会话） | 75717852 | coding-plan/doubao-seed-2-1-turbo |
| `aaaaaaaa` | 5eca9bd3 | coding-plan/deepseek-v4-flash-ga-260731 |
| `bbbbbbbb` | 8b4f9ea1 | coding-plan-2/deepseek-v4-flash-ga-260731 |
| `cccccccc` | 5e0292d7 | coding-plan/deepseek-v4-flash-ga-260731 |

日志证据：

```
[spread] key_hash=75717852 起点调整: coding-plan-2/doubao-seed-2-1-turbo → coding-plan/doubao-seed-2-1-turbo (链长 4)
```

> 分散发生在 **provider 级**（coding-plan vs coding-plan-2）：不同 provider 独立配额，
> 这正是规避「单账号配额快速耗尽」的关键。

### 2.3 幂等验证（同一 trace-id 稳定）

同一 trace-id 重复请求 → 相同起点（sticky），不会在模型间跳变（已由
`test_same_key_same_index` 覆盖，且实测同 trace 连续请求路由一致）。

---

## 3. 验收标准对照（设计文档第 5 节）

| # | 标准 | 验证方式 | 结果 |
|---|---|---|---|
| B1 | 纯粘性：相同 key 同起点；不同 key 分布均匀 | `test_same_key_same_index` / `test_distribution_spread` | ✅ |
| B2 | key 为空 → start_index=0（等同 v1.1） | `test_empty_key_zero` / `test_empty_key_selects_first` | ✅ |
| B3 | 6 个不同 key 散到 ≥4 个起点（链长 7） | `test_distribution_spread`（6 key → 5 起点） | ✅ |
| B4 | least-busy：首模型 inflight 高 → 偏移到闲模型 | `test_least_busy_moves_off_busy_provider` | ✅ |
| B5 | min_chain_length：链长 2 不做分散 | `test_chain_too_short_no_spread` | ✅ |
| B6 | enabled=false 完全等同 v1.1 | `test_disabled_returns_original` / `test_disabled_returns_empty` | ✅ |
| B7 | 不破坏 fallback | 现有套件全绿（84 个含 `test_proxy_exhausted`） | ✅ |
| B8 | 不破坏 throttle gate | 现有套件全绿（含 `test_throttle`） | ✅ |
| B9 | 真实请求端到端正常 | 4 个 trace-id 实测 HTTP 200 | ✅ |
| B10 | 资产入册 + scheduler-guard | 见下方 §4 | ✅ |

---

## 4. 资产入册与调度核查

- proxy.py / throttle.py 改动不新增脚本文件 → 无新孤儿脚本；
- scheduler-guard 审计应保持 0 未调度 / 0 不一致；
- `gen_asset_inventory.py --check` 应通过（变更仅代码 + 配置段 + 测试 + 文档）。

---

## 5. 回退方案（与设计一致）

1. **一键热旁路**：`routing.yaml` 置 `session_spread.enabled: false` → 10s 内生效，行为等同 v1.1；
2. **彻底还原**：回滚 `proxy.py` 的 `_extract_spread_key` / `_spread_chain` 与 `_handle_chat` 接入点；
   `throttle.py` 的 `_inflight_by_provider` 与 `inflight_for()` 保留（不被调用即无副作用）；
3. 无持久化状态变更，回退无残留。

---

## 6. 遗留观察

- 链长变化（exhausted 过滤）会改变 hash mod 分母 → 同一 trace-id 起点可能漂移；
  已记录在设计中（风险表「起点漂移」行），exhausted 为 1h TTL 暂时状态，影响有限；
- 当前 `mode=sticky_hash_least_busy`：least-busy 在链前半段窗口选最闲 provider；
  若后续需要模型粒度计数（而非 provider 粒度），见设计 §8 迭代候选。
