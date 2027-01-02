# 12 · 变更历史（v8.0）

> **定位**：继承 v7.3 §12 + v8.0 条目。
> **继承来源**：`docs/architecture/00-system-architecture.md §12`（v7.3 内容拆分继承，非重写）
> **迁移状态**：已迁移（W2 完成，v7.3 §12 全部历史条目已迁入）

---

## 变更历史（最新在前）

| 日期 | 版本 | 变更 |
|---|---|---|
| 2027-01-02 | **8.1** | **W7 架构符合度审计 + W7-C 跨层收敛（task-20270101-001）**：① W7-A 只读审计——资产登记无缺口（81/81）、组件测试全覆盖、6 个 skill 补 self_test.sh（meeting-minutes/pdf-toolkit/ocr-digitalization/product-manager-expert/wecomcli-contact/ones-browser-export）；② 批次1——2 个 draft 转 stable（skill-custom-asset-assessment / customer-project-register，109 stable/0 draft/8 deprecated，`cdi.use_cpr` 保持 off）；③ 批次A——BrowserAdapter 依赖反转（唯一 L2→L4 反向依赖消除，L2 BrowserPort 端口 + L4 factory 注入）；④ 批次B——web-common 上收 L3（110 文件移动，6 个 L4 Web app 改经 L3，registry/05 文档/manifest 联动；门禁 `_new_asset_dirs` 补跨层移动识别）；⑤ 批次C——剩余 19 处 L4→L2 穿透分类处置：ontology_bridge 四份 `_ensure_paths` 收敛单点、test_oa_approval 硬编码绝对路径修相对、立 **ADR-202701-041** 登记例外（cat1 本体语义 2 过渡/cat2 纯通用 6/cat3 CLI·夹具 11）、v8 契约补 §2.1 运行时适配例外条款、层扫描器硬违规归零（0）且未登记违规 exit 1；⑥ §2 系统全景图改由 registry 生成（消除手工重绘占位）；⑦ 9-evolution-roadmap 过时计数修正（L2 30→62 / L3 9→18 / L4 11→37）。后续 C7（L3 contract-management ontology 端口）/C8（ocr/office 打包）/C9（collector 收敛）待 L3 建设窗口。 |

| 日期 | 版本 | 变更 |
|---|---|---|
| 2027-01-01 | **8.0** | **可移植总纲**：薄总纲 + 文档集 + 中性投影；新增 §5 可移植设计、§2 一页 canvas、§3.4 层↔文档↔资产归属图谱、§4 规则冲突治理；v7.3 降历史基线 |

