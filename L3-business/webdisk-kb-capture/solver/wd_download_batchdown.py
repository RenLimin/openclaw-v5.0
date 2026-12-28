#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""微盘小批量续传器（A 路径，基于 2026-12-23 逆向的真实接口）。

接口（均带 ?sid=<wedrive_sid>&r=<rand>，form 编码）：
  1) POST /webdisk/download     func=2&file_id=<fid>           垃圾检查（is_ban）
  2) POST /diskfile/batch_down  func=1&file_ids=<fid>          拿 url_items[{url,cookie_name,cookie_value}]
  3) 用隐藏 iframe 触发 url（拼 &cookie_name=cookie_value）→ Browser 下载落盘

铁律：
- 仅当 probe/UNBLOCKED.flag 存在（探针实测 ret=0）才允许跑；否则拒绝启动。
- 小批量（默认 --batch 10），随机 20-35s 间隔；撞 -28092/-9410/-20003 退避 10-30min。
- 断点续传写 manifest/http_download_status.json；不一次 947。
- VERIFICATION=PENDING：真实成功返回结构尚未实测（当前被 -28092 挡），解封后首跑需人工核对。
"""
import json, time, os, sys, random, hashlib, datetime, urllib.request, argparse, tarfile, fcntl
import websocket

CDP = "http://127.0.0.1:18800"
ASSET = "/Users/bangcle/.openclaw/workspace/L3-business/webdisk-kb-capture"
# 路径口径：默认走项目内 manifest（真值所在），均可用环境变量覆盖
MANIFEST = os.environ.get("WD_MANIFEST") or os.path.join(ASSET, "manifest", "all_files_v6.json")
DL = os.environ.get("WD_DL_DIR") or "/tmp/openclaw/downloads"   # 实测 Chrome default_directory（Browser.setDownloadBehavior 在 headless 下不生效）
DL_STAGING = os.path.join(ASSET, "downloads", "files")            # 解包后归档落点
STATUS = os.environ.get("WD_STATUS") or os.path.join(ASSET, "manifest", "http_download_status.json")
FLAG = os.path.join(ASSET, "probe", "UNBLOCKED.flag")
LOG = os.path.join(ASSET, "probe", "batchdown.log")
GAP_MIN, GAP_MAX = 20.0, 35.0   # 默认保守间隔；解封窗口内由 --gap-min/--gap-max 收紧
BACKOFF = (600, 1800)
LOCK = os.path.join(ASSET, "probe", "batchdown.lock")   # 单实例锁，禁并发
os.makedirs(DL, exist_ok=True); os.makedirs(DL_STAGING, exist_ok=True); os.makedirs(os.path.dirname(STATUS), exist_ok=True)

def log(m):
    line = f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {m}"
    open(LOG, "a").write(line + "\n"); print(line, flush=True)

def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()

class Driver:
    def __init__(self):
        ts = json.load(urllib.request.urlopen(CDP + "/json", timeout=10))
        pages = [t for t in ts if t.get("type") == "page" and "drive.weixin.qq.com" in t.get("url", "")]
        if not pages: raise RuntimeError("无 drive 页面")
        self.ws = websocket.create_connection(pages[0]["webSocketDebuggerUrl"], suppress_origin=True, max_size=None)
        self.mid = 0
        self.cmd("Runtime.enable")
        try: self.cmd("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": DL, "eventsEnabled": True})
        except Exception as e: log(f"setDownloadBehavior warn: {e}")
    def cmd(self, m, p=None, t=60):
        self.mid += 1
        self.ws.send(json.dumps({"id": self.mid, "method": m, "params": p or {}})); self.ws.settimeout(t)
        while True:
            r = json.loads(self.ws.recv())
            if r.get("id") == self.mid: return r
    def ev(self, e, t=60):
        return self.cmd("Runtime.evaluate", {"returnByValue": True, "awaitPromise": True, "expression": e}, t)["result"]["result"].get("value")
    def close(self): self.ws.close()

def batch_down(d, fid):
    js = r"""
    (async function(){
      const sid=(document.cookie.match(/wedrive_sid=([^;]+)/)||[])[1]||'';
      const fid=%FID%;
      const url='https://drive.weixin.qq.com/diskfile/batch_down?sid='+encodeURIComponent(sid)+'&r='+Math.floor(Math.random()*1e20);
      const body='func=1&file_ids='+encodeURIComponent(fid)+'&captcha_randstr=&captcha_ticket=';
      try{
        const resp=await fetch(url,{method:'POST',credentials:'include',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:body});
        const t=await resp.text(); let j=null; try{j=JSON.parse(t);}catch(e){}
        return JSON.stringify({http:resp.status,ret:j&&j.head?j.head.ret:null,
          url_items:j&&j.body&&j.body.url_items||null,
          url:j&&j.body&&j.body.url||null,cookie_name:j&&j.body&&j.body.cookie_name||null,cookie_value:j&&j.body&&j.body.cookie_value||null,
          snippet:t.slice(0,200)});
      }catch(e){return JSON.stringify({err:String(e)});}
    })()
    """.replace("%FID%", json.dumps(fid))
    v = d.ev(js)
    try: return json.loads(v or "{}")
    except Exception: return {"err": "parse:" + str(v)[:120]}

def trigger_download(d, url, cookie_name, cookie_value):
    u = url
    if cookie_name: u = u + ("&" if "?" in u else "?") + cookie_name + "=" + (cookie_value or "")
    # 隐藏 iframe 触发（前端同款）
    d.ev(r"""(function(){
      const u=%U%;
      let f=document.querySelector('iframe.__wd_dl'); if(!f){f=document.createElement('iframe');f.className='__wd_dl';f.style.display='none';document.body.appendChild(f);}
      f.src=u; return 'ok';
    })()""".replace("%U%", json.dumps(u)))
    return True

def _pick_member(tf, name):
    """从 tar 中挑出与目标同名（或唯一）的常规文件成员。"""
    try:
        members = [m for m in tf.getmembers() if m.isfile()]
    except Exception:
        return None
    if not members:
        return None
    base = os.path.basename(name)
    for m in members:
        if os.path.basename(m.name) == base:
            return m
    return members[0] if len(members) == 1 else members[0]

def wait_file(d, name, timeout=40):
    """等待下载落盘。微盘 /transfer/batchdown 返回的是 POSIX tar 包（内含真实文件）。
    返回解包后的真实文件绝对路径。"""
    t0 = time.time()
    seen = set(os.listdir(DL))
    while time.time() - t0 < timeout:
        cur = set(os.listdir(DL))
        new = [f for f in (cur - seen) if os.path.getsize(os.path.join(DL, f)) > 0]
        for f in new:
            p = os.path.join(DL, f)
            if f.endswith(".tar"):
                try:
                    with tarfile.open(p) as tf:
                        m = _pick_member(tf, name)
                        if m is None:
                            continue
                        base = os.path.basename(m.name) or (os.path.splitext(os.path.basename(name))[0] + ".bin")
                        out = os.path.join(DL_STAGING, base)
                        with tf.extractfile(m) as src, open(out, "wb") as dst:
                            dst.write(src.read())
                        if os.path.getsize(out) > 0:
                            try: os.remove(p)
                            except OSError: pass
                            return out
                except Exception as e:
                    log(f"    解包失败 {f}: {e}")
            elif f.endswith((".pdf", ".docx", ".doc", ".xlsx", ".xls", ".ppt", ".pptx", ".zip")):
                if os.path.getmtime(p) > t0 - 5:
                    return p
        time.sleep(1)
    return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=10)
    ap.add_argument("--prefix", default=None)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true", help="跳过 UNBLOCKED.flag 检查（仅限人工确认）")
    ap.add_argument("--resume", action="store_true", help="跳过已暂存的同名文件（断点续传）")
    ap.add_argument("--gap-min", type=float, default=None)
    ap.add_argument("--gap-max", type=float, default=None)
    args = ap.parse_args()
    # —— 单实例锁：同一时刻只允许一个续传器在跑（禁并发，防风控叠加）——
    lock_fh = open(LOCK, "w")
    try:
        fcntl.flock(lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log(f"已有实例在跑（锁 {LOCK}），本进程退出，禁止并发。")
        return 3
    lock_fh.write(str(os.getpid())); lock_fh.flush()

    # 修 GAP 局部变量 bug：不污染模块常量，缺省回落到保守默认
    gap_min = args.gap_min if args.gap_min is not None else GAP_MIN
    gap_max = args.gap_max if args.gap_max is not None else GAP_MAX
    if gap_min > gap_max: gap_min, gap_max = gap_max, gap_min

    if not args.force and not os.path.exists(FLAG):
        log("拒绝启动：probe/UNBLOCKED.flag 不存在（探针未实测 ret=0）。先看 probe/probe.log。")
        return 2
    log(f"启动小批量续传 batch={args.batch} prefix={args.prefix or 'ALL'} limit={args.limit or '∞'}")

    man = json.load(open(MANIFEST))
    files = [i for i in man["items"] if not i.get("is_dir") and i.get("file_id")]
    if args.prefix: files = [f for f in files if f["path"].startswith(args.prefix)]
    seen = set(); uniq = []
    for f in files:
        if f["file_id"] in seen: continue
        seen.add(f["file_id"]); uniq.append(f)
    files = uniq
    if args.limit > 0: files = files[:args.limit]
    if args.resume:
        staged = set(os.path.basename(f) for f in os.listdir(DL_STAGING)
                     if os.path.getsize(os.path.join(DL_STAGING, f)) > 0)
        before = len(files)
        files = [f for f in files if os.path.basename(f["name"]) not in staged]
        log(f"--resume：跳过已暂存 {before - len(files)} 个，剩 {len(files)} 个")
    log(f"目标 {len(files)} 个唯一文件")

    status = {}
    if os.path.exists(STATUS):
        try: status = json.load(open(STATUS))
        except Exception: status = {}

    d = Driver()
    ok = fail = 0; backoff_until = 0
    try:
        for idx, f in enumerate(files):
            key = f["path"]
            st = status.get(key, {})
            if st.get("status") == "ok" and os.path.exists(st.get("local", "")):
                ok += 1; continue
            if time.time() < backoff_until:
                time.sleep(min(60, backoff_until - time.time()))
            r = batch_down(d, f["file_id"])
            ret = r.get("ret")
            if ret != 0:
                bo = random.randint(*BACKOFF)
                backoff_until = time.time() + bo
                log(f"  [{idx+1}] fid={f['file_id'][-12:]} ret={ret} → 退避 {bo}s")
                status[key] = {"status": "blocked", "ret": ret}
                if ret in (-28092, -9410, -20003):
                    log("  连续风控，建议停跑等探针；本批终止")
                    break
                continue
            urls = r.get("url_items") or ([{"url": r.get("url"), "cookie_name": r.get("cookie_name"), "cookie_value": r.get("cookie_value")}] if r.get("url") else [])
            if not urls:
                log(f"  [{idx+1}] ret=0 但无 url，记 failed"); fail += 1; continue
            item = urls[0]
            trigger_download(d, item.get("url", ""), item.get("cookie_name"), item.get("cookie_value"))
            got = wait_file(d, f["name"])
            if got:
                try:
                    h = md5(got)
                    status[key] = {"status": "ok", "local": got, "md5": h, "size": os.path.getsize(got)}
                    ok += 1
                    log(f"  [{idx+1}/{len(files)}] OK {f['name'][:40]} → {os.path.basename(got)}")
                except Exception as e:
                    status[key] = {"status": "failed", "reason": str(e)[:120]}; fail += 1
            else:
                status[key] = {"status": "failed", "reason": "no_file"}; fail += 1
            if (idx + 1) % 15 == 0:
                json.dump(status, open(STATUS, "w"), ensure_ascii=False)
                log(f"  progress {idx+1}/{len(files)} ok={ok} fail={fail}")
            time.sleep(random.uniform(gap_min, gap_max))
    finally:
        json.dump(status, open(STATUS, "w"), ensure_ascii=False)
        d.close()
        log(f"=== 结束 ok={ok} fail={fail} ===")
    return 0

if __name__ == "__main__":
    sys.exit(main())
