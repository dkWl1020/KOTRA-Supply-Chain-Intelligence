"""Plan and optionally collect missing QCEW 2024 archives without modifying the DB.

Use --dry-run first. The collector preserves source archives; import separately.
BEA 1990-2000 and pre-ACS Census are reported as research gaps, never fabricated.
"""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from ingest.economic_backfill import STATES, archived
from ingest.census_acs import NORTH_CA
from ingest.economic_history import collect as collect_state
from ingest.economic_county import collect as collect_county


def plan(root, year=2024, existing=None):
    if not isinstance(year, int) or not 1990 <= year <= 2024:
        raise ValueError('Invalid target year')
    existing = archived(Path(root).resolve()) if existing is None else existing
    locations = [(s, 'state') for s in STATES] + [('06' + c, 'county') for c in sorted(NORTH_CA)]
    return [{'source': 'bls', 'year': year, 'location': loc, 'scope': scope,
             'status': 'archived' if ('bls', year, loc) in existing else 'missing_archive'}
            for loc, scope in locations]


def db_coverage(db_path, start_year=1990, end_year=2024):
    """Union BLS tables by region/year; do not sum overlapping observation rows."""
    if start_year > end_year:
        raise ValueError('Invalid year range')
    path = Path(db_path)
    if not path.is_file():
        return {'status': 'database_missing', 'years': {}}
    tables = [('economic_observations', "source='bls'"),
              ('economic_county_observations', "source='bls'"),
              ('bls_historical_observations', '1=1')]
    by_region = {}
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table, condition in tables:
            if table not in names:
                continue
            for region, year, count in db.execute(
                f'SELECT region_id, year, COUNT(*) FROM "{table}" WHERE {condition} '
                'AND year BETWEEN ? AND ? GROUP BY region_id, year', (start_year, end_year)):
                if region not in (*('US-' + s for s in STATES), 'US-CA-NORTH'):
                    continue
                by_region.setdefault(region, {}).setdefault(str(year), {})[table] = count
    return {'status': 'ok', 'years': by_region}


def recover(root, year=2024, dry_run=True, limit=None,
            state_collector=collect_state, county_collector=collect_county):
    root = Path(root).resolve()
    tasks = plan(root, year)
    pending = [t for t in tasks if t['status'] == 'missing_archive']
    results = []
    if not dry_run:
        for task in pending[:limit]:
            try:
                if task['scope'] == 'state':
                    value = state_collector(root=root, source='bls', year=year, states=[task['location']])
                else:
                    value = county_collector(root=root, source='bls', year=year, counties=[task['location'][2:]])
                if not value or value[0].get('status') not in ('inserted', 'duplicate'):
                    raise ValueError('Archive not confirmed')
                status = 'collected'
            except (ValueError, OSError, RuntimeError, KeyError, TypeError) as exc:
                status = 'failed'
                results.append({**task, 'status': status, 'error_type': type(exc).__name__})
                continue
            results.append({**task, 'status': status})
    return {'year': year, 'archived': len(tasks)-len(pending), 'missing': len(pending),
            'attempted': len(results), 'results': results,
            'research_gaps': {'bea_1990_2000': 'requires historical source assessment',
                              'census_pre_2009': 'requires decennial or other historical datasets'}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument('--year', type=int, default=2024)
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--apply', action='store_true')
    p.add_argument('--max-requests', type=int)
    p.add_argument('--coverage', action='store_true')
    args = p.parse_args()
    if args.apply and args.dry_run:
        p.error('Choose --apply or --dry-run')
    if args.max_requests is not None and args.max_requests < 1:
        p.error('--max-requests must be positive')
    report = recover(args.root, year=args.year, dry_run=not args.apply, limit=args.max_requests)
    if args.coverage:
        report['db_coverage'] = db_coverage(args.root / 'runtime' / 'kotra.sqlite')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
