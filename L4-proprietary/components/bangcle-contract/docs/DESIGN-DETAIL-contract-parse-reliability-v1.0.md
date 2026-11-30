# Bangcle 合同全文解析可靠性修正 — 详细设计（DESIGN-DETAIL）

| 项 | 值 |
|---|---|
| 文档 | DESIGN-DETAIL |
| 版本 | v1.0 |
| 层级 | L4 专有业务层 |
| 组件编码 | bangcle-contract（contract_review + L3 contract-management 依赖） |
| 状态 | 🔶 设计（待审核，未编码） |
| 依据 | 888385 实测误报（2026-11-30）+ PRD-contract-review-intelligence-v1.0 + 业界最佳实践（2026-11-30 tavily） |

---

## 1. 背景与问题（实测，非推测）

888385 合同（软件授权许可使用合同-永旺数科，¥76,000）人工复核与我的 R3 全文解析逐条比对，
发现 **4 类缺陷**（原文均已逐字核对）：

| # | 现象 | 根因（代码级） | 证据 |
|---|---|---|---|
| P1 | **必备条款误报缺失**：保密/知识产权/合同生效/授权签署被判 `CLAUSE_MISSING`，原文俱在 | `contract_review/clause_extract.py:92-108` 缺失判定**只依赖提取器召回**：`if cat in got` 未命中即判缺失，无「全文是否真有该语义」二次确认 | 原文第七条保密 7.1-7.2、第六条知产 6.1-6.4、§11.1 生效、签署页授权代表签字栏 |
| P2 | **违约金硬错误**：报「日违约金 5% 偏高（年化 1825%），建议≤0.3%」 | L3 `contract_parser.py:890` `(\d+(?:\.\d+)?)\s*%` 抓条款内**所有百分比**同槽；`:902` 日费率正则只匹配紧邻「每逾期一日」的数字，把「最高不超过 5%」当费率 | 原文 §8.1 甲方逾期=**万分之一/日**（年化 3.65%，正常）；§8.3 乙方逾期=千分之一/日；5% 为**累计上限** |
| P3 | **履行期限「未检出」medium 误报** | 期限写在**附件一表格**，正文提取未归并附件 | 附件一 `2027.01.01-2027.12.31` ×3 行 + §164 顺延备注 |
| P4 | **真问题漏报**：人工命中的「合同标的名称与流程分项不一致」未报 | 提取器只摘要「产品：年」，无流程分项↔合同名一致性比对 | 人工批注 A1：正文无「个人信息隐私合规单平台评估服务」 |

> 结论：P1-P3 是「**提取器漏抽 ≠ 合同真缺**」的误报链，业界称 false positive；P4 是召回缺口。
> 这一版 R3 对 888385 是**负增益**，不能作为审批依据。

## 2. 调研来源

### 2.1 业界最佳实践（外部检索 2026-11-30，tavily，6 源）

| 来源 | 要点 | 本方案采纳 |
|---|---|---|
| ContractEval / CUAD（arXiv 2508.03080 + Stanford ContractNLI） | 条款级识别须评估 **false "no related clause"**（误报缺失）；高风险条款 recall ≥85-95%，误报率 <30% 才可用 | 缺失判定加**二次确认闸**；回归测试设误报率阈值 |
| ClauseMesh | 合同抽取 **recall >93% + precision >88%** 才可用；漏检代价 > 误报代价；按条款类型分阈值 | 必备条款按类型配关键词/同义库，漏抽降级为「疑似漏抽」而非「真缺失」 |
| Sygnet AI | 低置信/罕见条款**必须人审路由**；confidence cut-off 按条款类型设定 | `confirmation: extractor_missed` 一律转人工，不判 block |
| Sirion / XBSTACK | 每条结论**回链原文证据**（页码/条款/原文片段）+ 审计链（模型版本/策略上下文） | 缺失项带 evidence 原文片段；risk 已挂 law+evidence（沿用） |
| eBrevia | 缺失本身是风险，但要区分「真缺失 / 漏抽 / 与标准不一致」 | confirmation 三态：`confirmed_absent` / `extractor_missed` |
| LegalBench / MAUD | 复杂条款 LLM 精度骤降；确定性规则+人审路由更稳 | 二次确认走**确定性关键词库**，不上 LLM（原文不外发红线） |

### 2.2 本地已建成能力（先查表，避免重复建设）
- 能力注册表已登记：`bangcle-contract` / `contract-management(L3)`（clauses / oa-approval / history-delivery 入口齐，registry.yaml:491-503）
- L3 `contract_parser` 13 个 required 类别**提取器俱在**（实测 `hasattr(cp, "_extract_clause_*")` 全 Y）
- **不新建组件**，仅补既有资产的设计缺陷；无公网 LLM、无 OA 写操作（红线维持）

## 3. 方案

