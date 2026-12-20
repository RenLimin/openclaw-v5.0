# model-scheduling 修复时间线

> 本文档记录 model-scheduling 模块从开发到每次修复的完整历史。
> 目的：避免重复踩坑，追溯设计决策，作为后续维护参考。

---

## 状态概览

| 指标 | 值 |
|------|-----|
| 首次开发 | 2026-09-07 |
| 总 commit 数 | 20+ |
| 修复次数 | 6 次 major fix |
| 当前状态 | ✅ 稳定运行 |

---

## 2026-12-20: v1.6 自动再准入（enabled:false 自愈）+ 状态翻转企微通知

**背景**: 2026-12-18 coding-plan-2 订阅恢复后，必须 owner 人工通知 Jerry 才能拨回 `enabled:true`——暴露两个缺口：
1. `enabled:false` 的 provider 无再准入机制（proxy 探活 `if not enabled: continue` 跳过；quota-restore 硬编码只探 deepseek/longCat）；
2. 无主动通知（budget_alert.py 是半成品，从未调度）。

**修复（v1.6）**:
1. `scripts/notify.py`（新增）：状态翻转企微通知，走 `openclaw message send --channel wecom --target 1313`，24h 去重（quota_state.json notify_log）；
2. `scripts/check_quota_and_restore.py`：
   - `discover_targets()` 动态发现目标（providers.yaml auto_restore 语义 + usage.json 健康过滤 + routing 链模型）；
   - `enable_provider()` 精准行级写回 providers.yaml enabled:false→true（保留注释）；
   - 恢复/再准入时触发 notify；
3. `config/providers.yaml`：全部 provider 补 `auto_restore: true`（owner 2026-12-20 拍板：deepseek 充值后也自动恢复）；
4. `config/config.yaml`：新增 `auto_restore` + `notify` 段。

**业界依据**: LiteLLM（冷却到期自动再准入）、PiRouter（再准入是 failover 闭环第四要素）、OmniRoute（reset-aware re-enable）、hermes-agent 事故（exhausted 不自愈=全链死）。

**测试**: tests/test_auto_restore_notify.py 14 用例（含集成：disabled→探活成功→拨回→通知）；全量 163 通过。

---

## 2026-12-08: v1.3 per-provider 并发上限与溢出（主次模型，默认 3 并发）

**背景**: Rex 明确商用模型有主次之分——主账号应优先吃流量，但每个账号有真实并发上限（观察值~2-3），超过即 429。要求「主模型最多 3 并发，吃满溢出次模型」。

**与 v1.2 的区别**: v1.2 是无脑 hash 摊平（主次不分明）；v1.3 先做 per-provider 硬上限，保留主次优先，仅在主账号满时才溢出。

**修复（v1.3）**:
1. `scripts/throttle.py`:
   - per-provider cap 槽计数 `_cap_held` + `ProviderSlot`；
   - `try_acquire_provider()` 非阻塞抢槽（锁内原子 held<cap → +1，杜绝选路→占坑竞态超卖）；
   - `acquire_provider()` 有界阻塞等待，标准 condvar 口径（检查+注册同锁原子，一次 release 唤醒队首一个，无丢唤醒/惊群）；
   - `provider_cap_for()` / `provider_held()` / `refresh_cap()`（热更新）。
2. `scripts/proxy.py`:
   - `_apply_capacity_cap()`：held>=cap 的 provider 整体移链尾（可用段 + 满员段）；
   - spread 仅作用于可用段；路由循环 try-acquire 满则 continue 溢出；
   - 全满 → 最高优先级账号有界等待 20s，超时 429+Retry-After；
   - 手动指定模型同样过 cap（满则转自动路由，不绕过）；
   - `_send_error()` 支持 Retry-After。
3. `config/providers.yaml`：coding-plan / coding-plan-2 / longCat 各 `max_concurrent: 3`；
4. `config/routing.yaml`：`concurrency_cap:` 段（热旁路）。

**验证**:
- 116 tests passed（新增 13 cap 单测 + 1 真 socket HTTP E2E + condvar 唤醒压测）；
- C8: cap=1 三并发 → 上游 1/1/1 零超卖；反证 cap 关 → 3/0/0（证明断言有效）；
- 详情: `DESIGN-DETAIL-v1.3-concurrency-cap.md` / `VERIFICATION-v1.4-concurrency-cap.md`。

---

