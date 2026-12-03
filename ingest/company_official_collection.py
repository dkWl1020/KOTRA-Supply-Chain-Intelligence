"""SEC issuer-list collection and conservative FRS organization matching.

Only SEC's public issuer index is collected. A name match is a review candidate,
not a confirmation of ownership, legal identity, or current operations.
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
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from ingest.company_identity_enrichment import connect, normalize, stem

SEC_URL = 'https://www.sec.gov/files/company_tickers.json'
DEFAULT_DB = Path('runtime/epa_facility_candidates.sqlite')
DEFAULT_CACHE = Path('runtime/company_official/sec_company_tickers.json')


def parse_sec(raw):
    data = json.loads(raw)
    records = data.values() if isinstance(data, dict) else data
    output = {}
    for item in records:
        if not isinstance(item, dict):
            continue
        try:
            cik = str(int(item['cik_str'])).zfill(10)
            name = str(item['title']).strip()
            ticker = str(item.get('ticker', '')).strip()
        except (KeyError, ValueError, TypeError):
            continue
        if name and cik != '0000000000':
            output[cik] = (cik, name, ticker)
    if not output:
        raise ValueError('SEC issuer index contained no valid records')
    return sorted(output.values())


def fetch(cache=DEFAULT_CACHE, user_agent=None, retries=3, timeout=45):
    """Download one public SEC index; no company-site scraping or bulk submissions."""
    agent = user_agent or os.environ.get('KOTRA_SEC_USER_AGENT', '')
    if not agent.strip() or '@' not in agent:
        raise ValueError('Set KOTRA_SEC_USER_AGENT to a descriptive name and contact email')
    cache = Path(cache)
    cache.parent.mkdir(parents=True, exist_ok=True)
    last_error = None
    for attempt in range(retries):
        try:
            request = Request(SEC_URL, headers={
                'User-Agent': agent, 'Accept': 'application/json',
                'Accept-Encoding': 'identity'})
            with urlopen(request, timeout=timeout) as response:
                raw = response.read(15_000_001)
                if len(raw) > 15_000_000:
                    raise ValueError('SEC response exceeds safety size limit')
            parse_sec(raw)
            tmp = cache.with_suffix('.tmp')
            tmp.write_bytes(raw)
            tmp.replace(cache)
            return {'status': 'downloaded', 'path': str(cache), 'records': len(parse_sec(raw)),
                    'sha256': hashlib.sha256(raw).hexdigest(), 'source_url': SEC_URL}
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt + 1 < retries:
                time.sleep(min(2 ** attempt, 4))
    raise RuntimeError('SEC download failed; existing cache was not modified') from last_error


def build(database=DEFAULT_DB, cache=DEFAULT_CACHE, apply=False):
    cache = Path(cache)
    raw = cache.read_bytes()
    issuers = parse_sec(raw)
    digest = hashlib.sha256(raw).hexdigest()
    with closing(connect(database, readonly=not apply)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'company_identity_candidates' not in tables:
            raise ValueError('Run company_identity_enrichment --apply first')
        candidates = db.execute('SELECT group_id,display_name FROM company_identity_candidates').fetchall()
        exact = {}
        stems = {}
        for cik, title, ticker in issuers:
            exact.setdefault(normalize(title), []).append(cik)
            stems.setdefault(stem(title), []).append(cik)
        matches = []
        for gid, name in candidates:
            key = normalize(name)
            if not key:
                continue
            ciks = exact.get(key, [])
            basis = 'exact_normalized_name'
            if not ciks and len(stem(name)) >= 4:
                ciks = stems.get(stem(name), [])
                basis = 'legal_suffix_normalized_name'
            # Ambiguous normalized names are retained, never arbitrarily selected.
            for cik in ciks:
                matches.append((gid, cik, basis))
        result = {'mode': 'apply' if apply else 'dry-run', 'source': SEC_URL,
                  'source_sha256': digest, 'sec_issuers': len(issuers),
                  'frs_candidates': len(candidates), 'review_matches': len(matches),
                  'matched_groups': len({r[0] for r in matches}),
                  'status': 'imported' if apply else 'ready',
                  'note': 'SEC index name matches are unverified candidates; not all businesses appear in SEC index.'}
        if apply:
            with db:
                db.execute('''CREATE TABLE IF NOT EXISTS company_sec_issuers (
                    cik TEXT PRIMARY KEY, official_name TEXT NOT NULL, ticker TEXT NOT NULL,
                    source_url TEXT NOT NULL, source_sha256 TEXT NOT NULL, collected_at TEXT NOT NULL)''')
                db.execute('''CREATE TABLE IF NOT EXISTS company_sec_match_review (
                    group_id TEXT NOT NULL, cik TEXT NOT NULL, match_basis TEXT NOT NULL,
                    review_status TEXT NOT NULL DEFAULT 'pending',
                    PRIMARY KEY(group_id,cik))''')
                now = datetime.now(timezone.utc).isoformat()
                db.executemany('''INSERT INTO company_sec_issuers
                    (cik,official_name,ticker,source_url,source_sha256,collected_at)
                    VALUES (?,?,?,?,?,?) ON CONFLICT(cik) DO UPDATE SET
                    official_name=excluded.official_name,ticker=excluded.ticker,
                    source_sha256=excluded.source_sha256,collected_at=excluded.collected_at''',
                    [(cik, name, ticker, SEC_URL, digest, now) for cik, name, ticker in issuers])
                db.executemany('''INSERT OR IGNORE INTO company_sec_match_review
                    (group_id,cik,match_basis) VALUES (?,?,?)''', matches)
                db.execute('CREATE INDEX IF NOT EXISTS idx_sec_match_cik ON company_sec_match_review(cik)')
    return result


def audit(database=DEFAULT_DB):
    with closing(connect(database, readonly=True)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'company_sec_issuers', 'company_sec_match_review'}.issubset(tables):
            raise ValueError('Run --apply first')
        return {'status': 'ok',
                'sec_issuers': db.execute('SELECT COUNT(*) FROM company_sec_issuers').fetchone()[0],
                'review_matches': db.execute('SELECT COUNT(*) FROM company_sec_match_review').fetchone()[0],
                'matched_groups': db.execute('SELECT COUNT(DISTINCT group_id) FROM company_sec_match_review').fetchone()[0],
                'review_statuses': dict(db.execute('SELECT review_status,COUNT(*) FROM company_sec_match_review GROUP BY review_status')),
                'note': 'Matches are not verified legal identities.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', default=str(DEFAULT_DB))
    p.add_argument('--cache', default=str(DEFAULT_CACHE))
    p.add_argument('--user-agent', default=None)
    p.add_argument('--collect', action='store_true')
    p.add_argument('--apply', action='store_true')
    p.add_argument('--audit', action='store_true')
    p.add_argument('--output')
    args = p.parse_args()
    if args.collect:
        result = fetch(args.cache, args.user_agent)
    elif args.audit:
        result = audit(args.database)
    else:
        result = build(args.database, args.cache, args.apply)
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(payload + '\n', encoding='utf-8')
    print(payload)


if __name__ == '__main__':
    main()
