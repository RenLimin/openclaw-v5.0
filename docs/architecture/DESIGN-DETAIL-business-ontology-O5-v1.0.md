# DESIGN-DETAIL — business-ontology O5：动作门禁复用（entity 图谱 ↔ Proposal Gate 桥接）v1.0

- 状态：**待 Rex 评审**（外向写能力，按铁律评审通过后才建设，本阶段不含实现）
- 日期：2026-12-17
- 作者：Jerry 🦞
- 上游：O1（9b0ecd3）/ O2（a20a453）/ O3（41e72c1）/ O4（f276f90）/ O4.5（c9f59d2）
- 层级：L2（ai-knowledge-base）；首个受益域 L4 product-kb（已落地 586 对象 / 578 边）
- 方法基线：BUILD-RULES-asset-construction-v2.0（设计→评审→建设→验证）

---

> **实施结果（2026-12-18，已建成；Rex 批准方案 A + frozen 首版后落地）**
> - **投影器** `ai_kb/ontology/projection.py`：只投影 obj_candidate.status=confirmed 的 entity
>   （46 个 pending 派生对象不投影）；canonical_key=code；projected_at 幂等保留；
>   二次 reconcile 全 in_sync 零重复；orphan 检测（entity 已无 confirmed 候选→报告不删）。
> - **产品域动作** `ontology_actions/`：装配 `set_product_status`（human 级），
>   handler 状态机 active→controlled/reported/retired、controlled/reported→retired、
>   retired 终态不可回跳；AssemblyGate 装配期开/运行期关。
> - **CLI**：`ontology reconcile`（dry-run/正式）+ `ontology action`（propose/validate/review-commit），
>   复用 ProposalService 五态，agent 审 human 级动作被引擎拒。
> - **真实 pilot**（真实产品实例，frozen 语义）：
>   - reconcile 投影 **586**（8 线+193 产品+385 SKU），46 pending 零投影，orphan 0，
>     二次 reconcile 全 in_sync；
>   - 动作 e2e：agent propose → validate OK → preflight dry-run → agent 审被拒（PermissionError）
>     → human review+commit committed；非法转移（active→active、retired→active）被 handler 拒；
>   - decision 链可回放，change_set 记录 before/after；
>   - L4 product_kb.db sha256 前后一致（9dea6931…），零真实写。
> - 测试：新增 9 用例；ai-kb 全量 **305 passed** 零回归；合同域 **711 passed 零回归**。
> - 首版连接器 NullConnector（仅库内变更，动作本体侧闭环可逆）；
>   真实 L4 写回为 O5.1（需 Rex 提供写契约+白名单+当次授权）。


---

## 1. 关键事实（先对账，结论基于实测而非猜测）

**O5 要的"受治理动作层"在引擎里已经存在，且在合同域实战跑通。** `ai_kb/ontology/` 现成零件：

| 零件 | 文件 | 职责 | 合同域使用 |
|---|---|---|---|
| ActionRegistry / AssemblyGate | `actions.py` | 动作类型注册；装配期开闸、运行期关闸（结构/数据通道分离） | ✅ |
| ProposalService | `proposal.py` | propose→validate→review→commit 五态提案 + 快照 + 幂等 + Saga | ✅ |
| 确定性前置校验 | OutputGuard + L3 handler | 合法状态转移/权限，无副作用 | ✅ |
| IdentityAuthority / Token | `identity_token.py` | agent 只能 propose、**human 令牌才 commit** | ✅ |
| Markings ABAC | `markings.py` | 对象级强制标记/许可 | ✅ |
| DecisionService | `decision.py` | 决策链回放/审计 | ✅ |
| Connector + Frozen 端点 | `connectors.py` / 合同域 `write_endpoint.py` | 默认 fail-closed，未授权绝不真写 | ✅ |

**唯一缝隙（O5 全部工作收敛于此）**：`ProposalService._build_snapshot()`（proposal.py:216）的封闭世界假设只读 `ont_identity`：

```sql
SELECT * FROM ont_identity
WHERE domain_id=? AND object_type=? AND canonical_key=?
```

对象不存在 → `closed world` 直接拒绝提案。而 O2–O4.5 确认的真实业务对象落在 **`entity`** 表（586 个产品对象），**不在 `ont_identity`**。结果：**图谱里的产品对象当前"能查不能操作"**——对它们提任何动作都会被封闭世界拒绝。

两套对象模型并存（实测）：

| | 静态图谱模型（O1–O4.5） | 动态动作模型（既有） |
|---|---|---|
| 表 | `entity` / `entity_attr` / `kb_relation` | `ont_identity` / `ont_identity_alias` |
| 身份键 | `(domain_id, entity_type, code)` 类型作用域 | `(domain_id, object_type, canonical_key)` |
| 状态 | schema 标准态（active/controlled/…） | ont_identity.status 单字段 + metadata 镜像 |
| 生产路径 | 适配器/对象化确认 | 合同域 `ContractRegistry.register` 手写双写 L4+identity |
| 唯一约束 | `UNIQUE(domain,type,code)`（v18） | `UNIQUE(domain,type,canonical_key)` |

## 2. 问题陈述

让 `entity` 图谱中**已确认**的业务对象能被既有 Proposal Gate 操作，且：
1. 不重写已验证的动作管线；2. 合同域**零回归**；3. 权威库 L4 默认只读，未授权绝不真写；4. 可逆、可对账。

## 3. 方案比选

### 方案 A：单向投影层（推荐）
`entity` 确认为图谱 SSOT；新增投影器把**已确认 entity** 幂等镜像成 `ont_identity` 行（canonical_key=code、system_of_record 取注册的 authoritative_source、metadata 存 entity 指针+证据等级）。Proposal Gate 一行不改。合同域直接注册 ont_identity 的路径与投影并存、互不影响。

