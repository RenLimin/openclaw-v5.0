# DESIGN-DETAIL — 客户项目汇总台账引擎（CPR）v1.0（待评审）

- 状态：**DESIGN detail，已按独立评审 REVIEW v1.0 对齐 PDL r1（E-3/C8/C12/数字锚点）** · 2026-12-16 · Jerry🦞
- 上游：`DESIGN-OUTLINE-customer-project-register-v1.0.md`；父契约 `DESIGN-DESIGN-project-delivery-ledger-v1.0.md`（PDL）
- 落层：L4 `L4-proprietary/components/customer-project-register/`
- 强制前提：**实现 PDL 端口契约、复用 PDL 不变式，不重定义台账规则**

> 本文定 HOW：Bangcle ONES/OA 适配器、主体消歧、XSZS↔SSXM 映射、引擎复用 CDI、CDI 接线、迁移回滚、任务拆分。

---

## 1. 目录结构

```
L4-proprietary/components/customer-project-register/
├── SKILL.md                     # L4 薄入口（意图识别/参数归一/路由），不含自由流程
├── config.example.yaml          # team_uuid / 阈值 / done 状态集 / OA 台账路径
├── docs/  (OUTLINE/DETAIL/VERIFICATION/OPERATIONS + 本文链接)
├── cpr/
│   ├── engine.py  state.py      # 重构复用 CDI 状态机/checkpoint
│   ├── cli.py
│   ├── adapters/
│   │   ├── ones_client.py       # implements PDL ProjectSource（GraphQL 实时）
│   │   ├── oa_ledger.py         # implements PDL ContractSource（OA 台账过滤）
│   │   └── auth.py              # 复用 ones-auth / oa-session，绝不存凭据
│   ├── identity/resolver.py     # Bangcle 主体消歧 + blocking
│   ├── linker/matcher.py        # XSZS↔SSXM，调 pdl.scoring
│   ├── aggregator/build.py      # 组装 Ledger，调 pdl.validate_ledger
│   └── render/                  # md_p2.py / xlsx.py（L4 渲染，PDL 不含）
├── tests/                       # 真实 HTTP 标记 + 单测；fixture 来自四实例脱敏样本
└── storage/                     # raw / artifacts / cpr.db（checkpoint，gitignore）
```

## 2. ONES 适配器（实现 PDL ProjectSource）

基于本会话实测有效的方法（`L3-business/skills/bangcle-project-summary/references/ones-query.md` 固化）：
- 端点：`POST https://ones.bangcle.com/project/api/project/team/<team_uuid>/items/graphql`，头 `Ones-Auth-Token`（token 由 `ones-auth` 提供，不入库不入 markdown）。
- `enumerate_projects`：先 `tasks(filter:{name_match:<客户>})` 取项目 uuid（**不用周报 CSV**），再逐项目 `tasks(filter:{project_in:[...]})` 分页拉全工作项；`page_capped` **fail-toward-capped**（评审 E-3）：仅当源显式给末页信号（has_next=false 或返回数<page_size）才 page_capped=false；满页但无末页信号一律判 true=缺陷，禁止"不知道全不全当全"。
- 项目类型归一：名称规则 `POC→poc`、`提前实施→pre_sales`、`补充协议/变更协议→supplement`、含合同号/正式名→formal，否则 unknown（**不丢项**）。
- `enumerate_obligations`：`issueType.name=="项目履约义务"`（uuid 先 `issueTypes` 内省，不硬编码 uuid）。
- 状态归一 done 集合（config 可配）：`{已完成, END, 验收文件已归档, 交付邮件已归档, 已完成验收并归档, 义务已拆分, 实施已完成}` → done；其余 open；原值入 vendor_ext。
- 时间：Task 字段微秒、评论秒，统一 Asia/Shanghai。
- P-cov-4：限流（801）/接口异常抛 `SourceUnavailable`，不返回空集冒充成功。

## 3. OA 适配器（实现 PDL ContractSource）

