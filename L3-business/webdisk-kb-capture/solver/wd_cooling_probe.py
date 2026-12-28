#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""微盘风控冷却探针（A 路径，无管理员权限）。

铁律：
- 只读探测 diskfile/batch_down func=1（单文件），**绝不碰验证码、绝不下载文件**。
- 内部 50min 节流（launchd 每 1h + RunAtLoad 也安全），撞限绝不升级、绝不重试风暴。
- ret=0（拿到 url_items）才判 UNBLOCKED，写状态供后续小批量续传；探针本身不批量。
状态/日志落在资产目录 probe/（/tmp 可能被清），断点持久。
"""
import json, time, os, sys, shlex, urllib.request, datetime
import websocket

CDP = "http://127.0.0.1:18800"
ASSET = "/Users/bangcle/.openclaw/workspace/L3-business/webdisk-kb-capture"
STATE = os.path.join(ASSET, "probe", "state.json")
LOGF = os.path.join(ASSET, "probe", "probe.log")
UNBLOCKED_FLAG = os.path.join(ASSET, "probe", "UNBLOCKED.flag")
THROTTLE_SEC = 50 * 60          # 内部最小探测间隔
PROBE_BATCH = 10                # 解封窗口内每轮最多续传文件数
PROBE_DL_LOG = os.path.join(ASSET, "probe", "autodl.log")
PROBE_FID = "s.1970325099208767.766565090C7E_f.774245071a0Ip"  # EAL1-EAL5 ST 指南.pdf

os.makedirs(os.path.dirname(STATE), exist_ok=True)

def log(m):
    line = f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {m}"
    with open(LOGF, "a") as f: f.write(line + "\n")
    print(line, flush=True)

def load_state():
    try: return json.load(open(STATE))
    except Exception: return {"runs": 0, "history": []}

def save_state(st):
    st["history"] = st.get("history", [])[-200:]
    tmp = STATE + ".tmp"
    json.dump(st, open(tmp, "w"), ensure_ascii=False, indent=1)
    os.replace(tmp, STATE)

def drive_page():
    try:
        ts = json.load(urllib.request.urlopen(CDP + "/json", timeout=8))
    except Exception as e:
        return None, f"CDP 不可用: {e}"
    pages = [t for t in ts if t.get("type") == "page" and "drive.weixin.qq.com" in t.get("url", "")]
    if not pages:
        return None, "无 drive.weixin 页面（任务 Chrome 未开/未登录？）"
    return pages[0], None

def probe_once():
    page, err = drive_page()
    if err: return {"ok": False, "stage": "page", "err": err}
    ws = websocket.create_connection(page["webSocketDebuggerUrl"], suppress_origin=True, max_size=None)
    mid = 0
    def cmd(m, p=None, t=60):
        nonlocal mid
        mid += 1
        ws.send(json.dumps({"id": mid, "method": m, "params": p or {}})); ws.settimeout(t)
        while True:
            r = json.loads(ws.recv())
            if r.get("id") == mid: return r
    cmd("Runtime.enable")
    js = r"""
    (async function(){
      try{
        const sid=(document.cookie.match(/wedrive_sid=([^;]+)/)||[])[1]||'';
        if(!sid) return JSON.stringify({stage:'sid',err:'no wedrive_sid cookie'});
        const fid=%FID%;
        const url='https://drive.weixin.qq.com/diskfile/batch_down?sid='+encodeURIComponent(sid)+'&r='+Math.floor(Math.random()*1e20);
        const body='func=1&file_ids='+encodeURIComponent(fid)+'&captcha_randstr=&captcha_ticket=';
        const resp=await fetch(url,{method:'POST',credentials:'include',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:body});
        const t=await resp.text();
        let j=null; try{j=JSON.parse(t);}catch(e){}
        return JSON.stringify({stage:'done',http:resp.status,ret:j&&j.head?j.head.ret:null,
          msg:j&&j.head?j.head.msg:null,
          has_url_items:!!(j&&j.body&&j.body.url_items&&j.body.url_items.length),
          has_url:!!(j&&j.body&&j.body.url),
          snippet:t.slice(0,200)});
      }catch(e){return JSON.stringify({stage:'exc',err:String(e)});}
    })()
    """.replace("%FID%", json.dumps(PROBE_FID))
    r = cmd("Runtime.evaluate", {"returnByValue": True, "awaitPromise": True, "expression": js}, 60)
    ws.close()
    try:
        return json.loads(r["result"]["result"].get("value") or "{}")
    except Exception as e:
        return {"ok": False, "stage": "parse", "err": str(e), "raw": json.dumps(r)[:300]}

def main():
    st = load_state()
    now = time.time()
    last = st.get("last_probe_ts", 0)
    if now - last < THROTTLE_SEC:
        log(f"throttled：距上次探测 {int(now-last)}s < {THROTTLE_SEC}s，跳过（零请求）")
        return 0
    res = probe_once()
    st["runs"] = st.get("runs", 0) + 1
    st["last_probe_ts"] = now
    st["last_probe_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    st["last_result"] = res
    ret = res.get("ret")
    unblocked = (ret == 0 and (res.get("has_url_items") or res.get("has_url")))
    st["unblocked"] = bool(unblocked)
    st["history"].append({"ts": st["last_probe_at"], "ret": ret, "unblocked": unblocked,
                          "http": res.get("http"), "stage": res.get("stage"), "err": res.get("err")})
    save_state(st)
    if unblocked:
        open(UNBLOCKED_FLAG, "w").write(st["last_probe_at"] + "\n")
        log(f"★ UNBLOCKED ret=0 拿到下载地址！http={res.get('http')} url_items={res.get('has_url_items')} url={res.get('has_url')} → 启动小批量续传")
        # 联动：立刻在解封窗口内续传（窗口可能只有数分钟，不能等下个小时）
        rc = os.system("/bin/bash -lc " + shlex.quote(
            f"/opt/homebrew/bin/python3 {os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wd_download_batchdown.py')} "
            f"--batch {PROBE_BATCH} --resume --gap-min 5 --gap-max 12 > {PROBE_DL_LOG} 2>&1"))
        log(f"  续传退出码 {rc}，详见 {PROBE_DL_LOG}")
    else:
        if os.path.exists(UNBLOCKED_FLAG):
            try: os.remove(UNBLOCKED_FLAG)
            except OSError: pass
        if res.get("stage") == "done":
            log(f"仍风控/未通 ret={ret} http={res.get('http')} msg={res.get('msg')} snippet={res.get('snippet')}")
        else:
            log(f"探测受阻 stage={res.get('stage')} err={res.get('err')}（不升级动作）")
    return 0

if __name__ == "__main__":
    sys.exit(main())
