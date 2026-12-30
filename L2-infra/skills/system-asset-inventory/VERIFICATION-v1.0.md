# system-asset-inventory — 验收文档 (VERIFICATION)

> 版本: v1.0 · 日期: 2026-12-30
> 验收对象: `L2-infra/skills/system-asset-inventory/`（SKILL.md + assets/inventory-best-practices.md + scripts/system_inventory.py + scripts/deploy_readiness.py + scripts/self_test.sh）
> 登记: registry `skill-system-asset-inventory`（domain=governance · authority=authoritative · lifecycle=stable · scheduling=on_demand）

## 验收标准（Definition of Done）

1. `system_inventory.py` 三源合并盘点可运行（workspace 仓 + 全局 `~/.openclaw/` + `openclaw.json` 配置），输出人类可读报告与 `--json/--full-json` 两种机器格式。
2. `deploy_readiness.py` 部署就绪四维度（可移植性/依赖/配置/落点）盘点可用，支持 `--json`。
3. 引擎**零写操作**：只读盘点，不修改任何被扫资产（自测含「工作区状态与运行前一致」校验）。
4. `self_test.sh` 一键自测全绿：4 份报告生成 + 摘要字段齐全 + 部署四维度齐全 + 零写校验。
5. 输出落 `reports/system-inventory/`（与 registry entry 一致）。

## 测试范围

- `system_inventory.py`：默认全量、`--json`、`--full-json`、`--out-dir`。
- `deploy_readiness.py`：默认全量、`--json`。
- `self_test.sh`：一键端到端（生成→校验→零写断言）。

## 测试用例

| # | 场景 | 输入 | 预期结果 | 实测 |
|---|---|---|---|---|
| TC01 | 一键自测 | `self_test.sh` | 4 报告生成 + 4 项校验全过 | ✅ 全部自测通过 |
| TC02 | 盘点 CLI | `system_inventory.py --help` | 参数齐（--json/--full-json/--out-dir） | ✅ usage 正常 |
| TC03 | 部署就绪 CLI | `deploy_readiness.py --help` | 参数齐（--json/--out-dir） | ✅ usage 正常 |
| TC04 | 报告产物 | 自测生成 | 4 份落盘且非空 | ✅ 01(19.7KB)/02(9.2KB)/system-inventory.json(326KB)/deploy-readiness.json(28KB)/01-inventory-summary.json(5.4KB) |
| TC05 | 零写校验 | 自测内 | 引擎不改动工作区 | ✅ 与运行前一致 |

## 实测结果

```bash
# TC01
bash L2-infra/skills/system-asset-inventory/scripts/self_test.sh
# → OK: 01-系统资产全量盘点报告.md 生成 (19771 bytes)
#   OK: 02-可移植性与部署就绪报告.md 生成 (9205 bytes)
#   OK: system-inventory.json 生成 (326770 bytes)
#   OK: deploy-readiness.json 生成 (28044 bytes)
#   OK: 01-inventory-summary.json 生成 (5449 bytes)
#   OK: 摘要字段齐全且数量合理
#   OK: 部署就绪四维度齐全
#   OK: 引擎零写操作（工作区状态与运行前一致）
#   === 全部自测通过 ===

# TC02/TC03
python3 L2-infra/skills/system-asset-inventory/scripts/system_inventory.py --help
python3 L2-infra/skills/system-asset-inventory/scripts/deploy_readiness.py --help
# → usage 均正常，参数与 SKILL.md 一致
```

- 结论: **通过**。三源合并盘点、部署就绪四维度、零写约束、一键自测全部实测符合 SKILL.md 与 registry notes。

## 遗留问题（如实记录）

1. 无。全量自测通过；registry health 探针 `skill-system-asset-inventory: === 全部自测通过 ===` 同步绿。
