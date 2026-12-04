# DESIGN — git-index-misalignment-diagnosis v1.0

## 背景与问题

事故 2026-12-02：排查资产清单时，在**子目录**里用**相对仓库根**的错误路径执行
`git ls-files`，命令静默落空，得到「finance-engine 0 跟踪 / 51 个 .py 从未提交」
的假象，被当作最终事实汇报；owner 据此拍板「提交」后复核才发现该目录
2026-09-07 已整体入库，未跟踪=0、`git diff HEAD` 为空——险些造一个空 commit。

根因：
1. 探索性调试的中间读数被当成最终结论；
2. git 路径口径与 cwd 不一致时查询**静默落空**（不报错）；
3. 下「未跟踪/丢失/需补提交」强结论前缺权威复核。

规则此前只写在 AGENTS.md，靠自觉。本 skill 将其**机器化**为可调用、可门禁消费的工具。

## 业界最佳实践调研

- **Git 官方文档**（git-ls-files / git-diff / git-log --diff-filter）：`ls-files` 默认列
  已跟踪文件，`--others --exclude-standard` 列未跟踪且未忽略文件，二者 + `diff HEAD`
  组合是判定工作区与索引/HEAD 差异的权威三态；空目录不被 git 跟踪是既定语义。
- **社区通用做法**：判定「是否需要提交」的标准即 `git status --porcelain` 与
  `ls-files`/`diff` 交叉验证；pre-commit 类钩子普遍在写操作前做「dry-run 复核」。
- **本仓既有资产复用**：`asset_gate.py`（写前门禁）、`safe_commit.py`（隔离提交）已体现
  「写操作前机器核对」范式；本 skill 不重复其职责，只补「**读阶段路径口径校正 + 结论复核**」。
- 调研覆盖：git 官方文档语义、pre-commit 社区钩子范式、本仓 registry `--query`（确认无
  重复能力，查询返回「未命中能力」）、本仓既有 context/asset 组件。

## 方案

单一无依赖 Python CLI `scripts/git_index_diagnose.py`：

- 自动探测仓库根（`git rev-parse --show-toplevel`）。
- **双口径路径解析**：先按「相对 cwd」解析并要求磁盘存在；不中再按「相对仓库根」解析
  （事故用法），命中即自动校正——消除静默落空。
- 对每个路径在仓库根执行三连证，产出 tracked / untracked / diff / 首个入库提交。
- `--claim untracked|uncommitted|lost|needs-add|missing`：在写操作前复核前提，
  证据矛盾返回稳定退出码 `3 FALSE_PREMISE`，供门禁/脚本消费阻断。

### 退出码稳定契约
`0 CLEAN / 1 CHANGES_PRESENT / 2 GIT_ERROR / 3 FALSE_PREMISE`。

### 取舍
- **不做**自动 `git add/commit`：本工具只读 + 给结论，写操作仍须人/上层显式决策。
- **不依赖**第三方库；只用标准库 subprocess/pathlib，保证在 macOS/Linux 任意机可用。
- 不解析 `git status` 自由文本，只用可机读的 `ls-files`/`diff --stat`/`log --format`。

## 验收标准
1. 真实 git 仓库端到端：干净入库 → 0；新增/改动 → 1；非仓库/坏路径 → 2。
2. 复现事故几何（cwd 在子目录 + 仓库根相对路径 + `--claim untracked`）→ 3 并给出证据。
3. 11 个 pytest 用例全绿。
