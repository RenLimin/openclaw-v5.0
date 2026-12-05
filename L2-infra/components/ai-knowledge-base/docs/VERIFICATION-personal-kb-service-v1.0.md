# VERIFICATION — 个人 AI 知识库常驻服务（fde-exam）v1.0

- 日期：2026-12-05
- 组件：L2-infra/components/ai-knowledge-base
- 设计：docs/DESIGN-personal-kb-service-v1.0.md
- 决策：owner 选方案 A（完整 launchd 接线），定位长期 AI 利用率常驻知识服务。

## 交付物

| 类别 | 路径 |
|---|---|
| 启动脚本 | `scripts/serve_personal_kb.sh`（绝对路径 .venv python，cwd=组件根） |
| 服务配置 | `configs/personal-kb.yaml`（db.path→fde-exam.db，127.0.0.1:8011） |
| LaunchAgent 模板 | `scheduler-guard/LaunchAgent/ai.openclaw.personal-kb.plist` |
| 实际安装 | `~/Library/LaunchAgents/ai.openclaw.personal-kb.plist`（与模板 diff 一致，机器侧不入库） |
| manifest | scheduler-guard/manifest.yaml（+1 entry，共 22） |
| registry | capability-registry/registry.yaml（ai-knowledge-base 补 scheduling:scheduled + label） |
| 健康注册 | system-health-check/config/services.json（+personal-kb，共 5） |

## 验收证据（真实 launchd + 真实 HTTP，非仅读配置）

### AC1 真实拉起
`launchctl bootstrap gui/501 <plist>` + `kickstart -k` 成功；
`launchctl print gui/501/ai.openclaw.personal-kb` → `state = running`，PID 存在；
服务 2 秒内就绪。

### AC2 /health
`GET http://127.0.0.1:8011/health` →
`{"status":"healthy","version":"1.0.0","instances_loaded":1,"instances":["fde-exam"]}`

### AC3 真实混合检索（强制来源）
`POST /api/v1/instances/fde-exam/query`（question=RAG 检索增强生成的原理，top_k=3）
→ confidence=medium，sources 命中 FDE面试题30问.md chunk 1、模拟考试题库 chunk 23，
均带 file_name/chunk_index 强制来源。

### AC4 KeepAlive 自愈 + kickstart
强杀监听 PID 后 **2s** 内 KeepAlive 重拉（新 PID，health 200）；
`launchctl kickstart -k gui/501/ai.openclaw.personal-kb` 确定性重启后 healthy。

### AC5 scheduler-guard audit
`python3 audit.py` EXIT=0；serve_personal_kb.sh「声明 scheduled | 实际 scheduled」，
无 intent_not_wired、无 unregistered_schedule（manifest+plist 真实加载三齐）。
scheduler-guard tests **21 passed**。

### AC6 system-health-check
personal-kb L1 `/health`（含 "fde-exam"）+ L2 `/stats` 均 ✅；
总览 4 healthy / 0 failed / 1 standby（standby 为 llama.cpp embedding 设计行为）；
skill tests **10 passed**。

### AC7 bdms 隔离
8000 端口 bdms 独立服务全程未受影响（我未触碰其进程）；personal-kb 独占 8011。

### AC8 RunAtLoad
plist `RunAtLoad=true` + 已 bootstrap 进 gui/501（开机/登录由 launchd 自动起）。
未真实重启整机（代价过大），以 plist 语义 + launchctl 已加载态验证；
KeepAlive 自愈（AC4）已实证进程级拉起。

## 回归
- config（capability-registry 等）相关测试 **53 passed**；
- plutil -lint plist OK；yaml/json 均校验合法。

## 后续追加知识（owner 目标：提升整体 AI 利用率）
- 新 FDE/AI 材料 ingest 进同一 fde-exam.db（domain 可按主题新增），
  serve 加载该 DB 全部 domain，无需改接线；
- 更新文件已具备幂等更新语义（见 ingest-update-semantics hotfix）；
- 服务常驻，agent 可随时经 http://127.0.0.1:8011 检索。