| 日期 | 版本 | 变更 |
|---|---|---|
| 2027-01-01 | **7.3** | **ADR 权威目录归并（ADR-202601-040，Rex 拍板）**：① KB/adr 32 篇全部迁移至 `docs/architecture/adr/`（唯一权威目录，保 rename 历史、编号不变）；② ADR-202610-035 去重（删残缺镜像，KB 权威超集版落位）；③ KB/adr 留 README 指针索引；④ 机器依赖改道（gen_asset_inventory / system-assets.yaml）+ 全库 24 文件 ~60 处活引用改道（链接 0 失效）；⑤ §8 决策表补全 40 行 + 新增 ADR-202601-040 行；⑥ §14 口径更新为「41 篇（40 编号，023 双份）唯一权威目录」。 |
| 2027-01-01 | **7.2** | **Rex 拍板落地（B 类规则级）**：① §7.2 开发流程仲裁——8 步交付物 × FDE 5 阶段映射表（INTAKE 可选 0；DISCOVERY→PRD；DESIGN→OUTLINE+DETAIL；REVIEW→独立上下文审计；BUILD→IMPLEMENTATION-PLAN+代码；VERIFY→VERIFICATION+OPERATIONS）；优先级补回事故红线程（P0>架构>族C>族A>族B>P3）；② 状态体系批量统一——§10.4 四态表删除、归并引用 §1.2 映射表；全仓 🗂️ 已弃用 → 🗑️ 已废弃（状态标记清零）；③ ADR 目录归并（见下行 7.3）。 |
| 2027-01-01 | **7.1** | **独立审计 A 类修复（P0/P1/P2 事实与结构类）**：① §3.2 子节重排为 3.2.1 契约→3.2.2 适配→3.2.3 默认运行时→3.2.4 编码→3.2.5 能力盘点→3.2.6 自建组件（消除双 3.2.3 与倒挂）；② §9 子节 8.1/8.1.1/8.2 → 9.1/9.1.1/9.2；③ §3.3 技能台账补齐 L2 +6 / L3 +3 / L4 +3（13/8/11，与 registry 一致）；④ 组件计数实测校准（L2 27→30、L4 10→11、DESIGN 31→43 目录/147 文件）；⑤ §1.2 补**状态体系映射表**（registry 四态 ↔ emoji ↔ 含义，统一弃用图标 🗑️）；⑥ §11 术语补 FDE 全称渊源 / MVBO 中文全称 / V7 标预留；⑦ §14 事故红线与 ADR 口径修正 + 方法论路径补全；⑧ 调度描述改为「以 launchctl/scheduler-guard 实查为准」；⑨ §2.1 横切框补 Prompt 治理 + 建设方法论；⑩ §0 错误引用 §4→§3.5。**B 类（两套建设流程仲裁/ADR 目录归并/registry 前缀）待 owner 拍板**。 |
| 2027-01-01 | **7.0** | **按 Rex 指示升级（架构文档=所有建设起点）**：① §1.4 新增「建设方法论定位」——FDE/Ontology/Harness 为**方法论支柱**（怎么造/懂什么/怎么跑），**不构成独立层、不作问题起点、只承载与约束业务需求**，冲突优先级 P0>架构>方法论；② §11 术语表补 FDE/MVBO/Harness/治理 4 维/生命周期/编号集/加载优先级；③ §3.3 L2 技能表补登**治理技能族 4 技能**（system-asset-inventory / system-governor / system-health-check / custom-asset-assessment）并指向系统级技能设计；④ §4 横切新增「建设方法论」行；⑤ §14 新增「近一年问题沉淀索引」；⑥ §0 元信息加「所有系统建设的起点」声明；⑦ 新增系统级设计 `DESIGN-OUTLINE-system-skill-governance-v1.0.md`。 |
| 2026-11-27 | **6.1** | **能力路由与编排层 + L0-gateway 处置（ADR-037，Rex 拍板）**：① 新增 L2 基础设施组件 `capability-router`（模块：index_builder / intent / retriever / injector / planner / dag_bridge / registry_client；复用 `dag-orchestrator` 引擎不自建，降级回退现状），PRD + DESIGN-OUTLINE + ADR 三件套已出；② **L0-gateway 三组件正式移交运行时原生通道**（原生优先铁律 §1.3；§3.2.3 映射表逐条 ✅），归档为参考设计，§3.1.1 / §3.1.2 状态由 📐 骨架 → 📋 架构预留，骨架代码保留；③ ADR 原编号 ADR-202611-036 与 `docs/knowledge-base/.../ADR-202611-036-session-boundary-guard.md` 撞号，按 §10.1 递增序号规范改为 **ADR-037**；④ 新增 §8 ADR-037 行、§12 本行。 |
| 2026-10-30 | **6.0** | **Agent Prompt 规则体系（ADR-202610-035）**：① 确立 Prompt 规则为贯穿 L0~L4 的正交纵切层，内部 P0 身份宪法 / P1 通用应答契约 / P2 域应答契约 / P3 能力技能四级；② 明确「规则即代码」与「规则即指令」边界（22 条 CHECK_RULES 等确定性规则留代码层，证据/维度/定级等约束进 P1/P2）；③ 新增 P1 spec（L2-infra/prompts/answer-spec-base.md）+ P2 三域 spec（L3-business/prompts/project-answer-spec.md、contract-answer-spec.md；L4-proprietary/prompts/product-answer-spec.md）；④ 9 个 skill（4 项目子 skill + contract-approval + product-kb + 3 入口）补「应答规范」强制引用；⑤ 新增 §4 Prompt 治理行、§8 ADR-202610-035、§12 本行；资产清单补 Prompt 资产分类。 |
| 2026-10-30 | **5.9** | **L4 专家统一入口命名约定（方案 A）**：§7.4.1 明确——`*-manager-expert` / `*-expert` 类**统一入口属于 skill**（`L4-proprietary/skills/`），与 `L4-proprietary/components/` 下 Bangcle 专有组件区分，**不强制 `bangcle-` 前缀**，以业务角色命名即可；PME-001 `product-manager-expert`、CME-001 `contract-manager-expert`、PJME-001 `bangcle-project-manager-expert` 三种写法均合规，不重命名、不动引用。解决三入口前缀不统一的历史疑问。 |
| 2026-10-29 | **5.8** | **INFRA-CLN-001 建设完成转已上线**：① 实现 `tempcleanctl`（4 子命令 dry-run/clean/list/verify + 退出码 0/1/2/3；识别器/判定器/报告器/执行器；fail-closed：未标记不删、只 trash 禁 rm、trash 缺失中止、越界拒绝、symlink 不跟随）；② 13 个测试全绿（真实文件系统 + 真实 trash + 黄金基准）；③ 注册 cron isolated 每日 03:30 `clean --yes`，实删 announce WeCom 1313，无删除静默；④ `verify` 自检接入错误扫描（每 30m）；⑤ 立 **ADR-202610-034**。 |
| 2026-10-29 | **5.7** | **立项 L2 Workspace 临时清理 + 临时资产统一约定**：① 新增 L2 组件 `workspace-temp-cleanup`（INFRA-CLN-001，📐 规划态）——临时资产标记约定 + cron isolated 系统级定期清理（trash、只删已标记、dry-run 先行）；② §7.4 新增 **§7.4.5 临时/工作产物统一约定**：统一临时区（analysis_output / scripts/tmp / tmp / scratch）、双标记方式（目录命名 + `.openclaw-temp.json`）、默认 TTL（中间数据 7 天 / 台账报表 30 天）、正式交付物直接 commit 不进清理。本版本仅登记+约定，不含实现。 |
| 2026-10-29 | **5.6** | **Bangcle 合同管理专家统一入口**：① 新增 L4 技能 `contract-manager-expert`（CME-001），确立为 L4 层 Bangcle「合同管理相关」统一入口（核心职责=合同智能审查/风险/标的参照直接产出，路由 `bangcle-contract`；审批框架→`contract-approval` L3；通用纯逻辑/规则库→`contract-management` L3；Office 审批流→`office-contract`；标的匹配→`product-kb`；产品/PPT/项目/收入列入边界外）；② `bangcle-contract`（CLM-BANGCLE-001）状态 🚧建设中 → ✅已上线（P8 验收通过，125 passed/覆盖率95%）；③ L3 `contract-management`（CLM-GEN-001）状态 → 已上线（73 passed，核心纯逻辑建成）；④ L4 技能表补 CME-001；⑤ §7.6 覆盖表补 bangcle-contract 5 件套 + contract-management。 |
| 2026-10-29 | **5.5** | **Bangcle 项目管理专家统一入口**：① 新增 L4 技能 `bangcle-project-manager-expert`（PJME-001），确立为 L4 层 Bangcle「项目管理相关」统一入口（路由表：交付台账/履约义务/项目复盘/客户画像 → L3 四技能；交付月报/工时/交接 → delivery-center；ONES 数据 → ones-browser-export；产品/合同/PPT 列入边界外）；② 架构文档首次补登 **L3 层技能表**（项目管理四技能 + contract-approval）；③ L3 四技能 SKILL.md 加统一入口反向指针；④ PME 边界表中项目管理四行收敛为指向 PJME-001 单行。 |
| 2026-10-29 | **5.4** | **范围修正：PME 收窄为「产品相关」统一入口**：5.3 误将 `product-manager-expert`（PME-001）定位为整个 Bangcle 业务域统一入口；现按 Rex 修正收窄为 **L4 层 Bangcle「产品相关」统一入口**——仅覆盖产品咨询/功能/跨产品方案/SKU/价格/合同标的匹配/知识库检准，路由对象只有 `product-kb`；合同审批（bangcle-contract）、PPT（bangcle-ppt）、项目交付管理（L3 4 技能）列入 §边界外，不在本入口代办。product-kb(PKB-001) 组件登记与 L4 技能表补全（5.3 的其余内容）保持有效。 |
| 2026-10-29 | **5.3** | **Bangcle 产品管理专家统一入口**：① 新增 L4 技能 `product-manager-expert`（PME-001）并确立为 **L4 层 Bangcle 业务统一入口**（含 Bangcle 域技能/组件路由表：产品咨询/方案/检准核心职责 + product-kb / bangcle-contract / bangcle-ppt / L3 项目技能路由）；② L4 组件清单补入 `product-kb`（PKB-001，产品知识库）；③ L4 技能表由 2 项补全为 6 项（product-manager-expert / product-kb / bangcle-ppt / ones-browser-export / bdms-web-ui-design / fin-l4）；④ §7.6 资产覆盖表补 product-kb 5 件套 ✅。 |
| 2026-10-27 | **5.2** | **分层合同管理专家立项 + 命名规则 + 发布管理**：① 新增 L3 `contract-management`（CLM-GEN-001）与 L4 `bangcle-contract`（CLM-BANGCLE-001，泛微 OA + 企业微信，MVP 聚焦全文扫描解析 + 产品知识库参照）；② §7.4 扩展统一命名规则（目录 kebab-case / 组件编码 / 文档命名 / Python 命名）；③ 新增 §10 发布管理（SemVer + Release 流程 + 变更规则）；④ 历史资产备份 `backups/contract-approval-legacy-20261027/`。 |
| 2026-10-04 | **4.7** | **全量资产 5 件套补齐 + 垃圾清理 + 架构文档对齐**：① L3 7 个组件 PRD + OUTLINE + VERIF + OPS（28 份）；② L2 19 个组件 VERIFICATION.md + OPERATIONS.md（38 份）；③ cissp-learning 移至 L4/.deprecated；④ revenue-recognition 补入 L4 清单；⑤ AGENTS.md 瘦身 24679→11175；⑥ 清理 __pycache__/ .pyc / .bak / /tmp 垃圾；⑦ 资产清单 §7.6 全部标记 ✅。 |
| 2026-09-11 | **3.9** | **L0/L1 文档补齐 + L2 全量对齐**：① L0-gateway（auth-gateway/channel-router/session-manager）纳入架构文档，L0 双子层（Install + Gateway）正式定义；② L1-runtime 路径对齐（`adapters/<runtime>/` → `L1-runtime/adapters/<runtime>/`），纳入 4 个 L1 自建组件（tool-policy/context-bus/agent-registry/telemetry）；③ L2 DESIGN.md 从 3/26 → 18/18（0 缺失）；④ 纳入 13 个未声明 L2 组件；⑤ 命名对齐：config-management→config, sandbox-isolation→sandbox；⑥ 清理空目录 + __pycache__；⑦ 删除 L3-business 空目录。 |
| 2026-08-21 | 0.1 | 初版骨架(4 层架构 + 契约 + 演进路线) |
| 2026-08-21 | 0.3 | 新增 L2 上下文管理组件 |
| 2026-08-22 | 0.4 | 新增 L2 配置管理组件 |
| 2026-08-22 | 0.5 | 新增 L2 工具策略治理 |
| 2026-08-22 | 0.6 | 新增 L2 记忆语义检索组件 |
| 2026-08-23 | 0.7 | 建设路径 review — 文档与实际对齐 |
| 2026-08-23 | 0.8 | 全盘 review + 14 项修复 |
| 2026-08-24 | 0.9 | compaction 跨 provider 反模式定案 |
| 2026-08-24 | 1.0 | 知识库六项子能力补齐 |
| 2026-08-24 | 1.1 | L1 能力盘点补全 |
| 2026-08-24 | 1.2 | 沙箱隔离方案 B 落地 |
| 2026-08-24 | 1.3 | v4.0 对比优化: 状态机 + 六态标记 + Error Contract |
| 2026-08-24 | **2.0** | **范式转换: Agent 运行时作为可变因素。新增 L0 安装层 + L1 运行时抽象层。4 层 → 5 层。L2 解耦(68 处运行时硬耦合 → 抽象接口)。§5 从"OpenClaw 契约边界"改为"运行时契约边界"。ADR-012 accepted。** |
| 2026-08-24 | 2.1 | 补齐 L2 缺失能力: ① 会话生命周期管理(cron 每日清理 + deleteAfterRun + 分级策略,ADR-013); ② 错误自动处理(检测→分级→自愈闭环,ADR-014)。14 份 ADR accepted。10 个 L2 组件齐备。 |
| 2026-08-24 | 2.2 | 建设模型调度组件 model-scheduling: ① 模型注册表(从 openclaw.json 自动同步); ② 智能路由(任务分类 + 多级 fallback); ③ token 压缩(参考 9router RTK); ④ 用量追踪(每周从 provider API 获取); ⑤ 健康探测(每小时 ping)。11 个 L2 组件齐备。 |
| 2026-08-25 | 2.3 | model-scheduling 完善: ① 代理服务(proxy.py,自动启动+热更新); ② 自动启动(LaunchAgent,开机自启+崩溃重启); ③ 热更新(config_watcher.py,文件变更→≤10秒生效); ④ 端到端验证(闲聊→doubao-lite,编码→ark-code,推理→deepseek); ⑤ 回退方案(3份rollback文件)。 |
| 2026-08-26 | **2.4** | **agent 重建(SQLite 损坏) + cron 全清 + 心跳重建。L2 状态更新: 会话生命周期管理 + 错误自动处理 cron 已清除(设计保留,📋 待重建)。资产清单与运行时对齐。AGENTS.md 新增 L1 长任务隔离章节。** |
| 2026-08-31 | 2.7 | 新增 L2 Office 文档生成组件(011): python-docx/docxtpl/openpyxl/xlsxwriter/pandas/python-pptx 6库实测 + pptxgenjs-pro 技能协同,ADR-016 accepted。12 个 L2 组件齐备,10 个已上线。 |
| 2026-09-01 | 2.8 | 新增 L4 Bangcle PPT 模板系统(CPT-012,ADR-017): 深度解析官方模板设计规范(VI色/思源黑体/页面类型),创建 DESIGN.md + skills/bangcle-ppt 技能。首个 L4 组件。 |
| 2026-09-02 | 2.10 | 新增 L4 销售合同审批模块(SCA-001,ADR-018): 分级审批流程(按金额4级) + 风险扫描(基于民法典13项) + 合同生成(docx) + 审计追踪。Skill 形式交付,可独立使用。端到端验证通过。 |
| 2026-09-02 | 2.11 | 新增 L2 OCR 文档数字化组件(OCR-001,ADR-023): 扫描件/图片→高精度文本。RapidOCR主引擎+Paddle可选+600DPI+8版本预处理+版面分析+合同场景40+规则纠错。与Office文档生成(ADR-016)形成一读一写对偶。10页扫描件合同实测通过。 |
| 2026-09-03 | **3.0** | **L3 家庭及个人理财通用框架(FIN)启动: 6 个 FIN 组件设计齐备(ADR-026 accepted), DESIGN.md v1.0, 架构 v3.0 同步** |
| 2026-11-01 | **5.10** | **BDMS 按定稿原型前端重建完成（P1–P4）**: ①P1 base 布局品牌化（方形B标/深蓝侧栏/236↔68 折叠/数字右对齐/焦点环）；②P2 月报 4 子页签工作流重构（ctxbar+步骤条+导入/校准/问题清单/审批+审批时间线）；③P3 全页面标题副标题对齐；④P4 审批时间线字段回填 + 首页动态账期 + 启动迁移（`web/main.py` lifespan 修迁移不执行根因）；⑤遗留项清零（英文文案中文化+logo 去白描边）；⑥回归套件固化（32 项 UI 回归 + 9 页视觉 golden，41 项全绿）；⑦历史备份归档至 `archive/`；⑧架构文档/资产清单同步对齐。** |
| 2026-10-04 | **4.8** | **全量资产文档补齐 + 架构文档与实际对齐 + 系统升级 2026.9.8**: ① L3 7 组件 PRD+OUTLINE+VERIF+OPS (28份); ② L2 19 组件 VERIFICATION+OPERATIONS (38份); ③ L4 补入 revenue-recognition; ④ 架构文档 §7.6 全部标记 ✅; ⑤ OpenClaw 版本 2026.7.2→2026.9.8; ⑥ USER.md/MEMORY.md 瘦身。 |
| 2026-09-01 | **2.9** | **L4 交付中心运营引擎(BDMS v1.0)完整发布**: 24 个 Python 文件,3157 行代码。M1 数据采集(5个采集器) + M2 业务引擎(4个) + M3 报告生成(2个) + M4 审批流程 + M5 调度监控。端到端验证通过。**（注：2026-11 重建后实测 109 文件/30079 行，见 v5.5） |
| 2026-09-12 | **4.4** | **L2 logs 组件补录**: 补录 `L2-infra/components/logs/` 到 L2 组件表（骨架阶段，有 README + DESIGN.md 但未在文档声明）。 |
| 2026-09-11 | **4.3** | **L2 路径补全 + fin-l4 纳入**: ① L2 组件表 19 处路径加 `L2-infra/` 前缀（消除旧格式 `components/xxx/`）；② L4 新增 fin-l4 组件（家庭理财实例引擎，ADR-027）；③ L4 新增 fin-l4 技能（FIN-L4 6 大模块）；④ session-orchestrator 标记为 ❌ 已废弃（已并入 session-isolation 子模块）。 |
| 2026-09-11 | **4.2** | **路径精确化 + 技能体系文档化**: ① L3 组件表 9 处路径加 `L3-business/components/` 前缀；② L4 组件表 3 处路径加 `L4-proprietary/components/` 前缀 + bangcle-ppt-template→bangcle-ppt 修正；③ L2-infra/skills 机制说明（dag-orchestrator/role-library/ocr-digitalization 三个技能）；④ L4 ones-browser-export 技能纳入；⑤ mcp-server 标记为 📋 预留；⑥ session-lifecycle/error-handling DESIGN.md 引用修正（功能已集成至其他组件）。 |
| 2026-10-09 | **4.9** | **浏览器自动化体系化**: ①新增 L2 浏览器自动化设计规范 + 方法论; ②ONES/OA/工时门户/企微文档 4份详细设计; ③OA异步导出+iframe方案验证通过; ④设计文档编制规范制度化(7大必备要素)。 |
| 2026-09-11 | **4.0** | **L3/L4 全量对齐 + L2 路径修复**: ① L3 纳入 6 个未声明组件（DMS 核心框架/CISSP 学习/健康管理/办公业务/家庭理财引擎 + finance_engine symlink 说明）；② L4 纳入 2 个未声明组件（CISSP 训练/Office 合同）+ 已废弃组件声明；③ L1 纳入 error-handler 为第 5 个自建组件；④ L2 修复 6 处过时路径（`scripts/` → `components/<name>/`）；⑤ L2 组件计数修正 17→18（补入 session-isolation-sharing/knowledge-base/model-scheduling/OCR/Office 生成）；⑥ L2 DESIGN.md 全部标记为 ✅。 |
| 2026-09-07 | **3.4** | **文档对齐实际状态 + L3 分层落地**: ① 会话生命周期管理 cron + 错误自动处理 cron 已重建上线（之前 08-26 清除的状态过时）；② L4 Bangcle PPT 模板系统已上线；③ L3 家庭理财 FIN 通用引擎从 L4 迁到 L3，对齐 ADR-026 分层决策；④ 上下文管理全覆盖（补全 subagent 保护规范 + subagent_ctx_guard.py 辅助脚本 + compaction fallback 方案）；⑤ 新增 OCR 文档数字化组件（023）；⑥ 资产清单对齐实际状态。 |

---

## W2 迁移对照（继承率可测）

| 源（v7.3） | 必带内容 | 验收判据 |
|---|---|---|
| §12 | §12 变更历史（最新在前 + ISO 日期） | 历史条目不丢；v8.0 条目置顶 |

## 迁移说明

- **继承**：v7.3 §12 全部历史条目（W2 拆入完成）
- **新增**：v8.0 条目置顶
- **不改**：已锁定的契约与 ADR 编号

> 数字不手写：资产计数由 registry 生成，本篇不固化易过时数字。