## 2026-12-07: v1.2 会话感知分散路由（多会话并发限流治理）

**背景**: Rex 同时使用 6 个会话执行任务，全部打同一模型 → 触发并发限流 + 单 provider 配额快速耗尽（12-06 实测 coding-plan-2 weekly quota、coding-plan 5h quota 双双 429）。

**根因**: 路由是确定性 fallback chain——所有会话同类请求都取链首第一模型，无任何分散。

**修复（v1.2）**:
1. `scripts/proxy.py` 新增 `_extract_spread_key()` / `_spread_chain()`：
   - 粘性 key = W3C Trace Context `traceparent` 头的 trace-id（OpenAI/JS SDK 自动携带，零配置，已实测）；
   - `sticky_hash`：`md5(trace-id) % 链长` 决定链起点 → 同回合同模型（稳定），不同回合/会话自动分散；
   - `sticky_hash_least_busy`（默认）：链前半段窗口内选 inflight 最少的 provider 移首位；
   - 空 key / 链长 < min_chain_length / enabled=false → 原样返回（完全旁路 = v1.1 行为）。
2. `scripts/throttle.py` 新增 per-provider inflight 计数 `_inflight_by_provider` + 只读 `inflight_for()`
   （v1.1 只有全局 inflight，least-busy 需要 provider 粒度）。
3. `config/routing.yaml` 新增 `session_spread:` 段（enabled/mode/sticky_key_sources/least_busy_window_ratio/min_chain_length），热更新生效。

**验证**:
- 102 tests passed（84 旧 + 18 新 `tests/test_session_spread.py`）；
- 真实请求：4 个不同 trace-id → 4 个不同起点（含跨 provider coding-plan vs coding-plan-2）；
- 同一 trace-id 幂等（同起点）；fallback / throttle gate 不受影响；
- 详情: `DESIGN-DETAIL-v1.2-session-spread.md` / `VERIFICATION-v1.3-session-spread.md`。

---

## 2026-12-02: 伪 UTC 时间戳致 TTL 锁死 ~9h + 超 TTL 不重启冷却（新会话 402 事故）

**现象**: 新会话（dashboard:887918de，Auto Smart Routing）发消息即报
`LLM request failed (rate limited, HTTP 402)`。火山两个账号明明健康，却没被切到。

**根因链（三层叠加）**:
1. **09:33 本机 DNS 全局闪断**: longcat.chat 与 ark.volces.com 同时
   `ClientConnectorDNSError`。proxy fallback 链正确逐跳尝试，但全链连不上。
2. **伪 UTC 时间戳（核心 bug）**: 闪断中两个火山账号连续 3 次网络失败被标记
   `unreachable`，写时间戳用 `time.strftime("...+00:00")`——取的是**本地时钟**（北京 UTC+8）
   却硬标 `+00:00`（UTC），时间戳被写到「未来 8 小时」。`_get_provider_health` 的
   `age_seconds > 3600` 永不成立 → 设计的「隔离 1h 自愈」实际锁死约 **9h**（到北京 17:33）。
   期间两火山账号全被过滤，fallback 链只剩 longCat；DeepSeek 已禁用+exhausted。
3. **超 TTL 不重启冷却**: longCat exhausted 时间戳（探活写真 UTC）满 1h 后，读取侧放行
   成 unknown 去试探，撞 402 时写入侧因「status 已是 exhausted」无条件冻结旧时间戳 →
   TTL 永远处于已过期 → **每个请求都白撞一次 402**，而非设计的每小时探一次。

**修复**:
1. 新增 `_utc_now_iso()`（proxy.py + check_quota_and_restore.py），统一真 UTC
   `datetime.now(timezone.utc)`；清除全部 5 处本地时钟拼 `+00:00`（proxy 3 / 恢复脚本 2）。
2. `_write_provider_health` 改为双分支：TTL 内重复 402 冻结（防时钟归零，旧语义保留），
   超 TTL 的新鲜试探再 402 则**重启 1h 冷却时钟**（新）。
3. 止血：人工核验两火山 `/models` HTTP 200(~134ms) 后清除假 unreachable；重启 proxy 加载新码。

**验证**: model-scheduling 全量 **87 passed**（新增 3 用例：真 UTC 口径 / AST 静态禁伪 UTC /
超 TTL 重启冷却；TTL 内冻结旧用例改为近时时间戳）。真实请求端到端：longCat 试探 402 →
重启冷却 → fallback 到 coding-plan-2/doubao-seed-2-1-turbo 成功；随后链构建直接以 doubao
为首（chat/multimodal 各 4 个候选，longCat 1h 内被过滤）。

