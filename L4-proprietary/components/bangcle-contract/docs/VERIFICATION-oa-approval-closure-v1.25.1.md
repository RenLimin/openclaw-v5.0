# 验证 · OA 合同审批 v1.25 收口（v1.25.1）

> 生成：2026-12-24 ｜ 契约版本：ADR-035 ｜ 归属：OA workflowid=757 合同审批能力 v1.25 两遗留收口验证 ｜ 数据基准：2026-12-24

## 0. 溯源链

- 任务 1 代码：`services/oa/enhance/oa_session.py`（新）+ `runner.py`（R2 自愈接线/oa_session 返回）。
- 任务 2 代码：`checks.py`（H1 数据驱动重写）+ `oa_form.py`（field27999 type=1 注释）。
- 测试：`tests/unit/test_oa_session_heal_v125.py`（7）、`tests/unit/test_approval_gap_fix_v125.py`（H1 改 7 用例）。
- 数据：`tmp/oa-pif/raw` 29 张历史 capture（只读离线统计，零网络/零风控）。
- 设计：`docs/DESIGN-INCREMENT-oa-approval-closure-v1.25.1.md`。

## 1. 任务 1：R2 OA 会话自愈前置

| 验证点 | 方式 | 结果 |
|---|---|---|
| 真过期 → 自愈一次 → R2 重试成功 | runner 集成测试（monkeypatch heal/estimate） | ✅ heal=1、estimate=2、R2 出降级、oa_session=healed |
| 冷却窗口内不重复登录 | 单测连续两次 ensure_oa_session | ✅ 第二次 cooldown、heal 仍=1 |
| 自愈失败也写节流 | heal 返回 False | ✅ status=failed，再调=cooldown，无重试风暴 |
| force 可绕过冷却 | 单测 | ✅ heal=2 |
| 会话有效零登录 | 真实 894543 run_enhance（marker 冷却中） | ✅ status=reused，**R2=一致**，degraded=[] |
| 真实自愈通道可信 | state.json 14:45 重建（refresh_oa_session 落盘前 CubeClient checkCardRight 验证） | ✅ 【已验证 2026-12-24｜真实读路径】 |

防风控保证：仅 `session_expired` 触发；单次编排≤1 次完整 IAM 登录；持久化 600s 冷却跨进程；其余 skipped 原因不自愈。

## 2. 任务 2：H1 数据驱动口径

29 张历史单统计【已验证 2026-12-24｜只读 capture】：

| field27999 | 单数 | 浏览框=最终用户 |
|---|---|---|
| 0 直签 | 15 | 14 |
| 1 直销客户商务公司 | 3 | 1（异常 892442） |
| 2 代理商 | 11 | 1（异常 894564，人工退回点） |

| 验证点 | 结果 |
|---|---|
| type=1 纳入转售（原漏判） | ✅ 892442 → warn（"商务公司"文案） |
| 894564 type=2 填最终用户 | ✅ warn，含「兴业…」+「代理商」 |
| 894543 type=0 直签=最终用户 | ✅ pass（不再依赖 .doc 抽取） |
| 894589 type=2 中间商≠最终用户、合同甲方一致 | ✅ pass |
| 直签不一致 / 三方互异 / 类型缺失 | ✅ warn / warn / manual（单测覆盖） |

## 3. 全量回归

- `pytest tests/`：**743 passed, 2 skipped**【已验证 2026-12-24｜pytest】。
- 新增/改动单测合计 21 个相关用例全绿；无既有测试回归。

## 4. 已知边界

- H1 的 warn/manual 不直接退回：转售结构合法，最终退回由税率/分项等硬检查 + 人工决定（对齐人工在 894564 的处置）。
- 29 单为近期样本（886502–894589），口径统计非全量历史；type 取值 0/1/2 外若出现新值，H1 落 manual 不臆测。
- 自愈冷却 600s 为经验值；如确需短时间多次重建，用 `ensure_oa_session(force=True)`（仅供显式运维）。
- ⚠️ 数据源：R2 结论依赖 OA Cube 实时会话；冷却中且会话失效时显式降级 `OA_SESSION`，不把过期数据当正常。

## 5. 质量信号

- 自动化：21 个相关单测（含 7 个会话自愈/冷却、7 个 H1 数据驱动、runner 集成 2），全绿。
- 真实路径：R2 真实读路径 894543=一致（reused，零额外登录）；自愈通道由 state.json 落盘前 CubeClient checkCardRight 实证。
- 数据样本：29 张历史 capture 离线统计，结论可复算（脚本读 tmp/oa-pif/raw）。
- 无推断强结论：H1 口径偏差一律 warn/manual，不替人工下 block；type 新值落 manual。
- 降级诚实：冷却/失败显式 `OA_SESSION` 降级，不把过期会话当正常。

> 【已验证 2026-12-24｜pytest + 29 单离线统计 + 真实 R2 读路径】两遗留均收口：R2 自愈带持久化节流（非频繁/仅真过期触发），H1 改为数据驱动纯表单口径并补全 type=1。