- 优点：复用全部已验证治理；不动封闭世界核心；投影可随时 drop 重建；符合 OUTLINE §4.4"写动作复用既有门禁，不新造"。
- 代价：双写一致性 → 单一投影函数 + 对账探针兜底。

### 方案 B：改造 Proposal Gate 直接读 entity
`_build_snapshot` 加 entity 回退。
- 否决：动了合同域在用的封闭世界核心，回归面大；code 类型作用域 vs canonical_key 语义不同；status 模型不同。为收益承担不必要风险。

### 方案 C：统一单一对象模型（长期）
把 ont_identity 能力并入 entity、迁移合同域。
- 否决于本阶段：大重构、高风险。列为 **O6 演进项**，待投影层积累一致性经验后再评估。

## 4. 推荐方案 A 详设

### 4.1 投影器 `ontology/projection.py`（新增，纯函数 + 幂等 upsert）
- `project_entity(db, registry, entity_id) -> identity_id`：
  - canonical_key = `entity.code`（域+类型内已唯一 v18，满足 ont_identity 唯一约束）；
  - object_type 同名映射；system_of_record = ObjectType.authoritative_source（product → `product-kb`）；
  - status 透传标准态；metadata = `{"entity_id", "attrs", "evidence_grade", "projected_at"}`；
  - 已存在（按 domain/type/key）→ 更新镜像不重建；
  - `entity.aliases`/code → `ont_identity_alias`（让 resolve 命中原始码）。
- 只投影 **status=confirmed 落库的 entity**；pending/rejected 候选绝不投影（守住封闭世界=只有人确认的对象可操作）。
- `reconcile_identities(db, domain_id)`：批量补齐 + 漂移修正，返回 `{projected, updated, in_sync, orphan}`；orphan = identity 投影存在但 entity 已不存在/被撤（报告，不自动删）。
- 幂等：连跑两次结果相同、无重复行。
- **无需新 migration**：kinetic 表已存在（`init_ontology_tables` 建 ont_identity），provenance 进 metadata；产品实例 reconcile 时确保 kinetic 表初始化。

### 4.2 触发时机
- 首版：**显式 `ontology reconcile-identities` 命令 + 对账探针**（处理已落地的 586 个，且可重复）。
- 可选增强（评审决定）：O2 `confirm_candidate` 成功后内联调用投影，使新确认对象即时可操作。建议首版先显式、跑稳后再加 hook，避免改动 O2 关键路径。

### 4.3 产品域首个 Action：`set_product_status`
- 参数：`product`（canonical_key=code）、`target_status`；
- 确定性 handler 校验合法生命周期转移（建议有向图：active→controlled/reported/retired，retired 终态，禁止回跳等，具体边评审定）；
- 权限：human 级动作，agent propose 到 validated 必停，human 令牌才 commit；
- 写回连接器：**首版 ProductFrozenConnector 默认 fail-closed**（同合同域 OA 红线）——只跑通"对象可提案/可校验/可审计"，**不真改 L4**；真实写回 product_kb 列为 **O5.1**，需 Rex 提供写契约 + 单据白名单 + 当次授权后才换真实连接器。

### 4.4 CLI
- `ontology reconcile-identities --db <实例> [--domain product] [--dry-run]`
- 动作提案复用既有 `ontology proposal` 子命令（propose/validate/review/commit），不新造。

## 5. 安全模型（全部复用，不弱化）
- 封闭世界：只有已确认+已投影对象可被提案（pending 不可操作）。
- 默认 fail-closed：ProductFrozenConnector 在 O5.1 闭合前任何真写抛错，效果证据落 indeterminate，绝不自证成功。
- human-commit：agent 令牌到 validated 止；commit 仅 human 令牌。
- AssemblyGate：动作注册只在装配期，运行期关闸。
- 全程只读 L4；O5 不对权威库做任何写。
- 审计：DecisionService 决策链 + proposal 五态 + idempotency_key 可回放。

## 6. 验收标准
1. 586 个已确认产品实体 reconcile 后在 ont_identity 一一成像，计数一致；二次 reconcile 全 in_sync、零重复。
2. 46 个 pending 派生对象**不**成像；对其提动作仍被封闭世界拒绝。
3. 端到端：对某产品 `set_product_status` 走 pending→validate；合法转移通过、非法转移被 handler 拒；agent 令牌 commit 被 PermissionError 拒；human 令牌到 committed（frozen 连接器下真写被拒、状态可审计）。
4. 投影漂移探针：人为制造 entity/identity 不一致能被 reconcile 报告检出。
5. 合同域全量测试 + ai-kb 全量测试**零回归**；真实 product_kb.db sha256 前后不变。
6. 新增单测覆盖：投影幂等/别名/只投影 confirmed/状态同步/orphan 报告/动作五态/越权拒绝。

## 7. 风险与边界
- 双写漂移：单一投影函数 + reconcile 探针 + 后续可做定时对账（参考既有 scheduler-guard 教训：声明调度意图）。
- 键语义：product 与 sku 共码在 entity 靠 type 区分；投影到 ont_identity 同样按 (domain,type,key) 唯一，天然不撞。
- 不做：真实 L4 写回（O5.1）、合同域迁移（O6）、link→动作依赖（快照是对象级，关系不参与首版）。

## 8. 待 Rex 拍板
1. 方案 A（单向投影 + 复用 gate）是否认可？
2. O5 首版是否限定为"投影 + dry-run 动作打通"，真实 L4 写回留 O5.1（抓写契约后再开）？
3. 首个动作定 `set_product_status`，合法转移边如何定？
4. 投影触发先显式 reconcile（推荐）还是 confirm 即投影？
