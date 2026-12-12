# DESIGN INCREMENT · OA 757 审批备注「类型覆盖对齐人工金标准」v1.15

- 日期：2026-12-11
- 基线：DESIGN-INCREMENT-contract-approval-human-style-v1.10（人工意见段）
  ＋ NOTE-TYPE-catalog-human-golden-v1.0（21 单 22 类型目录）＋ v1.14（假阳性可靠性）
- 性质：**内容覆盖增量**。Rex 2026-12-11 纠偏——「保留的是我备注信息的**具体内容与类型**，
  语句风格不是重点」。本增量不学句式，只保证**该提的类型一个不漏、每类内容点齐**。
- 全程只读（OA 写回仍按红线不做）。

## 1. 问题（金标准事实，非主观）

21 单已办真实审批链（任立民/苑小旭，`data/golden/human-review-notes.json`）抽出
**22 个 note_type / 7 域**。引擎现状：✅2 / 🟡11 / ❌9。

三类硬缺口（详见 NOTE-TYPE 目录）：
1. **C 域税务软著分项 = 最高频专业意见（7/21 单），引擎完全没有**；parser 还把「13%」当噪声过滤。
2. **A 域结论类型缺失**：真人 5 次「无异议」、2 次「不同意」、4 次「请参考财务/交付中心意见」，
   引擎只有内部 block/warn，且任一 manual 即不给干净结论。
3. **B/D/E 域有数据没内容点**：邮件确认不补「即为验收」、有 qty 不比对次数、R4 空档不写
   「空档期不提供 POC」、不检测附件二齐备、不引用其他审批节点意见。

## 2. 目标与非目标

**目标**
- 建立「检测信号 → note_type → 备注内容点」的**确定性映射层**，22 类型可枚举、可审计、可单测。
- 每条审批意见**带 note_type 标签**（内部结构字段，不影响可贴 OA 的正文），
  使「类型覆盖率」可机器核对：同一单引擎产出类型集合 vs 金标准类型集合。
- C 域税务检测从 0 建起；A 域结论类型闭环；B/D/E 域把已有数据翻译为缺失内容点。

**非目标**
- **不模仿句式**（v1.10 已解决呈现，本增量不动语气模板）。
- 不引入 LLM 生成（保持纯规则、可离线、可审计）。
- 不改变 OA 只读边界、不自动写回。
- 不强求 22 类型一版全上——按频次×缺口分期（§6），低频/需外部台账的类型诚实留人工。

## 3. 架构：新增 note_type 映射层（不重写 checks/risk）

```
已有：form(OrderForm) / body_fields / clauses / risk_points / lineage / checks(CheckResult[])
                    │
   【新增】build_note_types(...) -> List[NoteTypeHit]
   每个 hit = {note_type, domain, level, content_points:[...], evidence, source, requires_human}
                    │
   human_opinion(...) 改造：消费 NoteTypeHit（替代当前硬编码 if/elif 分支）
                    │
   render_remark：【审批意见】正文不变（可贴 OA）＋ 折叠明细追加「类型清单」
```

- `NoteTypeHit` 为新增 dataclass（`services/oa/enhance/note_types.py`）。
- **检测信号复用现有产物**：能从 checks/lineage/clauses/form 读到的不再重算；
  仅 C 域等少数类型新增解析函数。
- `human_opinion` 由「按 check_id 硬编码措辞」改为「按 note_type 聚合」，
  每类型给一句内容点（措辞用中性规范模板，**不抄人工原句**）。
- 向后兼容：无 NoteTypeHit 时退回 v1.10 行为。

## 4. 22 类型信号映射（核心）

level：block=退回项 / adv=意见项 / pass=结论。requires_human=数据不足须人工。

