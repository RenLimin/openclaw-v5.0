# B4 清理执行报告（Rex 授权 2026-12-30 00:18）

> 授权：「89GB 实际删除清单：非 BDMS 系统相关的，都可以删除」
> 方式：**全部 trash 软删除（~/.trash 可恢复），绝不 rm**
> 时间：2026-12-30 00:21–00:47

## 结果

| 项 | 清理前 | 清理后 | 释放 |
|---|---|---|---|
| `~/.openclaw/tmp` | 35 GB | **529 MB** | **~34.5 GB** |
| `~/.openclaw/backups/douyin_output-cleanup-20260906` | 2.4 GB | 删除 | 2.4 GB |
| `~/.openclaw/backups/workspace-cleanup-20260904` | 57 MB | 删除 | 57 MB |
| `~/.openclaw/backups/o6-feedback-20261218-112612` | 1.4 MB | 删除 | 1.4 MB |
| **合计** | | | **~37 GB** |

## 删除明细（tmp，全部 trash）

- `tmp*`（tempfile 残留）~2203 项 → 22 GB
- `pytest-of-bangcle` → 4.7 GB
- `openclaw-git-backup-*`（9 月）→ 3.2 GB
- `playwright-artifacts-*` / `playwright-pytest-*` → 732 MB
- `mat-debug-*.log`（0B 空日志）+ `openclaw-exec/web-fetch/tool-result-*.log` → 数百个
- `ra_p2_*`（12 月 1 日前陈旧）51 项 → ~4 GB
- `tt-int-*` / `fin-dash-test-*` / `openpyxl.*` / `selenium-manager*` / `safeidx.*` 等测试残留

## 保护（未删，实测完好）

- `node-compile-cache`（41M，OpenClaw 运行时活跃缓存）
- `agent-git` / `openclaw-501` / `plugin-captures` / `oc-br-*`（Gateway 进程 91731/91828 打开中）
- `bdms*`（86M，BDMS 相关，按授权保留）
- `~/.openclaw/backups` 其余历史备份（备份本身是保险）
- `analysis_output`（合同解析正式输出目录，有业务价值）
- `webdisk-kb-capture/downloads`（产品资料采集，有业务价值）
- `~/.openclaw/data/product-kb-oa-sync`（组件引用，有业务价值）

## 验证

- 删除后 Gateway 进程（91731/91828）健康，无异常
- 全部经 `/usr/bin/trash`（跨卷移动），`~/.trash` 可恢复
- 脚本：`L2-infra/components/workspace-temp-cleanup/scripts/backlog-clean-b4.sh`（幂等，可重跑）

## 未做（需单独授权）

- `analysis_output` 内部过期子项（ccb_attachments 2.3G 等）——业务产物，未动
- `~/.openclaw/backups` 更早备份（memory-ms-agents 182M / launchagents 等）——备份保险，未动
- BDMS 三目录（data 28G / backups 9.5G / archive 6.8G）——按授权保留
