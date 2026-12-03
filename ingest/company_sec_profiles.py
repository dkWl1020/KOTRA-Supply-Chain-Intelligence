"""Conservative SEC submissions enrichment for existing SEC/FRS name candidates.

SEC profiles are official issuer filings metadata, not proof of a match to an FRS
organization. No review decision or source table is overwritten.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ingest.company_identity_enrichment import connect, normalize, stem

DEFAULT_DB = Path('runtime/epa_facility_candidates.sqlite')
DEFAULT_CACHE = Path('runtime/company_official/sec_profiles')
SEC_BASE = 'https://data.sec.gov/submissions/CIK{}.json'


def _tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _cik(value):
    digits = str(value).strip()
    if not digits.isdigit() or int(digits) <= 0 or len(digits) > 10:
        raise ValueError('Invalid CIK')
    return digits.zfill(10)


def parse_profile(raw, expected_cik):
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError('SEC profile must be an object')
    cik = _cik(data.get('cik', ''))
    if cik != _cik(expected_cik):
        raise ValueError('SEC profile CIK mismatch')
    addresses = data.get('addresses') or {}
    if not isinstance(addresses, dict):
        addresses = {}
    business = addresses.get('business') or {}
    mailing = addresses.get('mailing') or {}
    if not isinstance(business, dict):
        business = {}
    if not isinstance(mailing, dict):
        mailing = {}
    def clean(v):
        return str(v or '').strip()[:500]
    def addr(a):
        return {k: clean(a.get(k)) for k in ('street1','street2','city','stateOrCountry','zipCode')}
    return {'cik': cik, 'name': clean(data.get('name')), 'sic': clean(data.get('sic')),
            'sic_description': clean(data.get('sicDescription')),
            'entity_type': clean(data.get('entityType')),
            'state_of_incorporation': clean(data.get('stateOfIncorporation')),
            'tickers': [clean(x) for x in (data.get('tickers') or []) if isinstance(x, str)][:100],
            'business_address': addr(business), 'mailing_address': addr(mailing),
            'former_names': [clean(x.get('name')) for x in (data.get('formerNames') or [])
                             if isinstance(x, dict) and x.get('name')][:100]}


def fetch_one(cik, cache_dir=DEFAULT_CACHE, user_agent=None, retries=3, timeout=40):
    cik = _cik(cik)
    agent = user_agent or os.environ.get('KOTRA_SEC_USER_AGENT', '')
    if '@' not in agent or len(agent.strip()) < 10:
        raise ValueError('Set KOTRA_SEC_USER_AGENT to organization name and contact email')
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / (cik + '.json')
    if path.exists():
        try:
            parse_profile(path.read_bytes(), cik)
            return {'cik': cik, 'status': 'cached', 'path': str(path)}
        except (ValueError, json.JSONDecodeError):
            pass
    last_error = None
    for attempt in range(retries):
        try:
            req = Request(SEC_BASE.format(cik), headers={'User-Agent': agent,
                         'Accept': 'application/json', 'Accept-Encoding': 'identity'})
            with urlopen(req, timeout=timeout) as response:
                raw = response.read(3_000_001)
            if len(raw) > 3_000_000:
                raise ValueError('SEC profile response too large')
            parse_profile(raw, cik)
            tmp = path.with_suffix('.tmp')
            tmp.write_bytes(raw)
            tmp.replace(path)
            return {'cik': cik, 'status': 'downloaded', 'path': str(path)}
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt + 1 < retries:
                time.sleep(min(2 ** attempt, 4))
        except (ValueError, json.JSONDecodeError) as exc:
            return {'cik': cik, 'status': 'invalid', 'error': str(exc)}
    return {'cik': cik, 'status': 'failed', 'error': type(last_error).__name__}


def collect(database=DEFAULT_DB, cache_dir=DEFAULT_CACHE, limit=20, user_agent=None, delay=0.2):
    if limit < 1 or limit > 500:
        raise ValueError('limit must be between 1 and 500')
    with closing(connect(database, readonly=True)) as db:
        if 'company_sec_match_review' not in _tables(db):
            raise ValueError('Run company_official_collection --apply first')
        ciks = [r[0] for r in db.execute('''SELECT DISTINCT cik FROM company_sec_match_review
            ORDER BY cik LIMIT ?''', (limit,))]
    results = []
    for cik in ciks:
        results.append(fetch_one(cik, cache_dir, user_agent))
        if results[-1]['status'] == 'downloaded' and delay:
            time.sleep(delay)
    return {'mode': 'collect', 'requested': len(ciks), 'statuses':
            {s: sum(r['status'] == s for r in results) for s in sorted({r['status'] for r in results})},
            'results': results}


def _score(profile, frs_name, issuer_name):
    name = normalize(frs_name)
    exact = bool(name and name in {normalize(profile['name']), normalize(issuer_name)})
    suffix = bool(stem(frs_name) and stem(frs_name) in {stem(profile['name']), stem(issuer_name)})
    former = any(normalize(frs_name) == normalize(n) for n in profile['former_names'])
    # This is review priority, NOT identity confidence or legal verification.
    points = 60 if exact else (40 if suffix else (25 if former else 0))
    return points, 'exact_name' if exact else ('suffix_name' if suffix else ('former_name' if former else 'no_name_match'))


def build(database=DEFAULT_DB, cache_dir=DEFAULT_CACHE, apply=False):
    cache_dir = Path(cache_dir)
    with closing(connect(database, readonly=not apply)) as db:
        required = {'company_sec_match_review', 'company_sec_issuers', 'frs_organization_name_groups'}
        if not required.issubset(_tables(db)):
            raise ValueError('Missing SEC match or FRS name group tables')
        matches = db.execute('''SELECT m.group_id,m.cik,g.display_name,i.official_name
            FROM company_sec_match_review m
            JOIN frs_organization_name_groups g ON g.group_id=m.group_id
            JOIN company_sec_issuers i ON i.cik=m.cik ORDER BY m.cik,m.group_id''').fetchall()
        profiles = {}
        errors = []
        for cik in sorted({r[1] for r in matches}):
            path = cache_dir / (cik + '.json')
            if not path.exists():
                continue
            try:
                raw = path.read_bytes()
                profiles[cik] = (parse_profile(raw, cik), hashlib.sha256(raw).hexdigest())
            except (ValueError, json.JSONDecodeError, OSError) as exc:
                errors.append({'cik': cik, 'error': type(exc).__name__})
        evaluations = []
        for gid, cik, frs_name, issuer_name in matches:
            if cik not in profiles:
                continue
            score, basis = _score(profiles[cik][0], frs_name, issuer_name)
            evaluations.append((gid, cik, score, basis))
        result = {'mode': 'apply' if apply else 'dry-run', 'matches': len(matches),
                  'cached_profiles': len(profiles), 'evaluated_pairs': len(evaluations),
                  'invalid_cache': errors, 'status': 'imported' if apply else 'ready',
                  'note': 'Scores are review priority only. No identity automatically verified.'}
        if apply:
            with db:
                db.execute('''CREATE TABLE IF NOT EXISTS company_sec_profiles (
                    cik TEXT PRIMARY KEY, profile_json TEXT NOT NULL,
                    source_url TEXT NOT NULL, source_sha256 TEXT NOT NULL, imported_at TEXT NOT NULL)''')
                db.execute('''CREATE TABLE IF NOT EXISTS company_sec_profile_evidence (
                    group_id TEXT NOT NULL, cik TEXT NOT NULL, priority_score INTEGER NOT NULL,
                    match_basis TEXT NOT NULL, source_url TEXT NOT NULL,
                    PRIMARY KEY(group_id,cik))''')
                now = datetime.now(timezone.utc).isoformat()
                db.executemany('''INSERT INTO company_sec_profiles VALUES (?,?,?,?,?)
                    ON CONFLICT(cik) DO UPDATE SET profile_json=excluded.profile_json,
                    source_sha256=excluded.source_sha256, imported_at=excluded.imported_at''',
                    [(cik, json.dumps(profile, ensure_ascii=False), SEC_BASE.format(cik), digest, now)
                     for cik, (profile, digest) in profiles.items()])
                db.executemany('''INSERT INTO company_sec_profile_evidence VALUES (?,?,?,?,?)
                    ON CONFLICT(group_id,cik) DO UPDATE SET priority_score=excluded.priority_score,
                    match_basis=excluded.match_basis''',
                    [(gid,cik,score,basis,SEC_BASE.format(cik)) for gid,cik,score,basis in evaluations])
    return result


def audit(database=DEFAULT_DB):
    with closing(connect(database, readonly=True)) as db:
        if not {'company_sec_profiles','company_sec_profile_evidence'}.issubset(_tables(db)):
            raise ValueError('Run --apply first')
        return {'status':'ok', 'profiles':db.execute('SELECT COUNT(*) FROM company_sec_profiles').fetchone()[0],
                'evaluated_pairs':db.execute('SELECT COUNT(*) FROM company_sec_profile_evidence').fetchone()[0],
                'review_statuses':dict(db.execute('SELECT review_status,COUNT(*) FROM company_sec_match_review GROUP BY review_status')),
                'note':'Profile evidence does not verify FRS-SEC legal identity.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',default=str(DEFAULT_DB))
    p.add_argument('--cache-dir',default=str(DEFAULT_CACHE))
    p.add_argument('--user-agent')
    p.add_argument('--limit',type=int,default=20)
    p.add_argument('--collect',action='store_true')
    p.add_argument('--apply',action='store_true')
    p.add_argument('--audit',action='store_true')
    p.add_argument('--output')
    a=p.parse_args()
    result=(collect(a.database,a.cache_dir,a.limit,a.user_agent) if a.collect else
            audit(a.database) if a.audit else build(a.database,a.cache_dir,a.apply))
    payload=json.dumps(result,ensure_ascii=False,indent=2)
    if a.output:
        out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(payload+'\n',encoding='utf-8')
    print(payload)

if __name__=='__main__':
    main()
