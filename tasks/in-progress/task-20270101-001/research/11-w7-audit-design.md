# W7 · v8.0 架构符合度与资产完成度审计（只读阶段）

> 日期：2027-01-02  
> Owner 授权：「启动，另外缺口请直接补充！」  
> 阶段：AUDIT（只读）→ 低风险缺口自动修复 → 高风险/裁决项单列

## 1. 目标

不是重新登记资产（`capability_registry.py --coverage` 已实测 **81/81 = 100%**），而是回答：

1. **层依赖方向是否合规**：只允许 L4→L3→L2→L1/L0；禁止 L4→L2、L3→L4、L2/L3/L4 反向依赖。
2. **L3 是否贫血 / 通用能力是否被困 L4**：L2=63、L3=17、L4=37，需用依赖证据判断，而非凭目录名。
3. **draft/deprecated 是否收口**：2 个 draft 给出补完或下线路径；8 个 deprecated 给归档/删除路径。
4. **资产完成度是否齐**：自建代码的测试、health 探针、文档/frontmatter、调度与运行状态。
5. **缺口分级**：低风险直接补；跨层重构、删除、安全级别变更必须 owner 裁决。

## 2. 范围与噪音排除

- 自建代码根：`L2-infra/`、`L3-business/`、`L4-proprietary/`（L0/L1 另行按不可修改契约处理）。
- 排除：`.venv/`、`venv/`、`site-packages/`、`node_modules/`、`__pycache__/`、`.git/`、构建产物、归档备份目录。
- symlink 不跨层解析为违规；以链接目标和实际 import 双证据复核。

## 3. 机器验收口径

| 编号 | 检查 | 通过标准 |
|---|---|---|
| W7-D01 | Python import 跨层 | 0 条 L4→L2/L1/L0、0 条 L3→L4/L1/L0、0 条 L2→L3/L4（运行时适配例外需 allowlist + ADR） |
| W7-D02 | Shell/path 跨层 | 同上，扫 `python3 Lx-...`、`source .../Lx-...`、相对路径逃逸 |
| W7-D03 | 运行时 API 直调 | L2–L4 不直接绑定具体运行时 API；必须经 L1/adapters（例外登记） |
| W7-D04 | L3 通用化候选 | 输出「L4 中无客户专有名词、可抽象到 L3」的候选，附证据；不自动重构 |
| W7-D05 | draft 收口 | 每个 draft 有二选一裁决：补完 stable / 下线 deprecated |
| W7-D06 | deprecated 清退 | 每个 deprecated 有删除/归档/保留原因，调度和入口无残留 |
| W7-D07 | 测试覆盖 | 每个有逻辑的自建组件至少有测试入口；网络/安全功能必须真实 HTTP/E2E |
| W7-D08 | health 探针 | 需长期运行/对外服务的组件有探针；on-demand 组件明确 lifecycle，不得误判 failed |
| W7-D09 | 文档/元数据 | registry 条目、README/SKILL frontmatter、entry 路径一致 |
| W7-D10 | 调度状态 | scheduler-guard rc=0；无假接线、无孤儿、无未接线意图 |

## 4. 执行波次

- **W7-A（只读）**：生成机器审计报告 `research/11-w7-architecture-audit.md` + 结构化 JSON。
- **W7-B（直接补低风险）**：元数据/文档/测试入口/探针声明/错误退出码等可逆修复，逐提交。
- **W7-C（裁决）**：跨层重构、L3 抽象、删除资产、RED LINES 分级调整，仅给方案，不擅动。

## 5. 安全边界

- 不改安全分级（C-09/C-16 仍需 owner 明示）。
- 不删除 deprecated 资产；本轮最多登记处置方案。
- 不做 L4→L3 抽象重构；只出候选和设计。
- 所有提交走 `safe_commit.py`，显式路径，独立可回滚。
