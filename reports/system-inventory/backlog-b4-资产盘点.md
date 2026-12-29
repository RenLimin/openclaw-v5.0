# B4a 全局临时/备份资产只读盘点报告

> 任务：task-20261229-backlog g4 · 执行：Jerry（无人值守）· 时点：2026-12-30 00:30 (+08:00)
> 口径：只读（du/ls/git 查询），**未删除/未移动任何文件**；删除属 B4 后续阶段，须 trash + Rex 确认清单。

## 1. 总量概览

| 区域 | 大小 | 说明 |
|---|---|---|
| `~/.openclaw/workspace/.git` | **1.8G** | 版本库（含 unreachable 大 blob，见 §6） |
| `~/.openclaw/workspace/L4-proprietary/components/bdms` | **45G** | 其中 data 28G / backups 9.5G / archive 6.8G |
| `~/.openclaw/workspace/analysis_output` | **2.4G** | ccb_attachments 2.3G 为主 |
| `~/.openclaw/data` | **4.3G** | product-kb-oa-sync 1.5G / chrome-profiles 964M / oa_exports 648M / ones_exports 516M / sdcbank 506M |
| `~/.openclaw/tmp` | **529M** | 262 项，bdms 测试目录 126 个 |
| `~/.openclaw/workspace/tmp` | **377M** | cust-scan 316M / oa-pif 41M |
| `~/.openclaw/workspace/L2-infra` | **571M** | ai-knowledge-base（含 .venv）437M |
| `~/.openclaw/workspace/L3-business` | **3.2G** | node_modules 等 |
| `~/.openclaw/backups` | **295M** | memory-ms-agents 182M / kb-reconciliation 58M |
| `~/.openclaw/rewrite-backup-20261028` | **286M** | 历史重写备份 |

**总计 ≈ 60G（bdms 45G + .git 1.8G + data 4.3G + analysis_output 2.4G + L3 3.2G + 其余 ≈ 4G）**
（注：CONTEXT.md 预估 89GB 含旧口径，实测 60G；差异主要因 bdms backups 部分此前已清理）

## 2. bdms 组件（45G，最大头）

| 子目录 | 大小 | 构成 | 可删性评估 |
|---|---|---|---|
| `data/` | 28G | 主库 bdms.db 1.9G + **17 个 .bak 备份**（202610~202612，单份 400M~1.8G，合计 ≈11G）+ forecast_uploads 3.9G（408 文件）+ revenue.db 1.2G + data/backups 8.9G | .bak 系列可 trash（多为阶段性快照）；forecast_uploads 需确认是否仍被引用 |
| `backups/` | 9.5G | 5 个 1.7~1.8G 的 pre_* 整库备份 + forecast_uploads_purge_20261214 2.3G + purged_exports 97M | pre_purge/pre_cleanup 已过 2 周，可 trash（先确认无回滚需求） |
| `archive/` | 6.8G | backup_20261212 2.2G / backup_20261018 2.0G / backup_20261014 896M / backup_20261210 2 个 1G 级 / 其余 280M~152M | 202610 系已 2 个月+，可 trash；202612 系最近一次全量重载前备份，保留 1 份即可 |
| `output/` | 38M | xlsx 导出 + cockpit-visual | 保留（在役产物） |
| `tmp/` | 8.7M | 临时 | 可清 |
| `raw_data_202606/` | 24M | 202606 原始导入 | 保留备查 |

