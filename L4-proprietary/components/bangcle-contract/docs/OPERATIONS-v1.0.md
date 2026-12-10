# Bangcle 合同管理专家 — 操作手册（OPERATIONS）

| 项 | 值 |
|---|---|
| 文档 | OPERATIONS |
| 版本 | v1.0 |
| 组件编码 | bangcle-contract（CLM-BANGCLE-001） |
| 依据 | PRD / DESIGN-DETAIL / VERIFICATION v1.0 |

> 本期范围：MVP 四步分析闭环（获取→数字化→风险→product-kb 满足度→报告），CLI 驱动。
> v1.1：新增 Contract Ontology Bridge（合同运营对象 + Proposal Gate + 写回/补偿），CLI `ontology` 子命令。

---

## 1. 环境要求

| 项 | 要求 |
|---|---|
| Python | ≥ 3.10 |
| L3 依赖 | `L3-business/components/contract-management`（同仓库，path 引用） |
| L4 同级依赖 | `L4-proprietary/components/product-kb` + 本地 `data/product_kb.db` |
| L2 依赖 | OCR 组件（扫描件）、持久化 SQLite 约定 |
| 浏览器兜底 | Playwright 1.61 + CDP Chrome（复用 BDMS），`NO_PROXY=*` 连本地 CDP |
| 凭据 | IAM/IMAP/企微等一律从 `~/.openclaw/secrets/` 读取 |

依赖安装（Playwright，仅浏览器兜底需要）：
```bash
python3 -m pip install playwright && python3 -m playwright install chromium
```

---

## 2. 目录结构

```
bangcle-contract/
├── contract_review/
│   ├── ingest.py / digitize.py / parser.py
│   ├── risk.py / kb_match.py / report.py
├── repository/db.py
├── services/oa/{cube.py,browser_fallback.py,approval_log.py}
├── cli/contractctl.py
├── scripts/{register_contract_ontology.py,reconcile_oa.py}
├── data/                     # SQLite、暂存（gitignored）
├── tests/{unit,e2e}
└── docs/
```

---

## 3. 安装与初始化

```bash
cd <repo>
# 1) 确认 product-kb 库存在（缺失则导入价格表重建）
ls L4-proprietary/components/product-kb/data/product_kb.db
#    重建：cd product-kb && ./scripts/init_db.sh && ./scripts/import_price.sh "<价格表.xlsx>"

# 2) 初始化本组件 DB（reviews/kb_matches/audit_logs）
contractctl init-db        # 或 repository 迁移脚本

# 3) 建立 OA 会话（首次 / 会话失效时）
contractctl oa-login       # headless IAM 登录 + 点 OA 卡片换票，写 storage_state
```

---

## 4. 日常操作

```bash
# 上传/本地合同审查
contractctl review --file ./某合同.pdf --source upload

# 从泛微 Cube 拉合同审查（API→浏览器自动兜底）
contractctl review --oa-billid 15134

# 取报告
contractctl report <review_id> --format md
contractctl report <review_id> --format xlsx
```

输出：分步进度（数字化/风险/参照匹配/报告）+ `overall_risk / satisfaction / report_path`。

> **OA 审查取数顺序**（2026-10-29 起）：① 优先把合同**附件原文**（pdf/docx/扫描件）数字化走全文管线（method=`oa_attachment`，与本地上传同口径）；② 无可用附件时回退卡片摘要 / 主字段拼接文本（method=`oa_cube`）。早期版本只审字段摘要、不审正文的偏差已修复。

### OA 单据附件「界面直接下载」（2026-12-07 起，能力 `oa-attach-ui-download`）

已知单据 **requestid** 时，无需预知 fileid，驱动真实 OA UI 端到端下载附件（headless chromium + storage_state）：

