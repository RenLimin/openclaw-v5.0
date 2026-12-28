#!/usr/bin/env python3
import json,glob,os,tarfile,hashlib,collections
ROOT='/Users/bangcle/.openclaw/workspace/L3-business/webdisk-kb-capture'
DL='/tmp/openclaw/downloads'; FILES=ROOT+'/downloads/files'
idx={}
def load_tar(t):
    if not t: return {}
    if t in idx: return idx[t]
    out={}; path=os.path.join(DL,t)
    if os.path.exists(path):
        try:
            tf=tarfile.open(path)
            for m in tf.getmembers():
                if m.isfile():
                    d=tf.extractfile(m).read()
                    out[(os.path.basename(m.name),len(d),hashlib.md5(d).hexdigest())]=d
        except Exception as e: print("tar err",t,e)
    idx[t]=out; return out
def getrows(d):
    return d if isinstance(d,list) else d.get('rows',[])
recs=[]
for p in glob.glob(ROOT+'/probe/*_archived.json'):
    d=json.load(open(p))
    tar=d.get('tar') if isinstance(d,dict) else None
    for x in getrows(d):
        if isinstance(x,dict) and x.get('fid'): recs.append([p,x,tar])
by=collections.defaultdict(list)
for p,x,tar in recs:
    if x.get('stored_as'): by[x['stored_as']].append((p,x,tar))
conf={k:v for k,v in by.items() if len({x['md5'] for _,x,_ in v})>1}
# 逐文件处理, 每文件独立 load->改->dump
touched=set(p for rs in conf.values() for p,_,_ in rs)
for p in touched:
    d=json.load(open(p)); rows=getrows(d); tar=d.get('tar') if isinstance(d,dict) else None
    n=0
    for x in rows:
        st=x.get('stored_as')
        if not st or st not in conf: continue
        key=(x.get('basename') or x.get('name'),x['size'],x['md5'])
        data=load_tar(tar).get(key)
        if data is None:
            for _,_,t2 in conf[st]:
                if not t2: continue
                data=load_tar(t2).get(key)
                if data is not None: break
        if data is None: continue
        base,ext=os.path.splitext(st)
        ns=f"{base}__{x['fid'][-8:]}{ext or ''}"
        fp=os.path.join(FILES,ns)
        if not os.path.exists(fp): open(fp,'wb').write(data)
        x['stored_as']=ns; n+=1
    if n:
        tmp=p+'.tmp'; json.dump(d,open(tmp,'w'),ensure_ascii=False,indent=1); os.replace(tmp,p)
        # 回读验证
        d2=json.load(open(p)); ok=sum(1 for x in getrows(d2) if x.get('stored_as','').startswith(os.path.splitext(st)[0]+'__'))
        print(f"  {os.path.basename(p)}: 改{n} 回读带后缀{ok}")
print("done")
