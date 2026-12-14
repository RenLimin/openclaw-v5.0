# VERIFICATION · G1 验收邮箱核查 v1.21

- 日期：2026-12-14
- 设计：DESIGN-INCREMENT-acceptance-email-reachability-v1.21.md
- 金标准：human-review-gap-20261214.md G1（892523，任立民「请确认甲方官方邮箱是否可回复验收邮件？」）

## 1. 验收结果

| 项 | 结果 | 证据 |
|---|---|---|
| 892523 真实合同命中 | ✅ | approval-summary.json 合同文本 → `acceptance_email_reachability` warn：jiuqian@/op@picopi.cn 域归属与可达性请业务确认 |
| 企业域业务确认提示 | ✅ | 单测：op@picopi.cn →「域归属与可达性请业务确认」 |
| 公共免费邮箱 warn | ✅ | 单测：client@gmail.com →「公共免费邮箱域」 |
| 无验收条款不报 | ✅ | 单测：仅付款条款含邮箱 → None |
| 无外部邮箱不报 | ✅ | 单测：仅乙方邮箱 → None |
| 既有 L2 项不变 | ✅ | run_fixed_checks 接入后 G5 14 + 回归 53 passed |

## 2. 边界（关键设计决策）

- **零对外网络**：不做 MX/DNS/邮件探测。理由：验收邮箱可达性本质是**业务确认事项**
  （人工 892523 也是让业务确认），程序探测会引入误判（域解析成功≠能收信）与
  隐私外泄风险。程序只做本地域结构校验 + 明确提示「请业务确认」。
- warn 级不阻断；不伪造「可达/不可达」结论。

## 3. 改动

- `checks.py`：新增 `_check_acceptance_email_reachability`（复用 `_party_a_email_windows`
  / `_external_emails`），接入 run_fixed_checks L2 尾部。
- `tests/unit/test_placeholder_g5_v118.py`：+4 用例（共 14）。

## 4. 遗留（如实）

- 「域归属」仅做本地启发（公共域黑名单 + 业务确认提示），未做域名-公司名
  自动比对（拼音/缩写推断易误判，宁提示不推断）；如需自动比对可作为后续增量。