```bash
# 先列单据附件（只读，不下载）
contractctl oa-dl-attach 634481 --list

# 下载全部附件到目录
contractctl oa-dl-attach 634481 data/reports/oa-attachments

# 只下文件名含某子串的附件 + 合同号 fail-closed 校验（不符即删并退出码 2）
contractctl oa-dl-attach 634481 ./out --name-contains KJ190926043BC --expect-contract-no KJ190926043BC
```

- UI 链路：workflow 单据 `a.wea-field-link` → 文档详情弹窗 → `i.icon-coms-download2` → 浏览器 download 落盘；magic 校验（PK/OLE2/PDF/图片）。
- 走 **launch + storage_state**，**不用 CDP 9333**（CDP 不支持下载拦截）。
- 会话失效先 `contractctl oa-login`（耗一次 IMAP 验证码）。
- 详见 `docs/VERIFICATION-oa-attach-ui-download-v1.0.md`。

---

## 4-jira. JIRA 只读取数（2026-12-10 起，能力 `jira-rest-readonly`）

REST API + Basic Auth（非浏览器），强制直连绕本机代理、忽略内网过期证书。
凭据仅来自环境变量 `JIRA_USER/JIRA_TOKEN` 或仓库外 `~/.openclaw/data/jira/config.json`（chmod 600）。

```bash
# 连通/认证探针
contractctl jira-search --ping
# 原生 JQL（自动分页）
contractctl jira-search --jql 'text ~ "赛迪"' --json-out /tmp/jira.json
# 赛迪专项 17 词扫描 → 去重 7168 → summary 专项过滤 75 → 分组落盘
contractctl jira-search --saidi --json-out /tmp/saidi_sweep.json
```

退出码：0 正常｜2 其它错误｜3 认证失败（401/403）｜4 数据源不可达（fail-closed，不得解读为无记录）。
仅只读 GET；合同号 KJ* 在 JIRA 无记录属正常。详见 docs/DESIGN|VERIFICATION-jira-rest-readonly-v1.0.md。

## 4c. OA 流程附件审计（v1.13）

DOM 级真实附件判定（泛微 wea-upload-list），杜绝「找第一个文件链接就点」误抓页面残留元素。

```bash
# 审计单个流程：附件判定 JSON + 表单正文归档 Markdown
contractctl oa-workflow-audit --requestid 282101 --out /tmp/oa-wf-audit
```

- 输出：JSON（attachments/rel_resources/empty_upload_fields/note）+ 归档 md（附件判定 + 完整表单正文含审批链）
- 空附件显式标注 `attachments: []`（无附件 ≠ 抓取失败）
- 会话过期自动调 `refresh_oa_session()` 自愈（复用 browser_fallback 进程级共享驱动）
- 全程只读；归档落本地。详见 docs/DESIGN|VERIFICATION-INCREMENT-oa-workflow-attachment-audit-v1.13.md。

## 4a. 合同运营对象（Contract Ontology Bridge，v1.1）

> 合同作为 L2 运营对象（object_type=`contract`）经 Proposal Gate 执行 submit/approve/reject；
> 写回真实生效（L4 contract 表）并全程审计（L2 提案/决策记录双写）。依赖：L2 ai-knowledge-base + L3 contract-management（同仓库 path 引用）。

```bash
# 1) 装配（幂等：L4 contract 库 + L2 ai_kb 库 + domain/functions/actions）
contractctl ontology register-contract-ontology --db <path> --ai-kb <path>   # 或 scripts/register_contract_ontology.py

# 2) 登记合同为运营对象（幂等；必须先登记才能操作，CWA 封闭世界）
contractctl --db <path> ontology register "HT-2026-001:100000"

# 3) 生命周期动作（submit=auto 审；approve/reject=human 审）
contractctl --db <path> ontology submit  1 --operator sales --idempotency-key k1
contractctl --db <path> ontology approve 1 --operator boss --role "销售经理" --comment 同意
contractctl --db <path> ontology reject  1 --operator boss --role "销售经理" --comment 驳回

# 4) 查询
contractctl --db <path> ontology status    1     # L4 状态 + L2 metadata + 决策链双视角
contractctl --db <path> ontology proposals --status committed
```

