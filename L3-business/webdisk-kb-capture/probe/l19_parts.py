#!/usr/bin/env python3
import json,os,time,urllib.request,shutil
URL=json.load(open('probe/l19_url.json'))['url']
CK=open('probe/cookies_min.txt').read().strip()
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36'
TOTAL=536167424; CHUNK=96*1024*1024
DIR='/tmp/openclaw/downloads/l19parts'; os.makedirs(DIR,exist_ok=True)
for f in os.listdir(DIR):
    if f.startswith('part_'): os.remove(os.path.join(DIR,f))
def fetch(start,end,path,tries=6):
    want=end-start+1
    for t in range(1,tries+1):
        try:
            req=urllib.request.Request(URL,headers={'Cookie':CK,'Referer':'https://drive.weixin.qq.com/','User-Agent':UA,'Range':f'bytes={start}-{end}'})
            with urllib.request.urlopen(req,timeout=120) as r, open(path,'wb') as out:
                shutil.copyfileobj(r,out,1024*1024)
            got=os.path.getsize(path)
            print(f"[{time.strftime('%H:%M:%S')}] {start}-{end} want={want} got={got} http={r.status} try={t}",flush=True)
            if got==want: return True
        except Exception as e:
            print(f"[{time.strftime('%H:%M:%S')}] {start}-{end} ERR {type(e).__name__} {str(e)[:80]} try={t}",flush=True)
        time.sleep(2)
    return False
i=0; start=0
while start<TOTAL:
    end=min(start+CHUNK,TOTAL)-1
    pf=os.path.join(DIR,f'part_{i:02d}')
    if not fetch(start,end,pf):
        print(f"PART{i} FAILED"); raise SystemExit(1)
    start=end+1; i+=1
print(f"ALL_PARTS_DONE n={i}")
