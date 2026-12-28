#!/bin/bash
set -uo pipefail
cd /Users/bangcle/.openclaw/workspace/L3-business/webdisk-kb-capture
URL=$( /opt/homebrew/bin/python3 -c "import json;print(json.load(open('probe/l19_url.json'))['url'])")
CK=$(cat probe/cookies_min.txt)
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/159.0.0.0 Safari/537.36"
TOTAL=536167424; CHUNK=100663296   # 96MiB
DIR=/tmp/openclaw/downloads/l19parts; mkdir -p "$DIR"; rm -f "$DIR"/part_*
i=0; start=0
while [ "$start" -lt "$TOTAL" ]; do
  end=$((start+CHUNK-1)); [ "$end" -ge "$TOTAL" ] && end=$((TOTAL-1))
  want=$((end-start+1)); pf=$(printf "$DIR/part_%02d" "$i")
  for attempt in 1 2 3 4 5; do
    code=$(curl -sS -L -r "$start-$end" --max-time 600 \
      -H "Cookie: $CK" -H "Referer: https://drive.weixin.qq.com/" -H "User-Agent: $UA \
      -o "$pf" -w '%{http_code}' "$URL" 2>>"$DIR/err.log")
    got=$(stat -f '%z' "$pf" 2>/dev/null || echo 0)
    echo "[$(date +%H:%M:%S)] part$i $start-$end want=$want got=$got http=$code try=$attempt"
    [ "$got" -eq "$want" ] && break
    echo "  尺寸不符, 重试"; sleep 2
  done
  if [ "$got" != "$want" ]; then echo "PART$i FAILED"; exit 1; fi
  start=$((end+1)); i=$((i+1))
done
echo "ALL_PARTS_DONE n=$i"
