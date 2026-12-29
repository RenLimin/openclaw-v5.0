#!/bin/bash
# ensure_embedding.sh — 为 oa_sync build-index 按需供给 embedding 端点（on_demand）
#
# 设计：DESIGN-CHANGE-embedding-on-demand-v1.0（2026-12-29，owner 拍板 A1 本地/A2 用后即停）
#  1) 探测 8123 是否已有 llama-server 就绪 → 有则直接复用
#  2) 无则按需拉起（绝对路径二进制 + embeddinggemma GGUF），健康门等 60s
#  3) 超时/失败 → fail-closed：输出空 embedder 变量，调用方跳过 build-index（不写哑切片）
#  4) build-index 完成后由调用方决定是否停服（本脚本提供 stop 子命令）
#
# 用法:
#   ensure_embedding.sh start   # 返回 EMBEDDER_URL（stdout），必要时拉起服务
#   ensure_embedding.sh stop    # 停掉本次拉起的 llama-server（幂等）
#   ensure_embedding.sh health  # 探测 8123 是否就绪
set -uo pipefail

# ── 绝对路径兜底（plist/launchd 环境 PATH 不可靠）─────────────────
LLAMA_SERVER_CANDIDATES=(
  "$HOME/.openclaw/tools/llama.cpp/b10534/macos-arm64/llama-server"
  "$HOME/.openclaw/tools/llama.cpp/b10534/darwin-arm64/llama-server"
  "$HOME/.openclaw/llama-cpp/b10534/darwin-arm64/llama-server"
)
MODEL_CANDIDATES=(
  "$HOME/.node-llama-cpp/models/hf_ggml-org_embeddinggemma-300m-qat-Q8_0.gguf"
  "$HOME/.node-llama-cpp/models/embeddinggemma-300m-qat-Q8_0.gguf"
)
PORT=8123
EMBEDDER_URL="http://127.0.0.1:${PORT}/v1"
LOG_FILE="$(cd "$(dirname "$0")/.." && pwd)/logs/llama-embedding.log"
PID_FILE="$(cd "$(dirname "$0")/.." && pwd)/logs/llama-embedding.pid"

pick_first_existing() {
  for p in "$@"; do
    [ -e "$p" ] && { echo "$p"; return 0; }
  done
  return 1
}

health() {
  # llama-server /health 返回 {status:"ok"}；用 curl 快速探测
  curl -sf --max-time 2 "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1
}

start() {
  # 已就绪 → 复用
  if health; then
    echo "$EMBEDDER_URL"
    return 0
  fi
  # 未就绪但曾有 pid 且仍存活（孤儿）→ 等待就绪
  local bin model
  bin="$(pick_first_existing "${LLAMA_SERVER_CANDIDATES[@]}")" || {
    echo ""; echo "[ensure_embedding] 错误: 未找到 llama-server 二进制" >&2; return 1
  }
  model="$(pick_first_existing "${MODEL_CANDIDATES[@]}")" || {
    echo ""; echo "[ensure_embedding] 错误: 未找到 embeddinggemma GGUF" >&2; return 1
  }
  echo "[ensure_embedding] 按需拉起 llama-server: $(basename "$bin") port=${PORT}" >&2
  # 后台拉起：--embedding 模式 + 仅本地 + 日志落文件
  nohup "$bin" \
    -m "$model" \
    --port "$PORT" \
    --embedding \
    --host 127.0.0.1 \
    -b 2048 \
    -ub 2048 \
    >> "$LOG_FILE" 2>&1 &
  local pid=$!
  echo "$pid" > "$PID_FILE"
  echo "[ensure_embedding] pid=$pid 等待健康…" >&2
  # 健康门：最多 60s
  local waited=0
  while ! health; do
    sleep 2
    waited=$((waited + 2))
    if [ "$waited" -ge 60 ]; then
      echo "" >&2
      echo "[ensure_embedding] 错误: 60s 内未就绪（见 ${LOG_FILE}）→ fail-closed，调用方应跳过 build-index" >&2
      return 1
    fi
  done
  echo "[ensure_embedding] 就绪 ${EMBEDDER_URL}（${waited}s）" >&2
  echo "$EMBEDDER_URL"
  return 0
}

stop() {
  if [ -f "$PID_FILE" ]; then
    local pid
    pid="$(cat "$PID_FILE")"
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null
      echo "[ensure_embedding] 已停 llama-server pid=$pid（用后即停）" >&2
    fi
    rm -f "$PID_FILE"
  fi
  # 兜底：若端口仍被本进程占用（pid 文件丢失），按端口+embedding 特征清理
  if health; then
    local by_port
    by_port="$(lsof -tiTCP:${PORT} -sTCP:LISTEN 2>/dev/null | head -1)"
    [ -n "$by_port" ] && kill "$by_port" 2>/dev/null && echo "[ensure_embedding] 兜底停 ${PORT} 监听 pid=$by_port" >&2
  fi
  return 0
}

case "${1:-start}" in
  start) start ;;
  stop) stop ;;
  health) health && echo ok || echo down ;;
  *) echo "用法: ensure_embedding.sh {start|stop|health}" >&2; return 2 ;;
esac