**未解决（账户侧，非代码）**: longCat `AppId:**uN8z Usage limit reached`（用量封顶）、
DeepSeek `Insufficient Balance`（欠费）仍 402，需提额/充值。

---

## 2026-09-29: 健康探测内化 + 运行时失败反馈（修复 15h DNS 故障盲区）

**背景**: 9-28 20:09 ~ 9-29 11:04 公司内网 DNS 解析 api.deepseek.com 连续故障约 15 小时，
4 个模型全部不可用，cron 连续报错 3-5 次。根因不是 DNS 本身，而是 model-scheduling 的
健康检查盲区：`health_check.py` 只检查 proxy 进程存活，不检测 provider 真实可用性。

**变更**:
1. **启动探活 `startup_probe()`**（内化到 proxy.py，替代独立 cron）
   - 启动时并发检测所有 provider：DNS 解析 → TCP 连接 → /models 端点
   - 结果写 usage.json：healthy / degraded / unreachable
   - 全部不可用 → degraded 模式启动（路由层跳过），`--skip-probe` 可跳过
2. **运行时失败反馈**（零额外网络请求）
   - 真实请求连续 3 次网络失败(502/504) → 标记 unreachable（1h TTL 自愈）
   - 成功后重置计数 — 复用现有 TTL 机制，无新增后台任务
3. **删除独立 cron `Provider 健康探测`(2a027791)** — 逻辑内化到 proxy
4. **文档五件套同步**: PRD / DESIGN / DESIGN-DETAIL / VERIFICATION / OPERATIONS

**验证**:
- 探活实测 3/3 healthy（coding-plan / longCat / deepseek 全 200）
- 语法检查通过，LaunchAgent 重启后自动探活正常
- 删除 cron 后不再有独立健康探测任务（零冗余）

---

## 时间线

### 2026-09-07：首次开发
- **feat**: 添加用量统计（usage stats）
- **feat**: 预算告警检查（budget alert check）
- **设计**: 本地 proxy + OpenAI-compatible API

### 2026-09-11 ~ 09-13：架构集成
- **chore**: 清理 .deprecated / .bak 残留
- **docs**: 架构文档 v3.9 L0/L1/L2 对齐
- **test**: session-recovery / DMF 测试补全
- **refactor**: finance engine split + 输出格式修复

### 2026-09-14：首次配置管理
- **chore**: 同步模型配置时间戳
- **fix**: 修正 log gitignore 路径，移除已跟踪的日志文件
- **问题**: 日志文件被误跟踪到 git

### 2026-09-15：核心功能集中开发（7 个 commit）

| 日期 | 类型 | 内容 | 问题 |
|------|------|------|------|
| 09-15 | feat | 添加 longCat + deepseek 到 fallback 链 | 设计多 provider 容灾 |
| 09-15 | fix | 移除 routing 中死模型引用 + 启用 longCat provider | 旧模型 ID 残留导致 404 |
| 09-15 | feat | 添加 reference integrity check to sync_models.py | 模型同步时引用完整性 |
| 09-15 | feat | 跨 provider fallback（primary unreachable 时） | 单点故障 |
| 09-15 | feat | 自动 cross-provider fallback（primary unavailable） | 自动切换 |
| 09-15 | fix | 补全 `_forward_once` 实现 | 流式传输不完整 |
| 09-15 | 架构 | 资产归位 + Agent 精简 + Cron 合并 | 架构整洁化 |

**⚠️ 同日的教训**：一天内 7 个 commit 导致路由配置混乱，
`models.yaml` 的 priority 字段被遗漏，为后续 fallback 绕弯路埋下隐患。

### 2026-09-16：注册为 OpenClaw 正式 provider
- **feat**: 注册为 OpenClaw custom provider + 分层设计
- **问题背景**: Gateway 不认识 `model-scheduling/auto`，用户切过去报 billing error
- **方案**: 注册为 baseUrl→127.0.0.1:3000 的伪 provider，一个伪 model "auto"

### 2026-09-26：KeepAlive 自动恢复
- **问题**: proxy 进程被杀后无法自动恢复
- **方案**: LaunchAgent KeepAlive + 8 秒自动重启

