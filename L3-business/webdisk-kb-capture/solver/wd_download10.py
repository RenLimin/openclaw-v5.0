import json, time, urllib.request, sys, os, re, hashlib
import websocket

BASE="http://127.0.0.1:18800"
MANIFEST="/tmp/webdisk_kb_staging/manifest"
DL="/tmp/webdisk_kb_staging/downloads"
DOWNLOADS_DIR=os.path.expanduser("~/Downloads")
LOG="/tmp/webdisk_kb_staging/logs/download5.log"
STATUS="/tmp/webdisk_kb_staging/manifest/download_status.json"
STOP="/tmp/webdisk_kb_staging/logs/.stop"
os.makedirs(DL,exist_ok=True)

def log(msg):
    line=f"[{time.strftime('%H:%M:%S')}] {msg}"
    with open(LOG,"a") as f: f.write(line+"\n")
    print(line, flush=True)

def md5(p):
    h=hashlib.md5()
    with open(p,"rb") as f:
        for c in iter(lambda:f.read(1<<20),b""): h.update(c)
    return h.hexdigest()

def get_ws():
    ts=json.load(urllib.request.urlopen(BASE+"/json"))
    d=[t for t in ts if t["type"]=="page" and "drive.weixin" in t["url"]][0]
    ws=websocket.create_connection(d["webSocketDebuggerUrl"],suppress_origin=True)
    mid={"n":0}
    def cmd(m,p=None):
        mid["n"]+=1; i=mid["n"]
        ws.send(json.dumps({"id":i,"method":m,"params":p or {}}))
        while True:
            r=json.loads(ws.recv())
            if r.get("id")==i: return r
    cmd("Runtime.enable")
    try:
        cmd("Browser.setDownloadBehavior",{"behavior":"allow","downloadPath":DL,"eventsEnabled":True})
    except Exception as e:
        log(f"setDownloadBehavior warn: {e}")
    return ws, cmd

def get_fid(url):
    m=re.search(r"folderid=([^&]+)", url)
    return m.group(1) if m else None

def close_preview(ws,cmd):
    cmd("Runtime.evaluate",{"returnByValue":True,"expression":"(function(){const b=document.querySelector('.xd-homePreview_header_back');if(b){b.click();return 'OK';}return 'NO';})()"})

def nav(ws,cmd,fid):
    url=f"https://drive.weixin.qq.com/webdisk/index?t=home#/cgi/ssr/space/1/s.1970325099208767.766565090C7E/all?folderid={fid}"
    cmd("Page.navigate",{"url":url})
    for _ in range(24):
        time.sleep(0.5)
        r=cmd("Runtime.evaluate",{"returnByValue":True,"expression":"document.querySelectorAll('.fileList_item_name').length"})
        try: n=int(r["result"]["result"].get("value",0))
        except: n=0
        if n>0: break

def download_one(ws,cmd,name):
    for attempt in range(3):
        expr=f"""(function(){{
          const t={json.dumps(name)};
          const el=[...document.querySelectorAll('.fileList_item_name')].find(e=>(e.innerText||'').trim()===t);
          if(!el) return 'NF';
          el.dispatchEvent(new MouseEvent('click',{{bubbles:true,cancelable:true,view:window}}));
          return 'OK';
        }})()"""
        r=cmd("Runtime.evaluate",{"returnByValue":True,"expression":expr})
        if r["result"]["result"].get("value")!="OK": return None
        time.sleep(1.6)
        expr2=r"""(function(){const b=[...document.querySelectorAll('button')].find(e=>(e.innerText||'').trim()==='下载'&&e.offsetParent!==null);if(!b)return 'NO';b.click();return 'OK';})()"""
        r=cmd("Runtime.evaluate",{"returnByValue":True,"expression":expr2})
        if r["result"]["result"].get("value")!="OK": continue
        target=os.path.join(DL,name)
        for _ in range(35):
            time.sleep(1)
            if os.path.exists(target) and os.path.getsize(target)>0: break
        close_preview(ws,cmd); time.sleep(0.5)
        if os.path.exists(target):
            dest=os.path.join(DL,name)
            if os.path.exists(dest):
                base,ext=os.path.splitext(name)
                dest=os.path.join(DL,f"{base}_{int(time.time())}{ext}")
            os.rename(target,dest)
            return dest
    return None

def main():
    limit=int(sys.argv[1]) if len(sys.argv)>1 else 0
    only_prefix=sys.argv[2] if len(sys.argv)>2 else None
    manifest=json.load(open(MANIFEST+"/all_files_v6.json"))
    files=[i for i in manifest["items"] if not i["is_dir"] and i.get("file_id")]
    if only_prefix:
        files=[f for f in files if f["path"].startswith(only_prefix)]
    if limit>0: files=files[:limit]
    # file_id 去重：同一 file_id 只保留第一个路径
    seen_fid=set(); uniq=[]
    for f in files:
        fid=f.get("file_id")
        if fid in seen_fid: continue
        seen_fid.add(fid); uniq.append(f)
    files=uniq
    log(f"download target: {len(files)} unique files (prefix={only_prefix or 'ALL'})")
    ws,cmd=get_ws()
    status={}
    if os.path.exists(STATUS):
        try: status=json.load(open(STATUS))
        except: status={}
    ok=0; fail=0
    for idx,f in enumerate(files):
        if os.path.exists(STOP): log("STOP requested"); break
        key=f["path"]
        st=status.get(key,{})
        if st.get("status")=="ok" and os.path.exists(st.get("local","")):
            ok+=1; continue
        fid=f["folder_id"]
        cur=cmd("Runtime.evaluate",{"returnByValue":True,"expression":"location.href"})
        cururl=cur["result"]["result"].get("value","")
        if get_fid(cururl)!=fid:
            nav(ws,cmd,fid)
        path=download_one(ws,cmd,f["name"])
        if path:
            try:
                h=md5(path)
                status[key]={"status":"ok","local":path,"md5":h,"size":os.path.getsize(path)}
                ok+=1
            except Exception as e:
                status[key]={"status":"failed","reason":f"md5:{e}"}; fail+=1
        else:
            status[key]={"status":"failed","reason":"no_file"}; fail+=1
        if (idx+1)%15==0:
            json.dump(status,open(STATUS,"w"),ensure_ascii=False)
            log(f"  progress {idx+1}/{len(files)} ok={ok} fail={fail}")
    json.dump(status,open(STATUS,"w"),ensure_ascii=False)
    log(f"=== DOWNLOAD5 DONE: ok={ok} fail={fail} total={len(files)} ===")

if __name__=="__main__": main()
