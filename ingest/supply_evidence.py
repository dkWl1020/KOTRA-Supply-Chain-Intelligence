"""Collect SEC Item 1 text and federal freight inventories; never infer trade edges."""
import argparse
from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.parse import urlsplit
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
from ingest.sec_business_enrichment import (_cik, _check_submission, latest_10k,
    extract_candidate, SEC_BASE, ARCHIVE)

DB = Path('runtime/epa_facility_candidates.sqlite')
ROOT = Path('runtime/phase13_raw')
LAYERS = {
    'port': ('https://services7.arcgis.com/n1YM8pTrFmm7L4hs/arcgis/rest/services/Principal_Ports/FeatureServer/0', 'USACE principal ports'),
    'rail': ('https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/NTAD_Intermodal_Freight_Facilities_Rail_TOFC_COFC/FeatureServer/0', 'BTS rail TOFC/COFC'),
    'air': ('https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/NTAD_Intermodal_Freight_Facilities_Air_to_Truck/FeatureServer/0', 'BTS air-to-truck'),
}
PATTERNS = {
    'products': re.compile(r'\b(?:products?|services?|manufactur(?:e|es|ing)|solutions)\b', re.I),
    'supply': re.compile(r'\b(?:suppliers?|supply chain|raw materials?|procurement|sourcing)\b', re.I),
    'customers': re.compile(r'\b(?:customers?|distributors?|clients?|sales channels?)\b', re.I),
    'logistics': re.compile(r'\b(?:logistics|freight|shipping|transportation|warehouses?|distribution centers?)\b', re.I),
}
DDL = '''CREATE TABLE IF NOT EXISTS phase13_sec_business (
 cik TEXT PRIMARY KEY, issuer_name TEXT NOT NULL, status TEXT NOT NULL,
 filing_url TEXT, filing_date TEXT, sha256 TEXT, collected_at TEXT NOT NULL,
 excerpt TEXT, error TEXT);
 CREATE TABLE IF NOT EXISTS phase13_sec_mentions (
 cik TEXT NOT NULL, category TEXT NOT NULL, ordinal INTEGER NOT NULL,
 excerpt TEXT NOT NULL, PRIMARY KEY(cik,category,ordinal));
 CREATE INDEX IF NOT EXISTS phase13_mentions_category ON phase13_sec_mentions(category,cik);
 CREATE TABLE IF NOT EXISTS phase13_freight (
 kind TEXT NOT NULL, object_id TEXT NOT NULL, name TEXT NOT NULL, state TEXT,
 longitude REAL, latitude REAL, attributes_json TEXT NOT NULL,
 source_url TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL, collected_at TEXT NOT NULL,
 PRIMARY KEY(kind,object_id));'''


def now(): return datetime.now(timezone.utc).isoformat()

