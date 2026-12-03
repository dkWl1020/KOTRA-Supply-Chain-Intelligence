"""Official-source event snapshots. No inferred business impacts or applicability."""
import argparse
import hashlib
import json
import math
import sqlite3
from contextlib import closing
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,urlopen

USGS='https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_week.geojson'
FR='https://www.federalregister.gov/api/v1/documents.json'
DDL='''CREATE TABLE IF NOT EXISTS official_events(id TEXT PRIMARY KEY,source TEXT NOT NULL,title TEXT NOT NULL,
 event_type TEXT NOT NULL,occurred_at TEXT,published_at TEXT,source_url TEXT NOT NULL,description TEXT,
 latitude REAL,longitude REAL,source_alert TEXT,source_sha256 TEXT NOT NULL,raw_ref TEXT NOT NULL,collected_at TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS collection_attempts(id INTEGER PRIMARY KEY,source TEXT,started_at TEXT,status TEXT,rows INTEGER,error TEXT);
 CREATE INDEX IF NOT EXISTS idx_official_events_date ON official_events(published_at,occurred_at);'''


def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def stamp(value):return datetime.fromtimestamp(value/1000,timezone.utc).isoformat(timespec='seconds')


def usgs_rows(data):
    if data.get('type')!='FeatureCollection' or not isinstance(data.get('features'),list):raise ValueError('Invalid USGS feed')
    rows=[]
    for f in data['features']:
        try:
            p=f['properties'];lon,lat=f['geometry']['coordinates'][:2]
            if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in (lon,lat)):continue
            if not((-180<=lon<=-129 and 50<=lat<=72)or(-125<=lon<=-104 and 36<=lat<=49.1)):continue
            url=p['url']
            if urlsplit(url).hostname!='earthquake.usgs.gov' or not url.startswith('https://'):raise ValueError('Invalid USGS event URL')
            rows.append(('USGS-'+str(f['id']),'USGS',str(p['title']),'earthquake',stamp(p['time']),stamp(p.get('updated') or p['time']),url,
              'USGS 지진 관측. 좌표 범위로 탐색한 자료이며 기업 피해·시설 중단·정확한 행정구역 배정을 뜻하지 않습니다.',lat,lon,p.get('alert')))
        except (KeyError,TypeError,IndexError):raise ValueError('Malformed USGS feature')
    return rows


def fr_rows(data):
    if not isinstance(data.get('results'),list):raise ValueError('Invalid Federal Register response')
    rows=[]
    for r in data['results']:
        url=r.get('html_url','')
        if urlsplit(url).hostname not in ('www.federalregister.gov','federalregister.gov') or not url.startswith('https://'):raise ValueError('Invalid Federal Register URL')
        rows.append(('FR-'+r['document_number'],'Federal Register',r['title'],r.get('type')or'regulation',None,r['publication_date'],url,
                     r.get('abstract')or'발표 원문에서 내용과 법적 효력·대상 범위를 확인하세요. 개별 기업 적용성은 확인되지 않았습니다.',None,None,None))
    return rows


def collect(database,raw_root,fetch=None):
    database=Path(database);raw_root=Path(raw_root);database.parent.mkdir(parents=True,exist_ok=True);raw_root.mkdir(parents=True,exist_ok=True)
    def network(url):
        with urlopen(Request(url,headers={'User-Agent':'KOTRA public source research'}),timeout=40) as response:raw=response.read(20000001)
        if len(raw)>20000000:raise ValueError('Source response too large')
        return raw
    fetch=fetch or network;start=(datetime.now(timezone.utc)-timedelta(days=90)).date().isoformat()
    sources=[('USGS',USGS,usgs_rows)]+[('Federal Register '+q,FR+'?'+urlencode({'per_page':100,'order':'newest','conditions[term]':q,'conditions[publication_date][gte]':start}),fr_rows) for q in ('tariff','semiconductor','port')]
    report={}
    with closing(sqlite3.connect(database,timeout=30)) as db:
        db.executescript(DDL)
        for name,url,parser in sources:
            at=now()
            try:
                raw=fetch(url);rows=parser(json.loads(raw));digest=hashlib.sha256(raw).hexdigest();path=raw_root/(digest+'.json')
                if not path.exists():path.write_bytes(raw)
                elif hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError('Raw hash mismatch')
                (raw_root/(digest+'.source.json')).write_text(json.dumps({'source_url':url,'sha256':digest,'collected_at':at}),encoding='utf8')
                with db:
                    db.executemany('INSERT OR REPLACE INTO official_events VALUES('+','.join('?' for _ in range(14))+')',[(*r,digest,str(path),at)for r in rows])
                    db.execute('INSERT INTO collection_attempts(source,started_at,status,rows)VALUES(?,?,?,?)',(name,at,'success',len(rows)))
                report[name]={'status':'success','rows':len(rows),'source_url':url,'scope':'source query snapshot; not exhaustive event coverage'}
            except Exception as exc:
                with db:db.execute('INSERT INTO collection_attempts(source,started_at,status,rows,error)VALUES(?,?,?,?,?)',(name,at,'failed',0,type(exc).__name__))
                report[name]={'status':'failed','error':type(exc).__name__,'existing_data_preserved':True}
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--db',default='runtime/events_v6.sqlite');parser.add_argument('--raw',default='runtime/events_v6_raw');parser.add_argument('--out',default='runtime/events_v6_collection.json');args=parser.parse_args()
    result=collect(args.db,args.raw);Path(args.out).write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result,indent=2))
    raise SystemExit(any(v['status']=='failed' for v in result.values()))
