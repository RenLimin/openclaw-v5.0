#!/usr/bin/env python3
# 微盘 HTTP 下载器：file_id 去重 / CDP cookie / 限速 / 429 退避 / 断点续传
import json, time, urllib.request, urllib.error, sys, os, re, hashlib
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

GAP=3.0          # 成功下载间隔秒
BATCH=40         # 每批数量
BATCH_PAUSE=25   # 批间暂停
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
        nonlocal mid;mid+=1
        ws.send(json.dumps({"id":mid,"method":m,"params":p or {}}))
        ws.settimeout(15)
        while True:
            r=json.loads(ws.recv())
            if r.get("id")==mid:return r
    cmd("Network.enable"); time.sleep(0.2)
    r=cmd("Network.getCookies",{"urls":["https://drive.weixin.qq.com"]})
    ws.close()
    return "; ".join(f"{c['name']}={c['value']}" for c in r["result"]["cookies"])

def safe_fid(fid):  # f.774245071a0Ip
    return fid.split("_f.")[-1]

def try_download(fid,cookie,timeout=120):
    """返回 (status, path_or_None, info)。status: ok / ratelimited / error / empty"""
    url=f"https://drive.weixin.qq.com/webdisk/download?func=1&file_id={fid}"
    req=urllib.request.Request(url,data=b"",method="POST")
    req.add_header("Cookie",cookie)
    req.add_header("User-Agent","Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/159.0 Safari/537.36")
    req.add_header("Referer","https://drive.weixin.qq.com/webdisk/index?t=home")
    req.add_header("Origin","https://drive.weixin.qq.com")
    try:
        resp=urllib.request.urlopen(req,timeout=timeout)
        data=resp.read()
    except urllib.error.HTTPError as e:
        if e.code==429: return ("ratelimited",None,{})
        return ("error",None,{"http":e.code})
    except Exception as e:
        return ("error",None,{"exc":type(e).__name__})
    if len(data)==0: return ("empty",None,{})
    return ("ok",data,{"magic":data[:8].decode('latin1','replace')})

def wait_unblocked(cookie):
    """探测限流是否解除；未解除则退避等待。返回 True/False(停止)"""
    backoff=120
    while True:
        if os.path.exists(STOP): return False
        st,data,info=try_download(PROBE_FID,cookie,timeout=30)
        if st=="ok":
            log(f"限流解除（探测文件 {len(data)} bytes）")
            return True
        if st=="ratelimited":
            log(f"仍限流(-20003)，冷却 {backoff}s …")
            for _ in range(backoff//10):
                if os.path.exists(STOP): return False
                time.sleep(10)
            backoff=min(backoff*2,900)
            # 定期刷新 cookie
            try: cookie=get_cookie()
            except: pass
        else:
            log(f"探测异常 {st} {info}，60s 后重试")
            time.sleep(60)

PROBE_FID="s.1970325099208767.766565090C7E_f.774245071a0Ip"  # ST 指南

def main():
    d=json.load(open(MANIFEST))
    files=[i for i in d["items"] if not i["is_dir"] and i.get("file_id")]
    # file_id 去重，保留首个路径；记录全部别名路径
    by_fid={}; aliases={}
    for f in files:
        fid=f["file_id"]
        aliases.setdefault(fid,[])
        if f["path"] not in aliases[fid]: aliases[fid].append(f["path"])
        if fid not in by_fid: by_fid[fid]=f
    uniq=list(by_fid.values())
    log(f"唯一文件 {len(uniq)} / 总 {len(files)}；间隔 {GAP}s，每 {BATCH} 暂停 {BATCH_PAUSE}s")
    status=json.load(open(STATUS)) if os.path.exists(STATUS) else {}
    cookie=get_cookie(); log(f"cookie 获取成功（{len(cookie)} 字符，值不打印）")
    # 先确认限流状态
    st,data,info=try_download(PROBE_FID,cookie,30)
    if st=="ratelimited":
        log("启动即限流，进入冷却等待…")
        if not wait_unblocked(cookie): log("停止标志，退出"); return
        cookie=get_cookie()
    ok=sum(1 for v in status.values() if v.get("status")=="ok")
    failn=0; done=0
    for n,f in enumerate(uniq,1):
        if os.path.exists(STOP): log("停止标志，退出"); break
        fid=f["file_id"]
        if status.get(fid,{}).get("status")=="ok" and os.path.exists(status[fid]["local"]):
            continue
        ext=os.path.splitext(f["name"])[1]
        local=os.path.join(FILESDIR,safe_fid(fid)+ext)
        # 退避重试
        attempt=0
        while True:
            st,data,info=try_download(fid,cookie)
            if st=="ok": break
            if st=="ratelimited":
                wait=min(120*(2**attempt),900)
                log(f"  [{n}/{len(uniq)}] 限流，退避 {wait}s")
                time.sleep(wait); attempt+=1
                try: cookie=get_cookie()
                except: pass
                continue
            # error / empty：重试 2 次
            if attempt<2:
                attempt+=1; time.sleep(5); continue
            break
        if st=="ok":
            tmp=local+".part"
            open(tmp,"wb").write(data); os.replace(tmp,local)
            status[fid]={"status":"ok","local":local,"name":f["name"],
                         "size":len(data),"md5":md5(local),
                         "primary_path":f["path"],"alias_paths":aliases[fid]}
            ok+=1; done+=1
        else:
            status[fid]={"status":"failed","reason":st,"info":info,"name":f["name"],
                         "primary_path":f["path"],"alias_paths":aliases[fid]}
            failn+=1; done+=1
            log(f"  [{n}/{len(uniq)}] 失败 {f['name'][:40]} {st} {info}")
        if n%10==0:
            json.dump(status,open(STATUS,"w"),ensure_ascii=False)
            log(f"进度 {n}/{len(uniq)} 本会话 ok+={done} 累计ok={ok} fail={failn}")
        time.sleep(GAP)
        if n%BATCH==0:
            json.dump(status,open(STATUS,"w"),ensure_ascii=False)
            log(f"批次暂停 {BATCH_PAUSE}s …"); time.sleep(BATCH_PAUSE)
    json.dump(status,open(STATUS,"w"),ensure_ascii=False)
    # 下载索引（file_id -> 本地/路径）
    json.dump(status,open(INDEX,"w"),ensure_ascii=False)
    log(f"=== HTTPDL 结束 累计ok={ok} fail={failn} 唯一={len(uniq)} ===")

if __name__=="__main__": main()
