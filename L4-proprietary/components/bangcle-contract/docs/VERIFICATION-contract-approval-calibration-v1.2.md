# 验收报告 — 合同审批能力校准 v1.2（VERIFICATION）

| 项 | 值 |
|---|---|
| 文档 | VERIFICATION |
| 版本 | v1.0 |
| 对应设计 | DESIGN-INCREMENT-contract-approval-calibration-v1.2 |
| 对应规范 | OUTPUT-SPEC-contract-outputs-v1.2 |
| 验收日期 | 2026-12-01 |
| 验收结论 | ✅ **通过**（AC1–AC6 全达成；黄金样本 889422/889421 双命中人工批注） |

## 1. 验收标准逐条（DESIGN §4）

| AC | 标准 | 结果 | 证据 |
|---|---|---|---|
| AC1 | 889422 复跑：无标的 high/medium、期限不误报、最终用户表 pass；新增「专名错别字」block；整体→退回补充 | ✅ | 真实 raw+原文复跑：唯一 block=「欧数科技 3 次 vs 欧树科技 1 次」；R3=low（高0/中0/低4）；结论=退回补充 |
| AC2 | 889421 复跑：无标的 medium、version pass、最终用户表 pass；新增「技术服务验收方式」block；整体→退回补充 | ✅ | 唯一 block=「10日未反馈/未异议即视为交付完成」；R3=low；结论=退回补充 |
| AC3 | 886377 回归不破坏：party_a_email=block、end_user_table=block、version_desc=warn | ✅ | 既有 test_l2_with_contract_text 等全绿（886377 真实文本：声明附件未随附→block；分项增强版 vs 正文仅许可版→warn 仍成立） |
| AC4 | L3 全量 + L4 全量绿；golden_expected 22 rule_id 100% 匹配 | ✅ | L3 133 passed；L4 411 passed, 6 skipped（+16 新用例）；e2e/test_golden rule_ids 不变 |
| AC5 | check_answer_contract 对重生成 remark 全 PASS | ✅ | remark-889422/889421 均 PASS（rc=0，5 处时间戳、溯源链完整） |
| AC6 | 黄金样本（人工批注）误报 0 | ✅ | 889422 批注「请修改错别字」=name_consistency block 命中；889421 批注「请明确技术服务验收方式」=service_acceptance block 命中；两者均无其余 block/warn 误报 |

## 2. 改动清单

### L3 受控规则库（risk-engine → v1.2）
| 文件 | 改动 |
|---|---|
| `risk_engine.py` | 新增 `RISK_ENGINE_VERSION="L3-risk-engine-v1.2"`；规则 2.1 词库扩展（产品名称/服务名称/授权软件/软件产品/合同标的/货物名称/采购内容/项目内容）；规则 2.4 改为 `绝对日期 + 相对期限(_count_relative_periods) >= 2`（兼容 1年/1年期/中文数字） |

### L4（bangcle-contract，RULE_SET_VERSION → v1.2）
| 文件 | 改动 |
|---|---|
| `services/oa/enhance/checks.py` | F3 version_desc 档位一致性判定（复合词「许可增强版」不再自碰撞，PLUS 仅存于 SKU 不触发）；F4 end_user_table 三态（未声明但正文载明最终用户→pass；最终用户=甲方自用→pass；声明未随附→block）；N1 新增 name_consistency（专名一字之差变体，多数派≥3→block）；N2 新增 service_acceptance（服务类+默示验收正则→block） |
| `contract_review/risk.py` | RULE_SET_VERSION → L3-contract-management-v1.2 |
| `tests/unit/test_approval_calibration_v12.py` | 16 用例（F1-F4 误报消除 + N1/N2 新增 block） |
| `docs/DESIGN-INCREMENT-contract-approval-calibration-v1.2.md` | 增量设计（追认，紧急修复批次） |
| `docs/OUTPUT-SPEC-contract-outputs-v1.0.md` | 同步 v1.2（新增检查项说明） |
| `docs/VERIFICATION-contract-approval-calibration-v1.2.md` | 本验收报告 |

## 3. 测试结果
- L3：**133 passed**
- L4：**411 passed, 6 skipped**（+16：test_approval_calibration_v12）
- 黄金样本端到端：889422/889421 复跑结论=退回补充，各仅 1 个 block 且命中人工批注

## 4. 边界
- OA 全程只读（只生成建议备注，不提交/不审批/不退回/不转发）；合同原文本地处理（textutil），不外发。
- 新检测保守：专名一致性仅一字差 + 多数派≥3 才报；默示验收需服务类关键词 + 明确正则；显式确认（889422 邮件确认即验收）不误伤。
- 真实合同原文（889422/889421 附件）未入 git；回归用合成文本 + 本地 raw。

## 5. 遗留
- 889422/889421 附件为 .doc（OLE2），CLI `--contract-file` 目前只支持 docx/pdf/txt；编排发现模式可自动下载，但显式 --requestid 模式需先 textutil 转 txt。建议后续给 attachment.fetch 增加 .doc 转 txt（另立小任务）。
- R2 在本次重跑中 skipped（session_expired），不影响 R3/L2 结论；R1 仍 project_not_found（ONES 项目号需人工确认）。
