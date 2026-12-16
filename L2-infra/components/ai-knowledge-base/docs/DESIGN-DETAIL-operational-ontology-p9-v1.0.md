# DESIGN-DETAIL — Operational Ontology P9：自主权阶梯 · 第一阶段「仅观测影子账本」v1.0

> L2 · ai-knowledge-base · 归属：Operational Ontology P9（P8.0/P8.1 之后）
> 版本 v1.0 · 状态：**设计待审（owner 未批准前不写建设代码）** · 2026-12-07 · Jerry 🦞
> 依据：`docs/research/ASSESSMENT-agent-autonomy-ladder-observation-v1.0.md`（业界三路调研）
> 上游：P8.0 评测层、P8.1 写效果边界（content_hash / readback / ont_audit_chain）

---

## 0. 目标与边界

**目标**：在**绝不放开任何自动执行**的前提下，建立一条 append-only「影子账本」，把每一次治理决策的**确定性策略假想裁决（hypothetical）**与**人类实际裁决（actual）**沉淀为可对账、可统计的数据，供 owner 未来按动作段、凭证据决定"能否、在哪个低风险段、按什么门槛"谨慎放权。

**本阶段恒定 L0（observe-only）**：
- 当前写路径语义**一字不改**——仍是 `propose → validate → human review(令牌) → commit`；OA 等不可撤销外部写继续冻结/人审。
- 新增机制**只观测、只读数**，对 agent **没有任何新的可写能力**。

**红线（沿用并强化 P4/P8）**：
1. 账本与指标**永不参与** allow/deny/commit 决策（评测/观测只产出度量）。
2. 不做自动晋升、不做"抽检自动放行"；任何梯级上升都是 owner 看完证据后的**人工 stage-gate**。
3. 不可撤销 / 外部 / 财务 / 法律影响动作**永不**进入可自动梯级（OA 提交、付款、删除等）。
4. 沉默≠同意：超时未审计为 `abstained`，fail-closed，不计入一致率。
5. 零新增第三方依赖（Wilson 置信区间用标准库实现）；不改 P1–P8 已上线语义。

---

## 1. 现状挂载点（已核实，非假设）

| 时点 | 现有代码 | 能拿到的数据 |
|---|---|---|
| propose | `ProposalService.propose_action` | 落 `ont_proposal`，P8.1 已算 `content_hash` |
| validate | `ProposalService.validate` → `guard.validate_proposal` | 确定性策略输出 `ok/violations`（=假想裁决原料），写 `validation_result`，**无副作用** |
| review | `ProposalService.review`（human/agent） | 人类 `approve/reject`、reviewer、令牌指纹；reject 已写 `ont_decision_record` |
| commit | `ProposalService.commit` + P8.1 | `content_hash` 重算比对、`ont_writeback_effect.outcome`、`ont_audit_chain` |

结论：假想侧挂 **validate**，实际侧挂 **review**，用 `proposal_id` + `content_hash` 对账。无需改动既有契约，仅在治理路径内**追加**写入。

---

## 2. 设计（四块，均可独立验收）

### O1 影子表（migration v16，纯新增、幂等、additive）

```sql
CREATE TABLE IF NOT EXISTS ont_autonomy_observation (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  proposal_id      INTEGER NOT NULL UNIQUE REFERENCES ont_proposal(id),
  action_type      TEXT NOT NULL,
  domain_id        INTEGER NOT NULL REFERENCES domain(id),
  risk_tier        TEXT NOT NULL,                 -- low|medium|high；来自 action_type 元数据，缺省 high(fail-closed)
  content_hash     TEXT,                          -- 复制自 ont_proposal（绑定"展示给人的那版"）
  policy_version   TEXT NOT NULL,                 -- 假想策略版本
  -- 假想侧（validate 时落）
  hypo_decision    TEXT NOT NULL,                 -- deny | escalate（L0 不允许出现 allow 自动执行）
  hypo_violations  TEXT,                          -- JSON
  hypo_ts          TEXT NOT NULL,
  -- 实际侧（review 时回填；未审前为 NULL）
  actual_decision  TEXT,                          -- approved | rejected | abstained
  actual_actor_kind TEXT,                         -- human | agent
  actual_token_fp  TEXT,                          -- 仅指纹
  actual_ts        TEXT,
  -- 对账（actual 落库时计算）
  concordant       INTEGER,                       -- 0/1
  discord_kind     TEXT,                          -- agree | would_allow_but_human_blocked | agent_blocked_but_human_allowed | human_edited | abstained
  -- 质量关联（事后可回填）
  write_outcome    TEXT,                          -- confirmed|indeterminate|failed（关联 P8.1）
  ladder_level     TEXT NOT NULL DEFAULT 'L0',
  created_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ont_obs_segment
  ON ont_autonomy_observation(action_type, risk_tier);
CREATE INDEX IF NOT EXISTS idx_ont_obs_unresolved
  ON ont_autonomy_observation(actual_decision);
```

