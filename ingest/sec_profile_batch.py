"""Incremental SEC issuer profile batch, independent of unverified FRS matches."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time

from ingest.company_sec_profiles import fetch_one, parse_profile, SEC_BASE, _cik


def connect_ro(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)


def missing_ciks(db_path, limit):
    with closing(connect_ro(db_path)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'company_sec_issuers' not in tables:
            raise ValueError('company_sec_issuers missing')
        if 'company_sec_profiles' in tables:
            sql = '''SELECT i.cik FROM company_sec_issuers i LEFT JOIN company_sec_profiles p ON p.cik=printf('%010d', CAST(i.cik AS INTEGER))
                     WHERE p.cik IS NULL ORDER BY i.cik LIMIT ?'''
        else:
            sql = 'SELECT cik FROM company_sec_issuers ORDER BY cik LIMIT ?'
        return [_cik(r[0]) for r in db.execute(sql, (limit,))]


def collect(db_path, cache_dir, limit, delay=0.25):
    if not 1 <= limit <= 1000:
        raise ValueError('limit must be 1..1000')
    ciks = missing_ciks(db_path, limit)
    results = []
    for cik in ciks:
        results.append(fetch_one(cik, cache_dir=cache_dir, retries=3))
        if results[-1]['status'] == 'downloaded' and delay:
            time.sleep(delay)
    return {'mode':'collect','requested':len(ciks),'results':results}


def import_cache(db_path, cache_dir, limit, apply=False):
    if not 1 <= limit <= 1000:
        raise ValueError('limit must be 1..1000')
    cache_dir = Path(cache_dir)
    candidates = []
    invalid = []
    with closing(connect_ro(db_path)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'company_sec_issuers' not in tables:
            raise ValueError('company_sec_issuers missing')
        ciks = [_cik(r[0]) for r in db.execute('SELECT cik FROM company_sec_issuers ORDER BY cik')]
        existing = set()
        if 'company_sec_profiles' in tables:
            existing = {_cik(r[0]) for r in db.execute('SELECT cik FROM company_sec_profiles')}
    for cik in ciks:
        if cik in existing:
            continue
        path = cache_dir / (cik + '.json')
        if not path.is_file():
            continue
        try:
            raw = path.read_bytes()
            profile = parse_profile(raw, cik)
            candidates.append((cik, json.dumps(profile, ensure_ascii=False), SEC_BASE.format(cik),
                               hashlib.sha256(raw).hexdigest(), datetime.now(timezone.utc).isoformat()))
        except (ValueError, OSError, TypeError) as exc:
            invalid.append({'cik':cik,'error':type(exc).__name__})
        if len(candidates) >= limit:
            break
    if apply and candidates:
        with closing(sqlite3.connect(db_path, timeout=30)) as db:
            with db:
                db.execute('''CREATE TABLE IF NOT EXISTS company_sec_profiles (
                    cik TEXT PRIMARY KEY, profile_json TEXT NOT NULL, source_url TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL, imported_at TEXT NOT NULL)''')
                db.executemany('''INSERT OR IGNORE INTO company_sec_profiles
                    (cik,profile_json,source_url,source_sha256,imported_at) VALUES (?,?,?,?,?)''', candidates)
    return {'mode':'apply' if apply else 'dry_run','eligible':len(candidates),'invalid':invalid,
            'note':'CIK-based SEC profiles only; no FRS identity or review decisions modified'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',default='runtime/epa_facility_candidates.sqlite')
    p.add_argument('--cache-dir',default='runtime/company_official/sec_profiles')
    p.add_argument('--limit',type=int,default=100)
    p.add_argument('--delay',type=float,default=0.25)
    p.add_argument('--collect',action='store_true')
    p.add_argument('--apply',action='store_true')
    p.add_argument('--out')
    a=p.parse_args()
    if a.collect and a.apply:
        p.error('--collect and --apply are mutually exclusive')
    result = collect(a.db,a.cache_dir,a.limit,a.delay) if a.collect else import_cache(a.db,a.cache_dir,a.limit,a.apply)
    payload=json.dumps(result,indent=2,ensure_ascii=False)
    if a.out:
        path=Path(a.out);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(payload+'\n',encoding='utf-8')
    print(payload)

if __name__=='__main__':
    main()
