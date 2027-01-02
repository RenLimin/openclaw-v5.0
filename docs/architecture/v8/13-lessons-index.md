# 13 · 近一年问题沉淀索引（v8.0）

> **定位**：继承 v7.3 §14 + `INCIDENT-REDLINES-index-v1.0.md` + `DEFECT-LEDGER-2026-11-20` + 调研 6。
> **继承来源**：`docs/architecture/00-system-architecture.md §14；INCIDENT-REDLINES-index-v1.0.md`（v7.3 内容拆分继承，非重写）
> **迁移状态**：已迁移（W2 完成，见 W2 迁移对照表）

---

## 内容摘要

- **S 级**（升格宪法，见 15 篇）：C-01 客户端只读 / C-02 明文凭据 / C-03 客户数据 / C-04 凭据链路
- **A 级**（升格宪法）：C-05 批量截断 / C-06 index 共享 / C-07 镜像单向 / C-08 结论三连证
- **B 级**（留本篇索引）：C-09 会话误杀 / C-10 .doc 假象 / C-11 定时接线 / C-12 PATH / C-13 口径分裂 / C-14 重启升级 / C-15 Node 运行时升级+重启恢复语义 / C-16 隔离测试

> ℹ️ **分级对账（owner 2027-01-02 裁决：维持现状）**：v8.0 宪法口径 S=C-01~04 / A=C-05~08 / B=C-09~16（15 篇为 8 条精简宪法）；但现行权威源 `INCIDENT-REDLINES-index-v1.0.md` v1.1 中 **C-09 物理位于 §2 A 级段**、**C-16 标题标「A 级：数据完整性」**（虽物理位于 §3 B 段）——权威源自身不一致仍在。owner 2027-01-02 裁决「不拍板 = 维持现状，本轮不动」（C-09/C-16 不降级不升级），留待日后裁决；裁决前任何整改不得擅自改分级。
- **6 大根因类**：单一事实源 / 隔离不彻底 / 凭据边界 / 验收最后一公里 / 文档漂移 / 硬编码
- **W7-C 新增根因（2027-01-02）**：⑦ **测试夹具的环境假设**（pytest `tmp_path` 落在仓库内，假 `REPO_ROOT` 仍命中真 git worktree，`git ls-files` 静默返空 → 文档误判未跟踪，4 个 lifecycle 基线测试失败；教训：仓库边界判定必须 `rev-parse --show-toplevel` 比对，不能只看 rc=0）；⑧ **生成物默认路径即写盘**（盘点引擎无 `--out-dir` 时默认写真 `reports/`，health 探针必须强制隔离输出目录 + 基线对比）；⑨ **复制≠自洽**（fresh-machine drill 实测：git hooks 不随 clone 带入，全新检出后 config health 必红——安装步骤须显式覆盖每个被探针依赖的本地态）；⑩ **测试硬编码动态值**（计数/文案随生成器演进即失真，断言应对结构/正整数而非固定值）。
- **48h 运维复盘**（EXP-20261003）：cron isolated / 僵尸 subagent / 凭据独立备份 / AGENTS.md 瘦身
- **DEFECT-LEDGER**：29 份 VERIFICATION + 4 组件缺陷 + 34 脚本归并

## 3. 沉淀位置索引（v7.3 §14 全文拆入）

> **用途**：近一年建设过程中的问题、过程、沉淀，统一入口；供新建设**以史为鉴**。

| 类别 | 沉淀位置 | 说明 |
|---|---|---|
| 事故红线 | `AGENTS.md`（事故段落；红线口径以 `INCIDENT-REDLINES-index` C-01~C-16 为准） | 路径假象 / 抽取假象 / force-add / 定时接线 / git index / 隔离测试 / 报表截断等 |
| 架构决策 | `docs/architecture/adr/`（43 篇唯一权威目录，41 唯一编号，018/040 各双份） | 每项重大决策的上下文/选择/后果 |
| 资产台账 | `docs/architecture/01-asset-inventory.md` + `registry.yaml` | 全量资产 + 能力台账 |
| 评估编号集 | `reports/system-inventory/`（LEV / V5 / V6；V7 预留） | 历轮评估的编号整改项 |
| 方法论 | `BUILD-RULES-asset-construction-v2.0.md` / `RULES-MAP-system-norms-v1.0.md` | FDE/Ontology/Harness 三支柱 + 规则族 |
| 经验沉淀 | `docs/knowledge-base/by-category/project-experience/` | 经验卡片 |
| 系统级设计 | `docs/architecture/DESIGN-OUTLINE-*.md` | 系统级设计大纲 |
| 变更历史 | `12-change-history.md` | 逐版本变更记录 |

---

## W2 迁移对照（继承率可测）

| 源（v7.3） | 必带内容 | 验收判据 |
|---|---|---|
| §14 + REDLINES | §14 问题沉淀 + 16 红线分级 + DEFECT-LEDGER 索引 | 16 条红线全在；C-16 分级对账注记在 |

## 迁移说明

- **继承**：v7.3 对应章节全文（W2 拆入）
- **新增**：见各篇标注的「v8.0 增补」
- **不改**：已锁定的契约与 ADR 编号

> 数字不手写：资产计数由 registry 生成，本篇不固化易过时数字。
