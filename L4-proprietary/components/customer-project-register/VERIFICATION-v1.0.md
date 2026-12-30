# customer-project-register — 验收记录 (VERIFICATION)

> 版本: v1.0 · 日期: 2026-12-30
> 验收对象: `L4-proprietary/components/customer-project-register/`（config/ + cpr/ + tests/ + config.example.yaml）
> 登记: registry `customer-project-register`（domain=delivery · authority=authoritative · lifecycle=**draft** · scheduling=on_demand）
> 说明: 本组件处于 **draft（建设中）**，本文档为「当前阶段验收记录」，非终验；终验文档待 lifecycle→stable 时补。

## 当前阶段验收标准

1. 单测全绿：`pytest tests -q`。
2. 健康探针可调用：`cpr/health.py` 输出 CPR health OK。
3. 核心约束落实（registry notes）：口径 A 有效合同 = 已归档且非无效；gate0/1 不可跳；`cdi.use_cpr` 三态 flag 默认 off，on 需 owner 二次授权；真实 ONES 只读 transport 已通（token 仅进程内存不落盘）。

## 测试范围

- 全量单测：`python3 -m pytest L4-proprietary/components/customer-project-register/tests -q`
- 健康探针：`python3 L4-proprietary/components/customer-project-register/cpr/health.py`

## 测试用例

| # | 场景 | 输入 | 预期结果 | 实测 |
|---|---|---|---|---|
| TC01 | 全量单测 | `pytest tests -q` | 通过（含 3 个预期 skip） | ✅ **190 passed, 3 skipped** in 0.67s |
| TC02 | 健康探针 | `health.py` | CPR health OK | ✅ CPR health OK (default mode off) |
| TC03 | 默认开关 | 未配置 cdi.use_cpr | off（默认关闭） | ✅ default mode off |

## 实测结果

```bash
# TC01
python3 -m pytest L4-proprietary/components/customer-project-register/tests -q
# → 190 passed, 3 skipped in 0.67s

# TC02
python3 L4-proprietary/components/customer-project-register/cpr/health.py
# → CPR health OK (default mode off)
```

- 结论: **当前阶段通过**。190 用例全绿 + 健康探针 OK + 默认 off 安全开关落实；符合 registry `draft` 状态（建设中组件不要求终验文档）。

## 遗留问题（如实记录）

1. 组件 lifecycle=draft，待建设收敛后补终验文档并转 stable（届时更新本文档版本）。
2. 3 个 skip 用例为预期跳过（外部依赖/需 owner 授权场景），转 stable 前需逐条复核。
