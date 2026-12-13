# 文档归档区（docs-archive）

> 用途：系统资产升级主版本时，旧版设计文档的归档存放。
> 工具：`L2-infra/scripts/archive_doc.py`
> 清单：`archive_manifest.json`

## 归档规则

- 归档的是**旧版本设计文档**（如 DESIGN-v1.0.md 升级到 v2.0 后，v1.0 原件移入此处）
- 目录结构与 workspace 内原始路径一致（按相对路径还原）
- 记录在 `archive_manifest.json`：文件路径、版本号、归档日期、原因
- 幂等：同文件同版本不重复归档
- 归档文档**只读参考**，不再参与能力注册、版本校验、资产清单

## 使用

```bash
# dry-run 预览
python3 L2-infra/scripts/archive_doc.py L2-infra/components/backup/DESIGN-v1.0.md --reason "升级到v2.0"

# 执行归档
python3 L2-infra/scripts/archive_doc.py L2-infra/components/backup/DESIGN-v1.0.md --reason "升级到v2.0" --apply

# 查看归档记录
python3 L2-infra/scripts/archive_doc.py --list
```

## 与 backups/ 其他目录的区别

- `backups/docs-archive/` ← 设计文档旧版本归档（治理产物，结构化）
- `backups/historical/` ← 历史整仓快照（大颗粒）
- `backups/<业务>-legacy-<日期>/` ← 业务系统迁移留存（一次性）
- `backups/audit-remediation-*/` ← 审计修复前的临时备份（可清理）
