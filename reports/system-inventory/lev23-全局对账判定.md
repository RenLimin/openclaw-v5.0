# LEV-23 判定：全局/配置对账清理（openmaic 悬空修正 + 四项处置）

> 2026-12-29 · 整改执行 Wave 2 收尾 · 状态：**判定完成（1 项推翻 v4.2 结论）**

## 1. openmaic —— v4.2「配置悬空」判定**错误**，已推翻

**v4.2 判定**：openmaic `enabled=true` 但无落点 → `config_dangling`（LEV-23 列为首项）。

**实测证据（2026-12-29）**：
- `repoDir: /Users/bangcle/OpenMAIC` **真实存在**，是**独立 git 仓**（OpenMAIC 开源项目，HEAD `97ceb11a`，2026-08-27 更新）
- 仓内**自带** `skills/openmaic/SKILL.md`（完整 SOP 技能，含「OpenMAIC classroom generation」规则）
- `openclaw.json:757` 明确引用该 repoDir

**结论**：openmaic 是**第三方外部技能**（外部 git 仓自带 SKILL + 用户显式配置 repoDir），**非悬空**。v4.2 漏查外部 repoDir 导致误判。→ 修正 08 Part 1.6：openmaic 从「配置悬空」移到「第三方技能」类别。

**后续**：服务未响应（localhost:3002 不通）属**运行时状态**（未启动服务），非配置缺陷；按需启动即可，不入悬空台账。

## 2. product-kb 双份 —— 真源已定（仓内）

- 全局 `~/.openclaw/skills/product-kb`：**单文件 SKILL.md 壳**（2663B），指向**旧 sandbox 路径**（`sandboxes/workspace-90f666...`，已废弃）
- 仓内 `L4-proprietary/components/product-kb`：**完整组件**（product_kb/scripts/tests，真实现）
- **处置**：仓内为唯一真源；全局壳**保留不动**（避免破坏 skill 发现），在台账标注「过期壳，勿改，真源=仓内」。

## 3. git-credential-openclaw-file —— 在役凭据工具，入台账

- `~/.openclaw/bin/git-credential-openclaw-file`（Aug 21 建，1096B，chmod 700）
- 用途：从 `~/.openclaw/secrets/github.token` 读 GitHub token 的 credential helper（权限校验 600）
- 当前 git `credential.helper=osxkeychain`（未切到该 helper，但工具在役可用）
- **处置**：入台账（LEV-24 扫描器覆盖），标「凭据工具，外部 token 源」，不入 registry 能力条目（非能力，属基础设施）。

## 4. arkcli-* 25 个 —— 第三方捆绑，不入自建口径

- `~/.openclaw/skills/.arkcli-managed-skills.json`：`owner=arkcli, product=arkcli-volc`，25 个技能哈希清单
- **处置**：标 `kind: third-party`（LEV-24 字段），不计入自建资产统计。

## 修正记录

- 08 Part 1.6 / LEV-23 表：openmaic 从「配置悬空」→「第三方外部技能（repoDir 落点存在）」。
- 08 Part 2.1「唯一真移植债 product-kb」不受影响（那是运行时 import 债，与本项双份问题无关）。

---
*LEV-23 · 1 项推翻 v4.2（openmaic 非悬空），3 项确认处置（product-kb 真源=仓内 / git-credential 入台账 / arkcli 标第三方）。*
