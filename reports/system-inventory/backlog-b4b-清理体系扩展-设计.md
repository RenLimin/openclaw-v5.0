# B4b 清理体系扩展方案 — 设计文档

> 任务：task-20261229-backlog g6 · 设计：Jerry（无人值守）· 日期：2026-12-30
> 依据：B4a 盘点报告（`reports/system-inventory/backlog-b4-资产盘点.md`）实测数据
> 性质：**设计文档，不删任何文件**。删除执行须 trash + Rex 确认清单（B4 红线）。

## 1. 现状与缺口

**已有 INFRA-CLN-001（workspace-temp-cleanup）**：
- 覆盖：workspace 内 `tmp/ scratch/ analysis_output/ scripts/tmp/`（TTL 7/30 天）+ `.openclaw-temp.json` 登记 + trash 删除（fail-closed）
- **缺口**（B4a 实测，总量 ≈60G 中大头未被覆盖）：
  1. `~/.openclaw/tmp`（529M，262 项，含 126 个 bdms 测试残留）——**在 workspace 之外**，find_root 找不到
  2. `L4-proprietary/components/bdms/{backups,archive,data/*.bak}`（≈27G）——**在 workspace 内但被 `EXCLUDE_DIR_NAMES` 的 `data` 排除 + 无备份 TTL 规则**
  3. `~/.openclaw/data/product-kb-oa-sync/legacy`（1.5G）——workspace 外 + legacy 语义
  4. `analysis_output/ccb_attachments`（2.3G）——workspace 内但属「长期附件缓存」而非 30 天临时
  5. `~/.openclaw/backups`（295M）+ `rewrite-backup-20261028`（286M）——workspace 外历史备份

## 2. 设计目标

- 把清理覆盖面从「workspace 约定目录」扩展到**全机 OpenClaw 数据面**（workspace + ~/.openclaw + bdms 数据面）
- 所有删除**必须 trash 可回滚**（沿用 tempcleanctl fail-closed 原则），批量删前 Rex 确认清单
- 保留现有 tempcleanctl 契约不变，**新增扩展模式**（兼容增量部署）

## 3. 架构：扩展为「tempcleanctl v2 + 外部 roots 配置」

```
tempcleanctl (v2)
├── 现有模式：workspace 约定目录（v1 兼容，不动）
└── 扩展模式：--roots <config.yaml> 多根清理
    ├── root: ~/.openclaw/tmp          # 类别: runtime-tmp, TTL 7d, 排除在役（见 §5）
    ├── root: bdms/{backups,archive,data/*.bak}   # 类别: backup, TTL 90d + keep-last-N
    ├── root: ~/.openclaw/data/product-kb-oa-sync/legacy  # 类别: legacy, TTL 30d
    └── root: analysis_output/ccb_attachments     # 类别: cache, TTL 90d
```

### 3.1 配置 Schema（`cleanup-roots.yaml`）

```yaml
version: 2
roots:
  - path: "~/.openclaw/tmp"
    kind: runtime-tmp
    ttl_days: 7
    exclude_patterns: ["**/openclaw-exec-*.log"]   # 在役日志轮转而非删
    note: "B4a §3：529M / 262 项，含 126 个 bdms 测试残留"
  - path: "L4-proprietary/components/bdms/backups"
    kind: backup
    ttl_days: 90
    keep_latest: 2          # 保留最近 N 份整库备份，防回滚需求
    exclude_patterns: ["**/forecast_uploads_purge_*/**"]
    note: "B4a §2：9.5G，pre_* 整库快照"
  - path: "L4-proprietary/components/bdms/archive"
    kind: backup
    ttl_days: 90
    keep_latest: 1
    note: "B4a §2：6.8G，202610~202612 重载前备份"
  - path: "L4-proprietary/components/bdms/data"
    kind: backup-db
    ttl_days: 90
    keep_latest: 2
    file_patterns: ["*.bak*"]   # 只匹配 .bak 系列，绝不动 bdms.db/revenue.db 主库
    note: "B4a §2：17 份 .bak ≈11G"
  - path: "~/.openclaw/data/product-kb-oa-sync/legacy"
    kind: legacy
    ttl_days: 30
    note: "B4a §5：1.5G legacy 同步数据"
  - path: "analysis_output/ccb_attachments"
    kind: cache
    ttl_days: 90
    note: "B4a §4：2.3G 建行附件缓存"
```

