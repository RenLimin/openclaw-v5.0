# DESIGN-v1.0 — 能力路由与编排层（Capability Routing & Orchestration Layer）

| 项 | 值 |
|---|---|
| 对象 | `L2-infra/components/capability-router/`（L2 基础设施组件） |
| 版本 | v1.0（详细设计） |
| 日期 | 2026-11-30 |
| 作者 | Lane D（Jerry 立项执行） |
| 状态 | **已闭环**（2026-11-30 建设完成，M-1~M-8 实测达标；见 VERIFICATION-v1.0.md） |
| 前置 | `PRD-capability-routing-orchestration-layer-v1.0.md`、`DESIGN-OUTLINE-...v1.0.md`、`ADR-202611-037`（accepted） |
| 关联 | `docs/architecture/intent-benchmark-20-calibration.md`（Q-2 定标待 Rex） |

> 本文件是 outline 的实现级细化，**不改变** outline 已定的模块划分/边界契约/层归属（L2、并入、复用 dag-orchestrator、只叠加不卸载）。立项前重复核查结论（2026-11-30 只读调研）：**无阻断性重复**——「L4 项目/合同汇总任务」（PJME/CME/PME 静态路由表 + CDI）是业务域内**人工维护的静态路由表**，本组件是横切 L2 的**动态能力检索-编排机制**，二者是消费/编排关系而非竞争。

---

## 1. 目标与范围（v1.0）

| 编号 | 功能 | 验收指标 |
|---|---|---|
| F-1 | 索引构建器：扫描 28 自建 skill（SKILL.md front-matter）+ registry.yaml → 归一化 `CapabilityRecord` 索引 | 索引与 registry.yaml 无漂移（断言测试） |
| F-2 | 意图解析器：自然语言 → 能力需求列表 + 槽位；规则优先 + 词法打分 | M-1 命中率 ≥90% |
| F-3 | top-k 检索器：召回（结构+词法）→ 精排 → top-k（k=5） | M-2 误召回 ≤10% |
| F-4 | 上下文增量注入器：把 top-k 增量渲染进会话上下文 | M-3 token 降幅可测 |
| F-5 | 编排决策器：mode ∈ {skill, agent, dag}；选图；绑定 inputs | F-5 判定准确率 ≥90% |
| F-6 | DAG 适配桥：plan → workflow YAML + inputs → 调 `dag-orchestrator/scripts/runner.py` | M-4 端到端真实跑通 ≥2 张图 |
| F-7 | registry 接线：消费 `agent-registry.AgentSpec`（`find_by_capability`/`instantiate`） | M-7 有生产调用点 |
| F-8 | 开关/降级：`enabled` 总开关 + `mode` + `fallback_policy` | M-6 降级回退 100% |

**明确不做（v1.0）**：语义向量检索（S-1）、学习式排序（S-2）、多运行时路由（S-3）、跨层 trace（S-4）；不自研底层并发/限流/队列（W-1）；不替换 `openclaw.json` extraDirs 加载（W-2）；不复制 `capability-registry`（W-3，精排**复用**其 `match_score/rank_query_hits`）；不动 registry.yaml / system_full_audit.py / openclaw.json（W-4）。

---

## 2. 模块设计（实现级）

### 2.1 `scripts/index_builder.py`（F-1）

```
输入：L2/L3/L4 自建 skills 的 SKILL.md + registry.yaml（只读）
输出：data/capability_index.json（CapabilityRecord 列表）+ 指纹（对 registry.yaml 内容哈希）
流程：遍历 skill 目录 → parse frontmatter（复用 kb_index 语义：name/description/触发条件）
      → 合并 registry.yaml 的 domain/authority 标注 → 归一化 CapabilityRecord
门禁：test_index_builder.py 断言「索引指纹 == registry.yaml 当前指纹」→ 无漂移
```

- **不写 registry.yaml**（Lane A/B 持有）；只读消费。
- `CapabilityRecord` schema 见 outline §5（运行时中立，不含 OpenClaw 专有字段）。
- 复用 `capability_registry._asset_docs()`（AGENTS.md 单一事实源红线）做 skill 枚举，不自造目录匹配。

### 2.2 `scripts/intent.py`（F-2）