### 2026-09-27：路由首次修复（未彻底）
- **问题**: 健康探测显示 longCat provider baseUrl 不一致
- **修复**: 统一为 `https://api.longcat.chat/openclaw/v1`
- **遗漏**: 未检查 routing.yaml 的模型优先级

### 2026-09-28（今天）：彻底修复 ★★★

#### 问题 A：月份格式重复（BDMS）
- **现象**: 月份列表显示 "2026年06月" 和 "2026年-06月" 两条
- **根因**: E2E 测试以 YYYY-MM 格式写入 report_month 表，与正规 YYYYMM 并存
- **修复**: `normalize_month()` 全链路 6 处 + 脏数据清理（22058 行）

#### 问题 B：月份输入框无法输入新月份（BDMS）
- **现象**: 交付月报页月份是纯 select，只能选已有月份
- **根因**: 误把 input 改成 select 但没考虑"生成新月份"场景
- **修复**: 改回 input + datalist（可输入可选）

#### 问题 C：model-scheduling 每次请求延迟 5-10 秒 ★★★
- **现象**: 每次请求先试 code-preview → 400 → fallback deepseek → 402 → 成功
- **根因（3 个叠加 bug）**:
  1. `models.yaml` 缺 priority 字段 → select_model 兜底排序不稳定
  2. `coding` 任务缺 `requires_input_types` → 纯文本模型混入图片链路
  3. `select_model` 兜底逻辑用不稳定的 dict 排序
- **修复**:
  1. models.yaml: 加 priority（code-preview=10, 2-0-lite=20, 2-1-turbo=30）
  2. routing.yaml: coding 加 `requires_input_types: [text]`
  3. proxy.py: select_model 改稳定排序 `(priority, id)`

---

## 经验教训

### 1. 路由配置必须有 priority
没有 priority 的路由 = 随机路由。`models.yaml` 必须给每个模型声明 priority。

### 2. 任务路由必须声明能力过滤
`requires_input_types` 不是可选的——没有它，纯文本模型会被选到图片任务里。

### 3. 兜底逻辑必须稳定排序
Python dict 遍历顺序不保证稳定，排序 key 必须包含唯一字段（如 id）。

### 4. 一天不要超过 3 个功能 commit
09-15 一天 7 个 commit 导致路由配置混乱，priority 字段被遗漏。

### 5. 修复必须全链路
只修后端不修前端 = 新 bug。只修路由不修 priority = 假修复。

### 6. E2E 测试数据也会成为脏数据
测试写入的数据如果不清理，会污染生产列表。测试后必须 review 清理。

---

## 相关文件

| 文件 | 用途 |
|------|------|
| `config/models.yaml` | 模型定义 + priority |
| `config/routing.yaml` | 任务→模型路由规则 |
| `config/providers.yaml` | provider 配置 |
| `scripts/proxy.py` | 代理服务 + fallback 逻辑 |
| `scripts/health_check.py` | 健康探测 |
| `scripts/sync_models.py` | 模型同步 |
| `scripts/register_provider.py` | OpenClaw provider 注册 |

### 2026-09-28（续）：P1 + P2 彻底修复 ★★★

**Rex 反馈**：model-scheduling 完全无响应，违背设计初衷。如果做不到就删除。
**Rex 要求**：避免补丁摞补丁，直接重构。满足 OpenClaw 官方文档要求。

#### 问题 P1：手动指定模型被路由覆盖
- **现象**：`model: "longCat/LongCat-2.0"` 被路由到 `doubao-seed-2-0-lite`
- **根因**：`_handle_chat` 完全忽略 `request.model`
- **修复**：加手动路由优先逻辑（检查 request.model 是否非 auto）

#### 问题 P2：longCat API key 获取失败（真正根因）
- **现象**：`get_api_key('longCat')` 返回空，尽管 `~/.zshenv` 有 `LONGCAT_API_KEY`
- **根因（最终确认）**：
  1. `providers.yaml` 的 key 是 `"longcat"`（小写c），`models.yaml` 的 provider 是 `"longCat"`（大写C）
  2. `get_api_key` 的 `env_keys` 字典 key 是 `"longcat"`，但传入的 `provider_id` 是 `"longCat"`
  3. `env_keys.get("longCat")` 返回空列表 → key 获取失败
- **修复**：
  1. `providers.yaml`: `"longcat"` → `"longCat"`（统一大小写）
  2. `get_api_key`: provider 查找改为大小写不敏感
  3. `LaunchAgent plist`: 改用 `bash -c "source ~/.zshenv && exec python3 ..."`