### 3.1 缺失判定二次确认闸（修 P1）
- **位置**：`contract_review/clause_extract.py`（L4 侧，不动 L3 提取器）
- **逻辑**：required 类别有提取器但未抽出 → 对**全文**跑确定性「语义确认」：
  1. 类别章节标题（如 `第.条.*保密` / `第七条`）
  2. 类别关键词 + 同义表达库（保密：`保密信息|保密义务|不得披露`；生效：`生效|盖章|签署`；知产：`知识产权|著作权|版权|不侵权`；授权签署：`法定代表人|授权代表|签字`）
  3. 命中 → `confirmation="extractor_missed"` + evidence（原文片段），风险点**不再 CLAUSE_MISSING**，降为 low 提示「抽取疑似漏检，请人工确认」
  4. 未命中 → `confirmation="confirmed_absent"`，维持 `CLAUSE_MISSING`（missing/warn，不阻断）
- **数据模型**：`missing_required[]` 每项新增 `confirmation` + `evidence`

### 3.2 违约金分槽解析（修 P2）
- **位置**：优先 L3 `contract_parser.py::_extract_clause_违约责任`（受控库，改动需 `rule_set_version` 递增）；若 L3 排期受阻，L4 `contract_review/risk.py` 后置校正兜底（取舍见 §3.5）
- **三槽分列**：
  - `daily_rate`：匹配 `每逾期一日.{0,10}(万分之|千分之|百分之)[X]`
  - `cap`：匹配 `最高不超过.{0,6}(\d+%|百分之[X])` / `上限`
  - `fixed_rate`：其余独立百分比（如退货 10%）
- **风险规则**：仅当 `daily_rate` 年化（×365）>36% 才提示偏高；`cap` 单独展示不参与费率判断
- 888385 回归预期：`daily_rate=万分之一(0.01%)`、`cap=5%` → 无「5% 日费率」荒谬结论

### 3.3 附件归并（修 P3）
- `digitize` 后识别 `附件一/附件N/附表` 段，作为**独立文本块**并入条款提取输入
- 期限/产品明细从附件表格抽取（行结构 + 日期正则），归入对应条款 `key_terms`
- 去重：按 `category+law+原文指纹` 合并主文与附件命中，防重复条款

### 3.4 标的与流程分项一致性（修 P4，v1.0 可选）
- 提取合同标题/标的清单 ↔ OA 流程分项名（`xhrs.json` 分项字段）做字符串归一化比对
- 不一致 → `low` 提示（不阻断），evidence 双侧原文；标注为可选，工期紧可后置

### 3.5 关键取舍

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 二次确认实现 | LLM 语义 / 确定性关键词+同义库 | **确定性** | 原文不外发红线；可测可复现；LegalBench 显示复杂条款 LLM 不稳 |
| 违约金修复位置 | L3 改 / L4 后置校正 | **L3 优先，L4 兜底** | 单向依赖铁律；L3 改动须递增 rule_set_version 并同步 L4 锁版本 |
| 误报率门禁 | 无 / 回归阈值 | **回归阈值** | 业界共识：误报率 <30% 才实用；888385 作真实回归样本 |
| 缺失项是否阻断 | block / warn / 人工 | **人工（不阻断）** | eBrevia 口径：缺失是风险但需人审；维持现审批结论推导 |

## 4. 验收标准（Definition of Done，先于编码）

| AC | 标准 | 验证方式 |
|---|---|---|
| AC1 | 888385 真实附件回归：保密/知产/生效/授权签署**不再** `CLAUSE_MISSING`（`confirmation=extractor_missed` + evidence），误报率=0 | pytest + 真实 .doc |
| AC2 | 违约金构造样本（`万分之一/日 + 最高不超过5%`）→ `daily_rate=0.01%`、`cap=5%`，无「日5%」结论 | 单元测试 |
| AC3 | 附件一期限抽取：`2027.01.01-2027.12.31` 入履行期限 `key_terms` | 单元测试 |
| AC4 | 构造「真缺保密条款」合同 → 仍报 `CLAUSE_MISSING`（confirmed_absent） | 构造样本 |
| AC5 | `check_answer_contract.py` 对新产出全 PASS；组件 pytest 全绿（含新增回归） | 门禁 |
| AC6 | registry 复用既有入口，无重复条目；`--coverage` 100% | pre-commit |

## 5. 风险与边界
- L3 改动需契约同步（`rule_set_version` 递增），L4 依赖锁版本，改动期间不回退既有产出
- 二次确认关键词库需维护：初期仅配 13 个 required 类别，覆盖不足时倾向 `extractor_missed`（保守转人工）
- 附件归并可能引入重复/歧义条款 → 按指纹去重 + 单测覆盖
- 本设计**不改变**审批结论推导与 OA 只读红线（block→退回补充等口径维持 remark.py::derive_verdict）