```
输入：用户自然语言（会话首条/首段）
流程：规则优先（触发词表，可借鉴 PJME/CME 路由表触发词）→ 槽位抽取（项目/合同/产品/时间…）
      → 输出能力需求列表 [{capability, confidence, slots}]
输出：纯数据结构（intent 结果），不触运行时、不调模型
```

- 触发词表初版从 `intent-benchmark-20.yaml` 的 A/B 类意图 + PJME/CME SKILL.md 路由表抽取。
- **不做语义向量**（S-1 延后）。

### 2.3 `scripts/retriever.py`（F-3）

```
流程：召回（结构匹配：capability_tags 命中 + 词法匹配：trigger_hints/description 打分）
      → 精排（**复用 capability_registry.match_score/rank_query_hits**，import 不复制）
      → top-k（k 来自 config/router-policy.yaml，默认 5）
```

- 关键决策（调研建议，采纳）：**精排复用 registry 打分函数**，避免第三套打分口径。registry `--query 合同` 实测命中 9 条、中文整句未命中——retriever 需补**分词/短语切分**作为召回层，精排仍走 registry。

### 2.4 `scripts/injector.py`（F-4）

```
输入：top-k CapabilityRecord 列表
流程：渲染成增量文本（描述/触发条件/入口，限长）→ 拼入会话上下文
输出：只产出字符串；不持久化、不 truncate（压缩归运行时，B-5）
```

- 每会话注入上限 64 条（`config/router-policy.yaml`，超出按 k 截断）。
- 增量文本格式对齐既有 skill 描述风格（见 28 份自建 skill 的 description 现状）。

### 2.5 `scripts/planner.py`（F-5）

```
输入：intent + retriever top-k
流程：判定 mode ∈ {skill（单 skill 直达）/ agent（registry AgentSpec）/ dag（需编排）}
      → dag 时选图（从固化 workflows/ 选）→ 绑定 inputs
输出：plan 结构（纯数据）；不执行
```

- DAG 判定规则初版：意图含「多步/多组件/流水线」信号 → dag；单能力直达 → skill；agent 注册表有 capability 匹配 → agent。
- 判定准确率依赖基准集 `expected_mode` 定标（Q-2，P0 阻塞）。

### 2.6 `scripts/dag_bridge.py`（F-6）

```
输入：plan（dag mode）+ inputs
流程：组装 workflow YAML → 调 dag-orchestrator/scripts/runner.py <wf.yaml> --max-workers N
契约：子进程 JSON + exit code（沿用 runner.py 现有 CLI，不改 dispatch.py 默认后端）
```

- **契约澄清（调研发现，采纳）**：PRD F-6 写「调 runner.py CLI（子进程）」、outline §3.2 写「经 L1 RuntimeAdapter execute() 派发」、`dispatch.py` 实际是裸 subprocess openclaw（绝对路径兜底）——三处口径不一致。**v1.0 裁定**：dag_bridge 直接复用 `runner.py` CLI + 其 `--dispatch agent` 后端；RuntimeAdapter 只用于直连单 skill/agent 场景（planner 的 agent mode）。不在本组件内再造派发层。
- **前置**：dag-orchestrator SKILL.md 内嵌 4 模板（交付月报/确收月报/健康检查/数据质量审计）固化为 `dag-orchestrator/workflows/*.yaml`（调研实测 `tests/fixtures/` 为空，测试图来自 conftest 程序化构造）——F-6「真实跑 ≥2 张内置图」需要落盘图文件。此项作为 P3 阶段的第一任务。

### 2.7 `scripts/registry_client.py`（F-7）

```
输入：planner 的 agent mode 决策
流程：调 agent-registry 的 AgentRegistry ABC：find_by_capability(cap) / instantiate(spec, inputs)
依赖：L1 ABC 契约，不依赖 InMemoryAgentRegistry 具体类
```

- 消费方现状：agent-registry **零代码消费方**（调研实测）→ 本模块即 M-7 目标。
- registry.yaml 已把 L1 四组件声明 scope_exemptions（L46-50），本组件消费其 ABC **不产生 --coverage 缺口**。

---

## 3. 配置（config/router-policy.yaml）

```yaml
enabled: true            # 总开关；false = 全量目录注入（现状行为）
mode: inject-only        # inject-only（先只注入不路由）| full-route
k: 5                     # top-k（Q-3 建议 v1.0 固定 5）
max_inject_per_session: 64
fallback_policy: full-directory-injection   # F-8 降级 = 现状
```