- 首选实时台账导出（复用 `oa-ledger-export` / delivery-center）；允许使用已落盘 CSV 但必须在 FetchProof 记录 `fetched_at`，与 ONES 快照差 >7 天触发 PDL `W-STALE-SOURCE` + 报告降级声明。
- 客户过滤**废弃 CDI 硬编码"前4字"**：改为 PDL `normalize` 归一后，在「客户名称」「最终用户名称」两列做"候选召回 + 主体白名单确认"。
- 金额：`amount` 数值化；`status∈{作废,无效}` 不计入有效金额（PDL I-AMOUNT），单列剔除项（本次合肥实测：119 条 ¥9,625,596，剔除 2 条无效 ¥187,808 → 有效 ¥9,437,788）。
- 输出 Contract，billid/流程号入 vendor_ext。

## 4. 实体消歧（identity/resolver，PDL identity 规则的 Bangcle 实现）

- **blocking 分块**（dedupe 思想，降比对）：以归一客户名前缀 + 销售主体建立 block，先召回 OA/ONES 候选主体。
- Bangcle 销售主体白名单（config，**非硬编码**）：合肥梆梆/梆梆金服/梆梆金信/湖北梆梆… 共 21 家；命中多个不可合并主体 → `resolve_state=ambiguous`，输出歧义清单进 **gate0**（本次实测：合肥梆梆 100 项目，其他 20 家各是独立甲方）。
- 同名地域排除：以 exclude 列表表达（如"山东城商行"排除山东航空/广电/高速/金融/云擎/农信）。
- resolve 唯一后才允许 S2 取数（I-ENTITY）。

## 5. 合同↔项目映射（linker/matcher）

三档，置信机制调 `pdl.scoring`，权重在 L4 config：
- **exact**：工作项/字段名正则 `XSZS[0-9A-Za-z-]+` 命中 OA 合同号（本次合肥 33/100、山东 11 精确即此法）。evidence=verified，自动。
- **fuzzy**：无合同号时，signals = 最终用户相等 + 年份相等 + 产品重叠 + 名称相似度，经 `pdl.score_link/bucket` 落入 fuzzy → **强制 gate1 人工**，写 `gate1_decided`。年份取 SSXM 编号中的年份段（`SSXM-YYYY-…`），OA 侧取合同签订/生效年份字段（台账 qs/签约日期列，BUILD 取数阶段先 dump 列名真值确定，评审 C12）；名称相似度用 token_sort_ratio；权重/阈值在 config。
- **none**：POC/pre_sales/历史无号 → 生成 confidence=none 的 Link 显式占位（I-NONE-EXPLICIT），列出但不配对。
- 一个项目命中多合同号（本次存在）→ 全部入 Link，标记一项目多合同，不擅自择一。

## 6. 引擎 / 状态 / 闸（复用 CDI）

- 复用 CDI `engine.py`（拓扑驱动）+ `state.py`（SQLite checkpoint、断点恢复、事件），CPR 拓扑为 S1..S5。
- 闸：`gate0` 实体确认、`gate1` fuzzy 映射确认、`gate2` 对外稿签发（仅 audience=external）；决策落事件，可跨天恢复。internal 轻产物（MD+Excel）gate2 可配跳过，但 gate0/gate1 不可跳。
- S4 出口强制调 `pdl.validate_ledger`（now/stale 阈值由引擎注入）：有 ERROR → state `_event=fail`，禁止进入 S5。
- **gate1 决策回写时序（评审 C8/E-6）**：人工对 fuzzy Link 裁决 → 回写 confidence(exact/none) 与 gate1_decided=true 及证据 → **重跑 validate_ledger**（I-FUZZY-GATE/I-LINK-BUCKET/I-NONE-EXPLICIT 可能因改判而变化）→ 全绿方可进 S5；未重跑校验不允许渲染。
- 进度条铁律：job 表异步 + 前端轮询（>10s 操作）。

## 7. 渲染（L4，PDL 不管）

