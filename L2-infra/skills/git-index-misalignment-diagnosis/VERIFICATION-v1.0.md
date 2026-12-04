# VERIFICATION — git-index-misalignment-diagnosis v1.0

验收日期：2026-12-04 ｜ 验收方式：真实 git 仓库端到端（非仅读码）

## 结果

| 验收项 | 结果 | 证据 |
|---|---|---|
| pytest 全量 | ✅ 11 passed | `python3 -m pytest tests/ -q` |
| 干净入库判定 exit 0 | ✅ | 对 dag-orchestrator 实测（仓库根） |
| 确有未跟踪 exit 1 | ✅ | 对本 skill 新目录实测，列出 3 个 untracked |
| 非仓库/坏路径 exit 2 | ✅ | test_nonexistent_path / test_not_a_git_repo |
| 事故几何 exit 3 阻断 | ✅ | cwd=.../dag-orchestrator/scripts，敲仓库根相对路径 + `--claim untracked` → FALSE_PREMISE，22 文件已跟踪、最早入库 7d21c50 |
| 双口径路径校正 | ✅ | test_subdir_cwd_repo_root_relative_path_resolves |
| frontmatter name=目录名 | ✅ | `name: git-index-misalignment-diagnosis` |

## 命令复现

```bash
python3 -m pytest L2-infra/skills/git-index-misalignment-diagnosis/tests/ -q
python3 L2-infra/skills/git-index-misalignment-diagnosis/scripts/git_index_diagnose.py <path> --claim untracked
```

## 结论
v1.0 验收通过。三连证与路径口径自动校正均按设计工作，事故场景被 exit 3 成功阻断。
