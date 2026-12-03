"""Read-only 13-sector KOTRA strategic-industry comparison.

The curated NAICS codes are deliberately narrow examples, not comprehensive
industry coverage. The API exposes mapping coverage explicitly.
"""
import csv
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from api.industry_dashboard import REGIONS

ROOT = Path(__file__).resolve().parents[1]
MAPPING = ROOT / 'data' / 'strategic_naics_2017_partial.csv'
INDUSTRIES = ROOT / 'data' / 'industries.csv'


def load_mapping(mapping=MAPPING, industries=INDUSTRIES):
    with open(industries, encoding='utf-8-sig', newline='') as f:
        names = {r['industry_id']: r['industry_name'] for r in csv.DictReader(f)}
    mapping_rows = []
    with open(mapping, encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            code = row['naics_code'].strip()
            if row['industry_id'] not in names or not re.fullmatch(r'\d{6}', code):
                raise ValueError('Invalid strategic industry mapping')
            mapping_rows.append((row['industry_id'], code))
    if len(mapping_rows) != len(set(mapping_rows)):
        raise ValueError('Duplicate strategic NAICS mapping')
    by_code = defaultdict(set)
    for industry, code in mapping_rows:
        by_code[code].add(industry)
    overlaps = {code: sorted(ids) for code, ids in by_code.items() if len(ids) > 1}
    if overlaps:
        raise ValueError('Overlapping NAICS mapping: ' + str(overlaps))
    return names, mapping_rows


def overview(database, *, year=None, region='', mapping=MAPPING, industries=INDUSTRIES):
    if region and region not in REGIONS:
        raise ValueError('Invalid region')
    if year is not None and (type(year) is not int or not 1990 <= year <= 2100):
        raise ValueError('Invalid year')
    names, mapping_rows = load_mapping(mapping, industries)
    codes = {code: industry for industry, code in mapping_rows}
    path = Path(database).resolve()
    empty = {'status': 'not_available', 'years': [], 'industries': [], 'regions': []}
    if not path.is_file():
        return empty
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=10)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cbp_county_industry'").fetchone():
            return dict(empty, status='not_imported')
        years = [r[0] for r in db.execute('SELECT DISTINCT year FROM cbp_county_industry WHERE year IS NOT NULL ORDER BY year DESC')]
        if not years:
            return dict(empty, status='empty')
        selected = years[0] if year is None else year
        if selected not in years:
            return {'status': 'year_unavailable', 'year': selected, 'years': years, 'industries': [], 'regions': []}
        previous = max((y for y in years if y < selected), default=None)
        query_years = [selected] + ([previous] if previous is not None else [])
        marks = ','.join('?' for _ in codes)
        ym = ','.join('?' for _ in query_years)
        sql = f'''SELECT year,region_id,naics_code,
            SUM(establishments), SUM(employment),
            SUM(CASE WHEN establishments IS NULL THEN 1 ELSE 0 END),
            SUM(CASE WHEN employment IS NULL THEN 1 ELSE 0 END)
            FROM cbp_county_industry WHERE year IN ({ym})
            AND naics_code IN ({marks})'''
        args = query_years + list(codes)
        if region:
            sql += ' AND region_id=?'
            args.append(region)
        sql += ' GROUP BY year,region_id,naics_code'
        rows = db.execute(sql, args).fetchall()
    aggregate = defaultdict(lambda: {'establishments': 0, 'employment': 0, 'missing_establishments': 0, 'missing_employment': 0, 'codes_present': set()})
    for y, reg, code, est, emp, missing_est, missing_emp in rows:
        if reg not in REGIONS:
            continue
        industry = codes[code]
        for key in ((y, industry, ''), (y, industry, reg)):
            item = aggregate[key]
            item['establishments'] += est or 0
            item['employment'] += emp or 0
            item['missing_establishments'] += missing_est
            item['missing_employment'] += missing_emp
            item['codes_present'].add(code)
    results = []
    for industry, name in names.items():
        mapped = {code for ident, code in mapping_rows if ident == industry}
        current = aggregate.get((selected, industry, region))
        before = aggregate.get((previous, industry, region)) if previous else None
        def metric(item, field):
            return item[field] if item and item['codes_present'] else None
        current_emp = metric(current, 'employment')
        previous_emp = metric(before, 'employment')
        change = None
        if current_emp is not None and previous_emp not in (None, 0) and current['missing_employment'] == 0 and before['missing_employment'] == 0:
            change = round((current_emp / previous_emp - 1) * 100, 2)
        results.append({'industry_id': industry, 'name': name, 'mapped_codes': len(mapped),
                        'observed_codes': len(current['codes_present']) if current else 0,
                        'establishments': metric(current, 'establishments'),
                        'employment': current_emp,
                        'missing_establishments': current['missing_establishments'] if current else 0,
                        'missing_employment': current['missing_employment'] if current else 0,
                        'previous_year': previous, 'previous_employment': previous_emp,
                        'employment_change_pct': change,
                        'coverage': 'partial' if mapped else 'unmapped'})
    regional = []
    for reg in REGIONS:
        if region and reg != region:
            continue
        reg_emp = sum(aggregate[(selected, ind, reg)]['employment'] for ind in names if (selected, ind, reg) in aggregate)
        reg_est = sum(aggregate[(selected, ind, reg)]['establishments'] for ind in names if (selected, ind, reg) in aggregate)
        regional.append({'region_id': reg, 'employment': reg_emp, 'establishments': reg_est})
    return {'status': 'ok', 'year': selected, 'years': years, 'region': region,
            'industries': results, 'regions': regional,
            'mapping_scope': 'partial_2017_six_digit',
            'note': 'Partial selected NAICS 2017 six-digit codes only; NOT total employment or establishment counts for the 13 strategic industries. Suppressed values excluded; change shown only for complete observed cells. Regional totals sum selected disjoint codes, not all economic activity.'}
