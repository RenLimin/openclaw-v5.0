import json, urllib.request, websocket, time
from urllib.parse import urlsplit, parse_qsl
LOG='probe/race50.log'
open(LOG,'w').close()
def log(s):
    with open(LOG,'a') as f: f.write(f"[{time.strftime('%H:%M:%S')}] {s}\n")
man=json.load(open('/tmp/webdisk_kb_staging/manifest/all_files_v6.json'))
items=[i for i in man['items'] if not i.get('is_dir') and i.get('file_id')]
seen=set();uniq=[]
for f in items:
    if f['file_id'] in seen: continue
    seen.add(f['file_id']); uniq.append(f)
TARGETS=[f['file_id'] for f in uniq[20:70]]  # 50 个全新文件
NAMES={f['file_id']:f['name'] for f in uniq[20:70]}
json.dump({'targets':TARGETS,'names':NAMES},open('probe/race50_targets.json','w'),ensure_ascii=False)
log(f"armed {len(TARGETS)} fids, size hint total bytes")
ts=json.load(urllib.request.urlopen('http://127.0.0.1:18800/json',timeout=10))
page=[t for t in ts if t.get('type')=='page' and 'drive' in t['url']][0]
ws=websocket.create_connection(page['webSocketDebuggerUrl'],suppress_origin=True,max_size=None)
mid=0; pending={}
def send(m,p=None,sid=None):
    global mid
    mid+=1
    msg={'id':mid,'method':m,'params':p or {}}
    if sid: msg['sessionId']=sid
    ws.send(json.dumps(msg)); return mid
send('Fetch.enable',{'patterns':[{'urlPattern':'*webdisk/download*','requestStage':'Request','resourceType':'Document'}]})
send('Network.enable'); send('Runtime.enable')
log("waiting for func=1 ...")
EMPTY_B64='PGh0bWw+PC9odG1sPg=='; done=False; end=time.time()+1500
while time.time()<end and not done:
    try:
        ws.settimeout(2); r=json.loads(ws.recv())
    except Exception: continue
    m=r.get('method',''); p=r.get('params',{}); sid=r.get('sessionId')
    if m=='Fetch.requestPaused':
        rid=p['requestId']; q=dict(parse_qsl(urlsplit(p['request']['url']).query,keep_blank_values=True))
        ticket=q.get('captcha_ticket',''); randstr=q.get('captcha_randstr','')
        log(f"PAUSED func={q.get('func')} ticket={'FRESH' if ticket else 'empty'}")
        if q.get('func')=='1' and ticket:
            send('Fetch.fulfillRequest',{'requestId':rid,'responseCode':200,
                'responseHeaders':[{'name':'Content-Type','value':'text/html'}],'body':EMPTY_B64},sid=sid)
            log("func=1 BLOCKED, ticket preserved")
            js='''(async function(){
              const sid=(document.cookie.match(/wedrive_sid=([^;]+)/)||[])[1];
              const url='https://drive.weixin.qq.com/diskfile/batch_down?sid='+encodeURIComponent(sid)+'&r='+Math.floor(Math.random()*1e20);
              let body='func=1';
              %BP%;
              body+='&captcha_randstr='+encodeURIComponent(%R%)+'&captcha_ticket='+encodeURIComponent(%T%);
              const resp=await fetch(url,{method:'POST',credentials:'include',headers:{'Content-Type':'application/x-www-form-urlencoded'},body});
              const j=await resp.json(); const b=j.body||{};
              const out={ret:j.head&&j.head.ret,msg:j.head&&j.head.msg,hasUrl:!!b.url,urlLen:(b.url||'').length,nItems:(b.url_items||[]).length,batchByFront:b.batch_by_front};
              if(b.url){const a=document.createElement('a');a.href=b.url;a.download='';document.body.appendChild(a);a.click();out.triggered=true;}
              return JSON.stringify(out);
            })()'''
            bp='\n'.join([f"body+='&file_ids='+encodeURIComponent('{f}');" for f in TARGETS])
            js=js.replace('%BP%',bp).replace('%R%',json.dumps(randstr)).replace('%T%',json.dumps(ticket))
            eid=send('Runtime.evaluate',{'returnByValue':True,'awaitPromise':True,'expression':js,'timeout':40000},sid=sid)
            pending[eid]=1
        else:
            send('Fetch.continueRequest',{'requestId':rid},sid=sid)
    elif r.get('id') in pending:
        log("BATCH50: "+json.dumps(r.get('result',{}).get('result',{}).get('value'),ensure_ascii=False)); done=True
    elif m=='Target.attachedToTarget':
        send('Fetch.enable',{'patterns':[{'urlPattern':'*webdisk/download*','requestStage':'Request','resourceType':'Document'}]},sid=sid)
        send('Network.enable',sid=sid); send('Runtime.enable',sid=sid)
log("ended"); ws.close()
