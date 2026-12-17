# ACCEPTANCE — CPR（L4）v1.0

- 状态：DESIGN 阶段验收标准（先于实现）· 2026-12-16
- 真实 E2E 用真实 HTTP/浏览器，禁 TestClient 替代网络/鉴权口径（CPR-NF-1）。
- 组件根：`L4-proprietary/components/customer-project-register/`；单测 `pytest tests/unit -q`，E2E `pytest tests/e2e -q`（带真实凭证，人工触发）。

## 1. 需求↔设计↔测试 追溯矩阵

| REQ | 要点 | DETAIL | 模块 | AC | 验证 |
|---|---|---|---|---|---|
| CPR-REQ-01 | ONES 全项目实时枚举 | §2 | adapters/ones_client | AC2/AC3 | E2E-合肥 + replay 分页 |
| CPR-REQ-02 | OA 归一召回去硬编码 | §3 | adapters/oa_ledger | AC2 | unit 四实例 fixture |
| CPR-REQ-03 | 工作项/义务+状态归一 | §2 | ones_client | AC2 | E2E 断言 1128/663 |
| CPR-REQ-04 | gate0 主体歧义 | §4 | identity/resolver | AC4 | E2E 梆梆21主体 + 同名排除 |
| CPR-REQ-05 | blocking 分块 | §4 | identity | AC4 | unit 召回率/复杂度 |
| CPR-REQ-06 | 三档映射 | §5 | linker/matcher | AC5 | unit exact/fuzzy/none + 多合同 |
| CPR-REQ-07 | gate1 后重校验 | §6 | engine | AC5 | 集成：裁决→重validate |
| CPR-REQ-08 | fail-toward-capped | §2 | ones_client | AC3 | replay「满页即末页」 |
| CPR-REQ-09 | ERROR 即停 | §6 | aggregator | AC6 | 集成注入违例 Ledger |
| CPR-REQ-10 | 渲染+契约校验 | §7 | render | AC6 | check_answer_contract exit=0 |
| CPR-REQ-11 | gate2 仅 external | §6 | engine | AC1 | 集成 internal/external 两路径 |
| CPR-REQ-12 | checkpoint 恢复 | §6 | state | AC1 | 中断→resume 不重取 |
| CPR-REQ-13 | 陈旧源降级 | §3 | oa_ledger | AC6 | 构造 8 天差快照→WARN+声明 |
| CPR-REQ-14 | 作废/重复金额 | §3/§5 | oa_ledger+agg | AC2 | 山东重复件回归 |
| CPR-REQ-15 | CDI flag 灰度 | §8 | cdi 接线 | AC7 | flag off/on 两路径+回滚 |
| CPR-REQ-16 | 复用L2/无副作用 | §9 | adapters/auth | AC8 | 静态扫描+人工确认 |

## 2. 四实例 expected-figure 数字回归表（AC2，事后参照，非冻结 golden）

| 客户 | OA 合同 | 有效金额 | ONES 项目 | 工作项 | 履约义务(done/open) | exact Link | 备注/专项断言 |
|---|---|---|---|---|---|---|---|
| 合肥梆梆 | 119 | ¥9,437,788（名义9,625,596−无效187,808） | 103（实时可复现口径，2026-12-17；历史锚点100见变更指针） | 1128 | 663（587/76） | 33（33 唯一合同号） | none 占位双侧；金额按全量合同口径，非映射行求和（映射行仅约¥2,724,900） |
| 山东城商行联盟 | 20 | 名义¥12,374,000/去重后¥11,524,000 | 42（14正式/28 POC提前） | 以报告为准 | 以报告为准 | 11 | **dedup 专项**：billid 9028/9113 duplicate_of，不双计；7 份2016-19历史合同走 none(contract 侧) |
| 华夏信用卡中心 | 27 | 以报告为准 | 20 | 以报告为准 | 114（已交付态71） | billid 关联（按实算） | 合同 billid=14032；状态归一以实测为准 |
| 中国建设银行 | 14 | ¥5,621,800 | 无 ONES 项目列（仅合同侧断言） | — | — | — | 仅对合同侧计数/金额断言，不臆造项目侧 |

> 口径纪律：所有"以报告为准/以实测为准"字段在 BUILD 取数阶段 dump 真值后回填，禁止编造；任一实例计数与已交付报告不符即 AC2 失败，须查口径而非改数。

## 3. AC 判定（对齐 OUTLINE AC1–AC8）
- AC1 五阶段可运行 + checkpoint 恢复 + gate0/1/2 行为（gate0/gate1 不可跳）。
- AC2 四实例数字回归表逐项一致（上表）。
- AC3 取数完整性：fail-toward-capped 正确，无 500 触顶漏项；replay 覆盖满页即末页。
- AC4 实体消歧：梆梆 21 主体不误合并、山东同名排除生效，gate0 拦截有 AmbiguityReport。
- AC5 映射：exact 自动/fuzzy 必进 gate1/none 双侧显式；gate1 裁决后重校验。
- AC6 PDL invariants 全过 + check_answer_contract exit=0；血缘回溯到 OA billid/ONES 任务号；陈旧源降级。
- AC7 换客户仅改客户名输入结构一致；幂等连跑一致；CDI flag off/on/回滚验证。
- AC8 pre-commit 0-11 全绿；registry 入册（`scheduling: on_demand` 显式、health=CLI 自检 on_demand 口径）；资产四同步；旧 id deprecated+supersedes 薄路由。

## 4. VERIFY 准出（DoD）
真实 E2E（合肥）跑通 + 四实例数字一致 + 独立 REVIEW 复审 B1/B2 关闭 + pre-commit 全绿 + registry/四同步 + owner 确认 → 冻结 v1.0 golden（首个客户实例）。

## 5. 变更指针（2026-12-17，owner 拍板方案B）
- **ONES 项目锚点 100 → 103（实时可复现口径）**：历史报告锚点 100 在本地全部 ONES 导出/视图/API 快照中无法复现（实测 103 实时 / 102 快照 = 37正式+36POC+28提前+1补充；签约视图客户去重49；合同号反查152；并集191）。
- 判定：历史 100 为「已交付报告时点」口径，现以**实时 GraphQL 项目名关键词召回 103** 为 E2E 断言锚点；差异 3 个 = 期间新增项目，可追溯（快照 2026-09-02 vs 实时 2026-12-17）。
- OA 合同侧锚点 119 对齐不变（=UNIQUE 口径，含 2 张无效；严格有效口径=116 供确收侧使用，两档已参数化于 cdi_bridge.Caliber）。
