# VERIFICATION — PDF pypdf fallback + serve /reload（v1.0）

> 2026-12-05 · 实测证据（真实 HTTP + 真实 PDF + 全量回归）

## 1. PDF 解析（pypdf fallback）
- `PdfParser.is_available()` 在组件 venv（无 pdfplumber、有 pypdf 7.2.0）返回 True；`parse()` 走 pypdf 逐页提取，输出格式与 pdfplumber 一致（`--- Page N ---` + title 首页首行）。
- **真实 PDF 入库（quality 全 1.0）**：
  | 文档 | doc_id | chunks |
  |---|---|---|
  | 前线部署工程师（FDE）v1.0.26.pdf（范冰 142 页开源书） | 10 | 187 |
  | 课程资料_Hermes_Agent_从零上手实战讲义_345298.pdf | 11 | 19 |
  | 前沿部署工程师（FDE）—项目介绍.pdf | 12 | 7 |
  | LangChain实战_RAG开发基础.pdf | 13 | 5 |
  | RAG高级开发.pdf（图文型，仅标题可提取） | 14 | 1 |
  | 笔记.md | 15 | 1 |
- 图文型 PDF 文本少是内容特性（实测 3 页每页仅标题），pypdf 正常提取标题，非解析缺陷。

## 2. /reload 热更新（核心验证）
- `POST /api/v1/admin/reload` 返回 `{"status":"ok","instances":["ai-ontology","fde-exam"]}`；连续两次调用结果一致（幂等）。
- **关键场景**：CLI ingest 3 个 PDF 后，进程 PID 3322 **未重启**，仅调 `/reload` → 检索即刻命中范冰书（c156）、Hermes 讲义（c15）等新内容。**bootout/bootstrap 不再需要**。
- `/health` 在 reload 前后均 healthy；`instances_loaded=2` 不变。
- stats 端点本就实时读 DB（reload 前已显示 8 docs）；reload 刷新的是检索 service 对象（HybridSearch/embedding 引用），验证通过检索命中证实。

## 3. 回归
- 全量 pytest **200 passed**（原 196 + 新增 4：parser 可用性、真实书解析、reload 刷新、幂等）。
- 既有 serve/query/health/ingest 行为不变；8000 bdms 未碰（PID 1296 持续监听）。

## 4. 安全
- LangChain zip 内 3 个 `.env` 含疑似密钥（105B）——**未入库、未打印值、未复制**，仅隔离提取讲义 PDF+笔记；其余代码/notebook/数据素材未入库。
- reload 端点无鉴权，但服务仅绑 127.0.0.1（本地可信），与 /health 同级；已在 DESIGN 标注边界。

## 5. 结论
通过。PDF 能力缺口修复（零新依赖）；喂料后热更新链路打通（`/reload`，免重启）；FDE 知识库从 5 文档扩至 **11 文档 / 335 chunks**（ai-ontology 4/65 不变，合计 400 chunks）。