#### 经验教训（新增）
8. **配置 key 大小写必须全链路一致**：models.yaml 的 provider 字段、providers.yaml 的 key、get_api_key 的 env_keys 字典 key，三者必须大小写一致或做大小写不敏感匹配。
9. **nohup 启动的进程不继承 shell 环境**：API key 等敏感配置应通过 LaunchAgent EnvironmentVariables 或启动脚本显式注入。
10. **调试时直接检查进程环境**：`ps -p PID -E` 可以看到进程的实际环境变量，比猜测高效得多。

### 2026-09-28（续2）：上下文感知路由 ★★★

**问题**：Rex 切换 model-scheduling 后报 "billing error"，实际根因是大上下文崩溃被误报。
**根因链**：362k 会话 → doubao(262k) 400 超限 → deepseek 402 → 链耗尽返回 402 → Gateway 误判 billing。
**修复**：estimate_tokens + 上下文感知路由 + 413 诊断错误 + openclaw.json ctx 诚实声明(262k)。
**教训**：E2E 测试必须包含大上下文场景，curl 小请求测不出真实会话行为。

## 2026-09-28 15:15 — ctx 校准 + compaction 兜底链 + 会话水位预警

### 修复（2026-09-28 /compact 失败复盘的加固）

1. **deepseek-v4-flash-ga-260731 ctx 校准**: 131072 → 1048576
   - 实测证据: 850,093 prompt tokens → HTTP 200, 正常回复 OK
   - openclaw.json + models.yaml 双处同步
2. **main agent fallback 链补强**: 首位插入 `coding-plan/deepseek-v4-flash-ga-260731`（1M ctx）
   - 之前链 = auto(262k) → 2-1-turbo(262k) → code-preview(262k)，全是小 ctx，大会话溢出时无人能接
3. **compaction.model 显式指定移除**（longcat/LongCat-2.0 → null）
   - 显式指定 = 放弃 fallback 链（源码 compact-gStBcHDe.js + 官方 compaction.md:127）
   - 现在压缩用会话模型起步，失败时继承 fallback 链（首位 1M deepseek 兜底）
   - 修复 EXP-20260821-003 的设计当初为防小模型压缩死锁，现改为"会话模型 + 1M 兜底"双保险
4. **maxActiveTranscriptBytes**: 20mb → 6mb（约 300k tokens 触发，1M ctx 的 30%）
5. **新增会话上下文水位预警 cron**（每 30 分钟）
   - 脚本: `L2-infra/scripts/maintenance/session_ctx_watch.py`
   - WARN ≥70% / CRIT ≥85% → wecom:1313 通知；OK 静默
   - 防止再次发生"会话膨胀到超过所有模型 ctx → /compact 死局 → /reset"事故

### 教训

- ctx 声明必须实测校准，不能抄默认值（deepseek-v4-flash-ga 声明 131k 实际 1M）
- `openclaw agent --local` 测试必须指定 `--session-key`，否则污染主会话（今日实测踩坑）

---

## 2026-11-08: exhausted 永久卡死根因修复 + 恢复脚本调度落地

**背景**: deepseek 余额耗尽后，系统反复撞 402、永久卡死。Rex 指出「不要在同一个问题上反复出现同样的问题」。

**根因（3 处，均为建设期遗漏/逻辑洞）**:
1. **恢复脚本从未被调度**: `check_quota_and_restore.py` 写好但无 cron/LaunchAgent 引用（crontab 无、LaunchAgents 无），只出现在 memory 文档里 → 从未执行。所谓「几周前就完成了」，完成的是**脚本本身**，不是**调度落地**。
2. **TTL 自愈逻辑洞**: 402 每次都刷新 `last_checked` → 1h TTL 永远归零 → exhausted **永不自愈**。
3. **探活无条件覆盖 `last_checked`**: 每次 proxy 重启都重置 TTL 时钟（根因2 的变体）。

