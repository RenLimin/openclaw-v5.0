# ASSESSMENT — Palantir Ontology 对应资产优化空间评估 v1.0

> L2 · ai-knowledge-base / operational-ontology
> 版本 v1.0 · 日期 2026-12-06 · Jerry 🦞
> 性质：**调研评估（非建设）**。回答 owner："系统当前 Palantir Ontology 对应资产是否有进一步优化空间"。
> **owner 拍板记录（2026-12-06）**：① P8（评测层+写效果边界）确认立项；② P8.1 定为 P4 OA 真写回强制前置；③ P9 采纳方案 a（纳入路线图、阶段一只建观测账本）；④ 评估文档+三路证据已走资产闭环归档（commit b4f2051）。
> 方法：三路隔离子代理并行（官方 / 社区 / GitHub·ClawHub），交叉验证后综合。
> 子报告（原始证据，含全部 URL/日期/star/license）：
> `/tmp/ont-lane1-official.md`（官方，32 来源）·
> `/tmp/ont-lane2-community.md`（社区，~40 来源）·
> `/tmp/ont-lane3-opensource.md`（开源，~30 项目）

---

## 0. 一句话结论

**有优化空间，而且空间不小——但不是补 11-06 那份 v1.2 调研列的旧课。** 这一个月系统已把 v1.2 的六大差距基本建完（P1→P7，548 用例）。对照 2026-12 最新前沿，**真正的空白已上移一层**：我们把"**让 agent 安全地写**"做完了（结构/权限/审批/补偿），但业界这一个月的增量集中在"**怎么知道这套治理真的有效、写下去真的对、agent 能力该不该自动放宽**"——即**评测、效果闭环、治理可观测、自主权演进、本体自演化**五个新层。

底座判断（开源一路实测）：**不换底座、逐模式吸收、只抄设计不锁依赖**。我们 Python 自建栈与最对口的两个高 star 项目（NVIDIA/auto-ontology 19.4k★ Apache、microsoft/agent-governance-toolkit 6.6k★ MIT）同语言且许可友好；TS/Go 阵营不同构，其余或 breaking 频繁（sixb）或许可不干净（bkn/openai-evals）。**ClawHub 在"governed writeback action gateway"运行时品类仍是空白——我们已处品类前沿，不是追赶者。**

---

## 1. 现状基线（先厘清建到哪了，避免把已建当缺口）

| 能力 | 状态 | 落点 |
|---|---|---|
| Objects/Links 读模型 | ✅ P1–P4 | ontology 读模型 |
| ActionRegistry（action/function/writeback_steps） | ✅ | `ontology/actions.py`（494 行）+ AssemblyGate 运行期冻结 |
| 业务规则外置（preconditions） | ✅ | 纯函数 precondition |
| Proposal Gate（agent 只 propose，human 令牌才 commit） | ✅ | `ontology/proposal.py`（964 行） |
| Saga writeback（writeback-first / 逆序补偿 / dry-run / preflight / MIXED_AUTHORITY 拒绝） | ✅ | `connectors/saga.py`；P4 真 OA 写回仍冻结待授权 |
| 身份 run-token（agent vs human，commit 仅 human） | ✅ P6 | `identity_token.py` |
| 对象级 mandatory Markings + 行级 Visibility（clearance 四级 / deny 优先 / fail-closed / 高敏实时复查） | ✅ P7 | `markings.py` + 单一 PolicyEvaluator |
| Agent 消费（进程内 Toolchain + 外部 MCP，object→只读 SQL / action→一动作一工具） | ✅ P6 | `agent_toolchain.py` + MCP |
| 全量回归 | ✅ 548 用例 | L2 175 / L3 115 / L4 258+3skip |

**结论：v1.2（2026-11-06）列的差距 ①②③⑤⑥ 已闭合，④ 部分（审计覆盖本体动作，但同库、可被写、非防篡改）。下文缺口全部是"P7 之上"的新层。**

---

## 2. 三路交叉验证：被 2–3 路独立撞中的缺口 = 高置信

> 置信度规则：官方+社区+开源三路独立命中 = ★★★；两路 = ★★；单路 = ★。