**关键语义：**
- `validated ≠ committed`：校验通过只留痕，审批（review）后才 commit 写回；
- 越权：agent 审 human 级动作 → `PermissionError`（L2 硬拒绝）；
- 非法状态流转（如未 submit 直接 approve）→ 提案留违规痕（`illegal_transition`），不写回；
- 幂等：同 `idempotency_key` 重复动作返回既有提案，无二次副作用；
- 写回失败（Saga 第二步注入故障）→ 逆序补偿，L4 回滚 + 决策记录 `compensated` + 提案 `failed`；
- 补偿不可用（无 before 快照）→ 人工对账工单记录，不静默。

---

## 4b. OA 审批流每日对账（Palantir P4.4，v1.2）

> 只读对账：本地合同状态 ↔ OA 真实审批流，产出四态偏差报告，**永不自动写回**。
> 依赖：泛微 OA 会话（见 §5）+ CubeClient + ApprovalLogReader。

```bash
# 手动触发（全量）
python3 scripts/reconcile_oa.py                 # 详细 JSON
python3 scripts/reconcile_oa.py --quiet         # 精简 JSON
python3 scripts/reconcile_oa.py --contract-id 5 # 只对单个合同
```

**数据链（全部只读）：**
```
contracts.oa_billid
  → CubeClient.get_contract(billid).main_fields["合同审批流程→"] = requestid
  → ApprovalLogReader.read_approval_chain(requestid) = 真实审批链
  → reconcile() 四态比对
```

**输出：** `memory/oa-reconcile-latest.json`（gitignored，最新机读报告）。
四态：`in_sync` / `oa_ahead`（OA 已推进本地未记录）/ `local_ahead`（本地超前）/ `oa_unknown`（读不到，不伪造）。
单合同失败降级 `no_billid` / `no_requestid`，不中断整批。

**调度（Gateway cron）：**
- job：`oa-reconcile-daily (P4.4)`，每天 `30 9 * * *` Asia/Shanghai；
- payload：command `["/opt/homebrew/opt/python@3.14/bin/python3.14", "scripts/reconcile_oa.py", "--quiet"]`，cwd=组件根；
  ⚠️ 必须用绝对路径解释器：cron 环境 `python3` 解析到系统 Python 3.9（x86_64 numpy 不兼容 arm64）；
- 只落盘 + run history，不投递通知（有偏差后再按业务接通知渠道）；
- 手动触发：`openclaw cron run <job-id>`。

**语义提醒：** 对账只检测不修复；发现偏差 → 人工处置（同步本地 / 冲销工单），写永远走提案 + 授权（P4.3）。

---

## 5. OA / 凭据运行说明

- OA 为 **泛微 e-cology 9 Cube**，主键 `billid`；会话经 IAM SSO 换票（IAM 登录后点「OA协同办公平台」应用卡片换票，直导 OA / 跨 context 注入 cookie 均不建立 ecology 会话）。
- **会话有效期：实测约 2 小时 idle 超时**（2026-10-29 实测 13:42 建 / 15:43 失效；非早期侦察估的 12h）。落盘 cookie 全为 session cookie（`expires=-1`：`ecology_JSessionid`/`JSESSIONID`/`__randcode__`），由泛微 e-cology 服务端控制，**客户端不可延长**。
- Cookie/state 存本地 `~/.openclaw/data/clm-oa-recon/state.json`（权限 600，gitignored），**绝不入库、不打印**。
- Cube REST 失败（403/字段懒加载）自动降级浏览器：CDP Chrome → `iframe#mainFrame` → 取附件。
- **会话过期需手动重登**：`contractctl oa-login`（headless IAM + IMAP 读验证码）。注意每次重建**消耗一次真实 IMAP 验证码**，非完全无人值守；命令落盘前会用探针 billid 跑 `checkCardRight`，验证通过才报「✅ 已建立」，绝不假成功。
- **判登录成功看 DOM 不看 URL**：IAM SPA 登录后 URL hash 可能停在 `#/login`，须以页面内容（含「任立民/首页」）为准。
- **E2E 行为**：OA 会话失效时 TC-OA-01~03 自动 **skip 留证**（禁止伪 pass），刷新会话后即恢复真跑。

