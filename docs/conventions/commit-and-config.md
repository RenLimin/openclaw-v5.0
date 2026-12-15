---
type: convention
status: active
date: 2026-08-22
owner: Rex + Jerry
---

# Commit 与配置变更约定

> 目的：**任何变更都可追溯、可回滚、不丢失**。
> 触发本约定的事故：2026-08-21 `agents.defaults.compaction.model` 被自身后续操作静默覆盖丢失，
> 因配置不在版本控制中，只能靠 `openclaw.json.bak*` 轮转备份逆向追查。

## 1. Commit 规范（Conventional Commits）

### 1.1 格式

```
<type>(<scope>): <简短描述>

<可选正文：为什么这么改、依据、验证方式>
```

- **描述用中文**，术语/命令/文件名/标识符保持英文
- 首行 ≤ 72 字符，不加句号
- 正文说明**依据与验证**，不是重复描述改了什么

### 1.2 type 取值

| type | 用途 | 示例 |
|---|---|---|
| `feat` | 新增能力/组件 | `feat(persistence): L2 持久化适配 — 核心实现` |
| `fix` | 修正错误配置/代码/结论 | `fix: 校准 4 个模型的 contextWindow` |
| `docs` | 文档、ADR、EXP 卡片 | `docs(exp): EXP-004 contextWindow 实测法` |
| `chore` | 版本控制维护、清理 | `chore: 从版本控制移除业务运行日志` |
| `refactor` | 不改行为的结构调整 | `refactor(observability): 拆分数据源适配层` |
| `test` | 测试相关 | `test(persistence): 补迁移回滚用例` |

### 1.3 scope 取值

L2 组件名（`observability` / `credentials` / `persistence` / `context` / `config`）、
文档类型（`adr` / `exp` / `arch`），或省略（跨模块变更）。

### 1.4 强制要求

- ✅ **一个逻辑变更 = 一个 commit**。配置修正 + 卡片沉淀可以同一个 commit（它们是一件事）
- ✅ **结论被推翻时用 `fix:` 显式记录**，不要静默改掉旧结论。旧卡片标 `superseded_by`，新卡片写 `supersedes`
- ❌ 不写 `update`、`wip`、`修改一下` 这类无信息量的描述
- ❌ 不把多个不相关变更塞进一个 commit

### 1.5 自动提交与推送授权

<!-- observed: 2026-08-22 | status: active -->

> 版本语义与变更分级（L1/L2/L3、三源一致、BREAKING↔MAJOR）见 `docs/conventions/version-management.md`；本节只管提交格式、凭据与授权。

**Rex 已授权**：每次**建设完成且验证通过**的内容，默认直接 `commit` + `push`，无需逐次询问。

**前提条件（缺一不可）**：

1. 交付物已**实测验证** — 不是"应该能跑"，而是跑过且输出符合预期
2. 推送前完成**凭据扫描**：`bash scripts/config.sh scan`（覆盖 12 类密钥模式，退出码 1 即中止）
3. `bash scripts/config.sh audit` 无新增问题（涉配置变更时）
4. commit message 符合 §1 规范

**仍需先问的例外**（授权不覆盖）：

- `git push --force` / 改写已推送历史 / 删除远程分支
- 删除 provider / plugin / 已有模型声明
- 改动 `tools.*` 策略（影响 agent 能力边界）
- 任何其他不可逆操作（参见 §2.4）

**验证未通过时**：不提交。报告阻塞点，不要"先提上去再修"。

## 2. 配置变更约定（`~/.openclaw/openclaw.json`）

### 2.1 问题

配置文件在 `~/.openclaw/`，**不在** workspace git 仓库内。后果：

- 无 diff 记录 → 谁改的、改了什么、为什么，全靠记忆
- 无回滚点 → 只能依赖 OpenClaw 的 `openclaw.json.bak{,.1..4}` 轮转（只保留 5 份，会被冲掉）
- **多轮操作会静默互相覆盖**（2026-08-21 事故的直接原因）

### 2.2 标准流程

任何配置变更**必须**四步走：

```bash
# 1. dry-run 验证
openclaw config patch --file /tmp/change.json5 --dry-run

# 2. 应用
openclaw config patch --file /tmp/change.json5

# 3. 读回确认（不要相信 "Applied N updates" 的输出）
openclaw config get <改动的路径>
openclaw config validate

# 4. 快照入库
python3 scripts/snapshot_config.py && git add config-snapshots/ && git commit
```

**第 3 步是重点**：2026-08-21 的事故中 `Applied 3 config update(s)` 正常返回，
但后续操作把它覆盖了。**只有读回才算验证**。

### 2.3 配置快照

`scripts/snapshot_config.py` 把配置**脱敏后**导出到 `config-snapshots/openclaw.json`，纳入 git。

