"""Build a source-traceable NAICS lookup and facility industry view.

Supply a vetted NAICS reference CSV with columns code,title. The script never
invents detailed industry titles or changes source observations.
"""
import argparse
import csv
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

SECTORS = {
    '11': 'Agriculture, Forestry, Fishing and Hunting',
    '21': 'Mining, Quarrying, and Oil and Gas Extraction',
    '22': 'Utilities', '23': 'Construction',
    '31': 'Manufacturing', '32': 'Manufacturing', '33': 'Manufacturing',
    '42': 'Wholesale Trade', '44': 'Retail Trade', '45': 'Retail Trade',
    '48': 'Transportation and Warehousing', '49': 'Transportation and Warehousing',
    '51': 'Information', '52': 'Finance and Insurance',
    '53': 'Real Estate and Rental and Leasing',
    '54': 'Professional, Scientific, and Technical Services',
    '55': 'Management of Companies and Enterprises',
    '56': 'Administrative and Support and Waste Management and Remediation Services',
    '61': 'Educational Services', '62': 'Health Care and Social Assistance',
    '71': 'Arts, Entertainment, and Recreation',
    '72': 'Accommodation and Food Services',
    '81': 'Other Services (except Public Administration)',
    '92': 'Public Administration',
}

DDL = '''CREATE TABLE IF NOT EXISTS epa_naics_reference (
 code TEXT PRIMARY KEY, title TEXT NOT NULL, vintage TEXT NOT NULL,
 source_url TEXT NOT NULL)'''
VIEW = '''CREATE VIEW IF NOT EXISTS epa_facility_industry_view AS
 SELECT c.candidate_id, c.name, c.region_id,
        k.naics_primary, k.naics_all, k.sector,
        r.title AS industry_title, r.vintage AS industry_vintage,
        r.source_url AS industry_source_url,
        k.classification_status
 FROM epa_facility_candidates c
 JOIN epa_facility_classification k ON k.candidate_id=c.candidate_id
 LEFT JOIN epa_naics_reference r ON r.code=k.naics_primary'''


def read_catalog(path):
    with Path(path).open('r', encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if not {'code', 'title'} <= set(reader.fieldnames or []):
            raise ValueError('NAICS CSV requires code,title columns')
        rows = {}
        for line in reader:
            code, title = line['code'].strip(), line['title'].strip()
            if not re.fullmatch(r'\d{2,6}', code) or not title:
                raise ValueError('Invalid NAICS code/title in reference')
            if code in rows and rows[code] != title:
                raise ValueError('Conflicting title for NAICS ' + code)
            rows[code] = title
    if not rows:
        raise ValueError('Empty NAICS reference')
    return rows


def run(database, reference=None, vintage='2017', source_url=None, apply=False):
    path = Path(database).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    if reference and (not source_url or not source_url.startswith('https://')):
        raise ValueError('Official reference requires an HTTPS source URL')
    if not re.fullmatch(r'\d{4}', vintage):
        raise ValueError('vintage must be four digits')
    catalog = read_catalog(reference) if reference else {}
    for code, title in SECTORS.items():
        catalog.setdefault(code, title)
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'epa_facility_candidates', 'epa_facility_classification'} <= names:
            raise ValueError('Run EPA classification rebuild before NAICS catalog')
        counts = Counter(row[0] for row in db.execute(
            'SELECT naics_primary FROM epa_facility_classification'))
        sector_counts = dict(db.execute('SELECT sector,COUNT(*) FROM epa_facility_classification GROUP BY sector'))
    exact = sum(n for code, n in counts.items() if code in catalog)
    report = {
        'mode': 'apply' if apply else 'dry-run',
        'facilities': sum(counts.values()), 'sector_counts': sector_counts,
        'exact_title_coverage': exact,
        'missing_exact_title': sum(counts.values()) - exact,
        'unmapped_primary_codes': [{'code': code, 'facilities': n} for code, n in
                                   sorted(counts.items(), key=lambda x: (-x[1], str(x[0])))
                                   if code not in catalog][:100],
        'reference_codes': len(catalog),
        'note': 'Exact title coverage does not infer titles from broad sectors.'
    }
    if apply:
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute(DDL)
                db.executemany('''INSERT INTO epa_naics_reference(code,title,vintage,source_url)
                    VALUES (?,?,?,?) ON CONFLICT(code) DO UPDATE SET
                    title=excluded.title,vintage=excluded.vintage,source_url=excluded.source_url''',
                    [(code, title, vintage if code not in SECTORS or reference else 'sector',
                      source_url if reference and code not in SECTORS else 'https://www.census.gov/naics/')
                     for code, title in catalog.items()])
                db.execute(VIEW)
        report['status'] = 'imported'
    else:
        report['status'] = 'ready'
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=Path('runtime/epa_facility_candidates.sqlite'))
    parser.add_argument('--reference', type=Path)
    parser.add_argument('--source-url')
    parser.add_argument('--vintage', default='2017')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = run(args.database, args.reference, args.vintage, args.source_url, args.apply)
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output + '\n', encoding='utf-8')
    print(output)


if __name__ == '__main__':
    main()
