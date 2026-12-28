#!/usr/bin/env python3
# 微盘 HTTP 下载器【保守限速版】：file_id 去重 / CDP cookie / 随机长间隔 / 429 长退避 / 断点续传
import json, time, urllib.request, urllib.error, sys, os, re, hashlib, random
import websocket

BASE="http://127.0.0.1:18800"
ROOT="/tmp/webdisk_kb_staging"
MANIFEST=ROOT+"/manifest/all_files_v6.json"
FILESDIR=ROOT+"/downloads/files"
STATUS=ROOT+"/manifest/http_download_status.json"
INDEX=ROOT+"/manifest/download_index.json"
LOG=ROOT+"/logs/httpdl.log"
STOP=ROOT+"/logs/.httpdl_stop"
os.makedirs(FILESDIR,exist_ok=True); os.makedirs(ROOT+"/logs",exist_ok=True)

GAP_MIN=20.0; GAP_MAX=35.0       # 解封后极慢随机间隔
BATCH=15
BATCH_PAUSE_MIN=180.0; BATCH_PAUSE_MAX=360.0
COOLDOWN_START=1800; COOLDOWN_MAX=1800   # 启动等待退避 5min→30min
DL_BACKOFF_START=600; DL_BACKOFF_MAX=1800  # 下载中再撞限流 10min→30min

def log(m):
    l=f"[{time.strftime('%H:%M:%S')}] {m}"
    open(LOG,"a").write(l+"\n"); print(l,flush=True)

def md5(p):
    h=hashlib.md5()
    with open(p,"rb") as f:
        for c in iter(lambda:f.read(1<<20),b""): h.update(c)
    return h.hexdigest()

def get_cookie():
    ts=json.load(urllib.request.urlopen(BASE+"/json",timeout=10))
    d=[t for t in ts if t["type"]=="page" and "drive.weixin" in t["url"]]
    if not d: raise RuntimeError("no drive page")
    ws=websocket.create_connection(d[0]["webSocketDebuggerUrl"],suppress_origin=True)
    mid=0
    def cmd(m,p=None):
        nonlocal mid; mid+=1
        ws.send(json.dumps({"id":mid,"method":m,"params":p or {}})); ws.settimeout(15)
        while True:
            r=json.loads(ws.recv())
            if r.get("id")==mid: return r
    cmd("Network.enable"); time.sleep(0.2)
    r=cmd("Network.getCookies",{"urls":["https://drive.weixin.qq.com"]}); ws.close()
    return "; ".join(f"{c['name']}={c['value']}" for c in r["result"]["cookies"])

def safe_fid(fid): return fid.split("_f.")[-1]

def try_download(fid,cookie,timeout=180):
    url=f"https://drive.weixin.qq.com/webdisk/download?func=1&file_id={fid}"
    req=urllib.request.Request(url,data=b"",method="POST")
    req.add_header("Cookie",cookie)
    req.add_header("User-Agent","Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/159.0 Safari/537.36")
    req.add_header("Referer","https://drive.weixin.qq.com/webdisk/index?t=home")
    req.add_header("Origin","https://drive.weixin.qq.com")
    try:
        resp=urllib.request.urlopen(req,timeout=timeout); data=resp.read()
    except urllib.error.HTTPError as e:
        return ("ratelimited",None,{}) if e.code==429 else ("error",None,{"http":e.code})
    except Exception as e:
        return ("error",None,{"exc":type(e).__name__})
    if len(data)==0: return ("empty",None,{})
    return ("ok",data,{"magic":data[:8].decode('latin1','replace')})

PROBE_FID="s.1970325099208767.766565090C7E_f.774245071a0Ip"

