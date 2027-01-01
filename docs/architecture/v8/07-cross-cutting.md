# 07 · 横切关注点（v8.0）

> **定位**：继承 v7.3 §4 + §5.5–5.7。
> **继承来源**：`docs/architecture/00-system-architecture.md §4、§5.5–5.7`
> **迁移状态**：W1 骨架 + 三源对账挂接（2027-01-01，见 `research/07` §D/E）；W2 拆入全文

---

## 1. 关注点 ↔ 机制 ↔ 落地组件（v8.0：抽象词落到组件名）

| 关注点 | 机制 | 落地组件 / 权威源 |
|---|---|---|
| 安全 | 凭据零入库 · 只读红线 · 明文扫描 | `secret_scan`（门禁 step0）· credentials · **wecom-ax-collector（C-01 只读实现）** |
| 合规 | 客户数据不入库 · force-add 门禁 | tracked_artifact_check（step10） |
| 可观测 | 健康探针 · 错误扫描 · 水位预警 | observability · logs · error-scan（plist） |
| 可靠性/自守护 | 会话护栏 · 恢复 · 隔离 · 网关安全 | context-management · **context-guardian** · session-boundary-guard · session-isolation · session-recovery · **gateway-safety** · auto-recovery · service-guardian |
| 系统治理 | 资产/规则/调度治理 | system-governor · capability-router · scheduler-guard · delivery-quality |
| 记忆 | 记忆嵌入 · 晋升门 · AI 知识库 | memory-embedding · **memory-promotion-gate** · ai-knowledge-base |
| 成本 | 模型调度 · 用量统计 | model-scheduling · provider-health（plist） |
| 知识管理 | Markdown 源真相 + 索引可重建 | knowledge-base · `kb_index.py` |
| Prompt 治理 | P0–P3 纵切层（ADR-035/039） | answer-contract-spec/guard · ADR |
| 建设方法论 | FDE / Ontology / Harness | BUILD-RULES（见 §2） |
| 可移植（v8.0） | 两树复制 · manifest · 中性投影 | `14-portability.md` |
| 工程纪律（v8.0） | 16 红线 S/A/B + 架构家族自适用 | `15-constitution.md` · `13-lessons-index.md` · 08 §4.8 |
| 规则冲突治理（v8.0） | 优先级仲裁 + 机器识别 | `rule_conflict_check.py`（08 §4.7） |
| 统一错误契约 | 信封 code/message/stage/evidence | error-handler（L1） |
| 运行时守护 | 重启安全 · 压缩守护 · 看门狗 | gateway-watchdog · compaction-gate（plist，§5.6 继承） |

## 2. 规则/规范家族权威源（v8.0 补挂，research/07 §D）

> 规则单点定义、不复制正文；下列文件是各主题的**唯一权威源**，文档集只引用。

| 主题 | 权威文件 |
|---|---|
| 资产建设三支柱 | `docs/architecture/BUILD-RULES-asset-construction-v2.0.md` |
| AI 能力工程 | `docs/architecture/BUILD-RULES-AI-capability-engineering-v1.0.md` |
| 运行/应答反馈（唯一源） | `docs/architecture/RUN-RULES-agent-operation-v2.1.md` |
| 全规则地图 + 优先级仲裁 | `docs/architecture/RULES-MAP-system-norms-v1.0.md` |
| 事故红线全索引 | `docs/architecture/INCIDENT-REDLINES-index-v1.0.md` |
| **版本/变更管理（唯一源）** | `docs/conventions/version-management.md` |
| 提交与配置 | `docs/conventions/commit-and-config.md` |
| 交付验收 7 步法 | `docs/conventions/delivery-acceptance.md` |
| 开发标准 | `docs/conventions/dev-standards.md` |
| Git 协作隔离 | `docs/conventions/github-collaboration.md` |
| 多会话建设 | `docs/conventions/multi-session-build.md` |

## 3. 继承的运行时契约（v7.3 §5.5–5.7）

- 统一错误信封（§5.5）· Gateway 重启安全与压缩守护（§5.6）· 会话边界护栏（§5.7）。

---

## W2 迁移对照（继承率可测）

| 源（v7.3） | 必带内容 | 验收判据 |
|---|---|---|
| §4、§5.5-5.7 | §4 横切 + §5.5 错误契约 + §5.6 重启/压缩 + §5.7 会话护栏 | 横切 8 类全在；运行时守护 3 节无删 |

## 迁移说明

- **继承**：v7.3 §4、§5.5–5.7 全文（W2 拆入）
- **新增**：自守护组件挂接（粗体）；规则家族权威源表；可移植/工程纪律/规则冲突三行
- **不改**：已锁定契约与 ADR 编号
