#!/usr/bin/env python3
import json,glob,os,tarfile,hashlib,collections
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DL='/tmp/openclaw/downloads'; FILES=os.path.join(ROOT,'downloads/files')
def load(p):
    d=json.load(open(p))
    return d,(d if isinstance(d,list) else d.get('rows',[]))
recs=[]
for p in glob.glob(os.path.join(ROOT,'probe/*_archived.json')):
    d,r=load(p)
    tar=d.get('tar') if isinstance(d,dict) else None
    for x in r:
        if isinstance(x,dict) and x.get('fid'):
            recs.append({'p':p,'fid':x['fid'],'basename':x.get('basename') or x.get('name'),
                         'size':x.get('size'),'md5':x.get('md5'),'stored_as':x.get('stored_as'),'tar':tar,'row':x})
by=collections.defaultdict(list)
for r in recs:
    if r['stored_as']: by[r['stored_as']].append(r)
conf={k:v for k,v in by.items() if len({x['md5'] for x in v})>1}
# tar 索引
idx={}
def load_tar(t):
    if not t: return {}
    if t in idx: return idx[t]
    path=os.path.join(DL,t); out={}
    if os.path.exists(path):
        try:
            tf=tarfile.open(path)
            for m in tf.getmembers():
                if m.isfile():
                    d=tf.extractfile(m).read()
                    out[(os.path.basename(m.name),len(d),hashlib.md5(d).hexdigest())]=d
        except Exception as e: print("tar失败",t,e)
    idx[t]=out; return out
changed=set()
for store,rs in conf.items():
    for r in rs:
        key=(r['basename'],r['size'],r['md5'])
        data=load_tar(r['tar']).get(key)
        if data is None:
            for t in {x['tar'] for x in rs if x['tar']}:
                data=load_tar(t).get(key)
                if data is not None: break
        if data is None: print("  仍未解决:",store,r['fid'][-8:]); continue
        base,ext=os.path.splitext(store)
        ns=f"{base}__{r['fid'][-8:]}{ext or ''}"
        if not os.path.exists(os.path.join(FILES,ns)):
            open(os.path.join(FILES,ns),'wb').write(data)
        r['row']['stored_as']=ns
        changed.add(r['p'])
print("改写记录组:",len(conf),"写回文件:",len(changed))
for p in changed:
    json.dump(json.load(open(p)),open(p,'w'),ensure_ascii=False,indent=1)
