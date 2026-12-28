#!/bin/bash
set -uo pipefail
cd /Users/bangcle/.openclaw/workspace/L3-business/webdisk-kb-capture
PY=/opt/homebrew/bin/python3
rm -f probe/FINISH_L21.flag probe/FINISH_L21.fail
sleep 2400   # 首轮冷却40分钟
for round in 1 2 3 4 5 6; do
  echo "[$(date '+%H:%M:%S')] L21 尝试 round=$round"
  $PY probe/parts_download.py 21 > probe/p21.log 2>&1
  rc=$?
  if [ $rc -eq 0 ]; then
    TAR=/tmp/openclaw/downloads/p21_parts.tar
    $PY probe/archive_batch.py "$TAR" probe/heavy_large_batches.json 21 probe/large21_archived.json >> probe/p21.log 2>&1
    ARC=$?
    if [ $ARC -eq 0 ]; then
      $PY probe/advance.py probe/large21_archived.json large21 >> probe/p21.log 2>&1
      echo "[$(date '+%H:%M:%S')] L21 DONE 947/947" | tee probe/FINISH_L21.flag
      exit 0
    else
      echo "归档失败" | tee probe/FINISH_L21.fail; exit 2
    fi
  fi
  echo "[$(date '+%H:%M:%S')] 未就绪 rc=$rc, 冷却1500s"; tail -1 probe/p21.log
  sleep 1500
done
echo "超过最大轮数仍未取到" | tee probe/FINISH_L21.fail