---

## 6. 故障排查

| 现象 | 排查 / 处理 |
|---|---|
| `product_kb.db` 找不到 | 见 §3 重建；kb_match 会标注"未做参照"而非静默通过 |
| OA 返回「登录信息超时 002」 | 会话约 2h idle 过期（正常现象），跑 `contractctl oa-login` 重建（耗一次 IMAP 验证码）；E2E 此时自动 skip 留证 |
| Cube 接口 403 | 账号无该卡片权限或会话异常；系统自动转浏览器；仍失败报"账号权限" |
| CDP 连不上 9222 | Chrome 未以 remote-debugging 启动；检查 BDMS browser_adapter 启动逻辑；确认 `NO_PROXY=*` |
| IMAP 取到旧验证码 | 登录脚本须"提交前记基准、只取本次新到、倒序最新"（已在 DETAIL 注明） |
| OCR 失败/置信度低 | 该合同标记未数字化，不继续风险扫描；检查 L2 OCR 模型 |
| 大文件无进度 | 确认走 job/分步输出（>10s 必须有进度，进度条铁律） |
| 报告无法条依据 | 法条只能来自 L3 受控规则库；检查 finding.law 是否在 CHECK_RULES |

---

## 7. 安全与合规

- 合同原文全程本地，不发公网模型；语义轨关闭。
- 审计 append-only；幂等键 `billid + event_id`（回写功能本期不开放）。
- 同意/驳回等决策由人做出，本组件只产出解析/比对/建议。
- **OA 附件即用即焚**：OA 拉取的合同原文只在系统临时目录（`$TMPDIR/clm_oa_*`，非 git workspace）短暂落盘；数字化读出全文后 `finally` 立即 `rmtree` 删除，审查失败也删，**不长期留存、不入库**。本地上传件仍落 `data/staging/<sha1>`（gitignored）供取证，两条路径策略不同。

---

## 8. 变更历史
- 2026-12-10：新增 `jira-search`（能力 `jira-rest-readonly`），REST API 只读取数 + 赛迪专项扫描；凭据仓库外 600，fail-closed。
- 2026-12-10：新增 `oa-workflow-audit`（能力 `oa-workflow-attachment-audit` v1.13），DOM 级真实附件判定 + 表单归档 + 会话自愈；驱动=4 流程误抓同名 zip 事故。

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-10-27 | v1.0 | 初版：MVP 分析闭环运维 + Cube/浏览器兜底排查 |
| 2026-10-29 | v1.0 | 更正 OA 会话有效期为实测约 2h idle（原误记 12h）；补换票/落盘/验证码/DOM 判定/E2E skip 等运维事实 |
| 2026-10-29 | v1.0 | OA 审查改用合同附件**原文全文**（原仅审卡片字段摘要）；附件临时目录**即用即焚**（finally rmtree，不留存/不入库）；新增 `contract_review/oa_text.py` + 5 条回归（含临时目录焚毁集成测试），全量 127 passed |
| 2026-11-05 | v1.1 | 新增 Contract Ontology Bridge 运维：`ontology register/submit/approve/reject/status/proposals` 子命令 + 装配脚本 + 关键语义（CWA 登记前置 / validated≠committed / 越权拒绝 / 幂等 / Saga 补偿） |
| 2026-11-06 | v1.2 | 新增 §4b OA 审批流每日对账（P4.4）：`scripts/reconcile_oa.py` 手动/调度用法、数据链、四态与降级语义、cron 调度参数（绝对路径 python3.14，每日 09:30 Asia/Shanghai） |
