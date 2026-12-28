#!/usr/bin/env python3
# 用法: python3 probe/advance.py <归档json(manual50x_archived.json)> [批次tag]
# 完成: 更新 status + acquired/remaining + 选下一批50个安全文档写入 manual50_targets.json
import json,os,sys
from collections import Counter
archf=sys.argv[1]
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import os.path as _osp
_HERE=_osp.dirname(_osp.abspath(__file__)); _ROOT=_osp.dirname(_HERE)
_cand=[_osp.join(_ROOT,'manifest/all_files_v6.json'),'/tmp/webdisk_kb_staging/manifest/all_files_v6.json']
MAN=next((c for c in _cand if _osp.exists(c)),_cand[0])
SP=_osp.join(_ROOT,'manifest/state/http_download_status.json')
if not _osp.exists(SP) and _osp.exists('/tmp/webdisk_kb_staging/manifest/http_download_status.json'):
    import shutil as _sh; _sh.copy('/tmp/webdisk_kb_staging/manifest/http_download_status.json',SP)
man=json.load(open(MAN))
fid2path={}
for it in man['items']:
    fid=it.get('file_id')
    if fid and not it.get('is_dir'): fid2path.setdefault(fid,it.get('path') or it.get('name'))
arch=json.load(open(archf))
st=json.load(open(SP)); base=os.path.join(ROOT,'downloads/files')
for r in arch['rows']:
    st[fid2path[r['fid']]]={'status':'ok','local':f"{base}/{r['stored_as']}",'md5':r['md5'],
        'size':r['size'],'file_id':r['fid'],'source_tar':arch['tar'],'batch':os.path.basename(archf).replace('_archived.json','')}
json.dump(st,open(SP,'w'),ensure_ascii=False,indent=1)
acq=set(json.load(open(os.path.join(ROOT,'probe/acquired_fids.json'))))
before=len(acq)
for r in arch['rows']: acq.add(r['fid'])
json.dump(sorted(acq),open(os.path.join(ROOT,'probe/acquired_fids.json'),'w'))
# 剩余用 remaining_fids.json 口径({fid,name,path})，保证有 fid 键
remaining=json.load(open(os.path.join(ROOT,'probe/remaining_fids.json')))
remaining=[r for r in remaining if r['fid'] not in acq]
json.dump(remaining,open(os.path.join(ROOT,'probe/remaining_fids.json'),'w'),ensure_ascii=False)
print(f"已取得 {len(acq)} (本批+{len(acq)-before}) | 剩余 {len(remaining)}/947 | status ok={sum(1 for v in st.values() if v.get('status')=='ok')}")
SAFE={'.doc','.docx','.xls','.xlsx','.ppt','.pptx','.pdf','.md','.txt','.csv','.json','.sh','.go','.mod','.py','.xml','.html','.htm'}
safe=[r for r in remaining if os.path.splitext(r['name'])[1].lower() in SAFE and not os.path.basename(r['name']).startswith('._')]
b=safe[:50]
if not b:
    print("无更多安全文档候选"); sys.exit(0)
print("剩余安全文档",len(safe),"| 下一批",len(b),"类型:",dict(Counter(os.path.splitext(r['name'])[1].lower() for r in b)))
json.dump({'targets':[r['fid'] for r in b],'names':{r['fid']:r['name'] for r in b}},
          open(os.path.join(ROOT,'probe/manual50_targets.json'),'w'),ensure_ascii=False)
d=json.load(open(os.path.join(ROOT,'probe/manual50_targets.json')))
assert len(d['targets'])>=1 and not (set(d['targets'])&acq), "targets校验失败"
print("下一批 targets 已写: 50, 与已取得重叠=0")
