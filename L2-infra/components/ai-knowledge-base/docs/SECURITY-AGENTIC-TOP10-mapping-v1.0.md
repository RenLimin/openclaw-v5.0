# 安全对标映射 — OWASP Agentic Top10 / AARM vs Operational Ontology P1–P8

> L2 · ai-knowledge-base · 2026-12-06 · Jerry 🦞
> 性质：**文档级合规自评**（DESIGN P8 §2 B4）。依据系统**已建成并经测试锁定**的能力逐条映射，
> 不夸大、不引库。状态口径：**Full**=有机制+有测试门禁；**Partial**=机制部分覆盖/有边界；**Gap**=未覆盖。
> 对标框架：OWASP Agentic Applications – Top 10（2025/2026 社区版）+ MITRE ATLAS/AARM 风格 agentic 风险族（R1–R9）。

| 风险族 / Top10 | 含义 | 本系统对应机制 | 状态 |
|---|---|---|---|
| 工具滥用 / 越权调用（Tool Misuse, AARM R3） | agent 调用未授权或超范围工具/动作 | **ActionRegistry** 注册动作/函数；**AssemblyGate** 运行期冻结结构注册（open_by_default=False）；run-token scope 限定 `verb:action:domain`，越权 ScopeDenied | **Full** |
| 权限提升（Privilege Compromise, Top: 权限与身份） | agent 自报身份/提权 | **identity run-token**：claims 由签发方写入（含 markings/clearance），agent 无法自报提权；commit 仅 human/operator 令牌，agent 令牌到 validated 即止 | **Full** |
| 资源/数据越权访问（Data/Object-level AuthZ） | 横向越权看到/改到无权对象 | **P7 mandatory Markings + 行级 Visibility**：单一 PolicyEvaluator、clearance 四级、deny 优先、fail-closed、高敏 review→commit 间隙实时复查（realtime_assert）、grant 90 天上限 | **Full** |
| 不可信动作的未授权提交（Unauthorized Commit / 人审绕过） | agent 跳过人审直接落写 | **Proposal Gate**：agent 只 propose/validate；commit 无对外工具/端点，仅 human 令牌 review 触发；validated≠committed 不变量有测试锁定 | **Full** |
| 审批后篡改 / 混乱代理（Approved-args tampering） | 批 A 执 B、审批后改参数/目标 | **P8.1 content_hash 精确绑定**：propose 落 SHA-256(action,refs,params)，commit 重算比对，不符即 EvidenceMismatch 拒绝 + 高风险审计 + 哈希链 denied 记录 | **Full**（P8.1 新增） |
| 幻觉/谎报写成功（Spoofed Execution / False Success） | 连接器自报成功但实际未达 | **P8.1 写效果边界**：写后独立 readback + 接收方回执；readback 不符即 failed；无回执且读不到 = **indeterminate**（不当成功）；落 `ont_writeback_effect` | **Partial**：机制/测试就位，但真实外部 readback（OA）随 P4 解冻才落地；当前 NullConnector=confirmed、无 read 路径连接器=indeterminate |
| 记忆/审计投毒与灭迹（Audit Tampering, AARM R6） | agent 被诱导删改自己的痕迹 | **P8.1 ont_audit_chain 防篡改哈希链**：seq+prev_hash+payload_hash，写入点只在治理路径（PolicyEvaluator/commit），agent 经 MCP/query 无写入口；任意改链 verify 即检出 | **Partial**：单库哈希链可检测篡改但非外部 WORM；跨库/外部锚定（可选）未做 |
| 注入与非确定规则逃逸（Prompt/Rule Injection, Top1） | 监督规则只活在 prompt、被注入绕过 | 规则外置于**可执行 preconditions**（纯函数，OutputGuard 沙箱执行）；**P8.0 故障注入 block 用例 + 形式化覆盖率**把"规则是否真可执行"变可测 | **Partial**：可执行绑定与可测性就位；formalization_coverage 目前需人工扩套件，尚无 CI 强制阈值 |
| 资源耗尽 / 无限自主循环（DoS / Excessive Agency） | agent 无界自动执行 | 自主权当前钉死 L0（agent 永不自动 commit）；**P9 自主权阶梯已立项但阶段一只观测**，不放开自动执行 | **Full（现状保守）**；P9 放开前需另批 |
| 供应链 / 依赖投毒（Supply Chain） | 引入恶意/不稳定第三方 | P1–P8 **零新增第三方运行时依赖**（仅标准库 hashlib/json）；开源对标只抄设计不锁依赖 | **Full** |
| 敏感数据出域（Data Exfiltration / 出口密级） | 高密上下文被低密模型/外发带出 | P7 管"读本体"；模型**出口 marking allowlist**（按 session 整体可达密级拦截）= G8，**尚未建** | **Gap（已识别，G8，后置）** |
| 治理有效性不可证（Eval/Assurance Gap） | 测试全绿但治理实际无效 | **P8.0 Ontology Eval Harness**：真实链路 pass@1/pass@k、故障注入、trajectory 顺序断言、形式化/故障注入覆盖率 | **Full（框架）**；用例覆盖广度待持续扩充 |

## 关键残余风险（诚实清单）

1. **真实外部 readback/回执未落地**：依赖 P4 OA 解冻；在此之前任何外部写都只能到 indeterminate，不得宣称 confirmed。
2. **审计链非外部锚定**：单库哈希链能检测、不能阻止有库写权限者重算整条链；如需强保证，后续接外部 WORM/签名时间戳（G4 延伸，未建）。
3. **形式化覆盖率无 CI 硬阈值**：当前可查但不阻断；建议后续把"每个 action 至少 1 条 block 用例"纳入 pre-commit 门禁。
4. **模型出口密级闸门（G8）= Gap**：高密 session 借低密 prompt 外带的场景尚未覆盖。
5. **P9 自动放权未启用**：当前所有动作 L0 人审；阶梯只观测，零自动提交。

> 本文件为自评，不替代正式渗透测试；映射的每条 Full 都能在 tests/ 下找到对应用例，Partial/Gap 已显式标注边界。
