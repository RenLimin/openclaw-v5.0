# VERIFICATION — ai-fde 更名 + ai-ontology domain（v1.0）

> 2026-12-05 · 实测证据（真实 HTTP 走常驻服务 + launchctl，非单测假设）

## 1. 数据完整性（更名前后）
- 更名后 DB：2 domain，`fde-exam` domain_id=1 / 4 docs / **106 chunks**；`ai-ontology` domain_id=2 / 4 docs / **65 chunks**；总 **171 chunks**（=106+65）无损。
- ai-ontology 入档：ANALYSIS-ontology-methodology(9)、RESEARCH-palantir-oncology-v1.1(21)、RESEARCH-palantir-agent-application-v1.2(26)、PROPOSAL-palantir-p4-oa-writeback(9)，quality_score 全 1.0、issues 空。
- fde-exam 新增微信文 doc_id=4 / 20 chunks（4 docs / 106 chunks）。

## 2. 服务真实加载（HTTP）
- launchd `ai.openclaw.personal-kb` state=running（重启后 PID 88078）。
- `GET /health` → `instances_loaded=2, instances=["ai-ontology","fde-exam"]`。
- `GET /api/v1/instances/fde-exam/stats` → 200，4 docs/106 chunks。
- `GET /api/v1/instances/ai-ontology/stats` → 200，4 docs/65 chunks。

## 3. 检索质量 + domain 隔离（真实混合检索）
- ai-ontology 查「CWA 封闭世界 vs OWA」→ 仅命中 agent-application / palantir-oncology（方法论）。
- fde-exam 查「需求翻译 三类流程图 WSJF」→ 仅命中面试题30问/认证知识库/模拟题库（考点），**无本体论文档串入**。
- 跨概念「Ontology」在两 domain 各自正确召回；微信文查 Harness 与 FDE 三文档融合命中。

## 4. 常驻可靠性
- 强杀监听 PID 88078 → KeepAlive 3s 内自拉新 PID 88390，端口恢复。
- 三探针：L1 `/health`=200 且含 ai-ontology；L2 fde-exam=200；L2 ai-ontology=200。

## 5. 回归 / 对账
- scheduler-guard `pytest` **21 passed**；`audit.py` EXIT=0（serve_personal_kb.sh scheduled 声明=实际，plist 在册）。
- system-health-check **10 passed**；services.json / plist / manifest / yaml 均合法（plutil/json/yaml）。
- 安装版与模板 plist 两副本 diff 一致。

## 6. 结论
通过。实例更名零数据丢失、零路由破坏（domain code 不变）；ai-ontology 独立成 domain 且检索隔离；常驻服务两 domain 自动加载、自愈、健康监控齐备。
