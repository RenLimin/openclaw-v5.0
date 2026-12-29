# 生成物 force-add 门禁 range 感知改造 · 设计

> 日期：2026-12-29 ｜ 触发：LEV 收尾 push 阻塞事故 ｜ 授权：Rex（2026-12-29 23:32 双授权第 2 项）
> 状态：**已实施 + 验证通过**

## 1. 问题

push 16 个 LEV 提交时被 pre-push 门禁第 9 步「生成物 force-add」拦截：

```
❌ 生成物 force-add: USER.md 已跟踪但命中 .gitignore
```

但 `USER.md` **不在本次 push 的任何提交内**（`git diff origin/main..HEAD` 不含它）。
根因是 owner 的**在途未提交改动**：`.gitignore` 工作树加了 `USER.md` 忽略行，而 USER.md 仍是跟踪文件。

`tracked_artifact_check.py` 用 `git ls-files -i -c --exclude-standard` 做**全仓**扫描，
不区分「这个矛盾是不是本次 push 引入的」。于是**别人的在途工作树污染**会**错误阻断我干净范围的 push**。

## 2. 目标 / 非目标

- **目标**：range 模式（pre-push / CI）下，门禁只判定**本次变更集触及的** tracked-but-ignored 文件；
  范围外的历史/在途矛盾不阻断本次 push。
- **非目标**：不放松全仓模式（pre-commit / 本地全量仍全仓 fail-closed，保留事故三连的防线）。

## 3. 设计

### 3.1 tracked_artifact_check.py 新增可选参数

```
--changed-base <ref> --changed-head <ref>
```

- 不给：维持**全仓**行为（pre-commit / 手动 / 全仓门禁用，默认最严）。
- 给了：用三点 diff（与 asset_gate.git_diff_files 同口径）取变更集
  `git diff --name-only --diff-filter=ACMR <base>...<head>`，
  把违规集 `violations` 与变更集**取交集**后再判定。

语义：本次 push 只有在**自己引入/修改了** tracked-but-ignored 文件时才 FAIL；
范围外矛盾不问责本次提交（全仓模式仍会问责，不丢防线）。

allowlist「刻意保留」「规则载体」两类结构性豁免逻辑不变；
`--json` 输出增加 `range_scoped`（bool）与 `changed_count`，便于审计。

### 3.2 asset_gate.py 第 9 步接线

```python
tc = [sys.executable, str(TRACKED)]
if args.mode == "range" and args.base and args.head:
    tc += ["--changed-base", args.base, "--changed-head", args.head]
```

其余模式（staged / paths / working-tree / 默认全仓）保持全仓调用。

## 4. 验证矩阵

| 场景 | 预期 |
|---|---|
| 全仓（无参）+ 范围外 USER.md 矛盾 | FAIL（防线保留） |
| range（base..head 不含 USER.md）+ 范围外矛盾 | **PASS（本次修复目标）** |
| range 且变更集内含一个 tracked-but-ignored 文件 | FAIL（自己引入仍拦） |
| range 且变更集内文件已在 allowlist | PASS |

## 5. 回滚

纯门禁脚本 + 调用参数，无数据变更；回滚还原两文件即可，不影响任何资产。
