"""Bounded official-source snapshots; no SEC headers or operational DB writes."""
import hashlib,json,time
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from urllib.parse import urlsplit
from datetime import datetime,timezone

ROOT=Path(__file__).resolve().parents[1]
def collect(root=ROOT,source_ids=None):
    root=Path(root);reference=json.loads((root/'data/supply_chain_reference.json').read_text(encoding='utf8'))
    dest=root/'runtime/sc_sources';dest.mkdir(parents=True,exist_ok=True)
    blocked=set();rows=[]
    for source in reference['sources']:
        if source_ids and source['id'] not in source_ids:continue
        host=urlsplit(source['url']).hostname;meta=dest/(source['id']+'.json')
        if meta.exists():
            saved=json.loads(meta.read_text(encoding='utf8'))
            raw=dest/(saved.get('sha256','')+'.html')
            if saved.get('status')=='downloaded' and raw.exists() and hashlib.sha256(raw.read_bytes()).hexdigest()==saved['sha256']:
                rows.append(saved);continue
        row={'source_id':source['id'],'url':source['url'],'collected_at':datetime.now(timezone.utc).isoformat()}
        if host in blocked:row.update(status='host_blocked');rows.append(row);continue
        try:
            with urlopen(Request(source['url'],headers={'User-Agent':'KOTRA local public-source research/1.0'}),timeout=30) as response:
                payload=response.read(8_000_001)
                if len(payload)>8_000_000:raise ValueError('source size limit')
                digest=hashlib.sha256(payload).hexdigest();(dest/(digest+'.html')).write_bytes(payload)
                row.update(status='downloaded',http_status=response.status,sha256=digest,bytes=len(payload),resolved_url=response.url,content_type=response.headers.get('Content-Type'))
        except HTTPError as exc:
            row.update(status='http_error',http_status=exc.code)
            if exc.code in (403,429):blocked.add(host)
        except (URLError,TimeoutError,ValueError) as exc:row.update(status='failed',error_type=type(exc).__name__)
        meta.write_text(json.dumps(row,indent=2),encoding='utf8');rows.append(row);time.sleep(.3)
    all_rows=[]
    for meta in dest.glob('*.json'):
        if meta.name=='manifest.json':continue
        saved=json.loads(meta.read_text(encoding='utf8'))
        if isinstance(saved,dict)and saved.get('source_id'):all_rows.append(saved)
    (dest/'manifest.json').write_text(json.dumps(all_rows,indent=2),encoding='utf8')
    print(json.dumps({'sources':len(rows),'downloaded':sum(r['status']=='downloaded' for r in rows),'failures':[{'id':r['source_id'],'status':r['status']}for r in rows if r['status']!='downloaded']}))
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--ids',default='');args=parser.parse_args()
    collect(source_ids=set(args.ids.split(',')) if args.ids else None)