### G1【★★★ 最高优先】缺"评测层"——治理机制本身不可测
**三路全部命中。**
- 官方：11 月 AIP Evals 长在 Workflow Lineage 图上（按资源看通过率、暴露"未挂评测/评测不完整"缺口）+ DevCon 7 **Ontology Snapshots**（生产对象快照沉淀为回归基准）；"评测 agent = 评测它对本体的编辑"。
- 社区：**pass^k**（单次 75% 成功率，连跑 3 次全中仅 42%）、**trajectory 顺序断言**（审批必须先于写入）、EIO-Agents 的"证据→PASS/REVIEW/BLOCK"可重算记录。
- 开源：NVIDIA/auto-ontology 的 **eval-lift**——同 agent 有/无本体"准确率↑·工具调用↓·token↓"量化本体价值；itseffi/agenticevals 轨迹级评测。
- **我们的缺口**：548 个用例测的是"机制对不对"（单元/集成），没有"**装上本体后 agent 任务完成率提升多少 / gate 该拦的拦住率 / 全链路 pass^k**"。preconditions 更没有"故意违规必须被挡"的故障注入回归。
- 关联硬证据：预印本实测——**通过全部 125 项测试的系统，仍有 46% 监督规则只活在 prompt 里**，植入 19 个故障有 6 个漏网。"测试通过率必须与形式化覆盖率一起读"。

### G2【★★★ 最高优先】写治理止于"事前/事务内"，缺"效果边界"闭环
**社区（IETF 草案）+ 开源（ActionRail）+ 官方（readback）三路收敛。**
- 我们 Saga 覆盖 dry-run+补偿，但都是**事前/事务内**。社区新一层在**事务后与证据学**：
  1. **exact-action binding**：commit 令牌绑定 proposal 的规范 `args_hash`，单次、过期；审批后参数任何变动必须重审（防"批准 A 执行 B"，含审批后目标被他人改动的 mutable target）。
  2. **接收方签署效果回执**：写成功以**下游系统签的回执 + 独立逐字段 readback** 为准，不信 saga 自报；批量写首条 **canary**。
  3. outcome 枚举显式含 **indeterminate/unknown**（不确定≠成功，补偿与对账据此设计）——直接关系 P4 OA 写回"不可补偿"语义。
  4. 审计 **append-only、位于 agent 写路径之外**（agent 可能被诱导删自己痕迹）。
- **值级实时接地**（开源 ActionRail，Apache/Py）：preflight 解决"权限/权威"，但"**permitted + well-formed 仍可能 wrong**"（已退款再退一笔、超额、账号对但客户错）——commit 前对实时 SoR 查参数值得 **allow/hold/block**，`hold` 可直接挂现有 ProposalService review 态，零结构冲突。

### G3【★★ 高】Proposal Gate 解决了"权限"，没解决"令牌是否被审慎使用"——审批疲劳
**社区 + 官方（可观测）两路。**
- Anthropic 自曝 Claude Code 权限弹窗**接受率 93%**；人均日干预 >50 次后驳回率趋零。human 令牌能 commit ≠ 人在认真审。
- 缺的度量：审批**停留时长**、逐 action class 的**驳回/修改率**、长期零驳回告警、定期**投毒探针**（插一个本应被驳回的提案）、超时 fail-closed 统计。
- 官方 Object Timeline 同方向：以**业务对象**为索引给 **waiting time（等人时长）/ agentic coverage（自动化比例）/ 编辑↔execution 反查**——直接量化人审是否成吞吐瓶颈。

### G4【★★ 高】审计"有"但不"防篡改"，且无合规对标
**社区（append-only/写路径外）+ 开源（microsoft/agent-governance-toolkit）两路。**
- 我们 `kb_audit_log`+`ont_decision_record` 与业务同库（SQLite），agent 写路径可达，非 tamper-evident。
- 可抄：每次 PolicyEvaluator 判定落"**生效策略版本 + 请求 + allow/deny + 理由**"的**哈希链**记录；直接套 **OWASP Agentic Top10 / AARM R1–R9** 做安全覆盖度自评（文档级即可，先不引库）。MS AGT 是 MIT/Py/6.6k★，唯一可能逐模块引入的高 star 项。

