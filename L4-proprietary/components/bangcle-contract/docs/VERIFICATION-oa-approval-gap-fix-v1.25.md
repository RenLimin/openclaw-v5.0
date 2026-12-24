# 验证 · 合同审批 12-24 差距修复 v1.25

> 生成：2026-12-24 ｜ 契约版本：ADR-035 ｜ 归属：OA workflowid=757 单据 894564/894543/894589 合同审批能力修复验证 ｜ 数据基准：2026-12-24

- 基线：`services/oa/enhance/{oa_form,checks,remark,runner,ones_channel}.py` + `tests/unit/test_approval_gap_fix_v125.py`
- 设计：`docs/DESIGN-INCREMENT-oa-approval-gap-fix-v1.25.md`
- 金标准：`data/reports/human-review-gap-20261224.md`（H1–H5）

## 0. 溯源链

- 被测代码：`oa_form.py`（字段映射 P0）、`checks.py`（H1/H2/H5）、`remark.py`（H3）、`runner.py`+`ones_channel.py`（H4）。
- 测试：`tests/unit/test_approval_gap_fix_v125.py`（10 用例）+ 既有 `tests/unit/test_oa_approval.py` 等。
- 真实数据：`tmp/oa-pif/raw/{894564,894543,894589}` + `tmp/oa-approval-20261224*/attachments/*`（合同原文 docx/doc）。
- ONES：9333 专用实例（ensure_chrome.py）恢复后实时检索。

## 1. 逐项验证（实测）

| 项 | 用例/实测 | 期望 | 结果 |
|---|---|---|---|
| P0 字段映射 | 三单 parse_order_form | contract_party_a_browse 正确取显示名 | ✅ 894564=兴业 / 894543=上纬 / 894589=安恒 |
| H1 一致性 | 894564 真实数据 | warn（流程甲方=最终用户≠合同网腾，代理商） | ✅ warn |
| H1 直签 block | 单测 test_h1_..._block_for_direct | block | ✅ |
| H1 一致 pass | 单测 test_h1_..._consistent_pass | pass | ✅ |
| H2 占位归并 | 894543 真实数据 | warn（@qiyuan-robot.com + 同域 shiyiwen@） | ✅ warn（原 block 误判已消） |
| H2 纯占位 block | 单测 test_h2_..._no_prefix_block | block | ✅ |
| H2 完整邮箱 pass | 既有 test_l2_party_a_email_external_domain_detected | pass（不回归） | ✅ |
| H3 追认句 | 894543 真实数据 remark | 输出 SSXM-2026-1028-2892 追认句 | ✅ |
| H4 通道自愈 | stop 9333 → oa-enhance 894589 | 自动拉起 + R1=提示、降级项无 | ✅ |
| H5 验收维度 | 894589 真实数据 | pass（时点+凭证齐）；894564/894543 warn | ✅ |

## 2. 回归

- `pytest tests/ -k "checks or enhance or approval or lineage or form or remark or gap or calibration or verdict or oa_approval"`：**237 passed, 1 skipped**。
- 新增 `test_approval_gap_fix_v125.py`：10/10 passed。
- 修复过程中曾误删 checks.py 的 L2-c2/L2-amend/L2-d/L2-e 四段（误用 rfind 定位），已从 HEAD 逐段恢复并全量回归确认；新增 H1 块仅保留一份（无早退路径重复）。

## 3. 已知边界（未闭环）

- H1 语义按本批 3 单实测（894564 为唯一呈现形态）；流程甲方浏览框在历史单可能为空或填最终用户，已按 party_type 区分 warn/block，但未逐单复核填写口径。
- H2 裸域名归并依赖「@ 前无邮箱本地部分字符」判据；对「@域名」紧贴中文主体词（如「向甲方@域名」）已支持。
- H5 验收时点/凭证为关键词判定，复杂表述（援引附件定义验收）可能漏判，属 warn 不阻断。
- R2 概算仍可能因 OA 会话过期（与 ONES 9333 不同会话）显示 skipped，不在本次范围。

## 4. 质量信号

- 全部结论【已验证 2026-12-24｜单测 + 三单真实数据】；无推断项。
- ⚠️ 数据源降级标注：本报告 ONES 相关结论以 9333 恢复后实时读取为准；R2 的 OA 会话与 ONES 相互独立，未在本次修复范围。

> 【已验证 2026-12-24｜pytest + OA capture + ONES GraphQL】H1–H5 + P0 全部按设计落地，237 相关测试通过，三单备注实测符合人工口径。
