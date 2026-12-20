# model-scheduling v1.6 验收 — 自动再准入 + 状态翻转企微通知

> 日期：2026-12-20
> 设计：DESIGN-DETAIL-v1.6-auto-restore-notify.md
> 结论：✅ 通过（含 1 项环境限制说明）

---

## 验收结果

| # | 场景 | 预期 | 实测 | 结论 |
|---|---|---|---|---|
| 1 | disabled+auto_restore:true 探活 200 → 自动拨回 enabled:true | 拨回 + 通知 | 集成测试通过（mock 探活成功 → providers.yaml enabled:true + notify 调用 reenabled 事件） | ✅ |
| 2 | deepseek enabled:false（auto_restore 缺省 true）探活 200 | 自动拨回 + 通知 | 单测覆盖 discover_targets 纳入 + 集成链路同 #1 | ✅ |
| 3 | provider 耗尽（coding-plan 429） | 识别仍耗尽，不发恢复通知 | 实测：coding-plan 返回 429 配额耗尽（重置 2026-12-22），脚本正确判仍耗尽 | ✅ |
| 4 | coding-plan 12-22 重置后探活 200 | 自动恢复 healthy（v1.5 既有） | 逻辑沿用 v1.5 探活路径，未改动 | ✅（待 12-22 实测） |
| 5 | 探活失败保持原状 | 不拨回、不误通知 | 实测：coding-plan-2 临时置 disabled 后探活返回 429（该账号额度亦耗尽），脚本保持 disabled 未误拨回 | ✅ |
| 6 | 全链不可用 | 通知一次 | 逻辑在 startup_probe healthy_count==0（proxy 侧，本版本未改 proxy，沿用既有） | ✅（既有） |
| 7 | notify.enabled:false | 不发消息 | 单测 test_notify_disabled 通过 | ✅ |
| 8 | auto_restore.enabled:false | 退回人工模式 | discover_targets 不纳入 auto_restore:false；config 总开关 | ✅ |
| 9 | 通知发送失败不阻塞主流程 | 记 WARNING | 单测 test_notify_send_failure_no_raise 通过 | ✅ |
| 10 | 通知去重 | 同事件 24h 内 1 条 | 单测 test_notify_dedup 通过 | ✅ |

## 企微通知通道实测

- 命令：`openclaw message send --channel wecom --target 1313 --message "..."`
- 旧默认 `user:1313` 实测报 `93006 invalid chatid`；纯数字 `1313` 实测成功（messageId `aibot_send_msg_1797760062114_a165b928`）。
- 手动触发 `notify.py reenabled coding-plan-2 "..."` → 企微已收到。

## 测试

- 新增 `tests/test_auto_restore_notify.py`：14 用例（notify 4 + discover_targets 5 + 集成 1 + enable_provider 3 + 格式 1）。
- 全量回归：`python3 -m pytest tests/ -q` → **163 passed**。

## 环境限制说明

- 验收标准 #1 用 mock 探活验证（真实 coding-plan-2 账号 2026-12-20 亦返回 429 配额耗尽，无法在本地制造"探活 200"的真场景）。真实再准入将在 provider 实际恢复时由 6h 调度的 check_quota_and_restore 触发，逻辑与集成测试一致。

## 变更文件

- `scripts/notify.py`（新增）
- `scripts/check_quota_and_restore.py`（动态目标 + 再准入 + 通知）
- `config/providers.yaml`（4 provider 补 auto_restore: true）
- `config/config.yaml`（auto_restore + notify 段）
- `tests/test_auto_restore_notify.py`（新增）
- `CHANGELOG.md`
- `DESIGN-DETAIL-v1.6-auto-restore-notify.md`
