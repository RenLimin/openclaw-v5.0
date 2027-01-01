# v8.0 迁移 W0 基线冻结（2027-01-01 23:55）

## 冻结内容（BUILD 前状态快照）

| 项 | 冻结值（实测） |
|---|---|
| git HEAD | 755a3d1c9fa6004ea33d65028733738330b5599b |
| registry entry | 116（L2 63 / L3 16 / L4 37） |
| registry lifecycle | stable 106 / deprecated 8 / draft 2 / archived 0 |
| 组件目录 | L2 30 / L3 9（含 finance_engine symlink）/ L4 11 |
| 层内 skills | 32（L2 13 / L3 8 / L4 11） |
| asset_gate 门 | 15 门 |
| ADR | 41 文件 / 40 编号 |
| docs/architecture 生产 | 00-system-architecture.md（v7.3，1568 行）+ 61 项 |
| OpenClaw 版本 | 2026.12.1 (6a27c35) |

## v7.3 标记

- v7.3 现版本：`docs/architecture/00-system-architecture.md`（2027-01-01 14:05 最后修改，1568 行）
- 处置：**保留为历史基线 + 迁移指针**（W6 加指针，不删不改内容）

## W0 交付

- 本文件：`tasks/in-progress/task-20270101-001/research/10-w0-baseline.md`
- 基线 commit：见 git HEAD

## 快照命令（可复核）

```
python3 L2-infra/components/config/capability-registry/capability_registry.py --list --json
ls -d L2-infra/components/*/ | wc -l
ls -d L3-business/components/*/ | wc -l
ls -d L4-proprietary/components/*/ | wc -l
ls docs/architecture/adr/ | wc -l
```