### 3.2 新增规则语义

| 规则 | 语义 | 实现要点 |
|---|---|---|
| `keep_latest` | 备份类：按 mtime 降序保留最近 N 份，其余按 TTL 判定 | 目录内 `*.db*` / `backup_*` 模式；先 sort 再计数 |
| `file_patterns` | 只匹配模式内文件（如 `*.bak*`），**主库文件白名单保护** | bdms.db / revenue.db / *.db-shm / *.db-wal 永不匹配 |
| `exclude_patterns` | glob 排除（如 forecast_uploads_purge 保留） | 复用现有 EXCLUDE 语义 |
| 跨根路径保护 | 每个 root 独立判定，路径必须在 root 内 | 沿用 `候选路径必须在 --root 之内` 约束 |

### 3.3 删除执行（与 v1 相同铁律）

```
verify trash → 逐候选 trash → manifest 记录（时间/源→目标/大小/sha256）→ 汇总 announce
绝无 rm / rmtree / os.remove；dry-run 默认；--apply 需 --yes
```

## 4. 与 B4a 盘点报告对齐（可回收量估算）

| 目标 | B4a 实测 | 扩展后 TTL 可回收 | 备注 |
|---|---|---|---|
| ~/.openclaw/tmp | 529M | ~450M（排除 exec 日志） | 126 bdms 测试目录全清 |
| bdms backups/ | 9.5G | ~7.5G（keep 2） | pre_purge/pre_cleanup 20261214 已过 2 周 |
| bdms archive/ | 6.8G | ~6.3G（keep 1） | 202610 系 2 个月+ |
| bdms data/*.bak | ≈11G | ~9.5G（keep 2） | 20261119 前快照 |
| product-kb legacy | 1.5G | 1.5G | legacy 语义 |
| ccb_attachments | 2.3G | 2.3G（90 天 TTL） | 若仍在役可延长 |
| **合计** | | **≈27.5G** | 保守估算（TTL 到期后） |

> 注：`.git` 1.8G→133M 已由 g5 完成，不在本方案范围。

## 5. 安全护栏（红线映射）

1. **trash 前置**：任何 root 删除前 `verify` trash 可用，缺失即 abort（fail-closed，与 v1 相同）
2. **主库保护**：bdms data root 仅匹配 `*.bak*` 文件模式；`bdms.db`/`revenue.db`/WAL/SHM 硬编码排除（白名单式，非黑名单）
3. **批量删前确认**：`clean --apply` 先输出删除清单，**Rex 确认后才真正 trash**（B4 红线：外向副作用须 Rex 确认）
4. **可回滚**：trash 即回滚路径；manifest.json 全程登记 sha256，可恢复
5. **并行会话保护**：bdms 采集层（task-20261230-m1-collector）建设中，**其数据面目录加入 exclude**，收敛前不纳入清理
6. **不做的事**：不 rewrite git 历史、不 rm、不触碰在役数据源（chrome-profiles/oa_exports/ones_exports/sdcbank-contracts）

## 6. 实施建议（后续任务卡，非本 g 范围）

- **Phase 1**：tempcleanctl v2 扩展（`--roots` 配置 + keep_latest/file_patterns 规则 + 测试）
- **Phase 2**：`cleanup-roots.yaml` 落地 + 接入 scheduler-guard manifest（scheduling: scheduled）
- **Phase 3**：Rex 确认清单 → 首轮 trash → du 前后对比验收（对齐 B4a §8 快照基线）

## 7. 验收标准（对齐总清单 B4）

- 清理前后 `du` 对比 + 释放量统计（目标 ≥25G）
- 零误删：删前 trash 可恢复 + manifest 可审计
- 主库 bdms.db 哈希不变；在役数据源目录零改动

---
*本文档为设计稿；删除动作属外向副作用，严格执行「trash + Rex 确认清单」红线。*
