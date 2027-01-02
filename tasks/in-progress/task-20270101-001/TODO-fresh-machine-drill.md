# 待办：fresh-machine blind drill（S1 复制验收）

- **状态**：待环境（blocked on environment）
- **登记**：2027-01-02，owner 指示「需要新环境，记录待办即可」
- **硬 deadline**：**2027-01-31**（首次盲跑，14-portability §9.2；此后每季度一次）
- **依据**：`docs/architecture/v8/14-portability.md` §9 / `docs/architecture/v8/runbook-fresh-machine.md`（S0–S10）

## 为什么是待办而非当场收

- drill 全部价值在「空白起点」；在源机跑无意义（源机已有全部状态，测不出复制能力）。
- 当前云 profile = 0（`sessions cloud_profiles` 返回空），无现成空机/VM。
- 本机建隔离用户 + 干净目录只能做**半盲跑**，测不到「空机装 OpenClaw」段真实耗时，不满足 S1 验收。

## 需要 owner 提供（三选一）

1. 一台空 macOS / 可远程的 VM（首选，完整 S1）；
2. 授权在本机新建隔离用户做等效演练（半盲，需在报告里标注局限）；
3. 配置一个云 profile 后由我起机。

## 执行内容（环境就绪后）

1. 在隔离环境按 `runbook-fresh-machine.md` S0–S10 完整复制（零凭据，只走槽位 + 人工重放）；
2. 跑全部健康探针，目标 100% 绿；
3. 功能抽检 + 记录耗时；
4. 产出 `docs/architecture/v8/drill-report-2027Q1.md`。

## 准出标准（硬）

- 端到端 **≤120 分钟**；
- 健康探针 **100% 绿**；
- 零凭据进包（只允许槽位 + 人工重放命令）；
- 耗时趋势不劣化（首次无基线，建立基线）。