def atomic(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
    temp.replace(path)


def connect(path, readonly=False):
    p = Path(path).resolve()
    if not p.is_file(): raise ValueError('Database missing: '+str(p))
    return sqlite3.connect(p.as_uri()+'?mode='+('ro' if readonly else 'rw'), uri=True, timeout=30)


class SecBlocked(RuntimeError): pass


@contextmanager
def collection_lock(database):
    """OS-backed lock; released on process death, unlike a stale PID sentinel."""
    path=Path(database).resolve().with_suffix('.supply.lock')
    with path.open('a+b') as handle:
        if path.stat().st_size==0:
            handle.write(b'0');handle.flush()
        handle.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            yield
        finally:
            handle.seek(0)
            if os.name=='nt':msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(handle.fileno(),fcntl.LOCK_UN)


class SourceRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(req.full_url).hostname in ('www.sec.gov', 'data.sec.gov'):
            if urlsplit(newurl).hostname not in ('www.sec.gov', 'data.sec.gov') or not newurl.startswith('https://'):
                raise ValueError('SEC redirect outside allowed source')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Fetcher:
    def __init__(self, agent, delay=.5, raw_root=None):
        self.agent = agent; self.delay = max(.5, delay); self.last = 0
        self.raw_root = Path(raw_root) if raw_root else None
    def __call__(self, url, max_bytes=32_000_000, sec=False):
        for attempt in range(3):
            if sec:
                time.sleep(max(0, self.last+self.delay-time.monotonic()))
                self.last = time.monotonic()
            try:
                if sec and urlsplit(url).hostname not in ('www.sec.gov','data.sec.gov'):
                    raise ValueError('Unexpected SEC host')
                headers={'User-Agent':self.agent if sec else 'KOTRA local public-data research', 'Accept-Encoding':'identity'}
                with build_opener(SourceRedirects()).open(Request(url, headers=headers), timeout=50) as r:
                    raw = r.read(max_bytes+1)
                if len(raw)>max_bytes: raise ValueError('Response too large')
                if sec and self.raw_root:
                    digest=hashlib.sha256(raw).hexdigest()
                    folder=self.raw_root/'objects'; folder.mkdir(parents=True,exist_ok=True)
                    target=folder/(digest+'.raw')
                    if not target.exists():
                        temp=target.with_suffix('.tmp');temp.write_bytes(raw);temp.replace(target)
                    elif hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
                        raise ValueError('Raw object hash mismatch')
                    atomic(folder/(digest+'.json'),{'source_url':url,'sha256':digest,'bytes':len(raw),'collected_at':now()})
                return raw
            except HTTPError as e:
                if sec and e.code in (403,429): raise SecBlocked('SEC access restricted; stop and resume later') from e
                if e.code not in (429,500,502,503,504) or attempt==2: raise
            except (URLError, TimeoutError, OSError):
                if attempt==2: raise
            time.sleep(2**(attempt+1))


def filing_url(cik, filing):
    return ARCHIVE.format(int(cik),filing['accession'].replace('-',''),filing['document'])


def valid_record(r, cik):
    return (r.get('cik')==cik and r.get('extraction_status')=='review_required'
        and isinstance(r.get('excerpt'),str) and 500<=len(r['excerpt'])<=100000
        and bool(re.fullmatch(r'https://www\.sec\.gov/Archives/edgar/data/'+str(int(cik))+r'/\d{18}/[A-Za-z0-9_.-]+',str(r.get('filing_url',''))))
        and bool(re.fullmatch(r'[a-f0-9]{64}',str(r.get('source_sha256','')))))


def mentions(text):
    # Exact source fragments, not asserted relations or product catalogue entries.
    pieces = re.split(r'(?<=[.!?])\s+|\n+', text)
    counts = Counter(); seen = set()
    for p in pieces:
        p = p.strip()
        if not 40<=len(p)<=1800: continue
        for category, pattern in PATTERNS.items():
            if counts[category]<40 and pattern.search(p) and (category,p) not in seen:
                seen.add((category,p)); counts[category]+=1
                yield category, counts[category], p


def store_sec(db, cik, name, record, status, error=None):
    excerpt = record.get('excerpt') if status=='text_candidate' else None
    with db:
        db.execute('INSERT OR REPLACE INTO phase13_sec_business VALUES (?,?,?,?,?,?,?,?,?)',
            (cik,name,status,record.get('filing_url'),record.get('filing_date'),record.get('source_sha256'),record.get('collected_at') or now(),excerpt,error))
        db.execute('DELETE FROM phase13_sec_mentions WHERE cik=?',(cik,))
        if excerpt: db.executemany('INSERT INTO phase13_sec_mentions VALUES (?,?,?,?)',[(cik,*x) for x in mentions(excerpt)])


def collect_sec(db, root, fetch, profile_cache, previous_cache):
    profiles = db.execute('SELECT cik,profile_json FROM company_sec_profiles ORDER BY cik').fetchall()
    counts=Counter(); stopped=False
    for i,(raw_cik,raw_profile) in enumerate(profiles,1):
        cik=_cik(raw_cik); name=str(json.loads(raw_profile).get('name') or cik)
        old=db.execute('SELECT status FROM phase13_sec_business WHERE cik=?',(cik,)).fetchone()
        if old and old[0] in ('text_candidate','no_recent_10k','not_found','ambiguous_boundaries','section_too_large','short_excerpt'):
            counts['reused']+=1
            if i%100==0: print('SEC',i,'/',len(profiles),dict(counts),flush=True)
            continue
        record={}; status='failed'; error=None
        try:
            for path in (root/'sec'/ (cik+'.json'), previous_cache/(cik+'.json')):
                if path.is_file():
                    candidate=json.loads(path.read_text(encoding='utf-8'))
                    if valid_record(candidate,cik): record=candidate; break
            if record: status='text_candidate'
            else:
                path=profile_cache/(cik+'.json')
                raw=path.read_bytes() if path.is_file() else fetch(SEC_BASE.format(cik),sec=True)
                filing=latest_10k(_check_submission(raw,cik))
                if not filing: status='no_recent_10k'
                else:
                    url=filing_url(cik,filing); raw=fetch(url,sec=True)
                    record={'cik':cik,'filing_url':url,'filing_date':filing['filing_date'],
                            'source_sha256':hashlib.sha256(raw).hexdigest(),'collected_at':now(),**extract_candidate(raw)}
                    if valid_record(record,cik): status='text_candidate'
                    else:
                        status=record['extraction_status']
                        if status=='review_required': status='short_excerpt'
                    atomic(root/'sec'/(cik+'.json'),record)
        except SecBlocked as e:
            print(str(e),flush=True); stopped=True; break
        except (OSError,ValueError,KeyError,TypeError) as e:
            error=type(e).__name__+': '+str(e)[:200]; status='failed'
        store_sec(db,cik,name,record,status,error); counts[status]+=1
        if i%100==0: print('SEC',i,'/',len(profiles),dict(counts),flush=True)
        if i%100==0:
            atomic(root/'sec_checkpoint.json',{'processed':i,'target':len(profiles),'attempt':dict(counts),'as_of':now()})
    known={_cik(r[0]) for r in profiles}
    stored={r[0] for r in db.execute('SELECT cik FROM phase13_sec_business')}
    return {'target':len(profiles),'attempt':dict(counts),'access_blocked':stopped,
            'not_yet_recorded':len(known-stored),'covered_target':len(known&stored),
            'freshness':'Cached snapshots are reused. Terminal extraction statuses require explicit reviewed refresh; this is not a live completeness claim.',
            'stored_statuses':dict(db.execute('SELECT status,COUNT(*) FROM phase13_sec_business GROUP BY status')),
            'mentions':dict(db.execute('SELECT category,COUNT(*) FROM phase13_sec_mentions GROUP BY category'))}


def json_request(fetch, url, params):
    data=json.loads(fetch(url+'?'+urlencode(params)))
    if not isinstance(data,dict) or 'error' in data: raise ValueError('ArcGIS error: '+str(data)[:200])
    return data


def layer_snapshot(kind, fetch):
    url,label=LAYERS[kind]
    meta=json_request(fetch,url,{'f':'json'})
    oid=meta.get('objectIdField') or next((f['name'] for f in meta.get('fields',[]) if f.get('type')=='esriFieldTypeOID'),None)
    display=meta.get('displayField')
    ids=json_request(fetch,url+'/query',{'f':'json','where':'1=1','returnIdsOnly':'true'}).get('objectIds')
    if not oid or not display or not ids or len(ids)!=len(set(ids)): raise ValueError('Invalid layer metadata or object IDs')
    features=[]
    for i in range(0,len(ids),100):
        batch=ids[i:i+100]
        data=json_request(fetch,url+'/query',{'f':'json','objectIds':','.join(map(str,batch)),'outFields':'*', 'returnGeometry':'true','outSR':'4326'})
        rows=data.get('features',[])
        if data.get('exceededTransferLimit') or {f['attributes'][oid] for f in rows}!=set(batch) or len(rows)!=len(batch): raise ValueError('Incomplete layer response')
        features.extend(rows)
    return {'kind':kind,'source_url':url,'label':label,'collected_at':now(),'oid':oid,'display':display,'metadata':meta,'object_ids':ids,'features':features}


def freight_rows(snapshot):
    kind=snapshot['kind']; url=LAYERS[kind][0]
    if snapshot['source_url']!=url: raise ValueError('Unexpected source')
    digest=hashlib.sha256(json.dumps(snapshot,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    rows=[]; seen=set()
    for f in snapshot['features']:
        a=f['attributes']; oid=str(a[snapshot['oid']]); name=str(a.get(snapshot['display']) or '').strip()
        if oid in seen: raise ValueError('Duplicate feature')
        if not name: name='[Unnamed source record '+oid+']'
        seen.add(oid); lower={k.lower():v for k,v in a.items()}
        state=lower.get('state') or lower.get('state_abbr') or lower.get('state_code')
        geom=f.get('geometry') or {}; x,y=geom.get('x'),geom.get('y')
        if not (isinstance(x,(int,float)) and isinstance(y,(int,float)) and -180<=x<=180 and -90<=y<=90): x=y=None
        rows.append((kind,oid,name,str(state) if state else None,x,y,json.dumps(a,ensure_ascii=False),url,digest,snapshot['collected_at']))
    if not rows: raise ValueError('Empty layer')
    if 'object_ids' in snapshot and seen!={str(x) for x in snapshot['object_ids']}:
        raise ValueError('Cached source ID coverage mismatch')
    return rows


def collect_freight(db, root, fetch):
    result={}
    for kind in LAYERS:
        try:
            path=root/'freight'/(kind+'.json')
            snap=json.loads(path.read_text(encoding='utf-8')) if path.exists() else layer_snapshot(kind,fetch)
            rows=freight_rows(snap); atomic(path,snap)
            with db:
                db.execute('DELETE FROM phase13_freight WHERE kind=?',(kind,))
                db.executemany('INSERT INTO phase13_freight VALUES (?,?,?,?,?,?,?,?,?,?)',rows)
            result[kind]={'status':'ok','rows':len(rows),'source':LAYERS[kind][0]}
        except (OSError,ValueError,KeyError,TypeError) as e: result[kind]={'status':'failed','error':str(e)[:300]}
        print('Freight',kind,result[kind],flush=True)
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--db',type=Path,default=DB);p.add_argument('--cache',type=Path,default=ROOT);p.add_argument('--out',type=Path,required=True);p.add_argument('--delay',type=float,default=.5);p.add_argument('--freight-only',action='store_true');a=p.parse_args()
    agent=os.environ.get('KOTRA_SEC_USER_AGENT','')
    if not a.freight_only and ('@' not in agent or len(agent)<10): p.error('Existing KOTRA_SEC_USER_AGENT required')
    fetch=Fetcher(agent or 'KOTRA local research',a.delay,a.cache)
    with collection_lock(a.db), closing(connect(a.db)) as db:
        db.executescript(DDL)
        report={'freight':collect_freight(db,a.cache,fetch),'sec':None,'verified_trade_edges_created':0}
        atomic(a.out,report)
        if not a.freight_only:
            report['sec']=collect_sec(db,a.cache,fetch,Path('runtime/company_official/sec_profiles'),Path('runtime/company_official/sec_business_v2'))
        atomic(a.out,report)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if (report['sec'] and (report['sec']['access_blocked'] or report['sec']['stored_statuses'].get('failed',0) or report['sec']['not_yet_recorded'])) or any(v['status']!='ok' for v in report['freight'].values()): raise SystemExit(2)

if __name__=='__main__': main()
