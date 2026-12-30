# project-delivery-ledger — 验收文档 (VERIFICATION)

> 版本: v1.0 · 日期: 2026-12-30
> 验收对象: `L3-business/skills/project-delivery-ledger/`（contracts/ + pdl/{models,invariants,normalize,scoring,ports,enums,errors}.py + tests/）
> 登记: registry `project-delivery-ledger`（domain=delivery · authority=authoritative · lifecycle=stable · scheduling=on_demand）
> 定位: L4 CPR 父契约；`validate_ledger` 纯函数零 IO。

## 验收标准（Definition of Done）

1. `pdl` 领域模型完整：履约项/合同/验收等实体 + 不变量（invariants）+ 规范化（normalize）+ 评分（scoring）+ 端口抽象（ports）分层清晰。
2. 纯函数零 IO：`validate_ledger` 不触碰文件系统/网络（registry notes 明示）。
3. 测试全绿：`pytest tests -q` 通过，覆盖核心不变量与评分逻辑。
4. 与 L4 CPR 契约一致：本 skill 为 CPR 父契约，接口与 `customer-project-register` 对齐。

## 测试范围

- 全量单测：`python3 -m pytest L3-business/skills/project-delivery-ledger/tests -q`
- 冒烟：模块可导入、端口枚举可用。

## 测试用例

| # | 场景 | 输入 | 预期结果 | 实测 |
|---|---|---|---|---|
| TC01 | 全量单测 | `pytest tests -q` | 全部通过 | ✅ **68 passed** in 0.04s |
| TC02 | 模块导入 | `import pdl` | 无 ImportError | ✅ 各模块（models/invariants/normalize/scoring/ports/enums/errors）在位 |

## 实测结果

```bash
# TC01
python3 -m pytest L3-business/skills/project-delivery-ledger/tests -q
# → 68 passed in 0.04s
```

- 结论: **通过**。68 用例全绿，覆盖不变量/规范化/评分核心路径；纯函数零 IO 设计符合 registry notes（测试 0.04s 即佐证无外部 IO）。

## 遗留问题（如实记录）

1. 无。单测全绿；registry health 探针 = `pytest -q`，同步通过。