### A 总体结论
| note_type | 触发信号 | 内容点 |
|---|---|---|
| verdict_no_objection | 无 block、无 requires_human、无抬升 verdict 的 finding | 「无异议」。**放宽 v1.10**：纯展示型 manual（如合同原文不可得的固定转人工）不再否决无异议，仅当存在本单实质待办项才不给 |
| verdict_reject | lineage 命中「原项目已交付已验收 + 续约/终止」`delivered_accepted_renewal` 或终止连带风险 | 「不同意」+原合同号/项目/交付验收状态/连带终止风险问句 |
| verdict_defer_other_dept | 审批链其他节点（财务/交付中心）存在非空意见 | 「请参考财务部门/交付中心审批建议修改」+节点名。**新增输入：审批链 entries（ApprovalLogReader 已有，接进入参）** |

### B 验收
| note_type | 触发信号 | 内容点 |
|---|---|---|
| acceptance_clarify | risk/clauses 验收沉默推定、或验收条款缺失（现有 high/warn 收敛） | 统一收敛为一条「请明确验收方式」，不再散成多行 |
| acceptance_email_deemed | 正文含「邮件…确认收到」但无「即为验收」 | 「请在『甲方邮件反馈确认收到』后加『即为验收』」 |
| acceptance_signed_stamped | 验收方式仅邮件/无签字盖章 且 真人金标准常附「附件二缺失」 | 「请明确甲方可提供签字+盖章版验收报告原件」＋附件齐备性（见 D） |
| acceptance_two_level | lineage agent_two_level_*（✅已有） | 维持 v1.14 产出 |

### C 税务报价（新建，最高优先）
| note_type | 触发信号 | 内容点 |
|---|---|---|
| tax_software_copyright_split | 分项 product_name 命中软著产品模式（`…软件V\d+\.\d+` 等）**或** 销售类别=自有软件产品；且报价/描述未按软著分项、税率≠13% | 「请按软著名称分项报价：〈产品名〉，适用产品税率13%」 |
| tax_service_split | 合同正文多处「产品/授权/账号」但本单按服务销售（销售类别/业务模式=服务、税率6%） | 「如以服务形式销售，请全文（产品/授权/账号/验收/附件）统一按服务描述与分项报价」 |
| tax_product_service_split | 同时存在软件产品分项与服务分项 | 产品按软著13%、服务6% 分别分项报价开票 |

**C 域实现要点**
- 新增 `tax_checks(form, body_fields, clauses) -> List[NoteTypeHit]`。
- 输入信号全部已可取得：分项 `OrderItem.product_name`（实测含「Android应用加固软件V7.0」）、
  body 字段「合同开票税率」「业务模式」「销售类别」、正文「产品/授权/账号」措辞与税率。
- **停止把税率当噪声**：parser 金额过滤保留（防误取金额），但税率信号改由 tax_checks 独立抽取，
  不再依赖 parser 的金额正则。
- 软著名识别：一期用**模式 + 软著产品名白名单表**（`data/tax/software-copyrights.json`，
  从金标准 7 单种子：含「小程序加固软件V3.3 / Android应用加固软件V7.0 / iOS应用加固软件V4.0 /
  鸿蒙NEXT应用加固软件V2.0 / 移动应用合规软件V3.0 / 可信安全键盘软件V4.0」）；
  命中模式但不在白名单 → 出意见但标 requires_human（疑似软著，人工确认），**不硬判**。

