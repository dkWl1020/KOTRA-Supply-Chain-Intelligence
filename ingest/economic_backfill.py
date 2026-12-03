"""Resume-safe historical collection for the seven KOTRA regions.

Only the six complete states and Northern California's 48 counties are
collected. Archive presence is checked against verified stored bytes.
This script archives raw data; it does not import into production tables.
"""
import argparse
import hashlib
import json
import re
import sqlite3
import sys
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from ingest.economic_history import collect as collect_state
from ingest.economic_county import collect as collect_county
from ingest.census_acs import NORTH_CA

STATES = ('WA', 'OR', 'ID', 'WY', 'MT', 'AK')
SOURCE_IDS = {
    ('bls', 'state'): 'BLS-QCEW',
    ('bea', 'state'): 'BEA-REGIONAL-GDP',
    ('bls', 'county'): 'BLS-QCEW-COUNTY',
    ('bea', 'county'): 'BEA-REGIONAL-GDP-COUNTY',
}


def archived(root):
    """Only treat existing, checksum-matching objects as complete."""
    manifest = root / 'runtime' / 'raw_imports.sqlite'
    if not manifest.is_file():
        return set()
    with closing(sqlite3.connect(manifest)) as db:
        entries = db.execute(
            'SELECT sha256,original_filename,stored_path,first_source_id FROM raw_imports'
        ).fetchall()
    found = set()
    patterns = (
        (re.compile(r'(bls|bea)_(\d{4})_(WA|OR|ID|WY|MT|AK)\.(csv|json)$'), 'state'),
        (re.compile(r'(bls|bea)_county_(\d{4})_(06\d{3})\.(csv|json)$'), 'county'),
    )
    for digest, filename, stored, source_id in entries:
        for pattern, scope in patterns:
            match = pattern.fullmatch(filename)
            if not match:
                continue
            source, year, location, ext = match.groups()
            if source_id != SOURCE_IDS[(source, scope)] or ext != ('csv' if source == 'bls' else 'json'):
                continue
            if scope == 'county' and location[2:] not in NORTH_CA:
                continue
            path = (root / stored).resolve()
            objects = (root / 'data' / 'raw' / 'objects').resolve()
            if not path.is_relative_to(objects) or not path.is_file() or path.is_symlink():
                continue
            if hashlib.sha256(path.read_bytes()).hexdigest() == digest:
                found.add((source, int(year), location))
            break
    return found


def jobs(sources, start, end, counties):
    for source in sources:
        for year in range(start, end + 1):
            for state in STATES:
                yield source, year, state, 'state'
            for county in counties:
                yield source, year, '06' + county, 'county'


def backfill(*, root, sources=('bls','bea'), start_year=1990, end_year=None,
             counties=None, delay=0.3, max_requests=None, dry_run=False,
             state_collector=collect_state, county_collector=collect_county,
             sleep=time.sleep, report=None):
    root = Path(root).resolve()
    current = datetime.now(timezone.utc).year
    end_year = current if end_year is None else end_year
    if not isinstance(start_year,int) or not isinstance(end_year,int) or not 1990 <= start_year <= end_year <= current:
        raise ValueError('Invalid historical year range')
    if not sources or any(s not in ('bea','bls') for s in sources) or len(set(sources)) != len(sources):
        raise ValueError('Invalid sources')
    counties = sorted(NORTH_CA) if counties is None else list(counties)
    if not counties or len(set(counties)) != len(counties) or any(c not in NORTH_CA for c in counties):
        raise ValueError('Invalid county selection')
    if delay < 0 or max_requests is not None and max_requests < 1:
        raise ValueError('Invalid delay or request limit')
    existing = archived(root)
    summary = {'skipped':0, 'historical_bls_deferred':0, 'collected':0, 'failed':0, 'planned':0, 'attempted':0}
    log = Path(report) if report else root / 'runtime' / 'economic_backfill.jsonl'
    if not dry_run:
        log.parent.mkdir(parents=True,exist_ok=True)
    for source, year, location, scope in jobs(sources,start_year,end_year,counties):
        if source == 'bls' and year < 2021:
            summary['historical_bls_deferred'] += 1
            continue
        key = (source,year,location)
        if key in existing:
            summary['skipped'] += 1
            continue
        summary['planned'] += 1
        if dry_run or (max_requests is not None and summary['attempted'] >= max_requests):
            continue
        summary['attempted'] += 1
        entry = {'source':source,'year':year,'location':location,'scope':scope}
        try:
            if scope == 'state':
                result = state_collector(root=root,source=source,year=year,states=[location])
            else:
                result = county_collector(root=root,source=source,year=year,counties=[location[2:]])
            if not result or result[0].get('status') not in ('inserted','duplicate'):
                raise ValueError('Collector did not confirm archive storage')
            summary['collected'] += 1
            entry['status'] = result[0]['status']
            existing.add(key)
        except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
            summary['failed'] += 1
            entry['status'] = 'failed'
            # Never write exception messages: third-party errors can contain API credentials.
            entry['error_type'] = type(exc).__name__
        with log.open('a',encoding='utf-8') as f:
            f.write(json.dumps(entry,ensure_ascii=False)+'\n')
        print(json.dumps(entry,ensure_ascii=False),flush=True)
        if delay and (max_requests is None or summary['attempted'] < max_requests):
            sleep(delay)
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--source',choices=('bls','bea','both'),default='both')
    p.add_argument('--start-year',type=int,default=1990)
    p.add_argument('--end-year',type=int)
    p.add_argument('--counties',nargs='+')
    p.add_argument('--delay',type=float,default=0.3)
    p.add_argument('--max-requests',type=int)
    p.add_argument('--dry-run',action='store_true')
    args=p.parse_args()
    sources=('bls','bea') if args.source=='both' else (args.source,)
    result=backfill(root=args.root,sources=sources,start_year=args.start_year,
                    end_year=args.end_year,counties=args.counties,delay=args.delay,
                    max_requests=args.max_requests,dry_run=args.dry_run)
    print(json.dumps({'summary':result},indent=2))
    if result['failed']:
        sys.exit(1)

if __name__=='__main__':
    main()
