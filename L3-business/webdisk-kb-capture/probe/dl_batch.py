#!/usr/bin/env python3
# 用法: python3 probe/dl_batch.py <批json,内含targets/names或list> [序号0基]
# 直接空ticket batch_down取url -> CDP顶层导航触发下载 -> 等tar落盘
import json,sys,time,urllib.request,websocket,glob,os
spec=sys.argv[1]; idx=int(sys.argv[2]) if len(sys.argv)>2 else 0
d=json.load(open(spec))
if 'small_batches' in d:
    b=d['small_batches'][idx]; TARGETS=b['targets']
else:
    b=d; TARGETS=b['targets']
print(f"批{idx+1}: {len(TARGETS)}个",flush=True)
DL='/tmp/openclaw/downloads'
before=set(glob.glob(DL+'/*.tar'))
ts=json.load(urllib.request.urlopen('http://127.0.0.1:18800/json',timeout=10))
t=[x for x in ts if x.get('type')=='page' and 'drive' in x['url']]
if not t:
    # 找任意drive页(可能停在transfer)
    t=[x for x in ts if x.get('type')=='page' and 'weixin' in x['url']]
t=t[0]
ws=websocket.create_connection(t['webSocketDebuggerUrl'],suppress_origin=True,max_size=None)
mid=[0]
def cmd(mm,p=None,tt=60):
    mid[0]+=1; ws.send(json.dumps({'id':mid[0],'method':mm,'params':p or {}})); ws.settimeout(tt)
    while True:
        r=json.loads(ws.recv())
        if r.get('id')==mid[0]: return r
cmd('Page.enable'); cmd('Runtime.enable')
# 确保在SPA
cmd('Page.navigate',{'url':'https://drive.weixin.qq.com/webdisk/index?t=home#/preview?fileId=s.1970325099208767.766565090C7E_f.774245071a0Ip'})
time.sleep(9)
bp='\n'.join([f"body+='&file_ids='+encodeURIComponent('{f}');" for f in TARGETS])
js='''(async function(){
  const sid=(document.cookie.match(/wedrive_sid=([^;]+)/)||[])[1];
  const url='https://drive.weixin.qq.com/diskfile/batch_down?sid='+encodeURIComponent(sid)+'&r='+Math.floor(Math.random()*1e20);
  let body='func=1';
  BODY;
  body+='&captcha_randstr=&captcha_ticket=';
  const resp=await fetch(url,{method:'POST',credentials:'include',headers:{'Content-Type':'application/x-www-form-urlencoded'},body});
  const j=await resp.json();
  return JSON.stringify({ret:j.head&&j.head.ret,msg:j.head&&j.head.msg,url:j.body&&j.body.url});
})()'''.replace('BODY;',bp)
r=cmd('Runtime.evaluate',{'returnByValue':True,'awaitPromise':True,'expression':js})
v=json.loads(r['result']['result']['value'])
print("batch_down ret:",v['ret'],v.get('msg'),"urlLen:",len(v.get('url') or ''),flush=True)
if v['ret']!=0 or not v.get('url'):
    print("NEED_CAPTCHA_OR_ERR"); ws.close(); sys.exit(2)
nr=cmd('Page.navigate',{'url':v['url']})
print("navigate isDownload:",nr.get('result',{}).get('isDownload'),nr.get('result',{}).get('errorText',''),flush=True)
ws.close()
# 等tar落盘
for i in range(480):
    time.sleep(5)
    cr=glob.glob(DL+'/*.crdownload')
    now=set(glob.glob(DL+'/*.tar'))-before
    if not cr and now:
        tar=max(now,key=os.path.getmtime)
        print("TAR:",os.path.basename(tar),os.path.getsize(tar),"bytes"); sys.exit(0)
    if cr and i%6==0:
        print("  ...%dMB"%(os.path.getsize(cr[0])//1048576),flush=True)
print("TIMEOUT"); sys.exit(3)
