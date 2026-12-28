#!/usr/bin/env python3
import json,glob,os,tarfile,hashlib,collections,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DL='/tmp/openclaw/downloads'
FILES=os.path.join(ROOT,'downloads/files')
def rows_of(p):
    d=json.load(open(p))
    return (d if isinstance(d,list) else d.get('rows',[])), d
# 收集所有归档记录（含文件）
recs=[]
for p in glob.glob(os.path.join(ROOT,'probe/*_archived.json')):
    r,_=rows_of(p)
    for x in r:
        if isinstance(x,dict) and x.get('fid'):
            recs.append({'file':p,'fid':x['fid'],'basename':x.get('basename') or x.get('name'),
                         'size':x.get('size'),'md5':x.get('md5'),'stored_as':x.get('stored_as'),
                         'tar':x.get('tar') or (json.load(open(p)).get('tar') if isinstance(json.load(open(p)),dict) else None),
                         'row':x})
by_store=collections.defaultdict(list)
for r in recs:
    if r['stored_as']: by_store[r['stored_as']].append(r)
conf={k:v for k,v in by_store.items() if len({x['md5'] for x in v})>1}
print("冲突组:",len(conf))
# 预建 tar 成员索引: tar -> {(basename,size,md5): bytes}
tarcache={}
def load_tar(t):
    if t in tarcache: return tarcache[t]
    path=os.path.join(DL,t)
    idx={}
    if os.path.exists(path):
        try:
            tf=tarfile.open(path)
            for m in tf.getmembers():
                if m.isfile():
                    d=tf.extractfile(m).read()
                    idx[(os.path.basename(m.name),len(d),hashlib.md5(d).hexdigest())]=d
        except Exception as e: print("  tar读取失败",t,e)
    tarcache[t]=idx; return idx
fixed=0; unresolved=[]
for store,rs in conf.items():
    for r in rs:
        key=(r['basename'],r['size'],r['md5'])
        data=None
        if r['tar']:
            data=load_tar(r['tar']).get(key)
        if data is None:
            # 全 tar 搜
            for t in {x['tar'] for x in rs if x['tar']}:
                data=load_tar(t).get(key)
                if data is not None: break
        if data is None:
            unresolved.append((store,r['file'],r['fid'][-8:],r['md5'][:8])); continue
        base,ext=os.path.splitext(store)
        newstore=f"{base}__{r['fid'][-8:]}{ext or ''}"
        open(os.path.join(FILES,newstore),'wb').write(data)
        r['row']['stored_as']=newstore
        r['stored_as']=newstore
        fixed+=1
print("已分离:",fixed," 未解决:",len(unresolved))
for u in unresolved: print("   未解决:",u)
# 写回
changed=set(r['file'] for rs in conf.values() for r in rs)
for p in changed:
    d=json.load(open(p))
    json.dump(d,open(p,'w'),ensure_ascii=False,indent=1)
print("写回文件数:",len(changed))