- 脱敏：所有 `apiKey` / `token` / `secret` / `password` 字段值替换为 `<REDACTED>`
- 保留：模型声明、contextWindow、compaction 策略、工具策略、plugin 配置结构
- 目的：**配置变更可 diff、可追溯、可回滚**；凭据仍只在 `~/.openclaw/secrets/`（600）

```bash
python3 scripts/snapshot_config.py            # 写入 config-snapshots/
python3 scripts/snapshot_config.py --check    # 仅检查是否有未快照的变更（供 hook 用）
python3 scripts/snapshot_config.py --diff     # 显示当前配置与上次快照的差异
```

### 2.4 不可逆操作仍需确认

配置改动虽然可回滚，但以下情况**先问 Rex**：

- 删除 provider / plugin / 已有模型声明
- 改动 `tools.*` 策略（影响 agent 能力边界）
- 改动 secrets provider 引用路径
- 任何涉及对外副作用的配置（webhook、delivery target）

## 3. 提交前检查清单

```
□ dry-run 通过
□ 应用后读回确认（openclaw config get / validate）
□ 配置快照已更新（bash scripts/config.sh snapshot）
□ 结论有依据（实测数据 / 官方一手来源 / 文档引用）
□ 推翻旧结论时已标注 supersedes / superseded_by
□ commit message 符合 §1 规范
□ 无凭据泄漏（`bash scripts/config.sh scan`）
□ GitHub 凭据链路自检（push 前，见 §5）— `bash L2-infra/components/credentials/credentials.sh github-sync --check`
□ 建设类交付：已实测验证 → 直接 commit + push（§1.5 授权）
```

> **凭据自检必做**：曾反复出现「push 时才发现 gh 未登录 / token 失效」，浪费整轮。
> push 前跑一次 `github-sync --check`，异常先修（§5），不要带着坏凭据去 push。

## 4. 凭据存储与 Git 提交（安全红线）

> 触发：2026-10-28 历史中检出明文 IAM/ONES 密码与硬编码 JWT secret，
> 已用 `git filter-repo` 重写全部历史清除。本节防止再次发生。

### 4.1 凭据只允许存三处

| 位置 | 用途 | 是否入库 |
|---|---|---|
| `~/.openclaw/secrets/` | 本地账密/token（`iam.username`、`iam.password`、`ones.basic` 等） | ❌ 永不 |
| Secret Store（SQLite） | 系统托管凭据，经 repository 读写 | ❌ 二进制 db 不入库 |
| 环境变量 | CI / 临时覆盖（如 `DMS_JWT_SECRET`） | ❌ 仅运行时 |

**禁止**：把任何凭据、API key、token、私钥字面量写进被 git 跟踪的文件
（含 `.py/.json/.yaml/.md`、含 `backups/` 与文档示例）。

### 4.2 代码只"读取"，不"内嵌"

```python
# ✅ 正确：读 secrets 文件
user = (Path.home() / ".openclaw/secrets/iam.username").read_text().strip()

# ✅ 正确：读配置/环境
secret = get_jwt_secret()          # 来自 config / DMS_JWT_SECRET

# ❌ 错误：字面量
JWT_SECRET = "actual-secret-value"
```

### 4.3 提交前自动阻断

pre-commit hook 第 0 步自动扫描暂存区，命中明文凭据即 **阻断提交**：

- 扫描器：`L2-infra/components/config/secret-scan/secret_scan.py`
- 覆盖：AWS/GitHub/Google/Slack key、JWT、PEM 私钥、各类 `password/token/secret = "..."`
- 智能放行：占位符（`change-in-production`/`example`）、代码引用（`getenv`/函数调用）、
  测试目录内明显夹具密码（`testpass`/`wrongpass`）

```bash
# 手动扫暂存区
python3 L2-infra/components/config/secret-scan/secret_scan.py

# 手动扫指定文件
python3 L2-infra/components/config/secret-scan/secret_scan.py --files a.py b.json

# 误报放行（追加白名单正则）
python3 L2-infra/components/config/secret-scan/secret_scan.py --allow-pattern '^company-'
```

### 4.4 万一泄漏的处置

1. **立即改密 / 轮换 key**（历史清不清，先让旧凭据作废——这是最实际的一步）
2. 评估是否需重写历史；需要时用 `git filter-repo`，且：
   - 重写前 `git bundle create backup.bundle --all` 全量备份
   - 在 fresh clone 操作，重写后验证「所有物理对象」零命中
   - `git push --force` + `--force --tags`，并同步所有克隆重新对齐
3. 注意：旧提交 SHA 在 GitHub GC 前仍可能被按 SHA 访问，**改密不可省**

## 5. 相关

