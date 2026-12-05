# DESIGN — 个人 AI 知识库常驻服务（fde-exam）v1.0

- 日期：2026-12-05
- 组件：L2-infra/components/ai-knowledge-base
- 决策：owner 选方案 A（完整 launchd 接线）；定位＝长期 AI 利用率的常驻知识服务，
  fde-exam 是首个 domain，后续会持续追加 FDE/AI 知识。

## 背景 / 问题

FDE 阶段 3 的 fde-exam 实例（3 文档/86 chunks）只能用临时起停的服务验证，
验证完即停。按 owner「定时任务接线红线」：**建了没可持续触发机制＝哑资产**。
现状三个缺口：无 launchd、无健康注册表条目、无确定性启动入口。

## 业界与本机最佳实践（复用，不重复造）

- 常驻服务范式：`ai.openclaw.model-scheduling.plist`（RunAtLoad + KeepAlive
  常驻 + ExitTimeOut/ThrottleInterval + 绝对路径 + 显式 PATH/HOME）。
- HTTP 服务健康范式：services.json 的 `bdms-web`（L1 health 端点 + L2 业务
  端点；fix 用 `launchctl kickstart -k gui/<uid>/<label>`，明确禁止
  pkill+nohup 孤儿拉法）。
- 调度对账：scheduler-guard 三处同步（实际 plist + 模板库 + manifest.yaml）+
  registry `scheduling: scheduled` 意图 → audit `intent_not_wired` 门禁。
- ai-kb `run_server` 加载**单个 DB** 内全部 domain；fde-exam.db 当前只有
  fde-exam domain，追加知识 ingest 进同 DB 即自动加载，无需改架构。
- embedding 模型懒加载（查询时才载入），常驻进程本体仅 uvicorn+sqlite，
  常驻内存成本低。

## 方案（采纳：常驻 always-on）

1. `scripts/serve_personal_kb.sh`：确定性启动脚本，绝对路径
   `.venv/bin/python -m cli.main serve`，cwd=组件根（-m 依赖），
   host 127.0.0.1、端口 **8011**（避开 8000 bdms），config 默认
   `configs/personal-kb.yaml`（db.path 指向 fde-exam.db）。
2. `configs/personal-kb.yaml`：入库的服务配置（仅路径，无密钥）。
3. LaunchAgent `ai.openclaw.personal-kb.plist`（KeepAlive 常驻、RunAtLoad、
   日志入组件 logs/、显式 HOME/PATH，绝不 source zshrc）。三处同步：
   - 模板库：scheduler-guard/LaunchAgent/
   - 实际：~/Library/LaunchAgents/
   - manifest.yaml 登记 status: scheduled。
4. registry.yaml：ai-knowledge-base 补 `scheduling: scheduled` +
   `schedule_label: ai.openclaw.personal-kb`。
5. services.json：新增 personal-kb（always_on；不写 lifecycle 即默认
   always_on），L1 `/health`、L2 `/stats`（expect fde-exam），
   fix＝`launchctl kickstart -k gui/501/ai.openclaw.personal-kb`。

### 取舍
- **常驻而非 on_demand**：owner 要随时可查、长期利用率；进程本体轻。
  与 llama.cpp embedding（模型 328MB 重，故空闲即停）不同。
- **绑 127.0.0.1**：个人库、材料有版权，不暴露局域网。
- **单一 DB 多 domain**：后续 AI 知识按 domain 追加，自动被服务加载。

## AC

- AC1：`launchctl bootstrap + kickstart` 真实拉起，`launchctl print` 见 running、PID 存在。
- AC2：`GET http://127.0.0.1:8011/health` → 200 healthy、instances 含 fde-exam。
- AC3：`POST /api/v1/instances/fde-exam/query` 真实混合检索命中三文档之一且带强制来源。
- AC4：杀进程后 KeepAlive 自动拉起（自愈）；`launchctl kickstart -k` 可确定性重启。
- AC5：scheduler-guard audit 无 intent_not_wired（manifest+plist 真实加载三齐）。
- AC6：system-health-check 对 personal-kb 判 healthy（L1+L2 过），不报 failed/standby。
- AC7：8000 bdms 全程不受影响（独立端口，不碰 PID 1109）。
- AC8：重启后 RunAtLoad 自动起（配置层面验证 plist 语义）。

## 涉及文件（入库）

- 新增 `scripts/serve_personal_kb.sh`、`configs/personal-kb.yaml`
- scheduler-guard：`LaunchAgent/ai.openclaw.personal-kb.plist`、`manifest.yaml`
- config：`capability-registry/registry.yaml`
- system-health-check：`config/services.json`
- 实际安装 `~/Library/LaunchAgents/ai.openclaw.personal-kb.plist`（机器侧，不入库）
- 本 DESIGN + VERIFICATION-personal-kb-service-v1.0.md