- 每个 proposal **至多一行**（`proposal_id UNIQUE`）；只 INSERT/UPDATE 这一行，append 语义 + 不可被 agent 经 MCP/query 写入（写入点仅 ProposalService 内）。
- 历史 proposal（无观察行）不受影响；v16 不改任何热表结构（只建新表）。
- 可选：行内容纳入 P8.1 `ont_audit_chain` 的 `extra` 摘要（决策点已在链上），第一阶段建议**先不另造第二根链**，复用既有链做 tamper-evident，避免重复建设。

### O2 假想裁决纯函数（带版本、可单测、L0 不自动放行）

新模块 `ai_kb/ontology/autonomy.py`：

```python
HYPOTHETICAL_POLICY_VERSION = "p9-l0-v1"

def hypothetical_decision(guard_ok: bool, risk_tier: str) -> str:
    """L0 观察策略：永不输出'可自动执行'。
    - guard 判违规 -> 'deny'
    - guard 通过   -> 'escalate'（交人；L0 下 allow 集合为空）
    未知/高风险/策略缺失 -> fail-closed 归 'deny'。
    """
```

- 纯函数、确定性、零 IO，便于 TDD 与重放。
- **关键**：本阶段即使 guard 通过也只产出 `escalate`（"若当时自动"的影子动作=请人接管），`allow` 在 L0 不启用；这保证"假想"不会被任何路径误当成放行。
- `risk_tier` 从 `ont_action_type` 既有元数据读取；取不到按 `high`（fail-closed）。

### O3 治理路径内写入（不改契约，仅追加）

- `validate()` 末尾：在现有审计之外，**upsert** 影子行的假想侧（hypo_*）。validate 本就无副作用、可对 validated 重复读——重复 validate 不改写已存在假想（首次为准），保证"影子"稳定。
- `review()` 在 approve/reject 分支：回填 actual_*，并用纯函数对账：
  - `reconcile(hypo, actual, content_hash_now)` → `(concordant, discord_kind)`。
  - 对账映射：
    - hypo=deny 且人 reject → agree；hypo=escalate 且人 approve → agree（人接管后放行，符合 L0 预期）。
    - **hypo=escalate(guard 本会放行) 且人 reject → `would_allow_but_human_blocked`（最危险漏拦方向）**。
    - hypo=deny 且人 approve → `agent_blocked_but_human_allowed`（过拦；现状下人可推翻 guard 的边界需在测试中明确，若系统本不允许人批准违规提案，则该类不应出现，断言之）。
    - commit 时 content_hash 与影子行不一致 → `human_edited`/tamper 线索（P8.1 已硬拦，账本只如实标记）。
- 超时/长期未 review：不自动改状态；由报告查询把 `actual_decision IS NULL AND 超窗` 归为 abstained 视图（**不回写**为同意）。
- 写入与 review/commit 同事务（沿用 `record_no_commit` 模式），失败 fail-closed 不吞。

### O4 只读指标报告（不接决策）

`AutonomyObservation.report(action_type=None, risk_tier=None, window=...)` 返回：
- `n_adjudicated`（剔除 abstained）、`n_abstained`。
- 分段一致率 + **Wilson 95% 置信下界/上界**（标准库实现，给出公式与单测）。
- 危险方向计数：`would_allow_but_human_blocked` 数量及其比率的**置信上界**（趋零要求）。
- 过拦率、edit 率、abstain/超时率；关联 `write_outcome`（confirmed/indeterminate/failed）。
- 橡皮图章信号：审阅耗时过短 + 零编辑占比（提示该段人类标签可信度低）。
- 明确标注：**报告不输出"建议升级"动作**，只给数据；是否设、设多少晋升门槛由 owner 在阶段二审前定死。

---

## 3. 数据模型 / 迁移

- 仅新增 O1 一张表，`db.py` 注册 **migration v16 = `autonomy_observation_l0`**，随 ontology 表族幂等创建（仿 v15 写法）；v15 老库 → 统一入口 → v16，重复调用幂等。
- 不 ALTER 任何既有表（content_hash 已在 v15 存在，影子表只引用/复制）。
- 向后兼容：无影子行的历史 proposal 一切照旧。

