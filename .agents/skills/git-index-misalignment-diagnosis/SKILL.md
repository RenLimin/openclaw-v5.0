---
name: git-index-misalignment-diagnosis
description: "Git 跟踪状态三连证诊断。在输出「未跟踪/未提交/丢失/需补提交」强结论或执行 git add/commit 写操作前，强制在仓库根用仓库根相对路径复核 ls-files / --others / diff HEAD+入库提交，自动校正 cwd 与路径口径，识别路径假象并以 exit 3 阻断空提交。"
metadata:
  openclaw:
    emoji: "🔍"
    os: ["darwin", "linux"]
    layer: L2
---

# Git 跟踪状态三连证诊断

> 版本：v1.0 ｜ 层级：L2 基础设施 ｜ 来源事故：2026-12-02（调试路径假象当事实）

## 何时使用

在你准备说出或写下以下任一结论**之前**，必须先跑本 skill：

- 「某文件/目录**未跟踪 / 未提交 / 丢失 / 需补提交**」
- 「这些文件从没入库」「N 个文件待 add」
- 用户基于你的判断即将拍板 `git add` / `git commit`

尤其当你**当前 cwd 在子目录**、或路径是从别处复制来的「仓库根相对路径」时。

## 红线（固化自 AGENTS.md 2026-12-02）

- **Never** 把探索性调试中途、cwd/路径尚未对齐时读到的数字，当成最终事实结论。
- **Always** 下「未跟踪/需补提交」结论前做三连证，三者一致才可结论。
- **Always** 用户基于你的前提拍板写操作时，动手前先复核前提；前提不成立就停手、给证据，绝不造空 commit 或多余 commit。

## 三连证（脚本已机器化）

在**仓库根**、用**仓库根相对路径**执行：

1. `git ls-files <path>` —— 跟踪了多少
2. `git ls-files --others --exclude-standard <path>` —— 有无未跟踪
3. `git diff HEAD -- <path>` 为空 **且** `git log --diff-filter=A --reverse -- <path>` 有入库提交

任一证据与「未跟踪」初判矛盾 → 判定**路径口径假象（FALSE_PREMISE）**。

## 用法

```bash
# 只读诊断（exit 0 干净 / 1 确有变更 / 2 git错误 / 3 前提矛盾）
python3 scripts/git_index_diagnose.py <path> [<path>...]

# 写操作前复核前提：声称未跟踪但实际已干净入库 → exit 3 阻断
python3 scripts/git_index_diagnose.py <path> --claim untracked

# JSON 供门禁/其他脚本消费
python3 scripts/git_index_diagnose.py <path> --json
```

脚本会自动探测仓库根，并依次尝试两种路径口径（相对 cwd / 相对仓库根），
从根上消除「人在子目录、路径却是仓库根相对」的静默落空。

## 退出码契约

| code | 含义 | 后续动作 |
|---|---|---|
| 0 | CLEAN：已跟踪且无改动 | 不得 add/commit |
| 1 | CHANGES_PRESENT：确有未跟踪或未提交 | 可据实处理 |
| 2 | GIT_ERROR：非仓库/路径不存在/git 异常 | 先修路径口径，禁止猜结论 |
| 3 | FALSE_PREMISE：声称变更但证据矛盾 | **停手**，向用户纠正并给证据 |

## 验证

```bash
python3 -m pytest tests/ -q   # 11 用例：真实 git 仓库端到端，含子目录假象场景
```
