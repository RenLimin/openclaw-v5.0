# DESIGN-v1.1 — recalls 复用硬门槛 + 存量未召回清洗

> 日期：2026-12-01
> 前置：v1.0（DESIGN.md）建门解 dreaming 晋升死锁；v1.0 已接 launchd（见 VERIFICATION-v1.0）
> 触发问题：首轮 33 条晋升中 22 条是会话噪音/一次性流水，33 条全部 recalls=0、同分 0.3269

## 1. 事故复盘：加权评分为何挡不住噪音

v1.0 的可晋升判定（`build_plan`）：

```
promotable  ⇔  risk != high  ∧  !noise  ∧  score ≥ 0.30  ∧  days_seen ≥ 2
score = .40·recalls_norm + .25·days_norm + .20·conf + .15·occ_norm
```

- recalls=0 时，后三项上限 = .25·(7/7) + .20·1.0 + .15·(N/10) 即可越过 0.30；
  实测 floor = **0.3269**（陈年、多次出现、置信度中等的流水全及格）。
- `--apply` 的 fail-closed 只在**整批零召回**时拦（rc=2）；批里只要 ≥1 条带召回，
  其余 recalls=0 的条目**搭车全部写入** MEMORY.md。
- 结果：36 条晋升里 33 条 recalls=0，其中 4 条 Session Key/时间戳噪音、18 条一次性进度流水。

**根因一句话**：recalls（真实复用）被降权成 0.40 的加权项，而不是「有没有被复用」的前置资格。

## 2. 业界调研（官方/社区/开源）

- **MemoryOS**（Kang et al., EMNLP 2025 Oral, arXiv:2506.06329）：hot/warm/cold 三层，
  中期→长期个人记忆晋升用 **heat score = recency + access frequency + semantic importance**，
  「访问频率」是显式晋升维度；LoCoMo 上相对基线 +49% F1。
- **MemGPT/Letta**（Packer 2023, arXiv:2310.08560）：OS 式分页，记忆进出由检索驱动
  （archival_memory_search 命中才换入），本质是「被检索才有用」。
- **A-MEM**（NeurIPS 2025, arXiv:2502.12110）/ Mem0：离线 consolidation 策展，
  多会话沉淀 + 检索验证，而非单会话即时固化。
- 认知神经科学 reconsolidation：记忆在**被重新提取（retrieval）**时才再固化——
  「复用」是长期记忆成立的生物学前提。

**共识**：长期记忆的成立应以「被再次访问/复用」为前提。本组件的 recalls 正是 access-frequency
信号，应作为**硬门槛（gate）**，不是可被其他项凑分抵消的加权项。

## 3. 方案

### 3.1 新增硬门槛（shift-right 资格化）

可晋升判定改为：

```
promotable ⇔ risk != high ∧ !noise
             ∧ recalls ≥ MIN_RECALLS_FOR_PROMOTION(=1)   ← 新增硬门槛
             ∧ score ≥ min_score ∧ days_seen ≥ min_days
```

- 新增常量 `MIN_RECALLS_FOR_PROMOTION = 1`，CLI `--min-recalls`（默认 1），
  `--allow-unrecalled` 可显式关闭（仅紧急/回填用，默认安全）。
- 被门槛拦下的条目进 blocked 桶并标 `block_reason="no_recalls"`，与「分数不够」区分；
  报告新增 `blocked_no_recalls` 计数。
- **不删候选**：仍在 scores.json / dreaming 源文件，未来被召回（recalls≥1）自然重新晋升。

### 3.2 存量清洗：`--purge-unrecalled`

把 v1.0 误灌的 recalls=0 晋升块**从 MEMORY.md 降级回候选池**（非删除记忆）：

- 扫 MEMORY.md 中 `<!-- dream-promoted: fp -->` + 紧随内容行（render_entry 固定两行），
  解析块内 `recalls=N`；`N < min_recalls` 的整块移除。
- 默认 **dry-run**（打印将移除的 fp + 摘要，不写盘）；`--apply` 才写。
- 清洗后折叠多余空行；若某「## Dreaming 晋升」章节下已无任何标记，整节标题一并删除。
- **只动 dream-promoted 块**：逐行锚定标记，绝不碰 MEMORY.md 其他正文（吸取 11-30 正则截断事故）。
- 安全性：被移除条目的原始内容仍在 `memory/2026-*.md`（evidence 路径未动），
  且新门槛保证它们在真正被召回前不会被重新灌回。可逆、可复现。
- 幂等：二次运行 removed=0。

### 3.3 不做（取舍）

- 不做语义级「重要性」LLM 复审——离线、确定性、可测试优先；recalls 已是客观复用信号。
- 不自动提升阈值到 recalls≥2——当前样本仅 3 条 ≥1，先以 ≥1 止血，阈值保留可配。
- 不改 WEIGHTS 分值——加硬门槛后，score 只在「已获复用」的条目间排序，凑分路径已被切断。

## 4. 验收标准（机器门禁）

| # | 标准 | 门禁 |
|---|---|---|
| B1 | recalls=0 即使 score≥阈/days 足也**不晋升**，进 blocked 标 `no_recalls` | test_gate_recalls |
| B2 | recalls≥1 且其余达标 → 正常晋升；既有 fail-closed/幂等测试不回归 | 全套 pytest |
| B3 | `--purge-unrecalled` dry-run 不写盘；`--apply` 仅删 recalls<min 的块，保留 recalls≥min | test_purge_unrecalled |
| B4 | purge 不触碰 MEMORY.md 任何非 dream-promoted 正文；空章节被清理 | test_purge_unrecalled |
| B5 | purge 幂等（二次 0 removed） | test_purge_unrecalled |
| B6 | 真实 MEMORY.md：purge 后 36→仅保留 recalls≥1 的 3 条，其余 33 条源文件仍在 | 真实演练 + 校验 evidence 路径存在 |
| B7 | `--allow-unrecalled` 可显式恢复旧行为（逃生门） | test_gate_recalls |

## 5. 风险与回滚

- 误删风险：仅删 MEMORY.md 中的晋升**展示块**，源记忆 `memory/*.md` 与 scores.json 不动；
  git 可回滚；被召回后会重新晋升。
- 行为变更：默认更严，下一轮 launchd 起 recalls=0 不再写 MEMORY.md（这正是目的）。
- 回滚：`--allow-unrecalled` 即时逃生；代码回滚到 v1.0 提交即可。
