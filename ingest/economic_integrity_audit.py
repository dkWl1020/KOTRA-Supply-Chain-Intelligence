"""Read-only economic database integrity and overlap audit."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

TABLES = {'census_acs_observations': ('population', 'median_household_income'),
          'economic_observations': ('value',),
          'economic_county_observations': ('value',),
          'bls_historical_observations': ('value',)}


def audit(path, sample_limit=20):
    if not isinstance(sample_limit, int) or not 0 <= sample_limit <= 1000:
        raise ValueError('sample_limit must be between 0 and 1000')
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        present = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        report = {'integrity_check': db.execute('PRAGMA quick_check').fetchone()[0],
                  'tables': {}, 'overlapping_bls_region_years': [],
                  'notes': ['Overlap is not proof of identical observations.',
                            'SIC/NAICS comparability and source-value accuracy require separate review.',
                            'No verification_status values are modified.']}
        for table, metrics in TABLES.items():
            if table not in present:
                report['tables'][table] = {'status': 'missing'}
                continue
            cols = {r[1] for r in db.execute(f'PRAGMA table_info({table})')}
            required = {'year', 'region_id', 'raw_sha256', 'source_url'} | set(metrics)
            if not required <= cols:
                report['tables'][table] = {'status': 'schema_mismatch', 'missing': sorted(required-cols)}
                continue
            issues = {}
            examples = {}
            for metric in metrics:
                issues[metric+'_null'] = db.execute(f'SELECT COUNT(*) FROM {table} WHERE {metric} IS NULL').fetchone()[0]
                issues[metric+'_negative'] = db.execute(f'SELECT COUNT(*) FROM {table} WHERE {metric}<0').fetchone()[0]
                examples[metric+'_negative'] = [dict(year=y, region_id=r, value=v) for y,r,v in db.execute(
                    f'SELECT year,region_id,{metric} FROM {table} WHERE {metric}<0 LIMIT ?', (sample_limit,))]
            issues['missing_source_url'] = db.execute(f"SELECT COUNT(*) FROM {table} WHERE source_url IS NULL OR trim(source_url)='' ").fetchone()[0]
            issues['invalid_sha256_format'] = db.execute(f"SELECT COUNT(*) FROM {table} WHERE raw_sha256 IS NULL OR length(raw_sha256)!=64 OR raw_sha256 GLOB '*[^0-9a-f]*'").fetchone()[0]
            issues['invalid_year'] = db.execute(f'SELECT COUNT(*) FROM {table} WHERE year<1900 OR year>2100').fetchone()[0]
            if 'metric' in cols and 'unit' in cols:
                issues['metric_unit_mismatch'] = db.execute(f"SELECT COUNT(*) FROM {table} WHERE (metric='annual_avg_employment' AND unit!='jobs') OR (metric='annual_avg_weekly_wage' AND unit!='usd_per_week') OR (metric='gdp' AND unit!='million_current_usd')").fetchone()[0]
            verification = dict(db.execute(f'SELECT verification_status,COUNT(*) FROM {table} GROUP BY verification_status')) if 'verification_status' in cols else {}
            report['tables'][table] = {'status': 'ok', 'records': db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0],
                'issues': issues, 'examples': examples, 'verification': verification,
                'years': [dict(year=y, rows=n) for y,n in db.execute(f'SELECT year,COUNT(*) FROM {table} GROUP BY year ORDER BY year')]}
        if {'economic_observations', 'bls_historical_observations'} <= present:
            report['overlapping_bls_region_years'] = [dict(region_id=r, year=y, modern_rows=m, historical_rows=h)
                for r,y,m,h in db.execute('''SELECT m.region_id,m.year,m.n,h.n FROM
                    (SELECT region_id,year,COUNT(*) n FROM economic_observations WHERE source='bls' GROUP BY region_id,year) m
                    JOIN (SELECT region_id,year,COUNT(*) n FROM bls_historical_observations
                    WHERE area_fips NOT LIKE '06%' GROUP BY region_id,year) h
                    ON m.region_id=h.region_id AND m.year=h.year ORDER BY m.region_id,m.year''')]
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=Path(__file__).resolve().parents[1]/'runtime'/'kotra.sqlite')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--sample-limit', type=int, default=20)
    args = parser.parse_args()
    result = audit(args.db, args.sample_limit)
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload+'\n', encoding='utf-8')
        print(json.dumps({'status': 'written', 'output': str(args.output), 'integrity_check': result['integrity_check']}))
    else:
        print(payload)


if __name__ == '__main__':
    main()
