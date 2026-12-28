#!/bin/bash
cd /Users/bangcle/.openclaw/workspace/L3-business/webdisk-kb-capture
for i in $(seq 1 280); do
  sleep 6
  if grep -q "循环结束" probe/run_remaining.log 2>/dev/null; then echo "DONE"; break; fi
  if grep -q "风控拦截" probe/run_remaining.log 2>/dev/null; then echo "RISK"; break; fi
done
date '+%H:%M:%S'
grep -E "已取得|循环结束|风控|异常|失败" probe/run_remaining.log | tail -8
