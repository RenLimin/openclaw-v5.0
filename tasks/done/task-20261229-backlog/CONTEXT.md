# CONTEXT — task-20261229-backlog

## 一句话
LEV-01~24 已全部完成并 push（HEAD=60ff811）。本任务执行**下一批存量技术债**，按 `reports/system-inventory/遗留任务总清单-20261229.md` 逐 goal 推进。

## 现场
- 全系统**仅 agent:main 一个活跃会话**（2026-12-29 实测）。
- git：本地/远端同步，工作树仅 2 个 owner 的 untracked 交付报告（勿提交）。
- registry：109 条，缺 domain 47 / 缺 authority 1。

## 执行规则（铁律）
1. **每次只推进一个 goal**，完成即更新 TASK.yml 状态 + 独立提交（safe_commit 显式路径）。
2. 顺序：g1 → g2 → g3 → g4 → g5 → g6；g7/g8 是 blocked 停等，**不得自行拍板**。
3. **删除 / 改 git 历史 / 对外副作用 = 红线**：先 trash + 出清单 + 停手等 Rex。
4. 提交只用 `safe_commit.py`，显式路径，禁止 `git add -A` / `--no-verify`。
5. 遇到 ⚠️ 项（B3/B4 删除部分）→ 记录 blocked，继续下一个 ✅ goal。

## 已知数据（实测）
- `.git` 1.8GB；临时资产 ≈89GB（~/.openclaw/tmp 35G / bdms data+backups+archive 44G / 其余 ~10G）。
- 已有清理自动化 INFRA-CLN-001（workspace 约定目录，不覆盖大头）。
- L0-install manifest 已存在（非待建）。
- 采集层 A/B/C 是 delivery-center 设计语境，非独立待办。

## 上下文预算
本卡自包含；执行时按需读总清单与 08 报告，不读无关历史。

---
<!-- project: github.com/RenLimin/openclaw-v5.0 -->
