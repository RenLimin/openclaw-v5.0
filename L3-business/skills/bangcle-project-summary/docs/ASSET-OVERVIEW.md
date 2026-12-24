# 资产全貌 · bangcle-project-summary

> 生成：2026-12-24 ｜ 数据基准：2026-12-24（git HEAD 实测） ｜ 契约版本：P1 answer-spec-base v1.2 + P2 project-answer-spec v1.2 + format-spec-base v1.0 ｜ 归属：L3 项目域 / bangcle-project-summary
> 【已验证 2026-12-24|仓库 git 实测 + pytest 34 passed】

## 一、资产定位

| 维度 | 值 |
|---|---|
| 注册 ID | `skill-bangcle-project-summary`（capability-registry/registry.yaml:1207） |
| 生命周期 | `stable` v1.0.0（非实验态） |
| 层级/域 | L3 `project-management`；registry domain `project`；authority `overlap` |
| 路由 | 经 L4 `bangcle-project-manager-expert` 调用；`user-invocable: true` |
| 契约链 | P1 `answer-spec-base v1.2` + `format-spec-base v1.0` + P2 `project-answer-spec v1.2`（ADR-035） |
| 入仓 | 建设提交 `1e66fc9`（feat）+ `c56343f`（fix），本全貌文档随收尾提交；15 文件，1112 行 |

## 二、文件地图（git ls-files 权威口径）

```
bangcle-project-summary/
├── SKILL.md                               104 行  入口 / 双产物路由 / 4 道交付闸门
├── VERIFICATION-v1.0.md                    88 行  验收 + 两轮建设记录
├── assets/
│   ├── project-summary-report-template.md  85 行  ★ Report 唯一骨架（§4.1 六章 + §1.1 七维度）
│   └── delivery-ledger-template.md         45 行  ★ Ledger 13 列流水（报告附件）
├── scripts/
│   └── summary_lib.py                     145 行  纯逻辑库（无 IO，可单测）
├── tests/  （34 用例，hermetic：无网络/无 ONES 登录/无真实客户数据）
│   ├── conftest.py                         23 行  L2-infra 缺失 skipif 降级
│   ├── factories.py                        78 行  合成数据工厂（零客户数据）
│   ├── test_ledger_template_contract.py    51 行  Ledger 信封 + 13 列闸门
│   ├── test_summary_format_contract.py     86 行  域格式契约（章节/列/维度）
│   ├── test_owner_resolution.py            53 行  Hard Rule 3 owner 还原
│   ├── test_offline_e2e.py                 74 行  合成端到端
│   └── test_skill_references.py            29 行  引用不悬空 + 域闸门声明
├── docs/
│   ├── DESIGN-OUTLINE-v1.0.md             100 行  设计 + Q1–Q5 决策记录（v1.1 闭环）
│   └── ASSET-OVERVIEW.md                   本文件  资产全貌（实测）
└── references/ones-query.md                53 行  GraphQL 端点/鉴权
```

## 三、核心逻辑面（scripts/summary_lib.py，纯函数）

| API | 职责 | 规则 |
|---|---|---|
| `PLACEHOLDER_OWNERS` | 占位名单 | 空 / 管理员 / admin / 系统 / 流程自动化 |
| `is_placeholder_owner` | 判定 | — |
| `resolve_owner` | **Hard Rule 3** 还原 | 字段真人→`已验证`；占位+工时审批唯一人→`已验证`；评论多数→`推断`；无据→`【缺失】`（不臆造） |
| `status_category` | 状态归三桶 | 中文状态→ done / in_progress / to_do |
| `LEDGER_COLUMNS` | 13 列标准 | 序号/项目编号/交付日期/工作项编号/名称/状态/产品/版本/Tag/实施类型/责任人/明细/附件 |
| `build_ledger_rows` | 台账映射 | 按 number 去重、缺值标【缺失】、不伪造日期 |
| `aggregate_progress` | 进度聚合 | done/总数，三桶对账守恒 |

## 四、双产物路由（owner Q1 拍板）

```
汇总 / 现状 / 总览类意图 ──▶ Report（§4.1 六章 + §1.1 七维度；项目清单 8 列 + RAG 6 列）
导出明细 / 台账类意图 ────▶ Ledger（工作项级 13 列流水）
复杂客户交付 ─────────────▶ Report + Ledger.xlsx 两件套
```

## 五、交付闸门（4 道，全 fail-closed）

1. **通用信封 F1–F5** — `check_answer_contract.py`（只校统一信封；域内不下沉，owner Q2 拍板）
2. **域格式闸门** — `pytest tests/` 34 例全绿（必需章节子集 / 固定列 / 维度 / owner 因果；删任一必需章节/列即红）
3. **完成判据** — 每个工作项恰出现一次、状态与 ONES 一致、无凭据泄漏
4. **Q5 数据红线** — 运行期产出一律临时文件、定期清除；测试零真实客户数据（factories 合成，tmp_path 测完即弃）

## 六、测试验证（实测 34 passed）

| 测试族 | 用例 | 覆盖 |
|---|---|---|
| owner 还原 | 12 | 真人 / 工时强证据 / 评论多数推断 / 平票缺失 / 占位作者过滤 |
| 域格式 | 8 | 必需章节子集、项目清单 8 列、RAG 6 列、§1.1 维度、实例化过 checker、删节 fail-closed |
| Ledger | 4 | 信封、13 列、实例化 PASS、占位 BLOCK |
| 离线 E2E | 5 | 行数守恒 / 去重 / 状态分布 / 无日期不臆造 / Report 过 checker |
| 引用完整性 | 2 | L4 路径不悬空、域闸门声明必在 |
| 环境降级 | — | conftest：缺 L2-infra 则 skip（沙箱友好，真实仓库全绿） |

## 七、契约对齐（实测逐条）

- P2 §1.1 七维度 → §1 结论总览 + §2 客户实体/项目清单 + §3 履约义务 + §4 交付物/研发支撑 ✓
- P2 §4.1 六章 → §0 溯源链 / §1 总览 / §2 清单 / §3 义务 / §4 交付物 / §5 风险 ✓
- 项目清单 **8 列**、RAG **6 列**、Ledger **13 列** → 模板 + pytest 双锁 ✓
- F3 数据基准 → 元信息块「数据基准」+【已验证 日期|来源】；**取数未知不得用生成时间冒充** ✓
- 证据分级 → 【已验证】【推断】【缺失】三级，推断必有就近依据 ✓

## 八、质量信号与已知边界

- ✅ **无遗留项**（2026-12-24 两轮遗留已修并提交：L4 悬空引用、域闸门未接流程）
- ✅ 历史旧产物按 owner Q4：只标历史、不回补、随系统规则定期清除
- ⚠️ 边界 1：真实 ONES 取数依赖 L4 `ones-browser-export` + 专用 Chrome profile；**真实验证需登录态**，故本资产测试刻意零网络、合成数据
- ⚠️ 边界 2：`references/ones-query.md` 端点/字段以最近一次实测为准，取数前应复核