**变更**:
1. **proxy.py `_get_provider_health`**: exhausted 状态在 TTL 内返回 `unreachable`（跳过路由，不撞 402），超 1h TTL 返回 `unknown`（重新试探）。旧逻辑把 exhausted 降级为 `degraded` 仅排链尾，全链不可用时成为唯一选择 → 死循环。
2. **proxy.py 402 标记**: 仅在**首次**标记 exhausted 时写 `last_checked`，后续 402 不刷新时间戳。
3. **proxy.py `startup_probe`**: 仅在**状态变化**或**首次标记**时刷新 `last_checked`，状态不变时保留原时间戳。
4. **新增 `LaunchAgent/ai.openclaw.quota-restore.plist`**: 每 6h 执行 `check_quota_and_restore.py`，RunAtLoad=true。

**验证**:
- 新增 13 个回归测试（`tests/test_proxy_exhausted.py`），全量 22 passed
- 极简环境（`env -i`）复现 error-scan: Traceback 0
- launchd 重新触发: error-scan 无 traceback
- TTL 逻辑验证: 2h 前 → `unknown`（重新试探），2min 前 → `unreachable`（跳过）
- quota-restore 调度实测: RunAtLoad 执行成功，正确识别 exhausted 模型

**教训**:
- 「脚本交付 ≠ 机制交付」：写好脚本不等于落地，必须有调度引用 + 审计机制（scheduler-guard）
- TTL 自愈机制的时间戳只能由**状态变化**触发刷新，不能被周期性探活/重复错误覆盖
- 恢复脚本必须配置调度并验证 RunAtLoad，不能只存在于文档里

---

## 2026-11-12: 长回合流式超时根因修复 + chat 路由链 longCat 提首位

**背景**: Rex 报告「任务被会话错误 ⚠️ Agent run failed (model: model-scheduling/auto) 中断，且无法恢复执行」。11-11 15:11 至 11-12 11:25 共 **8 次**失败，均发生在 360-430 秒的长回合。

**根因（2 处，独立但叠加）**:

1. **流式请求 `total=120` 总时长超时（系统性，影响所有 provider）** ★★★
   - `proxy.py _forward_once` 对 stream 请求用 `aiohttp.ClientTimeout(total=120)`
   - 长回合（247k ctx → 700KB+ SSE）流式输出超过 120s 即被 proxy 主动砍断
   - gateway 收到半截 SSE → tool call 解析失败 → 报 `Provider returned an incomplete or malformed tool call`
   - **时间戳精确吻合 120.0s**：
     - 11:34:36→11:36:36（670KB）
     - 11:36:39→11:38:39（724KB）
     - 11:46:18→11:46:29（752KB，longCat）
   - **所有 provider 均触发**（longCat/doubao/multimodal），非单一模型问题

2. **doubao 长回合产出畸形 tool call（单一模型）**
   - `coding-plan-2/doubao-seed-2-1-turbo` 在长上下文 + 多工具调用回合产出不完整 tool call
   - gateway 直接判 run failed，**不触发模型 fallback**（只走 transient retry）
   - 叠加 `coding-plan` 两个 provider 429 配额耗尽（2026-11-22 重置）

**变更**:

1. **`scripts/proxy.py` `_forward_once`**: 流式请求改用 `ClientTimeout(total=None, sock_connect=30, sock_read=120)` —— 总时长不设限，仅 120s 无数据才判死；非流式请求 `total=300`。
2. **`config/routing.yaml`**: chat 链 `longCat/LongCat-2.0`（1M ctx，兜底能力强）提至首位，doubao/deepseek 降为 fallback。
3. **新增 `tests/test_stream_timeout.py`（4 项）**: 锁定流式无 total 上限 / sock_read=120 / 非流式 total=300 / 无 finish 标志报 502。

**验证**:
- proxy 重启（pid 50126→6087），探活 2/4 healthy（coding-plan-2 + longCat）
- 11:54 重启后 **0 次**新流式中断（修复前 11:34-11:46 共 3 次）
- 全量测试 **48 passed**（原 44 + 新增 4）
- 真实请求验证: chat ✅ / coding ✅，均路由 longCat

**教训**:
- **`total` 超时会精确砍断长流式输出**：SSE 流式响应是持续输出的，用「总时长」做超时会误杀正常的长回合；流式必须用 `sock_read` 空闲超时（仅 N 秒无数据才判死），总时长不设限
- **时间戳是最直接的根因证据**：11:34:36→11:36:36 恰好 120.0s，与代码 `total=120` 精确吻合，无需猜测
- **路由修复只能止血，超时才是系统性根因**：只把 longCat 提前仍会被 120s 超时砍断，必须同时修超时

---

## 2026-11-10: 回退链结构性为空 + 429 语义混为一谈修复

