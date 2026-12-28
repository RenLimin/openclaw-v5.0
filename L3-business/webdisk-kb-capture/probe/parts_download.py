#!/usr/bin/env python3
# 用法: parts_download.py <批次idx>  -> 空票batch_down取URL, Range分块下载, 拼接为 <idx>_parts.tar
import json,os,time,urllib.request,shutil,sys,re
import websocket
IDX=int(sys.argv[1])
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
g=json.load(open(os.path.join(ROOT,'probe/heavy_large_batches.json')))['small_batches'][IDX]
fid=g['targets'][0]
ts=json.load(urllib.request.urlopen('http://127.0.0.1:18800/json',timeout=10))
t=[x for x in ts if x.get('type')=='page' and ('drive' in x['url'] or 'weixin' in x['url'])][0]
ws=websocket.create_connection(t['webSocketDebuggerUrl'],suppress_origin=True,max_size=None)
mid=[0]
def cmd(m,p=None,tt=60):
    mid[0]+=1; ws.send(json.dumps({'id':mid[0],'method':m,'params':p or {}})); ws.settimeout(tt)
    while True:
        r=json.loads(ws.recv())
        if r.get('id')==mid[0]: return r
cmd('Runtime.enable'); cmd('Network.enable')
js='''(async function(){
  const sid=(document.cookie.match(/wedrive_sid=([^;]+)/)||[])[1];
  const url='https://drive.weixin.qq.com/diskfile/batch_down?sid='+encodeURIComponent(sid)+'&r='+Math.floor(Math.random()*1e20);
  const resp=await fetch(url,{method:'POST',credentials:'include',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'func=1&file_ids='+encodeURIComponent('%s')+'&captcha_randstr=&captcha_ticket='});
  const j=await resp.json(); return JSON.stringify({ret:j.head&&j.head.ret,url:j.body&&j.body.url});
})()'''%fid
v=json.loads(cmd('Runtime.evaluate',{'returnByValue':True,'awaitPromise':True,'expression':js})['result']['result']['value'])
assert v['ret']==0 and v['url'], f"batch_down失败 {v}"
URL=v['url']
cks=cmd('Network.getAllCookies')['result']['cookies']
keep={'wedrive_sid','wedrive_sids','wedrive_skey','wedrive_ticket','wedrive_uin','wwo_token','wwrtx.c_gdpr','lang'}
CK='; '.join(f"{c['name']}={c['value']}" for c in cks if 'weixin.qq.com' in c['domain'] and c['name'] in keep)
ws.close()
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36'
def req(rng):
    return urllib.request.Request(URL,headers={'Cookie':CK,'Referer':'https://drive.weixin.qq.com/','User-Agent':UA,'Range':rng})
# 探总大小
with urllib.request.urlopen(req('bytes=0-0'),timeout=60) as r:
    cr=r.headers.get('Content-Range',''); disp=r.headers.get('Content-Disposition','')
    r.read()
TOTAL=int(cr.split('/')[1])
print(f"[L{IDX}] fid={fid} total={TOTAL} disp={disp[:60]}",flush=True)
CHUNK=96*1024*1024
DIR=f'/tmp/openclaw/downloads/p{IDX}parts'
os.makedirs(DIR,exist_ok=True)
for f in os.listdir(DIR):
    if f.startswith('part_'): os.remove(os.path.join(DIR,f))
def fetch(s,e,path,tries=6):
    want=e-s+1
    for k in range(1,tries+1):
        try:
            with urllib.request.urlopen(req(f'bytes={s}-{e}'),timeout=300) as r, open(path,'wb') as o:
                shutil.copyfileobj(r,o,1024*1024)
            got=os.path.getsize(path)
            print(f"  {s}-{e} want={want} got={got} http={r.status} try={k}",flush=True)
            if got==want: return True
        except Exception as ex:
            print(f"  {s}-{e} ERR {type(ex).__name__} {str(ex)[:70]} try={k}",flush=True)
        time.sleep(2)
    return False
i=0;s=0
while s<TOTAL:
    e=min(s+CHUNK,TOTAL)-1
    if not fetch(s,e,os.path.join(DIR,f'part_{i:02d}')):
        print("PARTFAIL");sys.exit(1)
    s=e+1;i+=1
OUT=f'/tmp/openclaw/downloads/p{IDX}_parts.tar'
with open(OUT,'wb') as w:
    for j in range(i):
        with open(os.path.join(DIR,f'part_{j:02d}'),'rb') as rp:
            shutil.copyfileobj(rp,w,1024*1024)
print(f"DONE parts={i} size={os.path.getsize(OUT)} -> {OUT}",flush=True)
