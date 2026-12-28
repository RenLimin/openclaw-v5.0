# -*- coding: utf-8 -*-
"""TCaptcha 高保真 solver v2: 热身熵 + 过冲回拨轨迹 + verify 响应抓取"""
import json,urllib.request,websocket,time,base64,io,os,math,random,sys
import numpy as np, cv2
from PIL import Image
CDP="http://127.0.0.1:18800"
DL="/tmp/webdisk_kb_staging/downloads/captcha_test"
os.makedirs(DL,exist_ok=True)
random.seed(time.time_ns()&0xffffffff)

def T():return json.load(urllib.request.urlopen(CDP+"/json"))
class W:
    def __init__(s,u):s.ws=websocket.create_connection(u,suppress_origin=True,max_size=None);s.m=0
    def cmd(s,m,p=None,t=40):
        s.m+=1;s.ws.send(json.dumps({"id":s.m,"method":m,"params":p or {}}));s.ws.settimeout(t)
        while True:
            r=json.loads(s.ws.recv())
            if r.get("id")==s.m:return r
    def ev(s,e,t=40):
        r=s.cmd("Runtime.evaluate",{"returnByValue":True,"awaitPromise":True,"expression":e},t)
        return r.get("result",{}).get("result",{}).get("value")
    def close(s):s.ws.close()

def cap_target():
    c=[t for t in T() if t["type"]=="iframe" and "captcha.gtimg.com" in t["url"]]
    return c[0] if c else None

def page_target():
    return [t for t in T() if t["type"]=="page" and "drive.weixin" in t["url"]][0]

# ---------- 缺口识别 ----------
def detect(cap):
    cw=W(cap["webSocketDebuggerUrl"]);cw.cmd("Runtime.enable")
    js=r"""(async function(){
      var pieces=[];
      document.querySelectorAll('.tc-fg-item').forEach(function(e){var r=e.getBoundingClientRect();var cs=getComputedStyle(e);if(cs.backgroundImage!=='none'&&r.width>40&&r.width<90&&r.height>40&&r.height<90){pieces.push({left:parseFloat(e.style.left),top:parseFloat(e.style.top),pos:cs.backgroundPosition,size:cs.backgroundSize,w:r.width,h:r.height,url:cs.backgroundImage.replace(/^url\("?|"?\)$/g,'')});}});
      var bgEl=document.querySelector('#slideBg');var bgCs=getComputedStyle(bgEl);var bgR=bgEl.getBoundingClientRect();
      var p=pieces[0];if(!p)return JSON.stringify({err:'no-piece'});
      async function b64(x){var r=await fetch(x);var b=await r.blob();return await new Promise(res=>{var f=new FileReader();f.onload=()=>res(f.result);f.readAsDataURL(b);});}
      return JSON.stringify({bg:await b64(bgCs.backgroundImage.replace(/^url\("?|"?\)$/g,'')),bgW:bgR.width,piece:p,pieceImg:await b64(p.url)});
    })()"""
    o=json.loads(cw.ev(js,60));cw.close()
    if o.get("err"):return None,o["err"]
    def dec(d):return np.asarray(Image.open(io.BytesIO(base64.b64decode(d.split(",",1)[1]))).convert("RGBA"))
    bga=dec(o["bg"]);sprite=dec(o["pieceImg"])
    px,py=[float(v) for v in o["piece"]["pos"].replace("px","").split()]
    sx,sy=[float(v) for v in o["piece"]["size"].replace("px","").split()]
    kx=sprite.shape[1]/sx
    cx0,cy0=round(-px*kx),round(-py*kx); cwp,chp=round(o["piece"]["w"]*kx),round(o["piece"]["h"]*kx)
    tmpl=sprite[cy0:cy0+chp,cx0:cx0+cwp]
    mask=(tmpl[:,:,3]>128).astype(np.uint8)*255
    if int((mask>0).sum())<500:return None,"weak-mask"
    # 关键：缺口所在行 = piece.top(相对背景图) × 缩放；只在该 y 带 + 排除左侧拼图源区 匹配
    bgr=cv2.cvtColor(bga,cv2.COLOR_RGBA2BGR)
    scale=bga.shape[1]/o["bgW"]
    gy=int(round(o["piece"]["top"]*scale))
    x0=int(bga.shape[1]*0.20)
    res1=cv2.matchTemplate(bgr,cv2.cvtColor(tmpl,cv2.COLOR_RGBA2BGR),cv2.TM_CCOEFF_NORMED,mask=mask)
    band=np.full_like(res1,-1.0)
    yA=max(0,gy-10);yB=min(res1.shape[0],gy+10)
    band[yA:yB,x0:]=res1[yA:yB,x0:]
    _,s1,_,l1=cv2.minMaxLoc(band)
    # 边缘法作为次选（同样 y 带）
    medge=cv2.Canny(mask,80,200)
    bgedge=cv2.Canny(cv2.GaussianBlur(cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY),(5,5),0),40,120)
    res2=cv2.matchTemplate(bgedge,medge,cv2.TM_CCOEFF_NORMED)
    band2=np.full_like(res2,-1.0);band2[yA:yB,x0:]=res2[yA:yB,x0:]
    _,s2,_,l2=cv2.minMaxLoc(band2)
    gx=l1[0]
    # piece.left 相对背景图原点；缺口 gx/scale 同为背景图坐标 → drag=差值，无 +10
    drag=gx/scale-o["piece"]["left"]
    return {"drag":drag,"s1":s1,"s2":s2,"x1":l1[0],"x2":l2[0],"gy":gy},None

