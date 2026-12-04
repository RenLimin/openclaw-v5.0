# VERIFICATION-HOTFIX: safe_commit 解码健壮性 + 资产清单鸡生蛋

- 日期：2026-12-04
- 组件：L2-infra/components/config
- 设计：DESIGN-HOTFIX-safe-commit-robustness-v1.0.md
- 触发：提交 ai-knowledge-base hotfix 时实踩两缺陷

## 修复内容
- **A 解码崩溃**：`sh()` 加 `encoding="utf-8", errors="replace"`，git 中文/混合字节
  输出（实测 push 含 0xef）不再 UnicodeDecodeError。
- **B 清单鸡生蛋**：新增 `refresh_inventory_in_index()`，在隔离临时 index 完成 paths 的
  `git add` 后、`write-tree` 前，用同一 GIT_INDEX_FILE 跑 `gen_asset_inventory.py --stdout`
  重算清单，实质变化即 `hash-object`+`update-index --cacheinfo` 注入同一临时 index 并回写
  工作树，纳入本次提交。把生成器 `strip_transient` 提为模块级函数复用同一瞬时行口径。

## 验收
- AC1 sh() 非 UTF-8 输出不崩溃：`test_sh_tolerates_non_utf8_output` PASS。
- AC2 临时 index 内清单重算注入 + 回写工作树 + 不污染共享 index：
  `test_inventory_refreshed_inside_temp_index` PASS。
- AC3 幂等（第二次 changed=False）：`test_inventory_refresh_is_idempotent` PASS。
- 无生成器安全跳过：`test_refresh_skipped_without_generator` PASS。
- AC4 既有 safe_commit 4 测试 + gen 清单测试：PASS（合计 20）。
- AC5 config 组件全量：**143 passed**。
- AC6 自举：本提交（含新增测试文件）即由修复后的 safe_commit 完成，pre-push freshness
  首次即 PASS、无需 amend；推送后 ahead=0。证据见本次 commit 与推送输出。

## 关键实测（提交前）
- 临时 index（含新测试）下真实生成器 config 组件计数 `22/0/10 → 23/0/11`，
  证明生成器尊重 GIT_INDEX_FILE，鸡生蛋编排修法成立。

## 改动面
```
safe_commit.py                 # sh 容错 + refresh_inventory_in_index + write-tree 前调用
gen_asset_inventory.py         # strip_transient 提为模块级（main 复用，零口径变化）
tests/test_safe_commit_robustness.py  # 新增 4 回归
DESIGN-HOTFIX-safe-commit-robustness-v1.0.md
VERIFICATION-HOTFIX-safe-commit-robustness-v1.0.md
docs/architecture/01-asset-inventory.md  # 由 safe_commit 在隔离 index 内自动重算注入
```

## 非目标 / 边界
- 不改 asset_gate 门禁规则、清单计数口径、瞬时行策略。
- 仅当 repo==真实主仓（或测试显式传入桩生成器）时启用清单重算；普通 --repo 临时库跳过。
- 清单重算失败只告警、不阻断提交（fail-open 于此步，门禁仍由 pre-push 独立把关）。
