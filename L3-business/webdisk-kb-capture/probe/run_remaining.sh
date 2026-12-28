#!/bin/bash
set -uo pipefail
cd /Users/bangcle/.openclaw/workspace/L3-business/webdisk-kb-capture
PY=/opt/homebrew/bin/python3
for i in 11 12 13 14 15 16 17 18 19 20 21; do
  echo "===== $(date +%H:%M:%S) L$i 开始 ====="
  $PY probe/dl_batch.py probe/heavy_large_batches.json $i > probe/last_dl.log 2>&1
  rc=$?
  echo "L$i rc=$rc"
  if [ $rc -eq 2 ]; then echo "[$(date +%H:%M:%S)] 风控拦截, 停在 L$i"; break; fi
  if [ $rc -ne 0 ]; then echo "L$i 异常 rc=$rc, 停"; tail -5 probe/last_dl.log; break; fi
  TAR=$($PY -c "import sys,glob,os;ts=glob.glob('/tmp/openclaw/downloads/*.tar');print(max(ts,key=os.path.getmtime))")
  echo "L$i tar=$TAR"
  $PY probe/archive_batch.py "$TAR" probe/heavy_large_batches.json $i probe/large${i}_archived.json 2>&1 | tail -3
  ARC=$?
  if [ $ARC -ne 0 ]; then echo "L$i 归档校验失败, 停"; break; fi
  $PY probe/advance.py probe/large${i}_archived.json large$i 2>&1 | tail -2
  echo "----- L$i 完成, 冷却30s -----"; sleep 30
done
echo "===== $(date +%H:%M:%S) 循环结束 ====="
