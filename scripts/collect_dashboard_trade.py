"""Bounded official Census state exports snapshots; credentials never persisted."""
import json,os,time,hashlib
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError

def collect(root):
    root=Path(root);folder=root/'runtime/dashboard_sources/trade';folder.mkdir(parents=True,exist_ok=True)
    key=os.environ.get('CENSUS_API_KEY','')
    if not key and (root/'.env').exists():
        for line in (root/'.env').read_text(encoding='utf-8-sig').splitlines():
            if line.startswith('CENSUS_API_KEY='):key=line.split('=',1)[1].strip().strip('\"\'')
    if not key:raise ValueError('Existing Census API key unavailable')
    report=[]
    for state in ('WA','OR','ID','WY','MT','AK','CA'):
        for country in ('0000','5800'):
            p=folder/(state+'_'+country+'.json')
            public='https://api.census.gov/data/timeseries/intltrade/exports/statehs?'+urlencode({'get':'ALL_VAL_MO,CTY_NAME','STATE':state,**({'CTY_CODE':country} if country!='0000' else {}),'time':'from 2024-01 to 2026-10'})
            try:
                if p.exists():raw=p.read_bytes()
                else:
                    with urlopen(Request(public+'&'+urlencode({'key':key}),headers={'User-Agent':'KOTRA dashboard research'}),timeout=45) as r:raw=r.read(4000000)
                rows=json.loads(raw)
                if not isinstance(rows,list) or not rows or not isinstance(rows[0],list) or 'ALL_VAL_MO' not in rows[0]:raise ValueError('Unexpected Census response')
                p.write_bytes(raw);meta={'source_url':public,'sha256':hashlib.sha256(raw).hexdigest(),'state':state,'country':country,'rows':len(rows)-1}
                p.with_suffix('.meta.json').write_text(json.dumps(meta,indent=2),encoding='utf8');report.append(meta)
            except HTTPError as e:
                report.append({'state':state,'country':country,'error':'HTTP '+str(e.code)})
                if e.code in (403,429):break
            except Exception as e:report.append({'state':state,'country':country,'error_type':type(e).__name__})
            time.sleep(.3)
        if report and report[-1].get('error') in ('HTTP 403','HTTP 429'):break
    (folder/'collection_report.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps({'snapshots':sum('sha256'in r for r in report),'attempts':len(report)}))

if __name__=='__main__':collect(Path.cwd())
