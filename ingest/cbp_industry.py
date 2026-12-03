"""Collect and import Census County Business Patterns county/NAICS observations.

Default is a complete 7-region, single-year collection. Raw API responses are
archived before DB import. No company-level claims are inferred from CBP.
"""
import argparse
import hashlib
import json
import re
import sqlite3
import time
import os
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ingest.census_acs import STATES, NORTH_CA

REGIONS = tuple(STATES)
DDL = '''CREATE TABLE IF NOT EXISTS cbp_county_industry (
 year INTEGER NOT NULL, county_fips TEXT NOT NULL, region_id TEXT NOT NULL,
 naics_code TEXT NOT NULL, establishments INTEGER, employment INTEGER,
 annual_payroll_thousands INTEGER, source_sha256 TEXT NOT NULL,
 source_url TEXT NOT NULL, PRIMARY KEY(year,county_fips,naics_code)
)'''
FIELDS = ('NAME', 'NAICS2017', 'ESTAB', 'EMP', 'PAYANN', 'state', 'county')


def _census_key(root=None):
    key = os.environ.get("CENSUS_API_KEY", "").strip()

    if key:
        return key

    root = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    env_file = root / ".env"

    if env_file.is_file():
        for line in env_file.read_text(
            encoding="utf-8-sig"
        ).splitlines():
            line = line.strip()

            if line.startswith("CENSUS_API_KEY="):
                key = line.split("=", 1)[1].strip()
                key = key.strip('"').strip("'")
                break

    return key


def endpoint(year, state, root=None):
    params = {
        "get": "NAME,NAICS2017,ESTAB,EMP,PAYANN",
        "for": "county:*",
        "in": "state:" + STATES[state],
    }

    key = _census_key(root)

    if key:
        params["key"] = key

    return (
        f"https://api.census.gov/data/{year}/cbp?"
        + urlencode(params)
    )


def parse(payload, year, state, url):
    try:
        data = json.loads(payload)
    except (ValueError, UnicodeError) as exc:
        raise ValueError('CBP returned non-JSON response') from exc
    if not isinstance(data, list) or not data or data[0] != list(FIELDS):
        raise ValueError('CBP response schema mismatch (check NAICS vintage and API availability)')
    digest = hashlib.sha256(payload).hexdigest()
    results = []
    seen = set()
    for row in data[1:]:
        if not isinstance(row, list) or len(row) != len(FIELDS) or row[5] != STATES[state] or not re.fullmatch(r'\d{3}', str(row[6])):
            raise ValueError('Invalid CBP geography')
        if state == 'CA' and row[6] not in NORTH_CA:
            continue
        naics = str(row[1]).strip()
        if not re.fullmatch(r'\d{2,6}|00', naics):
            continue  # omit ranges and aggregates that cannot be compared as a single NAICS
        fips = row[5] + row[6]
        key = (year, fips, naics)
        if key in seen:
            raise ValueError('Duplicate CBP county/NAICS key')
        seen.add(key)
        values = []
        for value in row[2:5]:
            # Census suppressed and unavailable estimates are stored as NULL.
            if value is None or not re.fullmatch(r'\d+', str(value)):
                values.append(None)
            else:
                values.append(int(value))
        results.append((year, fips, 'US-CA-NORTH' if state == 'CA' else 'US-'+state,
                        naics, *values, digest, url))
    if not results:
        raise ValueError('CBP response has no eligible county/industry records')
    return results


def download(url, opener=urlopen, attempts=3):
    for attempt in range(attempts):
        try:
            with opener(Request(url, headers={'Accept': 'application/json', 'User-Agent': 'KOTRA-research/1.0'}), timeout=90) as response:
                payload = response.read(80 * 1024 * 1024 + 1)
            if not payload or len(payload) > 80 * 1024 * 1024:
                raise ValueError('CBP response empty or oversized')
            return payload
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == attempts-1:
                raise ValueError(f'CBP HTTP {exc.code}; source release may be unavailable') from exc
        except (URLError, TimeoutError, OSError) as exc:
            if attempt == attempts-1:
                raise ValueError('CBP download failed') from exc
        time.sleep(2 ** attempt)


def collect(root, year, states=None, opener=urlopen):
    root = Path(root)
    states = list(STATES) if states is None else list(states)
    if not states or len(states) != len(set(states)) or any(s not in STATES for s in states):
        raise ValueError('Invalid or duplicate state')
    archive = root / 'runtime' / 'cbp_raw'
    archive.mkdir(parents=True, exist_ok=True)
    outcomes = []
    for state in states:
        path = archive / f'cbp_{year}_{state}.json'
        url = endpoint(year, state)
        try:
            if path.exists():
                payload = path.read_bytes()
                rows = parse(payload, year, state, url)
                status = 'reused'
            else:
                payload = download(url, opener)
                rows = parse(payload, year, state, url)
                # Write only after validating complete response.
                temp = path.with_suffix('.json.tmp')
                temp.write_bytes(payload)
                temp.replace(path)
                status = 'collected'
            outcomes.append({'state': state, 'year': year, 'status': status, 'rows': len(rows)})
        except ValueError as exc:
            outcomes.append({'state': state, 'year': year, 'status': 'failed', 'error': str(exc)[:200]})
    return outcomes


def import_archives(root, year, database, apply=False):
    root = Path(root)
    database = Path(database).resolve()
    rows = []
    sources = []
    for state in STATES:
        path = root / 'runtime' / 'cbp_raw' / f'cbp_{year}_{state}.json'
        if not path.is_file():
            raise FileNotFoundError(f'Missing complete CBP archive: {path}')
        url = endpoint(year, state)
        part = parse(path.read_bytes(), year, state, url)
        rows.extend(part)
        sources.append(state)
    result = {'mode': 'apply' if apply else 'dry-run', 'year': year, 'states': sources,
              'records': len(rows), 'status': 'ready'}
    if apply:
        database.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(database)) as db:
            with db:
                db.execute(DDL)
                db.executemany('''INSERT INTO cbp_county_industry VALUES (?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(year,county_fips,naics_code) DO UPDATE SET
                    region_id=excluded.region_id,establishments=excluded.establishments,
                    employment=excluded.employment,annual_payroll_thousands=excluded.annual_payroll_thousands,
                    source_sha256=excluded.source_sha256,source_url=excluded.source_url''', rows)
        result['status'] = 'imported'
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument('--year', type=int, default=2023)
    p.add_argument('--states', nargs='+', choices=list(STATES))
    p.add_argument('--database', type=Path, default=Path('runtime/kotra.sqlite'))
    p.add_argument('--collect', action='store_true')
    p.add_argument('--apply', action='store_true')
    args = p.parse_args()
    if args.collect and args.apply:
        p.error('Run collection and import separately')
    result = collect(args.root, args.year, args.states) if args.collect else import_archives(args.root, args.year, args.database, args.apply)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
