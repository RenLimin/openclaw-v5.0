#!/bin/bash
# product-kb 数据库备份轮转 — 保留最近 N 份 + 结构快照（pre-anchor 型）
# 用法: scripts/rotate_backups.sh [--keep N]
# 默认: 保留最近 2 份普通 bak + 全部 pre-anchor 型结构快照（结构快照低频、不轮转）
# 2026-12-13 建：防 174MB 备份堆积重演（曾 4 份 bak 250MB+）
# 兼容 macOS bash 3.2：不用 mapfile/readarray
set -euo pipefail

DATA_DIR="$(cd "$(dirname "$0")/.." && pwd)/data"
KEEP=2
if [ "${1:-}" = "--keep" ] && [ -n "${2:-}" ]; then
  KEEP="$2"
fi

cd "$DATA_DIR"
# 普通 bak（product_kb.db.bak-YYYYMMDD*，排除 pre-anchor 结构快照）
BAKS="$(ls -t product_kb.db.bak-* 2>/dev/null | grep -v 'pre-anchor' || true)"
COUNT=0
for f in $BAKS; do
  COUNT=$((COUNT + 1))
done

i=0
for f in $BAKS; do
  i=$((i + 1))
  if [ "$i" -gt "$KEEP" ]; then
    echo "轮转删除: $f ($(du -h "$f" | cut -f1))"
    rm -f "$f"
  fi
done

if [ "$COUNT" -le "$KEEP" ]; then
  echo "无需轮转: $COUNT 份 ≤ 保留 $KEEP 份"
fi
echo "当前保留:"
ls -lh product_kb.db* 2>/dev/null | awk '{print "  "$5" "$9}'
