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
# 先算出每个 (basename,md5) 应该改成什么名（只依赖 tar，确定性的）
# 遍历所有归档，收集冲突 basename 及其记录
recs=[]
for p in glob.glob(ROOT+'/probe/*_archived.json'):
    d=json.load(open(p)); rows=d if isinstance(d,list) else d.get('rows',[])
    tar=d.get('tar') if isinstance(d,dict) else None
    for x in rows:
        if isinstance(x,dict) and x.get('fid'):
            recs.append({'p':p,'tar':tar,'basename':x.get('basename') or x.get('name'),
                         'size':x['size'],'md5':x['md5'],'fid':x['fid'],'stored':x.get('stored_as')})
by=collections.defaultdict(list)
for r in recs:
    if r['stored']: by[r['stored']].append(r)
conf={k:v for k,v in by.items() if len({r['md5'] for r in v})>1}
# 生成映射 (basename,size,md5)->newname
mapping={}
for store,rs in conf.items():
    base,ext=os.path.splitext(store)
    for r in rs:
        ns=f"{base}__{r['fid'][-8:]}{ext or ''}"
        mapping[(r['basename'],r['size'],r['md5'])]=ns
        data=load_tar(r['tar']).get((r['basename'],r['size'],r['md5']))
        if data is None:
            for r2 in rs:
                if not r2['tar']: continue
                data=load_tar(r2['tar']).get((r['basename'],r['size'],r['md5']))
                if data is not None: break
        if data and not os.path.exists(os.path.join(FILES,ns)):
            open(os.path.join(FILES,ns),'wb').write(data)
print("映射条数:",len(mapping))
# 逐文件按 mapping 改行
touched=collections.Counter()
for p in set(r['p'] for rs in conf.values() for r in rs):
    d=json.load(open(p)); rows=d if isinstance(d,list) else d.get('rows',[])
    n=0
    for x in rows:
        key=(x.get('basename') or x.get('name'),x.get('size'),x.get('md5'))
        if key in mapping and x.get('stored_as')!=mapping[key]:
            x['stored_as']=mapping[key]; n+=1
    if n:
        tmp=p+'.tmp'; json.dump(d,open(tmp,'w'),ensure_ascii=False,indent=1); os.replace(tmp,p)
        d2=json.load(open(p)); rows2=d2 if isinstance(d2,list) else d2.get('rows',[])
        ok=sum(1 for x in rows2 if x.get('stored_as') in set(mapping.values()))
        print(f"  {os.path.basename(p)}: 改{n} 回读命中{ok}")
print("done")
