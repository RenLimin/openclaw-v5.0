import json, urllib.request, websocket, time, re

LOG='probe/sniff_v3.log'
open(LOG,'w').close()
def log(s):
    with open(LOG,'a') as f: f.write(f"[{time.strftime('%H:%M:%S')}] {s}\n")

def mask(v):
    if not v: return ''
    if len(v)<=8: return v[:3]+'***'
    return v[:4]+'***'+v[-2:]

def clean_url(u):
    # 保留 path + 参数名，敏感值掩码
    from urllib.parse import urlsplit, parse_qsl, urlencode
    sp=urlsplit(u)
    path=sp.path
    if 'drive.weixin.qq.com' in sp.netloc or 'captcha' in sp.netloc:
        qs=parse_qsl(sp.query, keep_blank_values=True)
        out=[]
        for k,v in qs:
            if k.lower() in ('sid','captcha_ticket','captcha_randstr','r','token','ticket','down_code','fname','file_id','file_ids'):
                out.append(f"{k}={mask(v) if k in ('sid','captcha_ticket','captcha_randstr','r','token','ticket','down_code') else (v[:12]+'...' if len(v)>12 else v)}")
            else:
                out.append(f"{k}={v[:40]}")
        return f"{sp.netloc}{path}?"+"&".join(out)
    return u[:120]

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
SKIP=('.js','.css','.png','.jpg','.jpeg','.gif','.svg','.woff','.woff2','.ico','.webp','.mp4','.wasm','.ttf')
def interesting(u):
    base=u.split('?')[0].lower()
    if base.endswith(SKIP): return False
    return any(d in u for d in ('drive.weixin','wework','weixin','captcha','myqcloud','qpic'))
log("sniffer v3 started (masked)")
end=time.time()+1800
reqs={}
while time.time()<end:
    try:
        ws.settimeout(2); r=json.loads(ws.recv())
    except Exception: continue
    m=r.get('method',''); p=r.get('params',{}); sid=r.get('sessionId')
    if m=='Target.attachedToTarget':
        send('Network.enable',sid=sid); send('Runtime.enable',sid=sid)
    elif m=='Network.requestWillBeSent':
        u=p['request']['url']; rt=p.get('type','')
        if interesting(u):
            reqs[p['requestId']]={'url':u,'redirect':p.get('redirectResponse')}
            if rt in ('XHR','Fetch','Document','Other','Navigation'):
                log(f"→{rt} {p['request']['method']} {clean_url(u)}")
                if p.get('redirectResponse'):
                    log(f"   ↪ REDIRECT from {clean_url(p['redirectResponse']['url'])} status={p['redirectResponse']['status']}")
    elif m=='Network.responseReceived':
        u=p['response']['url']; st=p['response']['status']; rt=p.get('type','')
        if interesting(u) and rt in ('XHR','Fetch','Document','Other','Navigation'):
            h=p['response'].get('headers',{})
            extra=[]
            if st in (301,302,303,307,308):
                extra.append("LOC="+(h.get('location') or h.get('Location') or '')[:150])
            for k in ('content-type','Content-Type'):
                if h.get(k): extra.append("CT="+h[k][:40])
            for k in ('content-disposition','Content-Disposition'):
                if h.get(k): extra.append("CD="+h[k][:100])
            for k in ('set-cookie','Set-Cookie'):
                if h.get(k):
                    names=[c.split('=')[0].strip() for c in str(h[k]).split(',')]
                    extra.append("SET-COOKIE="+",".join(names))
            log(f"←{rt} [{st}] {clean_url(u)}" + (" | "+" | ".join(extra) if extra else ""))
log("sniffer ended")
ws.close()