**背景**: Rex 报告「已新增 coding-plan-2 API key 且优先使用，余额用尽应自动切换，但仍报 `You have exceeded the monthly usage quota`」。人工切到 longcat 后恢复。

**根因（3 处，均为回退链结构性缺口）**:

1. **multimodal 大上下文链结构性为空**: 带图请求 ~360k tokens，`build_fallback_chain` 的 ctx 过滤（`est > ctx*0.9`）把所有 262k 模型滤掉；唯一 1M 窗口的 longCat 因 `input_types` 只声明 `text` 被 `requires_input_types: [image]` 能力过滤挡掉 → 放宽后链里**只剩 cp2 turbo 一个**。cp2 配额耗尽即全链空，429 原样透传 OpenClaw。
   - 实测证据: 日志反复出现 `ctx 过滤后链空(357k~367k tokens)` + `longCat 兜底跳过: 能力不匹配 ['image']`。
   - **实测确认 longCat-2.0 支持 image**（32x32 PNG 真实请求返回 200，响应含 `image_tokens` 字段）→ 能力声明缺失，不是不支持。

2. **429 语义混为一谈**: 火山 429 有两个子类，处理方式相反：
   - `AccountQuotaExceeded`（月配额耗尽）— 重试无意义，应按 exhausted 处理（1h TTL 自愈）
   - `RequestBurstTooFast`（突发限流）— 短暂退让即可恢复，**不应**标记 exhausted（否则把整个 provider 隔离 1 小时）
   - 旧逻辑：402 才标 exhausted，429 一律只 fallback 不标记 → 月配额耗尽时每次请求白撞一次；探活则把 429 一律标 degraded → cp1 因瞬时突发限流被降级排到链尾。

3. **流式中断静默**: `_stream_response` 吞掉异常 → `_forward_once` 返回 `success=True` → fallback 链不重试 → 用户看到半截回复（14:35/14:37 事故，日志 `流式传输中断` 后无任何 fallback）。

**变更**:

1. **`config/models.yaml`**: `longCat/LongCat-2.0` 补 `image` 能力声明（实测支持）。
2. **`config/routing.yaml`**: multimodal / reasoning / compaction 三条链把 longCat 提到 cp2 之后、cp1 之前，确保大 ctx 请求有 1M 窗口兜底。
3. **`proxy.py` 新增 `classify_429()`**: 按错误码区分配额耗尽 vs 限流（无法识别时保守判 ratelimit）。
4. **`proxy.py` 新增 `_write_provider_health()`**: 统一健康状态写入，exhausted 首次标记写时间戳、重复标记冻结（复用 2026-11-08 修复语义）；provider 不在 usage.json 时新建条目（旧逻辑静默丢失）。
5. **`proxy.py` fallback 主循环**: 402 / 429+quota → exhausted；429+ratelimit → 不标记，继续 fallback。
6. **`proxy.py` `startup_probe`**: 429 探测也走 `classify_429`，配额耗尽标 exhausted 而非 degraded。
7. **`proxy.py` `_stream_response`**: 返回 `(ok, sent_bytes)`，未收到 `[DONE]`/`finish_reason` 或连接中断 → 报 502 让 fallback 链重试（不再静默）。
8. **`proxy.py` `classify_task`**: 带媒体附件不再无条件判 multimodal —— 先看文本意图（「这段代码有 bug」+图 → coding），只有确实在「看/识别/描述图」时才判 multimodal；意图不明才保守判 multimodal。

**验证**:
- 新增 22 个回归测试（`tests/test_fallback_resilience.py`），全量 **44 passed**
- 真实请求验证: chat ✅ / multimodal 带图 ✅ / coding 跳过 exhausted cp1 ✅
- 链验证: multimodal 360k、900k 均含 longCat（修复前为空）
- 探活验证: cp1 429 正确分类为 exhausted（配额耗尽），不再误标 degraded
- proxy 重启加载新代码，`/health` 正常

**教训**:
- **能力声明必须实测**：longCat 支持 image 但配置没写，导致唯一的大 ctx 兜底被自己的能力过滤挡掉 —— 配置与实际能力脱节是隐形的链断点
- **同一 HTTP 状态码可能语义相反**：429 既可能是永久配额耗尽也可能是瞬时限流，必须读错误码分类处理
- **流式错误不能静默**：吞异常会让上游误以为成功，fallback 链形同虚设
