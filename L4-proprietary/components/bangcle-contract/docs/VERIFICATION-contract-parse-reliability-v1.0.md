# 验收报告 — 合同全文解析可靠性修正（VERIFICATION）

| 项 | 值 |
|---|---|
| 文档 | VERIFICATION |
| 版本 | v1.0 |
| 对应设计 | DESIGN-DETAIL-contract-parse-reliability-v1.0 |
| 对应规范 | OUTPUT-SPEC-contract-outputs-v1.1 |
| 验收日期 | 2026-11-30 |
| 验收结论 | ✅ **通过**（AC1–AC6 全部达成，L3/L4 全量测试绿，真实 888385 回归绿） |

---

## 1. 验收标准逐条（DESIGN §4）

| AC | 标准 | 结果 | 证据 |
|---|---|---|---|
| AC1 | 888385 真实附件回归：保密/知产/生效/授权签署**不再** CLAUSE_MISSING（extractor_missed + evidence），误报率=0 | ✅ | 真实 888385 附件（`/tmp/888385-extract/textutil.txt`，本地验证，原文未入库）：4 项全部 `extractor_missed` + 原文证据；`summary: high0/medium0/low4/warning4/missing0`；误报率 0 |
| AC2 | 违约金构造样本（万分之一/日 + 最高不超过5%）→ daily=0.01%、cap=5%，无「日5%」结论 | ✅ | L3 `test_penalty_period_reliability.py::test_penalty_split_daily_cap / test_penalty_clause_no_bogus_5pct_daily`；真实 888385：`日违约金比例=["万分之一","千分之一"]、违约金上限=["5%","百分之五"]、issues=[]`（无年化1825%荒谬告警） |
| AC3 | 附件一期限抽取：2027.01.01-2027.12.31 入履行期限 key_terms | ✅ | 真实 888385：`履行期限: "2027年1月1日 至 2027年12月31日"`；L4 `test_period_dotted_dates_extracted` |
| AC4 | 构造「真缺保密条款」合同 → 仍报 CLAUSE_MISSING（confirmed_absent） | ✅ | L4 `test_confirmation_gate_still_detects_truly_absent`（NO_CONFIDENTIAL 样本保密判 `confirmed_absent`） |
| AC5 | check_answer_contract 门禁对新产出全 PASS | ✅ | 现网真实产物 `remark-888385.md` 与 `contract-review-888385.md` 均 rc=0 PASS（时间戳/溯源链/信封全过） |
| AC6 | registry 复用既有入口，无重复条目；`--coverage` 100% | ✅ | 未新增组件/入口；仅改既有 bangcle-contract 组件内部文件（registry.yaml 不动，无新条目） |

## 2. 代码改动清单

### L3 受控库（contract-management，rule_set → L3-contract-parser-v1.1 / RULE_SET_VERSION v1.1）
| 文件 | 改动 | 动机 |
|---|---|---|
| `contract_parser.py` | 新增 `PARSER_VERSION` 常量；新增 `_cn_rate_to_percent` / `_rate_percent` / `_split_daily_cap_rates`（span 精确去重）；重写 `_extract_clause_违约责任`（日费率/累计上限/固定比例三槽 + `DAILY_RATE_WARN_PERCENT=0.1` 阈值）；重写 `_extract_clause_履行期限`（点分/斜杠日期归一 + 日期范围优先） | P2 违约金硬错误；P3 点分日期漏抽 |
| `risk_engine.py` | 新增 `_count_dates`（兼容点分/斜杠日期）；规则 2.4 改用它 | P3 2.4 对点分日期误报 medium |

### L4（bangcle-contract）
| 文件 | 改动 | 动机 |
|---|---|---|
| `contract_review/clause_extract.py` | 新增 `CONFIRM_RULES`（13 类确认词库）+ `TITLE_KEYWORDS`（多编号风格）+ `_match_titled_keyword` / `confirm_clause_present` / `_line_snippet`；`extract_clauses` 缺失项加 `confirmation/evidence/matched` 三字段 | P1 缺失判定二次确认闸 |
| `contract_review/risk_points.py` | B 段区分 `CLAUSE_MISSING`（真缺，missing/low）与 `CLAUSE_MISSED`（疑似漏抽，warning/low 转人工，不计缺失） | P1 口径：漏抽≠真缺 |
| `contract_review/pipeline.py` | 缺失列表分「全文未检出（真缺失）」/「疑似抽取漏检（转人工）」两组渲染 | 报告可读性 |
| `contract_review/report.py` | 风险点来源列中文化映射（受控规则/条款真缺/疑似漏抽） | 展示 |
| `contract_review/risk.py` | `RULE_SET_VERSION` → v1.1 | 版本可追溯 |
| `services/oa/enhance/remark.py` | R3 行分列「必备真缺 / 疑似漏抽」 | 备注口径 |
| `docs/OUTPUT-SPEC-contract-outputs-v1.0.md` | 同步 v1.1（三态字段/R3 口径/G5 已实现/G6 版本门禁） | 规范先于/同步代码 |

### 测试（新增回归）
| 文件 | 用例数 | 覆盖 |
|---|---|---|
| L4 `tests/unit/test_contract_parse_reliability.py` | 8 | P1 确认闸（陷阱合同误报率0 / 真缺仍报 / 证据锚定）、P2 分槽、P3 点分日期、2.4、汇总口径 |
| L3 `tests/test_penalty_period_reliability.py` | 7 | 中文费率换算、daily/cap/fixed 分槽、无荒谬日5%、点分日期、_count_dates、2.4 pass、版本常量 |

## 3. 全量测试结果

| 套件 | 结果 |
|---|---|
| L3 contract-management `tests/` | **133 passed** in 0.17s |
| L4 bangcle-contract `tests/unit + tests/integration` | **395 passed, 6 skipped** in 16.63s |
| secret scan（提交前） | 待提交时执行（rc 应=0） |

## 4. 真实数据回归（888385，本地验证，原文不入库）

修复前后对比：

| 项 | 修复前 | 修复后 |
|---|---|---|
| 知识产权/保密/生效/授权签署 | 4× CLAUSE_MISSING（误报真缺） | 4× extractor_missed + 原文证据（转人工） |
| 违约责任 issues | 「日违约金5%偏高（年化1825%），建议降至0.3%以下」**硬错误** | issues=[]；日费率=[万分之一,千分之一]、上限=[5%,百分之五] |
| 履行期限 | 未检出（错误片段抢匹配） | 2027年1月1日 至 2027年12月31日 |
| 规则 2.4 | warning（medium，误报） | pass |
| 汇总 | medium 1 / missing 4 | **overall=low，medium 0，真缺 0**（warning 4 = 疑似漏抽转人工） |

## 5. 边界确认
- 合同原文本地处理，无公网 LLM、无 OA 写操作（红线保持）。
- 真实客户合同原文未入 git：回归用**结构陷阱复刻合成合同**（TRAP_CONTRACT），真实 888385 仅在本地 `/tmp` 验证。
- 未改动 registry.yaml（无新组件/入口）；未改 L3 条号硬编码提取器（P1 走 L4 确认闸兜底，控制变更面）。
- contract_auditor（ontology 语义轨）不在 L4 R3 管线，未动。

## 6. 遗留/后续
- L3 条号硬编码提取器（知产=第七条、保密=第四条、授权签署=第十三条、合同生效=整句）仍存在，靠 L4 确认闸兜底不误报；根治可另立 L3 任务（条号无关化），不在本批次。
- 确认词库覆盖 13 个 required 类别；新类别需按 G6 纪律同步词库与版本。