### G5【★★ 中】自主权是静态二元（agent 永远 propose / 人永远 commit），缺"按 action class 挣得的阶梯"
**社区（InfoQ 公用事业生产案例 + 多个 autonomy ladder）+ 官方（AIP Evolve）两路。**
- 社区模式：权限按 **action class × 环境**授，不跨类继承；晋升靠证据窗口（成功率/被拦次数/可逆性/blast radius/有无回滚）；**一次 critical incident 自动降级一级且成本极低**；基于防篡改行为账本。OpenAI《Jagged Frontier》佐证自治能力按任务类型极不均匀（10 月 46%，监控类 79%、推理代码 25%）。
- 与现有 identity run-token + ActionRegistry 天然契合：等级挂在 action 类 × run-token 交叉。低风险可逆动作证据达标后可免人工（保留抽样），高风险始终 gated。

### G6【★★ 中】缺对象级可观测与"长事务、可挂起恢复"的人在回路会话
**官方一路，但具体可抄。**
- 我们 Proposal Gate 是"点状态"人审；官方 Agent Stack 已演进到**跨小时/天、可挂起等人、跨应用续跑**的会话（typed context items + 事件/状态机 + session 独立 ACL）。
- 短期可先吸收 G3 的 per-object waiting-time 埋点（成本低）；长事务会话是更大架构，建议后置。

### G7【★ 中低成本】MCP 工具发现与分发：懒加载 + 服务端唯一目录/版本
**官方（Palantir MCP search_tools，默认开）+ 开源（FastMCP 4.2 SkillCatalogProvider）两路。**
- 工具变多后启动只暴露一个 `search_tools`，按需加载省 token；铁律"**发现只控可见性，不改服务端执行授权**"。
- ActionRegistry 导出的工具元数据做**服务端 catalog + 版本指纹**，agent 端不硬编码——补我们一动作一工具的分发/漂移治理。与 AssemblyGate 冻结理念一致。

### G8【★ 中】安全：补"模型出口密级闸门" + "策略试算器"
**官方一路。**
- 我们 Markings 管"读本体"；官方新增**LLM 出口 allowlist**：校验的是"该 session **整体可达**的每个 mandatory marking"，而非仅本次送模型的数据（防高密会话借低密 prompt 把高密上下文带进模型）；可按内部/外部模型分策略。低成本：调 LLM 前判一次"run-token 全部可达 marking ⊄ 模型 allowlist ⇒ fail-closed"。
- 行级 Visibility 加一个"**模拟某 clearance 用户能看到什么**"的 dry-run 试算 API（与现有 dry-run 基建同构）。

### G9【★ 后置/战略】本体"自学习尾部" + 可移植性对冲
**社区（Futurum/Databricks/NVIDIA）+ 开源一路。**
- 防静态本体"概念衰减"成 shelfware：从 query 日志/action 轨迹/人工改判中**半自动起草**新对象/链接/规则，**草案仍走 proposal 入库**（"人工认证关键头部 + 算法学习长尾"）。
- **可移植性是我们相对 Palantir 的最大优势，必须守住**：独立媒体批评 Foundry"Ontology 变 codebase、建设更容易但离开更难"。趁自研无锁定，把本体定义/action catalog 保持为**可导出开放格式**（关注 Apache Ossie、Neo4j Ontology Graph Spec、LinkML）。
- **GraphRAG 纪律**：独立评测 GraphRAG 多跳 65.3% vs 向量 28.9%，但**单跳常输给调优向量 RAG**——只在多跳/时间/全局摘要分流上图，不全域。

---

## 3. 优化项优先级与建议路线（Jerry 的 take）

> 原则：评测先行（没有度量，G3/G5 都无据可依）；效果闭环紧随（直接关系 P4 OA 真写回的安全）；战略项后置。**全部走"调研→DESIGN→测试→建设→VERIFICATION"闭环，本文不擅自动工。**

