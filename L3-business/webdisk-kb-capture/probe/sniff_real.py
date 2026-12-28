import json, urllib.request, websocket, time

LOG='probe/sniff_real.log'
open(LOG,'w').close()
def log(s):
    with open(LOG,'a') as f: f.write(f"[{time.strftime('%H:%M:%S')}] {s}\n")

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
send('Network.enable'); send('Runtime.enable')
SKIP=('.js','.css','.png','.jpg','.jpeg','.gif','.svg','.woff','.woff2','.ico','.webp','.mp4','.wasm')
def interesting(u):
    base=u.split('?')[0].lower()
    if base.endswith(SKIP): return False
    return any(d in u for d in ('drive.weixin','drive.cdn','wework','weixin','captcha','myqcloud','qpic','cdn'))
log("sniffer v2 started")
end=time.time()+1800
while time.time()<end:
    try:
        ws.settimeout(2); r=json.loads(ws.recv())
    except Exception: continue
    m=r.get('method',''); p=r.get('params',{}); sid=r.get('sessionId')
    if m=='Target.attachedToTarget':
        send('Network.enable',sid=sid); send('Runtime.enable',sid=sid)
    elif m=='Network.requestWillBeSent':
        u=p['request']['url']; rt=p.get('type','')
        if interesting(u) and rt in ('XHR','Fetch','Document','Other','EventSource'):
            pd=p['request'].get('postData','')
            log(f"★{rt} {p['request']['method']} {u.split('?')[0][:110]}")
            if pd: log(f"   POST {pd[:500]}")
    elif m=='Network.responseReceived':
        u=p['response']['url']
        if interesting(u) and p.get('type') in ('XHR','Fetch','Document','Other'):
            h=p['response'].get('headers',{})
            cd=h.get('content-disposition') or h.get('Content-Disposition') or h.get('Content-disposition')
            loc=h.get('location') or h.get('Location')
            ct=h.get('content-type') or h.get('Content-Type')
            extra=[]
            if cd: extra.append("CD="+cd[:120])
            if loc: extra.append("LOC="+loc[:120])
            if ct: extra.append("CT="+ct[:60])
            if extra: log(f"   H[{p['response']['status']}] {u.split('?')[0][:80]} | "+" | ".join(extra))
log("sniffer ended")
ws.close()
