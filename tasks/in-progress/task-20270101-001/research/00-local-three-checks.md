# 本地三查笔记（FDE DISCOVERY 第 1 查：系统架构 + 第 2 查：官方文档 + 第 3 查：现有资产）

> 2027-01-01，main-agent 本地核查。4 路外部调研报告同目录 01~04。

## 一、官方已有的可移植能力（OpenClaw 本机版本，docs 镜像核实）

来源：`/opt/homebrew/lib/node_modules/openclaw/docs/`

| 能力 | CLI | 覆盖什么 | 边界 |
|---|---|---|---|
| 全量归档 | `openclaw backup create [--verify] [--output] [--only-config] [--no-include-workspace]` | state 目录（config + SQLite + credentials/ + sessions）+ workspace；tar.gz + manifest.json | 不含 plugin node_modules（恢复后需重装）；WhatsApp ratchet 类凭据回滚可能需重连 |
| 归档恢复 | `openclaw backup restore <archive> --target <fresh-dir>` | 恢复到**全新空目录**，拒绝原地恢复、无 --force | **激活是离线人工步骤**：停 gateway → 移到位/设 OPENCLAW_STATE_DIR → doctor → restart |
| 异地备份 | `openclaw backup create --to <storage>` + retention（daily/weekly/monthly） | filesystem/Cloudflare R2，加密、namespace 所有权声明 | 需先 storage init + test |
| DB 版本化 | `openclaw backup git init/create --all --push` | SQLite 逐表 JSONL 入 git；可 --exclude-secrets | 备份仓必须私有 |
| 跨系统**迁入** | `openclaw migrate list/plan/apply claude|codex|hermes` | 从 Claude Code / Codex / Hermes 导入 config/MCP/skills/memory/凭据（预览优先、dry-run、冲突拒绝、apply 前自动备份） | 方向是「别的 agent → OpenClaw」；**没有**「OpenClaw A 机 → B 机」的对等 migrate |
| 换机官方路径 | docs/install/migrating.md「Move OpenClaw to a new machine」 | 停 gateway → backup --verify → 新机装 CLI → 传 tarball → restore 到 staging → 按 manifest 归位 → doctor → restart → 验证清单 | 手工步骤多；workspace 与 state 两个世界靠人对齐 |
| 健康检查 | `openclaw doctor` | 迁移后配置迁移/服务修复；14 天无成功备份会提示 | 只读+修复建议 |

**关键事实**：官方把「复制」原语（backup/restore/migrate/doctor）给齐了，但**「复制一整套 Jerry 系统」的编排层（workspace git 仓 + state + launchd + 凭据 + 新机引导 + 验收）官方不提供**——这正是本系统自建层的价值空间。

## 二、本系统已有的可移植资产（registry + 仓内核查）

1. **L2 backup 组件**（`L2-infra/components/backup/`，5 件套齐全：PRD/DESIGN-OUTLINE/DETAIL/OPERATIONS/VERIFICATION）
   - --daily：SQLite 快照（gateway 运行时可做）+ workspace 敏感内容 AES-256-CBC 加密备份
   - --full：封装官方全量备份
   - --verify：解密 + SQLite 完整性
   - 密钥分离 `~/.openclaw/secrets/backup.key`（600），默认保留 14 份
2. **L0 安装层**（`L0-install/`）：DESIGN.md + installer/ + contract/ + registry/ + manifest/
   - manifest：`system-assets.yaml`（系统资产声明，gen_asset_inventory.py 消费）、`deployment-map.yaml`
3. **配置治理**：config.sh（audit/snapshot/diff/apply/probe，脱敏快照入 git）
4. **能力注册表**：capability_registry.py（177 条 entry，路径实测、health 探针）——机器可读的系统结构事实源（部分）
5. **资产清单**：01-asset-inventory.md 自动生成（registry → 清单），是架构附件
6. **调度守卫**：scheduler-guard（manifest + orphan 脚本反向扫描 + launchd 对账）
7. **提交隔离**：safe_commit.py（临时 index，显式路径）
8. **知识库工具链**：kb_index.py（validate/xref/query/render/export），Markdown 永久源、索引可重建
9. **ADR 权威目录**：docs/architecture/adr/ 41 篇（v7.3 已归并）
10. **git 仓**：github.com/RenLimin/openclaw-v5.0（workspace 版本化）

## 三、初步缺口（待 4 路调研回来后交叉验证，不先下结论）

1. **两个世界未统一编排**：workspace（git）与 state（~/.openclaw，SQLite/凭据/cron/channel 状态）没有一个「系统复制手册/编排器」串起来；官方换机文档是手工 5 步。
2. **无新机 bootstrap 单一入口**：L0 installer 存在但尚需核实「空 macOS → 完整 Jerry 系统」的端到端覆盖率与验收（fresh-machine test 从未实测过）。
3. **无系统级 manifest/lockfile**：组件版本、依赖（brew/npm/pip）、模型路由、插件、MCP server、launchd plist、skills 清单没有一张「系统应然态」总清单（system-assets.yaml 偏资产登记，非可复现 manifest）。
4. **结构可见性不足**：架构文档 1568 行单文件，职责说明与台账混杂；无自动生成的组件/依赖/数据流视图；人不能一眼看全系统。
5. **可移植性无守卫**：没有「禁止硬编码机器特征（绝对路径/主机名/用户路径）」的机器门禁，没有定期 restore drill。
6. **凭据边界靠约定**：keychain / SQLite secret store 不入库的规则散落在文档，没有复制时的「凭据清单+重放指引」。
7. **演进路线过时**：§6.1 仍写「28 份 ADR」「13 个 L2 组件」等旧计数；§6.3 的 2027-Q1 兜底时间已到（ADR-003 要求做一次阶段评估）。
