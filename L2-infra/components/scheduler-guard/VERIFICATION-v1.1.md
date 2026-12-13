# VERIFICATION-v1.1 — 调度意图声明与双向对账（根治「建了没接线」）

> 验收日期：2026-12-01
> 设计依据：`DESIGN-v1.1-schedule-intent.md`（业界 drift reconciliation 范式）
> 前置：v1.0 孤儿检测（commit 016cea7）堵「有 plist 但没登记」；本版堵另一半盲区

> **版本**: 1.1 · **变更历史**:
> - 2026-12-13 · 1.1 · P8 版本治理回填（内容不变）


## 验收结论：✅ 通过

「完全没 plist 且没登记」的组件不再隐身——registry 新增调度意图声明维度，
scheduler-guard 新增反向对账 `find_unwired_intents()`，新增资产提交时必须显式表态。

## 验收项逐条（对照 DESIGN §4）

| # | 标准 | 结果 | 证据 |
|---|---|---|---|
| A1 | `scheduling` 三态解析：合法保留、非法/缺失归一 on_demand、显式键可区分 | ✅ | `test_scheduling_parse_and_normalize`；实载 85 条，8 条 scheduled 全 explicit |
| A2 | 新增资产缺 `scheduling:` 键 → `--require-scheduling` 阻断 rc=1；显式任一态通过 | ✅ | `test_lifecycle_requires_scheduling_for_new_assets`（三态逐一验证） |
| A3 | `scheduling: scheduled` 但 manifest 无接线/plist 未加载 → `intent_not_wired` 且阻断 | ✅ | `test_declared_scheduled_but_no_manifest_entry` / `test_manifest_entry_but_plist_not_loaded` / `test_manifest_entry_but_no_plist_at_all` |
| A4 | 干净态：8 个 scheduled 能力全部实测接线 → audit 无 unwired，JSON 含 `unwired_intents` | ✅ | 真实 `audit.py --json`：total=21 scheduled=20 orphans=0 **unwired=0** |
| A5 | 回归历史事故：摘掉接线立刻变红；恢复变绿 | ✅ | 真实演练（临时 registry 声明 ghost-gate scheduled、无 manifest 条目）→ **audit 退出码 1** + `intent_not_wired`；恢复后全绿 |
| A6 | v1.0 孤儿检测/卫生检查/registry 既有测试无回归 | ✅ | scheduler-guard 21 passed（12 既有 + 9 新增）；registry 调度 3 passed（另 3 个失败为并行会话 capability-router 残留，非本版引入，已核 diff） |
| A7 | registry `--validate` entry 路径全绿；资产清单重生成无降级 | ✅ | 见下方实测 |

## 实测记录

```
scheduler-guard 测试: 21 passed in 0.29s（含 test_schedule_intent.py 9 用例）
registry 调度测试:    3 passed（test_capability_registry.py -k scheduling）
audit.py --json:      total=21 | scheduled=20 | unscheduled=0 | inconsistent=0
                      hygiene=0 | orphan_scripts=0 | unwired_intents=0
A5 演练:              临时 registry 声明 ghost-gate scheduled（无接线）
                      → audit 退出码 1，报 intent_not_wired（与事故同形态）
```

## 回填口径（DESIGN §3.4，仅实测已接线才贴标）

8 个组件能力显式 `scheduling: scheduled`（manifest + launchd 双重实测）：
`backup` · `context-management` · `model-scheduling` · `observability` ·
`session-recovery` · `maintenance` · `scheduler-guard` · `memory-promotion-gate`

其余 49 个组件能力保持缺省（=on_demand，非阻断）。**未凭文档关键词给任何能力贴标**
（原型实测 32 个信号命中中 23 个是叙述性误报——关键词推断不可靠，见 DESIGN §1）。

## 残余边界（如实披露）

- `L2-infra/scripts/` 松散脚本（scan_errors / system_full_audit / scheduling_health_check）
  非 registry 能力，继续只走 manifest 审计（不在本对账范围，属正确分层）。
- `event` 态能力不建独立接线核验（插件/automation 生命周期自理，本版只占语义位）。
- 不做自动 reconcile（检测阻断，不自动 bootstrap plist——调度变更需人工知情）。
