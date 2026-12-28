#!/usr/bin/env python3
# 用法: python3 probe/archive_batch.py <tar> <specjson> <idx0> <out_archived.json> [batchtag]
import json,sys,os,hashlib,tarfile
from collections import defaultdict,deque,Counter
tar,spec,idx,outf=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4]
tag=sys.argv[5] if len(sys.argv)>5 else os.path.basename(outf).replace('_archived.json','')
d=json.load(open(spec))
b=d['small_batches'][idx] if 'small_batches' in d else d
fids=b['targets']; names=b['names']
tf=tarfile.open(tar); tms=[m for m in tf.getmembers() if m.isfile()]
mb=[m.name.split('/')[-1] for m in tms]
reqb=Counter(os.path.basename(names[f]) for f in fids); tarb=Counter(mb)
print("tar成员:",len(tms),"目标:",len(fids),"集合一致:",reqb==tarb)
print("扩展名:",dict(Counter(os.path.splitext(x)[1].lower() for x in mb)))
if reqb!=tarb:
    print("请求有tar无:",list(reqb-tarb)[:8]); print("tar有请求无:",list(tarb-reqb)[:8]); sys.exit(1)
queues=defaultdict(deque)
for i,x in enumerate(mb): queues[x].append(i)
rows=[];used=set()
for ri,fid in enumerate(fids):
    bn=os.path.basename(names[fid]); cand=[i for i in queues[bn] if i not in used]
    ti=cand[0]; used.add(ti)
    data=tf.extractfile(tms[ti]).read(); md5=hashlib.md5(data).hexdigest()
    dup=sum(1 for f2 in fids if os.path.basename(names[f2])==bn)
    safe=bn.replace('/','_'); apple=bn.startswith('._')
    storage=safe if (dup==1 and not apple) else f"{os.path.splitext(safe)[0]}__{fid[-8:]}{os.path.splitext(safe)[1]}"
    open(os.path.join('downloads/files',storage),'wb').write(data)
    rows.append({'fid':fid,'req_index':ri,'tar_index':ti,'basename':bn,'size':len(data),'md5':md5,'stored_as':storage,'apple_double':apple,'duplicate_name':dup>1})
tf.close()
assert len(used)==len(tms)==len(fids)
json.dump({'tar':os.path.basename(tar),'n_rows':len(rows),'rows':rows},open(outf,'w'),ensure_ascii=False,indent=1)
dn={k for k,v in Counter(os.path.basename(names[f]) for f in fids).items() if v>1}
print("重名组:",len(dn),"| 写",outf)
