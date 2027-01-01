# ADR-040：架构 v8.0（中性投影 + 可移植闭环 + 总纲瘦身）

| 字段 | 值 |
|---|---|
| **编号** | ADR-040 |
| **日期** | 2027-01-01 |
| **状态** | Accepted（W6 正式落位） |
| **领域** | architecture（架构层级重组） |
| **主导** | Jerry · Rex 授权 BUILD/W6 无人值守落位 |
| **复审基线** | `776f14e2`（REVIEW-2 入口）→ 落位提交见 git log |

---

## 1. 背景（Context）

v7.3 架构总纲 `docs/architecture/00-system-architecture.md` 1568 行，存在三类长期痛点：

1. **总纲膨胀**：1568 行远超「薄总纲」定位，新人上手指引效率低，细节与总览混杂。
2. **多 Agent 系统入口分裂**：Claude / Cursor / Gemini / Codex / WorkBuddy / OpenAI 各有独立规则入口，维护成本高、内容漂移。
3. **可移植性不足**：系统依赖两树（workspace git + ~/.openclaw state），但长期缺乏机器可验证的对账机制，新机器复制靠人肉经验，无量化 SLA。

v8.0 不是推倒重建，是**结构优化 + 继承重组**（12 §6 迁移表，v7.3 内容全量迁入，无信息丢失）。

## 2. 决策（Decision）

### 2.1 总纲瘦身 + 分篇（B4 已定案）

- 正式总纲 `docs/architecture/v8/00-system-architecture-v8.md`，**正文 ≤500 行**（当前 405 行）。
- 16 篇分层/横切/资产规范/可移植/宪法文档，承载 v7.3 全部实质内容（W2 拆入 + W2 迁移对照表验证 ≥80% 覆盖）。
- 结构图由 `capability_registry.py --emit-architecture-view` **生成**，不手画；图注标生成命令、时间、registry sha。

### 2.2 中性投影层（W3）

- `AGENTS.md` 是唯一规则源（中性投影层规则单点，03 §8）。
- `adapters/sync-adapters.py` 幂等生成器，产出 Claude / Cursor / Gemini / WorkBuddy / OpenAI 六类入口，生成器绝不写源文件。
- Codex 直读 AGENTS.md 本体（88KiB > 32KiB 预算 → 已知披露 + 规则分级路线图，03 §8.2/§8.4）。

### 2.3 可移植层 + 机器守卫（W4/W5）

- **两树模型**：workspace 走 git / state 走官方 `openclaw backup create/verify/restore`，不自研同步器。
- **system-manifest.yaml**（v1 schema）由 registry 生成，覆盖 117 entry + 4 凭据槽位 + 调度表；手写视为漂移。
- **manifest_reconcile.py** 三向对账（registry↔manifest↔磁盘），日级调度 + pre-commit 双接入。
- **fresh-machine runbook** 十步（S0–S10），空 macOS 量化红线 ≤120 分钟、探针 100% 绿。
- 首次盲跑硬承诺：**2027-01-31 前**完成并提交 drill-report。

### 2.4 v7.3 处理

- v7.3 总纲及文档**保留为只读历史基线**，不改写历史内容。
- W6 在 v7.3 总纲首行加迁移指针 → v8.0。

## 3. 理由（Rationale）

| 决策 | 收益 | 代价/风险 |
|---|---|---|
| 总纲 ≤500 行 | 新人上手快、总览清晰、细节下沉到分篇 | 需跨文件跳转 → 迁移对照表+链接兜底 |
| 生成视图取代手画 | 数字永不漂移、实时反映 registry 真相 | Mermaid 节点上限 12/层，超大层会折叠 |
| 中性投影单一源 | 消除 6 入口内容漂移、降低维护成本 | 生成器必须幂等 + 禁写源（硬约束） |
| manifest 三向对账 | 强制登记闭环、新资产不哑 | 初始有 23 个误报（skill 前缀归一），已修 |
| 用官方 backup 替自研 | 不重复造轮子、与 OpenClaw 演进同步 | state 树细粒度回滚受限 → 接受 |
| v7.3 保留不删 | 历史可追溯、可回滚 | 根目录有两套文档 → 加指针+标注 |

## 4. 后果（Consequences）

### 正向

- 总纲可读性大幅提升（1568 → 405 行，-74%）。
- 资产发现/登记有了机器闭环（manifest_reconcile + pre-commit + 日级调度）。
- 新机器复制有量化 SLA + runbook + 守卫三件套。

### 负向/待办

- Codex 32KiB 预算溢出需后续规则分级（已知披露，W6 不阻断）。
- 3 个未登记 plist（ledger-view / bdms.server / gateway）需 owner 裁决后补登记。
- C-09/C-16 红线分级矛盾（REDLINES v1.0）需 owner 明示裁决，本次保留披露。

## 5. 验证（Verification）

| 验证项 | 结果 | 证据 |
|---|---|---|
| 总纲 ≤500 行 | ✅ 405 行 | `wc -l 00-system-architecture-v8.md` |
| 12 篇有 W2 迁移对照表 | ✅ 12/12 | `grep -l "W2 迁移对照" docs/architecture/v8/*.md` |
| registry --validate 全过 | ✅ 178 路径/7 探针 | `capability_registry.py --validate` |
| manifest 三向一致 | ✅ 117=117 | `manifest_reconcile.py --strict` |
| pre-commit step 13 接入 | ✅ 语法 OK | `bash -n git-hooks/pre-commit` |
| 日级调度 bootstrap | ✅ launchctl 已载入 | `launchctl list \| grep manifest` |
| 生成架构视图 | ✅ Mermaid 5 层+横切 | `--emit-architecture-view` |
| v7.3 内容全量迁入 | ✅ ≥80% 覆盖 | 12 篇迁移对照表 |

## 6. 参考

- v7.3 基线：`docs/architecture/00-system-architecture.md`（只读）
- v8.0 总纲：`docs/architecture/v8/00-system-architecture-v8.md`
- 设计大纲：`tasks/in-progress/task-20270101-001/DESIGN-OUTLINE-v8.0.md`
- REVIEW-2 报告：`tasks/in-progress/task-20270101-001/research/09-design-review-2.md`
- W0 基线：`tasks/in-progress/task-20270101-001/research/10-w0-baseline.md`