# ---------- 弹层/手柄 ----------
def frame_box(pg):
    v=pg.ev(r"""(function(){var w=document.querySelector('.tcaptcha-transform');if(!w)return null;var i=w.querySelector('iframe');if(!i)return null;var r=i.getBoundingClientRect();return JSON.stringify({x:r.x,y:r.y,w:r.width,h:r.height,op:+getComputedStyle(w).opacity,vis:r.width>0});})()""")
    if not v:return None
    j=json.loads(v)
    return j if (j["op"]>0.5 and j["vis"]) else None

# ---------- verify 网络抓取（iframe target） ----------
class NetCap:
    def __init__(s,cap):
        s.ws=websocket.create_connection(cap["webSocketDebuggerUrl"],suppress_origin=True,max_size=None);s.m=0;s.buf=[]
        s.cmd("Runtime.enable");s.cmd("Network.enable")
    def cmd(s,m,p=None,t=20):
        s.m+=1;s.ws.send(json.dumps({"id":s.m,"method":m,"params":p or {}}));s.ws.settimeout(t)
        while True:
            r=json.loads(s.ws.recv())
            if r.get("id")==s.m:return r
    def drain(s,deadline,want=("cap_union_new_verify","verify","prehandle")):
        out=[];s.ws.settimeout(0.5)
        while time.time()<deadline:
            try:r=json.loads(s.ws.recv())
            except:continue
            if r.get("method")=="Network.responseReceived":
                u=r["params"]["response"]["url"]
                if any(w in u for w in want) and "static" not in u:
                    rid=r["params"]["requestId"]
                    time.sleep(0.3)
                    try:
                        b=s.cmd("Network.getResponseBody",{"requestId":rid},5).get("result",{}).get("body","")
                    except Exception as e:b=f"<body err {e}>"
                    out.append((u[:150],b[:400]))
        return out
    def close(s):s.ws.close()

