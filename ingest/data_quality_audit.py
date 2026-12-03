"""Read-only source-aware coverage and Northern California completeness checks.

Never treats a missing table-specific year as a missing year if another table
contains the same source/region/year. Presence is not proof of statistical validity.
"""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from ingest.census_acs import NORTH_CA

REGIONS = ('US-WA', 'US-OR', 'US-ID', 'US-WY', 'US-MT', 'US-AK', 'US-CA-NORTH')
SOURCES = (
    ('census_acs_observations', 'census', None),
    ('economic_observations', None, 'source'),
    ('economic_county_observations', None, 'source'),
    ('bls_historical_observations', 'bls', None),
)
EXPECTED = {'census': (2009, 2024), 'bea': (2001, 2024), 'bls': (1990, 2024)}


def audit(db_path, end_year=2024):
    path = Path(db_path)
    if not path.is_file():
        raise FileNotFoundError(f'Database not found: {path}')
    if not isinstance(end_year, int) or not 2009 <= end_year <= 2100:
        raise ValueError('Invalid end year')
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        coverage = {s: {r: {} for r in REGIONS} for s in EXPECTED}
        tables = {}
        warnings = []
        for table, fixed_source, source_column in SOURCES:
            if table not in names:
                tables[table] = {'status': 'missing'}
                continue
            cols = {r[1] for r in db.execute(f'PRAGMA table_info("{table}")')}
            required = {'year', 'region_id'} | ({source_column} if source_column else set())
            if not required <= cols:
                tables[table] = {'status': 'schema_mismatch', 'missing': sorted(required - cols)}
                warnings.append(f'{table}: unexpected schema')
                continue
            src = f'"{source_column}"' if source_column else f"'{fixed_source}'"
            rows = db.execute(f'SELECT {src}, region_id, year, COUNT(*) FROM "{table}" '
                              'GROUP BY 1,2,3').fetchall()
            tables[table] = {'status': 'ok', 'records': sum(row[3] for row in rows)}
            for source, region, year, count in rows:
                if source not in coverage or region not in REGIONS:
                    warnings.append(f'{table}: unexpected source/region {source}/{region}')
                    continue
                year = int(year)
                coverage[source][region].setdefault(year, {})[table] = count

        result = {'integrity_check': db.execute('PRAGMA quick_check').fetchone()[0],
                  'tables': tables, 'coverage': {}, 'warnings': warnings}
        if result['integrity_check'] != 'ok':
            warnings.append('SQLite quick_check failed')
        for source, (start, default_end) in EXPECTED.items():
            years = range(start, min(default_end, end_year) + 1)
            result['coverage'][source] = {}
            for region in REGIONS:
                present = coverage[source][region]
                result['coverage'][source][region] = {
                    'available_years': sorted(y for y in present if y in years),
                    'missing_years': [y for y in years if y not in present],
                    'tables_by_year': {str(y): present[y] for y in sorted(present) if y in years},
                }

        # Completeness requires distinct county FIPS, not merely 48 records.
        county_checks = {}
        for table, source, expected_years in (
            ('census_acs_observations', 'census', range(2009, min(2024, end_year) + 1)),
            ('economic_county_observations', 'bea', range(2001, min(2024, end_year) + 1)),
        ):
            if tables.get(table, {}).get('status') != 'ok':
                continue
            cols = {r[1] for r in db.execute(f'PRAGMA table_info("{table}")')}
            if 'county_fips' not in cols:
                warnings.append(f'{table}: county_fips missing')
                continue
            condition = "AND source='bea'" if table == 'economic_county_observations' else ''
            by_year = {}
            for year, fips in db.execute(
                f'SELECT DISTINCT year, county_fips FROM "{table}" '
                f"WHERE region_id='US-CA-NORTH' {condition}"):
                by_year.setdefault(int(year), set()).add(str(fips).zfill(5))
            expected = {'06' + county for county in NORTH_CA}
            county_checks[source] = {}
            for year in expected_years:
                actual = by_year.get(year, set())
                county_checks[source][str(year)] = {
                    'distinct_counties': len(actual),
                    'missing_counties': sorted(expected - actual),
                    'unexpected_counties': sorted(actual - expected),
                    'complete': actual == expected,
                }
        result['northern_california_counties'] = county_checks
        result['next_actions'] = {
            'bls_2024_missing_regions': [r for r in REGIONS if 2024 in result['coverage']['bls'][r]['missing_years']],
            'note': 'Missing means absent from the DB, not necessarily absent from raw archives. Run data_gap_recovery then import.'
        }
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=Path(__file__).resolve().parents[1] / 'runtime' / 'kotra.sqlite')
    parser.add_argument('--end-year', type=int, default=2024)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    report = audit(args.db, args.end_year)
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + '\n', encoding='utf-8')
        print(f'Report saved: {args.output}')
    else:
        print(text)


if __name__ == '__main__':
    main()