| 优先级 | 立项 | 对应缺口 | 价值 | 成本 | 建议 |
|---|---|---|---|---|---|
| **P8.0** | **Ontology Eval Harness**：action 评测套件绑定 + 故障注入（每规则一"必被挡"用例）+ 形式化覆盖率指标 + eval-lift 验收口径 | G1 | 让治理"可证有效"，也是后续自主权晋升的证据源 | 中 | **最先做**，纯加法、无写风险 |
| **P8.1** | **Write Evidence Boundary**：args_hash 精确绑定/单次/过期 + 写后 readback + canary + indeterminate outcome + 值级 grounding（allow/hold/block） | G2 | 直接补齐 P4 OA 真写回前置；防"批A执B/返回OK落错地" | 中高 | P4 启动前的**必要前置** |
| **P8.2** | **Tamper-evident 决策审计**：哈希链 + 策略版本/理由 + 脱离 agent 写路径；OWASP Agentic Top10 自评 | G4 | 合规、防灭迹；为自主权账本铺路 | 中 | 与 P8.1 共用"证据"基建，可合并设计 |
| **P8.3** | **审批质量遥测**：停留时长/驳回率/投毒探针/超时 fail-closed + per-object waiting-time/agentic coverage | G3 | 防橡皮图章，量化人审瓶颈 | 低中 | 依赖 P8.0 的度量框架，紧随 |
| **P9** | **Autonomy Ladder**：action class × 环境的等级账本、证据晋升、事故强制降级 | G5 | 低风险动作提效、高风险不放 | 高 | **已纳入路线图（拍板 a）**：阶段一只建观测账本（成功率/被拦次数/可逆性/回滚，零自动提交），需 P8.0/P8.2 证据积累后再议等级机制 |
| **P9/P10** | MCP search_tools + 服务端 catalog/版本指纹（G7）；LLM 出口 marking 闸门 + 策略试算（G8） | G7/G8 | 低成本硬化 | 低 | 可择机穿插 |
| **战略** | 本体学习尾部草案管道 + 开放格式导出；长事务会话（G6）；GraphRAG 分流（G9） | G6/G9 | 防衰减/防锁定 | 高 | 后置，先守可移植性底线 |

**明确不做**：不整体迁移任何开源底座；不引 sixb（breaking）/bkn/openai-evals（许可）；不为单跳查询上 GraphRAG；不在生产本体上跑任何"agent 改 agent"（AIP Evolve 红线，我们若做元优化也只在副本+人审）。

---

## 4. 需要 owner 拍板

1. 是否认可"**评测层（P8.0）+ 写效果边界（P8.1）**"为下一阶段（P8）前两项？
2. P8.1 是否作为 **P4 泛微 OA 真写回的强制前置**（我建议是——OA 写不可补偿，更需 readback/回执/indeterminate）？
3. ~~自主权阶梯（P9）是否纳入路线图~~ → **已拍板（a）：纳入路线图，但第一阶段只建观测账本，不放开任何自动提交**（2026-12-06 Rex）。
4. 要不要我把本评估 + 三份子报告按资产闭环**入库归档**（子报告从 /tmp 移入 docs/research/ 并登记）？

> 在拍板前：仅产出评估，未改任何系统代码；P1–P7 与 548 用例维持现状。

---

## 5. 来源与置信度

- 官方一手 ~23（palantir.com/docs announcements 2026-08~12、AIP Evals/Evolve、Agent Stack/Manager、Palantir MCP、Markings、DevCon 6/7）+ 二手交叉 ~9。
- 社区 ~40（IETF action-evidence-boundary/attestation-receipts 草案、Anthropic approval fatigue、arXiv 2611.36738/2612.05414、OpenAI Jagged Frontier、Futurum、InfoQ、NIST、LangSmith Tool Gateway、EIO-Agents）。
- 开源 ~30 项目（GitHub API 实测 star/license/更新日）+ ClawHub API 实测（writeback 品类空白）。
- 每条在子报告内标【事实/观点】+ URL + 日期，并甄别了"换名旧概念"（Agent Studio→Chatbot Studio、Workflow Builder→Lineage、Ontology MCP vs Palantir MCP）。
