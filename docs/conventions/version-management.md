---
type: convention
status: active
version: v1.1.1
date: 2026-12-15
owner: Rex + Jerry
supersedes: 散落的版本/变更口径（BUILD-RULES §5.4/§8、commit-and-config、multi-session-build §六）
---

# 系统级版本与变更管理规范 v1.1.0

> 唯一权威源：本文档（`docs/conventions/version-management.md`）。
> 设计依据：`docs/architecture/DESIGN-OUTLINE-system-version-change-management-v1.0.md`。
> 配套门禁：`asset_gate.py`（版本/变更门禁）、`safe_commit.py` + `shared-files.yaml` + `shared_file_lock.py`（共享文件防冲突）。

## 0. 一句话原则

> **任何可感知的修改都是一次变更，对应一次版本跃迁；版本号唯一权威源是 registry；文件名/文档内/registry 三源必须一致；变更按 L1/L2/L3 分级对应不同同步与审批；多会话共享文件靠锁 + CAS 防丢失更新。**

---

## 1. 版本管理

### 1.1 版本号语义（SemVer 2.0 裁剪）

格式 `MAJOR.MINOR.PATCH`，新资产从 `v1.0.0` 起步：

| 位 | 何时 bump | 约束 |
|---|---|---|
| **MAJOR** | 破坏性变更，不向下兼容 | 旧版保留并存 + 迁移指引 + 不得就地覆盖 |
| **MINOR** | 向下兼容的新功能/章节 | 文件名同步升 `-vN.(M+1)` |
| **PATCH** | 修复/勘误，不改语义 | **不进文件名**（仅头部+registry），避免断引用链 |

> 版本是契约不是计数器：大改动若兼容仍是 MINOR，小改动若破坏仍是 MAJOR。

### 1.2 唯一权威源与三源一致

- **唯一权威源** = `registry.yaml` 中资产的 `version` 字段；
- 三源：registry `version` = 文档头部 `> 版本：vX.Y.Z` = 文件名 `-vX.Y`（PATCH 不进文件名，见上）；
- 三者不一致 = 版本漂移 = 门禁阻断；
- 改版本号从 registry 发起，其余位置作为派生同步更新。

### 1.3 增量门禁策略（存量零摩擦）

| 场景 | 策略 |
|---|---|
| 提交改动了版本号 / registry version | **阻断**，必须三源一致 |
| 提交未改任何版本号 | **不检查**（存量已由资产清理梳理，不翻旧账） |
| PATCH 级勘误 | 不检查，靠 git 历史追踪 |

---

## 2. 变更管理

### 2.1 变更分级（对齐 ITIL：Standard/Normal/Emergency）

| 级别 | 定义 | 同步要求 | 审批 |
|---|---|---|---|
| **L1 局部** | 单资产 PATCH/MINOR，不影响其他资产契约 | 三源一致 + 自身测试 | 预授权自行执行 |
| **L2 跨资产** | 影响 ≥2 资产接口/契约，或有跨资产联动 | 四同步 + 受影响资产一并 bump + 变更史注明范围 | 默认自行执行 |
| **L3 系统级** | MAJOR 破坏性、根规则修改、架构级调整 | 四同步 + 受影响评估 + 迁移指引 + ADR | **owner 拍板**（建议级） |

### 2.2 资产变更四同步（强制）

1. `registry.yaml` 本体
2. `docs/architecture/01-asset-inventory.md` 资产清单
3. `docs/knowledge-base/` 派生索引
4. 测试（回归 + 新功能）

L2/L3 追加：受影响资产清单 + 迁移指引 + ADR 回链。

### 2.3 变更史与 CHANGELOG

- 每个版本化文档末尾必须有「变更历史」表格（最新在前 + ISO 日期）；
- 根 `CHANGELOG.md` 按 Keep a Changelog 六分类（Added/Changed/Deprecated/Removed/Fixed/Security）+ Unreleased 段 + 最新在前；
- **与代码同次变更**：改代码那次就更新 Unreleased，不在发布日补；
- Deprecated 条目必须注明替代品与移除版本；
- 破坏性变更与安全修复绝不遗漏。

### 2.4 变更类型 ↔ 版本位 ↔ commit type

| commit type | 变更级别 | 版本位 |
|---|---|---|
| `feat` | 新增功能 | MINOR |
| `fix` | 修复/勘误 | PATCH |
| `feat!` / `BREAKING CHANGE:` | 破坏性 | MAJOR |
| `docs` | 不改语义 | PATCH 或不 bump |
| `refactor`/`perf`/`test`/`chore` | 不改变对外行为 | 通常不 bump |

门禁：`BREAKING CHANGE` 但版本未 bump MAJOR → 阻断。

---

## 3. 多会话共享文件防冲突

> 升级自 multi-session-build §六「先读后写/冲突上报」（约定 → 机器门禁）。
> 根因：所有会话共用同一物理工作树，同改一文件时后写者写盘即覆盖先写者，git 门禁无法事后合并。

### 3.1 共享文件清单（S/A/B 分层）

见 `L2-infra/components/config/shared-files.yaml`（S 层根身份/记忆/全局规范；A 层架构/注册表；B 层知识库索引）。不在清单内的文件默认组件私有，按任务卡 `artifacts` 声明。

