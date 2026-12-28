# DESIGN-CHANGE scheduler-guard-last-exit-probe-v1.0

| 项 | 值 |
|---|---|
| 类型 | DESIGN-CHANGE（对 scheduler-guard audit 的门禁增强） |
| 作者 | Jerry |
| 日期 | 2026-12-28 |
| 拍板依据 | Limin Ren 2026-12-28「同意，继续」+ 授权收尾自查可优化项 |
| 关联 | scheduler-guard DESIGN-v1.1（find_unwired_intents）、AGENTS「定时任务接线红线」 |

## 1. 问题（oa-sync 收尾自查暴露的审计盲区）

`ai.openclaw.oa-sync` 被 launchd 加载（plist 在、manifest 登记），scheduler-guard
的 `find_unwired_intents` 与一致性检查**均判绿**——但任务实际每天 exit 1
（先占位符崩溃、后 embedding 缺口）。scheduler-guard **只验「是否加载/登记」，不验「上次退出码」**，
故「假接线」长期不可见。这正是 AGENTS 红线点名要防的「看似已交付、实际哑资产」。

## 2. 目标

给 scheduler-guard 增加「已加载但上次退出码非 0」的巡检，把假接线从「不可见」变「阻断」。

## 3. 方案

- `get_loaded_jobs()` 已返回 `last_exit`（audit.py），无需改签名。
- 新增 `find_failed_jobs(manifest, loaded) -> list[dict]`：
  - 遍历 manifest `status: scheduled` 条目，定位其 plist → launchctl label。
  - 若该 job 已加载且 `last_exit != "0"` → 报 `kind: job_failed`，detail 含 label/last_exit。
- `audit()` 汇总 `failed_jobs` 计数并纳入 `blocking`（有问题即非零退出）。
- 输出段新增「⚠️ 已加载但上次退出码非 0」。

### 关键口径（防误报）
- **仅对 `status: scheduled` 条目**检测 last_exit；手动/unscheduled 不查。
- `last_exit` 为 `-`（未运行过，如 RunAtLoad=false 且未触发）**不报**。
- 不自动重试/重启（scheduler-guard 只做审计，修复动作留给 owner）。
- 退出码非 0 一律报（含 1/2/非零），因已加载却非 0 即异常。

## 4. 验收标准

- [ ] 单测：scheduled 条目 + loaded + last_exit=1 → 报 job_failed。
- [ ] 单测：scheduled + loaded + last_exit=0 → 干净。
- [ ] 单测：scheduled + loaded + last_exit=-（未运行）→ 不报。
- [ ] 单测：unscheduled 条目即便有 job last_exit=1 → 不报（口径只查 scheduled）。
- [ ] audit() blocking 计入 failed_jobs；--json 输出含 failed_jobs。
- [ ] 现有 test_orphan_scripts / test_schedule_intent / test_plist_hygiene 全绿。

## 5. 影响面

- 改动：`audit.py`（+find_failed_jobs +汇总+输出+blocking）、`tests/test_last_exit.py`（新）。
- 不改：manifest/plist/registry、其他组件。
- 上线后预期：oa-sync（修复前）会被该门禁捕获——正是设计目的。

---

## 7. 口径修订（真实 audit 验证后，2026-12-28）

初版把 `service-guardian-daemon`（KeepAlive 常驻，当前正跑 PID 32810）的 `last_exit=143`
误报为故障——143=SIGTERM 是常驻 daemon 被重启时的正常退出。门禁一上线就误报常驻服务，
会被 `--no-verify` 绕过，失去权威性。

**修订口径**：仅报 **pid="-"（launchd 未在运行该 job）且 last_exit 非 0 非 "-"**。
即「本应运行却已死并带非零码」才算假接线；正在运行（pid 非 "-"）的 job 不查其遗留退出码。

**修订后真实 audit 命中**（对照修订前 4 个）：
- ✅ 保留：`ai.openclaw.oa-sync`(1)、`ai.openclaw.scheduler-guard`(1)、`com.bdms.bclass-daily`(2)
- ✅ 排除：`ai.openclaw.service-guardian-daemon`(143) —— 误报已消除