- 资产清单自动更新：`.git/hooks/pre-commit`（见 `scripts/install-hooks.sh`）
- 凭据管理：`ADR-202608-005`、`scripts/credentials.sh`
- 配置踩坑：`EXP-20260821-003`（配置被覆盖）、`EXP-20260822-004`（实测优于文档）

## 6. GitHub 凭据链路（2026-11-20 固化）

> 事故：2026-11-19 起反复出现「push/gh 要求重新登录」。根因是三条凭据链路互不覆盖、无自检（详见
> `EXP-20260821-002` + `L2-infra/components/credentials/github_credential_sync.py` 头部注释）。

**单一事实来源（SSOT）**：`~/.openclaw/secrets/github.token`（chmod 600，无尾换行）
**派生目标**：`~/.config/gh/hosts.yml`（gh CLI 读取，chmod 600）

```bash
# push 前自检（只读，不写）——pre-push hook 已自动跑，也可手动
bash L2-infra/components/credentials/credentials.sh github-sync --check

# 修复（幂等同步 SSOT → gh 配置，并实测 gh api）
bash L2-infra/components/credentials/credentials.sh github-sync
```

**已装 hook**（`bash L2-infra/components/config/install-hooks.sh`）：
- `pre-push`：push 前自动跑 `--check`，登录态异常即阻断并给修复命令；联网校验仅告警
- `pre-commit`：step 0~5（密钥扫描 / 资产清单 / 配置快照 / 知识库 / 应答契约 / 防重复建设）

- Never 依赖裸 `gh auth login`（交互，定时/隔离环境必卡）
- Never 直接把 keychain `gh:github.com` 的值当 token（是 `go-keyring-base64:` 包装，需剥壳）
- Never 把 token 写进 `.git/config` remote URL 或 `~/.git-credentials`
- Always 换机/换 clone 后先跑 `github-sync`，再 push
- Never 删/绕过 pre-push hook（绕过 = 回到「push 时才发现没登录」）

## 7. 统一安全提交规则（2026-12-04 owner 指示升级）

**权威工具**：`L2-infra/components/config/safe_commit.py`。
隔离临时 index + plumbing，内置门禁预检；提交后自动同步共享 index；支持 `--push` 自动推送。

```bash
# 试运行（只看会提什么）
python3 L2-infra/components/config/safe_commit.py --paths <路径...> --dry-run

# 正式提交（逐条显式列路径；消息较长用文件）
python3 L2-infra/components/config/safe_commit.py \
    --paths L2-infra/components/x/SKILL.md docs/y.md \
    --message-file /tmp/msg.txt

# 提交 + 推送（验证通过的建设，§1.5 授权默认自行提交 github）
python3 L2-infra/components/config/safe_commit.py \
    --paths ... --message-file /tmp/msg.txt --push
```

- Always 本仓（`~/.openclaw/workspace`）提交走该工具；**Never 裸 `git commit`**。
- **Always 验证通过的建设默认 `--push`**（§1.5 owner 授权），无需逐次询问。
  push 前自动跑凭据自检（SSOT token + gh 登录态 + 实测），pre-push hook 再兜 workflow scope 门禁。
- **Always 提交后自动同步共享 index**（`git read-tree HEAD`），避免 `git status` 假脏 / 假删除；
  并行冲突场景可用 `--no-sync-index` 跳过。
- Never `git add -- $FILES`（zsh 不对无引号变量分词，会静默失败、产出空提交）。
- Always 提交后核对 `git show --stat` 非空且清单与预期一致。
- Always 新增/变更资产后重生成 `docs/architecture/01-asset-inventory.md` 并过 `--check`，同批提交。
- pre-flight 含明文凭据扫描 + registry 自校验；不过则禁止提交。
- 仍需先问的例外：`--force` push / 改写已推送历史 / 删远程分支 / 删 provider-plugin / 改 tools.* 策略 / 其他不可逆操作。
- 背景与事故见 AGENTS.md「统一安全提交规则」与「pre-commit hook auto-add 污染」节。

## 8. 变更历史

- 2026-08-22: 创建。起因是 compaction 配置静默丢失事故 + Rex 要求统一 commit 规则
- 2026-10-28: 新增 §4 凭据存储与提交规范（filter-repo 清历史后建立防泄密机制）
- 2026-11-20: 新增 §6 GitHub 凭据链路（SSOT + 自检脚本 + push 前检查）
- 2026-11-25: 新增 §7 统一安全提交规则（owner 指示重立；safe_commit.py 落地）
- 2026-12-04: §7 升级：safe_commit 支持 `--push` 自动推送 + 默认同步共享 index（owner 2026-12-04 指示：验证通过默认自行提交 github，会话间隔离，不受他会话未提交代码影响）
