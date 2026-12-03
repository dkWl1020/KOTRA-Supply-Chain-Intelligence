"""CIK-keyed SEC business excerpts: pending-only import and read-only API."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlparse

DEFAULT_DB = Path('runtime/epa_facility_candidates.sqlite')
DEFAULT_CACHE = Path('runtime/company_official/sec_business_v2')


def _validated(path):
    record = json.loads(path.read_text(encoding='utf-8'))
    cik = str(record.get('cik', ''))
    if not re.fullmatch(r'\d{10}', cik) or path.stem != cik:
        raise ValueError('CIK mismatch')
    url = record.get('filing_url', '')
    parsed = urlparse(url)
    if parsed.scheme != 'https' or parsed.hostname != 'www.sec.gov' or not parsed.path.startswith('/Archives/edgar/data/'):
        raise ValueError('Untrusted filing URL')
    if not re.fullmatch(r'[a-f0-9]{64}', str(record.get('source_sha256', ''))):
        raise ValueError('Missing SHA256')
    if record.get('extraction_status') != 'review_required':
        raise ValueError('Extraction not ready for review')
    excerpt = record.get('excerpt')
    if not isinstance(excerpt, str) or not 500 <= len(excerpt) <= 100000:
        raise ValueError('Invalid excerpt length')
    return (cik, url, record.get('filing_date'), excerpt, record['source_sha256'], record.get('collected_at'))


def import_candidates(database=DEFAULT_DB, cache_dir=DEFAULT_CACHE, *, apply=False):
    cache_dir = Path(cache_dir)
    eligible, rejected = [], []
    for path in sorted(cache_dir.glob('*.json')):
        try:
            eligible.append(_validated(path))
        except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
            rejected.append({'file': path.name, 'reason': str(exc)})
    result = {'mode': 'apply' if apply else 'dry_run', 'eligible': len(eligible), 'rejected': rejected,
              'inserted': 0, 'existing': 0, 'identity_linked': False, 'approved': 0}
    if not apply:
        return result
    with closing(sqlite3.connect(database, timeout=15)) as db:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS company_sec_business_candidates (
              cik TEXT NOT NULL, filing_url TEXT NOT NULL, filing_date TEXT,
              excerpt TEXT NOT NULL, source_sha256 TEXT NOT NULL,
              collected_at TEXT, review_status TEXT NOT NULL DEFAULT 'pending',
              PRIMARY KEY(cik,filing_url))""")
            known = {str(r[0]).zfill(10) for r in db.execute('SELECT cik FROM company_sec_profiles')}
            for row in eligible:
                if row[0] not in known:
                    rejected.append({'file': row[0]+'.json', 'reason': 'CIK not in SEC profiles'})
                    continue
                before = db.total_changes
                db.execute("""INSERT OR IGNORE INTO company_sec_business_candidates
                    (cik,filing_url,filing_date,excerpt,source_sha256,collected_at,review_status)
                    VALUES (?,?,?,?,?,?,'pending')""", row)
                if db.total_changes > before: result['inserted'] += 1
                else: result['existing'] += 1
    return result


def get_candidate(database=DEFAULT_DB, cik=''):
    if not re.fullmatch(r'\d{1,10}', str(cik)):
        raise ValueError('Invalid CIK')
    cik = str(cik).zfill(10)
    path = Path(database).resolve()
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='company_sec_business_candidates'").fetchone()
        if not exists: return {'cik':cik,'candidates':[]}
        rows = db.execute("""SELECT filing_url,filing_date,source_sha256,collected_at,review_status,LENGTH(excerpt)
            FROM company_sec_business_candidates WHERE cik=? ORDER BY filing_date DESC,filing_url LIMIT 10""",(cik,)).fetchall()
    return {'cik':cik, 'candidates':[{'filing_url':r[0], 'filing_date':r[1], 'source_sha256':r[2],
              'collected_at':r[3], 'review_status':r[4], 'excerpt_length':r[5],
              'published':False, 'identity_confirmed':False} for r in rows]}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--db',default=str(DEFAULT_DB));parser.add_argument('--cache-dir',default=str(DEFAULT_CACHE))
    parser.add_argument('--apply',action='store_true');parser.add_argument('--out')
    args=parser.parse_args()
    report=import_candidates(args.db,args.cache_dir,apply=args.apply)
    output=json.dumps(report,ensure_ascii=False,indent=2)
    if args.out:
        path=Path(args.out);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(output+'\n',encoding='utf-8')
    print(output)
if __name__=='__main__': main()
