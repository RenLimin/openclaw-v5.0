# 升级前后基线差异 (baseline diff)

- pre 采集时间: 2026-12-03T22:26:06.169000+08:00
- post 采集时间: 2026-12-03T22:26:10.136568+08:00

## 运行时
- **Node 版本**: `v26.7.0` → `v26.14.0`
- **OpenClaw CLI**: `OpenClaw 2026.9.8 (fc23bc8)` → `OpenClaw 2026.12.1 (6a27c35)`

## 插件
- enabled 总数: 88 → 88
- 变更: ['openclaw-weixin: 2.4.9/True → 2.4.10/True', 'wecom-openclaw-plugin: 2026.9.15/True → 2026.10.30/True']
- 新增: 无
- 移除: 无

## Agents
- agents: ['main', 'wecom-default-dm-1313'] → ['main', 'wecom-default-dm-1313']

## Cron
- 新增: 无
- 移除: 无

## LaunchAgent
- 任务数: 23 → 23
- post 异常退出码任务: ['ai.openclaw.bdms-accept-8100', 'ai.openclaw.daily-summary']
- 新增任务: 无
- 消失任务: 无

## 服务端口探活 (post)
- 18789: HTTP 200
- 3000: HTTP 404
- 8000: HTTP 200
- 8100: HTTP 200
- 8800: HTTP 200

## 配置结构
- 顶层 key 新增: 无
- 顶层 key 移除: 无
- bindings 变化: 有 ⚠️

## 工作区资产计数
- 各层资产计数无变化
