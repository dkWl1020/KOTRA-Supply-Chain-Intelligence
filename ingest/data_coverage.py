"""Read-only coverage and integrity report for KOTRA statistical observations.

Run: python -m ingest.data_coverage --start-year 1990 --end-year 2024
The report counts observations, not distinct establishments or businesses.
"""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

REGIONS = ('US-WA', 'US-OR', 'US-ID', 'US-WY', 'US-MT', 'US-AK', 'US-CA-NORTH')
SOURCES = {
    'census_acs_observations': ('census', 'region_id', 'year', None),
    'economic_observations': ('economic', 'region_id', 'year', 'source'),
    'economic_county_observations': ('economic_county', 'region_id', 'year', 'source'),
    'bls_historical_observations': ('bls_historical', 'region_id', 'year', None),
}


def audit(db_path, start_year=1990, end_year=2024):
    if not isinstance(start_year, int) or not isinstance(end_year, int) or start_year > end_year:
        raise ValueError('Invalid year range')
    path = Path(db_path)
    if not path.is_file():
        raise FileNotFoundError(f'Database not found: {path}')
    # URI read-only prevents accidentally creating or modifying a production database.
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        result = {'database': str(path.resolve()), 'years': [start_year, end_year], 'tables': {}, 'warnings': []}
        for table, (label, region_col, year_col, source_col) in SOURCES.items():
            if table not in tables:
                result['tables'][label] = {'status': 'missing_table'}
                result['warnings'].append(f'{table}: not yet installed')
                continue
            cols = {r[1] for r in db.execute(f'PRAGMA table_info("{table}")')}
            required = {region_col, year_col, 'verification_status'} | ({source_col} if source_col else set())
            if not required <= cols:
                result['tables'][label] = {'status': 'unexpected_schema', 'missing_columns': sorted(required - cols)}
                result['warnings'].append(f'{table}: schema mismatch')
                continue
            source_expr = f'"{source_col}"' if source_col else "'all'"
            rows = db.execute(
                f'SELECT {source_expr}, "{region_col}", "{year_col}", verification_status, COUNT(*) '
                f'FROM "{table}" GROUP BY 1,2,3,4'
            ).fetchall()
            groups = {}
            total = 0
            for source, region, year, verification, count in rows:
                total += count
                key = str(source)
                group = groups.setdefault(key, {'records': 0, 'regions': {}, 'verification': {}})
                group['records'] += count
                group['verification'][str(verification)] = group['verification'].get(str(verification), 0) + count
                if region not in REGIONS:
                    result['warnings'].append(f'{table}: unexpected region {region!r} ({count} records)')
                    continue
                r = group['regions'].setdefault(region, {'records': 0, 'years': {}})
                r['records'] += count
                r['years'][str(year)] = r['years'].get(str(year), 0) + count
            for group in groups.values():
                for region in REGIONS:
                    r = group['regions'].setdefault(region, {'records': 0, 'years': {}})
                    r['missing_years'] = [year for year in range(start_year, end_year + 1) if str(year) not in r['years']]
            result['tables'][label] = {'status': 'ok', 'records': total, 'sources': groups}
        result['integrity_check'] = db.execute('PRAGMA quick_check').fetchone()[0]
        if result['integrity_check'] != 'ok':
            result['warnings'].append('SQLite quick_check failed')
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=Path(__file__).resolve().parents[1] / 'runtime' / 'kotra.sqlite')
    parser.add_argument('--start-year', type=int, default=1990)
    parser.add_argument('--end-year', type=int, default=2024)
    parser.add_argument('--output', type=Path, help='Optional JSON report path; database remains read-only')
    args = parser.parse_args()
    report = audit(args.db, args.start_year, args.end_year)
    encoded = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded + '\n', encoding='utf-8')
        print(f'Report saved: {args.output}')
    else:
        print(encoded)


if __name__ == '__main__':
    main()