def wait_unblocked(cookie):
    backoff=COOLDOWN_START
    while True:
        if os.path.exists(STOP): return False, cookie
        st,data,info=try_download(PROBE_FID,cookie,30)
        if st=="ok":
            log(f"限流解除（探测 {len(data)} bytes）"); return True,cookie
        if st=="ratelimited":
            log(f"仍限流(-20003)，{backoff}s 后再探（低频）…")
            for _ in range(backoff//15):
                if os.path.exists(STOP): return False,cookie
                time.sleep(15)
            backoff=min(backoff*2,COOLDOWN_MAX)
            try: cookie=get_cookie()
            except: pass
        else:
            log(f"探测异常 {st} {info}，90s 后重试"); time.sleep(90)

def main():
    d=json.load(open(MANIFEST))
    files=[i for i in d["items"] if not i["is_dir"] and i.get("file_id")]
    by_fid={}; aliases={}
    for f in files:
        fid=f["file_id"]
        aliases.setdefault(fid,[])
        if f["path"] not in aliases[fid]: aliases[fid].append(f["path"])
        if fid not in by_fid: by_fid[fid]=f
    uniq=list(by_fid.values())
    log(f"[保守版] 唯一文件 {len(uniq)} / 总 {len(files)}；随机间隔 {GAP_MIN}-{GAP_MAX}s，每 {BATCH} 休 {BATCH_PAUSE_MIN:.0f}-{BATCH_PAUSE_MAX:.0f}s")
    status=json.load(open(STATUS)) if os.path.exists(STATUS) else {}
    grace=int(os.environ.get("INITIAL_GRACE","0"))
    if grace>0:
        log(f"启动宽限：先静默冷却 {grace}s（期间零请求）…")
        for _ in range(grace//30):
            if os.path.exists(STOP): log("停止标志，退出"); return
            time.sleep(30)
    cookie=get_cookie(); log("cookie 获取成功（值不打印）")
    st,data,info=try_download(PROBE_FID,cookie,30)
    if st=="ratelimited":
        log("启动即限流，进入低频冷却等待…")
        okr,cookie=wait_unblocked(cookie)
        if not okr: log("停止标志，退出"); return
    elif st=="ok":
        log("探测：当前未限流，直接开始（首个探测文件不落盘，仅判断窗口）")
    else:
        log(f"探测状态 {st} {info}，仍尝试继续")
    ok=sum(1 for v in status.values() if v.get("status")=="ok"); failn=0; done=0
    for n,f in enumerate(uniq,1):
        if os.path.exists(STOP): log("停止标志，退出"); break
        fid=f["file_id"]
        if status.get(fid,{}).get("status")=="ok" and os.path.exists(status[fid]["local"]): continue
        ext=os.path.splitext(f["name"])[1]
        local=os.path.join(FILESDIR,safe_fid(fid)+ext)
        attempt=0
        while True:
            st,data,info=try_download(fid,cookie)
            if st=="ok": break
            if st=="ratelimited":
                wait=min(DL_BACKOFF_START*(2**attempt),DL_BACKOFF_MAX)
                log(f"  [{n}/{len(uniq)}] 撞限流，低频退避 {wait}s"); time.sleep(wait); attempt+=1
                try: cookie=get_cookie()
                except: pass
                continue
            if attempt<2: attempt+=1; time.sleep(8); continue
            break
        if st=="ok":
            tmp=local+".part"; open(tmp,"wb").write(data); os.replace(tmp,local)
            status[fid]={"status":"ok","local":local,"name":f["name"],"size":len(data),
                         "md5":md5(local),"primary_path":f["path"],"alias_paths":aliases[fid]}
            ok+=1; done+=1
        else:
            status[fid]={"status":"failed","reason":st,"info":info,"name":f["name"],
                         "primary_path":f["path"],"alias_paths":aliases[fid]}
            failn+=1; done+=1
            log(f"  [{n}/{len(uniq)}] 失败 {f['name'][:40]} {st} {info}")
        if n%10==0:
            json.dump(status,open(STATUS,"w"),ensure_ascii=False)
            log(f"进度 {n}/{len(uniq)} 本会话+={done} 累计ok={ok} fail={failn}")
        time.sleep(random.uniform(GAP_MIN,GAP_MAX))
        if n%BATCH==0:
            json.dump(status,open(STATUS,"w"),ensure_ascii=False)
            pause=random.uniform(BATCH_PAUSE_MIN,BATCH_PAUSE_MAX)
            log(f"批次暂停 {pause:.0f}s …"); time.sleep(pause)
    json.dump(status,open(STATUS,"w"),ensure_ascii=False)
    json.dump(status,open(INDEX,"w"),ensure_ascii=False)
    log(f"=== HTTPDL 结束 累计ok={ok} fail={failn} 唯一={len(uniq)} ===")

if __name__=="__main__": main()
