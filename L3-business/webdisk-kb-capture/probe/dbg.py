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
recs=[]
for p in glob.glob(ROOT+'/probe/*_archived.json'):
    d=json.load(open(p))
    r=d if isinstance(d,list) else d.get('rows',[])
    tar=d.get('tar') if isinstance(d,dict) else None
    for x in r:
        if isinstance(x,dict) and x.get('fid'): recs.append([p,x,tar])
by=collections.defaultdict(list)
for p,x,tar in recs:
    if x.get('stored_as'): by[x['stored_as']].append((p,x,tar))
conf={k:v for k,v in by.items() if len({x['md5'] for _,x,_ in v})>1}
changed=set(); miss=0
for store,rs in conf.items():
    for p,x,tar in rs:
        key=(x.get('basename') or x.get('name'),x['size'],x['md5'])
        data=load_tar(tar).get(key)
        if data is None:
            for _,_,t2 in rs:
                if not t2: continue
                data=load_tar(t2).get(key)
                if data is not None: break
        if data is None: miss+=1; print("  MISS",store,x['fid'][-8:]); continue
        base,ext=os.path.splitext(store)
        ns=f"{base}__{x['fid'][-8:]}{ext or ''}"
        if not os.path.exists(os.path.join(FILES,ns)): open(os.path.join(FILES,ns),'wb').write(data)
        x['stored_as']=ns; changed.add(p)
print("changed files:",len(changed),"miss:",miss)
for p in sorted(changed):
    json.dump(json.load(open(p)),open(p,'w'),ensure_ascii=False,indent=1)
    # 验证
    d=json.load(open(p))
    r=d if isinstance(d,list) else d.get('rows',[])
    print("  写回",os.path.basename(p),"含__的记录:",sum(1 for x in r if '__' in (x.get('stored_as') or '')))