### D 合同↔流程/概算一致
| note_type | 触发信号 | 内容点 |
|---|---|---|
| consist_date_range | body 合同起止 vs 服务起止/流程日期不一致（新增四日期比对） | 「请将流程合同/服务起止日期修改为与合同一致：〈合同 X~Y〉」 |
| consist_item_scope | 分项 product_name/qty 与合同标的名称/**次数**不一致（qty 已解析未比对） | 「请按流程分项报价，使合同与流程/概算的服务名称、数量（次数）一致」 |
| consist_spec_model | 分项规格型号 vs 正文规格不一致（新增规格抽取） | 「请使合同规格型号与流程一致：〈流程 X / 合同 Y〉」 |
| consist_party_a_name | 流程甲方 vs 合同签订甲方（✅v1.14 已有，892442 真人同条验证） | 维持 |
| consist_attachment_missing | 附件清单缺「附件二」等（attachment 模块扩展齐备性） | 「合同文本未见附件二，请补充」 |

### E 续约/终止/框架（R4 数据→内容点）
| note_type | 触发信号 | 内容点 |
|---|---|---|
| lineage_gap_confirm | lineage renewal_gap（🟡有数据） | 在现有空档提示补内容点：「请确认〈新起期〉前甲方无加固需求（空档期不提供 POC 支持）」 |
| lineage_termination_risk | 原项目已交付未验收/代理商原因无法验收 | 产出终止连带问句（原合同/最终用户/另一代理商签约是否同险） |
| lineage_framework_cap | amendment=框架补充协议 | 定位原框架付款条款条号、补新增上限报价清单、有效期不改则起止对齐原框架 |
| lineage_warranty_subitem | 正文含「N 年起维保/服务保修期」但分项无维保项 | 「如含 N 年起维保服务，请在概算/流程增加对应分项」 |

### F 主体/联系方式/文本
| note_type | 触发信号 | 内容点 |
|---|---|---|
| party_a_official_email | 甲方官方邮箱缺失（现有 party_a_email manual 收敛） | 「请预留甲方官方邮箱地址」 |
| party_b_email_fix | 乙方邮箱异常（现有检测）；正确值需台账 | 「请更正乙方官方邮箱」；命中乙方邮箱台账才给具体值，否则 requires_human，**不猜** |
| text_typo | （弱信号）正文常见错别字表命中 | 「请修改错别字：〈词〉」；低置信度 requires_human，宁可不报不误报 |
| subject_missing_service | 合同标的缺某服务名（与 consist_item_scope 归并，避免重复报） | 并入 D，不单列产出 |

### G 特殊交付
| note_type | 触发信号 | 内容点 |
|---|---|---|
| special_onsite_source | 正文含驻场/源代码交付 | 「请确认驻场人员入场打卡；提交源代码前先与产研中心确认」；requires_human（场景化） |
| commercial_negative_margin | 概算毛利为负（estimate 模块已有负向冲减，补负毛利判定） | 「概算毛利为负，提请决策人关注」 |

## 5. 类型覆盖率核对（新增可机器验收指标）

- 对 21 单金标准建立 `tests/fixtures/note_type_golden21.json`（每单 expected note_type 集合，从语料标注）。
- 新增 `note_type_recall`：在可获得相同输入的单据上，
  `引擎命中类型 ∩ 金标准类型 / 金标准类型`。
- 分期门槛：一期（A+C+B+D 主体）目标 recall ≥ 0.7；二期满 22 类型 ≥ 0.85。
- **精确率同等约束**：金标准没提的类型不得大量误报（沿用 v1.14 反例保护，
  requires_human 与 block 分开计数，疑似项不抬 verdict）。

## 6. 分期与优先级

- **一期（本次建设，高频×大缺口）**：
  C 三类型（tax_*）＋ A 三类型（verdict_*，含放宽无异议、审批链跨部门意见接入）
  ＋ B acceptance_clarify 收敛 + acceptance_email_deemed
  ＋ D consist_date_range / consist_item_scope(含 qty)。
- **二期（已有数据补内容点）**：B signed_stamped + D attachment/spec
  ＋ E 四类型话术补全 ＋ F email/typo ＋ G。
- 一期对应金标准高频单：891787/892442（C+A）、892403（B）、888166/888171/889410（C）、
  887465/889424/890403（无异议回归）、886502/888141（不同意）。

## 7. 验收标准（先定，后写测试）

1. **C 域 891787**：重跑得 `tax_software_copyright_split`，内容点名「梆梆安全小程序加固软件V3.3」
   与 13%；该单销售按服务时同时得 `tax_service_split`；此前 parser 不再吞税率。
2. **C 域 889410 混合**：产品分项与服务分项并存 → `tax_product_service_split`（13%/6% 分别）。
3. **无异议回归**：887465/889424/890403 引擎给干净「无异议」，不因展示型 manual 被否决。
4. **不同意**：886502（原项目已交付已验收）得 `verdict_reject` 且内容点含原合同事实；
   888141 得终止连带问句。
5. **跨部门意见**：889554/892442 审批链含财务/交付意见 → `verdict_defer_other_dept` 点名节点。
6. **验收口径**：892403 收敛为单条 acceptance_clarify；891787 得 email_deemed（补「即为验收」）。
7. **一致比对**：构造日期/次数/规格不一致用例，分别命中 consist_date_range / consist_item_scope(qty)。
8. **精确率反例**：税率=13% 且已按软著分项的单**不报** tax_split；无错别字文本不报 typo；
   疑似软著（模式命中白名单外）只标 requires_human 不抬 verdict。
9. **金标准 recall**：一期类型在标注样例上 recall ≥ 0.7，block 误报率不高于现状（不回退 v1.14）。
10. 全量 `pytest tests/unit` 绿；OUTPUT-SPEC 增「note_type 类型层」契约；asset_gate 通过。

## 8. 不做（边界）

- 不上 LLM、不伪造软著名/邮箱正确值/原合同期限等需外部台账的事实（缺则 requires_human）。
- 不把 subject_missing_service 重复单列（并入 D）。
- 不为追 recall 放宽精确率（v1.14 fail-closed 与反例保护不动）。
- 不做 OA 写回；备注仅供人工贴单。
- 不改 L3 受控规则，新增逻辑在 L4 `note_types.py` / `tax_checks`。

## 9. 建设落地记录与实测修正（2026-12-12）

实现：新增 `services/oa/enhance/note_types.py`（NoteTypeHit + build_note_types +
tax/consistency/acceptance/verdict 各域）+ `data/tax/software-copyrights.json` 种子台账；
`remark.py` 非破坏式接入（body_text/chain_entries/contract_text_content 可选入参，
不传则完全等同 v1.10）；`orchestrator.py` 从已捕获 raw 读审批链条目（不触网）。
测试 `tests/unit/test_note_type_v115.py` 14 例全绿；v1.10/v1.14 既有 22 例不回归。

**实测金标准 21 单后两处诚实修正**：
1. **D 域「次数(qty)比对」一期不上**：合同正文侧数量/次数无法纯规则可靠抽取，
   强行做会伪造，按 §8 边界移二期。一期 D 仅交付「四日期一致」（891787 实测命中）。
2. **税务精度收紧（避免误报）**：
   - 开票税率字段可能是多税率「6%和13%」（889421 实测）——已同时含产品/服务两税率
     即视为**已拆分**，不报 product_service_split；
   - 疑似软著（白名单外）仅在税率≠13% 时才提示，已按 13% 计税不打扰（888385 实测，避免假阳性）；
   - 服务名含「服务」且无「软件Vx」不误判为软著。

**金标准实测命中（form/body/chain 可判定子集）**：
- C 税务：891787（软著6%→13%+服务化）、892442（软著6%）、889410（产品+服务混合拆分）均命中；
  889421（已6%+13%拆分）、888385（软著已13%）正确不报。
- A 结论：887465/889424/890403/890495 干净单给「无异议」；886502（已交付已验收续约）→「不同意」。
- D 日期：891787 合同 12-14≠服务 12-20 命中。
- A 跨部门意见为机会型：仅当 raw 审批链含财务/交付等非评审节点实质意见才出
  （892442 待办阶段链内无财务意见，符合诚实边界，不强行命中）。

已知一期边界：终止(888141)/框架(889554)单引擎仍会客观提示税务隐患，真人实批优先谈主问题
未提税务——属"多提真问题"而非误报，二期可按 nature 做主次排序，但不压制税务事实。