- `md_p2.py`：P2 project-answer-spec 报告（溯源链/总览/实体/项目清单/履约结构/风险/质量信号/降级声明），落盘跑 `L2-infra/prompts/tools/check_answer_contract.py`，非 0 阻断。
- `xlsx.py`：交付台账（列继承 PDL 模板 + Bangcle 可选列），行数==projects/work_items 校验。
- raw JSON 落 `storage/raw/<task>/`；产物落 `analysis_output/` 或 storage/artifacts。

## 8. CDI 接线（重构，非破坏）

1. `cdi/runner/steps/n2_collect.py`：删静态周报 CSV 快路径，改为调用已过 gate0 的 CPR `collectors`（或读 CPR 产出的 Ledger）。
2. `cdi/runner/ledger_source.py`：删除硬编码前4字，转发 CPR `adapters/oa_ledger`。
3. CDI 六产物中的 P1 项目汇总 / P2 签约事实源直接消费 CPR Ledger（CPR 作上游，已拍板）。
4. 保持 CDI 对外签发/HITL 语义不变；分两步小 PR：先并行接入（feature flag），四实例回归通过后再切默认、删旧路径。

## 9. 迁移与回滚
- 旧 `bangcle-project-summary`：通用段迁入 PDL，专有段迁入 CPR references；旧 SKILL.md 改为**薄路由**（指向 PDL+CPR），保留一个发布周期。
- CDI：feature flag `cdi.use_cpr=false→true`；回归不过即切回旧 n2（旧代码保留至 golden 冻结后删）。
- 全程不改共享 index；大改动用隔离 index + old-value 守卫（沿事故红线）。

## 10. 测试策略（真实路径，禁 TestClient 代替网络安全口径）
- 单测：PDL 规则在 L3 覆盖；L4 用四实例脱敏 fixture 测 adapter 归一/linker 分档/状态归一。
- 集成：recorded/replay GraphQL 响应测分页触顶与 801 处理。
- E2E（真实 HTTP/浏览器）：合肥梆梆全链路；断言项目=100、合同=119、工作项=1128、履约=663(587/76)、exact Link=33（33 唯一合同号）、有效金额=¥9,437,788（=9,625,596−187,808，注意：有效金额按全量合同口径，**勿按映射行求和**，映射行金额约 ¥2,724,900 仅为子集）。
- 四实例数字回归：建行（合同侧 14/¥5,621,800，无 ONES 项目列，仅对合同侧断言）/山东（42 项目/20 合同/exact 11/名义¥12,374,000/去重后¥11,524,000，验 dedup）/华夏（27 合同/20 项目/114 义务）/合肥，逐项与已交付报告一致（AC2，expected-figure 表见 acceptance）。
- 幂等：连跑两次 metrics 完全一致。

## 11. BUILD 任务拆分（tasks.md 预览，BUILD 在新会话按此 TDD）
1. L3 PDL：models/enums/ports → schema → invariants + 测试 → scoring/normalize + 测试（先行，独立可测）。
2. L4 CPR 骨架：复用 CDI engine/state 落 S1..S5 + cli + checkpoint 测试。
3. adapters：oa（先，离线 CSV 可测）→ ones（真实 HTTP 标 E2E）。
4. identity resolver + gate0；linker + gate1。
5. aggregator 接 pdl.validate_ledger；render md/xlsx + check_answer_contract。
6. CDI 接线 feature flag + 四实例回归；E2E 人工；registry 入册 + 资产四同步；冻结 golden。
单会话 ≤约500 非测试行；多会话走任务卡（isolated context）。

## 12. 验收（对齐 OUTLINE AC1–AC8）与 DoD
owner DoD：真实 E2E 跑通 + 四实例数字一致 + 独立 REVIEW 0 遗留（或书面接受）+ pre-commit 0-11 全绿 + registry 入册 + scheduling/health 按需声明（CPR 为 on_demand CLI/skill，无定时）+ 四同步完成，方可冻结 v1.0 golden。
