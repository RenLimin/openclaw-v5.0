#!/bin/bash
# 个人 AI 知识库常驻服务（ai-fde 实例：fde-exam + ai-ontology 等同库多 domain 自动加载）
# 由 LaunchAgent ai.openclaw.personal-kb 管理（KeepAlive 常驻）。
# 铁律：绝对路径兜底，不依赖 PATH；-m cli.main 须在组件根运行；绝不 source zshrc。
set -euo pipefail

KB_ROOT="/Users/bangcle/.openclaw/workspace/L2-infra/components/ai-knowledge-base"
PY="$KB_ROOT/.venv/bin/python"
CONFIG="$KB_ROOT/configs/personal-kb.yaml"
HOST="127.0.0.1"
PORT="8011"

cd "$KB_ROOT"
exec "$PY" -m cli.main serve --host "$HOST" --port "$PORT" --config "$CONFIG"
