# LEV-17 改名映射：L3 health-* → personal-health-*（已执行）

> 2026-12-29 · Wave 3 · 状态：**已完成**（Rex 拍板 23:03「LEV-17 今晚执行，须全部完成」）

## 改名决策

- **背景**：L3 业务健康组件 `health-engine` / `health-management` 与 L2 系统 `system-health-check` 命名域冲突（LEV-07 注记）。06/07 方案文档 D1 已定改名目标：`personal-health-engine` / `personal-health-management`。
- **命名校验**：L4 无 `personal-*` 组件冲突（task-20260908-l4-personal-health 是历史任务名，非组件）；全仓无 `personal-health-engine` 先例，命名安全。
- **L4 先例参考**：任务 `task-20260908-l4-personal-health`（L4 个人健康管理系统）与 L3 组件语义对齐，印证 personal- 前缀正确。

## 改名映射表

| 旧 | 新 | 类型 |
|---|---|---|
| `L3-business/components/health-engine/` | `L3-business/components/personal-health-engine/` | 目录 git mv（7 文档，设计态无代码） |
| `L3-business/components/health-management/` | `L3-business/components/personal-health-management/` | 目录 git mv（代码 + 文档，58 测试通过） |
| `health-engine` | `personal-health-engine` | 全引用替换（registry id/name、governor、架构文档、评估报告） |
| `health_engine` | `personal_health_engine` | 文档内模块名替换（设计态虚构 API 同步） |
| `health-management` | `personal-health-management` | 同上 |
| `health_management` | `personal_health_management` | 同上 |

## 引用更新清单

**已改**（非历史记录）：
- `L2-infra/components/config/capability-registry/registry.yaml`（2 条目 id + name + 路径，validate 109/109 全绿）
- `L2-infra/components/system-governor/src/models.py`（注释）+ `tests/test_audit_classify.py`（断言）
- `docs/architecture/00-system-architecture.md`（表格行）
- 两个组件内部 14 份文档（README/DESIGN/PRD/OPERATIONS/VERIFICATION）
- `reports/system-inventory/08/03/04`（当前评估报告）

**不改**（历史快照，保留审计链）：
- `memory/*`、`memory/dreaming/*`（历史日志）
- `reports/system-inventory/06/07`（历史方案快照）
- `tasks/done|in-progress/*`（任务档案）
- `lev02-binding-scan.json`（LEV-02 时点数据）

## 验证

- registry validate：109/109 lifecycle + runtime_binding 全绿
- personal-health-management 测试：**58 passed**
- system-governor 测试：52 passed / 2 failed（**既有失败**，contract 域重叠断言与 health 无关，改名前已存在——alpha-impl fixture 与 governor 输出不匹配，历史遗留，非本次回归）
- 全仓残留检查：见下方命令

## 残留检查

```bash
grep -rn "health-engine\|health_engine\|health-management\|health_management" \
  --include="*.md" --include="*.py" --include="*.yaml" \
  L3-business L2-infra docs/architecture reports/system-inventory/08-系统资产全量评估-重构版.md
# 预期：仅 08 文档中「改名映射/LEV-17」描述性引用（说明性文本保留）
```

---
*LEV-17 · Wave 3 第 1 项完成。*
