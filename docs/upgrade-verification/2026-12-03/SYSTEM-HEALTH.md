# 全量系统健康检测报告

- 检测时间：2026-12-03 22:30 (Asia/Shanghai)
- 触发：OpenClaw 内核 2026.9.8→2026.12.1 + Node 26.7.0→26.14.0 升级后全量复检
- 采集方式：只读命令实时采集（`gateway status --deep` / `launchctl` / `lsof` / `curl` / `openclaw doctor` / gateway.log）
- 可复现：`python3 L2-infra/components/config/upgrade_baseline.py --out <file>`

## 总体结论：🟢 健康

升级后核心链路、插件、调度、业务服务全部正常；无阻断性错误；仅存 2 个升级窗口陈旧退出码（待今晚自然复验）与若干 advisory。

## 1. Gateway 运行时

| 项 | 实测 | 状态 |
|---|---|---|
| CLI / Gateway 版本 | 2026.12.1 (6a27c35)，两者一致 | 🟢 |
| Node | v26.14.0（`/opt/homebrew/opt/node`），ABI 147 | 🟢 |
| 进程 | pid 99598，21:58:54 SIGUSR2 安全重启 | 🟢 |
| 监听 | loopback 127.0.0.1:18789，HTTP 200 | 🟢 |
| Connectivity | ok | 🟢 |
| heap 配置 | --max-old-space-size=8192（installer 推荐值） | 🟢 |
| 资源占用 | CPU 0.3% / MEM 2.9% / RSS ~715MB / uptime 30m+ | 🟢 正常 |
| 主机 | MacBook Pro，macOS 27.0.1 arm64，24GB RAM | — |

## 2. 插件（11 个加载，0 失败）

启动日志 `http server listening (11 plugins ...)`，每个插件 `loadFailedCount=0 registerFailedCount=0`：

```
bdms-manual-board, canvas, context-guardian, deepseek, llama-cpp,
memory-core, openclaw-weixin, session-boundary-guard, skill-workshop,
tavily, wecom-openclaw-plugin
```

- 3 个本地插件（context-guardian 6.0.0 / session-boundary-guard 1.0.0 / bdms-manual-board 1.0.0）均加载成功，仅依赖稳定入口 `openclaw/plugin-sdk/plugin-entry`。
- 3 个本地插件**均未使用**即将弃用的 SDK 方法（已 grep 核实）。
- 升级插件：wecom 2026.9.15→2026.10.30、weixin 2.4.9→2.4.10。

## 3. 重启后日志健康度（21:59 起，233 行）

| 指标 | 值 |
|---|---|
| `belongs to agent` | **0**（隔离修复持续有效） |
| `ERR_MODULE` / Cannot find module | **0** |
| 插件 loadFailed（计数≥1） | **0** |
| 真实 error 级日志 | **0**（grep 命中的 5 条均为 `loadFailedCount=0.0` 字段误匹配） |
| restart-resume | `main resumed=1 skipped=0` |

## 4. LaunchAgent 调度（23 个任务）

- gateway pid 99598 运行中；service-guardian-daemon(pid 1090)、model-scheduling(99777)、auto-recovery(10590)、ledger-view(50665) 等常驻。
- **异常退出码 2 个（均为升级窗口陈旧值，非新故障）**：
  - `ai.openclaw.daily-summary` = 1：12-02 23:50 WS 断连残留，今晚 23:50 自然复验。
  - `ai.openclaw.bdms-accept-8100` = -15：该任务实为长跑服务（pid 15813，12-01 22:32 起跑至今 state=running，8100 HTTP 200），-15 是升级窗口旧实例被 SIGTERM 的陈旧码（runs=3 中一次），当前实例健康。
- 其余 21 任务退出码 0。

## 5. 业务服务端口

| 端口 | 服务 | HTTP |
|---|---|---|
| 18789 | OpenClaw Gateway | 200 🟢 |
| 3000 | model-scheduling proxy | 404（根路径无 handler，服务在线）🟢 |
| 8000 | BDMS web (uvicorn) | 200 🟢 |
| 8100 | BDMS accept | 200 🟢 |
| 8800 | BDMS web 实例 | 200 🟢 |

colima 运行中（macOS Virtualization.Framework，docker runtime，virtiofs）。

## 6. cron（7 个）

session-auto-retry、compaction-gate-fix、quota-restore-check、Memory Dreaming Promotion、workspace-temp-cleanup、daily-inspection-detail、OA 审批流每日对账（P4.4）。升级前后集合无变化。

## 7. 磁盘 / 内存

- 磁盘：926Gi 总量，**可用 209Gi，已用 6%**——充裕。
- 内存：24GB 物理，gateway heap 8GB 上限，当前 RSS ~715MB。

## 8. openclaw doctor 结论

Doctor complete，**全部 advisory，无阻断项**：

1. **Plugin SDK 弃用预警（前瞻）**：`resolveAuthStorePathForDisplay`、`createOpenClawCodingTools`、`ensureAuthProfileStoreWithoutExternalProfiles` 三方法 **2026-12-31 弃用、2027 年 1 月首个稳定版移除**。触发方为内置/官方插件（deepseek 等），本地 3 插件未使用。→ 列入长期 backlog，跟进上游插件更新。
2. 2 个 stale Skill Workshop proposal（gating-filter-hardening、git-index-inventory）update-history 残留 → 下次离线窗口 `doctor --fix` 清理（gateway 运行中不做）。
3. `agents.defaults.sandbox.mode=non-main` 下 sandbox 会话 skill_workshop 不可用 → 设计预期，非缺陷。
4. MEMORY.md / USER.md memory provenance untrusted → 既有隔离设计状态，与本次升级无关。
5. model reasoning hidden（model-scheduling/auto 思考被 reasoning:false 隐藏）→ 已知配置行为。
6. `agent database clean-close receipt: checkpoint-incomplete / active-leases` → info 级，长连接正常持租约，非损坏。

## 9. 待办与复验

| 项 | 处置 | 时机 |
|---|---|---|
| daily-summary 退出码 1 | 等 23:50 自然调度后查日志确认恢复 | 今晚 23:55 自动复验 |
| bdms-accept-8100 -15 | 陈旧码，当前实例健康；下次重启后观察 launchctl 退出码是否归 0 | 下次重启 |
| brew 旧 keg 26.0.0/26.7.0 | `brew cleanup node`（已授权维护操作，择机） | 今晚 |
| stale proposal ×2 | 离线窗口 `doctor --fix` | 下次 gateway 停机 |
| SDK 弃用三方法 | 跟踪上游插件，2026-12 前确认 | 12 月内 |
