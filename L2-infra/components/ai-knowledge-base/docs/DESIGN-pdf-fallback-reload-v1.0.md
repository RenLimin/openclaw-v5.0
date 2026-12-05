# DESIGN — PDF 解析 pypdf fallback + serve /reload 端点（v1.0）

> Jerry 🦞 · 2026-12-05 · owner 触发：FDE 知识库需纳入 3 个 PDF 讲义/书 + 规避喂料后 bootout/bootstrap
> 关联：DESIGN-personal-kb-service-v1.0.md、DESIGN-ai-fde-rename-ontology-domain-v1.0.md

## 1. 背景与问题
1. **PDF 解析空转**：`PdfParser` 依赖 `pdfplumber`，但组件 venv（python3.14, uv 管理）未安装 → `is_available()=False` → 所有 PDF ingest 得到空内容（quality 0.0）。实测 3 个目标 PDF 均为文本型，pypdf 7.2.0 已在 venv 可提取良好。
2. **喂料后检索不刷新**：`serve` 在启动时快照 domain 注册表；CLI 跨进程 ingest 后，新增 domain/文档要 `bootout+bootstrap` 才可见（kickstart 不彻底）。实测踩坑。
3. **owner 期望**：PDF 课程包应纳入知识库（本轮范围）；喂料后不应手动重启服务。

## 2. 业界最佳实践（调研结论）
- **PDF 解析库选型**：pdfplumber 是文本+坐标首选（官方文档明确其精确布局提取）；pypdf 是轻量、无重依赖的通用后备（PyPI 官方：纯 Python、无第三方依赖）。成熟项目普遍**主库优先 + 轻量后备**的降级策略（如 pdfminer/pypdf 双引擎）。
- **服务热加载**：FastAPI/uvicorn 生态的标准做法是**运行时重载资源注册表**（而非重启进程）：新资源通过管理端点注册/刷新；重载仅重建服务对象、不重绑端口，避免重启丢失连接与状态。launchd KeepAlive 是进程级兜底，不应作为常规热更新手段。
- 本组件 `HybridSearch` 每次查询实时查 SQLite（无内存索引缓存），故**重载 domain 注册表即足以让新数据立即可查**——不需要重启。

## 3. 方案（最小改动）
### 3.1 PdfParser：pdfplumber 优先 + pypdf fallback
- 保持 `pdfplumber` 为 preferred（布局/坐标更准）；`is_available()` 改为「pdfplumber 或 pypdf 任一可用」。
- `parse()`：pdfplumber 可用走原逻辑；否则用 pypdf 逐页 `extract_text()`，输出格式对齐（`--- Page N ---` 前缀、title 取首页首行）。
- 依赖声明表新增 `pypdf` 条目（可用性探测）。
- 效果：当前 venv 无需新依赖即可解析文本型 PDF；扫描件仍需 OCR（现有 ocr.py，不在本次范围）。

### 3.2 serve 新增 `POST /api/v1/admin/reload`
- 语义：重载全部 domain（重跑 `_load_instances`），**不重建 app、不重绑端口**；幂等、无状态。
- 实现：清空 `_service_registry`（旧 service 逐个 `close()` 释放 SQLite 连接）→ 重载 DB 中全部 domain → 返回新注册表。
- 同步清空 `_ont_registry`（本体 ProposalService 缓存，一并重建）。
- 安全：仅绑 127.0.0.1 的本地服务；端点不带鉴权（与现有 `/health` 同级，本地可信）；文档中标注仅限本机。

## 4. 验收标准（先定义"做成"）
1. `PdfParser.is_available()` 在**当前 venv**（无 pdfplumber、有 pypdf）返回 True。
2. 用 pypdf fallback 解析真实 PDF（范冰 FDE 书 142 页）成功，提取文本非空、含标题，quality ≥ 0.5。
3. `POST /reload` 返回 200 且 `instances` 含全部 domain；**新增文档后调用 reload 即可检索到，无需重启**（真实 HTTP 验证）。
4. `/reload` 幂等：连续调用两次结果一致，服务仍 healthy。
5. 回归：全量 pytest 通过；既有 serve/query/health 行为不变。

## 5. 边界
- 不引入第三方依赖（用 venv 已有 pypdf）；不改 schema、不改检索逻辑、不动 8000 bdms。
- reload 只影响本服务进程；多进程场景不在本次范围（单 launchd 实例）。
- PDF 中扫描件/图片版走 OCR 另行评估，本次只做文本型。
