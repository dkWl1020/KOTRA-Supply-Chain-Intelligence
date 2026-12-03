"""Collect EPA ECHO DFR responses as unverified, provenance-preserving evidence.

No ownership assertions or modifications to existing FRS links.
"""
import argparse
import hashlib
import json
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ENDPOINT = 'https://echodata.epa.gov/echo/dfr_rest_services.get_dfr'
DDL = '''CREATE TABLE IF NOT EXISTS frs_echo_external_evidence (
 registry_id TEXT PRIMARY KEY, endpoint_url TEXT NOT NULL,
 response_sha256 TEXT, response_json TEXT, fetch_status TEXT NOT NULL,
 http_status INTEGER, error_type TEXT, fetched_at_utc TEXT NOT NULL,
 review_status TEXT NOT NULL DEFAULT 'pending',
 CHECK (review_status IN ('pending','reviewed','rejected'))
)'''


def targets(db):
    return [str(row[0]) for row in db.execute('''
        SELECT f.registry_id FROM frs_national_facility f
        WHERE NOT EXISTS (
          SELECT 1 FROM frs_organization_links l WHERE l.registry_id=f.registry_id
        ) ORDER BY f.registry_id''')]


def fetch_one(registry_id, timeout=20, retries=2):
    url = ENDPOINT + '?' + urllib.parse.urlencode({'p_id': registry_id, 'output': 'JSON'})
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'KOTRA-Research/1.0 (EPA public data)', 'Accept': 'application/json'})
            with urllib.request.urlopen(req, timeout=timeout) as response:
                if response.status != 200:
                    raise urllib.error.HTTPError(url, response.status, 'Unexpected status', response.headers, None)
                raw = response.read(5_000_001)
                if len(raw) > 5_000_000:
                    return url, 'too_large', None, None, response.status, 'ResponseTooLarge'
                data = json.loads(raw.decode('utf-8-sig'))
                if not isinstance(data, dict):
                    return url, 'invalid_response', None, None, response.status, 'UnexpectedJSONShape'
                return url, 'downloaded', hashlib.sha256(raw).hexdigest(), json.dumps(data, ensure_ascii=False), response.status, None
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError, UnicodeError) as exc:
            status = getattr(exc, 'code', None)
            if attempt < retries and (status is None or status in (429, 500, 502, 503, 504)):
                time.sleep(min(2 ** attempt, 8))
                continue
            return url, 'error', None, None, status, type(exc).__name__
    raise AssertionError('unreachable')


def run(db_path, apply=False, limit=0, delay=0.3, timeout=20, out=None):
    path = Path(db_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        all_ids = targets(db)
        table_exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='frs_echo_external_evidence'").fetchone()
        done = {r[0] for r in db.execute("SELECT registry_id FROM frs_echo_external_evidence WHERE fetch_status='downloaded'")} if table_exists else set()
    pending = [rid for rid in all_ids if rid not in done]
    if limit:
        pending = pending[:limit]
    report = {'mode':'apply' if apply else 'dry_run', 'unlinked_facilities':len(all_ids),
              'already_downloaded':len(done & set(all_ids)), 'selected':len(pending),
              'note':'ECHO facility data are unverified evidence; no ownership or FRS group links inferred.'}
    if not apply:
        if out:
            p=Path(out);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        return report
    counts=Counter()
    with closing(sqlite3.connect(path)) as db:
        db.execute(DDL)
        db.commit()
        for i,rid in enumerate(pending,1):
            url,status,digest,payload,http,error=fetch_one(rid,timeout=timeout)
            stamp=datetime.now(timezone.utc).isoformat()
            with db:
                db.execute('''INSERT INTO frs_echo_external_evidence
                  (registry_id,endpoint_url,response_sha256,response_json,fetch_status,http_status,error_type,fetched_at_utc)
                  VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(registry_id) DO UPDATE SET
                  endpoint_url=excluded.endpoint_url,response_sha256=excluded.response_sha256,
                  response_json=excluded.response_json,fetch_status=excluded.fetch_status,
                  http_status=excluded.http_status,error_type=excluded.error_type,
                  fetched_at_utc=excluded.fetched_at_utc
                  WHERE frs_echo_external_evidence.review_status='pending' ''' ,
                  (rid,url,digest,payload,status,http,error,stamp))
            counts[status]+=1
            if i % 100 == 0:
                print(f'Processed {i}/{len(pending)}; downloaded={counts["downloaded"]}',flush=True)
            if i < len(pending):
                time.sleep(max(delay,0.2))
    report['counts']=dict(counts)
    report['processed']=sum(counts.values())
    if out:
        p=Path(out);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',default='runtime/epa_facility_candidates.sqlite')
    p.add_argument('--apply',action='store_true')
    p.add_argument('--limit',type=int,default=0)
    p.add_argument('--delay',type=float,default=0.3)
    p.add_argument('--timeout',type=int,default=20)
    p.add_argument('--out')
    a=p.parse_args()
    print(json.dumps(run(a.db,a.apply,a.limit,a.delay,a.timeout,a.out),indent=2))

if __name__=='__main__':
    main()
