import json, urllib.request, websocket, time, re
from urllib.parse import urlsplit, parse_qsl, urlencode

LOG='probe/fetch_hijack.log'
open(LOG,'w').close()
def log(s):
    with open(LOG,'a') as f: f.write(f"[{time.strftime('%H:%M:%S')}] {s}\n")

man=json.load(open('/tmp/webdisk_kb_staging/manifest/all_files_v6.json'))
items=[i for i in man['items'] if not i.get('is_dir') and i.get('file_id')]
seen=set();uniq=[]
for f in items:
    if f['file_id'] in seen: continue
    seen.add(f['file_id']); uniq.append(f)
TARGETS=[f['file_id'] for f in uniq[10:15]]
log(f"hijack targets(5): {[t[-8:] for t in TARGETS]}")

ts=json.load(urllib.request.urlopen('http://127.0.0.1:18800/json',timeout=10))
page=[t for t in ts if t.get('type')=='page' and 'drive' in t['url']][0]
ws=websocket.create_connection(page['webSocketDebuggerUrl'],suppress_origin=True,max_size=None)
mid=0
def send(m,p=None,sid=None):
    global mid
    mid+=1
    msg={'id':mid,'method':m,'params':p or {}}
    if sid: msg['sessionId']=sid
    ws.send(json.dumps(msg)); return mid

send('Target.setAutoAttach',{'autoAttach':True,'waitForDebuggerOnStart':False,'flatten':True})
send('Fetch.enable',{'patterns':[{'urlPattern':'*diskfile/batch_down*','requestStage':'Request'}]})
send('Network.enable'); send('Runtime.enable')
log("Fetch interceptor armed")

def mask(v):
    return (v[:4]+'***'+v[-2:]) if v and len(v)>8 else v

end=time.time()+1500
while time.time()<end:
    try:
        ws.settimeout(2); r=json.loads(ws.recv())
    except Exception: continue
    m=r.get('method',''); p=r.get('params',{}); sid=r.get('sessionId')
    if m=='Target.attachedToTarget':
        send('Fetch.enable',{'patterns':[{'urlPattern':'*diskfile/batch_down*','requestStage':'Request'}]},sid=sid)
        send('Network.enable',sid=sid); send('Runtime.enable',sid=sid)
    elif m=='Fetch.requestPaused':
        rid=p['requestId']; url=p['request']['url']; pd=p['request'].get('postData','')
        if 'batch_down' in url and 'captcha_ticket=' in pd:
            qs=parse_qsl(pd, keep_blank_values=True)
            d=dict(qs)
            t=d.get('captcha_ticket','')
            log(f"★PAUSED batch_down ticket={mask(t)} file_ids={d.get('file_ids','')[-10:]}")
            # 改写为 5 个目标文件
            newd={k:v for k,v in d.items() if k not in ('file_ids','file_id')}
            parts=[]
            for k,v in newd.items(): parts.append(f"{k}={urlencode({'':v})[1:] if False else v}")
            body='func=1'
            for f in TARGETS: body+='&file_ids='+f
            for k in ('share_code','accept_skip','captcha_randstr','captcha_ticket'):
                if k in d: body+=f'&{k}={d[k]}'
            log(f"  → rewrite to {len(TARGETS)} file_ids, ticket kept")
            send('Fetch.continueRequest',{'requestId':rid,'postData':body.encode().hex() if False else body},sid=sid)
        else:
            send('Fetch.continueRequest',{'requestId':rid},sid=sid)
log("interceptor ended")
ws.close()
