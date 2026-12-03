"""Import verified-by-hash ACS raw JSON into a quarantined SQLite observation table.

This does not promote observations into the published statistics table.
Usage: python -m ingest.census_db [--apply] [--year 2024] [--region US-WA]
"""
import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse

from ingest.census_acs import STATES, VARIABLES, parse_response

FILE_RE = re.compile(r'acs5_(\d{4})_([A-Z]{2})\.json\Z')
DDL = """CREATE TABLE IF NOT EXISTS census_acs_observations (
    year INTEGER NOT NULL,
    county_fips TEXT NOT NULL,
    county_name TEXT NOT NULL,
    region_id TEXT NOT NULL,
    population INTEGER,
    median_household_income INTEGER,
    raw_sha256 TEXT NOT NULL,
    source_url TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK(verification_status IN ('unverified','verified','rejected')),
    PRIMARY KEY(year, county_fips)
)"""


def _sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _records(root, year=None):
    manifest = root / 'runtime' / 'raw_imports.sqlite'
    if not manifest.exists():
        return []
    with closing(sqlite3.connect(manifest)) as conn:
        sources = conn.execute("""SELECT sha256, original_filename, stored_path, first_source_url
          FROM raw_imports WHERE first_source_id='CENSUS-ACS5' ORDER BY original_filename, sha256""").fetchall()
    records = {}
    raw_dir = (root / 'data' / 'raw' / 'objects').resolve()
    for digest, name, stored_path, url in sources:
        match = FILE_RE.fullmatch(name)
        if not match or match.group(2) not in STATES:
            continue
        y, state = int(match.group(1)), match.group(2)
        if year is not None and y != year:
            continue
        parsed = urlparse(url or '')
        if (parsed.scheme != 'https' or parsed.hostname != 'api.census.gov'
                or parsed.path != f'/data/{y}/acs/acs5' or 'key=' in parsed.query.lower()):
            raise ValueError('Invalid or credential-bearing source URL')
        path = (root / stored_path).resolve()
        if not path.is_relative_to(raw_dir) or path.is_symlink() or not path.is_file() or _sha(path) != digest:
            raise ValueError('Archived Census source failed SHA-256 verification')
        for row in parse_response(path.read_bytes(), state, y):
            key = (y, row['county_fips'])
            observation = (y, row['county_fips'], row['county_name'], row['region_id'],
                           row['population'] if row['population'] != '' else None,
                           row['median_household_income'] if row['median_household_income'] != '' else None,
                           digest, url)
            if key in records and records[key] != observation:
                raise ValueError('Conflicting archived Census observations')
            records[key] = observation
    return [records[key] for key in sorted(records)]


def import_census(*, root, db_path=None, apply=False, year=None):
    root = Path(root).resolve()
    observations = _records(root, year=year)
    outcome = {'mode': 'apply' if apply else 'dry-run', 'records': len(observations),
               'status': 'no_data' if not observations else 'ready'}
    if not apply or not observations:
        return outcome
    target = Path(db_path) if db_path else root / 'runtime' / 'kotra.sqlite'
    if not target.is_file():
        raise FileNotFoundError('Production SQLite database missing; initialize the project first')
    with closing(sqlite3.connect(target, timeout=30)) as conn:
        conn.execute('PRAGMA busy_timeout=30000')
        try:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute(DDL)
            conn.execute('CREATE INDEX IF NOT EXISTS idx_census_region_year ON census_acs_observations(region_id,year)')
            for row in observations:
                old = conn.execute('SELECT population, median_household_income, raw_sha256, verification_status FROM census_acs_observations WHERE year=? AND county_fips=?', row[:2]).fetchone()
                if old and old[3] != 'unverified' and old[:3] != (row[4], row[5], row[6]):
                    raise ValueError('Refusing to overwrite a reviewed Census observation')
                conn.execute("""INSERT INTO census_acs_observations
                   (year,county_fips,county_name,region_id,population,median_household_income,raw_sha256,source_url)
                   VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(year,county_fips) DO UPDATE SET
                   county_name=excluded.county_name,region_id=excluded.region_id,
                   population=excluded.population,median_household_income=excluded.median_household_income,
                   raw_sha256=excluded.raw_sha256,source_url=excluded.source_url
                   WHERE census_acs_observations.verification_status='unverified'""", row)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    outcome['status'] = 'imported'
    return outcome


def query(*, root, region, year=None, db_path=None, limit=1000):
    if region not in {'US-'+s for s in STATES if s != 'CA'} | {'US-CA-NORTH'}:
        raise ValueError('Unknown research region')
    if not 1 <= limit <= 10000:
        raise ValueError('Invalid limit')
    target = Path(db_path) if db_path else Path(root) / 'runtime' / 'kotra.sqlite'
    with closing(sqlite3.connect(target)) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='census_acs_observations'").fetchone():
            return []
        sql = 'SELECT year,county_fips,county_name,region_id,population,median_household_income,raw_sha256,verification_status FROM census_acs_observations WHERE region_id=?'
        args = [region]
        if year is not None:
            sql += ' AND year=?'
            args.append(year)
        sql += ' ORDER BY year,county_fips LIMIT ?'
        args.append(limit)
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(sql, args)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--year', type=int)
    parser.add_argument('--region', choices=['US-'+s for s in STATES if s != 'CA']+['US-CA-NORTH'])
    args = parser.parse_args()
    if args.region:
        result = query(root=args.root, region=args.region, year=args.year)
    else:
        result = import_census(root=args.root, apply=args.apply, year=args.year)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
