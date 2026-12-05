# DESIGN — 个人知识库实例更名 fde-exam→ai-fde 并新增 ai-ontology domain（v1.0）

> Jerry 🦞 · 2026-12-05 · owner：Limin Ren 拍板（方案①同实例多 domain + `ai-` 前缀命名）
> 关联：DESIGN-personal-kb-service-v1.0.md（常驻接线）、HOTFIX-ingest-update-semantics（同路径更新语义）

## 1. 背景与概念澄清
- owner 所指 Oncology = **AI 本体论（Ontology）方法论**，非肿瘤医学。
- 本机本体论资产成簇存在于主仓 `docs/research/`（4 份连贯文档），此前不在任何知识库（3 实例 ontology 命中均为 0）。
- FDE 应试库讲的 Ontology 是考点版，research 簇是方法论深度版——同源不同用途，owner 判定为「重复知识」，需结构化纳管。

## 2. owner 决策
1. FDE 新增外部资料（微信《Agent+Ontology+Harness+FDE》六层架构文）**并入现有 domain**，避免 domain 碎片化。
2. Palantir/Ontology 4 份走**方案①：同一常驻实例内新建独立 `ai-ontology` domain**（不另起服务/端口）。
3. 物理实例按 `ai-` 前缀规则更名 `fde-exam → ai-fde`。

## 3. 关键架构事实（决定方案）
- ai-kb：**一个常驻 serve 进程加载一个 DB，一个 DB 内含多个 domain**；serve 启动时快照 domain 列表，新增 domain 需重启才可见。
- 物理实例（目录/DB 文件名）与 domain code（检索路由）是两层：更名只动物理层，**domain code `fde-exam` 保持不变**，故已有 URL 路由 `/instances/fde-exam/*` 与全部数据零改动。
- 方案①收益：体系分离（应试 vs 方法论，检索不串味）但同库；零新增常驻服务/端口；schema 上同 DB 跨 domain 可做联邦检索。方案②（独立库）会带来第二套 launchd/端口/健康登记且跨库不互通，否决。

## 4. 落地步骤
1. 在线 ingest 微信文进 `fde-exam` domain（doc_id=4，+20 chunks）。
2. `get_or_create_domain(code='ai-ontology')` → domain_id=2；拷 4 份 research md 入实例 docs 并 ingest（doc 5–8，共 +65 chunks）。
3. `launchctl bootout` 停服（非 kill），确认 8011 释放后物理更名：目录 `instances/fde-exam→ai-fde`、DB `fde-exam.db→ai-fde.db`。
4. 同步配置：`configs/personal-kb.yaml` DB 路径、实例 `config.json` db_path、`serve_personal_kb.sh` 注释、实例 README。
5. 调度三处同步：安装版 + scheduler-guard 模板 plist 描述、`manifest.yaml` note（label 与 plist 路径不变）。
6. 健康注册表 `services.json`：服务改名 (ai-fde)；L1 期望改断言 `"ai-ontology"` 已加载；新增 L2 `l2_ontology_stats`；保留 fde-exam L2。
7. bootstrap+kickstart 重启，验证 2 instances、检索、隔离、自愈、回归。

## 5. 边界
- 个人学习材料，仅绑 127.0.0.1:8011，不暴露局域网/外传商用；`instances/`、*.db 被 gitignore，不入库。
- research 源文件在主仓已跟踪，本次仅复制入实例，不改源。