- 首版默认 `mode: inject-only`：先验证注入层不影响现有行为，再切 full-route（分阶段灰度）。
- `enabled: false` 时全链路跳过，行为与现状完全一致（M-6 降级保证）。

---

## 4. 验收标准（M-1 ~ M-8）

| 指标 | 定义 | 目标 | 依赖 |
|---|---|---|---|
| M-1 | Hit@5：top-k 含 expected_top1 的比率 | ≥90% | **Q-2 定标（P0 阻塞）** |
| M-2 | 误召回率：top-k 中无关条目占比 | ≤10% | **Q-2 定标（P0 阻塞）** |
| M-3 | token 降幅：注入 vs 全量目录 | 可测为正 | 不依赖定标 |
| M-4 | 端到端耗时：意图→路由→DAG 执行 | P95 ≤200ms（路由段） | 不依赖定标 |
| M-5 | 单次注入 token 上限 | ≤64 条 × 描述长度 | 不依赖定标 |
| M-6 | 降级回退 | 100% 触发 | 不依赖定标 |
| M-7 | registry 契约接线 | 有生产调用点 | 不依赖定标 |
| M-8 | 运行时隔离 | 0 处 `import openclaw` | 不依赖定标 |

> **P0 阻塞项**：M-1/M-2/F-5 依赖 `intent-benchmark-20.yaml`（Q-2 四条争议：B-1/B-4/B-7/A-4 待 Rex 裁决）。**P1-P4 其余阶段可先行**（见 §7）。

---

## 5. 边界契约（沿用 outline §3，附 v1.0 裁定）

| 对端 | 契约 | v1.0 裁定 |
|---|---|---|
| capability-registry | 只读消费；精排复用 `match_score/rank_query_hits` | 采纳（调研建议） |
| agent-registry | 消费 ABC（find_by_capability/instantiate），不依赖具体类 | 采纳 |
| dag-orchestrator | 调 `runner.py <wf.yaml>` CLI，不改 dispatch 默认后端 | 采纳（契约澄清见 2.6） |
| L0-gateway | 零耦合（路由在会话内 prompt 组装阶段） | 采纳 |
| openclaw.json | 不动（只叠加注入层） | 采纳（W-2/W-4） |

---

## 6. 运行时隔离与可逆性（沿用 outline §5/§6）

- M-8 门禁：`tests/test_runtime_isolation.py` 静态扫描禁 `import openclaw`。
- 子进程一律绝对路径兜底（AGENTS.md 2026-11-19 教训）。
- `CapabilityRecord` schema 运行时中立（不含 OpenClaw 专有字段）。
- 功能开关 + 降级路径 = 现状全量注入，可逆。

---

## 7. 建设阶段与阻塞

| 阶段 | 内容 | 出口 | 阻塞 |
|---|---|---|---|
| P0 | Rex 定标 Q-2 四争议项 → 落 `tests/fixtures/intent-benchmark-20.yaml` | 基准集冻结 | **Q-2 待 Rex（阻塞 M-1/M-2/F-5）** |
| P1 | index_builder + 漂移断言测试 + CapabilityRecord schema | F-1 验收 | 无 |
| P2 | intent + retriever（复用 registry 打分）+ injector + planner | F-2/F-3/F-4/F-5 验收 | 部分依赖 P0 |
| P3 | dag-orchestrator 4 模板固化 → dag_bridge + registry_client | F-6/F-7 验收（M-4/M-7） | 无 |
| P4 | 开关/降级 + M-8 门禁 + VERIFICATION + 资产清单入册 | M-6/M-8 + 生命周期闭环 | 无 |

> 现状：**P0 阻塞中**（待 Rex 定标 Q-2）；P1/P3/P4 不依赖定标，可先行建设。

---

## 8. 关联资产

- PRD：`docs/architecture/PRD-capability-routing-orchestration-layer-v1.0.md`
- 设计大纲：`docs/architecture/DESIGN-OUTLINE-capability-routing-orchestration-layer-v1.0.md`
- ADR：`docs/architecture/adr/ADR-202611-037-capability-routing-orchestration-layer.md`（accepted）
- 定标文档：`docs/architecture/intent-benchmark-20-calibration.md`（Q-2 待 Rex 备注）
- 复用：`L2-infra/components/config/capability-registry/`（打分/仲裁）、`L2-infra/skills/dag-orchestrator/`（runner.py）
