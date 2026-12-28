#!/bin/bash
set -uo pipefail
cd /Users/bangcle/.openclaw/workspace/L3-business/webdisk-kb-capture
PY=/opt/homebrew/bin/python3
while [ "$(date +%Y-%m-%d)" = "2026-12-27" ]; do sleep 120; done
sleep 60
rm -f probe/FINISH_L21.flag probe/FINISH_L21.fail
for round in 1 2 3 4; do
  echo "[$(date '+%m-%d %H:%M:%S')] L21 尝试 round=$round"
  $PY probe/parts_download.py 21 > probe/p21.log 2>&1; rc=$?
  if [ $rc -eq 0 ]; then
    if $PY probe/archive_batch.py /tmp/openclaw/downloads/p21_parts.tar probe/heavy_large_batches.json 21 probe/large21_archived.json >> probe/p21.log 2>&1; then
      $PY probe/advance.py probe/large21_archived.json large21 >> probe/p21.log 2>&1
      echo "L21 DONE 947/947" | tee probe/FINISH_L21.flag; exit 0
    else
      echo "归档失败" | tee probe/FINISH_L21.fail; exit 2
    fi
  fi
  echo "未就绪 rc=$rc"; sleep 900
done
echo "次日4轮仍未取到" | tee probe/FINISH_L21.fail