## 4. 关键决策（含取舍）

| 决策 | 选择 | 理由 |
|---|---|---|
| 本阶段是否放权 | **完全不放，恒定 L0** | owner 拍板"仅观测"；业界 Stage1 shadow 同样只读 |
| 假想裁决来源 | validate 的确定性 guard 输出包一层 `hypothetical_decision` | 真实链路、可重放；不新造第二套策略 |
| guard 通过记成什么 | `escalate`（不是 allow） | L0 不允许任何"自动可执行"语义，fail-closed |
| 是否新建第二根哈希链 | **否**，复用 ont_audit_chain | 避免重复建设；决策点已上链 |
| 超时未审 | 报告视图归 abstained，**不回写、不同意** | 沉默≠同意 |
| 统计方法 | Wilson 区间（标准库） | 小样本不下结论；零依赖 |
| 指标是否驱动决策 | **绝不** | 延续 P8 红线；晋升是人工 stage-gate |
| 风险级取值 | 复用 action_type 元数据，缺省 high | fail-closed |

## 5. 验收标准（Verification 逐条核对）

1. **零行为变更**：现有 P1–P8 全量测试（L2 228+、集成、L3/L4 既有绿项）全绿；propose→validate→human-review→commit 契约与返回值不变。
2. validate 后出现且仅出现一行影子记录，`hypo_decision ∈ {deny, escalate}`，**任何用例都不出现自动 allow 执行**。
3. review approve/reject 后 actual_* 与 `concordant/discord_kind` 正确；构造"guard 放行但人拒绝"必落 `would_allow_but_human_blocked`。
4. content_hash 在 commit 时被改 → P8.1 拒绝照旧，且影子行可标记 edit/tamper 线索。
5. 长期未 review 的 proposal 在报告中计入 abstained，且**绝不**被算作同意或一致。
6. Wilson 区间：用已知样本手算对照（如 n、p 的上下界）验证；小样本（如 n<30）报告明确标注"不足以结论"。
7. agent 经任何既有 MCP/query 接口都**无法**插入/修改影子表（静态检查 + 接口面核查）。
8. migration v16：v15 库升级成功、幂等；历史 proposal（content_hash NULL/无影子行）流程不受影响。
9. 零新增第三方依赖（pip 依赖清单无 diff）。
10. 报告函数纯读，不返回、不触发任何 allow/commit/晋升动作。

## 6. 业界依据（摘自调研，详见 ASSESSMENT）

- 五级/六级阶梯 + shadow 起步 + 每段独立晋升（fintekcafe / Sobalabs 引 arXiv:2506.12469 / metacto / makeyouragent）。
- 晋升是"算术不是感觉"：95% 置信、约 300 已裁决样本/段；门槛部署前定死（fintekcafe / MindStudio）。
- Anthropic 2026：93% 提示被批=approval fatigue；有效监督是"能在关键处介入"，需甄别橡皮图章 ground truth。
- 风险动作执行前硬拦、沉默非同意、按可撤销性/blast radius 分级（LangGraph interrupt / NeuralTrust / Squirro）。
- 开源共性：策略前置 + 签名/哈希链决策记录 + 效果事后对账（MS AGT(MIT)、Verax(Apache-2.0)、Penholder、Oathline）。

## 7. 待审项（请 owner 拍板）

1. **本阶段范围确认**：O1–O4（影子表 + 假想纯函数 + 治理路径写入 + 只读报告），不含任何放权——是否批准建设？
2. `risk_tier` 来源：是复用现有 action_type 元数据字段，还是需要在 P9 补一个显式风险级映射（缺省一律 high）？（建议：先复用/缺省 high，不扩字段）
3. 影子写入是否在**首版即默认开启**（建议开启：纯追加、零外部副作用），还是加一个配置开关默认关？
4. 观测窗口/abstained 超限时长（仅影响报告口径，不影响写路径）取多少？（建议先 7 天，可配）
5. 晋升门槛（样本数、置信度、危险方向漏拦上限）**本阶段不设代码**，仅在报告中呈现原始指标；待阶段二立项前由 owner 据数据定死——确认此处理方式。

## 8. 明确不在本阶段做

- 不实现 L1+ 的任何执行/提权；不接 OA 真写（P4 仍冻结）；不做自动晋升开关；不做外部 WORM/时间戳锚定（沿用 P8.1 列为可选增强）；不新增依赖；不改评测层语义。