# ---------- 拟人轨迹 ----------
def human_drag(pg,hx,hy,drag,box=None):
    def move(x,y,bs=0):pg.cmd("Input.dispatchMouseEvent",{"type":"mouseMoved","x":round(x,2),"y":round(y,2),"button":"none","buttons":bs,"pointerType":"mouse"},8)
    def press(x,y):pg.cmd("Input.dispatchMouseEvent",{"type":"mousePressed","x":round(x,2),"y":round(y,2),"button":"left","buttons":1,"clickCount":1,"pointerType":"mouse"},8)
    def release(x,y):pg.cmd("Input.dispatchMouseEvent",{"type":"mouseReleased","x":round(x,2),"y":round(y,2),"button":"left","buttons":0,"clickCount":1,"pointerType":"mouse"},8)
    # 弹层图像区坐标（热身必须在弹层内，验证码才采集为有效轨迹）
    bx=box["x"];by=box["y"];bw=box.get("w",360);bh=box.get("h",360)
    # 1) 热身：从图像区右上 -> 缺口附近 -> 沿图像区蛇形游走 -> 回到手柄
    cx0=bx+bw*random.uniform(0.62,0.8); cy0=by+bh*random.uniform(0.18,0.3)
    move(cx0,cy0);time.sleep(random.uniform(0.15,0.35))
    # 游走到拼图块上方区域（手柄正上方），带自然弧线
    for i in range(1,22):
        p=i/21
        x=cx0+(hx-cx0)*p+math.sin(p*math.pi*2)*10+random.uniform(-3,3)
        y=cy0+(hy-cy0)*p-math.sin(p*math.pi)*30+random.uniform(-3,3)
        # 夹在弹层内
        x=min(max(x,bx+8),bx+bw-8);y=min(max(y,by+8),by+bh-8)
        move(x,y);time.sleep(random.uniform(0.018,0.055))
    # 悬停在手柄上（几次微抖，制造停顿）
    for _ in range(random.randint(3,6)):
        move(hx+random.uniform(-1.2,1.2),hy+random.uniform(-1.2,1.2));time.sleep(random.uniform(0.04,0.12))
    time.sleep(random.uniform(0.18,0.4))
    press(hx,hy)
    time.sleep(random.uniform(0.12,0.26))  # 按下后人类会顿一下
    # 2) 拖动：ease-out，点数加密，前段微加速后段减速
    total=random.uniform(1.0,1.6)
    t0=time.time()
    while True:
        t=(time.time()-t0)/total
        if t>=1:break
        e=1-(1-t)**3
        # 人类主拖轨迹几乎水平，y 漂移很小且低频
        wob=math.sin(t*math.pi*2.3)*0.8+random.uniform(-0.5,0.5)
        move(hx+drag*e+wob, hy+math.sin(t*math.pi)*1.2+random.uniform(-0.4,0.4),1)
        time.sleep(random.uniform(0.010,0.024))
    # 3) 轻微过冲
    overshoot=random.uniform(2.5,6.0)
    move(hx+drag+overshoot,hy+random.uniform(-0.6,0.6),1);time.sleep(random.uniform(0.08,0.16))
    # 4) 回拨到目标
    move(hx+drag+random.uniform(0.5,1.4),hy+random.uniform(-0.5,0.5),1);time.sleep(random.uniform(0.06,0.13))
    move(hx+drag,hy+random.uniform(-0.4,0.4),1)
    # 5) 落点微抖 + 停留对齐
    for _ in range(random.randint(3,5)):
        move(hx+drag+random.uniform(-0.5,0.5),hy+random.uniform(-0.5,0.5),1);time.sleep(random.uniform(0.03,0.09))
    time.sleep(random.uniform(0.2,0.4))
    release(hx+drag,hy)

def result_text():
    c=cap_target()
    if not c:return "GONE"
    w=W(c["webSocketDebuggerUrl"]);w.cmd("Runtime.enable")
    t=w.ev("document.body.innerText.replace(/\\s+/g,' ').slice(0,150)") or ""
    w.close();return t

def refresh():
    c=cap_target()
    if not c:return
    w=W(c["webSocketDebuggerUrl"]);w.cmd("Runtime.enable")
    w.ev(r"""(function(){var b=document.querySelector('.tc-action-icon.tc-refresh,[class*=refresh]');if(b){b.click();return 1;}return 0;})()""")
    w.close();time.sleep(random.uniform(1.8,2.6))

def main():
    pg=W(page_target()["webSocketDebuggerUrl"])
    pg.cmd("Runtime.enable");pg.cmd("Page.enable");pg.cmd("Input.enable")
    pg.cmd("Browser.setDownloadBehavior",{"behavior":"allow","downloadPath":DL,"eventsEnabled":True})
    attempt=0
    while attempt<6:
        box=frame_box(pg)
        if not box:
            print("验证码弹层已关闭（可能已通过）");break
        cap=cap_target()
        if not cap:
            print("iframe 消失（可能已通过）");break
        r,err=detect(cap)
        if err:
            print(f"[{attempt}] detect {err}，换图");refresh();attempt+=1;continue
        drag=r["drag"]
        print(f"[{attempt}] drag={drag:.1f} ccoeff={r['s1']:.3f} edge={r['s2']:.3f} x1={r['x1']} x2={r['x2']}",flush=True)
        if drag<30 or drag>300:
            print("   drag 越界，换图");refresh();attempt+=1;continue
        # 手柄在 iframe 内的位置：旧脚本实测 (66,292)，按弹层尺寸兜底
        hx=box["x"]+66; hy=box["y"]+293   # iframe 内实测手柄中心
        nc=NetCap(cap)
        human_drag(pg,hx,hy,drag,box=box)
        outs=nc.drain(time.time()+4.0)
        nc.close()
        for u,b in outs:
            print("   NET",u);print("     ->",b)
        time.sleep(1.2)
        t=result_text()
        print("   文案:",t[:80],flush=True)
        if t=="GONE":
            print("=== iframe 关闭，判定通过 ===");break
        if any(k in t for k in ["验证成功","通过验证","成功"]):
            print("=== 文案成功 ===");time.sleep(1.0)
            if not cap_target():print("=== 确认 iframe 关闭 ===");break
        attempt+=1
        if attempt<6:
            time.sleep(random.uniform(2.0,4.0));refresh()
    pg.close()
    print("落地:",sorted(os.listdir(DL)))
main()
