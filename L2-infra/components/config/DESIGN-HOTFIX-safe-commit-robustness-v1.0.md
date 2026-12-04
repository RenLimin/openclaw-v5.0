# DESIGN-HOTFIX: safe_commit 解码健壮性 + 资产清单鸡生蛋

- 日期：2026-12-04
- 组件：L2-infra/components/config
- 触发：用 safe_commit 提交 ai-knowledge-base hotfix（新增文件）时实踩两缺陷
- 范围：safe_commit.py、gen_asset_inventory.py（仅提升一个函数为模块级，零行为变化）、测试

## 缺陷 A：subprocess 输出解码崩溃
- `sh()` 用 `text=True` 但不指定 `encoding/errors`。`git push` 的中文/混合字节输出
  含非 UTF-8 字节（实测 0xef）→ `UnicodeDecodeError`，提交成功后在 push 阶段崩溃，
  push 实际未送达，且无明确失败语义。
- 修：`sh(..., encoding="utf-8", errors="replace")`，坏字节替换而非崩溃。

## 缺陷 B：资产清单"先有鸡先有蛋"，新增文件首次必被 pre-push 打回
- 清单按 **git 索引**计数组件 .py/docs/tests（`git ls-files`，尊重 GIT_INDEX_FILE）。
- safe_commit 在隔离临时 index 内提交；但用户工作树里的清单是按**基线索引**生成的，
  不含本次新增文件计数。把它原样提交 → 提交内清单仍是旧计数 → pre-push
  freshness（`gen --check`）FAIL。
- 手动"提交后重生成再 amend"可绕过，但每个使用者首次都会踩。
- 修（编排修正，非改门禁口径）：
  1. paths 全部 `git add` 进临时 index 后；
  2. 用同一 `GIT_INDEX_FILE` 调 `gen_asset_inventory.py --stdout`
     （generator `run()` 继承环境、cwd=REPO_ROOT，故读到含新文件的临时 index）；
  3. 与临时 index 内现有清单做 **strip_transient** 比较（忽略 时间戳/HEAD/Commit数）；
  4. 实质有变化 → `hash-object -w` + `update-index --cacheinfo` 只注入**临时 index**，
     并把同内容回写工作树清单（保持提交后 git status 干净），纳入本次提交；
     无变化 → 不动（不制造噪音 diff）。
- 仅对本工具所属真实仓库（repo == REPO_ROOT）且生成器存在时启用；
  `--repo` 指向临时测试库时不触发（那里无受管清单）。
- strip_transient 从 gen 的 main() 内嵌提为**模块级函数**，safe_commit 导入复用，
  保证"忽略哪些瞬时行"单一事实源；导入失败有等价兜底。

## 验收标准（AC）
- AC1 sh() 遇到非 UTF-8 输出字节不再抛异常，返回字符串（单测构造坏字节子进程）。
- AC2 在临时 git 仓库 + 假生成器下：新增文件 add 后重算，清单被注入同一临时 index
  且回写工作树，内容反映新文件；函数返回 changed=True。
- AC3 幂等：对已一致的状态再跑一次，changed=False，不产生差异。
- AC4 既有 safe_commit 4 个测试仍通过（删除/拒绝非法路径/新增修改/dry-run）。
- AC5 config 组件全量测试通过。
- AC6 自举：用修好的 safe_commit 提交本次改动（含新增测试文件），pre-push freshness
  首次即 PASS，无需 amend；推送后 ahead=0、远端一致。

## 非目标
- 不改 asset_gate 门禁规则、不改清单计数口径与瞬时行策略。
- 不处理 generator run() 自身 text=True 的理论解码风险（其输出为 git 路径/计数，
  实测可解码）；仅在必要时另行评估。
