# -*- coding: utf-8 -*-
import json,urllib.request,websocket,base64,io
import numpy as np, cv2
from PIL import Image, ImageDraw
CDP="http://127.0.0.1:18800"
ts=json.load(urllib.request.urlopen(CDP+"/json"))
cap=[t for t in ts if t["type"]=="iframe" and "captcha.gtimg.com" in t["url"]][0]
ws=websocket.create_connection(cap["webSocketDebuggerUrl"],suppress_origin=True);m=0
def cmd(me,p=None,t=60):
    global m;m+=1;ws.send(json.dumps({"id":m,"method":me,"params":p or {}}));ws.settimeout(t)
    while True:
        r=json.loads(ws.recv())
        if r.get("id")==m:return r
cmd("Runtime.enable")
js=r"""(async function(){
 var piece=null;
 document.querySelectorAll('.tc-fg-item').forEach(function(e){var r=e.getBoundingClientRect();var cs=getComputedStyle(e);if(cs.backgroundImage!=='none'&&r.width>40&&r.width<90&&r.height>40&&r.height<90){piece={left:parseFloat(e.style.left),top:parseFloat(e.style.top),pos:cs.backgroundPosition,size:cs.backgroundSize,w:r.width,h:r.height,url:cs.backgroundImage.replace(/^url\("?|"?\)$/g,'')};}});
 var bgEl=document.querySelector('#slideBg');var bgCs=getComputedStyle(bgEl);var bgR=bgEl.getBoundingClientRect();
 async function b64(x){var r=await fetch(x);var b=await r.blob();return await new Promise(res=>{var f=new FileReader();f.onload=()=>res(f.result);f.readAsDataURL(b);});}
 return JSON.stringify({bg:await b64(bgCs.backgroundImage.replace(/^url\("?|"?\)$/g,'')),bgW:bgR.width,bgH:bgR.height,piece:piece,pieceImg:await b64(piece.url)});
})()"""
o=json.loads(cmd("Runtime.evaluate",{"returnByValue":True,"awaitPromise":True,"expression":js})["result"]["result"]["value"])
ws.close()
def dec(d):return np.asarray(Image.open(io.BytesIO(base64.b64decode(d.split(",",1)[1]))).convert("RGBA"))
bga=dec(o["bg"]);sprite=dec(o["pieceImg"])
np.save("/tmp/f_bg.npy",bga);np.save("/tmp/f_sp.npy",sprite);json.dump(o,open("/tmp/f_meta.json","w"))
px,py=[float(v) for v in o["piece"]["pos"].replace("px","").split()]
sx,sy=[float(v) for v in o["piece"]["size"].replace("px","").split()]
kx=sprite.shape[1]/sx;ky=sprite.shape[0]/sy
cx0,cy0,cwp,chp=round(-px*kx),round(-py*ky),round(o["piece"]["w"]*kx),round(o["piece"]["h"]*kx)
tmpl=sprite[cy0:cy0+chp,cx0:cx0+cwp]
np.save("/tmp/f_tmpl.npy",tmpl)
# 正确 y：缺口顶 = piece.top(相对bg) * kx
gap_y=round(o["piece"]["top"]*kx)
print("piece css left",o["piece"]["left"],"top",o["piece"]["top"],"-> gap img y",gap_y,"cwp",cwp)
bgr=cv2.cvtColor(bga,cv2.COLOR_RGBA2BGR)
mask=(tmpl[:,:,3]>128).astype(np.uint8)*255
# 全图 CCOEFF
r=cv2.matchTemplate(bgr,cv2.cvtColor(tmpl,cv2.COLOR_RGBA2BGR),cv2.TM_CCOEFF_NORMED,mask=mask)
r[:,:140]=-1
_,s,_,loc=cv2.minMaxLoc(r)
print("full ccoeff",loc,round(s,3))
# 正确 y 带约束 ±10
rb=r.copy();rb[:gap_y-10,:]=-1;rb[gap_y+10:,:]=-1;rb[:,:140]=-1
_,s2,_,loc2=cv2.minMaxLoc(rb)
print("yband ccoeff",loc2,round(s2,3))
# 可视化：背景 + 全图(红) + yband(绿)
img=Image.fromarray(bga).convert("RGB");d=ImageDraw.Draw(img)
d.rectangle([loc[0],loc[1],loc[0]+cwp,loc[1]+chp],outline=(255,0,0),width=6)
d.rectangle([loc2[0],loc2[1],loc2[0]+cwp,loc2[1]+chp],outline=(0,255,0),width=4)
for xx in range(0,bga.shape[1],50):
    d.line([(xx,0),(xx,12)],fill=(255,255,0),width=1);d.text((xx+2,14),str(xx),fill=(255,200,0))
img.save("/tmp/f_match.png")
# 拼图块
Image.fromarray(tmpl).save("/tmp/f_piece.png")
print("saved", bga.shape)