**git 状态**：data/backups、data/forecast_uploads、data/*.db 均已被 `.gitignore` 忽略（git check-ignore 确认），不在版本库内；删除不影响 git。

## 3. ~/.openclaw/tmp（529M，262 项）

| 构成 | 大小 | 说明 |
|---|---|---|
| bdms_test_*/bdms_e2e_* | **126 个目录** ≈ 87MB（单目录 ≤1M，多为 pytest 临时数据） | 测试残留，可整体 trash（有 126 个同名模式） |
| ra_colchk_1ugdssj6 | 128M | 确收校验临时 db（x.db） |
| plugin-captures | 92M | 插件抓包缓存 |
| openpyxl.* | 72M | openpyxl 临时目录 |
| openclaw-exec-*.log | 64M | exec 工具日志（含 1 个 64M 大日志） |
| node-compile-cache | 41M | node 编译缓存 |
| playwright_chromiumdev_profile-* | 多个 6.8M | playwright 临时 profile |

**可删性**：全部为临时/缓存性质，可 trash；openclaw-exec 日志如仍有最近条目可先轮转。

## 4. workspace 内临时目录

| 目录 | 大小 | 说明 |
|---|---|---|
| `tmp/cust-scan` | 316M | 客户扫描产物 |
| `tmp/oa-pif` | 41M | OA PIF 相关 |
| `tmp/oa-757` 等 | ~12M | OA 临时 |
| `tmp-ui/v5cmp` | 9.9M | UI 原型 |
| `analysis_output/ccb_attachments` | **2.3G** | 建行附件（gitignored） |
| `backups/`（workspace） | 4.7M | 已很小 |
| `recovered/` | 1.4M | 恢复文件 |

## 5. ~/.openclaw/data（4.3G）

| 目录 | 大小 | 说明 |
|---|---|---|
| product-kb-oa-sync | 1.5G | **legacy 1.5G**（旧同步数据，gitignored） |
| chrome-profiles | 964M | 浏览器 profile（在役，勿动） |
| oa_exports | 648M | OA 导出（在役数据源） |
| ones_exports | 516M | ONES 导出（在役数据源） |
| sdcbank-contracts | 506M | 合同原始文件（raw 488M，在役） |
| 其余 | ~100M | db/cookies/报告等 |

**可删性**：product-kb-oa-sync/legacy 1.5G 为最明确的可 trash 项（legacy 语义）；chrome-profiles/oa_exports/ones_exports/sdcbank 均属在役数据，不动。

## 6. .git 大对象（1.8G，g5 预处理分析）

- `size-pack 1.67 GiB`，**unreachable objects 800 个**，其中：
  - 866MB blob（aa784110…）：**unreachable**（fsck 确认，不在任何 ref 上）→ **可被 gc --prune 清理**
  - 565MB blob（84a9f40c…）：可压缩至 253M（delta）
- 保守估算：`git gc --aggressive --prune=now` 后可释放 **800MB~1.2GB**（取决于 delta 压缩率与 unreachable 回收）
- 风险：0（不 rewrite 历史、不 push、不删 ref；仅压缩/回收 unreachable 对象）

## 7. 结论与建议（只读，不执行删除）

**可 trash 候选（合计 ≈ 30G）**：
1. bdms `backups/` + `archive/` 202610~202612 旧快照（≈16G，保留最近 1 份 20261212）
2. bdms `data/*.bak` 17 份（≈11G，保留最近 2 份 + revenue.db）
3. `~/.openclaw/tmp/bdms_test_*/bdms_e2e_*` 126 目录（≈87MB，测试残留全清）
4. `analysis_output/ccb_attachments`（2.3G，gitignored）
5. `~/.openclaw/data/product-kb-oa-sync/legacy`（1.5G）
6. `~/.openclaw/tmp` 各临时项（≈400M）

**执行方式（B4b 设计 g6 承接）**：一律先 trash（可回滚）→ 出清单 → Rex 确认 → 再删。本报告**未执行任何删除**。

## 8. 快照时点声明

- 本报告基于 2026-12-30 00:30 的 du/ls/git 实测；bdms 为「建设中」动态资产（采集层任务卡 task-20261230-m1-collector 已建），绑定度/计数结论在采集层收敛后需复核。
- git 状态：工作树仅 2 个 owner 的 20261218 交付报告未跟踪（红线，未提交）。
