#!/bin/bash
set -uo pipefail
cd /Users/bangcle/.openclaw/workspace/L3-business/webdisk-kb-capture
START=${1:-0}; END=${2:-12}
for i in $(seq $START $END); do
  echo "======== L$i ========"
  /opt/homebrew/bin/python3 probe/dl_batch.py probe/heavy_large_batches.json $i
  rc=$?
  if [ $rc -ne 0 ]; then echo "STOP L$i rc=$rc"; exit $rc; fi
  sleep 2
  TAR=$(ls -t /tmp/openclaw/downloads/*.tar | head -1)
  /opt/homebrew/bin/python3 probe/archive_batch.py "$TAR" probe/heavy_large_batches.json $i probe/large${i}_archived.json large${i} || { echo "ARCHIVE FAIL L$i"; exit 9; }
  /opt/homebrew/bin/python3 probe/advance.py probe/large${i}_archived.json | tail -1
  sleep 5
done
echo "ALL DONE L$START-L$END"
