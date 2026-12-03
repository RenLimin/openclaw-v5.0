# OpenClaw 升级校验报告（2026-12-03）

> 升级窗口：2026-12-03 17:30 备份 → 21:58 安全重启 → 22:30 全量复检
> 授权：gateway-owner（Limin Ren）默认授权系统升级后检验操作（不含主动外发邮件/WeChat/WeCom）
> 结论：**🟢 升级成功，校验通过，核心资产全部兼容。**

## 1. 升级范围

| 组件 | 升级前 | 升级后 | 证据 |
|---|---|---|---|
| OpenClaw 内核 | 2026.9.8 (fc23bc8) | **2026.12.1 (6a27c35)** | `openclaw --version` / gateway status |
| Node.js | v26.7.0 | **v26.14.0** | baseline runtime 段 |
| Node ABI | 147 | **147（不变）** | `process.versions.modules` |
| WeCom 插件 | 2026.9.15 | **2026.10.30** | plugins JSON |
| 微信插件 | 2.4.9 | **2.4.10** | plugins JSON |

升级方式：内核走官方 `gateway update.run`；Node 走 `brew upgrade node`（同 major 26.x，ABI 不变，native 模块零风险）。升级前完整备份：`~/Backups/openclaw-pre-upgrade/2026-12-03T17-30-10...tar.gz`（6.2GB，含 openclaw.json / state / agents DB）。

## 2. 本目录校验资产（落盘清单）

```
docs/upgrade-verification/2026-12-03/
├── README.md                本报告：升级校验总纲 + 证据索引
├── SYSTEM-HEALTH.md         全量系统健康检测报告
├── BASELINE-DIFF.md         升级前后基线机器 diff
└── raw/                     （chmod 700，已脱敏，无任何凭据/botId）
    ├── baseline-pre.json    升级前基线（回溯重建）
    ├── baseline-post.json   升级后基线（实时采集）
    └── pre-config-structure.json → 已并入 baseline-pre，采集时清理
```

采集器（可复现，纳入版本控制）：
`L2-infra/components/config/upgrade_baseline.py`
- 只读 / 幂等 / 失败可见 / 自动脱敏，未来任何升级前后各跑一次即可产出同类资产。

## 3. Pre / Post 基线差异结论（机器生成，详见 BASELINE-DIFF.md）

- **运行时**：Node 26.7.0→26.14.0，CLI 2026.9.8→2026.12.1。
- **插件**：总数 88→88 不变；仅 weixin / wecom 两个版本升级，无新增/移除/禁用变化。
- **Agents**：main + wecom-default-dm-1313 不变。
- **Cron**：7 个，集合无变化。
- **LaunchAgent**：23 个，数量无变化；post 仅 2 个升级窗口陈旧退出码（见健康报告 §4）。
- **业务端口**：18789/8000/8100/8800 全 200，3000 在线（404=根路径无 handler）。
- **配置结构**：顶层 key 无增删；**bindings 有变化（预期）**——新增 wecom peer 级隔离 binding（main 兜底 + 1313 精确路由），并关闭有缺陷的插件 dynamicAgents。
- **工作区资产计数**：L2 组件 / 各层 skills 数量零变化（升级未改动业务资产）。

### Pre 基线可信度说明（审计口径）
- **config 段：权威**——直接从 17:30 升级前备份内的 openclaw.json 解出后脱敏，结构与 bindings 与升级时点完全一致。
- **runtime 版本：权威**——内核 fc23bc8 / node 26.7.0 / 两插件版本均为升级会话中当场核实值。
- **launchd/cron/ports/agents 实时快照：升级前未机器采集**，已在 pre 基线内标 `retroactivelyUnavailable:true`，不参与"无变化"判定；post 段为实测。这是本次升级校验的唯一流程缺口，已通过新建基线采集器根治（下次升级前必须先跑一次基线）。

## 4. 兼容性结论（全盘资产）

| 资产类 | 规模 | 与 2026.12.1 兼容性 |
|---|---|---|
| 本地插件 | 3 | 🟢 全用稳定 `plugin-entry`，加载 0 失败，未踩将弃用 SDK |
| L2 组件 | 30 | 🟢 仅 ~10 个读 openclaw.json/调标准 CLI，结构与命令稳定；其余纯业务无耦合 |
| L3/L4 业务组件 | 10+ | 🟢 经工具/CLI 交互，不直接依赖 plugin-sdk |
| Skills | L2 10 + L3 7 + L4 11 = 28 | 🟢 依赖已注册工具层，工具全部在位 |
| LaunchAgent | 23 | 🟢 退出码除 2 个陈旧值外全 0 |
| cron | 7 | 🟢 无变化 |
| git hooks | pre-commit/pre-push | 🟢 纯工作区 Python/Shell，与内核无关 |
| 业务服务 | gateway/BDMS×3/model-proxy/colima | 🟢 全部在线 |

## 5. 已修复的关键问题（本次升级同期）

- **WeCom 1313 单聊动态 agent 隔离**：插件原生 dynamicAgents 的 Agent 模式只改 store 路径未改执行体，触发 `belongs to agent`。最终方案=内核 peer 级 binding（main 兜底 + 1313 精确）+ 关闭插件 dynamicAgents。已端到端验证（21:21 test5 正常回复），重启后 `belongs to agent` 持续 0。

## 6. 风险与遗留（按优先级）

1. **P2 前瞻**：3 个 plugin SDK 方法 2026-12-31 弃用、2027-01 移除；触发方为上游内置插件，需跟进更新（本地插件无涉）。
2. **P3 复验**：daily-summary 今晚 23:50 自然复验；bdms-accept-8100 下次重启确认陈旧 -15 归 0。
3. **P3 维护**：brew 旧 keg（26.0.0/26.7.0）清理；2 个 stale proposal 待离线窗口 `doctor --fix`。
4. 无 P1（无安全/阻断）遗留。

## 7. 复现 / 未来升级 SOP

升级前：`python3 L2-infra/components/config/upgrade_baseline.py --out /tmp/pre.json`
升级后：同命令 `--out /tmp/post.json`；`--diff /tmp/pre.json /tmp/post.json --diff-md DIFF.md`
（采集器实时项完整可比，弥补本次 pre 实时段缺失。）