### 3.2 机制：编辑租约锁 + CAS

- 对共享文件变更**必须取锁**（`state/locks/`，TTL 5 分钟，持有者标识，gitignore 排除）；
- 锁内记录 `baseBlob = HEAD:<file>`；
- 他人持锁未过期 → 不得写盘，排队或上报主会话；
- **提交时 CAS**：`baseBlob` 必须 == 当前 `HEAD:<file>`，否则阻断（取锁后被他线推进）；
- TTL 到期自动失效可接管（留痕）；成功提交自动释放。

### 3.3 工具入口

```bash
python3 L2-infra/components/config/shared_file_lock.py acquire <path>   # 取锁，返回 lockToken
python3 L2-infra/components/config/shared_file_lock.py release <path> --token <tok>  # 释放
python3 L2-infra/components/config/shared_file_lock.py refresh <path> --token <tok>  # 续期
python3 L2-infra/components/config/shared_file_lock.py status <path>    # 只读查看
python3 L2-infra/components/config/shared_file_lock.py check <path>     # 门禁校验（有锁+TTL+CAS）
python3 L2-infra/components/config/shared_file_lock.py check-staged     # 暂存区批量校验（pre-commit）
python3 L2-infra/components/config/shared_file_lock.py append-safe <path> --text "..."  # S 层追加辅助
```

同一会话内 acquire 后，token 会自动写入 `state/locks/<safe>.token`，
release/refresh 不传 `--token` 时自动从该文件读取。跨会话拿不到 token 就只能等 TTL 过期。

### 3.4 机制边界（重要，不要假设更多）

> 理解锁的承诺范围，避免假安全。

**锁承诺的（真实生效）：**
- TTL 时间窗内的**软互斥**：未过期时他人 acquire 被拒
- 提交时的 **CAS 基线比对**：取锁后若 HEAD 已推进，直接提交会被拦——这是防丢失更新的真正底线

**锁不承诺的（不要依赖）：**
- **按会话的所有权鉴权**：OpenClaw exec 环境不注入会话标识变量，
  无法可靠区分「哪个会话持锁」。锁使用一次性随机 `lockToken` 做凭证，
  但 token 文件在同 OS 用户下可读，仅用于减少手敲，不等价于强身份。
- **绝对防并发**：如果两个会话同时 acquire 且都读到「无锁」状态，
  存在极小窗口同时写锁文件（非原子）。CAS 是最终防线，即使锁没拦住，
  提交时基线漂移仍会被拦。
- **跨机器 / 跨仓库**：仅对本地同一工作树有效。

**安全底线 = CAS，不是锁。** 锁的价值是「更早提醒、减少合并成本」，
不是「严格序列化所有写入」。严格序列化做不到，也没必要——CAS 兜底。

### 3.3 便利工具

- `append-safe <path> --text "..."`：S 层追加为主文件，一键「取锁→读最新→追加→持锁提交→释放」；
- `structured-change <path> --key <yaml-path> --value ...`：A 层结构化 YAML 按 key 粒度合并；
- 两者都走 `safe_commit.py` 隔离 index 通道。

---

## 4. 与现有规范的关系（统一映射）

| 现有文件 | 关系 |
|---|---|
| BUILD-RULES-asset-construction-v2.0.md | §5.4 四同步 / §8 规则演进 → **上位化**指向本规范 |
| commit-and-config.md | 提交格式/凭据/授权保留；版本语义 → 本规范 |
| multi-session-build.md | §六 防冲突 → **机器化**指向本规范 §3 |
| dev-standards.md / RUN-RULES-agent-operation-v2.1.md | 保持独立，交叉引用 |
| RULES-MAP-system-norms-v1.0.md | 新增族 D「版本与变更管理」→ 本规范 |
| registry.yaml | 版本字段激活为唯一权威源 |

**冲突仲裁**：版本/变更语义冲突以本规范为准；执行细节以对应执行规范为准。

---

## 5. 变更执行流程（7 步）

1. 判断变更级别（L1/L2/L3）与版本位
2. 评估受影响资产
3. L3 先报 owner；L1/L2 默认授权
4. 实施 + 更新三源版本
5. 测试与回归全绿
6. 四同步（registry/inventory/知识库/测试）
7. 提交（safe_commit 隔离 index）+ 推送 + 更新变更史

---

## 变更历史

| 版本 | 日期 | 变更摘要 | 关联 |
|---|---|---|---|
| v1.1.1 | 2026-12-15 | 锁机制修正：token 凭证替代会话名所有权（exec 无会话 env 注入）；新增 status/机制边界说明；CAS 明确为安全底线 | shared_file_lock.py v1.1 |
| v1.1.0 | 2026-12-15 | 落地完成：三源一致门禁（asset_gate 步骤11）、变更管理门禁（步骤12 + BREAKING↔MAJOR）、共享文件锁 CAS（步骤13 + shared-files.yaml）；config 资产入册 v1.1.0 | DESIGN-OUTLINE-system-version-change-management-v1.0 |
| v1.0.0 | 2026-12-15 | 系统级版本与变更统一规范初版（SemVer 裁剪 + 三源一致 + L1/L2/L3 分级 + 共享文件锁 CAS） | DESIGN-OUTLINE-system-version-change-management-v1.0 |
