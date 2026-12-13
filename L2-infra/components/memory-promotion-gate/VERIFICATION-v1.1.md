# VERIFICATION-v1.1 — recalls 复用硬门槛 + 存量未召回清洗

> 验收日期：2026-12-01
> 设计依据：`DESIGN-v1.1-recall-gate.md`（业界 MemoryOS heat-score / MemGPT 检索驱动 / reconsolidation）
> 触发：首轮 33 条晋升 recalls 全 0、同分 0.3269，含 4 条会话元数据噪音 + 18 条一次性流水

> **版本**: 1.1 · **变更历史**:
> - 2026-12-13 · 1.1 · P8 版本治理回填（内容不变）


## 验收结论：✅ 通过

长期记忆从「够老就留下」改为「被真实复用才留下」。新噪音路径（会话元数据靠
token-overlap 刷召回）在建设中被一并发现并堵死。

## 验收项逐条（对照 DESIGN §4）

| # | 标准 | 结果 | 证据 |
|---|---|---|---|
| B1 | recalls=0 即使 score≥阈/days 足也不晋升，标 `no_recalls` | ✅ | `test_zero_recalls_blocked_even_when_score_passes`、`test_mixed_batch_zero_recalls_does_not_hitchhike` |
| B2 | recalls≥1 且其余达标正常晋升；fail-closed/幂等无回归 | ✅ | `test_recalls_above_one_promotes`；既有 17 用例全过 |
| B3 | purge dry-run 不写盘；apply 仅删 recalls<min 块，保留 ≥min | ✅ | `test_purge_dry_run_does_not_write` / `test_purge_apply_removes_only_unrecalled` |
| B4 | purge 不碰非 dream-promoted 正文；空章节清理 | ✅ | `test_purge_removes_empty_section_header`；真实 diff 仅折叠 2 空行 |
| B5 | purge 幂等（二次 0 removed） | ✅ | `test_purge_idempotent` + 真实二次运行 0 |
| B6 | 真实 MEMORY.md 36→3，被删源文件仍在 | ✅ | 见下方实测 |
| B7 | `--allow-unrecalled` 逃生门恢复旧行为 | ✅ | `test_allow_unrecalled_escape_hatch`、`test_purge_keeps_all_when_threshold_zero` |
| 附加 | 会话元数据靠 overlap 刷 recalls 仍判噪 | ✅ | `test_session_metadata_is_noise_even_with_recalls`（参数化 3 例） |

## 实测记录

```
测试：31 passed（既有 17 + 新增 14）
清洗：purge --apply  dream-promoted 标记 36 → 3；章节 2 → 1（空节折叠）
      保留 fp：d69b970aee4b(r=2) / f0137cae9d69(r=1) / 69e867567167(r=1)
      二次 apply：移除 0（幂等）
安全：非晋升正文 diff 仅 66,67 两空行折叠；被删 33 条 evidence 源文件全部存在
      （抽查 memory/2026-09-14/09-19/09-20/09-30/10-02-2114/10-27.md 均在）
门槛：真实 dry-run would_promote=38，blocked_no_recalls=6395，
      blocked_no_threshold=255，pending_review(high-risk)=320
      would_promote 中 Session 元数据行 = 0（新噪音规则生效前为 4）
备份：清洗前 MEMORY.md 备份于 /tmp/MEMORY.md.bak.1796105713
```

## 变更摘要

- `promote.py`
  - `build_plan()`：新增 `min_recalls` 硬门槛（默认 1），recalls 不足进 blocked 标 `no_recalls`；
    blocked 细分 `noise` / `no_recalls` / `below_threshold`
  - 新增 `purge_unrecalled()`：逐行锚定（不用跨行非贪婪正则），仅删未召回晋升块 + 空章节
  - `NOISE_PATTERNS` 增补会话元数据行（Session: 时间戳 / Session Key/ID / Source / 时区）
  - CLI：`--min-recalls` / `--allow-unrecalled` / `--purge-unrecalled`；报告新增 `blocked_no_recalls`
- `tests/test_recall_gate.py`：14 新用例

## 取舍与边界

- 阈值先取 recalls≥1 止血（当前仅 3 条 ≥1）；保留 `--min-recalls` 可调，未来可收紧到 2。
- 被 purge 的条目**不删源记忆**（memory/*.md 与 scores.json 不动），未来被召回会重新晋升。
- 不引入 LLM 重要性复审——确定性、可离线、可测试优先。
- 残余：255 条「有召回但分数/days 暂不足」继续在候选池等待累积，符合设计（非缺陷）。
